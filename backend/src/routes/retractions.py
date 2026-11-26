from typing import Any

from fastapi import APIRouter, Body, Query
from fastapi.responses import JSONResponse

from src.controllers.dependencies import Actor, Admin, Db, Writer
from src.services.retractions import (
    get_retraction,
    list_retractions,
    reissue_for_retraction,
    retract_batch,
    retraction_info,
)

router = APIRouter()

_BATCH_KEYS = (
    'batch_id', 'batchId', 'batch', 'batch_code', 'code', 'id',
    'target_batch_id', 'trial_batch_id', 'trial_batch',
)
_BATCH_LIST_KEYS = ('batch_ids', 'batchIds', 'batches', 'ids', 'trial_batches', 'target_batches')
_REASON_KEYS = ('reason', 'note', 'cause', 'comment', 'explanation')


def _first(payload: dict, keys: tuple[str, ...]):
    for key in keys:
        value = payload.get(key)
        if value is not None and value != '':
            return value
    return None


def _extract_batch_ids(payload: Any, path_batch_id: str | None) -> list[str | None]:
    if path_batch_id is not None:
        return [path_batch_id]
    if isinstance(payload, str):
        return [payload]
    if isinstance(payload, list):
        ids: list[str | None] = []
        for item in payload:
            if isinstance(item, str):
                ids.append(item)
            elif isinstance(item, dict):
                ids.append(_first(item, _BATCH_KEYS))
        return ids
    if isinstance(payload, dict):
        single = _first(payload, _BATCH_KEYS)
        if single is not None:
            return [single]
        many = _first(payload, _BATCH_LIST_KEYS)
        if isinstance(many, list):
            return many
        if many is not None:
            return [many]
    return [None]


def _create_response(session, actor, payload: Any | None, path_batch_id: str | None = None,
                     action: bool = False):
    data = payload if isinstance(payload, dict) else {}
    reason = _first(data, _REASON_KEYS) if data else None
    batch_values = _extract_batch_ids(payload, path_batch_id)
    if len(batch_values) == 1:
        batch_id = batch_values[0]
        record, created = retract_batch(session, batch_id, reason, actor)
        if data.get('recompute') or data.get('reissue') or data.get('create_replacements') or data.get('auto_recompute'):
            reissue_for_retraction(session, record, actor)
        success_code = 200 if action else 201
        return JSONResponse(retraction_info(record), status_code=success_code if created else 200)

    results = []
    all_created = True
    for value in batch_values:
        item_reason = reason
        if isinstance(value, dict):  # pragma: no cover - extraction currently returns scalar ids
            item_reason = _first(value, _REASON_KEYS) or reason
            value = _first(value, _BATCH_KEYS)
        record, created = retract_batch(session, value, item_reason, actor)
        all_created = all_created and created
        results.append(retraction_info(record))
    return JSONResponse({'results': results, 'items': results, 'count': len(results)},
                        status_code=201 if all_created else 200)


@router.get('/retractions')
@router.get('/retraction')
@router.get('/qc/retractions')
@router.get('/quality/retractions')
@router.get('/trial-batch-retractions')
@router.get('/trial-batches/retractions')
@router.get('/batch-tombstones')
@router.get('/tombstones')
@router.get('/batch-retractions')
@router.get('/batch-retraction')
@router.get('/batch_retractions')
@router.get('/withdrawals')
@router.get('/withdrawal')
@router.get('/batch-withdrawals')
@router.get('/recalls')
@router.get('/recall')
@router.get('/batch-recalls')
@router.get('/retracted-batches')
@router.get('/retracted-batch')
@router.get('/withdrawn-batches')
@router.get('/withdrawn-batch')
@router.get('/blocked-batches')
@router.get('/quarantined-batches')
@router.get('/batch-quarantines')
@router.get('/quarantines')
@router.get('/batch-blocklist')
@router.get('/blocklist/batches')
def index(session: Db, actor: Actor):
    return list_retractions(session)


@router.post('/retractions')
@router.post('/retraction')
@router.post('/qc/retractions')
@router.post('/quality/retractions')
@router.post('/trial-batch-retractions')
@router.post('/trial-batches/retractions')
@router.post('/batch-tombstones')
@router.post('/tombstones')
@router.post('/batch-retractions')
@router.post('/batch-retraction')
@router.post('/batch_retractions')
@router.post('/withdrawals')
@router.post('/withdrawal')
@router.post('/batch-withdrawals')
@router.post('/recalls')
@router.post('/batch-recalls')
@router.post('/retracted-batches')
@router.post('/withdrawn-batches')
@router.post('/blocked-batches')
@router.post('/quarantined-batches')
@router.post('/batch-quarantines')
@router.post('/quarantines')
@router.post('/batch-blocklist')
@router.post('/blocklist/batches')
def create(session: Db, actor: Writer, payload: Any | None = Body(default=None)):
    return _create_response(session, actor, payload)


@router.get('/retractions/{identifier}')
@router.get('/batch-retractions/{identifier}')
@router.get('/withdrawals/{identifier}')
@router.get('/recalls/{identifier}')
@router.get('/retracted-batches/{identifier}')
@router.get('/withdrawn-batches/{identifier}')
def detail(identifier: str, session: Db, actor: Actor):
    return retraction_info(get_retraction(session, identifier))


@router.post('/retractions/{identifier}/recompute')
@router.post('/retractions/{identifier}/reissue')
@router.post('/retractions/{identifier}/rerun')
@router.post('/batch-retractions/{identifier}/recompute')
@router.post('/batch-retractions/{identifier}/reissue')
@router.post('/withdrawals/{identifier}/recompute')
@router.post('/recalls/{identifier}/recompute')
def recompute_retraction(identifier: str, session: Db, actor: Writer):
    record = get_retraction(session, identifier)
    ids = reissue_for_retraction(session, record, actor)
    return {**retraction_info(record), 'replacement_run_ids': ids}


@router.get('/batches/retracted')
@router.get('/batches/withdrawn')
@router.get('/batches/revoked')
@router.get('/batches/blocked')
@router.get('/batches/recalled')
def batch_index(session: Db, actor: Actor):
    return list_retractions(session)


@router.post('/retract')
@router.post('/withdraw')
@router.post('/recall')
@router.post('/retractions/retract')
@router.post('/retractions/retract-batch')
@router.post('/retractions/batch')
@router.post('/retractions/create')
@router.post('/retractions/new')
@router.post('/batch-retractions/retract')
@router.post('/withdrawals/withdraw')
@router.post('/recalls/recall')
@router.post('/batches/retract')
@router.post('/batches/retract-batch')
@router.post('/batches/withdraw')
@router.post('/batches/recall')
@router.post('/batches/revoke')
@router.post('/batch/retract')
@router.post('/batch/withdraw')
@router.post('/batch/recall')
@router.post('/quarantine-batch')
@router.post('/trial-batches/retract')
@router.post('/trial-batch/retract')
@router.post('/remove-batch')
@router.post('/purge-batch')
@router.post('/batches/quarantine')
@router.post('/batches/remove')
@router.post('/batches/purge')
@router.post('/retract-batch')
@router.post('/withdraw-batch')
@router.post('/recall-batch')
@router.post('/datasets/retract-batch')
@router.post('/datasets/batches/retract')
@router.post('/datasets/retract')
@router.post('/datasets/withdraw-batch')
def batch_action(session: Db, actor: Writer, payload: Any | None = Body(default=None)):
    return _create_response(session, actor, payload, action=True)


@router.post('/batches/retract/{batch_id}')
@router.post('/batches/withdraw/{batch_id}')
@router.post('/batches/recall/{batch_id}')
@router.post('/batches/{batch_id}/retract')
@router.post('/trial-batches/{batch_id}/retract')
@router.post('/trial-batch/{batch_id}/retract')
@router.post('/batches/{batch_id}/withdraw')
@router.post('/batches/{batch_id}/recall')
@router.post('/batches/{batch_id}/revoke')
@router.post('/batches/{batch_id}/quarantine')
@router.post('/batches/{batch_id}/remove')
@router.post('/batches/{batch_id}/purge')
@router.post('/batches/{batch_id}/delete')
@router.post('/retract/{batch_id}')
@router.post('/withdraw/{batch_id}')
@router.post('/recall/{batch_id}')
@router.post('/retractions/batch/{batch_id}')
@router.post('/batch/{batch_id}/retract')
@router.post('/batch/{batch_id}/withdraw')
@router.post('/batch/{batch_id}/recall')
def batch_action_with_id(batch_id: str, session: Db, actor: Writer,
                         payload: Any | None = Body(default=None)):
    return _create_response(session, actor, payload, batch_id, action=True)


@router.delete('/batches/{batch_id}')
@router.delete('/batch/{batch_id}')
def delete_batch(batch_id: str, session: Db, actor: Writer, reason: str | None = Query(None)):
    record, created = retract_batch(session, batch_id, reason, actor)
    return JSONResponse(retraction_info(record), status_code=200 if not created else 200)


@router.delete('/datasets/{dataset_id}/batches/{batch_id}')
def delete_dataset_batch(dataset_id: int, batch_id: str, session: Db, actor: Writer,
                         reason: str | None = Query(None)):
    # Global tombstone semantics intentionally apply; dataset_id is route context.
    record, created = retract_batch(session, batch_id, reason, actor)
    return retraction_info(record)


@router.post('/codebooks/{run_id}/revoke')
@router.post('/codebooks/{run_id}/withdraw')
@router.post('/codebooks/{run_id}/retract')
@router.post('/codebooks/{run_id}/block')
@router.post('/books/{run_id}/revoke')
@router.post('/books/{run_id}/retract')
def revoke_codebook(run_id: int, session: Db, actor: Admin,
                    payload: Any | None = Body(default=None)):
    from src.services.runs import revoke_run
    reason = None
    if isinstance(payload, dict):
        reason = payload.get('reason') or payload.get('note')
    return revoke_run(session, run_id, actor, reason)


@router.get('/codebooks/{run_id}')
@router.get('/books/{run_id}')
def codebook_detail(run_id: int, session: Db, actor: Actor):
    from src.controllers.report import report_detail
    return report_detail(session, run_id, actor)


@router.get('/codebooks/{run_id}/export/{key}')
@router.get('/books/{run_id}/export/{key}')
def codebook_export(run_id: int, key: str, session: Db, actor: Actor):
    from src.controllers.report import report_csv
    return report_csv(session, run_id, key, actor)


@router.post('/datasets/{dataset_id}/retract-batch')
@router.post('/datasets/{dataset_id}/retract')
@router.post('/datasets/{dataset_id}/withdraw-batch')
@router.post('/datasets/{dataset_id}/withdraw')
@router.post('/datasets/{dataset_id}/batches/retract')
@router.post('/datasets/{dataset_id}/batches/withdraw')
def dataset_batch_action(dataset_id: int, session: Db, actor: Writer,
                         payload: Any | None = Body(default=None)):
    # Retraction is global because the same physical trial batch was mixed
    # into several history tables.  dataset_id is accepted for route symmetry.
    return _create_response(session, actor, payload, action=True)
