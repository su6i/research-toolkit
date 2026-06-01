"""Tests for email validation logic."""
import pytest
from unittest.mock import patch
import os


def _with_candidate_env(name="Test User", email="test@example.com"):
    return patch.dict(os.environ, {
        "CANDIDATE_NAME": name,
        "CANDIDATE_EMAIL": email,
        "CANDIDATE_DEGREE": "Master CS",
        "CANDIDATE_UNIVERSITY": "Test University",
        "CANDIDATE_LOCATION": "Paris",
    })


def test_validate_email_passes_clean():
    from src.modules.professor_scout.generator.email_writer import validate_email
    body = (
        "Monsieur Dupont,\n\n"
        'Your paper "MARL for Execution" (NeurIPS, 2023) identifies a gap in multi-agent coordination '
        "under market impact that directly connects to my research direction on sequential decision-making "
        "in financial markets. Specifically, the paper does not address the regime-switching dynamics "
        "that occur during market stress events, which is precisely where my proposed thesis contribution lies.\n\n"
        "During my master's internship, I implemented a MARL framework for intraday execution and observed "
        "that standard algorithms degraded significantly under high-volatility regimes. My proposed direction "
        "extends your liquidation model by incorporating a regime-detection layer trained on order book "
        "microstructure features, enabling the agents to adapt their coordination strategy dynamically. "
        "This builds directly on the gap your 2023 results identified in the conclusion section.\n\n"
        "I would be glad to discuss this direction further. I am attaching my CV and transcripts. "
        "Funding: I am applying to the ANR doctoral programme.\n\n"
        "Test User\nMaster CS — Test University\ntest@example.com | Paris"
    )
    with _with_candidate_env():
        issues = validate_email(body, "Monsieur Dupont")
    assert issues == []


def test_validate_email_catches_wrong_salutation():
    from src.modules.professor_scout.generator.email_writer import validate_email
    body = "Monsieur Martin,\n\nSome content 2023.\n\nTest User\ntest@example.com"
    with _with_candidate_env():
        issues = validate_email(body, "Monsieur Dupont")
    assert any("salutation" in i.lower() or "commence" in i.lower() for i in issues)


def test_validate_email_catches_forbidden_phrases():
    from src.modules.professor_scout.generator.email_writer import validate_email
    body = (
        "Monsieur Dupont,\n\n"
        "Je me permets de vous écrire car je suis passionné par vos travaux.\n"
        "Content with year 2023.\n\nTest User\ntest@example.com"
    )
    with _with_candidate_env():
        issues = validate_email(body, "Monsieur Dupont")
    phrases_caught = [i for i in issues if "permets" in i or "passionné" in i]
    assert len(phrases_caught) >= 2


def test_validate_email_catches_missing_year():
    from src.modules.professor_scout.generator.email_writer import validate_email
    body = "Monsieur Dupont,\n\nSome content without any year.\n\nTest User\ntest@example.com"
    with _with_candidate_env():
        issues = validate_email(body, "Monsieur Dupont")
    assert any("year" in i.lower() or "année" in i.lower() or "cité" in i.lower() for i in issues)


def test_validate_email_catches_missing_signature_email():
    from src.modules.professor_scout.generator.email_writer import validate_email
    body = "Monsieur Dupont,\n\nContent 2023.\n\nTest User\nwrong@email.com"
    with _with_candidate_env():
        issues = validate_email(body, "Monsieur Dupont")
    assert any("test@example.com" in i for i in issues)


def test_validate_email_catches_too_short():
    from src.modules.professor_scout.generator.email_writer import validate_email
    body = "Monsieur Dupont,\nShort. 2023.\nTest User\ntest@example.com"
    with _with_candidate_env():
        issues = validate_email(body, "Monsieur Dupont")
    assert any("court" in i.lower() or "short" in i.lower() or "mots" in i.lower() for i in issues)


def test_candidate_info_reads_env():
    from src.modules.professor_scout.generator.email_writer import _candidate_info
    with _with_candidate_env("Alice Doe", "alice@test.com"):
        info = _candidate_info()
    assert info["name"] == "Alice Doe"
    assert info["email"] == "alice@test.com"
