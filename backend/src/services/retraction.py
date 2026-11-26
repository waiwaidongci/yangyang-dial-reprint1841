"""Singular module-name alias for batch retraction services."""

from src.services.retractions import (
    ensure_run_releasable,
    get_retraction,
    list_retractions,
    retract_batch,
    retract_trial_batch,
    retraction_info,
    valid_batch_id,
)

withdraw_batch = retract_batch
recall_batch = retract_batch
revoke_batch = retract_batch

__all__ = [
    'ensure_run_releasable', 'get_retraction', 'list_retractions',
    'retract_batch', 'retract_trial_batch', 'retraction_info', 'valid_batch_id',
    'withdraw_batch', 'recall_batch', 'revoke_batch',
]
