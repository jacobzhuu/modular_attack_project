# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A modular attack framework for global click graph recommendation attacks. Extracts and combines capabilities from HIA (bridge/timing) and DDSP (payload generation) into a unified, composable pipeline. This is NOT a replica of either original project — it's a new architecture built on their high-value components.

## Environment Setup

```bash
conda env create -f environment.yml
conda activate modular-attack
# Update existing:
conda env update -n modular-attack -f environment.yml --prune
```

Python 3.11. Key deps: numpy, scipy, scikit-learn, numba, matplotlib, pytorch.

## Running Tests

```bash
# All tests
python -m pytest tests/

# Single test file
python -m pytest tests/test_bridge_wrapper.py

# Single test
python -m pytest tests/test_bridge_wrapper.py::TestBridgeWrapper::test_run_bridge_structure_modeling
```

54 test files in `tests/`. No Makefile or custom test runner.

## Architecture (Three-Tier Design)

```
adapters/    →  Extracted modules from HIA, DDSP, GLoCIM (many still skeleton/placeholder)
interfaces/  →  Unified contracts (bridge, timing, payload, pipeline, attack_contracts)
wrappers/    →  Thin, dependency-free callables that wrap adapters with heuristic fallbacks
pipelines/   →  Orchestration (minimal, production, iterative modes)
```

**Data flow (minimal pipeline):**
Base Interactions → Bridge Modeling → Timing Allocation → Alignment Scoring → DDSP Objective → Sequence Generation → Diversity Reranking → Payload Writing → Interaction Conversion → Graph Building → Result Bundle

## Key Contracts (Phase-0 Frozen)

- `interfaces/attack_contracts.py`: `AttackBudget` (frozen dataclass) and `VictimRuntimeBundle` — do not modify fields without understanding downstream impact
- `interfaces/pipeline_interface.py`: Pipeline entry points

## Data Schema

**Interaction records** (unified format): `user_id`, `item_id`, `timestamp`, `source`, `role` (required); `source_anchor`, `session_id` (optional). Documented in `docs/INTERACTION_SCHEMA.md`.

**Payload records**: `sybil_id`, `item_id`, `event_time`, `role`, `source_anchor`.

## Configuration

JSON configs in `configs/`:
- `pipeline_default.json` — 30+ pipeline knobs (alignment_mode, graph_mode, budget, beam_width, etc.)
- `graph_builder_default.json` — graph construction rules (co-visit item-item, time bucketing)
- `adressa_default.json` — Adressa dataset specifics (1800s buckets)

## Code Conventions

- Wrapper functions follow `run_*_wrapper(input_data, config=None) -> dict | list[dict]` signature pattern
- Config resolution: `resolve_attack_budget()` merges AttackBudget with config dict
- Wrappers must remain dependency-free (no pandas, no heavy ML in wrapper core)
- Frozen dataclasses for immutable contracts; `ValueError` for contract violations
- Graph builder default: `co_visit_item_item` mode, symmetric, no self-loops, deduplicates within user+time_bucket+item

## Data Preparation

- `data_prep/prepare_mind.py` — MIND-small dataset ingestion
- `data_prep/prepare_adressa.py` — Adressa dataset ingestion

Both output unified interaction schema records.

## Documentation

README and docs are in Chinese. Key architecture docs in `docs/`:
- `INTERACTION_SCHEMA.md`, `GRAPH_BUILDER_SPEC.md`
- `HIA_TO_MY_PROJECT_MAPPING.md`, `DDSP_TO_MY_PROJECT_MAPPING.md`
- `hia_notes/`, `ddsp_notes/` — extraction manifests and adaptation plans

## Current Limitations

- Adapter implementations are mostly skeleton/placeholder
- No full HIA/DDSP training loops, no multi-GPU, no W&B integration
- Scorer-backed alignment not yet connected to real victim signals
- GLoCIM operates only in proxy victim mode
