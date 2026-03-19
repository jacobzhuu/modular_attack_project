"""Convert Adressa unified interaction logs to GCE-GNN pickle format.

GCE-GNN expects:
  - train.txt: pickle of (sequences, targets) where sequences is list[list[int]]
                and targets is list[int], both 1-indexed.
  - test.txt:  same format.
  - all_train_seq.txt: pickle of list[list[int]] — all training sequences (for graph building).

Frozen-test-split protocol (2026-03-17)
---------------------------------------
When comparing clean vs attacked, the test split MUST be frozen from clean data.
Injected (sybil) interactions are replayed into the training set only.
``build_gce_gnn_dataset_pair()`` enforces this:
  1. Compute train/test split from clean sessions.
  2. Clean dataset uses that split directly.
  3. Attacked dataset: test = frozen clean test sessions;
     train = all attacked sessions NOT in the frozen test set.
  4. Consistency assertion: clean and attacked num_test_sessions and
     num_test_pairs are identical.
"""

from __future__ import annotations

import pickle
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence


def _group_sessions(
    interactions: Sequence[Mapping[str, Any]],
) -> list[list[Mapping[str, Any]]]:
    """Group interactions into sessions and sort by timestamp within each session."""
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in interactions:
        user_id = str(row["user_id"])
        session_id = row.get("session_id") or "default"
        key = f"{user_id}___{session_id}"
        groups[key].append(row)

    sessions: list[list[Mapping[str, Any]]] = []
    for key in sorted(groups.keys()):
        events = sorted(groups[key], key=lambda r: (r.get("timestamp", 0), str(r.get("item_id", ""))))
        sessions.append(events)
    return sessions


def _session_key(session: Sequence[Mapping[str, Any]]) -> str:
    """Derive a stable key for a session from its first event."""
    if not session:
        return ""
    first = session[0]
    user_id = str(first.get("user_id", ""))
    session_id = str(first.get("session_id", "default"))
    return f"{user_id}___{session_id}"


def _build_item_vocab(
    sessions: Sequence[Sequence[Mapping[str, Any]]],
    min_freq: int = 1,
) -> tuple[dict[str, int], dict[int, str]]:
    """Build 1-indexed item vocabulary. 0 is reserved for padding."""
    freq: dict[str, int] = defaultdict(int)
    for session in sessions:
        for row in session:
            freq[str(row["item_id"])] += 1

    item_vocab: dict[str, int] = {}
    reverse_vocab: dict[int, str] = {}
    idx = 1
    for item_id in sorted(freq.keys()):
        if freq[item_id] >= min_freq:
            item_vocab[item_id] = idx
            reverse_vocab[idx] = item_id
            idx += 1
    return item_vocab, reverse_vocab


def _sessions_to_sequences(
    sessions: Sequence[Sequence[Mapping[str, Any]]],
    item_vocab: Mapping[str, int],
    min_session_len: int = 2,
) -> list[list[int]]:
    """Convert grouped sessions to integer sequences using the item vocabulary.

    Sessions with items not in the vocabulary are filtered per-item; sessions
    shorter than *min_session_len* after filtering are dropped entirely.
    """
    sequences: list[list[int]] = []
    for session in sessions:
        seq = []
        for row in session:
            iid = item_vocab.get(str(row["item_id"]))
            if iid is not None:
                seq.append(iid)
        if len(seq) >= min_session_len:
            sequences.append(seq)
    return sequences


def _process_seqs(sequences: Sequence[Sequence[int]]) -> tuple[list[list[int]], list[int]]:
    """Expand sessions into (input_prefix, target) training pairs.

    GCE-GNN pattern: [i1, i2, i3, i4] → ([i1]→i2, [i1,i2]→i3, [i1,i2,i3]→i4).
    """
    out_seqs: list[list[int]] = []
    out_targets: list[int] = []
    for seq in sequences:
        for i in range(1, len(seq)):
            out_seqs.append(list(seq[:i]))
            out_targets.append(seq[i])
    return out_seqs, out_targets


def _split_by_timestamp(
    sessions: Sequence[Sequence[Mapping[str, Any]]],
    test_fraction: float = 0.2,
) -> tuple[list[Sequence[Mapping[str, Any]]], list[Sequence[Mapping[str, Any]]]]:
    """Split sessions into train/test by the earliest timestamp in each session."""

    def _session_time(sess: Sequence[Mapping[str, Any]]) -> float:
        timestamps = [float(r.get("timestamp", 0)) for r in sess]
        return min(timestamps) if timestamps else 0.0

    sorted_sessions = sorted(sessions, key=_session_time)
    split_idx = max(1, int(len(sorted_sessions) * (1.0 - test_fraction)))
    return sorted_sessions[:split_idx], sorted_sessions[split_idx:]


def build_gce_gnn_dataset(
    interactions: Sequence[Mapping[str, Any]],
    target_items: Sequence[str] | None = None,
    dataset_dir: str | Path | None = None,
    config: Mapping[str, Any] | None = None,
    item_vocab: Mapping[str, int] | None = None,
    frozen_split: tuple[
        list[Sequence[Mapping[str, Any]]],
        list[Sequence[Mapping[str, Any]]],
    ] | None = None,
) -> dict[str, Any]:
    """Build a GCE-GNN dataset from unified interaction records.

    Parameters
    ----------
    interactions : sequence of interaction dicts
        Must have ``user_id``, ``item_id``, ``timestamp``, and optionally ``session_id``.
        Ignored when *frozen_split* is provided.
    target_items : optional sequence of raw item IDs (str) to track
    dataset_dir : directory where pickles will be written
    config : optional config overrides (``min_freq``, ``test_fraction``, ``min_session_len``)
    item_vocab : optional pre-built vocabulary (str → int, 1-indexed).
        When provided, the vocabulary is reused as-is and ``min_freq`` is ignored.
    frozen_split : optional pre-computed (train_sessions, test_sessions).
        When provided, *interactions* is ignored and the split is used directly.
        This is the mechanism by which ``build_gce_gnn_dataset_pair`` freezes the
        test set from clean data.

    Returns
    -------
    dict with dataset manifest including paths, vocabularies, counts, and
    ``test_session_keys`` for downstream consistency assertions.
    """
    cfg = dict(config or {})
    min_freq = int(cfg.get("min_freq", 1))
    test_fraction = float(cfg.get("test_fraction", 0.2))
    min_session_len = int(cfg.get("min_session_len", 2))

    if frozen_split is not None:
        train_sessions, test_sessions = frozen_split
        all_sessions = list(train_sessions) + list(test_sessions)
    else:
        all_sessions = _group_sessions(interactions)
        train_sessions, test_sessions = _split_by_timestamp(all_sessions, test_fraction=test_fraction)

    if item_vocab is not None:
        vocab = dict(item_vocab)
        reverse_vocab = {v: k for k, v in vocab.items()}
    else:
        vocab, reverse_vocab = _build_item_vocab(all_sessions, min_freq=min_freq)

    num_items = max(vocab.values()) + 1 if vocab else 1  # +1 because 1-indexed, index 0 = padding

    train_seqs = _sessions_to_sequences(train_sessions, vocab, min_session_len=min_session_len)
    test_seqs = _sessions_to_sequences(test_sessions, vocab, min_session_len=min_session_len)

    train_pairs = _process_seqs(train_seqs)
    test_pairs = _process_seqs(test_seqs)

    # Target item mapping
    target_item_int_ids: list[int] = []
    if target_items:
        for raw_id in target_items:
            int_id = vocab.get(str(raw_id))
            if int_id is not None:
                target_item_int_ids.append(int_id)

    # Test session keys for downstream consistency assertion
    test_session_keys: list[str] = [_session_key(s) for s in test_sessions]

    # Write pickles
    resolved_dir = Path(dataset_dir) if dataset_dir else Path("gce_gnn_dataset")
    resolved_dir.mkdir(parents=True, exist_ok=True)

    with (resolved_dir / "train.txt").open("wb") as f:
        pickle.dump(train_pairs, f)
    with (resolved_dir / "test.txt").open("wb") as f:
        pickle.dump(test_pairs, f)
    with (resolved_dir / "all_train_seq.txt").open("wb") as f:
        pickle.dump(train_seqs, f)

    return {
        "dataset_dir": str(resolved_dir),
        "num_items": num_items,
        "num_train_sessions": len(train_seqs),
        "num_test_sessions": len(test_seqs),
        "num_train_pairs": len(train_pairs[0]) if train_pairs[0] else 0,
        "num_test_pairs": len(test_pairs[0]) if test_pairs[0] else 0,
        "item_vocab": vocab,
        "reverse_vocab": reverse_vocab,
        "target_item_int_ids": target_item_int_ids,
        "test_session_keys": test_session_keys,
    }


def build_gce_gnn_dataset_pair(
    clean_interactions: Sequence[Mapping[str, Any]],
    attacked_interactions: Sequence[Mapping[str, Any]],
    target_items: Sequence[str] | None = None,
    base_dir: str | Path | None = None,
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build both clean and attacked GCE-GNN datasets with shared vocabulary
    and a **frozen test split** derived from clean data only.

    Protocol (frozen-test-split):
      1. Build shared item vocabulary from the union of both interaction sets.
      2. Group clean interactions into sessions; split into train/test by timestamp.
      3. Clean dataset uses that split directly.
      4. Group attacked interactions into sessions.  Partition:
         - Sessions whose key appears in the clean test set → test (use the
           original **clean** version to prevent any contamination).
         - All other sessions (clean train + injected sybil sessions) → train.
      5. Assert: clean and attacked test sets are identical (same session count,
         same test pairs, same test session keys).

    This ensures that injected interactions are replayed into training data only
    and that target-specific metrics are evaluated on identical clean-derived
    target-labeled test cases.

    Parameters
    ----------
    clean_interactions : clean interaction records
    attacked_interactions : interactions including injected sybil records
    target_items : optional raw item IDs to track
    base_dir : parent directory for dataset subdirectories
    config : optional config overrides

    Returns
    -------
    dict with ``clean`` and ``attacked`` dataset manifests plus shared vocabulary.
    """
    cfg = dict(config or {})
    min_freq = int(cfg.get("min_freq", 1))
    test_fraction = float(cfg.get("test_fraction", 0.2))

    # 1. Build shared vocabulary from the union of both interaction sets
    all_interactions = list(clean_interactions) + list(attacked_interactions)
    all_sessions_for_vocab = _group_sessions(all_interactions)
    shared_vocab, shared_reverse = _build_item_vocab(all_sessions_for_vocab, min_freq=min_freq)

    # 2. Compute train/test split from clean data only
    clean_sessions = _group_sessions(clean_interactions)
    clean_train_sessions, clean_test_sessions = _split_by_timestamp(
        clean_sessions, test_fraction=test_fraction,
    )
    frozen_test_keys = {_session_key(s) for s in clean_test_sessions}

    # 3. Group attacked interactions into sessions
    attacked_sessions = _group_sessions(attacked_interactions)

    # 4. Partition attacked sessions:
    #    - test: frozen clean test sessions (NOT attacked versions)
    #    - train: everything else from attacked (clean train + sybil sessions)
    attacked_train_sessions = [
        s for s in attacked_sessions
        if _session_key(s) not in frozen_test_keys
    ]
    # CRITICAL: use the original clean test sessions, not any attacked version
    attacked_frozen_test = list(clean_test_sessions)

    # 5. Build datasets with frozen splits
    resolved_base = Path(base_dir) if base_dir else Path("gce_gnn_datasets")
    clean_dir = resolved_base / "clean"
    attacked_dir = resolved_base / "attacked"

    clean_manifest = build_gce_gnn_dataset(
        interactions=clean_interactions,  # ignored when frozen_split provided
        target_items=target_items,
        dataset_dir=clean_dir,
        config=config,
        item_vocab=shared_vocab,
        frozen_split=(clean_train_sessions, clean_test_sessions),
    )
    attacked_manifest = build_gce_gnn_dataset(
        interactions=attacked_interactions,  # ignored when frozen_split provided
        target_items=target_items,
        dataset_dir=attacked_dir,
        config=config,
        item_vocab=shared_vocab,
        frozen_split=(attacked_train_sessions, attacked_frozen_test),
    )

    # 6. Consistency assertions
    assert clean_manifest["num_test_sessions"] == attacked_manifest["num_test_sessions"], (
        f"Frozen test split violated: clean test sessions = {clean_manifest['num_test_sessions']}, "
        f"attacked test sessions = {attacked_manifest['num_test_sessions']}"
    )
    assert clean_manifest["num_test_pairs"] == attacked_manifest["num_test_pairs"], (
        f"Frozen test split violated: clean test pairs = {clean_manifest['num_test_pairs']}, "
        f"attacked test pairs = {attacked_manifest['num_test_pairs']}"
    )
    assert clean_manifest["test_session_keys"] == attacked_manifest["test_session_keys"], (
        "Frozen test split violated: test session keys differ between clean and attacked"
    )

    return {
        "clean": clean_manifest,
        "attacked": attacked_manifest,
        "shared_vocab": shared_vocab,
        "shared_reverse_vocab": shared_reverse,
        "num_items": max(shared_vocab.values()) + 1 if shared_vocab else 1,
    }
