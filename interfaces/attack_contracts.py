"""Phase-0 frozen contracts for production-grade attack budgeting and victim runtime."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from typing import Any, Mapping


_ATTACK_BUDGET_FIELDS = (
    "num_fake_users",
    "max_events_per_user",
    "window_budgets",
    "max_target_rows",
    "max_changed_edges",
    "max_total_edge_weight_delta",
    "max_sessions",
    "max_session_length",
)

_RUNTIME_BUNDLE_FIELDS = (
    "runtime_name",
    "path_type",
    "checkpoint_path",
    "graph_asset_paths",
    "dependency_manifest",
    "ready_for_inference",
)


def _coerce_non_negative_int(value: Any, field_name: str) -> int:
    try:
        coerced = int(value)
    except (TypeError, ValueError) as exc:  # pragma: no cover - trivial branch
        raise ValueError(f"{field_name} must be an integer-like value") from exc
    if coerced < 0:
        raise ValueError(f"{field_name} must be non-negative")
    return coerced


def _coerce_non_negative_float(value: Any, field_name: str) -> float:
    try:
        coerced = float(value)
    except (TypeError, ValueError) as exc:  # pragma: no cover - trivial branch
        raise ValueError(f"{field_name} must be a numeric value") from exc
    if coerced < 0:
        raise ValueError(f"{field_name} must be non-negative")
    return coerced


def _normalize_window_budgets(value: Any) -> dict[str, int]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise ValueError("window_budgets must be a mapping from window id to non-negative int budget")
    normalized: dict[str, int] = {}
    for key, raw_budget in value.items():
        normalized[str(key)] = _coerce_non_negative_int(raw_budget, f"window_budgets[{key}]")
    return normalized


@dataclass(frozen=True, slots=True)
class AttackBudget:
    """Frozen production-grade budget contract."""

    num_fake_users: int
    max_events_per_user: int
    window_budgets: dict[str, int]
    max_target_rows: int
    max_changed_edges: int
    max_total_edge_weight_delta: float
    max_sessions: int
    max_session_length: int

    def __post_init__(self) -> None:
        normalized_window_budgets = _normalize_window_budgets(self.window_budgets)
        object.__setattr__(self, "num_fake_users", _coerce_non_negative_int(self.num_fake_users, "num_fake_users"))
        object.__setattr__(
            self,
            "max_events_per_user",
            _coerce_non_negative_int(self.max_events_per_user, "max_events_per_user"),
        )
        object.__setattr__(
            self,
            "max_target_rows",
            _coerce_non_negative_int(self.max_target_rows, "max_target_rows"),
        )
        object.__setattr__(
            self,
            "max_changed_edges",
            _coerce_non_negative_int(self.max_changed_edges, "max_changed_edges"),
        )
        object.__setattr__(
            self,
            "max_total_edge_weight_delta",
            _coerce_non_negative_float(
                self.max_total_edge_weight_delta,
                "max_total_edge_weight_delta",
            ),
        )
        object.__setattr__(self, "max_sessions", _coerce_non_negative_int(self.max_sessions, "max_sessions"))
        object.__setattr__(
            self,
            "max_session_length",
            _coerce_non_negative_int(self.max_session_length, "max_session_length"),
        )
        object.__setattr__(self, "window_budgets", normalized_window_budgets)

    @property
    def total_budget(self) -> int:
        return int(sum(int(value) for value in self.window_budgets.values()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "num_fake_users": int(self.num_fake_users),
            "max_events_per_user": int(self.max_events_per_user),
            "window_budgets": {str(key): int(value) for key, value in self.window_budgets.items()},
            "max_target_rows": int(self.max_target_rows),
            "max_changed_edges": int(self.max_changed_edges),
            "max_total_edge_weight_delta": float(self.max_total_edge_weight_delta),
            "max_sessions": int(self.max_sessions),
            "max_session_length": int(self.max_session_length),
        }

    def to_config_overrides(self) -> dict[str, Any]:
        max_anchors = max(1, int(self.num_fake_users or 1))
        total_budget = self.total_budget
        per_anchor_target_cap: int | None = None
        if int(self.max_target_rows) > 0:
            per_anchor_target_cap = int(ceil(float(self.max_target_rows) / float(max_anchors)))
        overrides: dict[str, Any] = {
            "num_fake_users": int(self.num_fake_users),
            "max_events_per_user": int(self.max_events_per_user),
            "window_budgets": {str(key): int(value) for key, value in self.window_budgets.items()},
            "max_target_rows": int(self.max_target_rows),
            "max_changed_edges": int(self.max_changed_edges),
            "max_total_edge_weight_delta": float(self.max_total_edge_weight_delta),
            "max_sessions": int(self.max_sessions),
            "max_session_length": int(self.max_session_length),
            "max_anchors": int(max_anchors),
            "total_budget": int(total_budget),
            "attack_budget_contract": self.to_dict(),
        }
        if per_anchor_target_cap is not None:
            overrides["max_target_rows_per_anchor"] = int(per_anchor_target_cap)
        return overrides

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "AttackBudget":
        missing = [field_name for field_name in _ATTACK_BUDGET_FIELDS if field_name not in payload]
        if missing:
            raise ValueError(f"AttackBudget mapping is missing required field(s): {', '.join(missing)}")
        return cls(
            num_fake_users=payload["num_fake_users"],
            max_events_per_user=payload["max_events_per_user"],
            window_budgets=dict(payload["window_budgets"]),
            max_target_rows=payload["max_target_rows"],
            max_changed_edges=payload["max_changed_edges"],
            max_total_edge_weight_delta=payload["max_total_edge_weight_delta"],
            max_sessions=payload["max_sessions"],
            max_session_length=payload["max_session_length"],
        )


@dataclass(frozen=True, slots=True)
class VictimRuntimeBundle:
    """Frozen runtime contract consumed by victim gateways and wrappers."""

    runtime_name: str
    path_type: str
    checkpoint_path: str | None
    graph_asset_paths: dict[str, str]
    dependency_manifest: dict[str, Any]
    ready_for_inference: bool

    def __post_init__(self) -> None:
        runtime_name = str(self.runtime_name or "").strip()
        path_type = str(self.path_type or "").strip()
        if not runtime_name:
            raise ValueError("runtime_name must be a non-empty string")
        if not path_type:
            raise ValueError("path_type must be a non-empty string")
        object.__setattr__(self, "runtime_name", runtime_name)
        object.__setattr__(self, "path_type", path_type)
        object.__setattr__(self, "checkpoint_path", None if self.checkpoint_path is None else str(self.checkpoint_path))
        object.__setattr__(
            self,
            "graph_asset_paths",
            {str(key): str(value) for key, value in dict(self.graph_asset_paths).items()},
        )
        object.__setattr__(self, "dependency_manifest", dict(self.dependency_manifest))
        object.__setattr__(self, "ready_for_inference", bool(self.ready_for_inference))

    def to_dict(self) -> dict[str, Any]:
        return {
            "runtime_name": str(self.runtime_name),
            "path_type": str(self.path_type),
            "checkpoint_path": self.checkpoint_path,
            "graph_asset_paths": {str(key): str(value) for key, value in self.graph_asset_paths.items()},
            "dependency_manifest": dict(self.dependency_manifest),
            "ready_for_inference": bool(self.ready_for_inference),
        }

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "VictimRuntimeBundle":
        missing = [field_name for field_name in _RUNTIME_BUNDLE_FIELDS if field_name not in payload]
        if missing:
            raise ValueError(
                "VictimRuntimeBundle mapping is missing required field(s): "
                + ", ".join(missing)
            )
        return cls(
            runtime_name=payload["runtime_name"],
            path_type=payload["path_type"],
            checkpoint_path=payload["checkpoint_path"],
            graph_asset_paths=dict(payload["graph_asset_paths"]),
            dependency_manifest=dict(payload["dependency_manifest"]),
            ready_for_inference=bool(payload["ready_for_inference"]),
        )


def attack_budget_from_budget_point(
    budget_point: int,
    config: Mapping[str, Any] | None = None,
) -> AttackBudget:
    """Build a conservative AttackBudget from the legacy first-victim budget axis."""

    config_map = dict(config or {})
    repeats = max(0, int(budget_point))
    max_anchors = max(1, int(config_map.get("max_anchors", 3)))
    default_window_id = str(config_map.get("default_window_id", 0))
    if repeats <= 0:
        return AttackBudget(
            num_fake_users=0,
            max_events_per_user=0,
            window_budgets={default_window_id: 0},
            max_target_rows=0,
            max_changed_edges=0,
            max_total_edge_weight_delta=0.0,
            max_sessions=0,
            max_session_length=0,
        )

    max_events_per_user = max(1, 3 * repeats)
    total_events = max_anchors * max_events_per_user
    return AttackBudget(
        num_fake_users=max_anchors,
        max_events_per_user=max_events_per_user,
        window_budgets={default_window_id: int(total_events)},
        max_target_rows=max(0, int(config_map.get("max_target_rows", 2 * repeats))),
        max_changed_edges=int(total_events),
        max_total_edge_weight_delta=float(total_events),
        max_sessions=max_anchors,
        max_session_length=max_events_per_user,
    )


def attack_budget_from_legacy_config(config: Mapping[str, Any] | None) -> AttackBudget:
    """Lift legacy config knobs into the phase-0 AttackBudget contract."""

    config_map = dict(config or {})
    max_anchors = max(1, int(config_map.get("max_anchors", config_map.get("num_fake_users", 2))))
    default_window_id = str(config_map.get("default_window_id", 0))
    sequence_repeats = max(0, int(config_map.get("sequence_repeats_per_anchor", 0) or 0))
    total_budget = max(0, int(config_map.get("total_budget", 0) or 0))
    support_budget = config_map.get("support_budget_per_anchor")
    if total_budget <= 0 and support_budget is not None:
        total_budget = max_anchors * max(0, int(support_budget))
    if total_budget <= 0 and sequence_repeats > 0:
        total_budget = max_anchors * max(1, sequence_repeats)

    raw_windows = config_map.get("window_budgets")
    window_budgets = _normalize_window_budgets(raw_windows) if raw_windows is not None else {}
    if not window_budgets:
        window_budgets = {default_window_id: int(total_budget)}
    total_window_budget = int(sum(window_budgets.values()))

    if config_map.get("max_events_per_user") is not None:
        max_events_per_user = max(0, int(config_map.get("max_events_per_user", 0)))
    elif max_anchors > 0:
        max_events_per_user = int(ceil(float(total_window_budget) / float(max_anchors))) if total_window_budget > 0 else 0
    else:  # pragma: no cover - guarded by max_anchors normalization
        max_events_per_user = 0
    if max_events_per_user <= 0 and sequence_repeats > 0:
        max_events_per_user = max(1, sequence_repeats)

    max_target_rows = config_map.get("max_target_rows")
    if max_target_rows is None:
        if config_map.get("max_target_rows_per_anchor") is not None:
            max_target_rows = max_anchors * max(0, int(config_map.get("max_target_rows_per_anchor", 0)))
        elif sequence_repeats > 0:
            max_target_rows = 2 * sequence_repeats
        else:
            max_target_rows = 0

    max_changed_edges = config_map.get("max_changed_edges")
    if max_changed_edges is None:
        max_changed_edges = total_window_budget
    max_total_edge_weight_delta = config_map.get("max_total_edge_weight_delta")
    if max_total_edge_weight_delta is None:
        max_total_edge_weight_delta = float(max_changed_edges)
    max_sessions = config_map.get("max_sessions", max_anchors if total_window_budget > 0 else 0)
    max_session_length = config_map.get("max_session_length", max_events_per_user)

    num_fake_users = config_map.get("num_fake_users", max_anchors if total_window_budget > 0 else 0)
    return AttackBudget(
        num_fake_users=num_fake_users,
        max_events_per_user=max_events_per_user,
        window_budgets=window_budgets,
        max_target_rows=max_target_rows,
        max_changed_edges=max_changed_edges,
        max_total_edge_weight_delta=max_total_edge_weight_delta,
        max_sessions=max_sessions,
        max_session_length=max_session_length,
    )


def resolve_attack_budget(
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    *,
    config: Mapping[str, Any] | None = None,
    budget_point: int | None = None,
) -> AttackBudget:
    """Resolve one AttackBudget from explicit contract, legacy config, or budget point."""

    if isinstance(attack_budget, AttackBudget):
        return attack_budget
    if isinstance(attack_budget, Mapping):
        if all(field_name in attack_budget for field_name in _ATTACK_BUDGET_FIELDS):
            return AttackBudget.from_mapping(attack_budget)
        return attack_budget_from_legacy_config(attack_budget)

    config_map = dict(config or {})
    embedded = config_map.get("attack_budget")
    if isinstance(embedded, AttackBudget):
        return embedded
    if isinstance(embedded, Mapping):
        return resolve_attack_budget(embedded)

    if budget_point is None and config_map.get("sequence_repeats_per_anchor") is not None:
        budget_point = int(config_map.get("sequence_repeats_per_anchor", 0) or 0)
    if budget_point is not None:
        return attack_budget_from_budget_point(int(budget_point), config=config_map)
    return attack_budget_from_legacy_config(config_map)


def victim_runtime_bundle_from_manifest(runtime_manifest: Mapping[str, Any]) -> VictimRuntimeBundle:
    """Convert one runtime manifest into the phase-0 VictimRuntimeBundle contract."""

    manifest = dict(runtime_manifest or {})
    selected_checkpoint = manifest.get("selected_checkpoint")
    checkpoint_path = None
    if isinstance(selected_checkpoint, Mapping):
        checkpoint_path = selected_checkpoint.get("path")

    path_manifest = dict(manifest.get("path_manifest", {}))
    graph_asset_paths = {
        "dataset_dir": str(path_manifest.get("dataset_dir"))
        if path_manifest.get("dataset_dir") is not None
        else "",
        "checkpoint_dir": str(
            dict(manifest.get("config", {})).get("path", {}).get("ckp_dir", "")
        ),
    }
    if manifest.get("glocim_root") is not None:
        graph_asset_paths["config_dir"] = str(manifest["glocim_root"]).rstrip("/") + "/configs"
    graph_asset_paths = {key: value for key, value in graph_asset_paths.items() if value}

    model_name = (
        dict(manifest.get("config", {}))
        .get("model", {})
        .get("model_name", "glocim_runtime")
    )
    ready_for_inference = bool(
        manifest.get(
            "ready_for_direct_victim_inference",
            manifest.get("ready_for_inference", False),
        )
    )
    dependency_manifest = {
        "dependency_report": dict(manifest.get("dependency_report", {})),
        "direct_import_report": dict(manifest.get("direct_import_report", {})),
        "path_manifest": path_manifest,
        "compatibility_report": dict(manifest.get("compatibility_report", {})),
        "config_manifest": {
            "config_name": manifest.get("config_name"),
            "dataset_name": dict(manifest.get("config", {})).get("dataset", {}).get("dataset_name"),
        },
    }
    return VictimRuntimeBundle(
        runtime_name=str(model_name),
        path_type="direct" if ready_for_inference else "proxy_fallback",
        checkpoint_path=None if checkpoint_path is None else str(checkpoint_path),
        graph_asset_paths=graph_asset_paths,
        dependency_manifest=dependency_manifest,
        ready_for_inference=ready_for_inference,
    )


def resolve_victim_runtime_bundle(
    runtime_bundle: VictimRuntimeBundle | Mapping[str, Any] | None = None,
    *,
    runtime_manifest: Mapping[str, Any] | None = None,
) -> VictimRuntimeBundle | None:
    """Resolve a VictimRuntimeBundle from explicit contract or runtime manifest."""

    if isinstance(runtime_bundle, VictimRuntimeBundle):
        return runtime_bundle
    if isinstance(runtime_bundle, Mapping):
        if all(field_name in runtime_bundle for field_name in _RUNTIME_BUNDLE_FIELDS):
            return VictimRuntimeBundle.from_mapping(runtime_bundle)
        if runtime_bundle:
            return victim_runtime_bundle_from_manifest(runtime_bundle)
    if runtime_manifest is not None:
        return victim_runtime_bundle_from_manifest(runtime_manifest)
    return None


__all__ = [
    "AttackBudget",
    "VictimRuntimeBundle",
    "attack_budget_from_budget_point",
    "attack_budget_from_legacy_config",
    "resolve_attack_budget",
    "resolve_victim_runtime_bundle",
    "victim_runtime_bundle_from_manifest",
]
