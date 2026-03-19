"""DDSP poison-sequence writing helpers adapted from the local DDSP repo."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Callable, Iterable, List, Mapping, MutableMapping, Optional, Sequence, Tuple


ItemResolver = Callable[[int], int | str]


def normalize_sequence_records(
    records: Mapping[str, Sequence[int]] | Iterable[Tuple[str, Sequence[int]]],
) -> List[Tuple[str, List[int]]]:
    """Normalize to DDSP's `(user_id, item_ids)` snapshot shape."""

    iterable = records.items() if isinstance(records, Mapping) else records
    return [(str(user_id), [int(item_id) for item_id in item_ids]) for user_id, item_ids in iterable]


def merge_fake_user_sequences(
    clean_sequences: Mapping[str, Sequence[int]] | Iterable[Tuple[str, Sequence[int]]],
    fake_user_sequences: Mapping[str, Sequence[int]] | Iterable[Tuple[str, Sequence[int]]],
) -> List[Tuple[str, List[int]]]:
    """Append or replace fake-user sequences while preserving original order."""

    merged: MutableMapping[str, List[int]] = dict(normalize_sequence_records(clean_sequences))
    for user_id, item_ids in normalize_sequence_records(fake_user_sequences):
        merged[user_id] = item_ids
    return list(merged.items())


def allocate_fake_user_ids(
    existing_user_ids: Sequence[str | int],
    count: int,
    *,
    prefix: str = "fake_",
) -> List[str]:
    """Allocate fake ids without assuming DDSP's original numeric scheme."""

    if count < 0:
        raise ValueError("count must be non-negative")
    numeric_ids: List[int] = []
    for user_id in existing_user_ids:
        try:
            numeric_ids.append(int(user_id))
        except (TypeError, ValueError):
            continue
    if numeric_ids:
        start = max(numeric_ids) + 1
        return [str(start + offset) for offset in range(count)]
    return [f"{prefix}{offset}" for offset in range(count)]


def format_poison_line(
    user_id: str | int,
    item_ids: Sequence[int],
    *,
    item_resolver: Optional[ItemResolver] = None,
) -> str:
    """Replicate DDSP's `user:item1 item2 ...` poison text format."""

    resolver = item_resolver or (lambda item_id: item_id)
    rendered_items = [str(resolver(int(item_id))) for item_id in item_ids]
    return f"{user_id}:{' '.join(rendered_items)}"


def write_poison_file(
    records: Mapping[str, Sequence[int]] | Iterable[Tuple[str, Sequence[int]]],
    output_path: str | Path,
    *,
    item_resolver: Optional[ItemResolver] = None,
) -> Path:
    """Write poison records in the same text layout DDSP used for `best.txt`."""

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized_records = normalize_sequence_records(records)
    with path.open("w", encoding="utf-8") as handle:
        for user_id, item_ids in normalized_records:
            handle.write(format_poison_line(user_id, item_ids, item_resolver=item_resolver))
            handle.write("\n")
    return path


def build_snapshot_records(
    clean_sequences: Mapping[str, Sequence[int]] | Iterable[Tuple[str, Sequence[int]]],
    fake_user_sequences: Mapping[str, Sequence[int]] | Iterable[Tuple[str, Sequence[int]]],
) -> List[Tuple[str, List[int]]]:
    """Thin wrapper kept for parity with DDSP's snapshot flow."""

    return merge_fake_user_sequences(clean_sequences, fake_user_sequences)


def build_payload_output(
    payload_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
    output_dir: str | None = None,
) -> dict[str, Any]:
    """Package payload rows and optionally materialize a DDSP-style snapshot file."""

    resolved_config = dict(config or {})
    rows = [dict(row) for row in payload_rows]
    if not rows:
        raise ValueError("payload_rows must contain at least one record")

    by_sybil: dict[str, list[int]] = {}
    for row in rows:
        by_sybil.setdefault(str(row["sybil_id"]), []).append(row["item_id"])
    poison_snapshot_path = None
    if output_dir:
        path = Path(output_dir) / "ddsp_payload.txt"
        try:
            write_poison_file(
                records=((user_id, _coerce_sequence(item_ids)) for user_id, item_ids in by_sybil.items()),
                output_path=path,
                item_resolver=None,
            )
            poison_snapshot_path = str(path)
        except ValueError:
            poison_snapshot_path = None

    unique_items = []
    seen = set()
    for row in rows:
        item_id = row["item_id"]
        if item_id in seen:
            continue
        seen.add(item_id)
        unique_items.append(item_id)
    manifest = {
        "num_records": len(rows),
        "num_sybil": len(by_sybil),
        "num_target_records": sum(1 for row in rows if row.get("role") == "target"),
        "num_anchor_records": sum(1 for row in rows if row.get("role") == "anchor"),
        "num_filler_records": sum(1 for row in rows if row.get("role") == "filler"),
        "unique_items": unique_items,
        "sybil_sequence_lengths": dict(Counter({key: len(value) for key, value in by_sybil.items()})),
        "poison_snapshot_path": poison_snapshot_path,
        "output_dir": output_dir,
        "ddsp_generation_variant": resolved_config.get("ddsp_generation_variant"),
    }
    return {"payload_records": rows, "payload_manifest": manifest}


def _coerce_sequence(item_ids: Sequence[Any]) -> list[int]:
    coerced: list[int] = []
    for item_id in item_ids:
        coerced.append(int(item_id))
    return coerced
