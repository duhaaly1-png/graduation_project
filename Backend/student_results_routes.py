
"""
UniMate Student Results API.

Provides authenticated, read-only access to a student's
own academic results and estimated grades.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from auth import get_current_user
from database import engine
from student_results import SISStudentResults


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/students",
    tags=["Student Results"],
)

results_service = SISStudentResults()


@router.get("/{student_id}/results")
def get_student_results(
    student_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieve the authenticated student's academic records.

    Imported scores and calculated grade estimates must not
    be represented as officially finalized results.
    """

    # Support the existing authentication claim structure.
    user_id = (
        current_user.get("user_id")
        or current_user.get("sub")
    )

    role = current_user.get("role")

    if not user_id or not role:
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication credentials",
        )

    # Prevent access to other students' academic records.
    if role != "student" or user_id != student_id:
        raise HTTPException(
            status_code=403,
            detail="Access denied",
        )

    try:
        with engine.connect() as connection:
            with connection.begin():

                # Consistent snapshot with database-level
                # protection against accidental writes.
                connection.execute(
                    text(
                        "SET TRANSACTION ISOLATION LEVEL "
                        "REPEATABLE READ, READ ONLY"
                    )
                )

                # Verify that the authenticated account
                # is still active in PostgreSQL.
                account = connection.execute(
                    text("""
                        SELECT role
                        FROM user_accounts
                        WHERE user_id = :user_id
                          AND is_active = TRUE
                    """),
                    {"user_id": user_id},
                ).mappings().first()

                if (
                    account is None
                    or account["role"] != role
                ):
                    raise HTTPException(
                        status_code=401,
                        detail="Account is inactive or invalid",
                    )

                # The results service expects a DBAPI
                # connection with cursor support.
                result = results_service.get_results(
                    connection.connection,
                    student_id,
                )

        return result

    except HTTPException:
        raise

    except LookupError:
        raise HTTPException(
            status_code=404,
            detail="Student not found",
        )

    except Exception:
        logger.exception(
            "Unable to retrieve student academic results"
        )

        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve academic results",
        )
