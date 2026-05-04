from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


_TOKEN_SPLIT_RE = re.compile(r"[^\w\u4e00-\u9fff]+")
_CHINESE_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")


def _normalize_text(text: str) -> str:
    return _TOKEN_SPLIT_RE.sub(" ", str(text).strip().lower()).strip()


def _tokenize(text: str) -> List[str]:
    normalized = _normalize_text(text)
    if not normalized:
        return []
    parts = [p for p in normalized.split(" ") if p]
    tokens: List[str] = []
    for part in parts:
        tokens.append(part)
        if _CHINESE_CHAR_RE.search(part) and len(part) > 1:
            # Add 2-gram fragments for basic Chinese fuzzy matching.
            tokens.extend(part[i : i + 2] for i in range(len(part) - 1))
    return tokens


@dataclass
class RagHit:
    id: str
    title: str
    type: str
    category: str
    score: float
    reason: str
    description: str
    portion_hint: str
    nutrition_hint: str
    notes: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "type": self.type,
            "category": self.category,
            "score": self.score,
            "reason": self.reason,
            "description": self.description,
            "portion_hint": self.portion_hint,
            "nutrition_hint": self.nutrition_hint,
            "notes": self.notes,
        }


class FoodRAG:
    def __init__(self, kb_path: Optional[str] = None) -> None:
        if kb_path is None:
            kb_path = str(Path(__file__).resolve().parent / "food_rag_kb_50.jsonl")
        self.kb_path = Path(kb_path)
        if not self.kb_path.exists():
            raise FileNotFoundError(f"food rag kb not found: {self.kb_path}")
        self.docs = self._load_docs()
        self._idf = self._build_idf()

    def _load_docs(self) -> List[Dict[str, Any]]:
        docs: List[Dict[str, Any]] = []
        for line in self.kb_path.read_text(encoding="utf-8").splitlines():
            raw = line.strip()
            if not raw:
                continue
            try:
                item = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(item, dict):
                continue
            item["_title_norm"] = _normalize_text(item.get("title", ""))
            item["_aliases_norm"] = [_normalize_text(x) for x in item.get("aliases", [])]
            item["_retrieval_norm"] = _normalize_text(item.get("retrieval_text", ""))
            item["_retrieval_tokens"] = _tokenize(item.get("retrieval_text", ""))
            docs.append(item)
        return docs

    def _build_idf(self) -> Dict[str, float]:
        df: Dict[str, int] = {}
        total_docs = max(len(self.docs), 1)
        for doc in self.docs:
            seen = set(doc.get("_retrieval_tokens", []))
            for token in seen:
                df[token] = df.get(token, 0) + 1
        idf: Dict[str, float] = {}
        for token, freq in df.items():
            idf[token] = math.log((1 + total_docs) / (1 + freq)) + 1.0
        return idf

    def _field_contains(self, candidates: Iterable[str], query_norm: str) -> bool:
        if not query_norm:
            return False
        for text in candidates:
            if query_norm and query_norm in text:
                return True
        return False

    def _score_doc(self, query: str, doc: Dict[str, Any]) -> tuple[float, List[str]]:
        query_norm = _normalize_text(query)
        query_tokens = _tokenize(query)
        score = 0.0
        reasons: List[str] = []

        title_norm = str(doc.get("_title_norm", ""))
        alias_norm = [str(x) for x in doc.get("_aliases_norm", [])]
        retrieval_norm = str(doc.get("_retrieval_norm", ""))
        retrieval_tokens = list(doc.get("_retrieval_tokens", []))
        retrieval_tf: Dict[str, int] = {}
        for token in retrieval_tokens:
            retrieval_tf[token] = retrieval_tf.get(token, 0) + 1

        if query_norm and (query_norm == title_norm):
            score += 5.0
            reasons.append("title exact")
        elif query_norm and query_norm in title_norm:
            score += 3.5
            reasons.append("title contains")

        if self._field_contains(alias_norm, query_norm):
            score += 3.0
            reasons.append("alias matched")

        for token in query_tokens:
            tf = retrieval_tf.get(token, 0)
            if tf <= 0:
                continue
            score += min(tf, 3) * self._idf.get(token, 1.0)

        if query_norm and query_norm in retrieval_norm:
            score += 1.2
            reasons.append("retrieval text phrase")

        return score, reasons

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        type_filter: Optional[List[str]] = None,
        category_filter: Optional[List[str]] = None,
    ) -> List[RagHit]:
        type_set = {x.strip() for x in (type_filter or []) if x.strip()}
        category_set = {x.strip() for x in (category_filter or []) if x.strip()}
        ranked: List[RagHit] = []
        for doc in self.docs:
            doc_type = str(doc.get("type", ""))
            doc_category = str(doc.get("category", ""))
            if type_set and doc_type not in type_set:
                continue
            if category_set and doc_category not in category_set:
                continue
            score, reasons = self._score_doc(query=query, doc=doc)
            if score <= 0:
                continue
            ranked.append(
                RagHit(
                    id=str(doc.get("id", "")),
                    title=str(doc.get("title", "")),
                    type=doc_type,
                    category=doc_category,
                    score=round(score, 4),
                    reason=", ".join(reasons) if reasons else "token matched",
                    description=str(doc.get("description", "")),
                    portion_hint=str(doc.get("portion_hint", "")),
                    nutrition_hint=str(doc.get("nutrition_hint", "")),
                    notes=str(doc.get("notes", "")),
                )
            )
        ranked.sort(key=lambda x: x.score, reverse=True)
        return ranked[: max(top_k, 1)]
