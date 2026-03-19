"""Report a conservative Adressa raw-to-processed id alignment summary."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_prep.adressa_boundary import build_adressa_id_alignment_report


def main() -> None:
    """Print a compact Adressa id-alignment report for the default sample."""

    report = build_adressa_id_alignment_report(
        data_dir=PROJECT_ROOT / "data" / "adressa",
        processed_split="train",
        raw_subset="one_week",
        max_raw_files=2,
        max_events=40000,
        unresolved_sample_size=10,
    )
    compact = dict(report)
    compact["alignment_rows"] = len(report["alignments"])
    compact.pop("alignments", None)
    print(compact)


if __name__ == "__main__":
    main()
