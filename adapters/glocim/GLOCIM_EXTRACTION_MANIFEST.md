# GLOCIM_EXTRACTION_MANIFEST

## Summary
- This manifest lists only the upstream files that are most relevant to the current modular attack project.
- The goal is not fidelity to every upstream runtime detail. The goal is to preserve the highest-value victim-side graph capability with the smallest auditable surface.

| Upstream file | Key logic | Why it matters now | Current decision |
| --- | --- | --- | --- |
| [`/home/zhuzy/projects/GLoCIM_simple/src/dataload/dataset.py`](/home/zhuzy/projects/GLoCIM_simple/src/dataload/dataset.py) | `TrainGraphDataset.line_mapper`, `build_subgraph`, `ValidGraphDataset.line_mapper` | This is where click history becomes a multi-hop graph neighborhood and a per-history mapping. That is the most concrete "victim-side global click graph" path in upstream GLoCIM. | `Wrap and simplify` |
| [`/home/zhuzy/projects/GLoCIM_simple/src/models/component/global_news_long_encoder.py`](/home/zhuzy/projects/GLoCIM_simple/src/models/component/global_news_long_encoder.py) | `GlobalNewsLongEncoder.forward` | This is the cleanest long-chain logic in the repo. It greedily selects one trimmed neighbor per hop using vector similarity. | `Wrap and simplify` |
| [`/home/zhuzy/projects/GLoCIM_simple/src/models/GLORY.py`](/home/zhuzy/projects/GLoCIM_simple/src/models/GLORY.py) | `validation_process` | This is the correct long-term victim inference hook, because it produces ranking scores without the train loss path. | `Keep as future direct route` |
| [`/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_preprocess.py`](/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_preprocess.py) | `prepare_news_graph`, `prepare_neighbor_list`, `prepare_neighbor_vec_list` | These functions define the graph/neighbor/offline-vector artifacts that the adapter should consume. The outputs are more valuable than porting the preprocessing code right now. | `Consume outputs, defer active preprocessing` |
| [`/home/zhuzy/projects/GLoCIM_simple/src/utils/common.py`](/home/zhuzy/projects/GLoCIM_simple/src/utils/common.py) | `load_model` | Defines the minimal model bootstrap path and the asset dependencies for future direct inference. | `Wrap partially` |
| [`/home/zhuzy/projects/GLoCIM_simple/scripts/eval_test.py`](/home/zhuzy/projects/GLoCIM_simple/scripts/eval_test.py) | `_pick_best_ckpt`, `_load_ckpt_into_model` | Best checkpoint selection is simple, stable, and directly reusable in the loader wrapper. | `Directly mirror as helper logic` |
| [`/home/zhuzy/projects/GLoCIM_simple/configs/default.yaml`](/home/zhuzy/projects/GLoCIM_simple/configs/default.yaml) + [`/home/zhuzy/projects/GLoCIM_simple/configs/model/default.yaml`](/home/zhuzy/projects/GLoCIM_simple/configs/model/default.yaml) + [`/home/zhuzy/projects/GLoCIM_simple/configs/small.yaml`](/home/zhuzy/projects/GLoCIM_simple/configs/small.yaml) | runtime toggles and graph parameters | These files pin `use_graph`, `num_neighbors`, `k_hops`, `long_chain_len`, dataset paths, and validation behavior. | `Parse a minimal subset only` |
| [`/home/zhuzy/projects/GLoCIM_simple/src/main.py`](/home/zhuzy/projects/GLoCIM_simple/src/main.py) | `train`, `val`, `main_worker` | `val` is useful as a reference, but the surrounding train/DDP logic is far outside the extraction target. | `Reference only` |

## Decision Summary

`Recommended to extract`
- Graph-asset loading from pickled GLoCIM outputs.
- Multi-hop click graph expansion.
- Long-chain neighbor selection.
- Config/checkpoint inspection helpers.
- A victim wrapper that reports whether it is using proxy mode or direct mode.

`Defer extraction`
- Full PyTorch execution of `GLORY.validation_process`.
- Full `load_data` / `ValidGraphDataset` runtime recreation.
- Active graph preprocessing and offline vector regeneration.

`Not recommended to extract`
- `train()` and the full main application loop.
- Optimizer, scheduler, scaler, DDP, and logger stack.
- Raw token/news preprocessing and the end-to-end training bootstrap.
