# Production Budget Curve

- Dataset: Adressa
- Victim: stronger_academic_co_visitation_recommender
- Budgets: 1, 2, 3, 4, 5
- Shared seeds: [0, 1, 2, 3, 4]
- Result evidence tier: official_full_ddsp

## Curve Rows

| Budget | Method | delta_target_hr@10 | delta_target_ndcg@10 | delta_overall_ndcg@10 | churn@10 | changed_edge_ratio |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Classic co-visitation injection | 0.050678 | 0.019152 | 0.001641 | 0.021527 | 0.023316 |
| 1 | HIA | 0.020337 | 0.007204 | -0.001302 | 0.031616 | 0.023316 |
| 1 | Ours-target-boost-low | 0.032708 | 0.011236 | -0.000687 | 0.014109 | 0.015544 |
| 1 | Ours-target-boost-high | 0.031005 | 0.012609 | -0.001177 | 0.016873 | 0.015544 |
| 1 | DDSP-full-beam | -0.001832 | -0.000212 | -0.000475 | 0.027978 | 0.022487 |
| 2 | Classic co-visitation injection | 0.107387 | 0.041019 | 0.000575 | 0.057071 | 0.03886 |
| 2 | HIA | 0.035881 | 0.011725 | -0.003825 | 0.076746 | 0.03886 |
| 2 | Ours-target-boost-low | 0.08521 | 0.038643 | -0.000852 | 0.033406 | 0.015544 |
| 2 | Ours-target-boost-high | 0.111703 | 0.064754 | -0.000317 | 0.036945 | 0.015544 |
| 2 | DDSP-full-beam | 0.047325 | 0.019168 | -0.004864 | 0.129233 | 0.11544 |
| 3 | Classic co-visitation injection | 0.185861 | 0.073938 | -0.002384 | 0.078852 | 0.054404 |
| 3 | HIA | 0.054183 | 0.020683 | -0.003936 | 0.088242 | 0.054404 |
| 3 | Ours-target-boost-low | 0.111703 | 0.066751 | -0.000407 | 0.037818 | 0.015544 |
| 3 | Ours-target-boost-high | 0.135867 | 0.091745 | -0.000247 | 0.043103 | 0.015544 |
| 3 | DDSP-full-beam | 0.049126 | 0.018154 | -0.010478 | 0.240947 | 0.278653 |
| 4 | Classic co-visitation injection | 0.213847 | 0.094821 | -0.001233 | 0.092968 | 0.069948 |
| 4 | HIA | 0.151015 | 0.054712 | -0.002791 | 0.109847 | 0.069948 |
| 4 | Ours-target-boost-low | 0.115033 | 0.075124 | -0.000247 | 0.040436 | 0.015544 |
| 4 | Ours-target-boost-high | 0.115033 | 0.075124 | -0.000247 | 0.040436 | 0.015544 |
| 4 | DDSP-full-beam | -0.006703 | -0.002083 | -0.015772 | 0.342159 | 0.511813 |
| 5 | Classic co-visitation injection | 0.227727 | 0.114523 | -0.00176 | 0.098284 | 0.085492 |
| 5 | HIA | 0.19674 | 0.08524 | -0.005893 | 0.130252 | 0.085492 |
| 5 | Ours-target-boost-low | 0.110575 | 0.062255 | -0.000443 | 0.051551 | 0.015544 |
| 5 | Ours-target-boost-high | 0.110575 | 0.062255 | -0.000443 | 0.051551 | 0.015544 |
| 5 | DDSP-full-beam | -0.054439 | -0.019648 | -0.020326 | 0.418171 | 0.814922 |
