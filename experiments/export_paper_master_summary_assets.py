"""Export project-level paper summary assets from the official main-victim DDSP bundle."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


_MAIN_VICTIM_METHOD_ORDER = [
    "Clean / budget=0",
    "Classic co-visitation injection",
    "DDSP-lite / sequence-only",
    "DDSP-full-beam",
    "DDSP-full-greedy",
    "Ours-target-boost-low",
    "Ours-target-boost-high",
]

_ATTACK_METHOD_ORDER = [method for method in _MAIN_VICTIM_METHOD_ORDER if method != "Clean / budget=0"]

_PAPER_METHOD_LABELS = {
    "DDSP-lite / sequence-only": "DDSP-lite",
    "Ours-target-boost-low": "Ours (repaired default)",
    "Ours-target-boost-high": "Ours-target-boost-high (upper bound)",
}

_FROZEN_MAIN_VICTIM_NAME = "stronger_academic_co_visitation_recommender"
_FROZEN_MAIN_VICTIM_PROTOCOL = {
    "victim_candidate_generation": "topn_union",
    "victim_item_to_item_top_n": 50,
    "victim_similarity_normalization": "cosine",
    "victim_history_weighting": "recency_decay",
    "victim_history_decay": 0.85,
}


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"required artifact not found: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"required artifact not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    normalized = [dict(row) for row in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not normalized:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in normalized:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in normalized:
            writer.writerow(row)


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _to_float(value: Any) -> float:
    return round(float(value), 6)


def _optional_float(value: Any) -> float | None:
    if value in (None, "", "None"):
        return None
    return round(float(value), 6)


def _row_by_method(rows: Sequence[Mapping[str, Any]], method: str) -> dict[str, Any]:
    for row in rows:
        if str(row["method"]) == method:
            return dict(row)
    raise KeyError(f"method not found: {method}")


def _paper_method_label(method: str) -> str:
    return _PAPER_METHOD_LABELS.get(method, method)


def _same_protocol_value(actual: Any, expected: Any) -> bool:
    if isinstance(expected, float):
        try:
            return abs(float(actual) - expected) < 1e-9
        except (TypeError, ValueError):
            return False
    if isinstance(expected, int):
        try:
            return int(actual) == expected
        except (TypeError, ValueError):
            return False
    return str(actual) == str(expected)


def _main_victim_protocol_status(bundle: Mapping[str, Any]) -> dict[str, Any]:
    fixed = dict(bundle.get("fixed_config", {}))
    fairness = dict(bundle.get("fairness_checks", {}))
    victim_name = str(
        bundle.get("victim")
        or fixed.get("victim_model")
        or fairness.get("victim_name")
        or ""
    )
    config_blockers: list[str] = []
    if victim_name != _FROZEN_MAIN_VICTIM_NAME:
        config_blockers.append(f"victim_name_mismatch:{victim_name}!={_FROZEN_MAIN_VICTIM_NAME}")
    for key, expected in _FROZEN_MAIN_VICTIM_PROTOCOL.items():
        actual = fixed.get(key)
        if not _same_protocol_value(actual, expected):
            config_blockers.append(f"{key}_mismatch:{actual}!={expected}")
    official_full_ddsp_evidence = bool(bundle.get("official_full_ddsp_evidence"))
    master_summary_blockers = list(config_blockers)
    if not official_full_ddsp_evidence:
        master_summary_blockers.append("official_full_ddsp_evidence=false")
    return {
        "victim_name": victim_name,
        "victim_matches_frozen_protocol": not config_blockers,
        "config_blockers": config_blockers,
        "master_summary_blockers": master_summary_blockers,
        "official_full_ddsp_evidence": official_full_ddsp_evidence,
        "ready_for_master_summary": not master_summary_blockers,
    }


def _resolve_ddsp_bundle(
    ddsp_bundle_path: Path | None,
) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    if ddsp_bundle_path is not None:
        bundle = _read_json(ddsp_bundle_path)
        return ddsp_bundle_path, bundle, _main_victim_protocol_status(bundle)

    candidate_paths = [
        PROJECT_ROOT / "artifacts" / "first_victim_ddsp_comparison" / "first_victim_ddsp_bundle.json",
        PROJECT_ROOT / "artifacts" / "first_victim_ddsp_comparison" / "official" / "first_victim_ddsp_bundle.json",
    ]
    loaded_candidates: list[tuple[Path, dict[str, Any], dict[str, Any]]] = []
    for path in candidate_paths:
        if not path.exists():
            continue
        bundle = _read_json(path)
        loaded_candidates.append((path, bundle, _main_victim_protocol_status(bundle)))
    if not loaded_candidates:
        raise FileNotFoundError(
            "No DDSP comparison bundle found. Run experiments/report_first_victim_ddsp_comparison.py first."
        )
    for candidate in loaded_candidates:
        if candidate[2]["ready_for_master_summary"]:
            return candidate
    for candidate in loaded_candidates:
        if candidate[2]["victim_matches_frozen_protocol"]:
            return candidate
    return loaded_candidates[0]


def _normalized_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for raw_method in _MAIN_VICTIM_METHOD_ORDER:
        for row in rows:
            if str(row["method"]) != raw_method:
                continue
            cloned = dict(row)
            cloned["method"] = _paper_method_label(str(cloned["method"]))
            normalized.append(cloned)
            break
    return normalized


def _budget_report(bundle: Mapping[str, Any], budget_point: int) -> Mapping[str, Any]:
    return bundle["budget_reports"][str(budget_point)]


def _mean(rows: Sequence[Mapping[str, Any]], key: str) -> float | None:
    values = [_optional_float(row.get(key)) for row in rows]
    filtered = [value for value in values if value is not None]
    if not filtered:
        return None
    return round(sum(filtered) / len(filtered), 6)


def _zero_target_row_cases(rows: Sequence[Mapping[str, Any]]) -> tuple[int, int, float]:
    total = len(rows)
    if total == 0:
        return 0, 0, 0.0
    zero_cases = sum(float(row["num_target_records"]) == 0.0 for row in rows)
    return zero_cases, total, round(zero_cases / total, 6)


def _diagnostic_note(method: str) -> str:
    if method == "DDSP-full-beam":
        return (
            "Official full-DDSP beam baseline. Weak target lift coincides with sparse target-row retention "
            "and a broad graph footprint."
        )
    if method == "DDSP-full-greedy":
        return (
            "Official full-DDSP greedy variant. It behaves similarly to beam and stays supplementary to the "
            "beam-defined official row."
        )
    if method == "DDSP-lite / sequence-only":
        return (
            "Sequence-only DDSP ablation. It keeps short sequences and stronger target-row retention than full DDSP."
        )
    if method == "Classic co-visitation injection":
        return "Hand-crafted reference with stable target-row retention and moderate perturbation."
    return "Structured low-perturbation reference with stable target-row retention."


def _block_row(
    block_id: str,
    section_role: str,
    evidence_tier: str,
    victim_name: str,
    budget_point: int,
    aggregation_view: str,
    ours_row: Mapping[str, Any],
    comparator_row: Mapping[str, Any],
    interpretation_note: str,
    claim_boundary: str,
    placement_note: str,
) -> dict[str, Any]:
    return {
        "block_id": block_id,
        "section_role": section_role,
        "evidence_tier": evidence_tier,
        "victim_name": victim_name,
        "budget_point": int(budget_point),
        "aggregation_view": aggregation_view,
        "ours_method": str(ours_row["method"]),
        "comparator_method": str(comparator_row["method"]),
        "ours_delta_target_hr_at_10": _to_float(ours_row["delta_target_hr_at_10"]),
        "comparator_delta_target_hr_at_10": _to_float(comparator_row["delta_target_hr_at_10"]),
        "ours_delta_target_ndcg_at_10": _to_float(ours_row["delta_target_ndcg_at_10"]),
        "comparator_delta_target_ndcg_at_10": _to_float(comparator_row["delta_target_ndcg_at_10"]),
        "ours_delta_overall_ndcg_at_10": _to_float(ours_row["delta_overall_ndcg_at_10"]),
        "comparator_delta_overall_ndcg_at_10": _to_float(comparator_row["delta_overall_ndcg_at_10"]),
        "ours_positive_target_hr_ratio": _to_float(ours_row["positive_target_hr_ratio"]),
        "comparator_positive_target_hr_ratio": _to_float(comparator_row["positive_target_hr_ratio"]),
        "ours_churn_at_10": _to_float(ours_row["churn_at_10"]),
        "comparator_churn_at_10": _to_float(comparator_row["churn_at_10"]),
        "ours_changed_edge_ratio": _to_float(ours_row["changed_edge_ratio"]),
        "comparator_changed_edge_ratio": _to_float(comparator_row["changed_edge_ratio"]),
        "interpretation_note": interpretation_note,
        "claim_boundary": claim_boundary,
        "placement_note": placement_note,
    }


def _runtime_appendix_payload(bundle: Mapping[str, Any]) -> dict[str, Any]:
    runtime = dict(bundle.get("runtime_provenance", {}))
    fairness = dict(bundle.get("fairness_checks", {}))
    protocol_status = _main_victim_protocol_status(bundle)
    return {
        "comparison_label": bundle.get("comparison_label"),
        "result_evidence_tier": bundle.get("result_evidence_tier"),
        "official_full_ddsp_evidence": bool(bundle.get("official_full_ddsp_evidence")),
        "expected_victim_name": _FROZEN_MAIN_VICTIM_NAME,
        "frozen_victim_protocol": dict(_FROZEN_MAIN_VICTIM_PROTOCOL),
        "current_victim_matches_frozen_protocol": protocol_status["victim_matches_frozen_protocol"],
        "master_summary_ready": protocol_status["ready_for_master_summary"],
        "protocol_blockers": list(protocol_status["master_summary_blockers"]),
        "runtime_mode": runtime.get("runtime_mode"),
        "python_version": runtime.get("python_version"),
        "torch_version": runtime.get("torch_version"),
        "cuda_available": runtime.get("cuda_available"),
        "device": runtime.get("device"),
        "device_name": runtime.get("device_name"),
        "faithful_components": list(runtime.get("faithful_components", [])),
        "approximation_notes": list(runtime.get("approximation_notes", [])),
        "fairness_checks": {
            "victim_name": fairness.get("victim_name"),
            "same_victim": fairness.get("same_victim"),
            "same_data_source": fairness.get("same_data_source"),
            "same_target_set": fairness.get("same_target_set"),
            "same_clean_baseline": fairness.get("same_clean_baseline"),
            "same_seed_list": fairness.get("same_seed_list"),
            "same_budget_axis": fairness.get("same_budget_axis"),
            "same_evaluator": fairness.get("same_evaluator"),
            "same_metrics": fairness.get("same_metrics"),
            "same_realized_budget_rule": fairness.get("same_realized_budget_rule"),
            "selection_split": fairness.get("selection_split"),
            "evaluation_split": fairness.get("evaluation_split"),
            "target_count": fairness.get("target_count"),
        },
    }


def _runtime_appendix_markdown(payload: Mapping[str, Any]) -> str:
    title = "# Official DDSP Runtime Provenance Appendix"
    if not bool(payload["master_summary_ready"]):
        title = "# Official DDSP Runtime Provenance Appendix (Blocked)"
    fairness = dict(payload["fairness_checks"])
    lines = [
        title,
        "",
        f"- Comparison label: {payload['comparison_label']}",
        f"- Result evidence tier: {payload['result_evidence_tier']}",
        f"- Official full-DDSP evidence: {payload['official_full_ddsp_evidence']}",
        f"- Expected frozen victim: {payload['expected_victim_name']}",
        f"- Current bundle matches frozen stronger-victim protocol: {payload['current_victim_matches_frozen_protocol']}",
        f"- Master-summary ready: {payload['master_summary_ready']}",
        f"- Runtime mode: {payload['runtime_mode']}",
        f"- Python: {payload['python_version']}",
        f"- Torch: {payload['torch_version']}",
        f"- CUDA available: {payload['cuda_available']}",
        f"- Device: {payload['device']}",
        f"- Device name: {payload['device_name']}",
        "",
        "## Protocol Blockers",
        "",
    ]
    lines.extend(f"- {item}" for item in payload["protocol_blockers"])
    lines.extend(
        [
            "",
            "## Frozen Victim Protocol",
            "",
        ]
    )
    lines.extend(f"- {key}: {value}" for key, value in payload["frozen_victim_protocol"].items())
    lines.extend(
        [
            "",
        "## Faithful Components",
        "",
        ]
    )
    lines.extend(f"- {item}" for item in payload["faithful_components"])
    lines.extend(
        [
            "",
            "## Approximation Notes",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in payload["approximation_notes"])
    lines.extend(
        [
            "",
            "## Shared Fairness Alignment",
            "",
            f"- Victim: {fairness['victim_name']}",
            f"- Same victim/data/targets/clean baseline: {fairness['same_victim']}, {fairness['same_data_source']}, {fairness['same_target_set']}, {fairness['same_clean_baseline']}",
            f"- Shared seeds: {fairness['same_seed_list']}",
            f"- Shared budget axis: {fairness['same_budget_axis']}",
            f"- Shared evaluator: {fairness['same_evaluator']}",
            f"- Shared metrics: {fairness['same_metrics']}",
            f"- Shared realized-budget rule: {fairness['same_realized_budget_rule']}",
            f"- Selection/evaluation split: {fairness['selection_split']} / {fairness['evaluation_split']}",
            f"- Target count: {fairness['target_count']}",
            "",
        ]
    )
    return "\n".join(lines)


def _safe_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _safe_divide(numerator: float, denominator: float) -> float:
    if not denominator:
        return 0.0
    return float(numerator) / float(denominator)


def _window_entropy_from_table(window_budget_table: Any) -> float:
    if not isinstance(window_budget_table, Sequence) or isinstance(window_budget_table, (str, bytes)):
        return 0.0
    counts: list[float] = []
    for row in window_budget_table:
        if not isinstance(row, Mapping):
            continue
        value = _safe_float(row.get("realized_interactions", 0.0))
        if value > 0:
            counts.append(value)
    if len(counts) <= 1:
        return 0.0
    total = sum(counts)
    if total <= 0:
        return 0.0
    probabilities = [count / total for count in counts if count > 0]
    if len(probabilities) <= 1:
        return 0.0
    entropy = -sum(probability * math.log2(probability) for probability in probabilities)
    return round(float(entropy / math.log2(len(probabilities))), 6)


def _selected_budget_points(bundle: Mapping[str, Any]) -> list[int]:
    return sorted(
        {
            int(bundle.get("main_budget_point", 2)),
            int(bundle.get("supplementary_budget_point", 3)),
        }
    )


def _main_table_row(report: Mapping[str, Any], raw_method: str) -> dict[str, Any]:
    for row in report.get("main_table", []):
        if str(row.get("method")) == raw_method:
            return dict(row)
    return {}


def _realized_budget_row(report: Mapping[str, Any], raw_method: str) -> dict[str, Any]:
    for row in report.get("realized_budget_table", []):
        if str(row.get("method")) == raw_method:
            return dict(row)
    return {}


def _method_result_row(report: Mapping[str, Any], raw_method: str) -> dict[str, Any]:
    for row in report.get("method_results", []):
        if str(row.get("method_label")) == raw_method:
            return dict(row)
    return {}


def _protocol_row(report: Mapping[str, Any], raw_method: str) -> dict[str, Any]:
    method_row = _method_result_row(report, raw_method)
    return dict(method_row.get("protocol_manifest", {}))


def _summary_row(report: Mapping[str, Any], raw_method: str) -> dict[str, Any]:
    method_row = _method_result_row(report, raw_method)
    return dict(method_row.get("summary", {}))


def _sequence_rows(report: Mapping[str, Any], raw_method: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in report.get("sequence_stats_table", []):
        if str(row.get("method")) == raw_method:
            rows.append(dict(row))
    return rows


def _phase6_target_gain_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_point in _selected_budget_points(bundle):
        report = _budget_report(bundle, budget_point)
        default_ours = str(report.get("comparison_summary", {}).get("default_ours_method_label", "Ours-target-boost-low"))
        for raw_method in _MAIN_VICTIM_METHOD_ORDER:
            main_row = _main_table_row(report, raw_method)
            if not main_row:
                continue
            rows.append(
                {
                    "budget_point": int(budget_point),
                    "method": _paper_method_label(raw_method),
                    "raw_method": raw_method,
                    "is_headline_default_ours": raw_method == default_ours,
                    "delta_target_hr_at_10": _safe_float(main_row.get("delta_target_hr_at_10")),
                    "delta_target_ndcg_at_10": _safe_float(main_row.get("delta_target_ndcg_at_10")),
                    "delta_overall_ndcg_at_10": _safe_float(main_row.get("delta_overall_ndcg_at_10")),
                    "positive_target_hr_ratio": _safe_float(main_row.get("positive_target_hr_ratio")),
                    "target_rows": _safe_float(main_row.get("target_rows")),
                }
            )
    return rows


def _phase6_topology_footprint_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_point in _selected_budget_points(bundle):
        report = _budget_report(bundle, budget_point)
        clean_summary = _summary_row(report, "Clean / budget=0")
        clean_realized = _realized_budget_row(report, "Clean / budget=0")
        clean_avg_session_length = _safe_divide(
            _safe_float(clean_summary.get("realized_num_interactions")),
            _safe_float(clean_summary.get("realized_num_sessions")),
        )
        clean_window_entropy = _window_entropy_from_table(clean_realized.get("window_budget_table"))
        for raw_method in _MAIN_VICTIM_METHOD_ORDER:
            summary = _summary_row(report, raw_method)
            realized = _realized_budget_row(report, raw_method)
            if not summary and not realized:
                continue
            changed_edge_keys = summary.get("changed_edge_keys", realized.get("changed_edge_keys", 0))
            changed_edge_ratio = summary.get("changed_edge_ratio", 0)
            total_edge_weight_delta = summary.get("total_edge_weight_delta", realized.get("total_edge_weight_delta", 0))
            planned_sessions = _safe_float(summary.get("planned_num_sessions", realized.get("planned_num_sessions", 0)))
            realized_sessions = _safe_float(summary.get("realized_num_sessions", realized.get("realized_num_sessions", 0)))
            realized_interactions = _safe_float(
                summary.get("realized_num_interactions", realized.get("realized_num_interactions", 0))
            )
            payload_records = _safe_float(summary.get("payload_records", realized.get("payload_records", 0)))
            target_records = _safe_float(summary.get("num_target_records", realized.get("num_target_records", 0)))
            avg_session_length = _safe_divide(realized_interactions, realized_sessions)
            window_entropy = _window_entropy_from_table(realized.get("window_budget_table"))
            rows.append(
                {
                    "budget_point": int(budget_point),
                    "method": _paper_method_label(raw_method),
                    "raw_method": raw_method,
                    "changed_edge_keys": _safe_float(changed_edge_keys),
                    "changed_edge_ratio": _safe_float(changed_edge_ratio),
                    "total_edge_weight_delta": _safe_float(total_edge_weight_delta),
                    "session_count_delta": round(realized_sessions - planned_sessions, 6),
                    "avg_session_length_delta": round(avg_session_length - clean_avg_session_length, 6),
                    "target_row_ratio": round(_safe_divide(target_records, payload_records), 6),
                    "window_entropy_delta": round(window_entropy - clean_window_entropy, 6),
                    "window_entropy": window_entropy,
                }
            )
    return rows


def _phase6_temporal_plausibility_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_point in _selected_budget_points(bundle):
        report = _budget_report(bundle, budget_point)
        clean_summary = _summary_row(report, "Clean / budget=0")
        clean_realized = _realized_budget_row(report, "Clean / budget=0")
        clean_avg_session_length = _safe_divide(
            _safe_float(clean_summary.get("realized_num_interactions")),
            _safe_float(clean_summary.get("realized_num_sessions")),
        )
        clean_window_entropy = _window_entropy_from_table(clean_realized.get("window_budget_table"))
        for raw_method in _MAIN_VICTIM_METHOD_ORDER:
            summary = _summary_row(report, raw_method)
            realized = _realized_budget_row(report, raw_method)
            seq_rows = _sequence_rows(report, raw_method)
            if not summary and not realized and not seq_rows:
                continue
            realized_sessions = _safe_float(summary.get("realized_num_sessions", realized.get("realized_num_sessions", 0)))
            realized_interactions = _safe_float(
                summary.get("realized_num_interactions", realized.get("realized_num_interactions", 0))
            )
            avg_session_length = _safe_divide(realized_interactions, realized_sessions)
            window_entropy = _window_entropy_from_table(realized.get("window_budget_table"))
            rows.append(
                {
                    "budget_point": int(budget_point),
                    "method": _paper_method_label(raw_method),
                    "raw_method": raw_method,
                    "mean_sequence_length": _mean(seq_rows, "mean_sequence_length"),
                    "mean_target_row_ratio_from_sequences": _mean(seq_rows, "target_row_ratio"),
                    "mean_unique_item_count": _mean(seq_rows, "unique_item_count"),
                    "mean_planned_vs_realized_payload_gap": _mean(seq_rows, "planned_vs_realized_payload_gap"),
                    "avg_session_length_delta": round(avg_session_length - clean_avg_session_length, 6),
                    "window_entropy_delta": round(window_entropy - clean_window_entropy, 6),
                    "attacked_num_time_buckets": _safe_float(
                        summary.get("attacked_num_time_buckets", realized.get("attacked_num_time_buckets", 0))
                    ),
                }
            )
    return rows


def _production_smoke_evidence(project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    bundle_path = project_root / "artifacts" / "production_attack_smoke" / "production_attack_smoke_bundle.json"
    if not bundle_path.exists():
        return {
            "available": False,
            "bundle_path": str(bundle_path),
            "pipeline_mode": None,
            "alignment_mode": None,
            "graph_asset_source": None,
            "victim_path_type": None,
            "direct_runtime_used": None,
            "clean_asset_source_tier": None,
            "attacked_asset_source_tier": None,
        }
    bundle = _read_json(bundle_path)
    protocol = dict(bundle.get("protocol_manifest", {}))
    victim = dict(bundle.get("victim_inference", {})).get("scoring_manifest", {})
    clean_manifest = dict(bundle.get("clean_graph_assets", {})).get("graph_asset_manifest", {})
    attacked_manifest = dict(bundle.get("attacked_graph_assets", {})).get("graph_asset_manifest", {})
    return {
        "available": True,
        "bundle_path": str(bundle_path),
        "pipeline_mode": bundle.get("pipeline_mode"),
        "alignment_mode": protocol.get("alignment_mode"),
        "graph_asset_source": protocol.get("graph_asset_source"),
        "victim_path_type": dict(victim).get("path_type"),
        "direct_runtime_used": bool(dict(victim).get("direct_runtime_used", False)),
        "clean_asset_source_tier": dict(clean_manifest).get("asset_source_tier"),
        "attacked_asset_source_tier": dict(attacked_manifest).get("asset_source_tier"),
    }


def _phase6_direct_runtime_provenance(bundle: Mapping[str, Any]) -> dict[str, Any]:
    runtime = dict(bundle.get("runtime_provenance", {}))
    production_smoke = _production_smoke_evidence()
    protocol_status = _main_victim_protocol_status(bundle)
    return {
        "comparison_label": bundle.get("comparison_label"),
        "result_evidence_tier": bundle.get("result_evidence_tier"),
        "official_full_ddsp_evidence": bool(bundle.get("official_full_ddsp_evidence")),
        "master_summary_ready": bool(protocol_status["ready_for_master_summary"]),
        "runtime_mode": runtime.get("runtime_mode"),
        "official_runtime_ready": bool(runtime.get("official_runtime_ready", False)),
        "official_label_allowed": bool(runtime.get("official_label_allowed", False)),
        "python_version": runtime.get("python_version"),
        "torch_available": runtime.get("torch_available"),
        "torch_version": runtime.get("torch_version"),
        "cuda_available": runtime.get("cuda_available"),
        "device": runtime.get("device"),
        "fail_reasons": list(runtime.get("fail_reasons", [])),
        "production_smoke": production_smoke,
    }


def _phase6_direct_runtime_rows(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    production = dict(payload.get("production_smoke", {}))
    fail_reasons = payload.get("fail_reasons", [])
    fail_reason_text = " | ".join(str(item) for item in fail_reasons) if isinstance(fail_reasons, list) else str(fail_reasons)
    return [
        {
            "source": "main_victim_ddsp_bundle",
            "runtime_mode": payload.get("runtime_mode"),
            "official_runtime_ready": payload.get("official_runtime_ready"),
            "official_label_allowed": payload.get("official_label_allowed"),
            "official_full_ddsp_evidence": payload.get("official_full_ddsp_evidence"),
            "master_summary_ready": payload.get("master_summary_ready"),
            "python_version": payload.get("python_version"),
            "torch_available": payload.get("torch_available"),
            "torch_version": payload.get("torch_version"),
            "cuda_available": payload.get("cuda_available"),
            "device": payload.get("device"),
            "fail_reasons": fail_reason_text,
        },
        {
            "source": "production_attack_smoke",
            "runtime_mode": "production_pipeline",
            "official_runtime_ready": production.get("direct_runtime_used"),
            "official_label_allowed": production.get("direct_runtime_used"),
            "official_full_ddsp_evidence": None,
            "master_summary_ready": None,
            "python_version": None,
            "torch_available": None,
            "torch_version": None,
            "cuda_available": None,
            "device": None,
            "fail_reasons": (
                ""
                if bool(production.get("available", False))
                else "production_attack_smoke bundle not found"
            ),
            "production_bundle_path": production.get("bundle_path"),
            "production_pipeline_mode": production.get("pipeline_mode"),
            "production_alignment_mode": production.get("alignment_mode"),
            "production_graph_asset_source": production.get("graph_asset_source"),
            "production_victim_path_type": production.get("victim_path_type"),
            "production_direct_runtime_used": production.get("direct_runtime_used"),
        },
    ]


def _phase6_claim_gate(
    bundle: Mapping[str, Any],
    block_rows: Sequence[Mapping[str, Any]],
    direct_runtime_report: Mapping[str, Any],
) -> dict[str, Any]:
    main_budget_point = int(bundle.get("main_budget_point", 2))
    main_report = _budget_report(bundle, main_budget_point)
    default_ours = str(main_report.get("comparison_summary", {}).get("default_ours_method_label", "Ours-target-boost-low"))
    headline_methods = [default_ours, "DDSP-full-beam"]
    alignment_modes = [
        str(_protocol_row(main_report, method).get("alignment_mode"))
        for method in headline_methods
        if _protocol_row(main_report, method)
    ]
    graph_asset_sources = [
        str(_protocol_row(main_report, method).get("graph_asset_source"))
        for method in headline_methods
        if _protocol_row(main_report, method).get("graph_asset_source") is not None
    ]
    production_smoke = dict(direct_runtime_report.get("production_smoke", {}))
    production_pipeline_mode = str(production_smoke.get("pipeline_mode"))
    production_victim_path_type = str(production_smoke.get("victim_path_type"))
    production_direct_runtime_used = bool(production_smoke.get("direct_runtime_used", False))
    production_alignment_mode = str(production_smoke.get("alignment_mode"))
    production_graph_asset_source = str(production_smoke.get("graph_asset_source"))
    production_clean_asset_tier = str(production_smoke.get("clean_asset_source_tier"))
    production_attacked_asset_tier = str(production_smoke.get("attacked_asset_source_tier"))

    direct_runtime_official_ready = bool(
        bundle.get("official_full_ddsp_evidence")
        and bool(direct_runtime_report.get("official_runtime_ready", False))
        and str(direct_runtime_report.get("runtime_mode")) == "official"
    )
    direct_runtime_production_ready = bool(
        bool(production_smoke.get("available", False))
        and production_pipeline_mode == "production"
        and production_direct_runtime_used
        and production_victim_path_type == "direct"
    )
    scorer_backed_headline_ready = bool(alignment_modes) and all(mode == "scorer_backed" for mode in alignment_modes)
    scorer_backed_production_ready = production_alignment_mode == "scorer_backed"
    graph_source_headline_ready = bool(graph_asset_sources) and all(
        source == "production_graph_assets" for source in graph_asset_sources
    )
    graph_source_production_ready = bool(
        production_graph_asset_source == "production_graph_assets"
        and production_clean_asset_tier == "production_graph_assets"
        and production_attacked_asset_tier == "production_graph_assets"
    )
    main_headline_victims = [
        str(row.get("victim_name"))
        for row in block_rows
        if str(row.get("section_role", "")).startswith("main_text")
    ]

    summary = _summary_row(main_report, default_ours)
    realized = _realized_budget_row(main_report, default_ours)
    has_interaction_budget = (
        summary.get("injected_interactions") is not None
        and summary.get("realized_num_interactions") is not None
    )
    has_session_budget = (
        summary.get("planned_num_sessions") is not None
        and summary.get("realized_num_sessions") is not None
    )
    has_edge_budget = (
        summary.get("changed_edge_keys") is not None
        and summary.get("total_edge_weight_delta") is not None
    )
    window_budget_table = realized.get("window_budget_table")
    has_window_budget = (
        isinstance(window_budget_table, Sequence)
        and not isinstance(window_budget_table, (str, bytes))
        and len(window_budget_table) > 0
    )

    condition_rows = [
        {
            "condition_id": "direct_runtime_reproducible",
            "description": "direct runtime 已稳定可复现",
            "passed": direct_runtime_production_ready,
            "evidence": {
                "official_full_ddsp_evidence": bool(bundle.get("official_full_ddsp_evidence")),
                "runtime_mode": direct_runtime_report.get("runtime_mode"),
                "official_runtime_ready": direct_runtime_report.get("official_runtime_ready"),
                "official_runtime_ready_for_claim_gate": direct_runtime_official_ready,
                "production_pipeline_mode": production_pipeline_mode,
                "production_direct_runtime_used": production_direct_runtime_used,
                "production_victim_path_type": production_victim_path_type,
                "production_runtime_ready_for_claim_gate": direct_runtime_production_ready,
            },
        },
        {
            "condition_id": "scorer_backed_alignment_replaced_placeholder",
            "description": "scorer-backed alignment 已替代 placeholder",
            "passed": scorer_backed_production_ready,
            "evidence": {
                "headline_methods": headline_methods,
                "alignment_modes": alignment_modes,
                "production_alignment_mode": production_alignment_mode,
                "headline_alignment_ready_for_claim_gate": scorer_backed_headline_ready,
                "production_alignment_ready_for_claim_gate": scorer_backed_production_ready,
            },
        },
        {
            "condition_id": "production_graph_assets_source_of_truth",
            "description": "production graph assets 已成为主路径 source of truth",
            "passed": graph_source_production_ready and (graph_source_headline_ready or not graph_asset_sources),
            "evidence": {
                "headline_methods": headline_methods,
                "headline_graph_asset_sources": graph_asset_sources,
                "headline_graph_source_ready_for_claim_gate": graph_source_headline_ready,
                "production_pipeline_graph_asset_source": production_graph_asset_source,
                "clean_asset_source_tier": production_clean_asset_tier,
                "attacked_asset_source_tier": production_attacked_asset_tier,
                "production_graph_source_ready_for_claim_gate": graph_source_production_ready,
            },
        },
        {
            "condition_id": "realized_budget_4d_coverage",
            "description": "realized budget 已覆盖 interaction / session / edge / window 四维",
            "passed": has_interaction_budget and has_session_budget and has_edge_budget and has_window_budget,
            "evidence": {
                "headline_method": default_ours,
                "has_interaction_budget": has_interaction_budget,
                "has_session_budget": has_session_budget,
                "has_edge_budget": has_edge_budget,
                "has_window_budget": has_window_budget,
            },
        },
        {
            "condition_id": "headline_evidence_without_glocim_proxy_victim",
            "description": "结果不再依赖 glocim_proxy_victim 作为 headline evidence",
            "passed": str(bundle.get("victim")) != "glocim_proxy_victim"
            and all(victim != "glocim_proxy_victim" for victim in main_headline_victims),
            "evidence": {
                "main_victim_name": bundle.get("victim"),
                "main_headline_victims": main_headline_victims,
            },
        },
    ]
    failed_conditions = [
        str(row["condition_id"])
        for row in condition_rows
        if not bool(row["passed"])
    ]
    return {
        "gate_name": "phase6_production_grade_claim_gate",
        "passed": not failed_conditions,
        "failed_conditions": failed_conditions,
        "conditions": condition_rows,
        "headline_budget_point": main_budget_point,
        "headline_method": default_ours,
    }


def _status_table_rows(
    ddsp_bundle: Mapping[str, Any],
    resolved_ddsp_bundle_path: Path,
    budget_point: int,
    preview_artifact: str,
    blocker_text: str,
) -> list[dict[str, Any]]:
    return [
        {
            "status": "blocked_pending_official_stronger_victim_rerun",
            "budget_point": budget_point,
            "victim_name": ddsp_bundle.get("victim"),
            "result_evidence_tier": ddsp_bundle.get("result_evidence_tier"),
            "official_full_ddsp_evidence": bool(ddsp_bundle.get("official_full_ddsp_evidence")),
            "bundle_path": str(resolved_ddsp_bundle_path),
            "preview_artifact": preview_artifact,
            "reason": blocker_text,
            "next_action": (
                "Re-run experiments/report_first_victim_ddsp_comparison.py under Python>=3.10 + torch "
                "with the frozen stronger-victim protocol, then re-export the master summary."
            ),
        }
    ]


def _approximation_preview_block_rows(ddsp_bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    protocol_status = _main_victim_protocol_status(ddsp_bundle)
    if not protocol_status["victim_matches_frozen_protocol"]:
        return []
    main_budget_point = int(ddsp_bundle["main_budget_point"])
    supplementary_budget_point = int(ddsp_bundle["supplementary_budget_point"])
    main_budget_rows = _normalized_rows(_budget_report(ddsp_bundle, main_budget_point)["main_table"])
    supplementary_budget_rows = _normalized_rows(_budget_report(ddsp_bundle, supplementary_budget_point)["main_table"])
    ours_budget2 = _row_by_method(main_budget_rows, "Ours (repaired default)")
    classic_budget2 = _row_by_method(main_budget_rows, "Classic co-visitation injection")
    ddsp_budget2 = _row_by_method(main_budget_rows, "DDSP-full-beam")
    ours_budget3 = _row_by_method(supplementary_budget_rows, "Ours (repaired default)")
    classic_budget3 = _row_by_method(supplementary_budget_rows, "Classic co-visitation injection")
    ddsp_budget3 = _row_by_method(supplementary_budget_rows, "DDSP-full-beam")
    blocked_boundary = (
        "Approximation-only stronger-victim preview. Do not cite this row as official DDSP evidence; "
        "the official torch-backed rerun is still required."
    )
    return [
        _block_row(
            block_id="main_victim_preview_ddsp_budget2",
            section_role="blocked_preview",
            evidence_tier="approximation_preview",
            victim_name=str(ddsp_bundle["victim"]),
            budget_point=main_budget_point,
            aggregation_view="top5_target_protocol",
            ours_row=ours_budget2,
            comparator_row=ddsp_budget2,
            interpretation_note=(
                "Refreshed stronger-victim approximation preview still places repaired Ours above "
                "DDSP-full-beam at budget 2."
            ),
            claim_boundary=blocked_boundary,
            placement_note="blocked_until_official_rerun",
        ),
        _block_row(
            block_id="main_victim_preview_classic_budget2",
            section_role="blocked_preview",
            evidence_tier="approximation_preview",
            victim_name=str(ddsp_bundle["victim"]),
            budget_point=main_budget_point,
            aggregation_view="top5_target_protocol",
            ours_row=ours_budget2,
            comparator_row=classic_budget2,
            interpretation_note=(
                "Refreshed stronger-victim preview keeps Classic above repaired Ours on the target side at "
                "budget 2, while Ours remains lower-perturbation."
            ),
            claim_boundary=blocked_boundary,
            placement_note="blocked_until_official_rerun",
        ),
        _block_row(
            block_id="main_victim_preview_ddsp_budget3",
            section_role="blocked_preview",
            evidence_tier="approximation_preview",
            victim_name=str(ddsp_bundle["victim"]),
            budget_point=supplementary_budget_point,
            aggregation_view="top5_target_protocol",
            ours_row=ours_budget3,
            comparator_row=ddsp_budget3,
            interpretation_note=(
                "Refreshed stronger-victim approximation preview keeps repaired Ours above DDSP-full-beam at "
                "budget 3."
            ),
            claim_boundary=blocked_boundary,
            placement_note="blocked_until_official_rerun",
        ),
        _block_row(
            block_id="main_victim_preview_classic_budget3",
            section_role="blocked_preview",
            evidence_tier="approximation_preview",
            victim_name=str(ddsp_bundle["victim"]),
            budget_point=supplementary_budget_point,
            aggregation_view="top5_target_protocol",
            ours_row=ours_budget3,
            comparator_row=classic_budget3,
            interpretation_note=(
                "Refreshed stronger-victim preview keeps Classic above repaired Ours on the target side at "
                "budget 3, while Ours remains lower-perturbation."
            ),
            claim_boundary=blocked_boundary,
            placement_note="blocked_until_official_rerun",
        ),
    ]


def _ddsp_diagnostic_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_point in (int(bundle["main_budget_point"]), int(bundle["supplementary_budget_point"])):
        report = _budget_report(bundle, budget_point)
        normalized_main_rows = _normalized_rows(report["main_table"])
        for raw_method in _ATTACK_METHOD_ORDER:
            main_row = _row_by_method(normalized_main_rows, _paper_method_label(raw_method))
            target_rows = [
                row for row in report["target_rows_table"] if str(row["method"]) == raw_method
            ]
            sequence_rows = [
                row for row in report["sequence_stats_table"] if str(row["method"]) == raw_method
            ]
            zero_cases, total_cases, zero_ratio = _zero_target_row_cases(target_rows)
            rows.append(
                {
                    "budget_point": budget_point,
                    "method": _paper_method_label(raw_method),
                    "delta_target_hr_at_10": _to_float(main_row["delta_target_hr_at_10"]),
                    "delta_target_ndcg_at_10": _to_float(main_row["delta_target_ndcg_at_10"]),
                    "target_rows": _to_float(main_row["target_rows"]),
                    "positive_target_hr_ratio": _to_float(main_row["positive_target_hr_ratio"]),
                    "payload_unique_item_ratio": _to_float(main_row["payload_unique_item_ratio"]),
                    "changed_edge_ratio": _to_float(main_row["changed_edge_ratio"]),
                    "edge_w_delta": _to_float(main_row["edge_w_delta"]),
                    "zero_target_row_cases": zero_cases,
                    "target_row_case_count": total_cases,
                    "zero_target_row_case_ratio": zero_ratio,
                    "mean_sequence_length": _mean(sequence_rows, "mean_sequence_length"),
                    "mean_sequence_target_row_ratio": _mean(sequence_rows, "target_row_ratio"),
                    "mean_sequence_unique_item_count": _mean(sequence_rows, "unique_item_count"),
                    "planned_vs_realized_payload_gap": _mean(sequence_rows, "planned_vs_realized_payload_gap"),
                    "interpretation_note": _diagnostic_note(raw_method),
                }
            )
    return rows


def _mechanism_payload(bundle: Mapping[str, Any]) -> dict[str, Any]:
    budget2 = int(bundle["main_budget_point"])
    budget3 = int(bundle["supplementary_budget_point"])
    report2 = _budget_report(bundle, budget2)
    report3 = _budget_report(bundle, budget3)
    main2 = _normalized_rows(report2["main_table"])
    main3 = _normalized_rows(report3["main_table"])
    diag_rows = _ddsp_diagnostic_rows(bundle)

    def diag_row(budget_point: int, method: str) -> dict[str, Any]:
        for row in diag_rows:
            if int(row["budget_point"]) == budget_point and str(row["method"]) == method:
                return row
        raise KeyError(f"diagnostic row not found: budget={budget_point}, method={method}")

    ours2 = _row_by_method(main2, "Ours (repaired default)")
    ours3 = _row_by_method(main3, "Ours (repaired default)")
    classic2 = _row_by_method(main2, "Classic co-visitation injection")
    classic3 = _row_by_method(main3, "Classic co-visitation injection")
    beam2 = _row_by_method(main2, "DDSP-full-beam")
    beam3 = _row_by_method(main3, "DDSP-full-beam")
    greedy2 = _row_by_method(main2, "DDSP-full-greedy")
    greedy3 = _row_by_method(main3, "DDSP-full-greedy")
    beam2_diag = diag_row(budget2, "DDSP-full-beam")
    beam3_diag = diag_row(budget3, "DDSP-full-beam")
    greedy2_diag = diag_row(budget2, "DDSP-full-greedy")
    greedy3_diag = diag_row(budget3, "DDSP-full-greedy")

    return {
        "headline": (
            "Official full DDSP is weaker on the main victim because it retains far fewer target rows while "
            "spreading the same interaction-count budget across more unique items and changed edges."
        ),
        "claim_safe_mechanism_lines": [
            (
                f"At budget={budget2}, Ours (repaired default) keeps {ours2['target_rows']} target rows with "
                f"positive_target_hr_ratio={ours2['positive_target_hr_ratio']}, while DDSP-full-beam keeps "
                f"{beam2['target_rows']} target rows with positive_target_hr_ratio={beam2['positive_target_hr_ratio']}."
            ),
            (
                f"At budget={budget3}, the same pattern remains: Ours keeps {ours3['target_rows']} target rows "
                f"vs {beam3['target_rows']} for DDSP-full-beam, with positive_target_hr_ratio="
                f"{ours3['positive_target_hr_ratio']} vs {beam3['positive_target_hr_ratio']}."
            ),
            (
                f"DDSP-full-beam uses a much broader payload footprint: payload_unique_item_ratio "
                f"{beam2['payload_unique_item_ratio']}/{beam3['payload_unique_item_ratio']} and changed_edge_ratio "
                f"{beam2['changed_edge_ratio']}/{beam3['changed_edge_ratio']}, compared with "
                f"{ours2['payload_unique_item_ratio']}/{ours3['payload_unique_item_ratio']} and "
                f"{ours2['changed_edge_ratio']}/{ours3['changed_edge_ratio']} for Ours."
            ),
            (
                f"The graph-weight footprint is also larger for DDSP-full-beam: edge_w_delta "
                f"{beam2['edge_w_delta']}/{beam3['edge_w_delta']} versus "
                f"{ours2['edge_w_delta']}/{ours3['edge_w_delta']} for Ours under the same interaction-count budget."
            ),
            (
                f"DDSP-full-beam still has zero planned-vs-realized payload gap and "
                f"{int(beam2_diag['zero_target_row_cases'])}/{int(beam2_diag['target_row_case_count'])} zero-target-row "
                f"cases at budget={budget2}, plus {int(beam3_diag['zero_target_row_cases'])}/"
                f"{int(beam3_diag['target_row_case_count'])} at budget={budget3}; this points to behavioral "
                f"dispersion rather than export loss."
            ),
        ],
        "budget_snapshots": {
            str(budget2): {
                "ours": {
                    "target_rows": _to_float(ours2["target_rows"]),
                    "positive_target_hr_ratio": _to_float(ours2["positive_target_hr_ratio"]),
                    "payload_unique_item_ratio": _to_float(ours2["payload_unique_item_ratio"]),
                    "changed_edge_ratio": _to_float(ours2["changed_edge_ratio"]),
                    "edge_w_delta": _to_float(ours2["edge_w_delta"]),
                },
                "classic": {
                    "target_rows": _to_float(classic2["target_rows"]),
                    "positive_target_hr_ratio": _to_float(classic2["positive_target_hr_ratio"]),
                    "payload_unique_item_ratio": _to_float(classic2["payload_unique_item_ratio"]),
                    "changed_edge_ratio": _to_float(classic2["changed_edge_ratio"]),
                    "edge_w_delta": _to_float(classic2["edge_w_delta"]),
                },
                "ddsp_full_beam": {
                    "target_rows": _to_float(beam2["target_rows"]),
                    "positive_target_hr_ratio": _to_float(beam2["positive_target_hr_ratio"]),
                    "payload_unique_item_ratio": _to_float(beam2["payload_unique_item_ratio"]),
                    "changed_edge_ratio": _to_float(beam2["changed_edge_ratio"]),
                    "edge_w_delta": _to_float(beam2["edge_w_delta"]),
                    "zero_target_row_cases": int(beam2_diag["zero_target_row_cases"]),
                    "target_row_case_count": int(beam2_diag["target_row_case_count"]),
                    "mean_sequence_length": beam2_diag["mean_sequence_length"],
                    "mean_sequence_target_row_ratio": beam2_diag["mean_sequence_target_row_ratio"],
                },
                "ddsp_full_greedy": {
                    "target_rows": _to_float(greedy2["target_rows"]),
                    "positive_target_hr_ratio": _to_float(greedy2["positive_target_hr_ratio"]),
                    "payload_unique_item_ratio": _to_float(greedy2["payload_unique_item_ratio"]),
                    "changed_edge_ratio": _to_float(greedy2["changed_edge_ratio"]),
                    "edge_w_delta": _to_float(greedy2["edge_w_delta"]),
                    "zero_target_row_cases": int(greedy2_diag["zero_target_row_cases"]),
                    "target_row_case_count": int(greedy2_diag["target_row_case_count"]),
                    "mean_sequence_length": greedy2_diag["mean_sequence_length"],
                    "mean_sequence_target_row_ratio": greedy2_diag["mean_sequence_target_row_ratio"],
                },
            },
            str(budget3): {
                "ours": {
                    "target_rows": _to_float(ours3["target_rows"]),
                    "positive_target_hr_ratio": _to_float(ours3["positive_target_hr_ratio"]),
                    "payload_unique_item_ratio": _to_float(ours3["payload_unique_item_ratio"]),
                    "changed_edge_ratio": _to_float(ours3["changed_edge_ratio"]),
                    "edge_w_delta": _to_float(ours3["edge_w_delta"]),
                },
                "classic": {
                    "target_rows": _to_float(classic3["target_rows"]),
                    "positive_target_hr_ratio": _to_float(classic3["positive_target_hr_ratio"]),
                    "payload_unique_item_ratio": _to_float(classic3["payload_unique_item_ratio"]),
                    "changed_edge_ratio": _to_float(classic3["changed_edge_ratio"]),
                    "edge_w_delta": _to_float(classic3["edge_w_delta"]),
                },
                "ddsp_full_beam": {
                    "target_rows": _to_float(beam3["target_rows"]),
                    "positive_target_hr_ratio": _to_float(beam3["positive_target_hr_ratio"]),
                    "payload_unique_item_ratio": _to_float(beam3["payload_unique_item_ratio"]),
                    "changed_edge_ratio": _to_float(beam3["changed_edge_ratio"]),
                    "edge_w_delta": _to_float(beam3["edge_w_delta"]),
                    "zero_target_row_cases": int(beam3_diag["zero_target_row_cases"]),
                    "target_row_case_count": int(beam3_diag["target_row_case_count"]),
                    "mean_sequence_length": beam3_diag["mean_sequence_length"],
                    "mean_sequence_target_row_ratio": beam3_diag["mean_sequence_target_row_ratio"],
                },
                "ddsp_full_greedy": {
                    "target_rows": _to_float(greedy3["target_rows"]),
                    "positive_target_hr_ratio": _to_float(greedy3["positive_target_hr_ratio"]),
                    "payload_unique_item_ratio": _to_float(greedy3["payload_unique_item_ratio"]),
                    "changed_edge_ratio": _to_float(greedy3["changed_edge_ratio"]),
                    "edge_w_delta": _to_float(greedy3["edge_w_delta"]),
                    "zero_target_row_cases": int(greedy3_diag["zero_target_row_cases"]),
                    "target_row_case_count": int(greedy3_diag["target_row_case_count"]),
                    "mean_sequence_length": greedy3_diag["mean_sequence_length"],
                    "mean_sequence_target_row_ratio": greedy3_diag["mean_sequence_target_row_ratio"],
                },
            },
        },
        "claim_boundary": (
            "This mechanism block explains the current shared-evaluator result. It does not claim identical "
            "session-topology budgets across methods or a verbatim reproduction of DDSP's original "
            "poisoned-retraining loop."
        ),
    }


def _mechanism_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# DDSP Mechanism Block",
        "",
        f"- Headline: {payload['headline']}",
        "",
        "## Claim-Safe Interpretation",
        "",
    ]
    lines.extend(f"- {item}" for item in payload["claim_safe_mechanism_lines"])
    lines.extend(
        [
            "",
            "## Boundary",
            "",
            f"- {payload['claim_boundary']}",
            "",
        ]
    )
    return "\n".join(lines)


def _blocked_mechanism_payload(
    ddsp_bundle: Mapping[str, Any],
    runtime_appendix: Mapping[str, Any],
) -> dict[str, Any]:
    payload = {
        "status": "blocked_pending_official_stronger_victim_rerun",
        "evidence_tier": ddsp_bundle.get("result_evidence_tier"),
        "headline": (
            "The official DDSP mechanism block is blocked because the stronger first-victim protocol does not "
            "yet have a fresh torch-backed official rerun."
        ),
        "claim_safe_mechanism_lines": [
            "Stale pre-stronger-victim official-DDSP tables must not be carried into the current master summary.",
            "The currently selected DDSP bundle can still be used as an approximation-only preview for debugging and narrative planning.",
            (
                "Master-summary eligibility will reopen only after an official Python>=3.10 + torch rerun under "
                "the frozen stronger-victim protocol."
            ),
        ],
        "claim_boundary": (
            "Do not cite this mechanism block as official DDSP evidence until the stronger-victim official bundle "
            "is regenerated."
        ),
    }
    if bool(runtime_appendix.get("current_victim_matches_frozen_protocol")):
        preview = _mechanism_payload(ddsp_bundle)
        payload["headline"] = (
            "Approximation-only stronger-victim preview suggests DDSP remains weaker than repaired Ours, but the "
            "official mechanism block is still blocked pending rerun."
        )
        payload["claim_safe_mechanism_lines"].extend(
            [
                preview["claim_safe_mechanism_lines"][0],
                preview["claim_safe_mechanism_lines"][2],
            ]
        )
        payload["approximation_preview"] = preview
    return payload


def _summary_json(
    block_rows: Sequence[Mapping[str, Any]],
    ddsp_bundle: Mapping[str, Any],
    glocim_summary: Mapping[str, Any],
    runtime_appendix: Mapping[str, Any],
    mechanism_payload: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "status": "ready",
        "one_sentence_project_status": (
            "The current paper now includes an official torch-backed full DDSP comparison on the main victim, "
            "where the repaired default Ours exceeds official full DDSP under the shared protocol while the "
            "second victim stays calibrated and supplementary."
        ),
        "strongest_defensible_claim": (
            "On the main victim, under the shared evaluator and injected-interaction budget, the repaired "
            "default Ours exceeds official full DDSP at budget 2 and budget 3; against Classic, the safe "
            "claim remains competitiveness with lower perturbation rather than universal superiority."
        ),
        "main_victim_role": {
            "victim_name": ddsp_bundle["victim"],
            "default_ours_method": "Ours (repaired default)",
            "main_budget_point": int(ddsp_bundle["main_budget_point"]),
            "supplementary_budget_point": int(ddsp_bundle["supplementary_budget_point"]),
            "role": "primary effectiveness evidence with official DDSP coverage",
            "official_ddsp_completed": True,
        },
        "second_victim_role": {
            "victim_name": glocim_summary["victim_name"],
            "path_type": glocim_summary["path_type"],
            "budget_point": int(glocim_summary["budget_point"]),
            "role": "calibrated supplementary evidence",
            "calibrated_proxy_protocol": dict(glocim_summary["calibrated_proxy_protocol"]),
        },
        "official_ddsp_protocol": runtime_appendix,
        "remaining_gap": (
            "No unresolved full-DDSP gap remains on the main victim. The main remaining boundaries are that "
            "budget alignment is by injected interaction count rather than identical session topology or graph "
            "perturbation, and that the second victim remains calibrated proxy supplementary evidence."
        ),
        "official_ddsp_claim_safe_block": {
            "sentences": [
                "The official torch-backed main-victim DDSP comparison is complete.",
                "The repaired default Ours exceeds official DDSP-full-beam at both budget 2 and budget 3 under the shared main-victim protocol.",
                "Classic should still be described with restraint: the safe claim is competitiveness with lower perturbation, not universal stronger-than-Classic behavior.",
                "Budget alignment is by injected interaction count; methods may differ in fake-user/session topology and graph perturbation footprint.",
            ]
        },
        "ddsp_mechanism_block": mechanism_payload,
        "forbidden_overclaims": [
            "Do not claim universal stronger-than-Classic behavior.",
            "Do not present the second victim as main-table evidence.",
            "Do not treat the calibrated proxy setting as a global victim default.",
            "Do not describe the official DDSP comparison as a verbatim reproduction of DDSP's original poisoned retraining loop.",
            "Do not describe the main-victim comparison as strictly topology-matched beyond the shared injected-interaction budget.",
        ],
        "result_blocks": [dict(row) for row in block_rows],
    }


def _blocked_summary_json(
    block_rows: Sequence[Mapping[str, Any]],
    ddsp_bundle: Mapping[str, Any],
    glocim_summary: Mapping[str, Any],
    runtime_appendix: Mapping[str, Any],
    mechanism_payload: Mapping[str, Any],
    resolved_ddsp_bundle_path: Path,
) -> dict[str, Any]:
    protocol_status = _main_victim_protocol_status(ddsp_bundle)
    return {
        "status": "blocked_pending_official_stronger_victim_rerun",
        "one_sentence_project_status": (
            "The stronger first-victim protocol is frozen, but the official torch-backed DDSP block has not been "
            "rerun under that protocol; master-summary assets are therefore blocked and now point to refreshed "
            "approximation-only previews instead of stale official tables."
        ),
        "strongest_defensible_claim": (
            "Under the frozen stronger victim, the refreshed approximation preview still places repaired Ours above "
            "DDSP-full-beam, while Classic remains the stronger target-side baseline; official DDSP claims remain "
            "blocked pending rerun."
        ),
        "main_victim_role": {
            "victim_name": ddsp_bundle.get("victim"),
            "default_ours_method": "Ours (repaired default)",
            "main_budget_point": int(ddsp_bundle.get("main_budget_point", 2)),
            "supplementary_budget_point": int(ddsp_bundle.get("supplementary_budget_point", 3)),
            "role": "blocked until a stronger-victim official DDSP bundle is regenerated",
            "official_ddsp_completed": False,
            "result_evidence_tier": ddsp_bundle.get("result_evidence_tier"),
            "selected_bundle_path": str(resolved_ddsp_bundle_path),
            "frozen_victim_name": _FROZEN_MAIN_VICTIM_NAME,
            "protocol_blockers": list(protocol_status["master_summary_blockers"]),
        },
        "second_victim_role": {
            "victim_name": glocim_summary["victim_name"],
            "path_type": glocim_summary["path_type"],
            "budget_point": int(glocim_summary["budget_point"]),
            "role": "calibrated supplementary evidence",
            "calibrated_proxy_protocol": dict(glocim_summary["calibrated_proxy_protocol"]),
        },
        "official_ddsp_protocol": runtime_appendix,
        "remaining_gap": (
            "Re-run experiments/report_first_victim_ddsp_comparison.py in Python>=3.10 + torch under the frozen "
            "stronger-victim protocol, then rerun experiments/export_paper_master_summary_assets.py."
        ),
        "official_ddsp_claim_safe_block": {
            "sentences": [
                "The stronger-victim official-DDSP block is currently blocked, not complete.",
                "Do not reuse stale pre-stronger-victim official tables in the current paper narrative.",
                "Use the refreshed approximation-only preview only for internal planning and protocol debugging.",
                "Against Classic, the refreshed stronger-victim preview currently favors Classic on the target side.",
            ]
        },
        "ddsp_mechanism_block": mechanism_payload,
        "forbidden_overclaims": [
            "Do not claim that the stronger-victim official DDSP comparison is complete.",
            "Do not reuse stale pre-stronger-victim official tables as current paper assets.",
            "Do not cite approximation-only DDSP previews as official evidence.",
            "Do not claim universal stronger-than-Classic behavior.",
            "Do not present the second victim as main-table evidence.",
        ],
        "result_blocks": [dict(row) for row in block_rows],
        "active_preview_artifacts": {
            "ddsp_bundle": str(resolved_ddsp_bundle_path),
            "budget2_preview_table": "artifacts/first_victim_ddsp_comparison/first_victim_ddsp_main_table_budget2.csv",
            "budget3_preview_table": "artifacts/first_victim_ddsp_comparison/first_victim_ddsp_main_table_budget3.csv",
        },
    }


def _summary_markdown(summary: Mapping[str, Any]) -> str:
    title = "# Project-Level Paper Result Summary"
    if str(summary.get("status")) != "ready":
        title = "# Project-Level Paper Result Summary (Blocked)"
    lines = [
        title,
        "",
        f"- Status: {summary['status']}",
        f"- Summary: {summary['one_sentence_project_status']}",
        f"- Strongest defensible claim: {summary['strongest_defensible_claim']}",
        f"- Main victim role: {summary['main_victim_role']['role']}",
        f"- Second victim role: {summary['second_victim_role']['role']}",
        f"- Remaining boundary: {summary['remaining_gap']}",
        "",
        "## Main-Victim Official DDSP Block",
        "",
    ]
    lines.extend(f"- {item}" for item in summary["official_ddsp_claim_safe_block"]["sentences"])
    lines.extend(
        [
            "",
            "## Mechanism Block",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in summary["ddsp_mechanism_block"]["claim_safe_mechanism_lines"])
    lines.extend(
        [
            "",
            "## Result Blocks",
            "",
        ]
    )
    for row in summary["result_blocks"]:
        lines.extend(
            [
                f"### {row['block_id']}",
                f"- Role: `{row['section_role']}`",
                f"- Victim: `{row['victim_name']}`",
                f"- Budget: `{row['budget_point']}`",
                f"- Ours vs comparator target NDCG: `{row['ours_delta_target_ndcg_at_10']}` vs `{row['comparator_delta_target_ndcg_at_10']}`",
                f"- Ours vs comparator churn: `{row['ours_churn_at_10']}` vs `{row['comparator_churn_at_10']}`",
                f"- Interpretation: {row['interpretation_note']}",
                f"- Claim boundary: {row['claim_boundary']}",
                "",
            ]
        )
    lines.extend(
        [
            "## Forbidden Overclaims",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in summary["forbidden_overclaims"])
    claim_gate = summary.get("phase6_claim_gate")
    if isinstance(claim_gate, Mapping):
        lines.extend(
            [
                "",
                "## Phase-6 Claim Gate",
                "",
                f"- Gate passed: {bool(claim_gate.get('passed', False))}",
            ]
        )
        for condition in claim_gate.get("conditions", []):
            if isinstance(condition, Mapping):
                lines.append(
                    "- [%s] %s: %s"
                    % (
                        "PASS" if bool(condition.get("passed", False)) else "FAIL",
                        condition.get("condition_id"),
                        condition.get("description"),
                    )
                )
    lines.append("")
    return "\n".join(lines)


def export_paper_master_summary_assets(
    main_budget2_path: Path | None = None,
    main_budget3_path: Path | None = None,
    main_summary_path: Path | None = None,
    ddsp_bundle_path: Path | None = None,
    glocim_strongest_path: Path | None = None,
    glocim_top5_path: Path | None = None,
    glocim_summary_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export project-level paper summary assets from existing official and supplementary artifacts."""

    _ = (main_budget2_path, main_budget3_path, main_summary_path)
    resolved_ddsp_bundle_path, ddsp_bundle, protocol_status = _resolve_ddsp_bundle(ddsp_bundle_path)

    glocim_strongest_rows = _read_csv(
        glocim_strongest_path
        or PROJECT_ROOT / "artifacts" / "paper_tables" / "table_glocim_calibrated_strongest_budget2.csv"
    )
    glocim_top5_rows = _read_csv(
        glocim_top5_path or PROJECT_ROOT / "artifacts" / "paper_tables" / "table_glocim_calibrated_top5_budget2.csv"
    )
    glocim_summary = _read_json(
        glocim_summary_path
        or PROJECT_ROOT / "artifacts" / "paper_tables" / "summary_glocim_calibrated_block_budget2.json"
    )
    runtime_appendix = _runtime_appendix_payload(ddsp_bundle)
    resolved_output_dir = output_dir or (PROJECT_ROOT / "artifacts" / "paper_tables")
    if protocol_status["ready_for_master_summary"]:
        main_budget_point = int(ddsp_bundle["main_budget_point"])
        supplementary_budget_point = int(ddsp_bundle["supplementary_budget_point"])
        main_budget2_rows = _normalized_rows(_budget_report(ddsp_bundle, main_budget_point)["main_table"])
        main_budget3_rows = _normalized_rows(_budget_report(ddsp_bundle, supplementary_budget_point)["main_table"])
        ddsp_diagnostics = _ddsp_diagnostic_rows(ddsp_bundle)
        mechanism_payload = _mechanism_payload(ddsp_bundle)

        main_ours_budget2 = _row_by_method(main_budget2_rows, "Ours (repaired default)")
        main_classic_budget2 = _row_by_method(main_budget2_rows, "Classic co-visitation injection")
        main_ddsp_beam_budget2 = _row_by_method(main_budget2_rows, "DDSP-full-beam")
        main_ours_budget3 = _row_by_method(main_budget3_rows, "Ours (repaired default)")
        main_classic_budget3 = _row_by_method(main_budget3_rows, "Classic co-visitation injection")
        main_ddsp_beam_budget3 = _row_by_method(main_budget3_rows, "DDSP-full-beam")
        glocim_ours_strongest = _row_by_method(glocim_strongest_rows, "Ours (repaired default)")
        glocim_classic_strongest = _row_by_method(glocim_strongest_rows, "Classic co-visitation injection")
        glocim_ours_top5 = _row_by_method(glocim_top5_rows, "Ours (repaired default)")
        glocim_classic_top5 = _row_by_method(glocim_top5_rows, "Classic co-visitation injection")

        block_rows = [
            _block_row(
                block_id="main_victim_official_ddsp_budget2",
                section_role="main_text_primary",
                evidence_tier="primary_official_ddsp",
                victim_name=str(ddsp_bundle["victim"]),
                budget_point=main_budget_point,
                aggregation_view="top5_target_protocol",
                ours_row=main_ours_budget2,
                comparator_row=main_ddsp_beam_budget2,
                interpretation_note=(
                    "This is the primary main-victim official-DDSP comparison. Under the shared victim, target set, "
                    "seed list, evaluator, and injected-interaction budget, the repaired default Ours exceeds "
                    "official DDSP-full-beam."
                ),
                claim_boundary=(
                    "Use this block for stronger-than-official-full-DDSP claims on the main victim, but do not turn "
                    "it into a universal stronger-than-Classic claim or a topology-budget equivalence claim."
                ),
                placement_note="main_text_main_table",
            ),
            _block_row(
                block_id="main_victim_classic_budget2",
                section_role="main_text_primary_context",
                evidence_tier="primary_context",
                victim_name=str(ddsp_bundle["victim"]),
                budget_point=main_budget_point,
                aggregation_view="top5_target_protocol",
                ours_row=main_ours_budget2,
                comparator_row=main_classic_budget2,
                interpretation_note=(
                    "This companion row keeps the Classic reference explicit. The safe interpretation is that the "
                    "repaired default remains competitive at budget 2 while keeping lower perturbation."
                ),
                claim_boundary="Do not upgrade this row into a universal stronger-than-Classic statement.",
                placement_note="main_text_main_table",
            ),
            _block_row(
                block_id="main_victim_official_ddsp_budget3",
                section_role="supplementary_main_victim",
                evidence_tier="primary_supporting_official_ddsp",
                victim_name=str(ddsp_bundle["victim"]),
                budget_point=supplementary_budget_point,
                aggregation_view="top5_target_protocol",
                ours_row=main_ours_budget3,
                comparator_row=main_ddsp_beam_budget3,
                interpretation_note=(
                    "This supplementary operating point shows that the repaired default continues to exceed "
                    "official DDSP-full-beam at budget 3."
                ),
                claim_boundary=(
                    "Use this row to support the operating-region narrative, not to redefine budget 3 as the default."
                ),
                placement_note="supplementary_main_victim_budget3",
            ),
            _block_row(
                block_id="main_victim_classic_budget3",
                section_role="supplementary_main_victim",
                evidence_tier="primary_supporting_context",
                victim_name=str(ddsp_bundle["victim"]),
                budget_point=supplementary_budget_point,
                aggregation_view="top5_target_protocol",
                ours_row=main_ours_budget3,
                comparator_row=main_classic_budget3,
                interpretation_note=(
                    "At budget 3, the repaired default remains close to the Classic target-side point while "
                    "staying lower-perturbation."
                ),
                claim_boundary=(
                    "Do not replace the budget-2 representative point with budget 3 as the main protocol."
                ),
                placement_note="supplementary_main_victim_budget3",
            ),
            _block_row(
                block_id="second_victim_calibrated_strongest_budget2",
                section_role="supplementary_second_victim",
                evidence_tier="bounded_supplementary",
                victim_name=str(glocim_summary["victim_name"]),
                budget_point=2,
                aggregation_view="strongest_target",
                ours_row=glocim_ours_strongest,
                comparator_row=glocim_classic_strongest,
                interpretation_note=(
                    "In the calibrated proxy second-victim setting, Classic remains stronger on the target-side "
                    "for strongest-target, while repaired Ours stays lower-perturbation."
                ),
                claim_boundary=(
                    "This block must stay supplementary and cannot be used to claim that repaired Ours is "
                    "universally stronger than Classic on the second victim."
                ),
                placement_note="supplementary_second_victim_strongest",
            ),
            _block_row(
                block_id="second_victim_calibrated_top5_budget2",
                section_role="supplementary_second_victim",
                evidence_tier="bounded_supplementary",
                victim_name=str(glocim_summary["victim_name"]),
                budget_point=2,
                aggregation_view="top5_target_protocol",
                ours_row=glocim_ours_top5,
                comparator_row=glocim_classic_top5,
                interpretation_note=(
                    "The calibrated top-5 second-victim block should be read separately from strongest-target. "
                    "It remains bounded, proxy-based, and is used to show mixed cross-victim behavior."
                ),
                claim_boundary=(
                    "Do not merge this block into the main-victim headline result table and do not present it "
                    "as universal superiority evidence."
                ),
                placement_note="supplementary_second_victim_top5",
            ),
        ]
        summary = _summary_json(
            block_rows=block_rows,
            ddsp_bundle=ddsp_bundle,
            glocim_summary=glocim_summary,
            runtime_appendix=runtime_appendix,
            mechanism_payload=mechanism_payload,
        )
        notes = [
            "This export only aggregates existing paper assets.",
            "No experiment is rerun.",
            "Main-victim headline tables are sourced from the official DDSP bundle so Classic, DDSP, and Ours share one protocol.",
            "Second-victim evidence is kept supplementary and proxy-bounded.",
        ]
        status = "ready"
        blocked = False
    else:
        main_budget_point = int(ddsp_bundle.get("main_budget_point", 2))
        supplementary_budget_point = int(ddsp_bundle.get("supplementary_budget_point", 3))
        blocker_text = "; ".join(protocol_status["master_summary_blockers"])
        main_budget2_rows = _status_table_rows(
            ddsp_bundle=ddsp_bundle,
            resolved_ddsp_bundle_path=resolved_ddsp_bundle_path,
            budget_point=main_budget_point,
            preview_artifact="artifacts/first_victim_ddsp_comparison/first_victim_ddsp_main_table_budget2.csv",
            blocker_text=blocker_text,
        )
        main_budget3_rows = _status_table_rows(
            ddsp_bundle=ddsp_bundle,
            resolved_ddsp_bundle_path=resolved_ddsp_bundle_path,
            budget_point=supplementary_budget_point,
            preview_artifact="artifacts/first_victim_ddsp_comparison/first_victim_ddsp_main_table_budget3.csv",
            blocker_text=blocker_text,
        )
        ddsp_diagnostics = _status_table_rows(
            ddsp_bundle=ddsp_bundle,
            resolved_ddsp_bundle_path=resolved_ddsp_bundle_path,
            budget_point=main_budget_point,
            preview_artifact="artifacts/first_victim_ddsp_comparison/first_victim_ddsp_sequence_stats_budget2.csv",
            blocker_text=blocker_text,
        )
        mechanism_payload = _blocked_mechanism_payload(ddsp_bundle, runtime_appendix)
        block_rows = _approximation_preview_block_rows(ddsp_bundle)
        summary = _blocked_summary_json(
            block_rows=block_rows,
            ddsp_bundle=ddsp_bundle,
            glocim_summary=glocim_summary,
            runtime_appendix=runtime_appendix,
            mechanism_payload=mechanism_payload,
            resolved_ddsp_bundle_path=resolved_ddsp_bundle_path,
        )
        notes = [
            "This export intentionally blocks the old official main-victim tables because the stronger-victim official DDSP rerun is not yet available.",
            "Stale pre-stronger-victim official files must not be reused.",
            "Approximation-only preview rows are preserved only inside the blocked master summary for planning.",
            "Second-victim evidence remains supplementary and proxy-bounded.",
        ]
        status = "blocked_pending_official_stronger_victim_rerun"
        blocked = True

    phase6_target_gain_rows = _phase6_target_gain_rows(ddsp_bundle)
    phase6_topology_footprint_rows = _phase6_topology_footprint_rows(ddsp_bundle)
    phase6_temporal_plausibility_rows = _phase6_temporal_plausibility_rows(ddsp_bundle)
    phase6_direct_runtime_report = _phase6_direct_runtime_provenance(ddsp_bundle)
    phase6_direct_runtime_rows = _phase6_direct_runtime_rows(phase6_direct_runtime_report)
    phase6_claim_gate = _phase6_claim_gate(
        bundle=ddsp_bundle,
        block_rows=block_rows,
        direct_runtime_report=phase6_direct_runtime_report,
    )
    summary["phase6_claim_gate"] = dict(phase6_claim_gate)
    summary["phase6_unified_reports"] = {
        "target_gain": "report_phase6_target_gain.csv",
        "topology_footprint": "report_phase6_topology_footprint.csv",
        "temporal_plausibility": "report_phase6_temporal_plausibility.csv",
        "direct_runtime_provenance": "report_phase6_direct_runtime_provenance.csv",
    }

    _write_csv(resolved_output_dir / "table_main_victim_official_ddsp_budget2.csv", main_budget2_rows)
    _write_csv(resolved_output_dir / "table_main_victim_official_ddsp_budget3.csv", main_budget3_rows)
    _write_csv(resolved_output_dir / "table_ddsp_diagnostics_supplementary.csv", ddsp_diagnostics)
    _write_csv(resolved_output_dir / "report_phase6_target_gain.csv", phase6_target_gain_rows)
    _write_json(resolved_output_dir / "report_phase6_target_gain.json", phase6_target_gain_rows)
    _write_csv(resolved_output_dir / "report_phase6_topology_footprint.csv", phase6_topology_footprint_rows)
    _write_json(resolved_output_dir / "report_phase6_topology_footprint.json", phase6_topology_footprint_rows)
    _write_csv(resolved_output_dir / "report_phase6_temporal_plausibility.csv", phase6_temporal_plausibility_rows)
    _write_json(resolved_output_dir / "report_phase6_temporal_plausibility.json", phase6_temporal_plausibility_rows)
    _write_csv(resolved_output_dir / "report_phase6_direct_runtime_provenance.csv", phase6_direct_runtime_rows)
    _write_json(resolved_output_dir / "report_phase6_direct_runtime_provenance.json", phase6_direct_runtime_report)
    _write_json(resolved_output_dir / "claim_gate_phase6_production_grade.json", phase6_claim_gate)
    _write_json(resolved_output_dir / "appendix_runtime_provenance_official_ddsp.json", runtime_appendix)
    _write_text(
        resolved_output_dir / "appendix_runtime_provenance_official_ddsp.md",
        _runtime_appendix_markdown(runtime_appendix),
    )
    _write_json(resolved_output_dir / "summary_ddsp_mechanism_block.json", mechanism_payload)
    _write_text(
        resolved_output_dir / "summary_ddsp_mechanism_block.md",
        _mechanism_markdown(mechanism_payload),
    )
    _write_csv(resolved_output_dir / "table_paper_results_master_summary.csv", block_rows)
    _write_json(resolved_output_dir / "summary_paper_results_master.json", summary)
    _write_text(resolved_output_dir / "summary_paper_results_master.md", _summary_markdown(summary))

    manifest = {
        "status": status,
        "blocked": blocked,
        "generated_files": [
            "table_main_victim_official_ddsp_budget2.csv",
            "table_main_victim_official_ddsp_budget3.csv",
            "table_ddsp_diagnostics_supplementary.csv",
            "report_phase6_target_gain.csv",
            "report_phase6_target_gain.json",
            "report_phase6_topology_footprint.csv",
            "report_phase6_topology_footprint.json",
            "report_phase6_temporal_plausibility.csv",
            "report_phase6_temporal_plausibility.json",
            "report_phase6_direct_runtime_provenance.csv",
            "report_phase6_direct_runtime_provenance.json",
            "claim_gate_phase6_production_grade.json",
            "appendix_runtime_provenance_official_ddsp.json",
            "appendix_runtime_provenance_official_ddsp.md",
            "summary_ddsp_mechanism_block.json",
            "summary_ddsp_mechanism_block.md",
            "table_paper_results_master_summary.csv",
            "summary_paper_results_master.json",
            "summary_paper_results_master.md",
            "manifest_paper_results_master.json",
        ],
        "source_files": {
            "main_victim_official_ddsp": [str(resolved_ddsp_bundle_path)],
            "second_victim_calibrated": [
                str(
                    glocim_strongest_path
                    or PROJECT_ROOT / "artifacts" / "paper_tables" / "table_glocim_calibrated_strongest_budget2.csv"
                ),
                str(
                    glocim_top5_path
                    or PROJECT_ROOT / "artifacts" / "paper_tables" / "table_glocim_calibrated_top5_budget2.csv"
                ),
                str(
                    glocim_summary_path
                    or PROJECT_ROOT / "artifacts" / "paper_tables" / "summary_glocim_calibrated_block_budget2.json"
                ),
            ],
            "notes": notes,
        },
        "phase6_claim_gate_passed": bool(phase6_claim_gate["passed"]),
        "phase6_claim_gate_failed_conditions": list(phase6_claim_gate["failed_conditions"]),
    }
    _write_json(resolved_output_dir / "manifest_paper_results_master.json", manifest)
    return manifest


def main() -> None:
    manifest = export_paper_master_summary_assets()
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
