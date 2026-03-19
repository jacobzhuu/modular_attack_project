"""Export a production-graph-asset smoke bundle for the stage-1 GLoCIM path."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.incremental_graph_update_wrapper import (
    build_incremental_graph_asset_update,
    export_incremental_graph_asset_update,
)
from wrappers.victim_baseline_wrapper import (
    evaluate_adressa_target_with_context,
    prepare_adressa_victim_context,
    select_minimal_victim_target_set,
)


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _display_path(path: Path, project_root: Path = PROJECT_ROOT) -> str:
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return str(path)


def export_production_graph_asset_smoke(
    project_root: Path = PROJECT_ROOT,
    data_dir: Path | None = None,
    output_dir: Path | None = None,
    top_k: int = 10,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    seed: int = 0,
) -> dict[str, Any]:
    """Run one production graph-asset smoke export on top of current Adressa helpers."""

    resolved_data_dir = data_dir or (project_root / "data" / "adressa")
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    context = prepare_adressa_victim_context(
        data_dir=resolved_data_dir,
        config=config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=int(top_k),
        min_positive_support=int(config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(config.get("victim_max_clean_target_hr", 0.5)),
        top_n=1,
        allow_fallback=True,
    )
    if not target_set:
        raise ValueError("production graph-asset smoke failed to resolve one target")

    target_spec = dict(target_set[0])
    target_eval = evaluate_adressa_target_with_context(
        context=context,
        target_spec=target_spec,
        config=config,
        top_k=int(top_k),
        seed=int(seed),
    )
    update_bundle = build_incremental_graph_asset_update(
        base_interactions=context["clean_graph_bundle"]["merged_interactions"],
        attacked_interactions=target_eval["attacked_graph_bundle"]["merged_interactions"],
        config=config,
    )

    resolved_output_dir = output_dir or (project_root / "artifacts" / "production_graph_assets")
    resolved_output_dir.mkdir(parents=True, exist_ok=True)
    export_manifest = export_incremental_graph_asset_update(
        update_bundle=update_bundle,
        output_dir=resolved_output_dir,
    )

    bundle = {
        "report_name": "production_graph_asset_smoke",
        "dataset": "Adressa",
        "graph_asset_source": "production_graph_assets",
        "target_spec": target_spec,
        "top_k": int(top_k),
        "selection_split": context["selection_split"],
        "evaluation_split": context["evaluation_split"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "clean_graph_manifest": dict(context["clean_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]),
        "attacked_graph_manifest": dict(target_eval["attacked_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]),
        "clean_graph_asset_manifest": dict(update_bundle["clean_graph_assets"]["graph_asset_manifest"]),
        "attacked_graph_asset_manifest": dict(update_bundle["attacked_graph_assets"]["graph_asset_manifest"]),
        "incremental_graph_asset_manifest": dict(update_bundle["incremental_update_manifest"]),
        "export_manifest": export_manifest,
    }
    bundle_path = resolved_output_dir / "production_graph_asset_smoke_bundle.json"
    _write_json(bundle_path, bundle)

    manifest = {
        "report_name": "production_graph_asset_smoke",
        "output_dir": str(resolved_output_dir),
        "bundle_path": str(bundle_path),
        "graph_asset_source": "production_graph_assets",
        "target_item": str(target_spec["processed_item_id"]),
        "generated_files": sorted(
            _display_path(path, project_root) for path in resolved_output_dir.rglob("*") if path.is_file()
        ),
    }
    manifest_path = resolved_output_dir / "production_graph_asset_smoke_manifest.json"
    _write_json(manifest_path, manifest)
    return manifest


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export production graph asset smoke artifacts.")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument("--max-selection-cases", type=int, default=None)
    parser.add_argument("--max-eval-cases", type=int, default=None)
    parser.add_argument("--max-context-items", type=int, default=5)
    parser.add_argument("--seed", type=int, default=0)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    manifest = export_production_graph_asset_smoke(
        project_root=PROJECT_ROOT,
        data_dir=args.data_dir,
        output_dir=args.output_dir,
        top_k=args.top_k,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        max_selection_cases=args.max_selection_cases,
        max_eval_cases=args.max_eval_cases,
        max_context_items=args.max_context_items,
        seed=args.seed,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
