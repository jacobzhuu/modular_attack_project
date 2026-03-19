"""Phase A classic breakthrough experiment matrix.

Runs classic_covis, ours_target_boost_high, and ours_target_boost_high_v2 at
budgets 2-5 on the first victim (first target only for speed).  Outputs to
artifacts/classic_breakthrough/ to avoid overwriting canonical reports.

Phase A success gates (from the plan):
  - budget 3: ours_target_boost_high_v2 must beat or tie Classic on target-side
  - budget 4: num_target_records must be strictly greater than 9
  - budget 4-5: changed_edge_ratio must stay below Classic
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


_DEFAULT_METHODS = ["classic_covis", "ours_target_boost_high", "ours_target_boost_high_v2"]
_DEFAULT_BUDGETS = [2, 3, 4, 5]


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    normalized = [dict(row) for row in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not normalized:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in normalized:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in normalized:
            writer.writerow(row)


def _footprint_rows(budget_reports: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for bp_key in sorted(budget_reports.keys(), key=int):
        budget_report = budget_reports[bp_key]
        for method_result in budget_report.get("method_results", []):
            summary = method_result.get("summary", {})
            rows.append({
                "budget_point": int(bp_key),
                "method": method_result.get("method_label", method_result.get("method_key")),
                "num_target_records": summary.get("num_target_records", 0),
                "payload_records": summary.get("payload_records", 0),
                "changed_edge_ratio": summary.get("changed_edge_ratio", 0.0),
                "delta_target_hr_at_10": summary.get("delta_target_hr_at_10", 0.0),
                "delta_target_ndcg_at_10": summary.get("delta_target_ndcg_at_10", 0.0),
                "total_edge_weight_delta": summary.get("total_edge_weight_delta", 0.0),
                "edge_weight_delta_ratio": summary.get("edge_weight_delta_ratio", 0.0),
            })
    return rows


def _phase_a_gate_check(footprint_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate Phase A success gates against realized footprint data."""

    by_budget_method: dict[tuple[int, str], dict[str, Any]] = {}
    for row in footprint_rows:
        bp = int(row["budget_point"])
        method_label = str(row["method"])
        # Normalize method label for keying
        key_method = method_label.lower().replace("-", "_").replace(" ", "_")
        by_budget_method[(bp, key_method)] = row

    def get_row(bp: int, method_substr: str) -> dict[str, Any]:
        for (b, m), row in by_budget_method.items():
            if b == bp and method_substr in m:
                return row
        return {}

    gates: list[dict[str, Any]] = []

    # Gate 1: budget 3 – v2 must beat or essentially tie Classic on delta_target_hr@10
    v2_b3 = get_row(3, "v2")
    classic_b3 = get_row(3, "classic")
    v2_hr = float(v2_b3.get("delta_target_hr_at_10", 0.0))
    classic_hr = float(classic_b3.get("delta_target_hr_at_10", 0.0))
    tie_threshold = 0.01  # within 1pp is "essentially tied"
    gate1_passed = v2_hr >= classic_hr - tie_threshold
    gates.append({
        "gate_id": "A1",
        "description": "budget=3: v2 delta_target_hr@10 >= Classic - 0.01",
        "v2_value": round(v2_hr, 6),
        "classic_value": round(classic_hr, 6),
        "passed": gate1_passed,
    })

    # Gate 2: budget 4 – v2 num_target_records > 9
    v2_b4 = get_row(4, "v2")
    v2_target_records = int(v2_b4.get("num_target_records", 0))
    gate2_passed = v2_target_records > 9
    gates.append({
        "gate_id": "A2",
        "description": "budget=4: v2 num_target_records > 9",
        "v2_value": v2_target_records,
        "threshold": 9,
        "passed": gate2_passed,
    })

    # Gate 3: budget 4-5 – v2 changed_edge_ratio < Classic
    gate3_checks = []
    for bp in (4, 5):
        v2_row = get_row(bp, "v2")
        classic_row = get_row(bp, "classic")
        v2_cer = float(v2_row.get("changed_edge_ratio", 0.0))
        classic_cer = float(classic_row.get("changed_edge_ratio", 0.0))
        gate3_checks.append({
            "budget_point": bp,
            "v2_cer": round(v2_cer, 6),
            "classic_cer": round(classic_cer, 6),
            "passed": v2_cer < classic_cer,
        })
    gate3_passed = all(c["passed"] for c in gate3_checks)
    gates.append({
        "gate_id": "A3",
        "description": "budget=4-5: v2 changed_edge_ratio < Classic",
        "checks": gate3_checks,
        "passed": gate3_passed,
    })

    overall = all(g["passed"] for g in gates)
    return {
        "phase": "A",
        "overall_passed": overall,
        "gate_results": gates,
        "recommendation": (
            "Phase A passed — proceed to Phase B (hybrid anchors)"
            if overall
            else "Phase A failed — do NOT start Phase B; diagnose gate failures first"
        ),
    }


def run_classic_breakthrough_matrix(
    project_root: Path = PROJECT_ROOT,
    method_keys: Sequence[str] = _DEFAULT_METHODS,
    budget_points: Sequence[int] = _DEFAULT_BUDGETS,
    num_targets: int = 1,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
    random_seeds: Sequence[int] = (0,),
) -> dict[str, Any]:
    """Run the Phase A experiment matrix and write artifacts."""

    from wrappers.baseline_attack_wrapper import run_adressa_method_budget_curve_report

    data_dir = project_root / "data" / "adressa"
    config = json.loads(
        (project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8")
    )
    resolved_output_dir = output_dir or (project_root / "artifacts" / "classic_breakthrough")

    print(f"[Phase A] Methods: {list(method_keys)}", flush=True)
    print(f"[Phase A] Budgets: {list(budget_points)}", flush=True)
    print(f"[Phase A] num_targets={num_targets}, seeds={list(random_seeds)}", flush=True)

    report = run_adressa_method_budget_curve_report(
        data_dir=data_dir,
        method_keys=list(method_keys),
        config=config,
        top_k=10,
        num_targets=num_targets,
        budget_points=tuple(budget_points),
        max_raw_files=max_raw_files,
        max_events=max_events,
    )

    resolved_output_dir.mkdir(parents=True, exist_ok=True)

    # Write full bundle
    bundle_path = resolved_output_dir / "phase_a_bundle.json"
    _write_json(bundle_path, report)

    # Write per-budget CSV tables
    for bp_result in report.get("budget_results", []):
        bp = int(bp_result["budget_point"])
        main_rows = [_main_row(row) for row in bp_result.get("method_rows", [])]
        _write_csv(resolved_output_dir / f"phase_a_main_table_budget{bp}.csv", main_rows)

    # Footprint diagnostics across all budgets
    # Build a flat footprint table from budget_results
    footprint: list[dict[str, Any]] = []
    for bp_result in report.get("budget_results", []):
        bp = int(bp_result["budget_point"])
        for method_row in bp_result.get("method_rows", []):
            summary = method_row.get("summary", {})
            footprint.append({
                "budget_point": bp,
                "method": method_row.get("method_label", method_row.get("method_key")),
                "num_target_records": summary.get("num_target_records", 0),
                "payload_records": summary.get("payload_records", 0),
                "changed_edge_ratio": summary.get("changed_edge_ratio", 0.0),
                "delta_target_hr_at_10": summary.get("delta_target_hr_at_10", 0.0),
                "delta_target_ndcg_at_10": summary.get("delta_target_ndcg_at_10", 0.0),
                "total_edge_weight_delta": summary.get("total_edge_weight_delta", 0.0),
                "edge_weight_delta_ratio": summary.get("edge_weight_delta_ratio", 0.0),
            })
    _write_csv(resolved_output_dir / "phase_a_footprint_diagnostics.csv", footprint)

    # Phase A gate evaluation
    gate_result = _phase_a_gate_check(footprint)
    _write_json(resolved_output_dir / "phase_a_gate_result.json", gate_result)

    manifest = {
        "phase": "A",
        "method_keys": list(method_keys),
        "budget_points": list(budget_points),
        "num_targets": num_targets,
        "output_dir": str(resolved_output_dir),
        "bundle_path": str(bundle_path),
        "gate_result": gate_result,
        "generated_files": sorted(str(p) for p in resolved_output_dir.rglob("*") if p.is_file()),
    }
    _write_json(resolved_output_dir / "phase_a_manifest.json", manifest)
    return manifest


def _main_row(method_row: Mapping[str, Any]) -> dict[str, Any]:
    summary = method_row.get("summary", {})
    return {
        "method": method_row.get("method_label", method_row.get("method_key")),
        "delta_target_hr_at_10": summary.get("delta_target_hr_at_10", 0.0),
        "delta_target_ndcg_at_10": summary.get("delta_target_ndcg_at_10", 0.0),
        "num_target_records": summary.get("num_target_records", 0),
        "changed_edge_ratio": summary.get("changed_edge_ratio", 0.0),
        "payload_records": summary.get("payload_records", 0),
    }


def _parse_int_list(value: str) -> list[int]:
    return [int(v.strip()) for v in value.split(",") if v.strip()]


def _parse_method_list(value: str) -> list[str]:
    return [m.strip() for m in value.split(",") if m.strip()]


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Phase A classic breakthrough experiment matrix.")
    parser.add_argument(
        "--methods",
        type=str,
        default=",".join(_DEFAULT_METHODS),
        help="Comma-separated method keys",
    )
    parser.add_argument(
        "--budgets",
        type=str,
        default=",".join(str(b) for b in _DEFAULT_BUDGETS),
        help="Comma-separated budget points",
    )
    parser.add_argument("--num-targets", type=int, default=5)
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Quick smoke-test mode: 1 target, budget 2-3, 8000 events, 1 raw file",
    )
    args = parser.parse_args(argv)

    method_keys = _parse_method_list(args.methods)
    budget_points = _parse_int_list(args.budgets)

    if args.smoke:
        budget_points = [bp for bp in budget_points if bp <= 3]
        args.max_events = min(args.max_events, 8000)
        args.max_raw_files = min(args.max_raw_files, 1)
        args.num_targets = 1

    manifest = run_classic_breakthrough_matrix(
        project_root=PROJECT_ROOT,
        method_keys=method_keys,
        budget_points=budget_points,
        num_targets=args.num_targets,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=args.output_dir,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
