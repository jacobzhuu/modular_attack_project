# GLoCIM Adapter

## Purpose
- This adapter treats GLoCIM as a victim-side global-click-graph source, not as a new attacker.
- The extraction stays intentionally small: graph asset loading, long-chain neighbor retrieval, victim ranking handoff, and config/checkpoint inspection.
- The target integration point is "a second graph/global-click-graph victim" inside the current modular attack project.

## Included
- `GLOCIM_FILE_MAP.md`: static audit of the upstream GLoCIM codebase.
- `GLOCIM_ADAPTATION_PLAN.md`: extraction strategy and boundary decisions.
- `GLOCIM_EXTRACTION_MANIFEST.md`: concrete file-level extraction decisions.
- `interfaces/`: light contract validators for graph / chain / victim bundles.
- `wrappers/`: minimal loader, graph, chain, and victim wrappers.
- `wrappers/glocim_proxy_victim_wrapper.py`: the current second-victim route for Adressa-style clean-vs-attacked evaluation.
- `tests/`: small unit tests that keep the adapter auditable.
- `demos/`: one minimal victim demo.

## Deliberately Excluded
- Full training loops.
- DDP / multi-GPU bootstrap.
- W&B / logging stack.
- Raw text preprocessing.
- Entity graph retraining.
- Full GLoCIM dataloader replacement for the current project.

## Execution Modes
- `pure_python_asset_mode`: loads `news_neighbor_dict.bin`, `trimmed_news_neighbors_dict.bin`, `news_outputs_dict.bin`, `news_dict.bin`, and builds auditable graph/chain/ranking bundles without `torch`.
- `direct_glory_mode`: reserved for future use when `torch`, `torch_geometric`, `omegaconf`, and the GLoCIM runtime are available. The wrappers already expose the inspection path and fallback rules.

## Current Victim Route
- The current integration target is explicitly named `glocim_proxy_victim`.
- `glocim_proxy_victim` is not direct GLoCIM runtime.
- It derives a GLoCIM-style multi-hop graph view and long-chain proxy scorer from the current modular-attack graph inputs, then reuses the frozen Adressa candidate universe, target selection, and clean-vs-attacked attack graph bundles.
