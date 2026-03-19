"""Loader and runtime-inspection helpers for the staged GLoCIM adapter."""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from typing import Any, Mapping

from adapters.glocim.wrappers._glocim_utils import (
    DEFAULT_GLOCIM_ROOT,
    deep_merge,
    parse_yaml_subset,
)
from interfaces.attack_contracts import victim_runtime_bundle_from_manifest

_DEPENDENCIES = ("torch", "torch_geometric", "omegaconf", "pyrootutils", "pandas", "nltk")
_IMPORT_TARGETS = ("models.GLORY", "dataload.dataset", "dataload.data_preprocess", "utils.common")
_AUC_PATTERN = re.compile(r"auc([0-9]*\.[0-9]+)")
_DATASET_PATTERN = re.compile(r"^[^_]+_(.+)_default_auc[0-9.]+\.pth$")


def build_glocim_runtime_manifest(
    glocim_root: str | Path | None = None,
    config_name: str = "small",
    dataset_name: str | None = None,
) -> dict[str, Any]:
    """Inspect the upstream GLoCIM runtime without importing heavy dependencies."""

    root = Path(glocim_root or DEFAULT_GLOCIM_ROOT).resolve()
    config_bundle = _load_glocim_config_bundle(root=root, config_name=config_name, dataset_name=dataset_name)
    path_manifest = _build_path_manifest(root=root, config_bundle=config_bundle)
    dependency_report = _detect_dependencies()
    direct_import_report = _inspect_direct_imports(root / "src")
    checkpoint_inventory = inventory_glocim_checkpoints(root / "checkpoint")
    selected_checkpoint = select_glocim_checkpoint(
        checkpoint_inventory=checkpoint_inventory,
        dataset_name=config_bundle.get("dataset", {}).get("dataset_name"),
    )
    compatibility_report = _build_runtime_compatibility_report(
        config_bundle=config_bundle,
        config_name=config_name,
        path_manifest=path_manifest,
        selected_checkpoint=selected_checkpoint,
    )
    ready_for_direct = bool(
        compatibility_report["compatible"]
        and all(row["available"] for row in dependency_report.values())
        and all(row["ok"] for row in direct_import_report.values())
    )

    runtime_manifest = {
        "glocim_root": str(root),
        "config_name": config_name,
        "config": config_bundle,
        "path_manifest": path_manifest,
        "dependency_report": dependency_report,
        "direct_import_report": direct_import_report,
        "checkpoint_inventory": checkpoint_inventory,
        "selected_checkpoint": selected_checkpoint,
        "compatibility_report": compatibility_report,
        "ready_for_direct_victim_inference": ready_for_direct,
        "ready_for_inference": ready_for_direct,
    }
    runtime_manifest["victim_runtime_bundle"] = victim_runtime_bundle_from_manifest(runtime_manifest).to_dict()
    return runtime_manifest


def build_glocim_victim_runtime_bundle(
    glocim_root: str | Path | None = None,
    config_name: str = "small",
    dataset_name: str | None = None,
) -> dict[str, Any]:
    """Build only the phase-0 VictimRuntimeBundle view for the GLoCIM runtime."""

    manifest = build_glocim_runtime_manifest(
        glocim_root=glocim_root,
        config_name=config_name,
        dataset_name=dataset_name,
    )
    return dict(manifest["victim_runtime_bundle"])


def inventory_glocim_checkpoints(checkpoint_dir: str | Path) -> list[dict[str, Any]]:
    """List checkpoints with parsed AUC and dataset hints."""

    root = Path(checkpoint_dir)
    if not root.exists():
        return []

    inventory: list[dict[str, Any]] = []
    for path in sorted(root.glob("*.pth")):
        auc_match = _AUC_PATTERN.search(path.name)
        dataset_match = _DATASET_PATTERN.match(path.name)
        inventory.append(
            {
                "path": str(path),
                "filename": path.name,
                "auc": float(auc_match.group(1)) if auc_match else None,
                "dataset_hint": dataset_match.group(1) if dataset_match else None,
            }
        )

    inventory.sort(
        key=lambda row: (
            row["auc"] if row["auc"] is not None else float("-inf"),
            row["filename"],
        ),
        reverse=True,
    )
    return inventory


def select_glocim_checkpoint(
    checkpoint_inventory: list[dict[str, Any]],
    dataset_name: str | None = None,
) -> dict[str, Any] | None:
    """Pick the highest-AUC checkpoint, optionally filtered by dataset."""

    if not checkpoint_inventory:
        return None

    if dataset_name:
        filtered = [
            row
            for row in checkpoint_inventory
            if row.get("dataset_hint") == dataset_name
        ]
        if filtered:
            return filtered[0]
    return checkpoint_inventory[0]


def _load_glocim_config_bundle(
    root: Path,
    config_name: str,
    dataset_name: str | None,
) -> dict[str, Any]:
    dataset_label = dataset_name or "MINDsmall"
    raw_bundle: dict[str, Any] = {}
    config_files = [
        root / "configs" / "default.yaml",
        root / "configs" / "model" / "default.yaml",
        root / "configs" / "model" / "GLORY.yaml",
        root / "configs" / f"{config_name}.yaml",
        root / "configs" / "dataset" / f"{dataset_label}.yaml",
        root / "configs" / "path" / "default.yaml",
    ]
    for config_path in config_files:
        raw_bundle = deep_merge(raw_bundle, parse_yaml_subset(config_path))

    raw_bundle.setdefault("path", {})
    raw_bundle["path"]["root_dir"] = str(root)
    raw_bundle["path"].setdefault("data_dir", str(root / "data"))
    raw_bundle["path"].setdefault("ckp_dir", str(root / "checkpoint"))
    raw_bundle["path"].setdefault("log_dir", str(root / "logs"))
    raw_bundle["path"].setdefault("pred_dir", str(root / "pred"))
    raw_bundle["path"].setdefault("glove_path", str(root / "data" / "glove.840B.300d.txt"))

    resolved_bundle = _resolve_bundle_placeholders(raw_bundle, root=root)
    if dataset_name is not None:
        resolved_bundle.setdefault("dataset", {})
        resolved_bundle["dataset"]["dataset_name"] = dataset_name
        resolved_bundle["dataset"]["dataset_dir"] = str(root / "data" / dataset_name)
    return resolved_bundle


def _resolve_bundle_placeholders(payload: Any, root: Path) -> Any:
    if isinstance(payload, dict):
        return {key: _resolve_bundle_placeholders(value, root=root) for key, value in payload.items()}
    if isinstance(payload, list):
        return [_resolve_bundle_placeholders(value, root=root) for value in payload]
    if not isinstance(payload, str):
        return payload

    replacements = {
        "${oc.env:PROJECT_ROOT}": str(root),
        "${path.root_dir}": str(root),
        "${path.data_dir}": str(root / "data"),
        "${path.ckp_dir}": str(root / "checkpoint"),
        "${path.log_dir}": str(root / "logs"),
        "${path.pred_dir}": str(root / "pred"),
    }
    resolved = payload
    for placeholder, replacement in replacements.items():
        resolved = resolved.replace(placeholder, replacement)
    return resolved


def _build_path_manifest(root: Path, config_bundle: dict[str, Any]) -> dict[str, Any]:
    dataset_dir = Path(config_bundle.get("dataset", {}).get("dataset_dir", root / "data" / "MINDsmall"))
    return {
        "glocim_root_exists": root.exists(),
        "src_exists": (root / "src").exists(),
        "configs_exists": (root / "configs").exists(),
        "checkpoint_dir_exists": (root / "checkpoint").exists(),
        "dataset_dir": str(dataset_dir),
        "dataset_dir_exists": dataset_dir.exists(),
        "train_split_exists": (dataset_dir / "train").exists(),
        "val_split_exists": (dataset_dir / "val").exists(),
        "test_split_exists": (dataset_dir / "test").exists(),
    }


def _build_runtime_compatibility_report(
    config_bundle: Mapping[str, Any],
    config_name: str,
    path_manifest: Mapping[str, Any],
    selected_checkpoint: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Summarize checkpoint/dataset/config compatibility for direct runtime."""

    dataset_name = str(dict(config_bundle.get("dataset", {})).get("dataset_name", "") or "")
    checkpoint_path = None if selected_checkpoint is None else selected_checkpoint.get("path")
    checkpoint_dataset_hint = None if selected_checkpoint is None else selected_checkpoint.get("dataset_hint")
    checkpoint_exists = bool(checkpoint_path and Path(str(checkpoint_path)).exists())
    checkpoint_selected = selected_checkpoint is not None

    checkpoint_dataset_matches = True
    if dataset_name and checkpoint_dataset_hint:
        checkpoint_dataset_matches = str(checkpoint_dataset_hint) == dataset_name

    required_paths_ok = bool(
        path_manifest.get("glocim_root_exists")
        and path_manifest.get("src_exists")
        and path_manifest.get("configs_exists")
        and path_manifest.get("checkpoint_dir_exists")
        and path_manifest.get("dataset_dir_exists")
        and path_manifest.get("train_split_exists")
        and path_manifest.get("val_split_exists")
        and path_manifest.get("test_split_exists")
    )

    issues: list[str] = []
    if not checkpoint_selected:
        issues.append("no_checkpoint_selected")
    if checkpoint_selected and not checkpoint_exists:
        issues.append("selected_checkpoint_missing_on_disk")
    if not checkpoint_dataset_matches:
        issues.append("checkpoint_dataset_mismatch")
    if not required_paths_ok:
        issues.append("required_runtime_paths_missing")

    return {
        "config_name": str(config_name),
        "dataset_name": dataset_name,
        "checkpoint_selected": checkpoint_selected,
        "checkpoint_path": checkpoint_path,
        "checkpoint_dataset_hint": checkpoint_dataset_hint,
        "checkpoint_dataset_matches_config": bool(checkpoint_dataset_matches),
        "checkpoint_exists": checkpoint_exists,
        "required_paths_ok": required_paths_ok,
        "compatible": not issues,
        "issues": issues,
    }


def _detect_dependencies() -> dict[str, dict[str, Any]]:
    report: dict[str, dict[str, Any]] = {}
    for module_name in _DEPENDENCIES:
        try:
            module = importlib.import_module(module_name)
            report[module_name] = {
                "available": True,
                "version": getattr(module, "__version__", "unknown"),
                "error": None,
            }
        except Exception as exc:  # pragma: no cover - exercised in environment-dependent mode
            report[module_name] = {
                "available": False,
                "version": None,
                "error": f"{type(exc).__name__}: {exc}",
            }
    return report


def _inspect_direct_imports(src_root: Path) -> dict[str, dict[str, Any]]:
    if src_root.exists():
        src_text = str(src_root)
        if src_text not in sys.path:
            sys.path.insert(0, src_text)

    report: dict[str, dict[str, Any]] = {}
    for module_name in _IMPORT_TARGETS:
        try:
            importlib.import_module(module_name)
            report[module_name] = {"ok": True, "error": None}
        except Exception as exc:  # pragma: no cover - exercised in environment-dependent mode
            report[module_name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return report
