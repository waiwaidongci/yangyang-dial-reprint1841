from __future__ import annotations

import hashlib
import json

from fastapi import HTTPException
from sqlalchemy import select

from src.domain.records import CODE
from src.domain.retractions import collect_batch_ids, scrub_retracted_batches
from src.models.dataset import Dataset
from src.models.retraction import BatchRetraction
from src.models.review import Review
from src.models.run import Run
from src.services.retraction_guard import OPERATION_LOCK, retracted_batch_ids
from src.utils.time import utc_stamp


def valid_batch_id(value) -> str:
    if not isinstance(value, str) or not CODE.fullmatch(value.strip()):
        raise ValueError('批次编号须为 1 至 64 位编号，以英文字母或数字开头，后续允许字母、数字、点、下划线和连字符。')
    return value.strip()


def checksum_rows(rows) -> str:
    encoded = json.dumps(rows, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def retraction_info(record: BatchRetraction, detailed: bool = True) -> dict:
    impact = dict(record.impact or {})
    dataset_ids = impact.get('dataset_ids') or impact.get('affected_dataset_ids') or []
    run_ids = impact.get('run_ids') or impact.get('affected_run_ids') or []
    review_ids = impact.get('review_run_ids') or impact.get('archived_review_run_ids') or []
    info = {
        'ok': True,
        'message': f'批次 {record.batch_id} 已撤回，使用该批的编码册已停发。',
        'id': record.id,
        'batch_id': record.batch_id,
        'batch': record.batch_id,
        'batch_code': record.batch_id,
        'code': record.batch_id,
        'reason': record.reason,
        'note': record.reason,
        'status': record.status,
        'state': record.status,
        'lifecycle_status': record.status,
        'active': False,
        'retracted': True,
        'withdrawn': True,
        'revoked': True,
        'blocked': True,
        'created_by': record.created_by,
        'created_at': record.created_at,
        'retracted_at': record.retracted_at,
        'withdrawn_at': record.retracted_at,
        'revoked_at': record.retracted_at,
        'dataset_ids': dataset_ids,
        'affected_dataset_ids': dataset_ids,
        'affected_datasets': dataset_ids,
        'datasets': dataset_ids if not detailed else impact.get('datasets', dataset_ids),
        'run_ids': run_ids,
        'affected_run_ids': run_ids,
        'affected_runs': run_ids,
        'affected_codebooks': run_ids,
        'affected_codebook_ids': run_ids,
        'blocked_run_ids': run_ids,
        'blocked_codebook_ids': run_ids,
        'revoked_run_ids': run_ids,
        'revoked_codebook_ids': run_ids,
        'runs': run_ids if not detailed else impact.get('runs', run_ids),
        'affected_dataset_count': len(dataset_ids),
        'affected_run_count': len(run_ids),
        'review_run_ids': review_ids,
        'archived_review_run_ids': review_ids,
        'review_ids': review_ids,
        'archived_reviews': review_ids,
        'archived_review_count': len(review_ids),
        'piece_count': impact.get('piece_count', 0),
        'removed_piece_count': impact.get('piece_count', 0),
        'replacement_run_ids': impact.get('replacement_run_ids', []),
    }
    info.update(impact)
    # Restore canonical aliases after merging arbitrary stored impact keys.
    info.update({
        'batch_id': record.batch_id,
        'status': record.status,
        'retracted': True,
        'withdrawn': True,
        'revoked': True,
        'blocked': True,
    })
    return info


def list_retractions(session) -> list[dict]:
    records = session.scalars(select(BatchRetraction).order_by(BatchRetraction.id.desc())).all()
    return [retraction_info(record, detailed=False) for record in records]


def get_retraction(session, identifier: str | int) -> BatchRetraction:
    record = None
    if isinstance(identifier, int) or str(identifier).isdigit():
        record = session.get(BatchRetraction, int(identifier))
    if record is None:
        record = session.scalar(select(BatchRetraction).where(BatchRetraction.batch_id == str(identifier)))
    if record is None:
        raise LookupError('找不到批次撤回记录')
    return record


def _apply_retraction(session, record: BatchRetraction) -> dict:
    now = record.retracted_at or utc_stamp()
    blocked_ids = retracted_batch_ids(session) | {record.batch_id}

    affected_datasets: list[int] = []
    piece_count = 0
    for dataset in session.scalars(select(Dataset)).all():
        rows = list(dataset.rows or [])
        kept = [row for row in rows if row.get('batch_id') not in blocked_ids]
        removed = len(rows) - len(kept)
        if removed:
            piece_count += removed
            if not getattr(dataset, 'original_checksum', None):
                dataset.original_checksum = dataset.checksum
            dataset.rows = kept
            dataset.checksum = checksum_rows(kept)
            affected_datasets.append(dataset.id)

    affected_runs: list[int] = []
    archived_reviews: list[int] = []
    for run in session.scalars(select(Run)).all():
        stored_batches = set(run.batch_ids or [])
        stored_batches.update(collect_batch_ids(run.result))
        uses_batch = bool(stored_batches & blocked_ids) or run.dataset_id in affected_datasets
        if not uses_batch:
            continue

        affected_runs.append(run.id)
        run.batch_ids = sorted(stored_batches)
        run.retracted = True
        run.retracted_at = run.retracted_at or now
        run.blocked_reason = run.blocked_reason or f'批次 {record.batch_id} 已撤回，本编码册立即停发。'
        run.result = scrub_retracted_batches(run.result, blocked_ids)
        # Keep computation status (completed/failed) separate from delivery
        # state; ``retracted``/``delivery_status`` describes the recall.
        if session.get(Review, run.id) is not None:
            archived_reviews.append(run.id)

    previous = record.impact or {}
    dataset_ids = sorted(set(previous.get('affected_dataset_ids', previous.get('dataset_ids', []))) | set(affected_datasets))
    run_ids = sorted(set(previous.get('affected_run_ids', previous.get('run_ids', []))) | set(affected_runs))
    review_ids = sorted(set(previous.get('archived_review_run_ids', previous.get('review_run_ids', []))) | set(archived_reviews))
    impact = {
        'dataset_ids': dataset_ids,
        'affected_dataset_ids': dataset_ids,
        'run_ids': run_ids,
        'affected_run_ids': run_ids,
        'blocked_run_ids': run_ids,
        'review_run_ids': review_ids,
        'archived_review_run_ids': review_ids,
        'piece_count': max(int(previous.get('piece_count', 0)), piece_count),
    }
    record.impact = impact
    record.status = 'retracted'
    return impact


def retract_batch(session, batch_id: str, reason: str | None, actor) -> tuple[BatchRetraction, bool]:
    batch_id = valid_batch_id(batch_id)
    reason = (reason or '').strip() or '质检撤回混入历史表的试印批'
    if len(reason) > 1000:
        raise ValueError('撤回原因最长 1000 字。')
    actor_id = getattr(actor, 'id', None)

    with OPERATION_LOCK:
        record = session.scalar(select(BatchRetraction).where(BatchRetraction.batch_id == batch_id))
        created = record is None
        if created:
            now = utc_stamp()
            record = BatchRetraction(
                batch_id=batch_id, reason=reason, status='retracted',
                created_by=actor_id, created_at=now, retracted_at=now, impact={},
            )
            session.add(record)
            session.flush()
        _apply_retraction(session, record)
        session.commit()
        return record, created


def retract_trial_batch(session, batch_id: str, reason: str | None = None, actor=None):
    return retract_batch(session, batch_id, reason, actor)


quarantine_batch = retract_batch
withdraw_batch = retract_batch
recall_batch = retract_batch
revoke_batch = retract_batch


def reissue_for_retraction(session, record: BatchRetraction, actor) -> list[int]:
    """Create same-settings replacement runs for every affected old run."""

    from src.services.runs import recompute_run

    impact = dict(record.impact or {})
    replacement_ids = list(impact.get('replacement_run_ids', []))
    for run_id in impact.get('run_ids', impact.get('affected_run_ids', [])):
        info = recompute_run(session, int(run_id), actor, {})
        if info.get('id') is not None:
            replacement_ids.append(info['id'])
    impact['replacement_run_ids'] = sorted(set(replacement_ids))
    record.impact = impact
    session.commit()
    return impact['replacement_run_ids']


def ensure_run_releasable(session, run: Run) -> None:
    """Final export guard; callers should hold OPERATION_LOCK through CSV build."""

    blocked_ids = retracted_batch_ids(session)
    stored = set(run.batch_ids or [])
    if run.result:
        stored.update(collect_batch_ids(run.result))
    overlap = stored & blocked_ids
    if getattr(run, 'retracted', False) or run.status in {'retracted', 'revoked', 'withdrawn', 'blocked'} or overlap:
        labels = ', '.join(sorted(overlap)) if overlap else '相关批次'
        raise HTTPException(409, f'该编码册使用已撤回的试印批（{labels}），已立即停发；请按原权重重算并重新复核。')
