# GLOCIM_FILE_MAP

## Summary
- This document audits the current GLoCIM codebase at `/home/zhuzy/projects/GLoCIM_simple`.
- The goal is not whole-repo migration. The goal is to identify the smallest victim-side global-click-graph subset worth extracting into `adapters/glocim/`.
- The highest-value logic is concentrated in the graph neighbor assets, the long-chain encoder, the validation-time ranking path, and the checkpoint/config bootstrap helpers.

`a) global click graph construction / loading`
- [`/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_preprocess.py`](/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_preprocess.py): `prepare_news_graph`, `prepare_neighbor_list`, `prepare_neighbor_vec_list` build the news graph, neighbor dictionaries, and offline neighbor vectors.
- [`/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_load.py`](/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_load.py): `load_data` defines how graph assets are loaded into train/val/test datasets.
- [`/home/zhuzy/projects/GLoCIM_simple/src/dataload/dataset.py`](/home/zhuzy/projects/GLoCIM_simple/src/dataload/dataset.py): `TrainGraphDataset.line_mapper` and `build_subgraph` perform multi-hop click expansion and local subgraph extraction.

`b) long-chain / multi-hop / neighbor selection`
- [`/home/zhuzy/projects/GLoCIM_simple/src/dataload/dataset.py`](/home/zhuzy/projects/GLoCIM_simple/src/dataload/dataset.py): the `for _ in range(self.cfg.model.k_hops)` expansion is the concrete multi-hop click neighborhood collector used before graph extraction.
- [`/home/zhuzy/projects/GLoCIM_simple/src/models/component/global_news_long_encoder.py`](/home/zhuzy/projects/GLoCIM_simple/src/models/component/global_news_long_encoder.py): `GlobalNewsLongEncoder.forward` is the key long-chain selector. It greedily picks one of the trimmed neighbors per step using similarity against the current vector.

`c) victim forward / inference / ranking`
- [`/home/zhuzy/projects/GLoCIM_simple/src/models/GLORY.py`](/home/zhuzy/projects/GLoCIM_simple/src/models/GLORY.py): `validation_process` is the cleanest victim-side inference entry. It consumes the clicked subgraph, long-chain branch inputs, candidate features, and returns candidate scores.
- [`/home/zhuzy/projects/GLoCIM_simple/src/main.py`](/home/zhuzy/projects/GLoCIM_simple/src/main.py): `val` shows how `validation_process` is actually driven over batches and how offline neighbor injection is toggled.

`d) config / checkpoint loading`
- [`/home/zhuzy/projects/GLoCIM_simple/configs/default.yaml`](/home/zhuzy/projects/GLoCIM_simple/configs/default.yaml): global runtime defaults, including validation and long-chain toggles.
- [`/home/zhuzy/projects/GLoCIM_simple/configs/model/default.yaml`](/home/zhuzy/projects/GLoCIM_simple/configs/model/default.yaml): graph, hop, and long-chain hyperparameters.
- [`/home/zhuzy/projects/GLoCIM_simple/configs/model/GLORY.yaml`](/home/zhuzy/projects/GLoCIM_simple/configs/model/GLORY.yaml): the model name plus `use_graph: true`.
- [`/home/zhuzy/projects/GLoCIM_simple/configs/small.yaml`](/home/zhuzy/projects/GLoCIM_simple/configs/small.yaml): practical single-GPU config used by the simple runtime.
- [`/home/zhuzy/projects/GLoCIM_simple/configs/dataset/MINDsmall.yaml`](/home/zhuzy/projects/GLoCIM_simple/configs/dataset/MINDsmall.yaml): dataset-level counts and the dataset directory placeholder.
- [`/home/zhuzy/projects/GLoCIM_simple/configs/path/default.yaml`](/home/zhuzy/projects/GLoCIM_simple/configs/path/default.yaml): root, data, and checkpoint path conventions.
- [`/home/zhuzy/projects/GLoCIM_simple/src/utils/common.py`](/home/zhuzy/projects/GLoCIM_simple/src/utils/common.py): `load_model` wires together model, GloVe, entity embedding, and dataset assets.
- [`/home/zhuzy/projects/GLoCIM_simple/scripts/eval_test.py`](/home/zhuzy/projects/GLoCIM_simple/scripts/eval_test.py): `_pick_best_ckpt` and `_load_ckpt_into_model` are the cleanest checkpoint-selection helpers.

`e) training-specific logic`
- [`/home/zhuzy/projects/GLoCIM_simple/src/main.py`](/home/zhuzy/projects/GLoCIM_simple/src/main.py): `train`, `main_worker`, optimizer setup, scaler, scheduler, DDP wrapping, and checkpoint restore are training-only.
- [`/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_preprocess.py`](/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_preprocess.py): `prepare_distributed_data`, `prepare_preprocess_bin`, `prepare_preprocessed_data`, and the entity graph preprocessing are training/runtime preparation, not victim adapter essentials.
- [`/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_load.py`](/home/zhuzy/projects/GLoCIM_simple/src/dataload/data_load.py): the train path, distributed split regeneration, and validation embedding cache are useful references but too heavy for the first extraction.

## Conclusions

`Recommended to extract`
- `dataset.py` multi-hop click expansion and `build_subgraph` behavior, but wrapped into a pure-Python graph bundle instead of porting the full PyG dataset class.
- `global_news_long_encoder.py` long-chain selection logic, but exposed as a small wrapper over trimmed neighbors and optional offline vectors.
- `GLORY.validation_process`, but only as a future direct-inference route. For now its contract should drive a lightweight wrapper interface.
- `scripts/eval_test.py` checkpoint inventory and best-checkpoint selection rules.
- The produced graph assets themselves: `news_neighbor_dict.bin`, `trimmed_news_neighbors_dict.bin`, `news_outputs_dict.bin`, `news_dict.bin`.

`Defer extraction`
- `prepare_news_graph` and `prepare_neighbor_vec_list` as active preprocessing code. The current project should consume their outputs before it tries to re-run the whole preprocessing stack.
- `load_data` and `ValidGraphDataset` as an exact runtime path. They are useful only if direct GLORY validation is turned on later.
- Entity-side branches in `GLORY.py`, `dataset.py`, and `data_preprocess.py`.

`Not recommended to extract`
- `src/main.py` training loop, optimizer, scaler, scheduler, and DDP.
- W&B config and logger plumbing.
- Full raw news preprocessing, GloVe loading, and tokenization.
- Full train/val/test data pipeline replacement inside the modular attack project.
