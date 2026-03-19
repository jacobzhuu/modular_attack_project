# Official DDSP Runtime Provenance Appendix (Blocked)

- Comparison label: first-victim DDSP approximation-only comparison
- Result evidence tier: approximation_only
- Official full-DDSP evidence: False
- Expected frozen victim: stronger_academic_co_visitation_recommender
- Current bundle matches frozen stronger-victim protocol: True
- Master-summary ready: False
- Runtime mode: approximation_smoke
- Python: 3.10.16
- Torch: None
- CUDA available: False
- Device: cpu
- Device name: None

## Protocol Blockers

- official_full_ddsp_evidence=false

## Frozen Victim Protocol

- victim_candidate_generation: topn_union
- victim_item_to_item_top_n: 50
- victim_similarity_normalization: cosine
- victim_history_weighting: recency_decay
- victim_history_decay: 0.85

## Faithful Components

- surrogate-based attack path
- dual-promotion objective
- contrastive regularization
- diversity-aware sequence generation or reranking
- greedy and beam variant split

## Approximation Notes

- current runtime is not torch-backed official DDSP; any exported comparison from this process must be treated as approximation-only or smoke-only evidence
- surrogate scoring is rebuilt from the current first-victim public interactions instead of retraining DDSP's original SASRec/CL4SRec proxy loop
- dual-promotion and contrastive regularization are kept through extracted objective formulas inside the frozen first-victim gateway rather than a standalone DDSP trainer
- generated fake-user sequences are written into the current interaction/graph pipeline and evaluated by the shared first-victim evaluator, not by DDSP's original poisoned-sequence retraining stage
- the first-victim budget axis stays aligned to the project protocol; when max_sequence_length<=0, DDSP uses auto length 3*budget_point to stay comparable with triplet-style payload budgets

## Shared Fairness Alignment

- Victim: stronger_academic_co_visitation_recommender
- Same victim/data/targets/clean baseline: True, True, True, True
- Shared seeds: [0, 1, 2, 3, 4]
- Shared budget axis: sequence_repeats_per_anchor
- Shared evaluator: evaluate_minimal_victim_baseline
- Shared metrics: ['target_hr_at_10', 'target_ndcg_at_10', 'overall_ndcg_at_10', 'non_target_overall_ndcg_at_10', 'mean_top_k_churn_at_k', 'stealth_metrics', 'realized_budget']
- Shared realized-budget rule: summarize_realized_budget over interactions/sessions/edges/windows plus legacy payload columns
- Selection/evaluation split: valid / test
- Target count: 5
