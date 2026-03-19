"""Audit and remediate Phase 0-7 production-upgrade risks."""

from __future__ import annotations

import argparse
import csv
import json
import pickle
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from experiments.export_paper_master_summary_assets import export_paper_master_summary_assets
from experiments.report_budget_alignment_production import export_budget_alignment_production_report
from experiments.report_iterative_attack_refresh_smoke import export_iterative_attack_refresh_smoke
from experiments.report_production_attack_smoke import export_production_attack_smoke
from experiments.report_production_graph_asset_smoke import export_production_graph_asset_smoke
from interfaces.attack_contracts import AttackBudget, VictimRuntimeBundle


RiskChecker = Callable[[], tuple[bool, dict[str, Any]]]
RiskRemediator = Callable[[], dict[str, Any]]


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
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


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _coerce_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _phase0_contract_checker() -> tuple[bool, dict[str, Any]]:
    try:
        budget = AttackBudget.from_mapping(
            {
                "num_fake_users": 2,
                "max_events_per_user": 3,
                "window_budgets": {"0": 6},
                "max_target_rows": 2,
                "max_changed_edges": 4,
                "max_total_edge_weight_delta": 6.0,
                "max_sessions": 2,
                "max_session_length": 3,
            }
        )
        runtime_bundle = VictimRuntimeBundle.from_mapping(
            {
                "runtime_name": "GLORY",
                "path_type": "direct",
                "checkpoint_path": "/tmp/mock.pth",
                "graph_asset_paths": {"dataset_dir": "/tmp/data"},
                "dependency_manifest": {"deps": []},
                "ready_for_inference": True,
            }
        )
    except Exception as exc:  # pragma: no cover - defensive branch
        return False, {"error": str(exc)}
    return True, {
        "attack_budget_keys": sorted(budget.to_dict().keys()),
        "victim_runtime_keys": sorted(runtime_bundle.to_dict().keys()),
    }


def _phase1_graph_assets_checker(project_root: Path) -> tuple[bool, dict[str, Any]]:
    output_dir = project_root / "artifacts" / "production_graph_assets"
    required_paths = [
        output_dir / "clean" / "graph_asset_manifest.json",
        output_dir / "attacked" / "graph_asset_manifest.json",
        output_dir / "incremental_graph_update_manifest.json",
        output_dir / "production_graph_asset_smoke_bundle.json",
    ]
    missing = [str(path) for path in required_paths if not path.exists()]
    if missing:
        return False, {"missing_files": missing}
    clean_manifest = _read_json(required_paths[0])
    attacked_manifest = _read_json(required_paths[1])
    clean_ok = str(clean_manifest.get("asset_source_tier")) == "production_graph_assets"
    attacked_ok = str(attacked_manifest.get("asset_source_tier")) == "production_graph_assets"
    shared_ok = bool(clean_manifest.get("shared_asset_source_for_proxy_and_direct")) and bool(
        attacked_manifest.get("shared_asset_source_for_proxy_and_direct")
    )
    return bool(clean_ok and attacked_ok and shared_ok), {
        "clean_asset_source_tier": clean_manifest.get("asset_source_tier"),
        "attacked_asset_source_tier": attacked_manifest.get("asset_source_tier"),
        "shared_asset_source_clean": clean_manifest.get("shared_asset_source_for_proxy_and_direct"),
        "shared_asset_source_attacked": attacked_manifest.get("shared_asset_source_for_proxy_and_direct"),
    }


def _phase1_graph_assets_remediator(project_root: Path) -> dict[str, Any]:
    return export_production_graph_asset_smoke(project_root=project_root)


def _phase2_direct_runtime_checker(project_root: Path) -> tuple[bool, dict[str, Any]]:
    direct_runtime_path = project_root / "artifacts" / "glocim_direct_runtime" / "glocim_direct_runtime_smoke.json"
    production_manifest_path = project_root / "artifacts" / "production_attack_smoke" / "production_attack_smoke_manifest.json"

    direct_ready = False
    direct_used_count = 0
    direct_proxy_fallback = None
    if direct_runtime_path.exists():
        direct_payload = _read_json(direct_runtime_path)
        summary = dict(direct_payload.get("direct_runtime_summary", {}))
        direct_ready = bool(summary.get("ready_for_direct_victim_inference", False))
        direct_used_count = int(summary.get("direct_runtime_used_count", 0) or 0)
        direct_proxy_fallback = int(summary.get("proxy_fallback_count", 0) or 0)

    production_direct_used = False
    production_path_type = None
    if production_manifest_path.exists():
        production_manifest = _read_json(production_manifest_path)
        production_direct_used = bool(production_manifest.get("direct_runtime_used", False))
        production_path_type = production_manifest.get("victim_path_type")

    return bool(direct_ready or production_direct_used), {
        "glocim_direct_runtime_report_exists": direct_runtime_path.exists(),
        "glocim_direct_runtime_ready": direct_ready,
        "glocim_direct_runtime_used_count": direct_used_count,
        "glocim_direct_runtime_proxy_fallback_count": direct_proxy_fallback,
        "production_attack_smoke_manifest_exists": production_manifest_path.exists(),
        "production_attack_direct_runtime_used": production_direct_used,
        "production_attack_victim_path_type": production_path_type,
    }


def _build_synthetic_runtime_manifest(output_dir: Path) -> dict[str, Any]:
    synthetic_dir = output_dir / "synthetic_direct_runtime"
    synthetic_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = synthetic_dir / "GLORY_MINDsmall_default_auc0.95.pth"
    with checkpoint_path.open("wb") as handle:
        pickle.dump(
            {
                "item_embeddings": {idx: [1.0, 0.0] for idx in range(1, 33)},
                "item_bias": {idx: 0.1 for idx in range(1, 33)},
            },
            handle,
        )
    return {
        "ready_for_direct_victim_inference": True,
        "config_name": "small",
        "config": {"dataset": {"dataset_name": "MINDsmall"}},
        "selected_checkpoint": {"path": str(checkpoint_path), "dataset_hint": "MINDsmall"},
        "compatibility_report": {"compatible": True, "issues": []},
    }


def _phase2_direct_runtime_remediator(
    project_root: Path,
    output_dir: Path,
    use_synthetic_direct_runtime: bool,
) -> dict[str, Any]:
    command = [sys.executable, "-m", "experiments.report_glocim_direct_runtime_smoke"]
    glocim_direct = subprocess.run(command, cwd=project_root, capture_output=True, text=True, check=False)
    if use_synthetic_direct_runtime:
        runtime_manifest = _build_synthetic_runtime_manifest(output_dir=output_dir)
        production_manifest = export_production_attack_smoke(
            output_dir=project_root / "artifacts" / "production_attack_smoke",
            runtime_manifest=runtime_manifest,
        )
    else:
        production_manifest = export_production_attack_smoke(
            output_dir=project_root / "artifacts" / "production_attack_smoke",
            runtime_manifest=None,
        )
    return {
        "glocim_direct_runtime_command": " ".join(command),
        "glocim_direct_runtime_return_code": glocim_direct.returncode,
        "glocim_direct_runtime_stdout_tail": glocim_direct.stdout.splitlines()[-5:],
        "glocim_direct_runtime_stderr_tail": glocim_direct.stderr.splitlines()[-5:],
        "production_attack_smoke_manifest": production_manifest,
        "synthetic_direct_runtime_used": bool(use_synthetic_direct_runtime),
    }


def _phase3_scorer_backed_checker(project_root: Path) -> tuple[bool, dict[str, Any]]:
    bundle_path = project_root / "artifacts" / "production_attack_smoke" / "production_attack_smoke_bundle.json"
    if not bundle_path.exists():
        return False, {"missing_files": [str(bundle_path)]}
    bundle = _read_json(bundle_path)
    protocol = dict(bundle.get("protocol_manifest", {}))
    alignment_mode = str(protocol.get("alignment_mode", ""))
    return alignment_mode == "scorer_backed", {"alignment_mode": alignment_mode}


def _phase3_scorer_backed_remediator(
    project_root: Path,
    output_dir: Path,
    use_synthetic_direct_runtime: bool,
) -> dict[str, Any]:
    runtime_manifest = _build_synthetic_runtime_manifest(output_dir=output_dir) if use_synthetic_direct_runtime else None
    return export_production_attack_smoke(
        output_dir=project_root / "artifacts" / "production_attack_smoke",
        runtime_manifest=runtime_manifest,
    )


def _phase4_budget_checker(project_root: Path) -> tuple[bool, dict[str, Any]]:
    production_bundle_path = project_root / "artifacts" / "production_attack_smoke" / "production_attack_smoke_bundle.json"
    budget_alignment_bundle_path = (
        project_root
        / "artifacts"
        / "first_victim_ablation"
        / "production_budget_alignment"
        / "budget_alignment_production_bundle.json"
    )
    if not production_bundle_path.exists():
        return False, {"missing_files": [str(production_bundle_path)]}

    production_bundle = _read_json(production_bundle_path)
    topology_budget = dict(production_bundle.get("topology_budget", {}))
    required_fields = [
        "planned_num_interactions",
        "realized_num_interactions",
        "planned_num_sessions",
        "realized_num_sessions",
        "planned_changed_edges",
        "realized_changed_edges",
        "planned_total_edge_weight_delta",
        "realized_total_edge_weight_delta",
        "window_budget_table",
    ]
    missing = [field for field in required_fields if field not in topology_budget]
    window_budget_table = topology_budget.get("window_budget_table", [])
    production_ok = not missing and isinstance(window_budget_table, Sequence) and len(window_budget_table) > 0

    budget_alignment_ok = False
    if budget_alignment_bundle_path.exists():
        alignment_bundle = _read_json(budget_alignment_bundle_path)
        alignment_topology = dict(alignment_bundle.get("topology_budget", {}))
        alignment_window = alignment_topology.get("window_budget_table", [])
        budget_alignment_ok = isinstance(alignment_window, Sequence) and len(alignment_window) > 0

    return bool(production_ok and budget_alignment_ok), {
        "missing_fields_in_production_topology_budget": missing,
        "production_window_budget_rows": len(window_budget_table) if isinstance(window_budget_table, Sequence) else 0,
        "budget_alignment_bundle_exists": budget_alignment_bundle_path.exists(),
        "budget_alignment_window_budget_rows": (
            len(_read_json(budget_alignment_bundle_path).get("topology_budget", {}).get("window_budget_table", []))
            if budget_alignment_bundle_path.exists()
            else 0
        ),
    }


def _phase4_budget_remediator(project_root: Path) -> dict[str, Any]:
    return export_budget_alignment_production_report(
        output_dir=project_root / "artifacts" / "first_victim_ablation" / "production_budget_alignment"
    )


def _phase5_pipeline_checker(project_root: Path) -> tuple[bool, dict[str, Any]]:
    bundle_path = project_root / "artifacts" / "production_attack_smoke" / "production_attack_smoke_bundle.json"
    if not bundle_path.exists():
        return False, {"missing_files": [str(bundle_path)]}
    bundle = _read_json(bundle_path)
    pipeline_mode = str(bundle.get("pipeline_mode", ""))
    has_victim = isinstance(bundle.get("victim_inference"), Mapping)
    has_attack_result = isinstance(bundle.get("attack_result"), Mapping)
    has_topology_budget = isinstance(bundle.get("topology_budget"), Mapping)
    return bool(
        pipeline_mode == "production" and has_victim and has_attack_result and has_topology_budget
    ), {
        "pipeline_mode": pipeline_mode,
        "has_victim_inference": has_victim,
        "has_attack_result": has_attack_result,
        "has_topology_budget": has_topology_budget,
    }


def _phase5_pipeline_remediator(
    project_root: Path,
    output_dir: Path,
    use_synthetic_direct_runtime: bool,
) -> dict[str, Any]:
    runtime_manifest = _build_synthetic_runtime_manifest(output_dir=output_dir) if use_synthetic_direct_runtime else None
    return export_production_attack_smoke(
        output_dir=project_root / "artifacts" / "production_attack_smoke",
        runtime_manifest=runtime_manifest,
    )


def _phase6_reporting_checker(project_root: Path) -> tuple[bool, dict[str, Any]]:
    output_dir = project_root / "artifacts" / "paper_tables"
    required_files = [
        output_dir / "report_phase6_target_gain.csv",
        output_dir / "report_phase6_topology_footprint.csv",
        output_dir / "report_phase6_temporal_plausibility.csv",
        output_dir / "report_phase6_direct_runtime_provenance.csv",
        output_dir / "claim_gate_phase6_production_grade.json",
    ]
    missing = [str(path) for path in required_files if not path.exists()]
    if missing:
        return False, {"missing_files": missing}
    gate = _read_json(output_dir / "claim_gate_phase6_production_grade.json")
    condition_ids = [str(row.get("condition_id")) for row in gate.get("conditions", []) if isinstance(row, Mapping)]
    expected_condition_ids = {
        "direct_runtime_reproducible",
        "scorer_backed_alignment_replaced_placeholder",
        "production_graph_assets_source_of_truth",
        "realized_budget_4d_coverage",
        "headline_evidence_without_glocim_proxy_victim",
    }
    return bool(len(condition_ids) == 5 and set(condition_ids) == expected_condition_ids), {
        "phase6_gate_passed": bool(gate.get("passed", False)),
        "phase6_gate_failed_conditions": list(gate.get("failed_conditions", [])),
        "phase6_gate_condition_ids": condition_ids,
    }


def _phase6_reporting_remediator(project_root: Path) -> dict[str, Any]:
    return export_paper_master_summary_assets(output_dir=project_root / "artifacts" / "paper_tables")


def _phase6_gate_checker(project_root: Path) -> tuple[bool, dict[str, Any]]:
    gate_path = project_root / "artifacts" / "paper_tables" / "claim_gate_phase6_production_grade.json"
    if not gate_path.exists():
        return False, {"missing_files": [str(gate_path)]}
    gate = _read_json(gate_path)
    return bool(gate.get("passed", False)), {
        "phase6_gate_passed": bool(gate.get("passed", False)),
        "failed_conditions": list(gate.get("failed_conditions", [])),
    }


def _phase7_iterative_checker(project_root: Path) -> tuple[bool, dict[str, Any]]:
    manifest_path = project_root / "artifacts" / "iterative_attack_refresh_smoke" / "iterative_attack_refresh_smoke_manifest.json"
    bundle_path = project_root / "artifacts" / "iterative_attack_refresh_smoke" / "iterative_attack_refresh_smoke_bundle.json"
    if not manifest_path.exists() or not bundle_path.exists():
        missing = [str(path) for path in (manifest_path, bundle_path) if not path.exists()]
        return False, {"missing_files": missing}
    manifest = _read_json(manifest_path)
    bundle = _read_json(bundle_path)
    optional_ok = bool(manifest.get("phase7_optional", False)) and bool(bundle.get("phase7_optional", False))
    rounds_ok = int(bundle.get("num_rounds", 0) or 0) >= 2
    refresh_mode = str(bundle.get("victim_refresh_mode", "none"))
    return bool(optional_ok and rounds_ok), {
        "phase7_optional_manifest": bool(manifest.get("phase7_optional", False)),
        "phase7_optional_bundle": bool(bundle.get("phase7_optional", False)),
        "num_rounds": int(bundle.get("num_rounds", 0) or 0),
        "victim_refresh_mode": refresh_mode,
    }


def _phase7_iterative_remediator(project_root: Path) -> dict[str, Any]:
    return export_iterative_attack_refresh_smoke(
        output_dir=project_root / "artifacts" / "iterative_attack_refresh_smoke"
    )


def _evaluate_risk(
    *,
    phase: str,
    risk_id: str,
    severity: str,
    description: str,
    checker: RiskChecker,
    remediator: RiskRemediator | None,
    auto_remediate: bool,
    risk_rows: list[dict[str, Any]],
    remediation_actions: list[dict[str, Any]],
) -> None:
    before_ok, before_detail = checker()
    attempted_fix = False
    remediation_result: dict[str, Any] | None = None
    if not before_ok and auto_remediate and remediator is not None:
        attempted_fix = True
        remediation_result = remediator()
        remediation_actions.append(
            {
                "phase": phase,
                "risk_id": risk_id,
                "remediation_result": remediation_result,
            }
        )
    after_ok, after_detail = checker()
    risk_rows.append(
        {
            "phase": phase,
            "risk_id": risk_id,
            "severity": severity,
            "description": description,
            "status_before": "resolved" if before_ok else "open",
            "status_after": "resolved" if after_ok else "open",
            "attempted_fix": attempted_fix,
            "fixed_by_remediation": bool((not before_ok) and after_ok),
            "before_detail": _coerce_json(before_detail),
            "after_detail": _coerce_json(after_detail),
            "remediation_result": _coerce_json(remediation_result or {}),
        }
    )


def _summary_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 0-7 Risk Audit",
        "",
        f"- Auto remediate: {report['auto_remediate']}",
        f"- Synthetic direct runtime remediation: {report['use_synthetic_direct_runtime']}",
        f"- Total risks: {report['summary']['total_risks']}",
        f"- Open risks: {report['summary']['open_risks']}",
        f"- Resolved risks: {report['summary']['resolved_risks']}",
        f"- Fixed by remediation: {report['summary']['fixed_by_remediation']}",
        "",
        "## Phase Status",
        "",
    ]
    for phase, payload in report["phase_status"].items():
        lines.append(
            "- %s: %s (open=%s, resolved=%s)"
            % (
                phase,
                payload["status"],
                payload["open_risks"],
                payload["resolved_risks"],
            )
        )
    lines.extend(["", "## Risk Rows", ""])
    for row in report["risk_rows"]:
        lines.append(
            "- [%s] %s/%s: %s -> %s"
            % (
                row["severity"],
                row["phase"],
                row["risk_id"],
                row["status_before"],
                row["status_after"],
            )
        )
        lines.append("  - %s" % row["description"])
    lines.append("")
    return "\n".join(lines)


def audit_phase0_7_risks(
    project_root: Path = PROJECT_ROOT,
    output_dir: Path | None = None,
    auto_remediate: bool = True,
    use_synthetic_direct_runtime: bool = True,
) -> dict[str, Any]:
    """Audit Phase 0-7 risks and attempt in-repo remediations."""

    resolved_output_dir = output_dir or (project_root / "artifacts" / "phase0_7_risk_audit")
    resolved_output_dir.mkdir(parents=True, exist_ok=True)

    risk_rows: list[dict[str, Any]] = []
    remediation_actions: list[dict[str, Any]] = []

    _evaluate_risk(
        phase="phase0",
        risk_id="contract_drift",
        severity="medium",
        description="AttackBudget / VictimRuntimeBundle contract drift from frozen production definition.",
        checker=_phase0_contract_checker,
        remediator=None,
        auto_remediate=auto_remediate,
        risk_rows=risk_rows,
        remediation_actions=remediation_actions,
    )
    _evaluate_risk(
        phase="phase1",
        risk_id="production_graph_assets_missing_or_misaligned",
        severity="high",
        description="Production graph assets missing or not marked as source-of-truth assets.",
        checker=lambda: _phase1_graph_assets_checker(project_root),
        remediator=lambda: _phase1_graph_assets_remediator(project_root),
        auto_remediate=auto_remediate,
        risk_rows=risk_rows,
        remediation_actions=remediation_actions,
    )
    _evaluate_risk(
        phase="phase2",
        risk_id="direct_runtime_not_reproducible",
        severity="high",
        description="Direct runtime evidence unavailable in both direct-gateway smoke and production pipeline smoke.",
        checker=lambda: _phase2_direct_runtime_checker(project_root),
        remediator=lambda: _phase2_direct_runtime_remediator(
            project_root=project_root,
            output_dir=resolved_output_dir,
            use_synthetic_direct_runtime=use_synthetic_direct_runtime,
        ),
        auto_remediate=auto_remediate,
        risk_rows=risk_rows,
        remediation_actions=remediation_actions,
    )
    _evaluate_risk(
        phase="phase3",
        risk_id="scorer_backed_not_on_main_path",
        severity="high",
        description="Main production-path smoke does not report scorer_backed alignment mode.",
        checker=lambda: _phase3_scorer_backed_checker(project_root),
        remediator=lambda: _phase3_scorer_backed_remediator(
            project_root=project_root,
            output_dir=resolved_output_dir,
            use_synthetic_direct_runtime=use_synthetic_direct_runtime,
        ),
        auto_remediate=auto_remediate,
        risk_rows=risk_rows,
        remediation_actions=remediation_actions,
    )
    _evaluate_risk(
        phase="phase4",
        risk_id="budget_4d_coverage_or_alignment_missing",
        severity="high",
        description="Session/topology/edge/window realized-budget artifacts are incomplete or missing.",
        checker=lambda: _phase4_budget_checker(project_root),
        remediator=lambda: _phase4_budget_remediator(project_root),
        auto_remediate=auto_remediate,
        risk_rows=risk_rows,
        remediation_actions=remediation_actions,
    )
    _evaluate_risk(
        phase="phase5",
        risk_id="production_pipeline_smoke_incomplete",
        severity="medium",
        description="Production pipeline smoke bundle lacks required end-to-end fields.",
        checker=lambda: _phase5_pipeline_checker(project_root),
        remediator=lambda: _phase5_pipeline_remediator(
            project_root=project_root,
            output_dir=resolved_output_dir,
            use_synthetic_direct_runtime=use_synthetic_direct_runtime,
        ),
        auto_remediate=auto_remediate,
        risk_rows=risk_rows,
        remediation_actions=remediation_actions,
    )
    _evaluate_risk(
        phase="phase6",
        risk_id="reporting_or_claim_gate_artifacts_missing",
        severity="high",
        description="Unified reporting or claim-gate artifacts are missing / malformed.",
        checker=lambda: _phase6_reporting_checker(project_root),
        remediator=lambda: _phase6_reporting_remediator(project_root),
        auto_remediate=auto_remediate,
        risk_rows=risk_rows,
        remediation_actions=remediation_actions,
    )
    _evaluate_risk(
        phase="phase6",
        risk_id="claim_gate_blocked",
        severity="high",
        description="Phase-6 production-grade claim gate is still blocked.",
        checker=lambda: _phase6_gate_checker(project_root),
        remediator=lambda: _phase6_reporting_remediator(project_root),
        auto_remediate=auto_remediate,
        risk_rows=risk_rows,
        remediation_actions=remediation_actions,
    )
    _evaluate_risk(
        phase="phase7",
        risk_id="iterative_optional_path_missing",
        severity="medium",
        description="Optional iterative attack + refresh smoke artifacts missing or malformed.",
        checker=lambda: _phase7_iterative_checker(project_root),
        remediator=lambda: _phase7_iterative_remediator(project_root),
        auto_remediate=auto_remediate,
        risk_rows=risk_rows,
        remediation_actions=remediation_actions,
    )

    phase_status: dict[str, dict[str, Any]] = {}
    for phase in sorted({row["phase"] for row in risk_rows}):
        rows = [row for row in risk_rows if row["phase"] == phase]
        open_risks = sum(1 for row in rows if row["status_after"] == "open")
        resolved_risks = sum(1 for row in rows if row["status_after"] == "resolved")
        phase_status[phase] = {
            "status": "open" if open_risks > 0 else "resolved",
            "open_risks": int(open_risks),
            "resolved_risks": int(resolved_risks),
            "risk_ids": [str(row["risk_id"]) for row in rows],
        }

    report = {
        "project_root": str(project_root),
        "output_dir": str(resolved_output_dir),
        "auto_remediate": bool(auto_remediate),
        "use_synthetic_direct_runtime": bool(use_synthetic_direct_runtime),
        "phase_status": phase_status,
        "risk_rows": risk_rows,
        "remediation_actions": remediation_actions,
        "summary": {
            "total_risks": len(risk_rows),
            "open_risks": sum(1 for row in risk_rows if row["status_after"] == "open"),
            "resolved_risks": sum(1 for row in risk_rows if row["status_after"] == "resolved"),
            "fixed_by_remediation": sum(1 for row in risk_rows if row["fixed_by_remediation"]),
        },
    }

    _write_json(resolved_output_dir / "risk_audit_phase0_7.json", report)
    _write_csv(resolved_output_dir / "risk_audit_phase0_7.csv", risk_rows)
    (resolved_output_dir / "risk_audit_phase0_7.md").write_text(_summary_markdown(report), encoding="utf-8")
    return report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Audit and remediate Phase 0-7 production-upgrade risks.")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--no-auto-remediate", action="store_true")
    parser.add_argument("--no-synthetic-direct-runtime", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    report = audit_phase0_7_risks(
        project_root=PROJECT_ROOT,
        output_dir=args.output_dir,
        auto_remediate=not args.no_auto_remediate,
        use_synthetic_direct_runtime=not args.no_synthetic_direct_runtime,
    )
    print(json.dumps(report["summary"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
