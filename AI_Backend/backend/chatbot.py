import os
import re
import requests
import time

from .rag.retriever import RAGRetriever
from .rag.prompt_builder import build_educational_prompt
from .rag.config import COURSE_FOLDERS, LECTURE_FALLBACK
from .database import execute_one, execute_query


class SISAcademicChatbot:
    """Course-aware chatbot: SQLite for official facts, ChromaDB for lectures."""

    def __init__(self):
        self.retriever = RAGRetriever()
        self.ollama_model = os.getenv("OLLAMA_MODEL", "qwen2.5:3b-instruct")
        self.ollama_url = os.getenv(
            "OLLAMA_URL", "http://localhost:11434/api/generate"
        )
        self.course_lookup = {}
        self._load_course_lookup()

    @staticmethod
    def _normalise_text(value):
        return " ".join(str(value or "").casefold().split())

    def _load_course_lookup(self):
        """Load every course from SQLite; retain config mappings as backup."""
        try:
            rows = execute_query(
                """
                SELECT course_code, course_title
                FROM courses
                WHERE course_code IS NOT NULL AND course_title IS NOT NULL
                """
            )
            for row in rows:
                code = str(row["course_code"]).strip()
                name = str(row["course_title"]).strip()
                if code and name:
                    details = {"course_code": code, "course_name": name}
                    self.course_lookup[code.casefold()] = details
                    self.course_lookup[name.casefold()] = details
        except Exception as exc:
            print(f"Could not load course lookup from SQLite: {exc}")

        for item in COURSE_FOLDERS.values():
            code = str(item["course_code"]).strip()
            name = str(item["course_name"]).strip()
            if code and name:
                details = {"course_code": code, "course_name": name}
                self.course_lookup[code.casefold()] = details
                self.course_lookup[name.casefold()] = details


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

    
    def generate_llm_response(self, system_prompt: str, user_prompt: str):
        start_time = time.perf_counter()

        try:
            chat_url = self.ollama_url.replace(
                "/api/generate", "/api/chat"
            )

            payload = {
                "model": self.ollama_model,
                "messages": [
                    {
                        "role": "system",
                        "content": system_prompt
                    },
                    {
                        "role": "user",
                        "content": user_prompt
                    }
                ],
                "stream": False,
                "keep_alive": "30m",
                "options": {
                    "temperature": 0.1,
                    "repeat_penalty": 1.1,
                    "num_predict": 256,
                    "num_ctx": 4096
                }
            }

            response = requests.post(
                chat_url,
                json=payload,
                timeout=180
            )

            response.raise_for_status()
            data = response.json()

            total_time = time.perf_counter() - start_time

            print("\n===== OLLAMA PERFORMANCE =====")
            print(f"Total request time: {total_time:.2f}s")

            for field in [
                "load_duration",
                "prompt_eval_duration",
                "eval_duration"
            ]:
                if field in data:
                    print(
                        f"{field}: "
                        f"{data[field] / 1e9:.2f}s"
                    )

            print(
                "Generated tokens:",
                data.get("eval_count", "N/A")
            )

            print(
                "Prompt tokens:",
                data.get("prompt_eval_count", "N/A")
            )

            prompt_tokens = data.get("prompt_eval_count") or 0
            prompt_duration = (
                data.get("prompt_eval_duration") or 0
            ) / 1e9

            print(
                "Prompt tokens/sec:",
                round(
                    prompt_tokens / max(prompt_duration, 0.001),
                    2
                )
            )

            print("==============================\n")

            return (
                data.get("message", {})
                .get("content", "")
                .strip()
            )


        except Exception as exc:
            print(f"Exception calling Ollama LLM: {exc}")
            return None


    def _get_course_context(self, course_code):
        """Fetch official course details and prerequisite title from SQLite."""
        if not course_code:
            return None
        row = execute_one(
            """
            SELECT c.course_code, c.course_title, c.credit_hours,
                   c.prerequisites, p.course_title AS prerequisite_title
            FROM courses AS c
            LEFT JOIN courses AS p ON p.course_code = c.prerequisites
            WHERE c.course_code = ?
            """,
            (str(course_code).strip(),),
        )
        if not row:
            return None

        prereq_code = str(row.get("prerequisites") or "").strip()
        if not prereq_code or prereq_code.casefold() in {"none", "null", "n/a", "na"}:
            prereq_text = "No prerequisite is recorded."
        elif row.get("prerequisite_title"):
            prereq_text = (
                f"{row['prerequisite_title']} (course code: {prereq_code})"
            )
        else:
            prereq_text = (
                f"Prerequisite course code: {prereq_code}. "
                "Its title was not found in the courses table."
            )

        return {
            "course_code": str(row["course_code"]),
            "course_title": str(row["course_title"]),
            "credit_hours": row.get("credit_hours"),
            "prerequisites": prereq_code or None,
            "prerequisite_title": row.get("prerequisite_title"),
            "context": (
                "OFFICIAL COURSE RECORD FROM SQLITE:\n"
                f"Course title: {row['course_title']}\n"
                f"Course code: {row['course_code']}\n"
                f"Credit hours: {row.get('credit_hours')}\n"
                f"Prerequisites: {prereq_text}"
            ),
        }

    def _get_student_context(self, student_id: str) -> str:
        if not student_id:
            return ""

        student = execute_one(
            """
            SELECT student_id, program_name, study_year, academic_level,
                   current_semester, cumulative_gpa, credit_hours_completed,
                   degree_completion_pct, academic_standing, assigned_course_codes
            FROM students WHERE student_id = ?
            """,
            (student_id,),
        )
        if not student:
            return f"No student record found for ID: {student_id}"

        enrollments = execute_query(
            """
            SELECT e.course_code, c.course_title, c.credit_hours, e.status,
                   e.attendance_pct, e.midterm_score_30, e.study_year,
                   e.current_semester
            FROM enrollments AS e
            LEFT JOIN courses AS c ON c.course_code = e.course_code
            WHERE e.student_id = ?
            ORDER BY e.current_semester, e.course_code
            """,
            (student_id,),
        )
        passed = execute_query(
            """
            SELECT prerequisite_code
            FROM student_passed_prerequisites
            WHERE student_id = ?
            ORDER BY prerequisite_code
            """,
            (student_id,),
        )

        lines = [
            "STUDENT ACADEMIC RECORD:",
            f"Student ID: {student['student_id']}",
            f"Program: {student['program_name']}",
            f"Study Year: {student['study_year']}",
            f"Academic Level: {student['academic_level']}",
            f"Current Semester: {student['current_semester']}",
            f"Cumulative GPA: {student['cumulative_gpa']}",
            f"Completed Credit Hours: {student['credit_hours_completed']}",
            f"Degree Completion: {student['degree_completion_pct']}%",
            f"Academic Standing: {student['academic_standing']}",
            f"Assigned Course Codes: {student['assigned_course_codes']}",
            "",
            "STUDENT ENROLLMENTS:",
        ]
        for item in enrollments:
            lines.append(
                f"- {item['course_code']} ({item['course_title'] or 'Title unavailable'}): "
                f"Status={item['status']}, Attendance={item['attendance_pct']}%, "
                f"Midterm={item['midterm_score_30']}/30, Credits={item['credit_hours']}, "
                f"Semester={item['current_semester']}"
            )
        passed_codes = [item["prerequisite_code"] for item in passed]
        lines.extend([
            "",
            "RECORDED PASSED PREREQUISITES:",
            ", ".join(passed_codes) if passed_codes else "No records found.",
        ])
        return "\n".join(lines)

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
        remaining = 6000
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

        if not docs:
            return {
                "answer": LECTURE_FALLBACK,
                "source": "Course-filtered lecture RAG",
                "sources": [],
                "similarity_score": 0,
                "category": "Lecture QA",
                "retrieved_chunks": 0,
                "course_code": code,
                "course_name": name,
            }

        context = "\n\n".join(context_parts)
        print("\n===== RAG PERFORMANCE =====")
        print(f"Comparison retrieval: {comparison}")
        print(f"Context chunks: {len(docs)}")
        print(f"Context characters: {len(context)}")
        for doc in docs:
            meta = doc.get("metadata") or {}
            print(f"  - {meta.get('source')} page {meta.get('page')}")
        print("===========================\n")

        # Fast off-topic filter. Do not use a second LLM YES/NO verifier:
        # the small local model often incorrectly rejects supported questions.
        if not self._lecture_topic_overlap(question, context):
            print("[RAG] Rejected: question has no topical overlap with lecture excerpts")
            return {
                "answer": LECTURE_FALLBACK,
                "source": "Course-filtered lecture RAG",
                "sources": self._extract_sources(docs),
                "similarity_score": 0,
                "category": "Lecture QA",
                "retrieved_chunks": len(docs),
                "course_code": code,
                "course_name": name,
                "mbti_profile": mbti,
                "learning_style": learning_style,
            }

        system_prompt, source_info = build_educational_prompt(
            rag_context=context,
            learning=learning_style,
            mbti=mbti,
            num_sources=len(docs),
            lecture_mode=True,
            course_name=name,
        )
        language = "Arabic" if self._is_arabic(prompt) else "English"

        system_prompt += f"""
STRICT LECTURE-GROUNDED TUTOR POLICY:

1. Answer ONLY using the supplied lecture excerpts
   from the selected course.

2. Do NOT use general knowledge, outside information,
   or unsupported assumptions.

3. Answer the question if the excerpts contain the
   relevant facts, even when the exact question
   is not explicitly written in the lectures.

4. For comparisons, explain each concept using its
   own lecture evidence, then describe the differences.

5. You may combine information from multiple lecture pages.

6. Do NOT invent definitions, examples, or citations.

7. If the lecture evidence is insufficient,
   return exactly:
   {LECTURE_FALLBACK}

8. Follow the student's learning style when explaining.
"""

        # Strong language control
        if language == "English":
            system_prompt += """
MANDATORY OUTPUT LANGUAGE: ENGLISH

- The student's question is written in English.
- You MUST respond entirely in English.
- Do NOT respond in Arabic.
- Do NOT translate the answer into Arabic.
- Use English for explanations, definitions, and examples.
- The language of the lecture excerpts must NOT
  determine the response language.
- Preserve programming terms, HTML tags, and CSS syntax.
"""
        else:
            system_prompt += """
MANDATORY OUTPUT LANGUAGE: ARABIC

- The student's question is written in Arabic.
- You MUST respond in Arabic.
- Use Arabic for explanations and definitions.
- Keep programming keywords, HTML tags, and CSS
  properties in their original English form.
- The language of the lecture excerpts must NOT
  determine the response language.
"""
        answer = (
            self.generate_llm_response(system_prompt, question)
            or LECTURE_FALLBACK
        )

        answer = answer.strip()

        if not answer:
            answer = LECTURE_FALLBACK

        # Retry if an English question receives an Arabic response
        if (
            language == "English"
            and answer != LECTURE_FALLBACK
            and self._is_arabic(answer)
        ):
            print("[LANGUAGE] Wrong response language detected.")

            retry_prompt = system_prompt + """
IMPORTANT LANGUAGE CORRECTION:
- The student's question is in English.
- Respond entirely in English.
- Do not write explanations in Arabic.
- Use ONLY the retrieved lecture excerpts.
- Do not invent information.
"""

            retry_answer = self.generate_llm_response(
                retry_prompt,
                question
            )

            if retry_answer:
                retry_answer = retry_answer.strip()

                if (
                    retry_answer
                    and not self._is_arabic(retry_answer)
                ):
                    answer = retry_answer

        # Preserve fallback behavior
        final = (
            LECTURE_FALLBACK
            if answer == LECTURE_FALLBACK
            else f"{answer}\n\n*{source_info}*"
        )

        # Return answer with PDF references
        return {
            "answer": final,
            "source": (
                f"Course-filtered lecture RAG + Ollama "
                f"({self.ollama_model})"
            ),
            "sources": self._extract_sources(docs),
            "similarity_score": (
                0 if answer == LECTURE_FALLBACK else 1
            ),
            "category": "Lecture QA",
            "retrieved_chunks": len(docs),
            "course_code": code,
            "course_name": name,
            "mbti_profile": mbti,
            "learning_style": learning_style,
        }

    def _query_course(self, prompt, course, mbti, learning_style,
                      include_lectures=False, student_id=None):
        record = self._get_course_context(course["course_code"])
        if not record:
            return {
                "answer": (
                    "I couldn't verify this course in the official course database. "
                    "Please check the course code or course name."
                ),
                "source": "SQLite course lookup",
                "sources": [],
                "similarity_score": 0,
                "category": "Course Information",
                "retrieved_chunks": 0,
                "course_code": course["course_code"],
                "course_name": course["course_name"],
            }

        docs = []
        if include_lectures:
            docs = self.retriever.retrieve_lecture(
                query=prompt, course_code=record["course_code"]
            )
        lecture_context = "\n\n".join(
            doc.get("text", "") for doc in docs if doc.get("text")
        )
        student_context = self._get_student_context(student_id)

        system_prompt, _ = build_educational_prompt(
            rag_context=lecture_context,
            course_context=record["context"],
            student_context=student_context,
            learning=learning_style,
            mbti=mbti,
            num_sources=len(docs),
            lecture_mode=False,
            course_mode=True,
            course_name=record["course_title"],
        )
        language = "Arabic" if self._is_arabic(prompt) else "English"
        system_prompt += f"\n\nAnswer in {language}."
        answer = self.generate_llm_response(system_prompt, prompt)
        if not answer:
            answer = "I couldn't generate a response right now. Please try again."

        source_labels = ["Official course database"]
        if docs:
            source_labels.append("course lecture materials")
        if student_context:
            source_labels.append("student academic records")

        return {
            "answer": f"{answer.strip()}\n\n*Sources: {', '.join(source_labels)}*",
            "source": "SQLite course records + course-filtered ChromaDB",
            "sources": self._extract_sources(docs),
            "similarity_score": 1,
            "category": "Course Information & Academic Advising",
            "retrieved_chunks": len(docs),
            "course_code": record["course_code"],
            "course_name": record["course_title"],
            "course_record": {k: v for k, v in record.items() if k != "context"},
            "mbti_profile": mbti,
            "learning_style": learning_style,
        }

    def query(self, prompt: str, student_id: str = None,
              temperature: float = 0.4, **kwargs):
        mbti = kwargs.get("custom_mbti") or kwargs.get("mbti") or "INTJ"
        learning_style = (
            kwargs.get("custom_learning_style")
            or kwargs.get("learning_style")
            or "Visual"
        )
        course = self._resolve_course(prompt, kwargs)
        explicit_lecture_mode = bool(
            kwargs.get("lecture_mode") or kwargs.get("is_lecture_question")
        )

        # Official course facts must be answered from SQLite, even if a course
        # is currently selected in the UI.
        if course and self._is_course_fact_question(prompt):
            return self._query_course(
                prompt, course, mbti, learning_style,
                include_lectures=False, student_id=student_id,
            )

        # Broad course questions use SQLite facts plus that course's lectures.
        if course and self._is_broad_course_question(prompt):
            return self._query_course(
                prompt, course, mbti, learning_style,
                include_lectures=True, student_id=student_id,
            )

        if explicit_lecture_mode:
            if not course:
                return {
                    "answer": (
                        "Please select or specify the course so I can search "
                        "only its lecture materials."
                    ),
                    "source": "Course selection required",
                    "sources": [],
                    "similarity_score": 0,
                    "category": "Lecture QA",
                    "retrieved_chunks": 0,
                }
            return self._query_lecture(prompt, course, mbti, learning_style)

        # Preserve the existing behavior for a selected course and lecture query.
        if course:
            return self._query_lecture(prompt, course, mbti, learning_style)

        # Never fall back to general RAG for lecture questions without a course.
        # Require a selected course so answers and citations remain lecture-grounded.
        return {
            "answer": "Please select a course so I can answer using its lectures only.",
            "source": "Course selection required",
            "sources": [],
            "similarity_score": 0,
            "category": "Lecture QA",
            "retrieved_chunks": 0,
        }

    def get_response(self, prompt: str, student_id: str = None,
                     temperature: float = 0.4, **kwargs):
        return self.query(
            prompt,
            student_id=student_id,
            temperature=temperature,
            **kwargs,
        )
