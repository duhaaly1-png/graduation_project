from .rag.config import LECTURE_FALLBACK

"""
Internal UniMate AI service.

Runs separately from the main PostgreSQL backend.
Only listens locally and requires a shared service key.
"""

from pathlib import Path
from threading import Lock
from typing import Literal
from hmac import compare_digest

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field, ConfigDict

from .chatbot_engine import SISAcademicChatbot
from .rag.retriever import RAGRetriever
from .rag.generator import GenerationError
from .rag.config import COURSE_FOLDERS, SERVICE_KEY_FILE


KEY_FILE = SERVICE_KEY_FILE

SERVICE_KEY = KEY_FILE.read_text(
    encoding="utf-8"
).strip()

if not SERVICE_KEY:
    raise RuntimeError(
        "Internal service key is missing."
    )


app = FastAPI(
    title="UniMate Internal AI Service",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


retriever = None
inference_lock = Lock()


class InternalChatRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    prompt: str = Field(
        min_length=1,
        max_length=1000,
    )

    course_code: str = Field(
        min_length=1,
        max_length=40,
    )

    mode: Literal[
        "auto",
        "lecture",
        "course",
    ] = "auto"

    course_record: dict | None = None


def authorize(service_key):

    if not service_key:
        raise HTTPException(
            status_code=401,
            detail="Service authentication required.",
        )

    if not compare_digest(
        service_key.encode("utf-8"),
        SERVICE_KEY.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid service credentials.",
        )


@app.get("/health")
def health(
    x_service_key: str | None = Header(
        default=None
    ),
):

    authorize(x_service_key)

    return {
        "status": "online",
        "service": "UniMate AI",
        "retriever_loaded": retriever is not None,
        "database_access": False,
    }


@app.post("/internal/chat")
def chat(
    payload: InternalChatRequest,
    x_service_key: str | None = Header(
        default=None
    ),
):

    global retriever

    authorize(x_service_key)

    question = payload.prompt.strip()
    code = payload.course_code.strip()

    if not question or not code:

        raise HTTPException(
            status_code=422,
            detail="Question and course are required.",
        )

    record = payload.course_record

    if record is not None:

        if (
            record.get("course_code") != code
            or not record.get("course_title")
            or "credit_hours" not in record
        ):

            raise HTTPException(
                status_code=422,
                detail="Invalid official course context.",
            )

    configured_courses = {
        item["course_code"]: item
        for item in COURSE_FOLDERS.values()
    }

    if code not in configured_courses and not record:

        raise HTTPException(
            status_code=404,
            detail="Course is not available.",
        )

    if not inference_lock.acquire(blocking=False):

        raise HTTPException(
            status_code=503,
            detail=(
                "The AI service is processing "
                "another request."
            ),
        )

    try:

        if retriever is None:

            retriever = RAGRetriever()

        catalog = []

        if record:

            catalog.append({
                "course_code": code,
                "course_name": record["course_title"],
            })

        chatbot = SISAcademicChatbot(
            retriever=retriever,
            course_catalog=catalog,
            course_record=record,
        )

        result = chatbot.query(
            prompt=question,
            course_code=code,
            mode=payload.mode,
        )

        return result

    except GenerationError:

        raise HTTPException(
            status_code=503,
            detail="AI generation is temporarily unavailable.",
        )

    except Exception:

        raise HTTPException(
            status_code=500,
            detail="Internal AI processing failed.",
        )

    finally:

        inference_lock.release()

# ======================================================
# ORIGINAL TEAMMATE CHATBOT - COMPATIBILITY ENDPOINTS
# ======================================================

from .chatbot_original import (
    SISAcademicChatbot as OriginalAcademicChatbot
)


class OriginalResolveRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(
        min_length=1,
        max_length=1000,
    )

    course_code: str | None = Field(
        default=None,
        max_length=40,
    )

    course_catalog: list[dict] = Field(
        max_length=1000,
    )


class OriginalChatRequest(OriginalResolveRequest):

    course_record: dict | None = None

    student_context: dict | None = None


@app.post("/internal/original/resolve")
def resolve_original_course(
    payload: OriginalResolveRequest,
    x_service_key: str | None = Header(default=None),
):

    authorize(x_service_key)

    question = payload.prompt.strip()

    if not question:
        raise HTTPException(
            status_code=422,
            detail="Question cannot be empty.",
        )

    # Course resolution does not require embeddings.
    # The original resolver is used without loading
    # the lecture retrieval model.

    chatbot = OriginalAcademicChatbot(
        retriever=object(),
        course_catalog=payload.course_catalog,
    )

    course = chatbot._resolve_course(
        question,
        {
            "course_code": payload.course_code,
        },
    )

    return {
        "course": course,
    }


@app.post("/internal/original/chat")
def original_chat(
    payload: OriginalChatRequest,
    x_service_key: str | None = Header(default=None),
):

    global retriever

    authorize(x_service_key)

    question = payload.prompt.strip()

    if not question:
        raise HTTPException(
            status_code=422,
            detail="Question cannot be empty.",
        )

    records = {}

    if payload.course_record is not None:

        record = payload.course_record

        record_code = record.get("course_code")

        if (
            not record_code
            or record_code != payload.course_code
        ):

            raise HTTPException(
                status_code=422,
                detail="Course record does not match course selection.",
            )

        records[record_code] = record

    if not inference_lock.acquire(
        blocking=False
    ):

        raise HTTPException(
            status_code=503,
            detail="AI service is currently busy.",
        )

    try:

        # Reuse the existing shared retriever.

        if payload.course_code:

            if retriever is None:
                retriever = RAGRetriever()

            active_retriever = retriever

        else:

            # The original missing-course response
            # does not require lecture retrieval.

            active_retriever = object()

        # Use a request-local student reference.
        # The actual university ID is not required
        # by the language model.

        student_ref = (
            "current_student"
            if payload.student_context
            else None
        )

        chatbot = OriginalAcademicChatbot(
            retriever=active_retriever,

            course_catalog=payload.course_catalog,

            course_records=records,

            student_context=payload.student_context,

            student_id=student_ref,
        )

        # Execute the teammate's original query method.
        # No replacement classification algorithm.

        result = chatbot.query(
            prompt=question,
            student_id=student_ref,
            course_code=payload.course_code,
        )

        if not isinstance(result, dict):

            raise HTTPException(
                status_code=502,
                detail="Invalid chatbot response.",
            )

        result = dict(result)

        # Original similarity_score values are fixed
        # indicators, not measured confidence scores.

        result.pop("similarity_score", None)

        answer = str(
            result.get("answer") or ""
        ).strip()

        if not answer:

            raise HTTPException(
                status_code=502,
                detail="Empty chatbot response.",
            )

        source = str(
            result.get("source") or ""
        )

        category = str(
            result.get("category") or ""
        )

        if source == "Course selection required":

            result["grounding_status"] = (
                "course_required"
            )

        elif answer == LECTURE_FALLBACK:

            result["grounding_status"] = (
                "insufficient_evidence"
            )

            # Retrieved candidates are not supporting
            # evidence when the answer is rejected.

            result["retrieved_candidates"] = (
                result.get("sources", [])
            )

            result["sources"] = []

        elif result.get("course_record"):

            result["grounding_status"] = (
                "official_context_used"
            )

        elif (
            category == "Lecture QA"
            and result.get("retrieved_chunks", 0) > 0
        ):

            result["grounding_status"] = (
                "lecture_context_used"
            )

        else:

            result["grounding_status"] = (
                "unverified"
            )

        result["engine"] = (
            "original_teammate_chatbot"
        )

        return result

    except HTTPException:
        raise

    except Exception as exc:

        print(
            "[Original chatbot error]",
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=500,
            detail="Original chatbot processing failed.",
        ) from exc

    finally:

        inference_lock.release()

# UniMate incremental lecture upload
from .lecture_ingestion import router as internal_lecture_router
app.include_router(internal_lecture_router)


# UniMate read-only student materials
from .materials_internal import router as internal_materials_router
app.include_router(internal_materials_router)
