"""Export one direct-runtime-first GLoCIM smoke report on Adressa."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from victims.glocim_direct_victim_gateway import run_adressa_glocim_direct_runtime_smoke


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run direct-runtime-first GLoCIM smoke report.")
    parser.add_argument("--data-dir", default=str(PROJECT_ROOT / "data" / "adressa"))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--num-targets", type=int, default=1)
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument(
        "--output",
        default=str(PROJECT_ROOT / "artifacts" / "glocim_direct_runtime" / "glocim_direct_runtime_smoke.json"),
    )
    parser.add_argument("--glocim-root", default=None)
    parser.add_argument("--glocim-config-name", default="small")
    parser.add_argument("--glocim-dataset-name", default=None)
    parser.add_argument("--graph-asset-source", default="production_graph_assets")
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    result = run_adressa_glocim_direct_runtime_smoke(
        data_dir=args.data_dir,
        config=config,
        top_k=args.top_k,
        num_targets=args.num_targets,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        glocim_root=args.glocim_root,
        glocim_config_name=args.glocim_config_name,
        glocim_dataset_name=args.glocim_dataset_name,
        graph_asset_source=args.graph_asset_source,
    )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Victim:", result["victim_name"])
    print("Path type:", result["path_type"])
    print("Direct runtime ready:", result["direct_runtime_summary"]["ready_for_direct_victim_inference"])
    print("Direct runtime used count:", result["direct_runtime_summary"]["direct_runtime_used_count"])
    print("Proxy fallback count:", result["direct_runtime_summary"]["proxy_fallback_count"])
    print("Output:", output_path)


if __name__ == "__main__":
    main()
