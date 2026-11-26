"""Process-wide guards and tombstone queries for batch retraction."""

from __future__ import annotations

import threading
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.retraction import BatchRetraction

# FastAPI sync endpoints run in a thread pool.  This RLock makes the
# check-then-commit sections of retraction, run finalization, review and
# delivery linearizable within the service process.
OPERATION_LOCK = threading.RLock()

BLOCKED_RUN_STATUSES = {'retracted', 'revoked', 'withdrawn', 'blocked', 'stale'}


def retracted_batch_ids(session: Session) -> set[str]:
    return set(session.scalars(select(BatchRetraction.batch_id)).all())


def assert_batches_not_retracted(session: Session, batch_ids: Iterable[str]) -> set[str]:
    blocked = retracted_batch_ids(session)
    overlap = blocked.intersection(batch_ids)
    if overlap:
        raise RuntimeError(f'批次已撤回：{", ".join(sorted(overlap))}')
    return overlap


def run_is_blocked(run, session: Session | None = None) -> bool:
    if bool(getattr(run, 'retracted', False)):
        return True
    if getattr(run, 'status', None) in BLOCKED_RUN_STATUSES:
        return True
    if session is not None:
        stored = set(getattr(run, 'batch_ids', None) or [])
        if stored & retracted_batch_ids(session):
            return True
    return False
