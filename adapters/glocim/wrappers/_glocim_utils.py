"""Internal helpers shared by the staged GLoCIM wrappers."""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any, Iterable, Mapping

DEFAULT_GLOCIM_ROOT = Path("/home/zhuzy/projects/GLoCIM_simple")


def stable_unique(items: Iterable[Any]) -> list[Any]:
    """Return a stable unique list."""

    result: list[Any] = []
    seen: set[Any] = set()
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def normalize_positive_ids(items: Iterable[Any]) -> list[int]:
    """Normalize an iterable into positive integer ids."""

    normalized: list[int] = []
    for item in items:
        try:
            value = int(item)
        except (TypeError, ValueError):
            continue
        if value <= 0:
            continue
        normalized.append(value)
    return normalized


def load_pickle(path: str | Path) -> Any:
    """Load a pickle file from disk."""

    with Path(path).open("rb") as handle:
        return pickle.load(handle)


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Merge nested mappings recursively."""

    result = dict(base)
    for key, value in override.items():
        if isinstance(result.get(key), Mapping) and isinstance(value, Mapping):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def parse_yaml_subset(path: str | Path) -> dict[str, Any]:
    """Parse a small YAML subset used by the staged config wrapper.

    Supported:
    - nested dictionaries based on indentation
    - scalar `key: value` pairs
    - comments introduced by `#`

    Intentionally ignored:
    - list items such as `- foo`
    - anchors, aliases, and complex YAML syntax
    """

    target = Path(path)
    if not target.exists():
        return {}

    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]

    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        stripped = line.lstrip(" ")
        if stripped.startswith("- "):
            continue
        indent = len(line) - len(stripped)
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()

        key, separator, raw_value = stripped.partition(":")
        if not separator:
            continue
        key = key.strip()
        value = raw_value.strip()
        parent = stack[-1][1]
        if not value:
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
            continue
        parent[key] = parse_scalar(value)

    return root


def parse_scalar(raw_value: str) -> Any:
    """Parse a light-weight YAML scalar."""

    if raw_value in {"true", "True"}:
        return True
    if raw_value in {"false", "False"}:
        return False
    if raw_value in {"null", "None"}:
        return None
    if raw_value.startswith(("'", '"')) and raw_value.endswith(("'", '"')):
        return raw_value[1:-1]
    try:
        return int(raw_value)
    except ValueError:
        pass
    try:
        return float(raw_value)
    except ValueError:
        pass
    return raw_value


def flatten_vector(raw_vector: Any) -> list[float]:
    """Normalize a nested list-like object into one flat float vector."""

    value = raw_vector
    while (
        isinstance(value, (list, tuple))
        and len(value) == 1
        and isinstance(value[0], (list, tuple))
    ):
        value = value[0]

    if not isinstance(value, (list, tuple)):
        return []

    result: list[float] = []
    for item in value:
        try:
            result.append(float(item))
        except (TypeError, ValueError):
            return []
    return result


def dot(left: list[float], right: list[float]) -> float:
    """Compute a dot product for same-length float vectors."""

    if not left or not right:
        return 0.0
    size = min(len(left), len(right))
    return float(sum(left[index] * right[index] for index in range(size)))
