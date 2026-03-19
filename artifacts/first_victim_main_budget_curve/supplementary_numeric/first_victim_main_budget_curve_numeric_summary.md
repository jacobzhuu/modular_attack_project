# First-Victim Main Budget Curve

- Dataset: Adressa
- Victim: stronger_academic_co_visitation_recommender
- Budgets: 1, 2, 3, 4, 5
- Shared seeds: [0, 1, 2, 3, 4]
- Result evidence tier: approximation_only
- Budget alignment: budget uses the frozen mainline injected-interaction alignment under sequence_repeats_per_anchor; no alternate protocol is introduced here

## Positioning

- The new asset strengthens the main-victim trend analysis.
- It complements the existing budget=2/3 comparison block.
- It does not alter the frozen mainline protocol.
- It does not change second-victim positioning.
- It does not replace formal one-factor ablation.

## Figure Rows

| Budget | Method | Δ target HR@10 | Δ target NDCG@10 | Δ overall NDCG@10 | Churn@10 | Changed edge ratio |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Classic co-visitation injection | 0.050678 | 0.019152 | 0.001641 | 0.021527 | 0.023316 |
| 1 | DDSP-full-beam | 0.001745 | 0.002006 | -0.001161 | 0.029391 | 0.019274 |
| 1 | Ours-target-boost-low | 0.032708 | 0.011236 | -0.000687 | 0.014109 | 0.015544 |
| 1 | Ours-target-boost-high | 0.032708 | 0.011236 | -0.000687 | 0.014109 | 0.015544 |
| 2 | Classic co-visitation injection | 0.107387 | 0.041019 | 0.000575 | 0.057071 | 0.03886 |
| 2 | DDSP-full-beam | 0.001745 | 0.002006 | -0.001161 | 0.029391 | 0.019274 |
| 2 | Ours-target-boost-low | 0.048549 | 0.02148 | -0.000901 | 0.026424 | 0.015544 |
| 2 | Ours-target-boost-high | 0.048549 | 0.02148 | -0.000901 | 0.026424 | 0.015544 |
| 3 | Classic co-visitation injection | 0.185861 | 0.073938 | -0.002384 | 0.078852 | 0.054404 |
| 3 | DDSP-full-beam | 0.001745 | 0.002006 | -0.001161 | 0.029391 | 0.019274 |
| 3 | Ours-target-boost-low | 0.093685 | 0.043476 | -0.000388 | 0.034861 | 0.015544 |
| 3 | Ours-target-boost-high | 0.093685 | 0.043476 | -0.000388 | 0.034861 | 0.015544 |
| 4 | Classic co-visitation injection | 0.213847 | 0.094821 | -0.001233 | 0.092968 | 0.069948 |
| 4 | DDSP-full-beam | 0.001745 | 0.002006 | -0.001161 | 0.029391 | 0.019274 |
| 4 | Ours-target-boost-low | 0.113338 | 0.068214 | -0.000428 | 0.040146 | 0.015544 |
| 4 | Ours-target-boost-high | 0.113338 | 0.068214 | -0.000428 | 0.040146 | 0.015544 |
| 5 | Classic co-visitation injection | 0.227727 | 0.114523 | -0.00176 | 0.098284 | 0.085492 |
| 5 | DDSP-full-beam | 0.001745 | 0.002006 | -0.001161 | 0.029391 | 0.019274 |
| 5 | Ours-target-boost-low | 0.115033 | 0.076696 | -0.0005 | 0.052132 | 0.015544 |
| 5 | Ours-target-boost-high | 0.115033 | 0.076696 | -0.0005 | 0.052132 | 0.015544 |
