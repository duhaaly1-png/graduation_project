
from .rag.generator import (
    generate_ai_response,
    GenerationError,
    OLLAMA_MODEL,
)

from .rag.prompt_adapter import (
    build_optimized_prompt,
    detect_language,
    validate_answer_language,
)
import os
import re
import requests
import time

from .rag.retriever import RAGRetriever
from .rag.prompt_builder import build_educational_prompt
from .rag.config import COURSE_FOLDERS, LECTURE_FALLBACK


class SISAcademicChatbot:
    """Course-aware UniMate chatbot with supplied academic context."""

    def __init__(
        self,
        retriever=None,
        course_catalog=None,
        course_record=None,
    ):
        self.retriever = (
            retriever
            if retriever is not None
            else RAGRetriever()
        )

        self.ollama_model = OLLAMA_MODEL
        self.course_catalog = course_catalog or []
        self.course_record = course_record
        self.course_lookup = {}

        self._load_course_lookup()

    @staticmethod
    def _normalise_text(value):
        return " ".join(str(value or "").casefold().split())

    def _load_course_lookup(self):

        for item in [
            *COURSE_FOLDERS.values(),
            *self.course_catalog,
        ]:

            code = str(item["course_code"]).strip()

            name = str(
                item.get("course_name")
                or item.get("course_title")
                or ""
            ).strip()

            if code and name:

                details = {
                    "course_code": code,
                    "course_name": name,
                }

                self.course_lookup[
                    self._normalise_text(code)
                ] = details

                self.course_lookup[
                    self._normalise_text(name)
                ] = details


    def _resolve_course(self, prompt, kwargs):
        """
        Resolve the selected course from the request or question.
        Only return a course that exists in the course lookup.
        """
        def find_course(value):
            if value is None:
                return None

            key = self._normalise_text(value)
            if not key:
                return None

            return self.course_lookup.get(key)

        # 1. Prefer the explicitly selected course.
        for field in ("course_code", "course_name"):
            course = find_course(kwargs.get(field))
            if course:
                return course

        # 2. Check for a known course code in the question.
        question = str(prompt or "")
        for details in self.course_lookup.values():
            code = details["course_code"]
            if re.search(
                rf"(?<!\w){re.escape(code)}(?!\w)",
                question,
                flags=re.IGNORECASE
            ):
                return details

        # 3. Check for an explicitly mentioned course title.
        normalized_question = self._normalise_text(question)

        for details in self.course_lookup.values():
            name = self._normalise_text(details["course_name"])
            if name and name in normalized_question:
                return details

        # Never guess a course or search another course.
        return None

    
    def generate_llm_response(
        self,
        system_prompt,
        user_prompt,
    ):

        answer = generate_ai_response(
            prompt=user_prompt,
            temperature=0.1,
            system_message=system_prompt,
        )

        if not validate_answer_language(
            answer, user_prompt
        ):

            answer = generate_ai_response(
                prompt=user_prompt,
                temperature=0.0,
                system_message=(
                    system_prompt
                    + "\nAnswer only in "
                    + detect_language(user_prompt)
                    + "."
                ),
            )

        if not validate_answer_language(
            answer, user_prompt
        ):
            raise GenerationError(
                "Answer language validation failed."
            )

        return answer


    def _get_course_context(self, course_code):

        record = self.course_record

        if not record:
            return None

        if record.get("course_code") != course_code:
            return None

        return record

    def _get_student_context(self, student_id=None):

        # Personal context is handled by the
        # authenticated main UniMate backend.
        return ""

    @staticmethod
    def _extract_sources(retrieved_docs):
        sources, seen = [], set()
        for doc in retrieved_docs or []:
            metadata = doc.get("metadata") or {}
            source = doc.get("source", metadata.get("source", "unknown"))
            page = metadata.get("page")
            key = (source, page)
            if key in seen:
                continue
            seen.add(key)
            sources.append({
                "source": source,
                "page": page,
                "course_code": metadata.get("course_code"),
                "course_name": metadata.get("course_name"),
            })
        return sources

    @staticmethod
    def _is_arabic(prompt):
        return bool(re.search(r"[\u0600-\u06FF]", str(prompt)))

    @staticmethod
    def _is_course_fact_question(prompt):
        terms = [
            "prerequisite", "prerequisites", "credit hours", "course code",
            "course title", "course name", "how many credits", "credits",
            "متطلب سابق", "المتطلبات السابقة", "المتطلبات", "الساعات المعتمدة",
            "عدد الساعات", "كود المقرر", "رمز المقرر", "اسم المقرر",
        ]
        text = str(prompt or "").casefold()
        return any(term in text for term in terms)

    @staticmethod
    def _is_broad_course_question(prompt):
        phrases = [
            "tell me about", "give me an overview", "course overview",
            "summarize this course", "what is this course about",
            "معلومات عن المقرر", "حدثني عن", "اعطني نبذة", "أعطني نبذة",
            "نبذة عن المقرر", "ملخص المقرر", "ماذا يدرس هذا المقرر",
        ]
        text = str(prompt or "").casefold()
        return any(phrase in text for phrase in phrases)

    @staticmethod
    def _lecture_topic_overlap(question, context):
        """Lightweight topical gate; semantic evidence is still decided by Ollama.

        This rejects many unrelated English questions without falsely treating
        a single generic word (e.g. 'page') as sufficient evidence.
        """
        stop = {
            "what", "which", "when", "where", "why", "how", "is", "are",
            "was", "were", "the", "a", "an", "and", "or", "of", "to",
            "in", "on", "for", "with", "between", "difference", "compare",
            "explain", "tell", "me", "about", "does", "do", "can", "you",
            "please", "give", "examples", "example", "this", "that",
            "these", "those", "today", "now", "define", "describe",
            "meaning", "purpose", "use", "uses", "used", "work", "works",
            "lecture", "course", "topic", "main", "advantages", "disadvantages",
        }
        terms = {
            t for t in re.findall(r"[a-z0-9]+", str(question).casefold())
            if len(t) >= 2 and t not in stop
        }
        # Avoid incorrectly rejecting Arabic questions with an English-only gate.
        if re.search(r"[\u0600-\u06ff]", str(question)):
            return True
        if not terms:
            return False
        context_words = set(re.findall(r"[a-z0-9]+", str(context).casefold()))
        return bool(terms & context_words)

    def _query_lecture(self, prompt, course, mbti, learning_style):
        code, name = course["course_code"], course["course_name"]
        question = str(prompt or "")
        # Comparison questions need evidence for both sides. A single nearest-neighbor
        # search may return mostly HTML pages even when CSS pages are available.
        comparison = (
            bool(re.search(r"\bhtml\b", question, re.IGNORECASE))
            and bool(re.search(r"\bcss\b", question, re.IGNORECASE))
            and bool(re.search(r"difference|compare|versus|\bvs\.?\b|فرق|مقارن", question, re.IGNORECASE))
        )

        if comparison:
            html_docs = self.retriever.retrieve_lecture(
                query="HTML HyperText Markup Language page structure elements content",
                course_code=code,
                top_k=4,
            )
            css_docs = self.retriever.retrieve_lecture(
                query="CSS Cascading Style Sheets presentation colors fonts styling layout",
                course_code=code,
                top_k=4,
            )
            # Interleave to give both topics room in the prompt.
            candidates = []
            for index in range(max(len(html_docs), len(css_docs))):
                if index < len(html_docs):
                    candidates.append(("HTML", html_docs[index]))
                if index < len(css_docs):
                    candidates.append(("CSS", css_docs[index]))
        else:
            candidates = [
                ("LECTURE", doc)
                for doc in self.retriever.retrieve_lecture(
                    query=question, course_code=code
                )
            ]

        docs = []
        context_parts = []
        seen = set()
        remaining = 3600
        for topic, doc in candidates:
            content = str(doc.get("text") or "").strip()
            metadata = doc.get("metadata") or {}
            if not content:
                continue
            key = (metadata.get("source"), metadata.get("page"), content)
            if key in seen:
                continue
            seen.add(key)
            if remaining <= 0:
                break
            # Keep each chunk bounded so a long HTML page cannot consume
            # the entire budget before CSS evidence is included.
            allowance = min(1800 if comparison else remaining, remaining)
            excerpt = content[:allowance]
            if not excerpt:
                continue
            docs.append(doc)
            context_parts.append(
                f"[{topic} | {metadata.get('source', 'lecture')} | "
                f"page {metadata.get('page', '?')}]\n{excerpt}"
            )
            remaining -= len(excerpt)


        language = detect_language(question)

        fallback = (
            "المعلومات المطلوبة غير متوفرة "
            "في محتوى المحاضرات."
            if language == "Arabic"
            else LECTURE_FALLBACK
        )

        context = "\n\n".join(context_parts)

        response = {
            "answer": fallback,
            "source": "Course-filtered lecture RAG",
            "sources": [],
            "category": "Lecture QA",
            "retrieved_chunks": len(docs),
            "course_code": code,
            "course_name": name,
            "grounding_status": "insufficient_evidence",
            "comparison_retrieval": comparison,
        }

        if not docs:
            return response

        if comparison:

            # Require evidence mentioning both topics.
            if not html_docs or not css_docs:
                return response

            if not all(
                re.search(
                    rf"\b{topic}\b",
                    context,
                    re.IGNORECASE,
                )
                for topic in ("HTML", "CSS")
            ):
                return response

        if not self._lecture_topic_overlap(
            question, context
        ):
            return response

        system_prompt, _ = build_optimized_prompt(
            question=question,
            rag_context=context,
            learning=learning_style,
            mbti=mbti,
            num_sources=len(docs),
            lecture_mode=True,
            course_name=name,
        )

        if comparison:

            system_prompt += (
                "\nExplain both concepts using their "
                "respective lecture excerpts."
            )

        answer = self.generate_llm_response(
            system_prompt,
            question,
        ).strip()

        # Correct known terminology and translation
        # artifacts observed in our quality tests.

        answer = re.sub(
            r"\bCascaded Style Sheets\b",
            "Cascading Style Sheets",
            answer,
            flags=re.IGNORECASE,
        )

        answer = answer.replace(
            "لغة م mark up",
            "لغة ترميز",
        )

        if answer in {
            fallback,
            LECTURE_FALLBACK,
        }:
            return response

        response.update({
            "answer": answer,
            "source": (
                "Course-filtered lecture RAG "
                "+ Ollama"
            ),
            "sources": self._extract_sources(docs),
            "grounding_status": "lecture_context_used",
        })

        return response

    def _query_course(
        self,
        prompt,
        course,
        mbti,
        learning_style,
        include_lectures=False,
        student_id=None,
    ):

        record = self._get_course_context(
            course["course_code"]
        )

        arabic = (
            detect_language(prompt) == "Arabic"
        )

        result = {
            "category": "Course Information",
            "course_code": course["course_code"],
            "course_name": course["course_name"],
            "source": "Official PostgreSQL curriculum",
            "sources": [],
            "retrieved_chunks": 0,
            "grounding_status": "official_record",
        }

        if not record:

            result["answer"] = (
                "لا تتوفر بيانات رسمية لهذا المقرر."
                if arabic
                else "Official course information "
                     "is not available."
            )

            result["grounding_status"] = (
                "official_record_unavailable"
            )

            return result

        if arabic:

            details = [
                f"المقرر: {record['course_title']}",
                f"رمز المقرر: {record['course_code']}",
                f"الساعات المعتمدة: {record['credit_hours']}",
            ]

        else:

            details = [
                f"Course: {record['course_title']}",
                f"Course code: {record['course_code']}",
                f"Credit hours: {record['credit_hours']}",
            ]

        for program in record.get("programs", []):

            prerequisites = program.get(
                "prerequisites", []
            )

            labels = [
                (
                    f"{item['course_title']} "
                    f"({item['course_code']})"
                    if item.get("course_title")
                    else item["course_code"]
                )
                for item in prerequisites
            ]

            prerequisite_text = ", ".join(labels)

            if not prerequisite_text:
                prerequisite_text = (
                    "لا توجد متطلبات مسجلة"
                    if arabic
                    else "No prerequisites recorded"
                )

            details.append(
                f"\n{program['program_name']}: "
                f"{prerequisite_text}"
            )

        result["answer"] = "\n".join(details)
        result["course_record"] = record

        # Preserve the original broad-course behavior:
        # official facts plus available lecture evidence.

        if include_lectures:

            lecture = self._query_lecture(
                prompt,
                course,
                mbti,
                learning_style,
            )

            if lecture["grounding_status"] == (
                "lecture_context_used"
            ):

                result["answer"] += (
                    "\n\n" + lecture["answer"]
                )

                result["sources"] = lecture["sources"]

                result["retrieved_chunks"] = (
                    lecture["retrieved_chunks"]
                )

                result["grounding_status"] = (
                    "official_record_and_lecture_context"
                )

        return result

    def query(
        self,
        prompt,
        student_id=None,
        temperature=0.1,
        **kwargs,
    ):

        prompt = str(prompt or "").strip()

        if not prompt:
            raise ValueError(
                "Question cannot be empty."
            )

        mbti = None
        learning_style = None

        explicit_code = kwargs.get("course_code")

        if explicit_code:

            course = self.course_lookup.get(
                self._normalise_text(explicit_code)
            )

        else:

            course = self._resolve_course(
                prompt,
                kwargs,
            )

        if not course:

            return {
                "answer": (
                    "يرجى اختيار المقرر الدراسي."
                    if detect_language(prompt) == "Arabic"
                    else "Please select a valid course."
                ),
                "source": "Course selection required",
                "sources": [],
                "category": "Lecture QA",
                "retrieved_chunks": 0,
                "grounding_status": "course_required",
            }

        mode = kwargs.get("mode", "auto")

        if mode == "course" or (
            mode == "auto"
            and self._is_course_fact_question(prompt)
        ):

            return self._query_course(
                prompt,
                course,
                mbti,
                learning_style,
            )

        if (
            mode == "auto"
            and self._is_broad_course_question(prompt)
        ):

            return self._query_course(
                prompt,
                course,
                mbti,
                learning_style,
                include_lectures=True,
            )

        return self._query_lecture(
            prompt,
            course,
            mbti,
            learning_style,
        )

    def get_response(self, prompt: str, student_id: str = None,
                     temperature: float = 0.4, **kwargs):
        return self.query(
            prompt,
            student_id=student_id,
            temperature=temperature,
            **kwargs,
        )
