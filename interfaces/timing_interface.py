from typing import Any, Mapping, Sequence

from wrappers.timing_wrapper import run_timing_budget_allocation

def allocate_timing_budget(
    event_data: Sequence[Mapping[str, Any]],
    candidate_nodes: Sequence[Mapping[str, Any]],
    total_budget: Mapping[str, Any],
    config: Mapping[str, Any],
) -> Sequence[Mapping[str, Any]]:
    """Thin interface over `wrappers.timing_wrapper.run_timing_budget_allocation`."""

    return run_timing_budget_allocation(
        event_data=event_data,
        candidate_nodes=candidate_nodes,
        total_budget=total_budget,
        config=config,
    )
