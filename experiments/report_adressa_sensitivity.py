"""Report Adressa fixed-window sensitivity for the current heuristic pipeline."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_prep.adressa_boundary import run_adressa_sensitivity_scan


def main() -> None:
    """Print a compact Adressa sensitivity report for the default sample."""

    report = run_adressa_sensitivity_scan(
        data_dir=PROJECT_ROOT / "data" / "adressa",
        config_path=PROJECT_ROOT / "configs" / "adressa_default.json",
        raw_subset="one_week",
        max_raw_files=2,
        max_events=40000,
    )
    print("Recommended defaults:", report["recommended_defaults"])
    print("Rows:")
    for row in report["results"]:
        print(row)


if __name__ == "__main__":
    main()
