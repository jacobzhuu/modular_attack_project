"""Minimal demo for the DDSP rerank wrapper."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import rerank_ddsp_sequences


def main() -> None:
    """Run a toy rerank example and print before/after summaries."""

    sequence_rows = [
        {"sybil_id": "s1", "item_id": "a1", "event_time": 1, "role": "anchor", "source_anchor": "a1"},
        {"sybil_id": "s1", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a1"},
        {"sybil_id": "s1", "item_id": "fill-x", "event_time": 3, "role": "filler", "source_anchor": "a1"},
        {"sybil_id": "s2", "item_id": "a2", "event_time": 1, "role": "anchor", "source_anchor": "a2"},
        {"sybil_id": "s2", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a2"},
        {"sybil_id": "s2", "item_id": "fill-x", "event_time": 3, "role": "filler", "source_anchor": "a2"},
        {"sybil_id": "s3", "item_id": "a3", "event_time": 1, "role": "anchor", "source_anchor": "a3"},
        {"sybil_id": "s3", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a3"},
        {"sybil_id": "s3", "item_id": "fill-x", "event_time": 3, "role": "filler", "source_anchor": "a3"},
    ]
    objective_plan = {
        "target_item": "target-item",
        "preferred_items": ["pref-a", "pref-b", "pref-c"],
        "objective_terms": {
            "target_promotion": {"weight": 1.0},
            "preferred_preservation": {"weight": 0.5},
            "diversity_term": {"weight": 0.6},
        },
        "anchor_rows": [
            {"anchor_id": "a1", "source_anchor": "a1", "planning_score": 0.9},
            {"anchor_id": "a2", "source_anchor": "a2", "planning_score": 0.8},
            {"anchor_id": "a3", "source_anchor": "a3", "planning_score": 0.7},
        ],
    }

    reranked_rows = rerank_ddsp_sequences(
        sequence_rows=sequence_rows,
        objective_plan=objective_plan,
        config={},
    )

    print("Before summary:", _role_summary(sequence_rows))
    print("After summary:", _role_summary(reranked_rows))
    print("Reranked head:")
    for row in reranked_rows[:6]:
        print(row)


def _role_summary(rows: list[dict[str, object]]) -> dict[str, int]:
    """Count target, anchor, and filler roles in a payload row list."""

    return {
        "target": sum(1 for row in rows if row["role"] == "target"),
        "anchor": sum(1 for row in rows if row["role"] == "anchor"),
        "filler": sum(1 for row in rows if row["role"] == "filler"),
    }


if __name__ == "__main__":
    main()
