"""Lightweight retrieval over a project's uploaded files.

This is a deliberately simple BM25-style keyword ranker, not a vector index. It
has no external dependencies, is deterministic and is easy to test. The
production path is a proper index (PostgreSQL tsvector or pgvector embeddings);
this keeps the feature working without that infrastructure.
"""

from __future__ import annotations

import math
import re
import uuid
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.project import ProjectFile
from app.services.context import truncate_text
from app.services.files import language_for

_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")
_STOPWORDS = frozenset(
    """the and for with that this from have has are was were will would can could
    should not but you your our their its it's a an of to in on at by is be as or
    if then than so we they i he she them do does did doing been being""".split()
)


def tokenize(text: str) -> list[str]:
    """Lower-cased word tokens, split on snake_case and camelCase boundaries."""
    tokens: list[str] = []
    for match in _WORD_RE.finditer(text):
        word = match.group(0)
        # Split identifiers so `get_user_by_id` matches a query for "user".
        for part in re.split(r"_|(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", word):
            lowered = part.lower()
            if len(lowered) > 2 and lowered not in _STOPWORDS:
                tokens.append(lowered)
    return tokens


@dataclass(slots=True)
class RetrievedFile:
    path: str
    language: str
    content: str
    score: float


def rank_files(query: str, documents: list[tuple[str, str, str]]) -> list[RetrievedFile]:
    """Rank (path, language, text) documents against a query.

    BM25 with the standard k1/b parameters. Returns only documents that share at
    least one term with the query.
    """
    query_terms = set(tokenize(query))
    if not query_terms or not documents:
        return []

    tokenized = [tokenize(text) for _, _, text in documents]
    doc_count = len(tokenized)
    avg_length = sum(len(tokens) for tokens in tokenized) / doc_count or 1.0

    # Document frequency for each query term.
    doc_freq: Counter[str] = Counter()
    for tokens in tokenized:
        for term in query_terms & set(tokens):
            doc_freq[term] += 1

    k1, b = 1.5, 0.75
    results: list[RetrievedFile] = []
    for (path, language, text), tokens in zip(documents, tokenized, strict=True):
        counts = Counter(tokens)
        length = len(tokens) or 1
        score = 0.0
        for term in query_terms:
            frequency = counts.get(term, 0)
            if not frequency:
                continue
            idf = math.log(1 + (doc_count - doc_freq[term] + 0.5) / (doc_freq[term] + 0.5))
            denominator = frequency + k1 * (1 - b + b * length / avg_length)
            score += idf * (frequency * (k1 + 1)) / denominator
        if score > 0:
            results.append(
                RetrievedFile(path=path, language=language, content=text, score=score)
            )

    results.sort(key=lambda item: item.score, reverse=True)
    return results


async def retrieve_project_context(
    db: AsyncSession,
    *,
    project_id: uuid.UUID,
    query: str,
    max_files: int = 5,
) -> list[dict[str, str]]:
    """Select the most relevant project files for a query, within a token budget."""
    settings = get_settings()
    stmt = (
        select(ProjectFile)
        .where(ProjectFile.project_id == project_id)
        .order_by(ProjectFile.created_at.desc())
        .limit(settings.MAX_INDEXED_FILES)
    )
    files = (await db.execute(stmt)).scalars().all()
    if not files:
        return []

    documents = [
        (
            item.relative_path or item.filename,
            language_for(item.filename),
            item.extracted_text or "",
        )
        for item in files
    ]

    ranked = rank_files(query, documents)[:max_files]

    budget = settings.MAX_CONTEXT_TOKENS
    selected: list[dict[str, str]] = []
    used = 0
    for item in ranked:
        content, _ = truncate_text(item.content, max_tokens=max(500, budget // max_files))
        cost = max(1, len(content) // 4)
        if used + cost > budget and selected:
            break
        selected.append(
            {"path": item.path, "language": item.language, "content": content}
        )
        used += cost
    return selected
