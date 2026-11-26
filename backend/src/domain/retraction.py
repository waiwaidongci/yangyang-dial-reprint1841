"""Singular module-name alias for retraction domain helpers."""

from src.domain.retractions import (
    collect_batch_ids,
    drop_batches,
    history_is_fittable,
    normalize_batch_ids,
    result_uses_batches,
    row_uses_retracted_batch,
    scrub_retracted_batches,
)

remove_retracted_batch = drop_batches
filter_retracted_batches = drop_batches

__all__ = [
    'collect_batch_ids', 'drop_batches', 'filter_retracted_batches',
    'history_is_fittable', 'normalize_batch_ids', 'remove_retracted_batch',
    'result_uses_batches', 'row_uses_retracted_batch', 'scrub_retracted_batches',
]
