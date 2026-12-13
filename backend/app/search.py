import hashlib
import re
import unicodedata
from typing import Any

import numpy as np

from .schemas import InvoiceSummary, SearchHit

DIM = 384
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u3040-\u30ff\u4e00-\u9fff]+", re.I)


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower()


def _features(text: str) -> list[str]:
    norm = _normalize(text)
    tokens = _TOKEN_RE.findall(norm)
    feats = list(tokens)
    for tok in tokens:
        if len(tok) >= 2:
            for n in (2, 3):
                if len(tok) >= n:
                    feats.extend(tok[i : i + n] for i in range(len(tok) - n + 1))
    return feats


def embed_text(text: str) -> list[float]:
    vec = np.zeros(DIM, dtype=np.float32)
    for feat in _features(text):
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=4).digest()
        idx = int.from_bytes(digest[:2], "little") % DIM
        sign = 1.0 if (digest[2] & 1) else -1.0
        vec[idx] += sign
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return [round(float(x), 5) for x in vec]


def cosine(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    return max(0.0, float(np.dot(va, vb)))


def document_corpus_text(row: dict[str, Any], draft: dict[str, Any]) -> str:
    parts = [
        row.get("filename") or "",
        draft.get("supplier_name") or "",
        draft.get("customer_name") or "",
        draft.get("partner_code") or "",
        draft.get("invoice_number") or "",
        draft.get("issue_date") or "",
        str(draft.get("total_amount") or ""),
        " ".join(line.get("description") or "" for line in draft.get("lines") or []),
        (row.get("extracted_text") or "")[:8000],
    ]
    return "\n".join(p for p in parts if p)


def _extract_snippet(text: str, query: str) -> str | None:
    q = _normalize(query).strip()
    if not q or not text:
        return None
    norm = _normalize(text)
    idx = norm.find(q)
    if idx == -1:
        for tok in _TOKEN_RE.findall(q):
            idx = norm.find(tok)
            if idx != -1:
                break
    if idx == -1:
        return text[:140].replace("\n", " ").strip()
    start = max(0, idx - 45)
    end = min(len(text), idx + 110)
    return text[start:end].replace("\n", " ").strip()


def search_documents(
    rows_with_summaries: list[tuple[dict[str, Any], dict[str, Any], InvoiceSummary, list[float] | None]],
    query: str,
    mode: str = "hybrid",
    status: str | None = None,
    supplier: str | None = None,
    min_amount: int | None = None,
    max_amount: int | None = None,
    limit: int = 50,
) -> list[SearchHit]:
    q_norm = _normalize(query).strip()
    q_tokens = _TOKEN_RE.findall(q_norm)
    q_vec = embed_text(query) if q_norm else None

    hits: list[SearchHit] = []
    for row, draft, summary, vec in rows_with_summaries:
        if status and summary.status.value != status:
            continue
        if supplier and _normalize(supplier) not in _normalize(summary.supplier_name or ""):
            continue
        if min_amount is not None and (summary.total_amount is None or summary.total_amount < min_amount):
            continue
        if max_amount is not None and (summary.total_amount is None or summary.total_amount > max_amount):
            continue

        corpus = document_corpus_text(row, draft)
        if not q_norm:
            hits.append(SearchHit(invoice=summary, score=1.0, match_type="keyword", snippet=corpus[:120].replace("\n", " ")))
            continue

        c_norm = _normalize(corpus)
        exact = 1.0 if q_norm in c_norm else 0.0
        tok_score = (sum(1 for t in q_tokens if t in c_norm) / len(q_tokens)) if q_tokens else 0.0
        kw_score = max(exact, tok_score)

        doc_vec = vec or embed_text(corpus)
        sem_score = cosine(q_vec, doc_vec)

        if mode == "keyword":
            score = kw_score
            mtype = "keyword"
            if score <= 0:
                continue
        elif mode == "semantic":
            score = sem_score
            mtype = "semantic"
            if score < 0.08:
                continue
        else:
            score = round(0.55 * kw_score + 0.45 * sem_score, 4)
            mtype = "hybrid" if (kw_score > 0 and sem_score > 0.1) else ("keyword" if kw_score > 0 else "semantic")
            if score < 0.08:
                continue

        hits.append(SearchHit(invoice=summary, score=round(min(1.0, score), 4), match_type=mtype, snippet=_extract_snippet(corpus, query)))

    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:limit]
