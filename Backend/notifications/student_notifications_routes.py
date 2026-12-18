"""Authenticated notification API; no student-facing arbitrary message creation."""
import logging
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from auth import get_current_user
from database import engine
from results.student_results import SISStudentResults
from notifications.dynamic_notifications import RULES, generate_dynamic, get_preferences, set_preference
from pydantic import BaseModel, StrictBool
from notifications.graduation_notifications import graduation_notifications
from notifications.recommendation_notifications import recommendation_notifications
from notifications.timetable_notifications import timetable_notifications
from notifications.student_notifications import (CATEGORIES, build_notifications, persist_notifications,
    notification_counts, list_notifications, mark_read, mark_all_read)

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/students/{student_id}/notifications', tags=['Student Notifications'])
results_service = SISStudentResults()


def authorize(connection, student_id, current_user):
    user_id = current_user.get('user_id') or current_user.get('sub')
    role = current_user.get('role')
    if not user_id or not role:
        raise HTTPException(401, 'Invalid authentication credentials')
    if role != 'student' or user_id != student_id:
        raise HTTPException(403, 'Access denied')
    account = connection.execute(text('''
        SELECT role FROM public.user_accounts
        WHERE user_id = :user_id AND is_active = TRUE
    '''), {'user_id': user_id}).mappings().first()
    if account is None or account['role'] != role:
        raise HTTPException(401, 'Account is inactive or invalid')


def run_transaction(student_id, current_user, work, read_only=False):
    # Retry serialization failures from overlapping refresh/read requests.
    for attempt in range(3):
        try:
            with engine.begin() as connection:
                connection.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ' +
                                        (', READ ONLY' if read_only else '')))
                authorize(connection, student_id, current_user)
                return work(connection)
        except HTTPException:
            raise
        except DBAPIError as exc:
            code = getattr(exc.orig, 'pgcode', None) or getattr(exc.orig, 'sqlstate', None)
            if code in ('40001', '40P01') and attempt < 2:
                continue
            logger.exception('Notification database request failed')
            raise HTTPException(503, 'Unable to process notifications') from exc
        except Exception as exc:
            logger.exception('Notification request failed')
            raise HTTPException(503, 'Unable to process notifications') from exc


@router.get('')
def get_notifications(student_id: str,
                      status: Literal['all', 'read', 'unread'] = 'all',
                      category: Optional[str] = None,
                      limit: int = Query(50, ge=1, le=100),
                      offset: int = Query(0, ge=0),
                      current_user: dict = Depends(get_current_user)):
    if category is not None and category not in CATEGORIES:
        raise HTTPException(422, 'Unknown notification category')
    return run_transaction(student_id, current_user, lambda conn: list_notifications(
        conn, student_id, status, category, limit, offset), read_only=True)


@router.get('/unread-count')
def get_unread_count(student_id: str, current_user: dict = Depends(get_current_user)):
    return run_transaction(student_id, current_user,
                           lambda conn: notification_counts(conn, student_id), read_only=True)


@router.post('/refresh')
def refresh_notifications(student_id: str, current_user: dict = Depends(get_current_user)):
    def work(conn):
        try:
            results = results_service.get_results(conn.connection, student_id)
        except LookupError as exc:
            raise HTTPException(404, 'Student not found') from exc
        created = generate_dynamic(conn, student_id, results)
        return {'created_count': created, **notification_counts(conn, student_id)}
    return run_transaction(student_id, current_user, work)


@router.post('/read-all')
def read_all_notifications(student_id: str, current_user: dict = Depends(get_current_user)):
    def work(conn):
        changed = mark_all_read(conn, student_id)
        return {'updated_count': changed, **notification_counts(conn, student_id)}
    return run_transaction(student_id, current_user, work)


@router.patch('/{notification_id}/read')
def read_notification(student_id: str, notification_id: int = Path(..., ge=1, le=9223372036854775807),
                      current_user: dict = Depends(get_current_user)):
    def work(conn):
        item = mark_read(conn, student_id, notification_id)
        if item is None:
            raise HTTPException(404, 'Notification not found')
        return {'notification': item, **notification_counts(conn, student_id)}
    return run_transaction(student_id, current_user, work)


class NotificationPreferenceUpdate(BaseModel):
    enabled: StrictBool


@router.get('/preferences')
def notification_preferences(student_id: str, current_user: dict = Depends(get_current_user)):
    return run_transaction(student_id, current_user,
                           lambda conn: get_preferences(conn, student_id), read_only=True)


@router.patch('/preferences/{rule_key}')
def update_notification_preference(student_id: str, rule_key: str, body: NotificationPreferenceUpdate,
                                   current_user: dict = Depends(get_current_user)):
    if rule_key not in RULES:
        raise HTTPException(422, 'Unknown notification rule')
    return run_transaction(student_id, current_user,
                           lambda conn: set_preference(conn, student_id, rule_key, body.enabled))
