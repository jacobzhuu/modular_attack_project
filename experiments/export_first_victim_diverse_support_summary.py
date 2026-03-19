"""Export a concise supplementary summary for the first-victim diverse-support bundle."""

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


def _write_text(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")


def _selected_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in (str(bundle["main_budget_point"]), str(bundle["supplementary_budget_point"])):
        ours_only_rows = bundle["budget_reports"][budget_key]["ours_only_table"]
        for row in ours_only_rows:
            normalized = dict(row)
            normalized["budget_point"] = int(budget_key)
            rows.append(normalized)
    return rows


def _markdown_summary(bundle: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> str:
    gate = bundle["replacement_gate"]
    lines = [
        "# First-Victim Diverse-Support Summary",
        "",
        f"- Replacement gate passed: {gate['passed']}",
        f"- Decision: {gate['decision']}",
        "",
        "| Budget | Method | Protocol | Payload | Target Rows | DeltaTargetNDCG@10 | Churn@10 | Changed Edge Ratio | Payload Unique Item Ratio | Pairwise Sequence Jaccard |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            "| {budget_point} | {Method} | {Protocol} | {Payload} | {Target Rows} | {DeltaTargetNDCG@10} | {Churn@10} | {Changed Edge Ratio} | {Payload Unique Item Ratio} | {Pairwise Sequence Jaccard} |".format(
                **row
            )
        )
    lines.append("")
    return "\n".join(lines)


def export_first_victim_diverse_support_summary(
    bundle_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export a concise summary from a saved diverse-support bundle."""

    resolved_bundle_path = bundle_path or (
        PROJECT_ROOT / "artifacts" / "first_victim_diverse_support" / "ours_only" / "first_victim_diverse_support_ours_only_bundle.json"
    )
    if not resolved_bundle_path.exists():
        raise FileNotFoundError(
            f"Diverse-support bundle not found: {resolved_bundle_path}. Run experiments/report_first_victim_diverse_support.py first."
        )
    resolved_output_dir = output_dir or resolved_bundle_path.parent
    bundle = json.loads(resolved_bundle_path.read_text(encoding="utf-8"))
    rows = _selected_rows(bundle)
    summary_json = {
        "bundle_path": str(resolved_bundle_path),
        "main_budget_point": int(bundle["main_budget_point"]),
        "supplementary_budget_point": int(bundle["supplementary_budget_point"]),
        "replacement_gate": dict(bundle["replacement_gate"]),
        "rows": rows,
    }
    summary_md = _markdown_summary(bundle=bundle, rows=rows)
    generated_files = [
        "first_victim_diverse_support_summary.csv",
        "first_victim_diverse_support_summary.json",
        "first_victim_diverse_support_summary.md",
        "first_victim_diverse_support_summary_manifest.json",
    ]
    _write_csv(resolved_output_dir / generated_files[0], rows)
    _write_json(resolved_output_dir / generated_files[1], summary_json)
    _write_text(resolved_output_dir / generated_files[2], summary_md)
    manifest = {
        "bundle_path": str(resolved_bundle_path),
        "output_dir": str(resolved_output_dir),
        "generated_files": generated_files,
    }
    _write_json(resolved_output_dir / generated_files[3], manifest)
    return manifest


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Export a concise diverse-support supplementary summary.")
    parser.add_argument("--bundle-path", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    print(
        json.dumps(
            export_first_victim_diverse_support_summary(
                bundle_path=args.bundle_path,
                output_dir=args.output_dir,
            ),
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
