import re

import chromadb
from sentence_transformers import SentenceTransformer

from .config import (
    CHROMA_DIR,
    COLLECTION_NAME,
    EMBEDDING_MODEL,
    TOP_K,
)


class RAGRetriever:
    def __init__(self):
        self.client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=None,
        )
        self.encoder = None

    @staticmethod
    def _normalize_code(value):
        return re.sub(r"[^A-Z0-9]", "", str(value).upper())

    @staticmethod
    def _normalize_text(value):
        return " ".join(
            re.sub(r"[^\w]+", " ", str(value).casefold()).split()
        )
    
    @staticmethod
    def _expand_lecture_query(query):
        """Add lecture terminology to short HTML/CSS questions for retrieval only."""
        text = str(query).casefold()

        html_terms = [
            "html", "html5", "hypertext",
            "لغة html", "اتش تي ام ال",
        ]

        css_terms = [
            "css", "cascading style",
            "لغة css", "سي اس اس",
        ]

        if any(term in text for term in html_terms):
            return (
                query
                + " HyperText Markup Language "
                + "platform independent markup language "
                + "describing the content of Web pages "
                + "multimedia links HTML5"
            )

        if any(term in text for term in css_terms):
            return (
                query
                + " Cascading Style Sheets "
                + "styles presentation appearance of web pages "
                + "HTML CSS styling"
            )

        return query


    def retrieve_lecture(self, query, course_code, top_k=TOP_K):
     """
     Search only lecture chunks belonging to the supplied course code.
     It never falls back to another course or to general semantic search.
     """
     if not course_code:
        return []

     course_code = str(course_code).strip()
     if not course_code:
         return []

     if self.collection.count() == 0:
         return []

     if self.encoder is None:
         self.encoder = SentenceTransformer(EMBEDDING_MODEL, device="cpu")
     expanded_query = self._expand_lecture_query(query)
     query_embedding = self.encoder.encode(expanded_query).tolist()

     results = self.collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        where={
            "$and": [
                {"course_code": course_code},
                {"document_type": "lecture"},
            ]
        },
        include=["documents", "metadatas", "distances"],
    )

     retrieved = []
     documents = (results.get("documents") or [[]])[0]
     metadatas = (results.get("metadatas") or [[]])[0]
     distances = (results.get("distances") or [[]])[0]

     for index, (document, metadata) in enumerate(zip(documents, metadatas)):
        metadata = metadata or {}
        retrieved.append({
            "text": document,
            "source": metadata.get("source", "unknown"),
            "metadata": metadata,
            "distance": (
                distances[index] if index < len(distances) else None
            ),
         })

     # Reject unrelated lecture content.
     MAX_DISTANCE = 18.0

     if not retrieved:
        return []

     best_distance = retrieved[0]["distance"]

     if best_distance is None or best_distance > MAX_DISTANCE:
        return []

     return [
         item
         for item in retrieved
         if item["distance"] is not None
         and item["distance"] <= MAX_DISTANCE
     ]

    def retrieve_quiz_chunks(self, course_code, topic="", max_chunks=30):
        """Sample across lecture files; rank by semantic similarity when a topic is supplied."""
        import random
        from collections import defaultdict

        code = str(course_code or "").strip()
        if not code:
            return []
        where = {"$and": [{"course_code": code}, {"document_type": "lecture"}]}
        # Fetch all course chunks (not just the first 30, which often belong to HTML).
        data = self.collection.get(where=where, include=["documents", "metadatas"])
        rows = [
            {"text": text, "metadata": meta or {}, "source": (meta or {}).get("source", "unknown")}
            for text, meta in zip(data.get("documents") or [], data.get("metadatas") or [])
            if text and text.strip()
        ]
        if not rows:
            return []
        if topic and topic.strip():
            # Rank a larger candidate set, then diversify by page and source.
            embedding = self.encoder.encode(self._expand_lecture_query(topic)).tolist()
            ranked = self.collection.query(
                query_embeddings=[embedding], n_results=min(len(rows), max(max_chunks * 4, 60)),
                where=where, include=["documents", "metadatas", "distances"]
            )
            rows = [
                {"text": text, "metadata": meta or {}, "source": (meta or {}).get("source", "unknown")}
                for text, meta in zip((ranked.get("documents") or [[]])[0], (ranked.get("metadatas") or [[]])[0])
                if text and text.strip()
            ]
        else:
            random.shuffle(rows)
        groups = defaultdict(list)
        for row in rows:
            groups[row["source"]].append(row)
        # Round-robin across PDFs; randomize starting file on each request.
        keys = list(groups)
        random.shuffle(keys)
        selected = []
        seen_pages = set()
        while len(selected) < max_chunks and any(groups.values()):
            progressed = False
            for key in keys:
                while groups[key]:
                    row = groups[key].pop(0)
                    page_key = (key, row["metadata"].get("page"))
                    if page_key in seen_pages:
                        continue
                    seen_pages.add(page_key)
                    selected.append(row)
                    progressed = True
                    break
                if len(selected) >= max_chunks:
                    break
            if not progressed:
                break
        return selected

    def retrieve(self, query, top_k=TOP_K):
        """
        General-purpose retrieval retained for non-lecture flows.
        Lecture QA must call retrieve_lecture() with a course code instead.
        """
        if self.collection.count() == 0:
            return []

        query_embedding = self.encoder.encode(query).tolist()
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, self.collection.count()),
            # Lecture chunks are only searchable through retrieve_lecture(),
            # where a course_code filter is mandatory.
            where={"document_type": {"$ne": "lecture"}},
            include=["documents", "metadatas", "distances"],
        )

        retrieved = []
        documents = (results.get("documents") or [[]])[0]
        metadatas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]

        for index, (document, metadata) in enumerate(zip(documents, metadatas)):
            metadata = metadata or {}
            retrieved.append({
                "text": document,
                "source": metadata.get("source", "unknown"),
                "metadata": metadata,
                "distance": (
                    distances[index] if index < len(distances) else None
                ),
            })

        return retrieved
