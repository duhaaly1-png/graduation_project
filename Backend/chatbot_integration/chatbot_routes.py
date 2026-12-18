"""
Authenticated UniMate chatbot API.

Combines official PostgreSQL academic records with
the isolated lecture RAG and Ollama inference service.
"""

import json
from pathlib import Path
from typing import Literal
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from auth import get_current_user
from database import engine
from chatbot_integration.chatbot_context import ChatbotContextProvider
from academic_analytics.analytics import SISAcademicAnalytics
from recommendations.recommender import SISCourseRecommender


router = APIRouter(
    prefix="/students/{student_id}/chatbot",
    tags=["AI Chatbot"],
)

provider = ChatbotContextProvider()

analytics_engine = SISAcademicAnalytics()
recommender_engine = SISCourseRecommender()

AI_SERVICE_URL = "http://127.0.0.1:8002"

KEY_FILE = Path(
    r"D:\UniMate_AI\internal_service.key"
)

LECTURE_COURSES = {"00204N"}


class ChatbotRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    prompt: str = Field(
        min_length=1,
        max_length=1000,
    )

    course_code: str | None = Field(
        default=None,
        max_length=40,
    )

    mode: Literal[
        "auto",
        "lecture",
        "course",
        "academic",
        "recommendations",
    ] = "auto"


def authorize_student(student_id, current_user):

    user_id = (
        current_user.get("user_id")
        or current_user.get("sub")
    )

    role = current_user.get("role")

    if not user_id:

        raise HTTPException(
            status_code=401,
            detail="Invalid authentication.",
        )

    if role != "student":

        raise HTTPException(
            status_code=403,
            detail="Student access required.",
        )

    if str(user_id) != str(student_id):

        raise HTTPException(
            status_code=403,
            detail="Access to another student is prohibited.",
        )

    try:

        with engine.connect() as connection:

            account = connection.execute(
                text("""
                    SELECT user_id
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND role = 'student'
                      AND is_active = TRUE
                """),
                {"user_id": user_id},
            ).first()

    except SQLAlchemyError as exc:

        raise HTTPException(
            status_code=503,
            detail="Authentication database unavailable.",
        ) from exc

    if not account:

        raise HTTPException(
            status_code=401,
            detail="Student account is inactive.",
        )


def call_ai_service(payload):

    try:

        service_key = KEY_FILE.read_text(
            encoding="utf-8"
        ).strip()

        if not service_key:
            raise OSError("Service key missing.")

        request = Request(
            url=AI_SERVICE_URL + "/internal/chat",

            data=json.dumps(
                payload,
                ensure_ascii=False,
            ).encode("utf-8"),

            headers={
                "Content-Type": "application/json",
                "X-Service-Key": service_key,
            },

            method="POST",
        )

        with urlopen(
            request,
            timeout=400,
        ) as response:

            return json.loads(
                response.read().decode("utf-8")
            )

    except HTTPError as exc:

        if exc.code == 503:

            raise HTTPException(
                status_code=503,
                detail="AI service is busy or unavailable.",
            ) from exc

        raise HTTPException(
            status_code=502,
            detail="AI service request failed.",
        ) from exc

    except (TimeoutError, URLError, OSError) as exc:

        raise HTTPException(
            status_code=503,
            detail="Unable to connect to the AI service.",
        ) from exc

    except ValueError as exc:

        raise HTTPException(
            status_code=502,
            detail="Invalid AI service response.",
        ) from exc


def is_arabic(question):

    import re

    return bool(
        re.search(
            r"[\u0600-\u06FF]",
            question,
        )
    )


@router.get("/courses")
def get_chatbot_courses(
    student_id: str,
    current_user=Depends(get_current_user),
):

    authorize_student(
        student_id,
        current_user,
    )

    try:

        with engine.connect() as connection:

            connection.execute(
                text("SET TRANSACTION READ ONLY")
            )

            catalog = provider.get_course_catalog(
                connection
            )

            profile = provider.get_student_profile(
                connection,
                student_id,
            )

            if not profile:

                raise HTTPException(
                    status_code=404,
                    detail="Student not found.",
                )

            return {
                "courses": [
                    {
                        **course,
                        "lecture_available": (
                            course["course_code"]
                            in LECTURE_COURSES
                        ),
                    }
                    for course in catalog
                ],

                "lecture_courses": sorted(
                    LECTURE_COURSES
                ),
            }

    except SQLAlchemyError as exc:

        raise HTTPException(
            status_code=503,
            detail="Course catalog unavailable.",
        ) from exc


@router.post("")
def chat_with_unimate(
    student_id: str,
    payload: ChatbotRequest,
    current_user=Depends(get_current_user),
):

    authorize_student(
        student_id,
        current_user,
    )

    question = payload.prompt.strip()

    if not question:

        raise HTTPException(
            status_code=422,
            detail="Question cannot be empty.",
        )

    arabic = is_arabic(question)

    mode = payload.mode

    try:

        with engine.connect() as connection:

            connection.execute(
                text(
                    "SET TRANSACTION ISOLATION LEVEL "
                    "REPEATABLE READ READ ONLY"
                )
            )

            profile = provider.get_student_profile(
                connection,
                student_id,
            )

            if not profile:

                raise HTTPException(
                    status_code=404,
                    detail="Student not found.",
                )

            # =====================================
            # PERSONAL ACADEMIC ASSISTANCE
            # =====================================

            if mode == "academic":

                analysis = (
                    analytics_engine.analyze_student(
                        connection,
                        student_id,
                    )
                )

                summary = analysis["summary"]

                gpa = summary.get("provisional_gpa")

                average = summary.get("average_score")

                if arabic:

                    answer = (
                        "ملخص سجلك الأكاديمي الحالي:\n\n"
                        f"عدد المقررات: "
                        f"{summary.get('total_records', 0)}\n"
                        f"الساعات المعتمدة: "
                        f"{summary.get('total_credits', 0)}\n"
                        f"المعدل التقديري: "
                        f"{gpa if gpa is not None else 'غير متاح'}\n"
                        f"متوسط الدرجات المسجلة: "
                        f"{average if average is not None else 'غير متاح'}"
                        "\n\nهذه النتائج تقديرية وليست "
                        "معدلاً تراكمياً رسمياً."
                    )

                else:

                    answer = (
                        "Here is your current academic summary:\n\n"
                        f"Course records: "
                        f"{summary.get('total_records', 0)}\n"
                        f"Credit hours: "
                        f"{summary.get('total_credits', 0)}\n"
                        f"Provisional GPA: "
                        f"{gpa if gpa is not None else 'Unavailable'}\n"
                        f"Recorded score average: "
                        f"{average if average is not None else 'Unavailable'}"
                        "\n\nThese results are provisional, "
                        "not an official cumulative GPA."
                    )

                return {
                    "answer": answer,
                    "category": "Academic Assistance",
                    "source": "UniMate Academic Analytics",
                    "sources": [],
                    "retrieved_chunks": 0,
                    "grounding_status": "official_records",
                    "academic_summary": summary,
                    "insights": analysis.get(
                        "insights", []
                    ),
                }

            # =====================================
            # COURSE RECOMMENDATIONS
            # =====================================

            if mode == "recommendations":

                try:

                    result = (
                        recommender_engine.recommend(
                            connection,
                            student_id,
                            top_n=6,
                        )
                    )

                except ValueError as exc:

                    raise HTTPException(
                        status_code=422,
                        detail=(
                            "Recommendations are not "
                            "available for this program."
                        ),
                    ) from exc

                recommendations = result.get(
                    "recommendations", []
                )

                lines = []

                for index, course in enumerate(
                    recommendations,
                    start=1,
                ):

                    lines.append(
                        f"{index}. "
                        f"{course['course_name']} "
                        f"({course['course_id']}) "
                        f"- {course['credit_hours']} CH"
                    )

                if recommendations:

                    introduction = (
                        "المقررات المقترحة بناءً على "
                        "خطتك الدراسية:"
                        if arabic
                        else "Suggested courses based on "
                             "your academic curriculum:"
                    )

                    answer = (
                        introduction
                        + "\n\n"
                        + "\n".join(lines)
                    )

                else:

                    answer = (
                        "لا توجد مقررات مؤهلة للترشيح حالياً."
                        if arabic
                        else "No eligible courses are "
                             "currently available."
                    )

                return {
                    "answer": answer,
                    "category": "Course Advising",
                    "source": "UniMate Course Recommender",
                    "sources": [],
                    "retrieved_chunks": 0,
                    "grounding_status": "curriculum_rules",
                    "recommendations": recommendations,
                }

            # =====================================
            # LECTURE AND COURSE INFORMATION
            # =====================================

            course_code = (
                payload.course_code or ""
            ).strip().upper()

            if not course_code:

                return {
                    "answer": (
                        "يرجى اختيار المقرر الدراسي أولاً."
                        if arabic
                        else "Please select a course first."
                    ),
                    "category": "Course Selection",
                    "source": "UniMate",
                    "sources": [],
                    "retrieved_chunks": 0,
                    "grounding_status": "course_required",
                }

            record = provider.get_course_record(
                connection,
                course_code,
            )

            if not record:

                raise HTTPException(
                    status_code=404,
                    detail="Official course not found.",
                )

            if (
                mode == "lecture"
                and course_code not in LECTURE_COURSES
            ):

                return {
                    "answer": (
                        "لا تتوفر محاضرات مفهرسة لهذا المقرر."
                        if arabic
                        else "Lecture materials have not "
                             "been indexed for this course."
                    ),
                    "category": "Lecture QA",
                    "source": "UniMate Lecture Knowledge Base",
                    "sources": [],
                    "retrieved_chunks": 0,
                    "course_code": course_code,
                    "grounding_status": "lecture_unavailable",
                }

    except SQLAlchemyError as exc:

        raise HTTPException(
            status_code=503,
            detail="Academic database unavailable.",
        ) from exc

    # The database connection is closed before
    # starting potentially slow model inference.

    result = call_ai_service({
        "prompt": question,
        "course_code": course_code,
        "mode": mode,
        "course_record": record,
    })

    return result

# ======================================================
# AUTHENTICATED ORIGINAL TEAMMATE CHATBOT
# ======================================================

class OriginalStudentChatRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(
        min_length=1,
        max_length=1000,
    )

    course_code: str | None = Field(
        default=None,
        max_length=40,
    )


def call_original_ai_service(
    endpoint,
    payload,
    timeout=400,
):

    allowed_endpoints = {
        "/internal/original/resolve",
        "/internal/original/chat",
    }

    if endpoint not in allowed_endpoints:

        raise HTTPException(
            status_code=500,
            detail="Invalid internal endpoint.",
        )

    try:

        service_key = KEY_FILE.read_text(
            encoding="utf-8"
        ).strip()

        if not service_key:
            raise OSError(
                "Internal service key unavailable."
            )

        request = Request(
            AI_SERVICE_URL + endpoint,

            data=json.dumps(
                payload,
                ensure_ascii=False,
            ).encode("utf-8"),

            headers={
                "Content-Type": "application/json",
                "X-Service-Key": service_key,
            },

            method="POST",
        )

        with urlopen(
            request,
            timeout=timeout,
        ) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        if not isinstance(result, dict):
            raise ValueError(
                "Invalid internal response."
            )

        return result

    except HTTPError as exc:

        if exc.code == 503:

            raise HTTPException(
                status_code=503,
                detail="AI service is busy or unavailable.",
            ) from exc

        raise HTTPException(
            status_code=502,
            detail="Original chatbot service failed.",
        ) from exc

    except (
        TimeoutError,
        URLError,
        OSError,
    ) as exc:

        raise HTTPException(
            status_code=503,
            detail="Unable to connect to the AI service.",
        ) from exc

    except ValueError as exc:

        raise HTTPException(
            status_code=502,
            detail="Invalid AI service response.",
        ) from exc


@router.post("/original")
def chat_using_original_engine(
    student_id: str,

    payload: OriginalStudentChatRequest,

    current_user=Depends(get_current_user),
):

    # Preserve existing authentication and
    # student ownership protection.

    authorize_student(
        student_id,
        current_user,
    )

    question = payload.prompt.strip()

    if not question:

        raise HTTPException(
            status_code=422,
            detail="Question cannot be empty.",
        )

    selected_code = (
        payload.course_code or ""
    ).strip().upper() or None

    # ==============================================
    # 1. Read the official course catalog
    # ==============================================

    try:

        with engine.connect() as connection:

            connection.execute(
                text(
                    "SET TRANSACTION ISOLATION LEVEL "
                    "REPEATABLE READ READ ONLY"
                )
            )

            profile = provider.get_student_profile(
                connection,
                student_id,
            )

            if not profile:

                raise HTTPException(
                    status_code=404,
                    detail="Student not found.",
                )

            catalog = provider.get_course_catalog(
                connection
            )

    except SQLAlchemyError as exc:

        raise HTTPException(
            status_code=503,
            detail="Course catalog unavailable.",
        ) from exc

    known_codes = {
        course["course_code"]
        for course in catalog
    }

    if (
        selected_code is not None
        and selected_code not in known_codes
    ):

        raise HTTPException(
            status_code=404,
            detail="Official course not found.",
        )

    # ==============================================
    # 2. Use the original course resolution algorithm
    # ==============================================

    resolution = call_original_ai_service(
        "/internal/original/resolve",

        {
            "prompt": question,
            "course_code": selected_code,
            "course_catalog": catalog,
        },

        timeout=30,
    )

    resolved_course = resolution.get(
        "course"
    )

    resolved_code = None

    if resolved_course is not None:

        if not isinstance(
            resolved_course,
            dict,
        ):

            raise HTTPException(
                status_code=502,
                detail="Invalid course resolution.",
            )

        resolved_code = resolved_course.get(
            "course_code"
        )

        if resolved_code not in known_codes:

            raise HTTPException(
                status_code=404,
                detail="Resolved course is not in the official catalog.",
            )

    # ==============================================
    # 3. Retrieve actual academic records
    # ==============================================

    record = None

    student_context = None

    if resolved_code:

        try:

            with engine.connect() as connection:

                connection.execute(
                    text(
                        "SET TRANSACTION ISOLATION LEVEL "
                        "REPEATABLE READ READ ONLY"
                    )
                )

                record = provider.get_course_record(
                    connection,
                    resolved_code,
                )

                if not record:

                    raise HTTPException(
                        status_code=404,
                        detail="Official course record not found.",
                    )

                context = provider.get_student_context(
                    connection,
                    student_id,
                )

                if isinstance(context, dict):

                    # Supply only academic fields
                    # required by the chatbot.

                    allowed_fields = {
                        "department",
                        "faculty",
                        "study_year",
                        "enrollment_year",
                        "current_courses",
                        "academic_records",
                        "official_cumulative_gpa",
                        "official_academic_standing",
                        "verified_learning_style",
                        "verified_mbti",
                        "notice",
                    }

                    student_context = {
                        key: value
                        for key, value in context.items()
                        if key in allowed_fields
                    }

        except SQLAlchemyError as exc:

            raise HTTPException(
                status_code=503,
                detail="Academic records unavailable.",
            ) from exc

    # ==============================================
    # 4. Execute the teammate's original chatbot
    # ==============================================

    # PostgreSQL connections are closed before
    # potentially slow model generation.

    result = call_original_ai_service(
        "/internal/original/chat",

        {
            "prompt": question,
            "course_code": resolved_code,
            "course_catalog": catalog,
            "course_record": record,
            "student_context": student_context,
        },
    )

    return result