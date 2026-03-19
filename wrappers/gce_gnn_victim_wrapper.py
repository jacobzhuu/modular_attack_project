"""Subprocess wrapper for GCE-GNN training + inference.

Part of the **stronger-victim extension track**.  Handles dataset-agnostic
GCE-GNN execution via the shim script, graph building, and clean-vs-attacked
comparison for attack evaluation.

Seed contract
-------------
- ``attack_seed`` — controls the attack pipeline (payload generation, anchor
  selection).  Passed separately; this wrapper does *not* touch it.
- ``victim_seed`` (``gce_gnn_seed`` in config, default 2020) — controls
  GCE-GNN initialisation, training order, and neighbor sampling.  Both clean
  and attacked runs **must** receive the *same* victim_seed so that any
  observed delta is attributable to the injected data alone.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SHIM_PATH = PROJECT_ROOT / "scripts" / "gce_gnn_shim.py"

_DEFAULT_GCE_GNN_CONFIG: dict[str, Any] = {
    "gce_gnn_epoch": 20,
    "gce_gnn_batch_size": 100,
    "gce_gnn_lr": 0.001,
    "gce_gnn_hidden_size": 100,
    "gce_gnn_n_sample_all": 12,
    "gce_gnn_n_sample": 12,
    "gce_gnn_patience": 3,
    "gce_gnn_dropout_gcn": 0.0,
    "gce_gnn_dropout_local": 0.0,
    "gce_gnn_dropout_global": 0.5,
    "gce_gnn_seed": 2020,
}


def _resolve_config(config: Mapping[str, Any] | None) -> dict[str, Any]:
    resolved = dict(_DEFAULT_GCE_GNN_CONFIG)
    if config:
        resolved.update(config)
    return resolved


def _build_graph(
    dataset_dir: str | Path,
    gce_gnn_root: str | Path,
    num_node: int,
    sample_num: int = 12,
) -> dict[str, Any]:
    """Build GCE-GNN adjacency graph from all_train_seq.txt.

    Reimplements the logic from GCE-GNN's build_graph.py to avoid
    subprocess overhead and hardcoded num_node issues.
    """
    import pickle
    import numpy as np

    dataset_path = Path(dataset_dir)
    seq_path = dataset_path / "all_train_seq.txt"
    seq = pickle.loads(seq_path.read_bytes())

    adj1: list[dict[int, int]] = [dict() for _ in range(num_node)]

    for data in seq:
        for k in range(1, 4):
            for j in range(len(data) - k):
                src, dst = data[j], data[j + k]
                if src < num_node and dst < num_node:
                    adj1[src][dst] = adj1[src].get(dst, 0) + 1
                    adj1[dst][src] = adj1[dst].get(src, 0) + 1

    adj: list[list[int]] = [[] for _ in range(num_node)]
    weight: list[list[int]] = [[] for _ in range(num_node)]

    for t in range(num_node):
        sorted_neighbors = sorted(adj1[t].items(), key=lambda x: x[1], reverse=True)
        adj[t] = [v[0] for v in sorted_neighbors[:sample_num]]
        weight[t] = [v[1] for v in sorted_neighbors[:sample_num]]

    adj_path = dataset_path / f"adj_{sample_num}.pkl"
    num_path = dataset_path / f"num_{sample_num}.pkl"
    with adj_path.open("wb") as f:
        pickle.dump(adj, f)
    with num_path.open("wb") as f:
        pickle.dump(weight, f)

    return {
        "adj_path": str(adj_path),
        "num_path": str(num_path),
        "num_node": num_node,
        "sample_num": sample_num,
    }


def run_gce_gnn_training(
    dataset_dir: str | Path,
    gce_gnn_root: str | Path,
    num_node: int,
    target_item_int_ids: Sequence[int] | None = None,
    config: Mapping[str, Any] | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Run GCE-GNN training via subprocess and return metrics.

    Parameters
    ----------
    dataset_dir : path to GCE-GNN dataset directory containing train.txt, test.txt, all_train_seq.txt
    gce_gnn_root : path to GCE-GNN repository root
    num_node : total number of items (1-indexed vocabulary size + 1 for padding)
    target_item_int_ids : optional list of target item integer IDs for target-specific metrics
    config : optional config with gce_gnn_* keys (``gce_gnn_seed`` controls victim_seed)
    output_dir : optional output directory for metrics/predictions

    Returns
    -------
    dict with ``metrics``, ``predictions_path``, ``returncode``, ``stdout``, ``stderr``, ``victim_seed``
    """
    cfg = _resolve_config(config)
    dataset_path = Path(dataset_dir).resolve()
    gce_root = Path(gce_gnn_root).resolve()
    victim_seed = int(cfg.get("gce_gnn_seed", 2020))

    if not dataset_path.exists():
        raise FileNotFoundError(f"GCE-GNN dataset directory not found: {dataset_path}")
    if not gce_root.exists():
        raise FileNotFoundError(f"GCE-GNN root directory not found: {gce_root}")

    # Build graph adjacency first
    sample_num = int(cfg.get("gce_gnn_n_sample_all", 12))
    _build_graph(
        dataset_dir=dataset_path,
        gce_gnn_root=gce_root,
        num_node=num_node,
        sample_num=sample_num,
    )

    # Determine dataset name — the shim expects datasets/<name>/ under gce_gnn_root
    # We symlink or copy our dataset dir into the expected location
    dataset_name = dataset_path.name
    gce_datasets_dir = gce_root / "datasets"
    gce_datasets_dir.mkdir(parents=True, exist_ok=True)
    gce_dataset_link = gce_datasets_dir / dataset_name

    # Create symlink if dataset_dir is not already under gce_gnn_root/datasets/
    symlink_created = False
    if dataset_path.parent.resolve() != gce_datasets_dir.resolve():
        if gce_dataset_link.exists() or gce_dataset_link.is_symlink():
            if gce_dataset_link.is_symlink():
                gce_dataset_link.unlink()
            else:
                # Don't overwrite existing real directories
                dataset_name = f"attack_{dataset_name}"
                gce_dataset_link = gce_datasets_dir / dataset_name
                if gce_dataset_link.is_symlink():
                    gce_dataset_link.unlink()
        gce_dataset_link.symlink_to(dataset_path)
        symlink_created = True

    # Resolve output directory
    resolved_output = Path(output_dir) if output_dir else Path(tempfile.mkdtemp(prefix="gce_gnn_output_"))
    resolved_output.mkdir(parents=True, exist_ok=True)

    # Build shim command
    target_items_str = ",".join(str(t) for t in (target_item_int_ids or []))
    cmd = [
        sys.executable,
        str(SHIM_PATH),
        "--dataset", dataset_name,
        "--gce_gnn_root", str(gce_root),
        "--output_dir", str(resolved_output),
        "--num_node", str(num_node),
        "--epoch", str(int(cfg.get("gce_gnn_epoch", 20))),
        "--batch_size", str(int(cfg.get("gce_gnn_batch_size", 100))),
        "--lr", str(float(cfg.get("gce_gnn_lr", 0.001))),
        "--hiddenSize", str(int(cfg.get("gce_gnn_hidden_size", 100))),
        "--n_sample_all", str(sample_num),
        "--n_sample", str(int(cfg.get("gce_gnn_n_sample", 12))),
        "--patience", str(int(cfg.get("gce_gnn_patience", 3))),
        "--dropout_gcn", str(float(cfg.get("gce_gnn_dropout_gcn", 0.0))),
        "--dropout_local", str(float(cfg.get("gce_gnn_dropout_local", 0.0))),
        "--dropout_global", str(float(cfg.get("gce_gnn_dropout_global", 0.5))),
        "--seed", str(victim_seed),
    ]
    if target_items_str:
        cmd.extend(["--target_items", target_items_str])

    env = dict(os.environ)
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=str(gce_root),
        env=env,
        timeout=int(cfg.get("gce_gnn_timeout", 3600)),
    )

    # Clean up symlink
    if symlink_created and gce_dataset_link.is_symlink():
        gce_dataset_link.unlink()

    # Parse metrics
    metrics = _parse_shim_metrics(resolved_output)

    return {
        "metrics": metrics,
        "predictions_path": str(resolved_output / "predictions.pkl"),
        "output_dir": str(resolved_output),
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "victim_seed": victim_seed,
    }


def _parse_shim_metrics(output_dir: str | Path) -> dict[str, Any]:
    """Read metrics.json from shim output directory."""
    metrics_path = Path(output_dir) / "metrics.json"
    if not metrics_path.exists():
        return {"error": "metrics.json not found", "best_recall_20": 0.0, "best_mrr_20": 0.0}
    return json.loads(metrics_path.read_text(encoding="utf-8"))


def evaluate_gce_gnn_clean_vs_attacked(
    clean_dataset_dir: str | Path,
    attacked_dataset_dir: str | Path,
    gce_gnn_root: str | Path,
    num_node: int,
    target_item_int_ids: Sequence[int] | None = None,
    config: Mapping[str, Any] | None = None,
    output_base_dir: str | Path | None = None,
    skip_attacked_training: bool = False,
) -> dict[str, Any]:
    """Train GCE-GNN on clean and attacked datasets, compute delta metrics.

    Both training runs use the **same** ``gce_gnn_seed`` (victim_seed) so
    that any metric delta is attributable only to the injected data.

    Parameters
    ----------
    clean_dataset_dir : path to clean GCE-GNN dataset
    attacked_dataset_dir : path to attacked GCE-GNN dataset
    gce_gnn_root : path to GCE-GNN repository
    num_node : total item count (shared between clean and attacked)
    target_item_int_ids : optional target item IDs for target-specific metrics
    config : optional GCE-GNN config overrides
    output_base_dir : optional base directory for output
    skip_attacked_training : if True, reuse clean results as attacked results
        (for the clean/zero-budget identity baseline — guarantees all deltas
        are exactly 0 with no retrain variance)

    Returns
    -------
    dict with ``clean``, ``attacked``, ``delta`` metric sub-dicts plus
    ``victim_seed`` and per-target ``target_test_case_count``.
    """
    base = Path(output_base_dir) if output_base_dir else Path(tempfile.mkdtemp(prefix="gce_gnn_eval_"))

    clean_result = run_gce_gnn_training(
        dataset_dir=clean_dataset_dir,
        gce_gnn_root=gce_gnn_root,
        num_node=num_node,
        target_item_int_ids=target_item_int_ids,
        config=config,
        output_dir=base / "clean_output",
    )

    if skip_attacked_training:
        # Identity baseline: reuse clean results verbatim — no second
        # training run, so attacked == clean and all deltas == 0.
        attacked_result = clean_result
    else:
        attacked_result = run_gce_gnn_training(
            dataset_dir=attacked_dataset_dir,
            gce_gnn_root=gce_gnn_root,
            num_node=num_node,
            target_item_int_ids=target_item_int_ids,
            config=config,
            output_dir=base / "attacked_output",
        )

    # Verify both runs used the same victim_seed
    victim_seed = clean_result["victim_seed"]
    if attacked_result["victim_seed"] != victim_seed:
        raise ValueError(
            f"victim_seed mismatch: clean={victim_seed}, "
            f"attacked={attacked_result['victim_seed']}"
        )

    clean_metrics = clean_result["metrics"]
    attacked_metrics = attacked_result["metrics"]

    # Build unified output schema
    clean_summary: dict[str, Any] = {
        "overall_recall_at_20": clean_metrics.get("best_recall_20", 0.0),
        "overall_mrr_at_20": clean_metrics.get("best_mrr_20", 0.0),
    }
    attacked_summary: dict[str, Any] = {
        "overall_recall_at_20": attacked_metrics.get("best_recall_20", 0.0),
        "overall_mrr_at_20": attacked_metrics.get("best_mrr_20", 0.0),
    }

    # Target-specific metrics + support counts
    target_test_case_counts: dict[str, int] = {}

    if target_item_int_ids:
        clean_target = clean_metrics.get("target_metrics", {})
        attacked_target = attacked_metrics.get("target_metrics", {})

        for tid in target_item_int_ids:
            tid_str = str(tid)
            ct = clean_target.get(tid_str, {})
            at = attacked_target.get(tid_str, {})

            # Support count — how many test sessions have this target as label.
            # Under the frozen-test-split protocol, clean_n MUST equal attacked_n
            # because the test set is identical.
            clean_n = int(ct.get("n_sessions", 0))
            attacked_n = int(at.get("n_sessions", 0))
            if clean_n != attacked_n:
                raise ValueError(
                    f"Frozen-test-split violation: target {tid_str} has "
                    f"clean_n_sessions={clean_n} vs attacked_n_sessions={attacked_n}. "
                    f"The test set must be identical between clean and attacked runs."
                )
            target_test_case_counts[tid_str] = clean_n

            for metric_key in ("hr_at_10", "hr_at_20", "mrr_at_20", "ndcg_at_10"):
                clean_summary[f"target_{tid}__{metric_key}"] = ct.get(metric_key, 0.0)
                attacked_summary[f"target_{tid}__{metric_key}"] = at.get(metric_key, 0.0)
            clean_summary[f"target_{tid}__n_sessions"] = clean_n
            attacked_summary[f"target_{tid}__n_sessions"] = attacked_n

        # Aggregate target metrics across all targets (only count targets with support)
        agg_keys = ("hr_at_10", "hr_at_20", "mrr_at_20", "ndcg_at_10")
        for metric_key in agg_keys:
            clean_vals = []
            attacked_vals = []
            for tid in target_item_int_ids:
                tid_str = str(tid)
                # Only include targets that have at least 1 test case in either set
                if target_test_case_counts.get(tid_str, 0) > 0:
                    clean_vals.append(
                        clean_target.get(tid_str, {}).get(metric_key, 0.0)
                    )
                    attacked_vals.append(
                        attacked_target.get(tid_str, {}).get(metric_key, 0.0)
                    )
            clean_summary[f"target_{metric_key}"] = (
                round(sum(clean_vals) / len(clean_vals), 4) if clean_vals else 0.0
            )
            attacked_summary[f"target_{metric_key}"] = (
                round(sum(attacked_vals) / len(attacked_vals), 4) if attacked_vals else 0.0
            )

        # Total target test case count (sum across all targets)
        total_target_test_cases = sum(target_test_case_counts.values())
        clean_summary["target_test_case_count"] = total_target_test_cases
        attacked_summary["target_test_case_count"] = total_target_test_cases

    # Compute deltas
    delta: dict[str, Any] = {}
    for key in clean_summary:
        c_val = clean_summary.get(key, 0.0)
        a_val = attacked_summary.get(key, 0.0)
        if isinstance(c_val, (int, float)) and isinstance(a_val, (int, float)):
            delta[f"delta_{key}"] = round(float(a_val) - float(c_val), 4)

    return {
        "clean": clean_summary,
        "attacked": attacked_summary,
        "delta": delta,
        "target_test_case_counts": target_test_case_counts,
        "clean_training_result": {
            "returncode": clean_result["returncode"],
            "output_dir": clean_result["output_dir"],
            "total_epochs": clean_metrics.get("total_epochs", 0),
        },
        "attacked_training_result": {
            "returncode": attacked_result["returncode"],
            "output_dir": attacked_result["output_dir"],
            "total_epochs": attacked_metrics.get("total_epochs", 0),
        },
        "num_node": num_node,
        "victim_runtime": "gce_gnn",
        "victim_seed": victim_seed,
    }
