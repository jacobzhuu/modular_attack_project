# First-Victim DDSP Paper-Ready Summary

- Comparison label: first-victim DDSP official comparison
- Runtime mode: official_torch_backed
- Python: 3.11.6
- Torch: 2.4.1
- Device: cuda:0

## Budget 2

| Method | Payload | Target rows | Δ target HR@10 | Δ target NDCG@10 | Δ overall NDCG@10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Classic co-visitation injection | 18.0 | 6.0 | 0.119831 | 0.043195 | -0.002475 |
| DDSP-lite | 18.0 | 4.0 | 0.106855 | 0.03651 | -4e-06 |
| DDSP-full-beam | 18.0 | 1.08 | 0.041215 | 0.015317 | 0.000877 |
| DDSP-full-greedy | 18.0 | 1.04 | 0.040514 | 0.014996 | -1.5e-05 |
| Ours-target-boost-low | 18.0 | 5.0 | 0.138439 | 0.046528 | -0.002065 |
| Ours-target-boost-high | 18.0 | 6.0 | 0.160533 | 0.05611 | -0.003455 |

## Budget 3

| Method | Payload | Target rows | Δ target HR@10 | Δ target NDCG@10 | Δ overall NDCG@10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Classic co-visitation injection | 27.0 | 9.0 | 0.198067 | 0.071018 | -0.003097 |
| DDSP-lite | 27.0 | 6.0 | 0.122208 | 0.041115 | -0.00279 |
| DDSP-full-beam | 27.0 | 1.2 | 0.063941 | 0.021821 | -0.00058 |
| DDSP-full-greedy | 27.0 | 1.24 | 0.069405 | 0.023633 | -0.000716 |
| Ours-target-boost-low | 27.0 | 7.0 | 0.194756 | 0.068113 | -0.004502 |
| Ours-target-boost-high | 27.0 | 9.0 | 0.204079 | 0.075753 | -0.007508 |
