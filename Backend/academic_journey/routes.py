"""J7: authenticated, read-only academic journey endpoint."""
import logging
from threading import BoundedSemaphore
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StrictBool
from sqlalchemy import text
from auth import get_current_user
from database import engine
from academic_journey.refinement import RefinedStudentJourney

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/students/{student_id}/academic-journey', tags=['Academic Journey'])
# Bound simultaneous CPU-heavy solver requests per backend process.
_solver_slots = BoundedSemaphore(2)

class JourneyRequest(BaseModel):
    request_extended: StrictBool = False

    class Config:
        extra = 'forbid'


def authorize(connection, student_id, current_user):
    if not isinstance(current_user, dict):
        raise HTTPException(401, 'Invalid authentication credentials')
    uid = current_user.get('user_id') or current_user.get('sub')
    role = current_user.get('role')
    if not uid or not role:
        raise HTTPException(401, 'Invalid authentication credentials')
    if role != 'student' or uid != student_id:
        raise HTTPException(403, 'Access denied')
    account = connection.execute(text('''SELECT role FROM public.user_accounts
        WHERE user_id = :uid AND is_active = TRUE'''), {'uid': uid}).mappings().first()
    if account is None or account['role'] != 'student':
        raise HTTPException(401, 'Account inactive or invalid')


@router.post('')
def generate_journey(student_id: str, request: JourneyRequest, response: Response,
                     current_user: dict = Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store'
    try:
        with engine.begin() as connection:
            connection.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
            authorize(connection, student_id, current_user)
            if not _solver_slots.acquire(blocking=False):
                raise HTTPException(503, 'Academic planner busy; retry shortly', headers={'Retry-After':'5'})
            try:
                plan = RefinedStudentJourney().plan(connection.connection, student_id,
                    assume_recorded_passes=True, request_extended=request.request_extended,
                    elective_target=30, time_limit=20, refinement_time_limit=10)
            finally:
                _solver_slots.release()
            # Never advertise a confirmed registration or graduation decision.
            if (plan.get('planning_only') is not True or
                plan.get('registration_authorized') is not False or
                plan.get('graduation_certified') is not False):
                raise RuntimeError('Unexpected authorization flags')
            if plan.get('status') in ('optimal','feasible') and not (plan.get('audit') or {}).get('valid'):
                raise RuntimeError('Planner returned an unaudited result')
            plan['completion_policy'] = 'conditional_recorded_passes'
            plan['elective_target_source'] = 'Conditional 30-credit planning target; curriculum reconciliation pending'
            # Workload engine denies an ineligible request by retaining normal cap.
            # Expose that decision in its extended_granted field, not as a silent upgrade.
            return plan
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception('Academic journey generation failed')
        raise HTTPException(503, 'Unable to generate academic journey') from exc
