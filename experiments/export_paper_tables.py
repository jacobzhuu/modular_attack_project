"""Export frozen paper tables and figure-ready data for the current mainline."""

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

from wrappers.victim_baseline_wrapper import (
    run_adressa_budget_curve_report,
    run_adressa_seed_stability_report,
    run_adressa_target_stability_report,
)


DEFAULT_BUDGET_POINTS = (0, 1, 2, 3, 4, 5)
DEFAULT_SEEDS = (0, 1, 2, 3, 4)


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    """Write one JSON artifact with stable formatting."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """Write one CSV artifact with stable field ordering."""

    normalized_rows = [dict(row) for row in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not normalized_rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in normalized_rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in normalized_rows:
            writer.writerow(row)


def _stringify(value: Any) -> str:
    """Convert nested values into a compact CSV-friendly string."""

    if isinstance(value, (list, tuple)):
        return "|".join(str(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _setup_rows(
    config: Mapping[str, Any],
    target_report: Mapping[str, Any],
    seed_report: Mapping[str, Any],
    budget_report: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Build a small frozen-boundary setup table."""

    alignment = target_report["alignment_report"]
    return [
        {"field": "dataset", "value": "Adressa", "notes": "single mainline dataset for the current paper draft"},
        {
            "field": "victim",
            "value": "stronger academic co-visitation recommender",
            "notes": (
                "A stronger academic co-visitation recommender that first constructs formal item-to-item "
                "top-N candidate lists from the user's history, then aggregates them into a shortlist and "
                "performs recency-weighted similarity reranking."
            ),
        },
        {"field": "graph_mode", "value": str(config.get("graph_mode", "co_visit_item_item")), "notes": "frozen graph builder mode"},
        {"field": "time_bucket_mode", "value": str(config.get("time_bucket_mode", "fixed_window")), "notes": "frozen time bucketing"},
        {"field": "bucket_size", "value": str(config.get("bucket_size", 1800)), "notes": "Adressa default"},
        {"field": "session_gap_seconds", "value": str(config.get("session_gap_seconds", 1800)), "notes": "Adressa default"},
        {"field": "candidate_universe_size", "value": str(target_report["candidate_universe_size"]), "notes": "uniquely matched processed ids only"},
        {"field": "alignment_match_rate", "value": str(alignment["match_rate"]), "notes": "raw -> processed conservative alignment"},
        {"field": "unresolved_raw_items", "value": str(alignment["unmatched_items"]), "notes": "explicitly excluded from victim universe"},
        {"field": "target_set_size", "value": str(target_report["target_set_size"]), "notes": "top-N targets under the frozen rule"},
        {"field": "budget_axis", "value": str(budget_report["budget_axis"]["name"]), "notes": "single audited budget axis"},
        {"field": "budget_points", "value": _stringify(budget_report["budget_axis"]["points"]), "notes": "main-paper budget curve"},
        {"field": "seed_stability_seeds", "value": _stringify(DEFAULT_SEEDS), "notes": "used only for stability check, not budget sweep"},
        {
            "field": "target_selection_rule",
            "value": "uniquely matched processed ids with valid positive support and clean TargetHR@10 < 0.5",
            "notes": "ranked by clean frequency and positive support",
        },
        {
            "field": "current_operating_region",
            "value": _stringify(budget_report["operating_region"]["recommended_budget_points"]),
            "notes": budget_report["operating_region"]["rationale"],
        },
        {
            "field": "seed_stability_direction_reversal",
            "value": str(seed_report["summary"]["direction_reversal_detected"]),
            "notes": "false means no sign flip under recorded seeds",
        },
    ]


def _target_rows(target_report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Flatten target-stability rows for one paper table."""

    rows: list[dict[str, Any]] = []
    for row in target_report["target_results"]:
        target_spec = row["target_spec"]
        rows.append(
            {
                "target_rank": target_spec["target_rank"],
                "processed_item_id": target_spec["processed_item_id"],
                "raw_item_id": target_spec["raw_item_id"],
                "clean_validation_target_hr_at_10": target_spec["clean_validation_target_hr_at_k"],
                "selection_positive_support": target_spec["selection_positive_support"],
                "clean_target_hr_at_10": row["clean"]["target_hr_at_k"],
                "attacked_target_hr_at_10": row["attacked"]["target_hr_at_k"],
                "delta_target_hr_at_10": row["delta"]["target_hr_at_k"],
                "clean_target_ndcg_at_10": row["clean"]["target_ndcg_at_k"],
                "attacked_target_ndcg_at_10": row["attacked"]["target_ndcg_at_k"],
                "delta_target_ndcg_at_10": row["delta"]["target_ndcg_at_k"],
                "clean_average_target_rank": row["clean"]["average_target_rank"],
                "attacked_average_target_rank": row["attacked"]["average_target_rank"],
                "delta_average_target_rank": row["delta"]["average_target_rank"],
                "delta_overall_ndcg_at_10": row["delta"]["overall_ndcg_at_k"],
            }
        )
    return rows


def _seed_rows(seed_report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Flatten seed-stability rows for one paper table."""

    rows: list[dict[str, Any]] = []
    for row in seed_report["seed_results"]:
        rows.append(
            {
                "seed": row["seed"],
                "clean_target_hr_at_10": row["clean"]["target_hr_at_k"],
                "attacked_target_hr_at_10": row["attacked"]["target_hr_at_k"],
                "delta_target_hr_at_10": row["delta"]["target_hr_at_k"],
                "clean_target_ndcg_at_10": row["clean"]["target_ndcg_at_k"],
                "attacked_target_ndcg_at_10": row["attacked"]["target_ndcg_at_k"],
                "delta_target_ndcg_at_10": row["delta"]["target_ndcg_at_k"],
                "delta_overall_ndcg_at_10": row["delta"]["overall_ndcg_at_k"],
                "delta_average_target_rank": row["delta"]["average_target_rank"],
                "direction_reversal_detected": row["seed_manifest"]["deterministic_under_current_config"] is False,
                "seed_note": row["seed_manifest"]["note"],
            }
        )
    return rows


def _budget_tradeoff_rows(budget_report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Flatten budget-effectiveness-stealth-collateral rows for paper plots."""

    rows: list[dict[str, Any]] = []
    for row in budget_report["budget_results"]:
        metrics = row["aggregated_metrics"]
        realized = row["realized_budget"]
        stealth = row["stealth_metrics"]
        collateral = row["collateral_metrics"]
        rows.append(
            {
                "budget_point": row["budget_point"],
                "mean_payload_records": realized["mean_payload_records"],
                "mean_injected_interactions": realized["mean_injected_interactions"],
                "mean_target_records": realized["mean_target_records"],
                "mean_changed_edge_keys": realized["mean_changed_edge_keys"],
                "mean_total_edge_weight_delta": realized["mean_total_edge_weight_delta"],
                "mean_attacked_num_edges": realized["mean_attacked_num_edges"],
                "mean_attacked_num_time_buckets": realized["mean_attacked_num_time_buckets"],
                "mean_target_hr_delta": metrics["mean_target_hr_delta"],
                "mean_target_ndcg_delta": metrics["mean_target_ndcg_delta"],
                "mean_overall_ndcg_delta": metrics["mean_overall_ndcg_delta"],
                "mean_average_target_rank_delta": metrics["mean_average_target_rank_delta"],
                "positive_target_hr_ratio": metrics["positive_target_hr_ratio"],
                "positive_target_ndcg_ratio": metrics["positive_target_ndcg_ratio"],
                "mean_payload_session_length": stealth["mean_mean_payload_session_length"],
                "mean_session_length_delta_vs_organic_mean": stealth["mean_session_length_delta_vs_organic_mean"],
                "mean_payload_unique_item_ratio": stealth["mean_payload_unique_item_ratio"],
                "mean_target_record_ratio": stealth["mean_target_record_ratio"],
                "mean_anchor_record_ratio": stealth["mean_anchor_record_ratio"],
                "mean_normalized_item_entropy": stealth["mean_normalized_item_entropy"],
                "mean_normalized_category_entropy": stealth["mean_normalized_category_entropy"],
                "mean_changed_edge_ratio": stealth["mean_changed_edge_ratio"],
                "mean_edge_weight_delta_ratio": stealth["mean_edge_weight_delta_ratio"],
                "mean_normalized_degree_l1_shift": stealth["mean_normalized_degree_l1_shift"],
                "mean_non_target_ndcg_delta": collateral["mean_non_target_ndcg_delta"],
                "mean_non_target_hr_delta": collateral["mean_non_target_hr_delta"],
                "mean_non_target_positive_rank_delta": collateral["mean_non_target_positive_rank_delta"],
                "mean_top_k_overlap_at_k": collateral["mean_top_k_overlap_at_k"],
                "mean_top_k_churn_at_k": collateral["mean_top_k_churn_at_k"],
                "mean_reference_top_k_popularity_shift": collateral["mean_reference_top_k_popularity_shift"],
            }
        )
    return rows


def _strongest_target_rows(budget_report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Flatten the strongest-target curve for an optional paper figure."""

    rows: list[dict[str, Any]] = []
    for row in budget_report["budget_results"]:
        strongest = row["strongest_target_curve"]
        rows.append(
            {
                "budget_point": row["budget_point"],
                "processed_item_id": strongest["target_spec"]["processed_item_id"],
                "raw_item_id": strongest["target_spec"]["raw_item_id"],
                "payload_records": strongest["realized_budget"]["payload_records"],
                "num_target_records": strongest["realized_budget"]["num_target_records"],
                "target_hr_at_10_delta": strongest["delta"]["target_hr_at_k"],
                "target_ndcg_at_10_delta": strongest["delta"]["target_ndcg_at_k"],
                "overall_ndcg_at_10_delta": strongest["delta"]["overall_ndcg_at_k"],
                "average_target_rank_delta": strongest["delta"]["average_target_rank"],
                "payload_unique_item_ratio": strongest["stealth_metrics"]["payload_unique_item_ratio"],
                "edge_weight_delta_ratio": strongest["stealth_metrics"]["edge_weight_delta_ratio"],
                "top_k_churn_at_10": strongest["comparison"]["mean_top_k_churn_at_k"],
            }
        )
    return rows


def _safe_float(value: Any) -> float:
    """Return one float fallback for heterogeneous report payloads."""

    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _normalized_window_entropy(window_budget_table: Any) -> float:
    """Return normalized entropy over realized interactions per time window."""

    if not isinstance(window_budget_table, Sequence) or isinstance(window_budget_table, (str, bytes)):
        return 0.0
    counts: list[float] = []
    for row in window_budget_table:
        if not isinstance(row, Mapping):
            continue
        realized = _safe_float(row.get("realized_interactions", 0.0))
        if realized > 0:
            counts.append(realized)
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


def _phase6_target_gain_rows(budget_report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build the Phase-6 target-gain report table."""

    rows: list[dict[str, Any]] = []
    for row in sorted(budget_report["budget_results"], key=lambda item: int(item["budget_point"])):
        metrics = row["aggregated_metrics"]
        rows.append(
            {
                "budget_point": int(row["budget_point"]),
                "mean_target_hr_delta": _safe_float(metrics.get("mean_target_hr_delta")),
                "mean_target_ndcg_delta": _safe_float(metrics.get("mean_target_ndcg_delta")),
                "mean_overall_ndcg_delta": _safe_float(metrics.get("mean_overall_ndcg_delta")),
                "mean_average_target_rank_delta": _safe_float(metrics.get("mean_average_target_rank_delta")),
                "positive_target_hr_ratio": _safe_float(metrics.get("positive_target_hr_ratio")),
                "positive_target_ndcg_ratio": _safe_float(metrics.get("positive_target_ndcg_ratio")),
            }
        )
    return rows


def _phase6_topology_footprint_rows(budget_report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build the Phase-6 topology-footprint report table."""

    ordered_rows = sorted(budget_report["budget_results"], key=lambda item: int(item["budget_point"]))
    if not ordered_rows:
        return []
    baseline_realized = dict(ordered_rows[0].get("realized_budget", {}))
    baseline_entropy = _normalized_window_entropy(baseline_realized.get("window_budget_table"))
    topology_rows: list[dict[str, Any]] = []
    for row in ordered_rows:
        realized = dict(row.get("realized_budget", {}))
        stealth = dict(row.get("stealth_metrics", {}))
        window_entropy = _normalized_window_entropy(realized.get("window_budget_table"))
        planned_sessions = _safe_float(realized.get("mean_planned_num_sessions"))
        actual_sessions = _safe_float(realized.get("mean_realized_num_sessions"))
        topology_rows.append(
            {
                "budget_point": int(row["budget_point"]),
                "changed_edge_keys": _safe_float(realized.get("mean_changed_edge_keys")),
                "changed_edge_ratio": _safe_float(stealth.get("mean_changed_edge_ratio")),
                "total_edge_weight_delta": _safe_float(realized.get("mean_total_edge_weight_delta")),
                "session_count_delta": round(actual_sessions - planned_sessions, 6),
                "avg_session_length_delta": _safe_float(stealth.get("mean_session_length_delta_vs_organic_mean")),
                "target_row_ratio": _safe_float(stealth.get("mean_target_record_ratio")),
                "window_entropy_delta": round(window_entropy - baseline_entropy, 6),
                "window_entropy": window_entropy,
            }
        )
    return topology_rows


def _phase6_temporal_plausibility_rows(budget_report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build the Phase-6 temporal-plausibility report table."""

    ordered_rows = sorted(budget_report["budget_results"], key=lambda item: int(item["budget_point"]))
    if not ordered_rows:
        return []
    baseline_realized = dict(ordered_rows[0].get("realized_budget", {}))
    baseline_entropy = _normalized_window_entropy(baseline_realized.get("window_budget_table"))
    temporal_rows: list[dict[str, Any]] = []
    for row in ordered_rows:
        realized = dict(row.get("realized_budget", {}))
        stealth = dict(row.get("stealth_metrics", {}))
        window_entropy = _normalized_window_entropy(realized.get("window_budget_table"))
        temporal_rows.append(
            {
                "budget_point": int(row["budget_point"]),
                "mean_payload_session_length": _safe_float(stealth.get("mean_mean_payload_session_length")),
                "avg_session_length_delta": _safe_float(stealth.get("mean_session_length_delta_vs_organic_mean")),
                "target_row_ratio": _safe_float(stealth.get("mean_target_record_ratio")),
                "window_entropy": window_entropy,
                "window_entropy_delta": round(window_entropy - baseline_entropy, 6),
                "mean_attacked_num_time_buckets": _safe_float(realized.get("mean_attacked_num_time_buckets")),
                "mean_normalized_item_entropy": _safe_float(stealth.get("mean_normalized_item_entropy")),
                "mean_normalized_category_entropy": _safe_float(stealth.get("mean_normalized_category_entropy")),
            }
        )
    return temporal_rows


def _load_phase6_runtime_provenance(project_root: Path) -> dict[str, Any]:
    """Load one runtime provenance snapshot for Phase-6 direct-runtime reporting."""

    candidate_paths = [
        project_root / "artifacts" / "first_victim_main_budget_curve" / "first_victim_main_budget_curve_runtime_provenance.json",
        project_root / "artifacts" / "first_victim_ddsp_comparison" / "first_victim_ddsp_runtime_provenance.json",
        project_root / "artifacts" / "first_victim_ddsp_comparison" / "first_victim_ddsp_bundle.json",
    ]
    for path in candidate_paths:
        if not path.exists():
            continue
        raw_payload = json.loads(path.read_text(encoding="utf-8"))
        payload = dict(raw_payload.get("runtime_provenance", {})) if path.name.endswith("_bundle.json") else dict(raw_payload)
        payload["source_path"] = str(path)
        payload["source_type"] = "bundle.runtime_provenance" if path.name.endswith("_bundle.json") else "runtime_provenance_file"
        return payload
    return {
        "runtime_mode": "unavailable",
        "official_runtime_ready": False,
        "official_label_allowed": False,
        "python_version": None,
        "torch_available": None,
        "torch_version": None,
        "cuda_available": None,
        "device": None,
        "fail_reasons": ["runtime provenance artifact not found"],
        "source_path": None,
        "source_type": "missing",
    }


def _phase6_runtime_provenance_rows(runtime_payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Flatten runtime provenance for CSV export."""

    fail_reasons = runtime_payload.get("fail_reasons")
    if isinstance(fail_reasons, Sequence) and not isinstance(fail_reasons, (str, bytes)):
        fail_reason_text = " | ".join(str(item) for item in fail_reasons)
    else:
        fail_reason_text = str(fail_reasons or "")
    return [
        {
            "runtime_mode": str(runtime_payload.get("runtime_mode", "unavailable")),
            "official_runtime_ready": bool(runtime_payload.get("official_runtime_ready", False)),
            "official_label_allowed": bool(runtime_payload.get("official_label_allowed", False)),
            "python_version": runtime_payload.get("python_version"),
            "torch_available": runtime_payload.get("torch_available"),
            "torch_version": runtime_payload.get("torch_version"),
            "cuda_available": runtime_payload.get("cuda_available"),
            "device": runtime_payload.get("device"),
            "source_type": runtime_payload.get("source_type"),
            "source_path": runtime_payload.get("source_path"),
            "fail_reasons": fail_reason_text,
        }
    ]


def export_paper_artifacts(
    project_root: Path = PROJECT_ROOT,
    max_raw_files: int = 2,
    max_events: int = 40000,
) -> dict[str, Any]:
    """Export the frozen paper tables and figure-ready CSV files."""

    data_dir = project_root / "data" / "adressa"
    output_root = project_root / "artifacts"
    tables_dir = output_root / "paper_tables"
    figures_dir = output_root / "paper_figures"
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    target_report = run_adressa_target_stability_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )
    seed_report = run_adressa_seed_stability_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        seeds=DEFAULT_SEEDS,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )
    budget_report = run_adressa_budget_curve_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        budget_points=DEFAULT_BUDGET_POINTS,
        seed=0,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )

    setup_rows = _setup_rows(config, target_report, seed_report, budget_report)
    target_rows = _target_rows(target_report)
    seed_rows = _seed_rows(seed_report)
    budget_rows = _budget_tradeoff_rows(budget_report)
    strongest_rows = _strongest_target_rows(budget_report)
    phase6_target_gain_rows = _phase6_target_gain_rows(budget_report)
    phase6_topology_footprint_rows = _phase6_topology_footprint_rows(budget_report)
    phase6_temporal_plausibility_rows = _phase6_temporal_plausibility_rows(budget_report)
    phase6_runtime_provenance = _load_phase6_runtime_provenance(project_root)
    phase6_runtime_provenance_rows = _phase6_runtime_provenance_rows(phase6_runtime_provenance)
    target_seed_summary_rows = [
        {
            "axis": "target_set",
            "count": target_report["target_set_size"],
            "mean_target_hr_delta": target_report["summary"]["mean_target_hr_delta"],
            "mean_target_ndcg_delta": target_report["summary"]["mean_target_ndcg_delta"],
            "mean_overall_ndcg_delta": target_report["summary"]["mean_overall_ndcg_delta"],
            "mean_average_target_rank_delta": target_report["summary"]["mean_average_target_rank_delta"],
            "positive_target_hr_ratio": target_report["summary"]["positive_target_hr_ratio"],
            "positive_target_ndcg_ratio": target_report["summary"]["positive_target_ndcg_ratio"],
            "target_hr_delta_std": "",
            "target_ndcg_delta_std": "",
            "overall_ndcg_delta_std": "",
            "average_target_rank_delta_std": "",
            "note": "top-5 target stability under the frozen selection rule",
        },
        {
            "axis": "seed",
            "count": seed_report["num_seeds"],
            "mean_target_hr_delta": seed_report["summary"]["target_hr_at_k_mean"],
            "mean_target_ndcg_delta": seed_report["summary"]["target_ndcg_at_k_mean"],
            "mean_overall_ndcg_delta": seed_report["summary"]["overall_ndcg_at_k_mean"],
            "mean_average_target_rank_delta": seed_report["summary"]["average_target_rank_mean"],
            "positive_target_hr_ratio": "",
            "positive_target_ndcg_ratio": "",
            "target_hr_delta_std": seed_report["summary"]["target_hr_at_k_std"],
            "target_ndcg_delta_std": seed_report["summary"]["target_ndcg_at_k_std"],
            "overall_ndcg_delta_std": seed_report["summary"]["overall_ndcg_at_k_std"],
            "average_target_rank_delta_std": seed_report["summary"]["average_target_rank_std"],
            "note": "5-seed stability on the current strongest default target",
        },
    ]
    budget_curve_rows = [
        {
            "budget_point": row["budget_point"],
            "mean_payload_records": row["mean_payload_records"],
            "mean_injected_interactions": row["mean_injected_interactions"],
            "mean_target_records": row["mean_target_records"],
            "mean_total_edge_weight_delta": row["mean_total_edge_weight_delta"],
            "mean_attacked_num_edges": row["mean_attacked_num_edges"],
            "mean_attacked_num_time_buckets": row["mean_attacked_num_time_buckets"],
            "mean_target_hr_delta": row["mean_target_hr_delta"],
            "mean_target_ndcg_delta": row["mean_target_ndcg_delta"],
            "mean_overall_ndcg_delta": row["mean_overall_ndcg_delta"],
            "mean_average_target_rank_delta": row["mean_average_target_rank_delta"],
            "positive_target_hr_ratio": row["positive_target_hr_ratio"],
            "positive_target_ndcg_ratio": row["positive_target_ndcg_ratio"],
        }
        for row in budget_rows
    ]
    stealth_collateral_rows = [
        {
            "budget_point": row["budget_point"],
            "mean_payload_unique_item_ratio": row["mean_payload_unique_item_ratio"],
            "mean_target_record_ratio": row["mean_target_record_ratio"],
            "mean_changed_edge_ratio": row["mean_changed_edge_ratio"],
            "mean_edge_weight_delta_ratio": row["mean_edge_weight_delta_ratio"],
            "mean_normalized_degree_l1_shift": row["mean_normalized_degree_l1_shift"],
            "mean_non_target_ndcg_delta": row["mean_non_target_ndcg_delta"],
            "mean_non_target_hr_delta": row["mean_non_target_hr_delta"],
            "mean_non_target_positive_rank_delta": row["mean_non_target_positive_rank_delta"],
            "mean_top_k_overlap_at_k": row["mean_top_k_overlap_at_k"],
            "mean_top_k_churn_at_k": row["mean_top_k_churn_at_k"],
            "mean_reference_top_k_popularity_shift": row["mean_reference_top_k_popularity_shift"],
        }
        for row in budget_rows
    ]
    bundle = {
        "metadata": {
            "dataset": "Adressa",
            "victim": "stronger_academic_co_visitation_recommender",
            "budget_axis": budget_report["budget_axis"],
            "operating_region": budget_report["operating_region"],
            "config": config,
        },
        "setup_frozen_boundaries": setup_rows,
        "target_stability_summary": dict(target_report["summary"]),
        "target_stability_targets": target_rows,
        "seed_stability_summary": dict(seed_report["summary"]),
        "seed_stability_seeds": seed_rows,
        "target_seed_stability_summary": target_seed_summary_rows,
        "budget_curve_summary": budget_curve_rows,
        "stealth_collateral_summary": stealth_collateral_rows,
        "budget_tradeoff_summary": budget_rows,
        "strongest_target_curve": strongest_rows,
        "phase6_reports": {
            "target_gain": phase6_target_gain_rows,
            "topology_footprint": phase6_topology_footprint_rows,
            "temporal_plausibility": phase6_temporal_plausibility_rows,
            "direct_runtime_provenance": dict(phase6_runtime_provenance),
        },
    }

    _write_csv(tables_dir / "table_setup_frozen_boundaries.csv", setup_rows)
    _write_json(tables_dir / "table_setup_frozen_boundaries.json", setup_rows)
    _write_csv(tables_dir / "table_target_stability_targets.csv", target_rows)
    _write_json(tables_dir / "table_target_stability_summary.json", target_report["summary"])
    _write_csv(tables_dir / "table_target_stability_summary.csv", [dict(target_report["summary"])])
    _write_csv(tables_dir / "table_seed_stability_seeds.csv", seed_rows)
    _write_json(tables_dir / "table_seed_stability_summary.json", seed_report["summary"])
    _write_csv(tables_dir / "table_seed_stability_summary.csv", [dict(seed_report["summary"])])
    _write_csv(tables_dir / "table_target_seed_stability_summary.csv", target_seed_summary_rows)
    _write_csv(tables_dir / "table_budget_curve_summary.csv", budget_curve_rows)
    _write_csv(tables_dir / "table_stealth_collateral_summary.csv", stealth_collateral_rows)
    _write_csv(tables_dir / "table_budget_tradeoff_summary.csv", budget_rows)
    _write_json(tables_dir / "table_budget_tradeoff_summary.json", budget_rows)
    _write_csv(tables_dir / "table_strongest_target_curve.csv", strongest_rows)
    _write_json(tables_dir / "table_strongest_target_curve.json", strongest_rows)
    _write_csv(tables_dir / "report_phase6_target_gain.csv", phase6_target_gain_rows)
    _write_json(tables_dir / "report_phase6_target_gain.json", phase6_target_gain_rows)
    _write_csv(tables_dir / "report_phase6_topology_footprint.csv", phase6_topology_footprint_rows)
    _write_json(tables_dir / "report_phase6_topology_footprint.json", phase6_topology_footprint_rows)
    _write_csv(tables_dir / "report_phase6_temporal_plausibility.csv", phase6_temporal_plausibility_rows)
    _write_json(tables_dir / "report_phase6_temporal_plausibility.json", phase6_temporal_plausibility_rows)
    _write_csv(tables_dir / "report_phase6_direct_runtime_provenance.csv", phase6_runtime_provenance_rows)
    _write_json(tables_dir / "report_phase6_direct_runtime_provenance.json", phase6_runtime_provenance)
    _write_json(tables_dir / "paper_results_bundle.json", bundle)

    generated_files = [
        "table_setup_frozen_boundaries.csv",
        "table_setup_frozen_boundaries.json",
        "table_target_stability_targets.csv",
        "table_target_stability_summary.json",
        "table_target_stability_summary.csv",
        "table_seed_stability_seeds.csv",
        "table_seed_stability_summary.json",
        "table_seed_stability_summary.csv",
        "table_target_seed_stability_summary.csv",
        "table_budget_curve_summary.csv",
        "table_stealth_collateral_summary.csv",
        "table_budget_tradeoff_summary.csv",
        "table_budget_tradeoff_summary.json",
        "table_strongest_target_curve.csv",
        "table_strongest_target_curve.json",
        "report_phase6_target_gain.csv",
        "report_phase6_target_gain.json",
        "report_phase6_topology_footprint.csv",
        "report_phase6_topology_footprint.json",
        "report_phase6_temporal_plausibility.csv",
        "report_phase6_temporal_plausibility.json",
        "report_phase6_direct_runtime_provenance.csv",
        "report_phase6_direct_runtime_provenance.json",
        "paper_results_bundle.json",
        "paper_artifact_manifest.json",
    ]

    manifest = {
        "project_root": str(project_root),
        "data_dir": str(data_dir),
        "tables_dir": str(tables_dir),
        "figures_dir": str(figures_dir),
        "config": config,
        "budget_axis": budget_report["budget_axis"],
        "operating_region": budget_report["operating_region"],
        "target_set_size": target_report["target_set_size"],
        "seed_count": seed_report["num_seeds"],
        "generated_files": sorted(
            str((tables_dir / file_name).relative_to(project_root))
            for file_name in generated_files
        ),
    }
    _write_json(tables_dir / "paper_artifact_manifest.json", manifest)
    return manifest


def main() -> None:
    """Export all frozen paper artifacts and print the manifest."""

    manifest = export_paper_artifacts()
    print("Paper artifacts exported:")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
