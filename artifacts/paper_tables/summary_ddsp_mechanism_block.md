# DDSP Mechanism Block

- Headline: Approximation-only stronger-victim preview suggests DDSP remains weaker than repaired Ours, but the official mechanism block is still blocked pending rerun.

## Claim-Safe Interpretation

- Stale pre-stronger-victim official-DDSP tables must not be carried into the current master summary.
- The currently selected DDSP bundle can still be used as an approximation-only preview for debugging and narrative planning.
- Master-summary eligibility will reopen only after an official Python>=3.10 + torch rerun under the frozen stronger-victim protocol.
- At budget=2, Ours (repaired default) keeps 4.0 target rows with positive_target_hr_ratio=1.0, while DDSP-full-beam keeps 2.0 target rows with positive_target_hr_ratio=0.2.
- DDSP-full-beam uses a much broader payload footprint: payload_unique_item_ratio 0.444444/0.444444 and changed_edge_ratio 0.019274/0.019274, compared with 0.222222/0.148148 and 0.015544/0.015544 for Ours.

## Boundary

- Do not cite this mechanism block as official DDSP evidence until the stronger-victim official bundle is regenerated.
