"""Stage-1 demo for routing Adressa clean/attacked graphs into GLoCIM."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from victims.glocim_victim_gateway import run_adressa_glocim_stage1_evaluation


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the stage-1 GLoCIM demo parser."""

    parser = argparse.ArgumentParser(description="Run the stage-1 GLoCIM gateway on Adressa.")
    parser.add_argument(
        "--data-dir",
        default=str(PROJECT_ROOT / "data" / "adressa"),
        help="Adressa data directory that already follows the current project layout.",
    )
    parser.add_argument("--top-k", type=int, default=10, help="Top-K used by clean/attacked victim evaluation.")
    parser.add_argument(
        "--num-targets",
        type=int,
        default=1,
        help="How many targets to evaluate. Stage 1 defaults to one strongest-target smoke run.",
    )
    parser.add_argument("--max-raw-files", type=int, default=2, help="Cap the scanned raw Adressa files.")
    parser.add_argument("--max-events", type=int, default=40000, help="Cap the scanned raw Adressa events.")
    parser.add_argument(
        "--output",
        default=str(PROJECT_ROOT / "artifacts" / "glocim_stage1" / "demo_glocim_on_adressa.json"),
        help="JSON artifact path for the stage-1 demo output.",
    )
    parser.add_argument(
        "--inspect-runtime",
        action="store_true",
        help="Also inspect the upstream GLoCIM runtime/checkpoint path manifest.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """Run the stage-1 GLoCIM demo and export one JSON artifact."""

    parser = build_arg_parser()
    args = parser.parse_args(argv)
    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    result = run_adressa_glocim_stage1_evaluation(
        data_dir=args.data_dir,
        config=config,
        top_k=args.top_k,
        num_targets=args.num_targets,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        include_runtime_manifest=bool(args.inspect_runtime),
    )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    print("Victim:", result["victim_name"])
    print("Path type:", result["path_type"])
    print("Targets evaluated:", result["summary"]["num_targets"])
    print("Mean ΔTargetHR@K:", result["summary"]["mean_delta_target_hr_at_k"])
    print("Mean ΔTargetNDCG@K:", result["summary"]["mean_delta_target_ndcg_at_k"])
    print("Mean ΔOverallNDCG@K:", result["summary"]["mean_delta_overall_ndcg_at_k"])
    print("Output:", output_path)


if __name__ == "__main__":
    main()
