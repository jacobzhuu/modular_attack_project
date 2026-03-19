"""Minimal demo for the placeholder DDSP objective wrapper."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import compute_ddsp_objective


def main() -> None:
    """Run a toy objective-planning example and print a short summary."""

    anchors = [
        {
            "anchor_id": "i2",
            "source_anchor": "i2",
            "community_id": 0,
            "bridge_score": 0.9,
            "structural_score": 0.85,
            "planning_score": 0.875,
        },
        {
            "anchor_id": "i3",
            "source_anchor": "i3",
            "community_id": 1,
            "bridge_score": 0.6,
            "structural_score": 0.65,
            "planning_score": 0.625,
        },
    ]
    budget_plan = [
        {
            "source_anchor": "i2",
            "allocated_budget": 2,
            "event_time": 10,
            "window_id": 10,
            "temporal_score": 0.9,
            "planning_score": 0.875,
        },
        {
            "source_anchor": "i3",
            "allocated_budget": 1,
            "event_time": 20,
            "window_id": 20,
            "temporal_score": 0.5,
            "planning_score": 0.625,
        },
    ]

    objective = compute_ddsp_objective(
        target_item="target-item",
        anchors=anchors,
        budget_plan=budget_plan,
        config={},
        optional_context={"preferred_items": ["pref-a", "pref-b"]},
    )

    print("Objective fields:", sorted(objective.keys()))
    print("Target item:", objective["target_item"])
    print("Budget limit:", objective["budget_limit"])
    print("Preferred items:", objective["preferred_items"])
    print("Objective term keys:", sorted(objective["objective_terms"].keys()))
    print("Objective terms:")
    for key, value in objective["objective_terms"].items():
        print(f"  - {key}: {value}")


if __name__ == "__main__":
    main()
