# GLOCIM_ADAPTATION_PLAN

## Summary
- GLoCIM should enter the modular attack project as a victim-side graph provider, not as a second end-to-end project skeleton.
- The extraction should prioritize auditable data products and ranking contracts over exact training/runtime reproduction.
- The immediate target is "a second graph/global-click-graph victim" that can be compared against the current minimal co-vis baseline without rewriting the project mainline.

`1. minimal extraction boundary`
- Extract a loader wrapper that can inspect the upstream GLoCIM root, parse the small subset of config values that matter, inventory checkpoints, and report whether direct GLORY import is currently possible.
- Extract a graph wrapper that loads `news_neighbor_dict.bin`, `trimmed_news_neighbors_dict.bin`, `news_outputs_dict.bin`, and `news_dict.bin`, then builds a click-history-centered graph bundle.
- Extract a chain wrapper that exposes the long-chain neighbor-selection logic as a small reusable function with explicit input/output contracts.
- Extract a victim wrapper that supports two paths:
- `proxy_graph_overlap`: pure Python, graph/chain based, auditable now.
- `direct_glory_validation`: future direct route once `torch` and the full runtime are available.

`2. how this fits the current project`
- Do not touch `adapters/ddsp/*`.
- Do not touch `adapters/hia/*`.
- Do not replace the current graph builder mainline.
- Do not replace the current minimal victim baseline.
- Add one independent adapter route that can later be called by a future comparison harness as "victim = glocim".

`3. what is worth reusing immediately`
- The neighbor dictionaries and offline neighbor-vector lookup files are already high-value assets. They can be consumed without `torch`.
- The long-chain selection idea is distinctive and directly relevant to "global click graph victim" behavior.
- The validation-time checkpoint selection and config resolution rules are simple and should be wrapped, not reimplemented ad hoc later.

`4. what should stay deferred`
- Re-running GLoCIM preprocessing.
- Full direct `GLORY.validation_process` execution inside the current project.
- DDP, distributed barriers, AMP, logging, and raw-data preprocessing.
- Entity graph and entity-neighbor branches.

`5. expected adapter shape`
- `interfaces/`: contract validation only.
- `wrappers/glocim_loader_wrapper.py`: root/config/checkpoint inspection.
- `wrappers/glocim_graph_wrapper.py`: graph asset loading plus click-history graph bundle construction.
- `wrappers/glocim_chain_wrapper.py`: long-chain sequence construction.
- `wrappers/glocim_victim_wrapper.py`: ranking wrapper with clear execution-mode reporting.
- `tests/`: fast toy tests.
- `demos/`: one minimal victim-side demo.

## Conclusions

`Recommended to extract`
- Upstream graph assets and their loading path.
- Multi-hop click neighborhood expansion.
- Long-chain neighbor selection.
- Validation-side checkpoint/config bootstrap rules.
- A thin victim ranking interface that can later delegate to real GLORY inference.

`Defer extraction`
- Exact PyTorch/PyG runtime invocation.
- Full validation dataloader recreation.
- Active preprocessing and train-time graph rebuilding.
- Entity-side inference.

`Not recommended to extract`
- Training loop, scheduler, optimizer, DDP bootstrap, W&B.
- Full Hydra-driven application entrypoint.
- Any whole-repo copy or parallel mini-repo inside the modular attack project.
