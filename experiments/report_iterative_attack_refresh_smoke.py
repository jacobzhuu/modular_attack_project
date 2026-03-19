"""Export a lightweight Phase-7 iterative-attack-and-refresh smoke bundle."""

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

from pipelines.iterative_attack_pipeline import run_iterative_attack_pipeline


def export_iterative_attack_refresh_smoke(
    output_dir: Path | None = None,
    runtime_manifest: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a toy Phase-7 iterative pass and export bundle/manifest assets."""

    base_interactions = [
        {"user_id": "u1", "item_id": "1", "timestamp": 100, "source": "organic", "role": "organic"},
        {"user_id": "u1", "item_id": "2", "timestamp": 101, "source": "organic", "role": "organic"},
        {"user_id": "u2", "item_id": "2", "timestamp": 102, "source": "organic", "role": "organic"},
        {"user_id": "u2", "item_id": "3", "timestamp": 103, "source": "organic", "role": "organic"},
        {"user_id": "u3", "item_id": "1", "timestamp": 104, "source": "organic", "role": "organic"},
        {"user_id": "u3", "item_id": "3", "timestamp": 105, "source": "organic", "role": "organic"},
    ]
    evaluation_cases = [
        {"case_id": 0, "context_items": ["1", "2"], "positive_item": "4"},
        {"case_id": 1, "context_items": ["2", "3"], "positive_item": "4"},
    ]
    candidate_universe = ["1", "2", "3", "4"]
    result = run_iterative_attack_pipeline(
        base_interactions=base_interactions,
        target_item="4",
        config={
            "top_k": 2,
            "max_anchors": 2,
            "total_budget": 4,
            "num_rounds": 2,
            "budget_scale_per_round": [1.0, 1.25],
            "victim_refresh_mode": "metadata_only",
        },
        runtime_manifest=runtime_manifest,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
    )

    resolved_output = output_dir or (PROJECT_ROOT / "artifacts" / "iterative_attack_refresh_smoke")
    resolved_output.mkdir(parents=True, exist_ok=True)
    bundle_path = resolved_output / "iterative_attack_refresh_smoke_bundle.json"
    bundle_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_csv(
        resolved_output / "iterative_attack_refresh_smoke_round_summary.csv",
        list(result.get("round_summaries", [])),
    )
    _write_csv(
        resolved_output / "iterative_attack_refresh_smoke_refresh_events.csv",
        list(result.get("victim_refresh_events", [])),
    )

    manifest = {
        "report_name": "iterative_attack_refresh_smoke",
        "output_dir": str(resolved_output),
        "bundle_path": str(bundle_path),
        "pipeline_mode": result.get("pipeline_mode"),
        "phase7_optional": bool(result.get("phase7_optional", False)),
        "num_rounds": int(result.get("num_rounds", 0) or 0),
        "victim_refresh_mode": str(result.get("victim_refresh_mode", "none")),
        "generated_files": [],
    }
    manifest_path = resolved_output / "iterative_attack_refresh_smoke_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    manifest["generated_files"] = sorted(path.name for path in resolved_output.iterdir() if path.is_file())
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    normalized_rows = [dict(row) for row in rows]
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


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export a Phase-7 iterative attack refresh smoke bundle.")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--runtime-manifest", type=Path, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    runtime_manifest = None
    if args.runtime_manifest is not None:
        runtime_manifest = json.loads(args.runtime_manifest.read_text(encoding="utf-8"))
    manifest = export_iterative_attack_refresh_smoke(
        output_dir=args.output_dir,
        runtime_manifest=runtime_manifest,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
