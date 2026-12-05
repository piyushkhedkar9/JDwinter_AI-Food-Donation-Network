import json
import math
import os
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple


STOPWORDS = {
    "the", "and", "for", "with", "are", "that", "this", "from", "into", "can",
    "must", "how", "what", "when", "where", "which", "who", "is", "in", "on",
    "to", "of", "a", "an", "or", "be", "by", "as", "at", "it", "should",
}


def tokenize_text(text: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def split_into_chunks(text: str, chunk_size: int = 380, overlap: int = 60) -> List[str]:
    clean = " ".join((text or "").split())
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]
    chunks: List[str] = []
    start = 0
    while start < len(clean):
        end = min(start + chunk_size, len(clean))
        chunks.append(clean[start:end].strip())
        if end == len(clean):
            break
        start = max(end - overlap, start + 1)
    return chunks


class LocalVectorDatabase:
    """Dedicated local vector storage layer with persistent JSON index and metadata filtering."""

    def __init__(self, store_path: Optional[str] = None) -> None:
        self.store_path = store_path
        self.chunks: List[Dict[str, Any]] = []
        self.idf: Dict[str, float] = {}
        self.vectors: List[Dict[str, float]] = []

    def index_documents(self, documents: List[Dict[str, Any]], persist: bool = True) -> int:
        chunk_records: List[Dict[str, Any]] = []
        for doc in documents:
            parts = split_into_chunks(doc.get("content", ""))
            for idx, part in enumerate(parts):
                chunk_records.append({
                    "chunk_id": f"{doc['id']}::c{idx}",
                    "doc_id": doc["id"],
                    "title": doc.get("title", ""),
                    "category": doc.get("category", "General"),
                    "doc_type": doc.get("doc_type", "guideline"),
                    "content": part,
                })

        self.chunks = chunk_records
        n_docs = max(len(chunk_records), 1)
        df: Counter = Counter()
        tokenized: List[List[str]] = []
        for rec in chunk_records:
            toks = tokenize_text(f"{rec['title']} {rec['category']} {rec['content']}")
            tokenized.append(toks)
            for term in set(toks):
                df[term] += 1

        self.idf = {
            term: math.log((n_docs + 1) / (freq + 1)) + 1.0
            for term, freq in df.items()
        }
        self.vectors = [self._embed(toks) for toks in tokenized]

        if persist and self.store_path:
            os.makedirs(os.path.dirname(self.store_path), exist_ok=True)
            with open(self.store_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {"chunks": self.chunks, "idf": self.idf, "vectors": self.vectors},
                    fh,
                    indent=2,
                )
        return len(self.chunks)

    def load(self) -> bool:
        if not self.store_path or not os.path.exists(self.store_path):
            return False
        try:
            with open(self.store_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            self.chunks = data.get("chunks", [])
            self.idf = data.get("idf", {})
            self.vectors = data.get("vectors", [])
            return bool(self.chunks)
        except Exception:
            return False

    def _embed(self, tokens: List[str]) -> Dict[str, float]:
        if not tokens:
            return {}
        counts = Counter(tokens)
        total = float(len(tokens))
        vec: Dict[str, float] = {}
        for term, cnt in counts.items():
            if term in self.idf:
                vec[term] = (cnt / total) * self.idf[term]
        return vec

    @staticmethod
    def _cosine(v1: Dict[str, float], v2: Dict[str, float]) -> float:
        if not v1 or not v2:
            return 0.0
        dot = sum(val * v2.get(term, 0.0) for term, val in v1.items())
        n1 = math.sqrt(sum(v * v for v in v1.values()))
        n2 = math.sqrt(sum(v * v for v in v2.values()))
        if n1 == 0.0 or n2 == 0.0:
            return 0.0
        return dot / (n1 * n2)

    def similarity_search(
        self,
        query: str,
        top_k: int = 3,
        category_filter: Optional[str] = None,
        doc_type_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        q_vec = self._embed(tokenize_text(query))
        scored: List[Tuple[float, Dict[str, Any]]] = []
        for idx, vec in enumerate(self.vectors):
            rec = self.chunks[idx]
            if category_filter and rec.get("category", "").lower() != category_filter.lower():
                continue
            if doc_type_filter and rec.get("doc_type", "").lower() != doc_type_filter.lower():
                continue
            sim = self._cosine(q_vec, vec)
            if sim > 0.0:
                scored.append((sim, rec))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "chunk_id": rec["chunk_id"],
                "doc_id": rec["doc_id"],
                "title": rec["title"],
                "category": rec["category"],
                "doc_type": rec["doc_type"],
                "content": rec["content"],
                "score": round(sim, 4),
            }
            for sim, rec in scored[:top_k]
        ]
