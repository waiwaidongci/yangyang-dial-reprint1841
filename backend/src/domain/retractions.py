"""Pure helpers for globally retracted production batches.

A retracted batch is permanently tombstoned.  Imported tables and frozen run
results are filtered through these helpers so that re-uploading an old CSV
cannot make the batch visible again.
"""

from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from typing import Any

_DELETE = object()


def normalize_batch_ids(batch_ids: Iterable[str] | None) -> set[str]:
    if not batch_ids:
        return set()
    return {str(batch_id).strip() for batch_id in batch_ids if batch_id is not None and str(batch_id).strip()}


def drop_batches(rows: Iterable[dict[str, Any]], batch_ids: Iterable[str] | None) -> list[dict[str, Any]]:
    """Return rows without records belonging to any retracted batch."""

    blocked = normalize_batch_ids(batch_ids)
    if not blocked:
        return [dict(row) for row in rows]
    return [dict(row) for row in rows if row.get("batch_id") not in blocked]


def row_uses_retracted_batch(row: dict[str, Any], batch_ids: Iterable[str] | None) -> bool:
    blocked = normalize_batch_ids(batch_ids)
    return row.get("batch_id") in blocked


def collect_batch_ids(value: Any) -> set[str]:
    """Collect exact ``batch_id`` values from an arbitrary JSON-like result."""

    found: set[str] = set()
    if isinstance(value, dict):
        batch_id = value.get("batch_id")
        if batch_id is not None:
            found.add(str(batch_id))
        for child in value.values():
            found.update(collect_batch_ids(child))
    elif isinstance(value, list | tuple):
        for child in value:
            found.update(collect_batch_ids(child))
    return found


def result_uses_batches(result: dict[str, Any] | None, batch_ids: Iterable[str] | None) -> bool:
    blocked = normalize_batch_ids(batch_ids)
    if not blocked or not result:
        return False
    return bool(collect_batch_ids(result) & blocked)


def scrub_retracted_batches(result: dict[str, Any] | None,
                            batch_ids: Iterable[str] | None) -> dict[str, Any] | None:
    """Remove piece rows and per-batch comparison rows for retracted batches."""

    blocked = normalize_batch_ids(batch_ids)
    if result is None:
        return None
    if not blocked:
        return deepcopy(result)

    def scrub(value: Any) -> Any:
        if isinstance(value, dict):
            if value.get("batch_id") in blocked:
                return _DELETE
            # holdout_comparison stores the batch identifier in ``scope``.
            if value.get("scope") in blocked:
                return _DELETE
            cleaned: dict[str, Any] = {}
            for key, child in value.items():
                cleaned_child = scrub(child)
                if cleaned_child is not _DELETE:
                    cleaned[key] = cleaned_child
            return cleaned
        if isinstance(value, list):
            cleaned_list = []
            for child in value:
                cleaned_child = scrub(child)
                if cleaned_child is not _DELETE:
                    cleaned_list.append(cleaned_child)
            return cleaned_list
        if isinstance(value, tuple):
            return tuple(scrub(child) for child in value if scrub(child) is not _DELETE)
        return deepcopy(value)

    cleaned = scrub(result)
    return cleaned if cleaned is not _DELETE else {}


def history_is_fittable(rows: Iterable[dict[str, Any]]) -> bool:
    """The retraction-safe minimum is the same production minimum as import."""

    rows = list(rows)
    train = [row for row in rows if row.get("split") == "train"]
    return len(train) >= 6 and len({row.get("batch_id") for row in train}) >= 3


__all__ = [
    "collect_batch_ids",
    "drop_batches",
    "history_is_fittable",
    "normalize_batch_ids",
    "result_uses_batches",
    "row_uses_retracted_batch",
    "scrub_retracted_batches",
]
