from fastapi import HTTPException
from sqlalchemy import select

from src.constants.workflow import RunStatus
from src.models.review import Review
from src.models.run import Run
from src.services.retraction_guard import OPERATION_LOCK
from src.services.retractions import ensure_run_releasable
from src.utils.time import utc_stamp


def review_info(review):
    return {'run_id': review.run_id, 'decision': review.decision, 'note': review.note, 'created_at': review.created_at}


def submit(session, run_id, payload, actor):
    reviewer_id = actor.id
    with OPERATION_LOCK:
        run = session.scalar(select(Run).where(Run.id == run_id))
        if not run:
            raise LookupError('找不到运行')
        if run.status != RunStatus.COMPLETED or session.get(Review, run_id):
            raise HTTPException(409, '仅可复核一次，且计算必须成功完成')
        ensure_run_releasable(session, run)
        review = Review(run_id=run_id, reviewer_id=reviewer_id, decision=payload.decision,
                        note=payload.note, created_at=utc_stamp())
        session.add(review)
        session.commit()
        return review_info(review)
