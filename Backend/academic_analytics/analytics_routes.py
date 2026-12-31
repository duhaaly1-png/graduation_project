"""
Authenticated Academic Analytics API for UniMate.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from auth import get_current_user
from database import engine

from academic_analytics.analytics import (
    SISAcademicAnalytics,
    AnalyticsDataError,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    tags=["Academic Analytics"],
)


@router.get("/students/{student_id}/analytics")
def get_student_analytics(
    student_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Return read-only academic performance analytics.

    Derived GPA and letter grades are provisional.
    """

    try:

        with engine.connect() as connection:

            with connection.begin():

                connection.execute(text(
                    "SET TRANSACTION ISOLATION LEVEL "
                    "REPEATABLE READ, READ ONLY"
                ))

                # Verify the authenticated account.

                account = connection.execute(
                    text("""
                        SELECT role
                        FROM public.user_accounts
                        WHERE user_id = :user_id
                          AND is_active = TRUE
                    """),
                    {
                        "user_id": current_user["user_id"],
                    },
                ).mappings().first()

                if (
                    account is None
                    or account["role"] != current_user["role"]
                ):

                    raise HTTPException(
                        status_code=401,
                        detail="Account is inactive or invalid",
                    )

                # Students may only view their own analytics.

                if (
                    current_user["role"] != "student"
                    or current_user["user_id"] != student_id
                ):

                    raise HTTPException(
                        status_code=403,
                        detail="Access denied",
                    )

                # Generate academic analytics.

                analytics = SISAcademicAnalytics()

                result = analytics.analyze_student(
                    connection=connection,
                    student_id=student_id,
                )

                return result

    except HTTPException:

        raise

    except LookupError:

        raise HTTPException(
            status_code=404,
            detail="Student not found",
        )

    except AnalyticsDataError:

        logger.exception(
            "Academic analytics data validation failed."
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Academic records could not be analyzed safely."
            ),
        )

    except SQLAlchemyError:

        logger.exception(
            "Academic analytics database operation failed."
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Academic Analytics is temporarily unavailable."
            ),
        )

    except Exception:

        logger.exception(
            "Unexpected Academic Analytics error."
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to generate academic analytics.",
        )