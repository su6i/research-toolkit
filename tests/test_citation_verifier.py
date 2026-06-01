"""Tests for CitationVerifier with mocked HTTP."""
import pytest
from unittest.mock import AsyncMock, patch


CROSSREF_RESPONSE = {
    "message": {
        "items": [{
            "title": ["Multi-Agent Reinforcement Learning for Portfolio Optimization"],
            "DOI": "10.1234/test",
            "score": 85.0,
            "author": [{"family": "Dupont", "given": "Jean"}],
            "published": {"date-parts": [[2024]]},
        }]
    }
}


@pytest.mark.asyncio
async def test_verify_citation_high_confidence():
    from src.modules.citation_manager.verifier import verify_citation_async
    # Patch where fetch_json is used in the verifier module
    with patch("src.modules.citation_manager.verifier.fetch_json",
               new=AsyncMock(return_value=CROSSREF_RESPONSE)):
        result = await verify_citation_async(
            'Dupont, J. (2024). "Multi-Agent Reinforcement Learning for Portfolio Optimization." NeurIPS.'
        )
    assert result["valid"] is True
    assert result["confidence"] >= 0.7
    assert result["doi"] == "10.1234/test"


@pytest.mark.asyncio
async def test_verify_citation_empty_returns_invalid():
    from src.modules.citation_manager.verifier import verify_citation_async
    result = await verify_citation_async("abc")
    assert result["valid"] is False


def test_extract_quoted_title():
    from src.modules.citation_manager.verifier import _extract_title_candidate
    citation = 'Smith, J. (2023). "Attention Is All You Need." NeurIPS.'
    assert _extract_title_candidate(citation) == "Attention Is All You Need"


def test_title_similarity_exact():
    from src.modules.citation_manager.verifier import _title_similarity
    assert _title_similarity("deep learning", "deep learning") == 1.0


def test_title_similarity_partial():
    from src.modules.citation_manager.verifier import _title_similarity
    score = _title_similarity("deep reinforcement learning", "reinforcement learning agents")
    assert 0.3 < score < 1.0


def test_title_similarity_disjoint():
    from src.modules.citation_manager.verifier import _title_similarity
    assert _title_similarity("apple orange", "bicycle umbrella") == 0.0
