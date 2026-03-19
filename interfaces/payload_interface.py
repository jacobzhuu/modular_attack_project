from typing import Any, Mapping, Sequence

from wrappers.payload_wrapper import run_payload_generation


def build_injection_payload(
    target_item: Any,
    bridge_candidates: Sequence[Mapping[str, Any]],
    timing_allocations: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the stable payload output contract for the current DDSP boundary.

    The return value is a dependency-free mapping with:
    - `payload_records`: normalized row records
    - `payload_manifest`: aggregated counts and time-range summary

    Current phase only fixes the contract and thin wrapper boundary. It does not
    guarantee that real DDSP log writeback or full DDSP payload generation has
    been integrated yet.
    """

    return run_payload_generation(
        target_item=target_item,
        bridge_candidates=bridge_candidates,
        timing_allocations=timing_allocations,
        config=config,
    )
