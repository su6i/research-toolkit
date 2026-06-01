"""Tests for the discover pipeline: merge, filter, rank."""
import pytest
from src.modules.professor_scout.discovery.profile_builder import (
    merge_author_maps, filter_authors
)


def _make_author(name, titles, source="arxiv", affil="", abstracts=None):
    return {
        "name": name,
        "papers_count": len(titles),
        "affiliation": affil,
        "paper_titles": titles,
        "paper_abstracts": abstracts or [""] * len(titles),
        "years": [2023] * len(titles),
        "source": source,
    }


def test_merge_sums_paper_counts():
    arxiv = {"jean dupont": _make_author("Jean Dupont", ["Paper A", "Paper B", "Paper C"], "arxiv")}
    dblp  = {"jean dupont": _make_author("Jean Dupont", ["Paper D", "Paper E"], "dblp")}
    merged = merge_author_maps(arxiv, dblp)
    assert merged["jean dupont"]["papers_count"] == 5


def test_merge_deduplicates_paper_titles():
    arxiv = {"jean dupont": _make_author("Jean Dupont", ["Paper A", "Paper B"], "arxiv")}
    dblp  = {"jean dupont": _make_author("Jean Dupont", ["Paper B", "Paper C"], "dblp")}
    merged = merge_author_maps(arxiv, dblp)
    assert merged["jean dupont"]["papers_count"] == 3
    assert set(merged["jean dupont"]["paper_titles"]) == {"Paper A", "Paper B", "Paper C"}


def test_merge_keeps_best_affiliation():
    arxiv = {"jean dupont": _make_author("Jean Dupont", ["A"], "arxiv", affil="INRIA")}
    dblp  = {"jean dupont": _make_author("Jean Dupont", ["B"], "dblp",  affil="")}
    merged = merge_author_maps(arxiv, dblp)
    assert merged["jean dupont"]["affiliation"] == "INRIA"


def test_merge_combines_sources():
    arxiv = {"jean dupont": _make_author("Jean Dupont", ["A"], "arxiv")}
    dblp  = {"jean dupont": _make_author("Jean Dupont", ["B"], "dblp")}
    merged = merge_author_maps(arxiv, dblp)
    assert set(merged["jean dupont"]["sources"]) == {"arxiv", "dblp"}


def test_filter_by_min_papers():
    merged = {
        "a": {**_make_author("A", ["x","y","z"], "arxiv"), "sources": ["arxiv"]},
        "b": {**_make_author("B", ["x"],          "dblp"), "sources": ["dblp"]},
        "c": {**_make_author("C", ["x","y","z","w","v"], "arxiv"), "sources": ["arxiv", "dblp"]},
    }
    candidates = filter_authors(merged, min_papers=2, top_n=10)
    names = [c["name"] for c in candidates]
    assert "A" in names and "C" in names
    assert "B" not in names


def test_filter_returns_sorted_by_count():
    merged = {
        "a": {**_make_author("A", ["x","y"],       "arxiv"), "sources": ["arxiv"]},
        "b": {**_make_author("B", ["x","y","z","w","v"], "dblp"), "sources": ["dblp"]},
        "c": {**_make_author("C", ["x","y","z"],   "arxiv"), "sources": ["arxiv"]},
    }
    candidates = filter_authors(merged, min_papers=1, top_n=10)
    assert candidates[0]["name"] == "B"
    assert candidates[1]["name"] == "C"
    assert candidates[2]["name"] == "A"


def test_filter_respects_top_n():
    merged = {str(i): {**_make_author(f"Author{i}", [f"p{j}" for j in range(i+2)]), "sources": ["arxiv"]} for i in range(20)}
    candidates = filter_authors(merged, min_papers=1, top_n=5)
    assert len(candidates) == 5


def test_merge_preserves_abstracts():
    """Abstracts from ArXiv should survive merge and deduplication."""
    arxiv = {"jean dupont": _make_author(
        "Jean Dupont", ["Paper A", "Paper B"], "arxiv",
        abstracts=["Abstract of A", "Abstract of B"]
    )}
    dblp = {"jean dupont": _make_author(
        "Jean Dupont", ["Paper C"], "dblp", abstracts=[""]
    )}
    merged = merge_author_maps(arxiv, dblp)
    entry = merged["jean dupont"]
    assert "Abstract of A" in entry["paper_abstracts"]
    assert len(entry["paper_abstracts"]) == len(entry["paper_titles"])
