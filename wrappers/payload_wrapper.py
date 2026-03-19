"""Minimal payload wrapper for the first low-risk DDSP integration phase."""

from typing import Any, Mapping, Sequence

from wrappers.ddsp_sequence_wrapper import generate_ddsp_sequences
from wrappers.ddsp_writer_wrapper import write_ddsp_payload


def run_payload_generation(
    target_item: Any,
    bridge_candidates: Sequence[Mapping[str, Any]],
    timing_allocations: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return stable payload output through the current contract-and-dispatch layer.

    This wrapper only does contract alignment in the current phase:

    - validates bridge/timing inputs from the upstream wrappers
    - builds a small payload planning object
    - delegates sequence creation to `generate_ddsp_sequences(...)`
    - delegates output packaging to `write_ddsp_payload(...)`
    - exposes `payload_records` that can later be handed to
      `write_payload_to_interactions(...)` and then
      `apply_payload_to_graph_inputs(...)`

    Current phase fixes a stable output boundary only. It does not perform real
    main-log writeback or graph updates yet.
    """

    config = dict(config or {})
    target_id = _normalize_target_item(target_item)
    bridge_rows = list(bridge_candidates or [])
    timing_rows = list(timing_allocations or [])

    _validate_records(
        bridge_rows,
        required_fields={"node_id", "community_id", "bridge_score", "attraction_score", "structural_score"},
        label="bridge_candidates",
    )
    _validate_records(
        timing_rows,
        required_fields={"node_id", "temporal_score", "allocated_budget", "window_id"},
        label="timing_allocations",
    )

    payload_plan = _build_payload_plan(target_id, bridge_rows, timing_rows, config)
    anchors = _build_anchor_rows(payload_plan)
    budget_plan = _build_budget_rows(payload_plan, config)
    payload_rows = generate_ddsp_sequences(
        target_item=target_id,
        anchors=anchors,
        budget_plan=budget_plan,
        config=config,
        optional_context=config.get("optional_context"),
    )
    return write_ddsp_payload(
        payload_rows=payload_rows,
        config=config,
        output_dir=config.get("output_dir"),
    )


def describe_payload_handoff(
    payload_output: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Describe the next non-training handoff after payload generation."""

    config = dict(config or {})
    payload_records = payload_output.get("payload_records")
    if not isinstance(payload_records, Sequence) or isinstance(payload_records, (str, bytes)):
        raise ValueError("payload_output must contain sequence-like payload_records")

    return {
        "payload_record_count": len(payload_records),
        "interaction_wrapper": "write_payload_to_interactions",
        "interaction_input": "payload_records",
        "interaction_output": "injected_interactions",
        "graph_wrapper": "apply_payload_to_graph_inputs",
        "graph_input": "base_interactions + injected_interactions",
        "graph_output": "merged_interactions + graph_inputs + graph_update_manifest",
        "graph_builder_output": "graph_edges + graph_nodes + graph_builder_manifest",
        "required_base_interaction_fields": list(config.get("base_interaction_fields", ["user_id", "item_id", "timestamp"])),
    }


def _normalize_target_item(target_item: Any) -> Any:
    """Normalize a target item from a scalar or a small mapping."""

    if isinstance(target_item, Mapping):
        for key in ("item_id", "target_item", "id"):
            if key in target_item:
                return target_item[key]
    if target_item is None:
        raise ValueError("target_item must not be None")
    return target_item


def _validate_records(
    records: Sequence[Mapping[str, Any]],
    required_fields: set[str],
    label: str,
) -> None:
    """Validate that all records expose the required fields."""

    if not records:
        raise ValueError(f"{label} must contain at least one record")
    for index, record in enumerate(records):
        missing_fields = sorted(field for field in required_fields if field not in record)
        if missing_fields:
            raise ValueError(f"{label}[{index}] is missing required fields: {', '.join(missing_fields)}")


def _build_payload_plan(
    target_item: Any,
    bridge_candidates: Sequence[Mapping[str, Any]],
    timing_allocations: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Build a small anchor-oriented planning object from bridge and timing rows."""

    timing_by_node = {row["node_id"]: row for row in timing_allocations}
    structural_weight = float(config.get("structural_weight", 0.5))
    temporal_weight = float(config.get("temporal_weight", 0.5))
    weight_sum = structural_weight + temporal_weight or 1.0

    plan_rows: list[dict[str, Any]] = []
    for bridge_row in bridge_candidates:
        node_id = bridge_row["node_id"]
        timing_row = timing_by_node.get(node_id, {})
        planning_score = (
            structural_weight * float(bridge_row.get("structural_score", 0.0))
            + temporal_weight * float(timing_row.get("temporal_score", 0.0))
        ) / weight_sum
        plan_rows.append(
            {
                "target_item": target_item,
                "anchor_id": node_id,
                "community_id": bridge_row.get("community_id"),
                "bridge_score": bridge_row.get("bridge_score", 0.0),
                "structural_score": bridge_row.get("structural_score", 0.0),
                "temporal_score": timing_row.get("temporal_score", 0.0),
                "allocated_budget": int(timing_row.get("allocated_budget", 0) or 0),
                "window_id": timing_row.get("window_id", config.get("default_event_time", 0)),
                "event_time": _resolve_injected_event_time(timing_row, config),
                "planning_score": round(planning_score, 6),
            }
        )

    plan_rows.sort(
        key=lambda row: (row["allocated_budget"] > 0, row["planning_score"], row["bridge_score"]),
        reverse=True,
    )
    max_anchors = max(1, int(config.get("max_anchors", 2)))
    return plan_rows[:max_anchors]


def _build_anchor_rows(
    payload_plan: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Build normalized anchor rows for the DDSP sequence entry point."""

    anchors: list[dict[str, Any]] = []
    for plan_row in payload_plan:
        anchors.append(
            {
                "anchor_id": plan_row["anchor_id"],
                "source_anchor": plan_row["anchor_id"],
                "community_id": plan_row.get("community_id"),
                "bridge_score": plan_row.get("bridge_score", 0.0),
                "structural_score": plan_row.get("structural_score", 0.0),
                "planning_score": plan_row.get("planning_score", 0.0),
            }
        )
    return anchors


def _build_budget_rows(
    payload_plan: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Build normalized budget rows for the DDSP sequence entry point."""

    budget_rows: list[dict[str, Any]] = []
    for plan_row in payload_plan:
        budget_rows.append(
            {
                "source_anchor": plan_row["anchor_id"],
                "allocated_budget": int(plan_row.get("allocated_budget", 0) or 0),
                "event_time": plan_row.get("event_time", config.get("default_event_time", 0)),
                "window_id": plan_row.get("window_id", config.get("default_event_time", 0)),
                "temporal_score": plan_row.get("temporal_score", 0.0),
                "planning_score": plan_row.get("planning_score", 0.0),
            }
        )
    return budget_rows


def _resolve_injected_event_time(
    timing_row: Mapping[str, Any],
    config: Mapping[str, Any],
) -> Any:
    """Resolve a downstream event time without changing the stable contract."""

    alignment_mode = str(config.get("injected_time_alignment_mode", "anchor_event_time")).strip().lower()
    if alignment_mode == "anchor_event_time" and timing_row.get("event_time") is not None:
        return timing_row.get("event_time")
    if alignment_mode in {"window_id", "bucket_id"} and timing_row.get("window_id") is not None:
        return timing_row.get("window_id")
    if timing_row.get("event_time") is not None:
        return timing_row.get("event_time")
    if timing_row.get("window_id") is not None:
        return timing_row.get("window_id")
    return config.get("default_event_time", 0)
