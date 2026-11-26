import math

from fastapi import HTTPException
from sqlalchemy import select

from src.constants.workflow import Decision, Role, RunStatus
from src.domain.project import SPEC
from src.domain.retractions import scrub_retracted_batches
from src.models.review import Review
from src.models.run import Run
from src.schemas.runs import RunCreate
from src.services.catalog import get_dataset
from src.services.execution import calculate
from src.services.retraction_guard import OPERATION_LOCK, retracted_batch_ids, run_is_blocked
from src.services.retractions import ensure_run_releasable
from src.utils.time import utc_stamp


def run_info(run, review):
    fields = ('id', 'label', 'dataset_id', 'created_at', 'status', 'settings')
    blocked = run_is_blocked(run)
    data = {key: getattr(run, key) for key in fields}
    data.update({
        'decision': review.decision if review else None,
        'state': 'retracted' if blocked else run.status,
        'batch_ids': getattr(run, 'batch_ids', None) or [],
        'retracted': blocked,
        'is_retracted': blocked,
        'withdrawn': blocked,
        'is_withdrawn': blocked,
        'revoked': blocked,
        'is_revoked': blocked,
        'blocked': blocked,
        'is_blocked': blocked,
        'suspended': blocked,
        'retracted_at': getattr(run, 'retracted_at', None),
        'blocked_reason': getattr(run, 'blocked_reason', None),
        'replaces_run_id': getattr(run, 'replaces_run_id', None),
        'source_run_id': getattr(run, 'replaces_run_id', None),
        'review_archived': bool(blocked and review is not None),
        'export_allowed': bool(review is not None and review.decision == Decision.APPROVED and not blocked),
        'can_export': bool(review is not None and review.decision == Decision.APPROVED and not blocked),
        'downloadable': bool(review is not None and review.decision == Decision.APPROVED and not blocked),
        'publishable': bool(review is not None and review.decision == Decision.APPROVED and not blocked),
        'delivery_status': (
            'blocked' if blocked else
            ('approved' if review and review.decision == Decision.APPROVED else
             'rejected' if review else 'pending_review')
        ),
        'distribution_status': 'suspended' if blocked else 'available',
        'release_status': 'withdrawn' if blocked else ('approved' if review and review.decision == Decision.APPROVED else 'pending'),
        'publication_status': 'revoked' if blocked else ('approved' if review and review.decision == Decision.APPROVED else 'draft'),
        'lifecycle_status': 'retracted' if blocked else run.status,
        'retraction_status': 'retracted' if blocked else None,
        'export_status': 'blocked' if blocked else ('approved' if review and review.decision == Decision.APPROVED else 'pending_review'),
        'retraction': {
            'retracted': True,
            'revoked': True,
            'blocked': True,
            'batch_ids': getattr(run, 'batch_ids', None) or [],
            'retracted_at': getattr(run, 'retracted_at', None),
            'reason': getattr(run, 'blocked_reason', None),
        } if blocked else None,
    })
    return data


def list_runs(session, actor):
    statement = select(Run, Review).outerjoin(Review, Run.id == Review.run_id).order_by(Run.id.desc()).limit(100)
    if actor.role == Role.VIEWER:
        statement = statement.where(Review.decision == Decision.APPROVED)
    return [run_info(run, review) for run, review in session.execute(statement)]


def get_run(session, run_id, actor):
    run = session.get(Run, run_id)
    review = session.get(Review, run_id)
    if run is None or (actor.role == Role.VIEWER and (not review or review.decision != Decision.APPROVED)):
        raise LookupError('找不到可查看的运行')
    return run, review


def validate_settings(settings):
    parameters = {item['key']: item for item in SPEC['settings']}
    if settings.keys() - parameters.keys():
        raise ValueError('存在本项目未定义的运行参数')
    checked = {}
    for key, parameter in parameters.items():
        value = settings.get(key, parameter['default'])
        if not math.isfinite(value) or not parameter['min'] <= value <= parameter['max']:
            raise ValueError(f"{parameter['label']}超出范围")
        if parameter['step'] == 1 and value != int(value):
            raise ValueError(f"{parameter['label']}必须是整数")
        checked[key] = int(value) if parameter['step'] == 1 else value
    return checked


def create_run(session, payload, actor):
    dataset = get_dataset(session, payload.dataset_id)
    # Copy the source snapshot before releasing the read transaction for the
    # potentially slow calculation.  A concurrent retraction can still win
    # before finalization; that path marks the late run undeliverable.
    rows = [dict(row) for row in (dataset.rows or [])]
    used_batches = sorted({row.get('batch_id') for row in rows if row.get('batch_id')})
    actor_id = actor.id
    source_id = getattr(payload, 'source_run_id', None) or getattr(payload, 'replaces_run_id', None)
    source_settings = None
    if source_id:
        source_run = session.get(Run, source_id)
        if source_run is not None:
            source_settings = source_run.settings
    raw_settings = {**(source_settings or {}), **(payload.settings or {})}
    settings = validate_settings(raw_settings)
    created_at = utc_stamp()
    session.rollback()

    result, calculation_error = calculate(rows, settings)

    with OPERATION_LOCK:
        blocked_ids = retracted_batch_ids(session)
        late_batches = sorted(set(used_batches) & blocked_ids)
        late_retraction = bool(late_batches)
        safe_result = scrub_retracted_batches(result, blocked_ids) if late_retraction else result
        blocked_reason = None
        if late_retraction:
            blocked_reason = f'计算期间批次 {", ".join(late_batches)} 已撤回；本旧册已停发，请用剔除后的台账重算并重新复核。'
        run = Run(
            label=payload.label,
            dataset_id=payload.dataset_id,
            created_by=actor_id,
            created_at=created_at,
            settings=settings,
            result=safe_result,
            error=calculation_error,
            status=RunStatus.FAILED if calculation_error is not None else RunStatus.COMPLETED,
            batch_ids=used_batches,
            retracted=late_retraction,
            retracted_at=utc_stamp() if late_retraction else None,
            blocked_reason=blocked_reason,
            data_revision=len(blocked_ids),
        )
        session.add(run)
        session.commit()
        review = session.get(Review, run.id)
        return run_info(run, review)


def recompute_run(session, run_id, actor, overrides: dict | None = None):
    original = session.get(Run, run_id)
    if original is None:
        raise LookupError('找不到运行')
    if overrides is None:
        overrides = {}
    elif hasattr(overrides, 'model_dump'):
        overrides = overrides.model_dump()
    elif not isinstance(overrides, dict):
        overrides = dict(overrides)
    settings = dict(original.settings or {})
    for parameter in SPEC['settings']:
        key = parameter['key']
        if key in overrides and overrides[key] is not None:
            settings[key] = overrides[key]
    if overrides.get('settings'):
        override_settings = overrides['settings']
        if hasattr(override_settings, 'model_dump'):
            override_settings = override_settings.model_dump()
        settings.update(override_settings)
    settings = validate_settings(settings)
    label = str(overrides.get('label') or f'{original.label}（撤回后重算）')
    if len(label) > 140:
        label = label[:137] + '...'
    if len(label) < 2:
        label = f'运行 {original.id} 重算'
    payload = RunCreate(label=label, dataset_id=original.dataset_id, settings=settings)
    replacement = create_run(session, payload, actor)
    # Link the newly created run to its predecessor after create_run commits.
    new_run = session.get(Run, replacement['id'])
    if new_run is not None:
        new_run.replaces_run_id = original.id
        session.commit()
        replacement['replaces_run_id'] = original.id
        replacement['source_run_id'] = original.id
    return replacement


def revoke_run(session, run_id, actor, reason: str | None = None):
    with OPERATION_LOCK:
        run = session.get(Run, run_id)
        if run is None:
            raise LookupError('找不到运行')
        run.retracted = True
        run.retracted_at = run.retracted_at or utc_stamp()
        run.blocked_reason = (reason or '该编码册已被撤回并停止下载。')[:1000]
        session.commit()
        review = session.get(Review, run_id)
        return run_info(run, review)


def export_table(session, run_id, key, actor):
    run, review = get_run(session, run_id, actor)
    if review is None or review.decision != Decision.APPROVED:
        raise HTTPException(409, '复核通过后可下载正式 CSV')
    with OPERATION_LOCK:
        ensure_run_releasable(session, run)
        for table in (run.result or {}).get('tables', []):
            if table['key'] == key:
                return table
    raise LookupError('找不到结果表')
