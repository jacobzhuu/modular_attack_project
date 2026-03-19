# First-Victim Diverse-Support Summary

- Replacement gate passed: False
- Decision: candidate protocol stays supplementary until the gate is cleared

| Budget | Method | Protocol | Payload | Target Rows | DeltaTargetNDCG@10 | Churn@10 | Changed Edge Ratio | Payload Unique Item Ratio | Pairwise Sequence Jaccard |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | Ours-target-boost-low | repeat_legacy | 18.0 | 5.0 | 0.046528 | 0.042424 | 0.015544 | 0.222222 | 0.666667 |
| 2 | Ours-diverse-support-low | diverse_support_v1 | 18.0 | 6.0 | 0.040417 | 0.054426 | 0.031088 | 0.388889 | 0.5 |
| 3 | Ours-target-boost-low | repeat_legacy | 27.0 | 7.0 | 0.068113 | 0.051733 | 0.015544 | 0.148148 | 0.666667 |
| 3 | Ours-diverse-support-low | diverse_support_v1 | 27.0 | 9.0 | 0.061135 | 0.064146 | 0.039897 | 0.288889 | 0.5 |
