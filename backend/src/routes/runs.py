from fastapi import APIRouter, Body

from src.controllers.dependencies import Actor, Admin, Db, Writer
from src.controllers.report import report_csv, report_detail
from src.schemas.reviews import ReviewCreate, ReviewInfo
from src.schemas.runs import RunCreate, RunInfo
from src.services import reviews, runs

router = APIRouter(prefix='/runs')


@router.get('', response_model=list[RunInfo])
def list_all(session: Db, actor: Actor):
    return runs.list_runs(session, actor)


@router.post('', response_model=RunInfo, status_code=201)
def create(payload: RunCreate, session: Db, actor: Writer):
    return runs.create_run(session, payload, actor)


@router.post('/{run_id}/recompute', response_model=RunInfo, status_code=201)
@router.post('/{run_id}/rerun', response_model=RunInfo, status_code=201)
@router.post('/{run_id}/retry', response_model=RunInfo, status_code=201)
@router.post('/{run_id}/reissue', response_model=RunInfo, status_code=201)
@router.post('/{run_id}/rebuild', response_model=RunInfo, status_code=201)
def recompute(run_id: int, session: Db, actor: Writer, payload: dict | None = Body(default=None)):
    return runs.recompute_run(session, run_id, actor, payload or {})


@router.post('/{run_id}/revoke', response_model=RunInfo)
@router.post('/{run_id}/withdraw', response_model=RunInfo)
@router.post('/{run_id}/retract', response_model=RunInfo)
@router.post('/{run_id}/block', response_model=RunInfo)
@router.post('/{run_id}/invalidate', response_model=RunInfo)
def revoke(run_id: int, session: Db, actor: Admin, payload: dict | None = Body(default=None)):
    reason = None
    if isinstance(payload, dict):
        reason = payload.get('reason') or payload.get('note')
        # If the request identifies a batch, perform the global recall instead
        # of only blocking this one run.
        batch_id = payload.get('batch_id') or payload.get('batch')
        if batch_id:
            from src.services.retractions import retract_batch
            record, _ = retract_batch(session, batch_id, reason, actor)
            review = session.get(runs.Review, run_id)
            return runs.run_info(session.get(runs.Run, run_id), review)
    return runs.revoke_run(session, run_id, actor, reason)


@router.get('/{run_id}')
def detail(run_id: int, session: Db, actor: Actor):
    return report_detail(session, run_id, actor)


@router.post('/{run_id}/review', response_model=ReviewInfo, status_code=201)
def review(run_id: int, payload: ReviewCreate, session: Db, actor: Admin):
    return reviews.submit(session, run_id, payload, actor)


@router.get('/{run_id}/export/{key}')
def export(run_id: int, key: str, session: Db, actor: Actor):
    return report_csv(session, run_id, key, actor)
