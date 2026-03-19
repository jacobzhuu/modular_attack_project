"""Minimal demo for the DDSP writer wrapper."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import write_ddsp_payload


def main() -> None:
    """Run a toy writer example and print the manifest plus payload head."""

    payload_rows = [
        {"sybil_id": "s1", "item_id": "a1", "event_time": 1, "role": "anchor", "source_anchor": "a1"},
        {"sybil_id": "s1", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a1"},
        {"sybil_id": "s1", "item_id": "fill-a", "event_time": 3, "role": "filler", "source_anchor": "a1"},
        {"sybil_id": "s2", "item_id": "a2", "event_time": 4, "role": "anchor", "source_anchor": "a2"},
        {"sybil_id": "s2", "item_id": "fill-b", "event_time": 5, "role": "filler", "source_anchor": "a2"},
    ]

    payload_output = write_ddsp_payload(payload_rows=payload_rows, config={}, output_dir=None)

    print("Payload manifest:", payload_output["payload_manifest"])
    print("Payload head:")
    for row in payload_output["payload_records"][:5]:
        print(row)


if __name__ == "__main__":
    main()
