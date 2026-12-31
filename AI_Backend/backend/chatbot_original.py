import json
import os
import re
import requests
import time
from .rag.retriever import RAGRetriever
from .rag.original_prompt_builder import build_educational_prompt
from .rag.config import COURSE_FOLDERS, LECTURE_FALLBACK

class SISAcademicChatbot:
    """Course-aware chatbot: SQLite for official facts, ChromaDB for lectures."""

    def __init__(self, retriever=None, course_catalog=None, course_records=None, student_context=None, student_id=None):
        self.retriever = retriever if retriever is not None else RAGRetriever()
        self.ollama_model = os.getenv('OLLAMA_MODEL', 'qwen2.5:3b-instruct')
        self.ollama_url = os.getenv('OLLAMA_URL', 'http://127.0.0.1:11434/api/generate')
        self._course_catalog = course_catalog or []
        self._course_records = course_records or {}
        self._student_context = student_context
        self._student_id = student_id
        self.course_lookup = {}
        self._load_course_lookup()

    @staticmethod
    def _normalise_text(value):
        return ' '.join(str(value or '').casefold().split())

    def _load_course_lookup(self):
        for row in self._course_catalog:
            code = str(row.get('course_code') or '').strip()
            name = str(row.get('course_name') or row.get('course_title') or '').strip()
            if not code or not name:
                continue
            details = {'course_code': code, 'course_name': name}
            self.course_lookup[self._normalise_text(code)] = details
            self.course_lookup[self._normalise_text(name)] = details
        for item in COURSE_FOLDERS.values():
            code = str(item['course_code']).strip()
            name = str(item['course_name']).strip()
            details = {'course_code': code, 'course_name': name}
            self.course_lookup.setdefault(self._normalise_text(code), details)
            self.course_lookup.setdefault(self._normalise_text(name), details)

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
        for field in ('course_code', 'course_name'):
            course = find_course(kwargs.get(field))
            if course:
                return course
        question = str(prompt or '')
        for details in self.course_lookup.values():
            code = details['course_code']
            if re.search(f'(?<!\\w){re.escape(code)}(?!\\w)', question, flags=re.IGNORECASE):
                return details
        normalized_question = self._normalise_text(question)
        for details in self.course_lookup.values():
            name = self._normalise_text(details['course_name'])
            if name and name in normalized_question:
                return details
        return None

    def generate_llm_response(self, system_prompt: str, user_prompt: str):
        start_time = time.perf_counter()
        try:
            chat_url = self.ollama_url.replace('/api/generate', '/api/chat')
            payload = {'model': self.ollama_model, 'messages': [{'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': user_prompt}], 'stream': False, 'keep_alive': '30m', 'options': {'temperature': 0.1, 'repeat_penalty': 1.1, 'num_predict': 128, 'num_ctx': 4096}}
            response = requests.post(chat_url, json=payload, timeout=180)
            response.raise_for_status()
            data = response.json()
            total_time = time.perf_counter() - start_time
            print('\n===== OLLAMA PERFORMANCE =====')
            print(f'Total request time: {total_time:.2f}s')
            for field in ['load_duration', 'prompt_eval_duration', 'eval_duration']:
                if field in data:
                    print(f'{field}: {data[field] / 1000000000.0:.2f}s')
            print('Generated tokens:', data.get('eval_count', 'N/A'))
            print('Prompt tokens:', data.get('prompt_eval_count', 'N/A'))
            prompt_tokens = data.get('prompt_eval_count') or 0
            prompt_duration = (data.get('prompt_eval_duration') or 0) / 1000000000.0
            print('Prompt tokens/sec:', round(prompt_tokens / max(prompt_duration, 0.001), 2))
            print('==============================\n')
            return data.get('message', {}).get('content', '').strip()
        except Exception as exc:
            print(f'Exception calling Ollama LLM: {exc}')
            return None

    def _get_course_context(self, course_code):
        if not course_code:
            return None
        record = self._course_records.get(str(course_code).strip())
        if not record:
            return None
        result = dict(record)
        title = record.get('course_title') or record.get('course_name')
        if not title:
            return None
        result['course_title'] = title
        lines = ['OFFICIAL COURSE RECORD FROM POSTGRESQL:', f'Course title: {title}', f"Course code: {record['course_code']}", f"Credit hours: {record.get('credit_hours')}", '', 'PROGRAM-SPECIFIC PREREQUISITES:']
        programs = record.get('programs') or []
        if not programs:
            lines.append('No program-specific prerequisite information is available.')
        for program in programs:
            name = program.get('program_name', 'Program not specified')
            prerequisites = program.get('prerequisites') or []
            lines.append(f'Program: {name}')
            if not prerequisites:
                raw = program.get('prerequisites_raw')
                if raw and str(raw).strip().lower() not in {'none', 'null', 'n/a', 'na'}:
                    lines.append(f'Recorded requirements: {raw}')
                else:
                    lines.append('No prerequisite is recorded for this program.')
            for item in prerequisites:
                code = item.get('course_code')
                title = item.get('course_title')
                if title:
                    lines.append(f'- {title} (course code: {code})')
                else:
                    lines.append(f'- Course code: {code}; title unavailable.')
        result['context'] = '\n'.join(lines)
        return result

    def _get_student_context(self, student_id):
        if not student_id:
            return ''
        if student_id != self._student_id:
            return ''
        if not self._student_context:
            return ''
        return 'VERIFIED AVAILABLE STUDENT ACADEMIC RECORDS:\n' + json.dumps(self._student_context, ensure_ascii=False, default=str, indent=2) + '\nDo not interpret enrolled courses or unverified scores as completed prerequisites. Do not invent official GPA, attendance, academic standing, or learning preferences.'

    @staticmethod
    def _extract_sources(retrieved_docs):
        sources, seen = ([], set())
        for doc in retrieved_docs or []:
            metadata = doc.get('metadata') or {}
            source = doc.get('source', metadata.get('source', 'unknown'))
            page = metadata.get('page')
            key = (source, page)
            if key in seen:
                continue
            seen.add(key)
            sources.append({'source': source, 'page': page, 'course_code': metadata.get('course_code'), 'course_name': metadata.get('course_name')})
        return sources

    @staticmethod
    def _is_arabic(prompt):
        return bool(re.search('[\\u0600-\\u06FF]', str(prompt)))

    @staticmethod
    def _is_course_fact_question(prompt):
        terms = ['prerequisite', 'prerequisites', 'credit hours', 'course code', 'course title', 'course name', 'how many credits', 'credits', 'متطلب سابق', 'المتطلبات السابقة', 'المتطلبات', 'الساعات المعتمدة', 'عدد الساعات', 'كود المقرر', 'رمز المقرر', 'اسم المقرر']
        text = str(prompt or '').casefold()
        return any((term in text for term in terms))

    @staticmethod
    def _is_broad_course_question(prompt):
        phrases = ['tell me about', 'give me an overview', 'course overview', 'summarize this course', 'what is this course about', 'معلومات عن المقرر', 'حدثني عن', 'اعطني نبذة', 'أعطني نبذة', 'نبذة عن المقرر', 'ملخص المقرر', 'ماذا يدرس هذا المقرر']
        text = str(prompt or '').casefold()
        return any((phrase in text for phrase in phrases))

    @staticmethod
    def _lecture_topic_overlap(question, context):
        """Lightweight topical gate; semantic evidence is still decided by Ollama.

        This rejects many unrelated English questions without falsely treating
        a single generic word (e.g. 'page') as sufficient evidence.
        """
        stop = {'what', 'which', 'when', 'where', 'why', 'how', 'is', 'are', 'was', 'were', 'the', 'a', 'an', 'and', 'or', 'of', 'to', 'in', 'on', 'for', 'with', 'between', 'difference', 'compare', 'explain', 'tell', 'me', 'about', 'does', 'do', 'can', 'you', 'please', 'give', 'examples', 'example', 'this', 'that', 'these', 'those', 'today', 'now', 'define', 'describe', 'meaning', 'purpose', 'use', 'uses', 'used', 'work', 'works', 'lecture', 'course', 'topic', 'main', 'advantages', 'disadvantages'}
        terms = {t for t in re.findall('[a-z0-9]+', str(question).casefold()) if len(t) >= 2 and t not in stop}
        if re.search('[\\u0600-\\u06ff]', str(question)):
            return True
        if not terms:
            return False
        context_words = set(re.findall('[a-z0-9]+', str(context).casefold()))
        return bool(terms & context_words)

    def _query_lecture(self, prompt, course, mbti, learning_style):
        code, name = (course['course_code'], course['course_name'])
        question = str(prompt or '')
        comparison = bool(re.search('\\bhtml\\b', question, re.IGNORECASE)) and bool(re.search('\\bcss\\b', question, re.IGNORECASE)) and bool(re.search('difference|compare|versus|\\bvs\\.?\\b|فرق|مقارن', question, re.IGNORECASE))
        if comparison:
            html_docs = self.retriever.retrieve_lecture(query='HTML HyperText Markup Language page structure elements content', course_code=code, top_k=4)
            css_docs = self.retriever.retrieve_lecture(query='CSS Cascading Style Sheets presentation colors fonts styling layout', course_code=code, top_k=4)
            candidates = []
            for index in range(max(len(html_docs), len(css_docs))):
                if index < len(html_docs):
                    candidates.append(('HTML', html_docs[index]))
                if index < len(css_docs):
                    candidates.append(('CSS', css_docs[index]))
        else:
            candidates = [('LECTURE', doc) for doc in self.retriever.retrieve_lecture(query=question, course_code=code)]
        docs = []
        context_parts = []
        seen = set()
        remaining = 6000
        for topic, doc in candidates:
            content = str(doc.get('text') or '').strip()
            metadata = doc.get('metadata') or {}
            if not content:
                continue
            key = (metadata.get('source'), metadata.get('page'), content)
            if key in seen:
                continue
            seen.add(key)
            if remaining <= 0:
                break
            allowance = min(1800 if comparison else remaining, remaining)
            excerpt = content[:allowance]
            if not excerpt:
                continue
            docs.append(doc)
            context_parts.append(f"[{topic} | {metadata.get('source', 'lecture')} | page {metadata.get('page', '?')}]\n{excerpt}")
            remaining -= len(excerpt)
        if not docs:
            return {'answer': LECTURE_FALLBACK, 'source': 'Course-filtered lecture RAG', 'sources': [], 'similarity_score': 0, 'category': 'Lecture QA', 'retrieved_chunks': 0, 'course_code': code, 'course_name': name}
        context = '\n\n'.join(context_parts)
        print('\n===== RAG PERFORMANCE =====')
        print(f'Comparison retrieval: {comparison}')
        print(f'Context chunks: {len(docs)}')
        print(f'Context characters: {len(context)}')
        for doc in docs:
            meta = doc.get('metadata') or {}
            print(f"  - {meta.get('source')} page {meta.get('page')}")
        print('===========================\n')
        if not self._lecture_topic_overlap(question, context):
            print('[RAG] Rejected: question has no topical overlap with lecture excerpts')
            return {'answer': LECTURE_FALLBACK, 'source': 'Course-filtered lecture RAG', 'sources': self._extract_sources(docs), 'similarity_score': 0, 'category': 'Lecture QA', 'retrieved_chunks': len(docs), 'course_code': code, 'course_name': name, 'mbti_profile': mbti, 'learning_style': learning_style}
        system_prompt, source_info = build_educational_prompt(rag_context=context, learning=learning_style, mbti=mbti, num_sources=len(docs), lecture_mode=True, course_name=name)
        language = 'Arabic' if self._is_arabic(prompt) else 'English'
        system_prompt += f"\nSTRICT LECTURE-GROUNDED TUTOR POLICY:\n\n1. Answer ONLY using the supplied lecture excerpts\n   from the selected course.\n\n2. Do NOT use general knowledge, outside information,\n   or unsupported assumptions.\n\n3. Answer the question if the excerpts contain the\n   relevant facts, even when the exact question\n   is not explicitly written in the lectures.\n\n4. For comparisons, explain each concept using its\n   own lecture evidence, then describe the differences.\n\n5. You may combine information from multiple lecture pages.\n\n6. Do NOT invent definitions, examples, or citations.\n\n7. If the lecture evidence is insufficient,\n   return exactly:\n   {LECTURE_FALLBACK}\n\n8. Follow the student's learning style when explaining.\n"
        if language == 'English':
            system_prompt += "\nMANDATORY OUTPUT LANGUAGE: ENGLISH\n\n- The student's question is written in English.\n- You MUST respond entirely in English.\n- Do NOT respond in Arabic.\n- Do NOT translate the answer into Arabic.\n- Use English for explanations, definitions, and examples.\n- The language of the lecture excerpts must NOT\n  determine the response language.\n- Preserve programming terms, HTML tags, and CSS syntax.\n"
        else:
            system_prompt += "\nMANDATORY OUTPUT LANGUAGE: ARABIC\n\n- The student's question is written in Arabic.\n- You MUST respond in Arabic.\n- Use Arabic for explanations and definitions.\n- Keep programming keywords, HTML tags, and CSS\n  properties in their original English form.\n- The language of the lecture excerpts must NOT\n  determine the response language.\n"
        answer = self.generate_llm_response(system_prompt, question) or LECTURE_FALLBACK
        answer = answer.strip()
        if not answer:
            answer = LECTURE_FALLBACK
        if language == 'English' and answer != LECTURE_FALLBACK and self._is_arabic(answer):
            print('[LANGUAGE] Wrong response language detected.')
            retry_prompt = system_prompt + "\nIMPORTANT LANGUAGE CORRECTION:\n- The student's question is in English.\n- Respond entirely in English.\n- Do not write explanations in Arabic.\n- Use ONLY the retrieved lecture excerpts.\n- Do not invent information.\n"
            retry_answer = self.generate_llm_response(retry_prompt, question)
            if retry_answer:
                retry_answer = retry_answer.strip()
                if retry_answer and (not self._is_arabic(retry_answer)):
                    answer = retry_answer
        final = LECTURE_FALLBACK if answer == LECTURE_FALLBACK else f'{answer}\n\n*{source_info}*'
        return {'answer': final, 'source': f'Course-filtered lecture RAG + Ollama ({self.ollama_model})', 'sources': self._extract_sources(docs), 'similarity_score': 0 if answer == LECTURE_FALLBACK else 1, 'category': 'Lecture QA', 'retrieved_chunks': len(docs), 'course_code': code, 'course_name': name, 'mbti_profile': mbti, 'learning_style': learning_style}

    def _query_course(self, prompt, course, mbti, learning_style, include_lectures=False, student_id=None):
        record = self._get_course_context(course['course_code'])
        if not record:
            return {'answer': "I couldn't verify this course in the official course database. Please check the course code or course name.", 'source': 'PostgreSQL course lookup', 'sources': [], 'similarity_score': 0, 'category': 'Course Information', 'retrieved_chunks': 0, 'course_code': course['course_code'], 'course_name': course['course_name']}
        docs = []
        if include_lectures:
            docs = self.retriever.retrieve_lecture(query=prompt, course_code=record['course_code'])
        lecture_context = '\n\n'.join((doc.get('text', '') for doc in docs if doc.get('text')))
        student_context = self._get_student_context(student_id)
        system_prompt, _ = build_educational_prompt(rag_context=lecture_context, course_context=record['context'], student_context=student_context, learning=learning_style, mbti=mbti, num_sources=len(docs), lecture_mode=False, course_mode=True, course_name=record['course_title'])
        language = 'Arabic' if self._is_arabic(prompt) else 'English'
        system_prompt += f'\n\nAnswer in {language}.'
        answer = self.generate_llm_response(system_prompt, prompt)
        if not answer:
            answer = "I couldn't generate a response right now. Please try again."
        source_labels = ['Official course database']
        if docs:
            source_labels.append('course lecture materials')
        if student_context:
            source_labels.append('student academic records')
        return {'answer': f"{answer.strip()}\n\n*Sources: {', '.join(source_labels)}*", 'source': 'PostgreSQL course records + course-filtered ChromaDB', 'sources': self._extract_sources(docs), 'similarity_score': 1, 'category': 'Course Information & Academic Advising', 'retrieved_chunks': len(docs), 'course_code': record['course_code'], 'course_name': record['course_title'], 'course_record': {k: v for k, v in record.items() if k != 'context'}, 'mbti_profile': mbti, 'learning_style': learning_style}

    def query(self, prompt: str, student_id: str=None, temperature: float=0.4, **kwargs):
        mbti = kwargs.get('custom_mbti') or kwargs.get('mbti') or 'Not specified'
        learning_style = kwargs.get('custom_learning_style') or kwargs.get('learning_style') or 'Not specified'
        course = self._resolve_course(prompt, kwargs)
        explicit_lecture_mode = bool(kwargs.get('lecture_mode') or kwargs.get('is_lecture_question'))
        if course and self._is_course_fact_question(prompt):
            return self._query_course(prompt, course, mbti, learning_style, include_lectures=False, student_id=student_id)
        if course and self._is_broad_course_question(prompt):
            return self._query_course(prompt, course, mbti, learning_style, include_lectures=True, student_id=student_id)
        if explicit_lecture_mode:
            if not course:
                return {'answer': 'Please select or specify the course so I can search only its lecture materials.', 'source': 'Course selection required', 'sources': [], 'similarity_score': 0, 'category': 'Lecture QA', 'retrieved_chunks': 0}
            return self._query_lecture(prompt, course, mbti, learning_style)
        if course:
            return self._query_lecture(prompt, course, mbti, learning_style)
        return {'answer': 'Please select a course so I can answer using its lectures only.', 'source': 'Course selection required', 'sources': [], 'similarity_score': 0, 'category': 'Lecture QA', 'retrieved_chunks': 0}

    def get_response(self, prompt: str, student_id: str=None, temperature: float=0.4, **kwargs):
        return self.query(prompt, student_id=student_id, temperature=temperature, **kwargs)
