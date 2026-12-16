"""Keyword retrieval over project files."""

from __future__ import annotations

from app.services.repo_index import rank_files, tokenize


def test_tokenize_splits_identifiers():
    tokens = tokenize("get_user_by_id and parseHTTPResponse")
    assert "user" in tokens
    assert "parse" in tokens
    assert "response" in tokens


def test_tokenize_drops_stopwords_and_short_tokens():
    tokens = tokenize("the a is of to an")
    assert tokens == []


def test_ranking_prefers_the_relevant_file():
    documents = [
        ("auth.py", "python", "def login(user, password): return create_token(user)"),
        ("styles.css", "css", "body { color: red } .login { margin: 0 }"),
        ("db.py", "python", "def connect(): return engine"),
    ]
    ranked = rank_files("how does login and token creation work", documents)
    assert ranked
    assert ranked[0].path == "auth.py"


def test_unrelated_query_returns_nothing():
    documents = [("a.py", "python", "print('hello world')")]
    assert rank_files("kubernetes ingress tls", documents) == []


def test_empty_query_returns_nothing():
    assert rank_files("", [("a.py", "python", "code")]) == []


def test_ranking_is_deterministic():
    documents = [
        ("a.py", "python", "alpha beta gamma"),
        ("b.py", "python", "beta gamma delta"),
    ]
    first = [item.path for item in rank_files("beta gamma", documents)]
    second = [item.path for item in rank_files("beta gamma", documents)]
    assert first == second
