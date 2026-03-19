"""Minimal demo for payload-to-interaction normalization."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import write_payload_to_interactions


def main() -> None:
    """Run a toy payload-to-interaction conversion and print the head."""

    payload_records = [
        {"sybil_id": "s1", "item_id": "i1", "event_time": 10, "role": "anchor", "source_anchor": "i1"},
        {"sybil_id": "s1", "item_id": "target-item", "event_time": 11, "role": "target", "source_anchor": "i1"},
        {"sybil_id": "s2", "item_id": "fill-a", "event_time": 12, "role": "filler", "source_anchor": "i2"},
    ]
    injected_interactions = write_payload_to_interactions(
        payload_records=payload_records,
        base_schema={"defaults": {"split": "train"}},
        config={},
    )

    print("Interaction columns:", list(injected_interactions[0].keys()) if injected_interactions else [])
    print("Injected interaction head:")
    for row in injected_interactions[:5]:
        print(row)


if __name__ == "__main__":
    main()
