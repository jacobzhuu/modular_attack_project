# GLoCIM Calibrated Second-Victim Summary

- Dataset: `Adressa`
- Victim: `glocim_proxy_victim`
- Path type: `proxy`
- Budget: `2`
- Calibrated setting: `max_context_items=5`, `num_neighbors=6`

## Strongest-target

- Classic target HR/NDCG deltas: `0.262712` / `0.082534`
- Repaired Ours target HR/NDCG deltas: `0.20339` / `0.072026`
- Classic vs Ours churn: `0.104876` vs `0.054545`
- Classic vs Ours changed_edge_ratio: `0.03886` vs `0.015544`

## Top-5

- Classic target HR/NDCG deltas: `0.147902` / `0.056764`
- Repaired Ours target HR/NDCG deltas: `0.040678` / `0.014405`
- Classic vs Ours positive_target_hr_ratio: `0.8` vs `0.2`
- Classic vs Ours churn: `0.09844` vs `0.030094`

## Narrative

- This calibrated block remains a supplementary second-victim result, not a main-table headline result.
- Strongest-target and top-5 should be discussed separately.
- Repaired Ours still keeps lower perturbation, but it should not be written as stably stronger than Classic on this victim.
- `Ours-target-boost-high` should remain an upper-bound reference, not the default GLoCIM aggressive setting.
