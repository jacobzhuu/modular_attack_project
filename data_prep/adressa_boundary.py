"""Adressa input-boundary helpers for alignment reports and sensitivity scans."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import unquote, urlparse

from data_prep.prepare_adressa import prepare_adressa_dataset
from pipelines.minimal_attack_pipeline import run_minimal_attack_pipeline


def build_adressa_id_alignment_report(
    data_dir: str | Path,
    processed_split: str = "train",
    raw_subset: str = "one_week",
    max_raw_files: int | None = None,
    max_events: int | None = None,
    unresolved_sample_size: int = 10,
) -> dict[str, Any]:
    """Build a stable raw-to-processed Adressa item-id alignment report.

    Matching priority is intentionally conservative:

    1. exact raw `title` -> unique processed `news.tsv` title
    2. normalized raw `title` -> unique normalized processed title
    3. normalized `canonicalUrl` slug -> unique normalized processed title

    If multiple processed news ids survive any step, the item remains
    unresolved as `ambiguous_*` instead of forcing a brittle match.
    """

    processed_index = load_adressa_processed_news_index(data_dir=data_dir, split=processed_split)
    raw_items, raw_meta = collect_adressa_raw_items(
        data_dir=data_dir,
        raw_subset=raw_subset,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )

    exact_title_index = _index_processed_news(processed_index, key="title")
    normalized_title_index = _index_processed_news(processed_index, key="normalized_title")

    alignments: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()
    match_field_counts: Counter[str] = Counter()
    reason_counts: Counter[str] = Counter()
    unresolved_examples: list[dict[str, Any]] = []

    for raw_item in raw_items:
        alignment = _align_one_raw_item(
            raw_item=raw_item,
            exact_title_index=exact_title_index,
            normalized_title_index=normalized_title_index,
        )
        alignments.append(alignment)
        status_counts[alignment["status"]] += 1
        reason_counts[str(alignment.get("reason") or "none")] += 1
        if alignment.get("match_field"):
            match_field_counts[str(alignment["match_field"])] += 1
        if alignment["status"] != "matched" and len(unresolved_examples) < max(1, int(unresolved_sample_size)):
            unresolved_examples.append(
                {
                    "raw_item_id": alignment["raw_item_id"],
                    "raw_title": alignment.get("raw_title"),
                    "status": alignment["status"],
                    "reason": alignment.get("reason"),
                    "candidate_processed_ids": alignment.get("candidate_processed_ids", [])[:5],
                }
            )

    total_raw_items = len(raw_items)
    matched_items = status_counts["matched"]
    unresolved_items = total_raw_items - matched_items
    ambiguous_items = sum(
        count for reason, count in reason_counts.items()
        if reason.startswith("ambiguous_")
    )
    hard_unmatched_items = int(reason_counts.get("unmatched", 0))
    match_rate = round((matched_items / total_raw_items), 6) if total_raw_items else 0.0

    return {
        "scan_scope": {
            "raw_subset": raw_subset,
            "processed_split": processed_split,
            "max_raw_files": max_raw_files,
            "max_events": max_events,
        },
        "total_raw_items": total_raw_items,
        "matched_items": matched_items,
        "unmatched_items": unresolved_items,
        "ambiguous_items": ambiguous_items,
        "hard_unmatched_items": hard_unmatched_items,
        "match_rate": match_rate,
        "processed_news_items": len(processed_index),
        "raw_events_scanned": raw_meta["raw_events_scanned"],
        "raw_files_scanned": raw_meta["raw_files_scanned"],
        "match_field_counts": dict(match_field_counts),
        "status_counts": dict(status_counts),
        "reason_counts": dict(reason_counts),
        "used_match_fields": [field for field, count in match_field_counts.items() if count > 0],
        "unresolved_examples": unresolved_examples,
        "alignments": alignments,
    }


def load_adressa_processed_news_index(
    data_dir: str | Path,
    split: str = "train",
) -> list[dict[str, Any]]:
    """Load processed Adressa `news.tsv` rows with normalized title keys."""

    news_path = Path(data_dir) / split / "news.tsv"
    if not news_path.exists():
        raise FileNotFoundError(f"Adressa processed news file not found: {news_path}")

    rows: list[dict[str, Any]] = []
    with news_path.open("r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            news_id = str(parts[0])
            title = parts[3]
            rows.append(
                {
                    "news_id": news_id,
                    "title": title,
                    "normalized_title": _normalize_text(title),
                }
            )
    return rows


def collect_adressa_raw_items(
    data_dir: str | Path,
    raw_subset: str = "one_week",
    max_raw_files: int | None = None,
    max_events: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Collect unique raw Adressa article-like items from JSON logs."""

    raw_dir = Path(data_dir) / "raw" / raw_subset
    if not raw_dir.exists():
        raise FileNotFoundError(f"Adressa raw directory not found: {raw_dir}")

    raw_files = sorted(path for path in raw_dir.iterdir() if path.is_file())
    if max_raw_files is not None:
        raw_files = raw_files[:max(0, int(max_raw_files))]

    items_by_raw_id: dict[str, dict[str, Any]] = {}
    raw_events_scanned = 0
    for raw_file in raw_files:
        with raw_file.open("r", encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                if max_events is not None and raw_events_scanned >= max_events:
                    return list(items_by_raw_id.values()), {
                        "raw_events_scanned": raw_events_scanned,
                        "raw_files_scanned": len(raw_files),
                    }
                raw_events_scanned += 1
                parsed = _parse_raw_event(line)
                if parsed is None:
                    continue
                raw_item_id = parsed.get("id") or parsed.get("canonicalUrl")
                if not raw_item_id:
                    continue
                item = items_by_raw_id.setdefault(
                    str(raw_item_id),
                    {
                        "raw_item_id": str(raw_item_id),
                        "raw_title": parsed.get("title"),
                        "normalized_title": _normalize_text(parsed.get("title")),
                        "canonical_url": parsed.get("canonicalUrl") or parsed.get("url"),
                        "canonical_slug": _canonical_slug(parsed.get("canonicalUrl") or parsed.get("url")),
                    },
                )
                if not item.get("raw_title") and parsed.get("title"):
                    item["raw_title"] = parsed.get("title")
                    item["normalized_title"] = _normalize_text(parsed.get("title"))
                if not item.get("canonical_url") and (parsed.get("canonicalUrl") or parsed.get("url")):
                    item["canonical_url"] = parsed.get("canonicalUrl") or parsed.get("url")
                    item["canonical_slug"] = _canonical_slug(item["canonical_url"])

    return list(items_by_raw_id.values()), {
        "raw_events_scanned": raw_events_scanned,
        "raw_files_scanned": len(raw_files),
    }


def run_adressa_sensitivity_scan(
    data_dir: str | Path,
    config_path: str | Path,
    raw_subset: str = "one_week",
    max_raw_files: int = 2,
    max_events: int = 40000,
    session_gap_values: tuple[int, ...] = (900, 1800, 3600),
    bucket_size_values: tuple[int, ...] = (900, 1800, 3600),
) -> dict[str, Any]:
    """Run a small Adressa boundary scan over session gaps and bucket sizes."""

    base_config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []

    for session_gap_seconds in session_gap_values:
        dataset = prepare_adressa_dataset(
            data_dir=data_dir,
            split="raw",
            raw_subset=raw_subset,
            max_raw_files=max_raw_files,
            max_events=max_events,
            max_interactions=None,
            session_gap_seconds=session_gap_seconds,
        )
        base_interactions = dataset["interactions"]
        target_item = _pick_target_item(base_interactions)
        for bucket_size in bucket_size_values:
            config = dict(base_config)
            config["session_gap_seconds"] = int(session_gap_seconds)
            config["bucket_size"] = int(bucket_size)
            config["time_bucket_size"] = int(bucket_size)

            result = run_minimal_attack_pipeline(
                base_interactions=base_interactions,
                target_item=target_item,
                config=config,
            )
            graph_manifest = result["graph_inputs"]["graph_builder_manifest"]
            graph_update_manifest = result["graph_update_manifest"]
            results.append(
                {
                    "session_gap_seconds": int(session_gap_seconds),
                    "bucket_size": int(bucket_size),
                    "num_sessions": dataset["manifest"]["num_sessions"],
                    "organic_time_range": dataset["manifest"]["time_range"],
                    "merged_time_range": graph_update_manifest["time_range"],
                    "num_nodes": graph_manifest["num_nodes"],
                    "num_edges": graph_manifest["num_edges"],
                    "num_time_buckets": graph_manifest.get("num_time_buckets"),
                    "edge_density": graph_manifest.get("edge_density"),
                    "average_degree": graph_manifest.get("average_degree"),
                    "bridge_candidates": len(result["bridge_candidates"]),
                    "timing_allocations": len(result["timing_allocations"]),
                    "alignment_scores": len(result["alignment_scores"]),
                    "payload_records": len(result["payload_records"]),
                }
            )

    return {
        "scan_scope": {
            "raw_subset": raw_subset,
            "max_raw_files": max_raw_files,
            "max_events": max_events,
        },
        "results": results,
        "recommended_defaults": recommend_adressa_defaults(results),
    }


def recommend_adressa_defaults(results: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Recommend a conservative Adressa default from the sensitivity results."""

    if not results:
        return {
            "session_gap_seconds": 1800,
            "bucket_size": 1800,
            "reason": "no scan results available",
        }

    by_pair = {
        (int(row["session_gap_seconds"]), int(row["bucket_size"])): row
        for row in results
    }
    preferred_pair = (1800, 1800)
    if preferred_pair in by_pair:
        row = by_pair[preferred_pair]
        return {
            "session_gap_seconds": preferred_pair[0],
            "bucket_size": preferred_pair[1],
            "reason": (
                "balances session preservation and time-bucket separation without "
                "collapsing to a single bucket or over-fragmenting the graph"
            ),
            "supporting_stats": {
                "num_sessions": row["num_sessions"],
                "num_edges": row["num_edges"],
                "num_time_buckets": row["num_time_buckets"],
                "edge_density": row.get("edge_density"),
            },
        }

    # Conservative fallback: choose the result with a middle bucket count first,
    # then the one closest to 1800/1800.
    ranked = sorted(
        results,
        key=lambda row: (
            abs(int(row.get("num_time_buckets") or 0) - 2),
            abs(int(row["session_gap_seconds"]) - 1800),
            abs(int(row["bucket_size"]) - 1800),
        ),
    )
    selected = ranked[0]
    return {
        "session_gap_seconds": int(selected["session_gap_seconds"]),
        "bucket_size": int(selected["bucket_size"]),
        "reason": "selected as the most stable middle-ground among scanned settings",
        "supporting_stats": {
            "num_sessions": selected["num_sessions"],
            "num_edges": selected["num_edges"],
            "num_time_buckets": selected["num_time_buckets"],
            "edge_density": selected.get("edge_density"),
        },
    }


def _align_one_raw_item(
    raw_item: Mapping[str, Any],
    exact_title_index: Mapping[str, list[str]],
    normalized_title_index: Mapping[str, list[str]],
) -> dict[str, Any]:
    """Apply the conservative raw-to-processed alignment rules to one item."""

    title = raw_item.get("raw_title")
    normalized_title = raw_item.get("normalized_title")
    canonical_slug = raw_item.get("canonical_slug")

    exact_candidates = _stable_unique(exact_title_index.get(str(title), [])) if title else []
    if len(exact_candidates) == 1:
        return _matched_alignment(raw_item, exact_candidates[0], "exact_title")
    if len(exact_candidates) > 1:
        return _unresolved_alignment(raw_item, "ambiguous_exact_title", exact_candidates)

    normalized_candidates = _stable_unique(normalized_title_index.get(str(normalized_title), [])) if normalized_title else []
    if len(normalized_candidates) == 1:
        return _matched_alignment(raw_item, normalized_candidates[0], "normalized_title")
    if len(normalized_candidates) > 1:
        return _unresolved_alignment(raw_item, "ambiguous_normalized_title", normalized_candidates)

    slug_candidates = _stable_unique(normalized_title_index.get(str(canonical_slug), [])) if canonical_slug else []
    if len(slug_candidates) == 1:
        return _matched_alignment(raw_item, slug_candidates[0], "canonical_slug")
    if len(slug_candidates) > 1:
        return _unresolved_alignment(raw_item, "ambiguous_canonical_slug", slug_candidates)

    return _unresolved_alignment(raw_item, "unmatched", [])


def _matched_alignment(raw_item: Mapping[str, Any], processed_news_id: str, match_field: str) -> dict[str, Any]:
    """Build one matched alignment row."""

    return {
        "raw_item_id": raw_item.get("raw_item_id"),
        "raw_title": raw_item.get("raw_title"),
        "processed_news_id": processed_news_id,
        "status": "matched",
        "match_field": match_field,
        "reason": match_field,
        "candidate_processed_ids": [processed_news_id],
    }


def _unresolved_alignment(raw_item: Mapping[str, Any], reason: str, candidate_ids: list[str]) -> dict[str, Any]:
    """Build one unresolved alignment row with explicit candidate output."""

    return {
        "raw_item_id": raw_item.get("raw_item_id"),
        "raw_title": raw_item.get("raw_title"),
        "processed_news_id": None,
        "status": "unresolved",
        "match_field": None,
        "reason": reason,
        "candidate_processed_ids": list(candidate_ids),
    }


def _index_processed_news(rows: list[Mapping[str, Any]], key: str) -> dict[str, list[str]]:
    """Index processed Adressa news rows by one deterministic key."""

    index: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        value = row.get(key)
        news_id = row.get("news_id")
        if value and news_id:
            index[str(value)].append(str(news_id))
    return index


def _parse_raw_event(line: str) -> dict[str, Any] | None:
    """Parse one raw Adressa JSON line into a mapping."""

    text = line.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed


def _normalize_text(text: Any) -> str | None:
    """Normalize text conservatively for exact-but-explainable matching."""

    if text is None:
        return None
    normalized = unquote(str(text))
    normalized = unicodedata.normalize("NFKC", normalized).casefold().strip()
    normalized = re.sub(r"[_-]+", " ", normalized)
    normalized = re.sub(r"[^\w\s]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized or None


def _canonical_slug(url: Any) -> str | None:
    """Extract a normalized canonical slug from a raw Adressa URL."""

    if not url:
        return None
    path = urlparse(str(url)).path
    if not path:
        return None
    last_segment = path.rstrip("/").split("/")[-1]
    last_segment = re.sub(r"\.[^.]+$", "", last_segment)
    last_segment = re.sub(r"-\d+[a-z]?$", "", last_segment)
    return _normalize_text(last_segment)


def _pick_target_item(interactions: list[Mapping[str, Any]]) -> str:
    """Pick a small deterministic target item from one prepared interaction set."""

    item_counts = Counter(str(row["item_id"]) for row in interactions)
    return item_counts.most_common(1)[0][0]


def _stable_unique(values: list[str]) -> list[str]:
    """Return unique values in first-seen order without extra dependencies."""

    unique_values: list[str] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values
