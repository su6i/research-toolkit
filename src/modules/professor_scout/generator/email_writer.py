"""
Email writer — generates a targeted cold email to a PhD supervisor using:
  - professor data (name, gender, institution, research areas)
  - overlap analysis (papers_to_cite, overlap_summary, recommended_angle)
  - candidate profile

Rules enforced (from professor-research-protocol.md):
  - Correct salutation: Monsieur/Madame + NOM DE FAMILLE
  - Exactly 3 paragraphs: hook | overlap+projects | closing+attachments
  - No "Objet:" in body
  - Email signature: sushiant60@gmail.com, Master Informatique
  - At least 1 specific paper cited with title + venue + year
  - Cold email: CV + relevés only (no proposal unless advertised position)
"""
import asyncio
from typing import Dict

from src.core.ai_handler import AIHandler


SYSTEM_PROMPT = """You are an expert at writing cold emails to PhD supervisors.
Write in formal academic French (or English if specified). Output ONLY the email body text.
No subject line. No JSON. No markdown headers. Just the email body starting with the salutation."""

EMAIL_PROMPT_FR = """## Contexte

Candidat : Amir SHIRALI POUR
Diplôme : Master Informatique — Université de Montpellier (2024–2025)
Email signature : sushiant60@gmail.com | linkedin.com/in/su6i | Grenoble, mobile en France

Superviseur cible :
- Nom : {professor_name}
- Salutation : {salutation}
- Institution : {institution}
- Programme / contexte : {context}

## Travaux du superviseur à citer (OBLIGATOIRE — cite au moins 1 avec titre exact + venue + année) :
{papers_to_cite}

## Résumé du chevauchement thématique :
{overlap_summary}

## Angle recommandé :
{recommended_angle}

## Profil du candidat (points clés à valoriser) :
{candidate_highlights}

## Règles STRICTES :
1. Commence directement par "{salutation}," — jamais par "Objet:"
2. Exactement 3 paragraphes :
   - P1 : accroche (programme/labo + thème en 1-2 phrases)
   - P2 : connexion théorique (citer ≥1 paper précis avec titre+venue+année) + réalisations concrètes du candidat
   - P3 : conclusion (financement CIFRE/ANR, pièces jointes : CV + relevés)
3. Signature : "Amir SHIRALI POUR\\nMaster Informatique — Université de Montpellier\\nsushiant60@gmail.com | linkedin.com/in/su6i\\nGrenoble, mobile en France"
4. Longueur totale : 200-280 mots
5. Ne répète JAMAIS le sujet dans le corps
6. Pièces jointes mentionnées : CV + relevés de notes uniquement (pas de proposal)

Écris maintenant l'email complet."""

EMAIL_PROMPT_EN = """## Context

Candidate: Amir SHIRALI POUR
Degree: Master's in Computer Science — University of Montpellier (2024–2025)
Email signature: sushiant60@gmail.com | linkedin.com/in/su6i | Grenoble, France

Target supervisor:
- Name: {professor_name}
- Salutation: {salutation}
- Institution: {institution}
- Programme / context: {context}

## Supervisor's works to cite (MANDATORY — cite at least 1 with exact title + venue + year):
{papers_to_cite}

## Thematic overlap summary:
{overlap_summary}

## Recommended angle:
{recommended_angle}

## Candidate profile highlights:
{candidate_highlights}

## STRICT RULES:
1. Start directly with "{salutation}," — never with "Subject:"
2. Exactly 3 paragraphs:
   - P1: hook (programme/lab + thesis theme in 1-2 sentences)
   - P2: theoretical connection (cite ≥1 paper with exact title+venue+year) + candidate's concrete results
   - P3: closing (CIFRE/ANR funding, attachments: CV + transcripts)
3. Signature: "Amir SHIRALI POUR\\nMaster in Computer Science — University of Montpellier\\nsushiant60@gmail.com | linkedin.com/in/su6i\\nGrenoble, France"
4. Total length: 200-280 words
5. Never repeat the subject in the body
6. Attachments mentioned: CV + transcripts only (no proposal)

Write the complete email now."""


def _format_papers_for_prompt(papers_to_cite: list) -> str:
    lines = []
    for p in papers_to_cite:
        line = f"- \"{p['title']}\" — {p.get('venue', 'arXiv')}, {p.get('year', '')}"
        if p.get("why_relevant"):
            line += f"\n  → {p['why_relevant']}"
        lines.append(line)
    return "\n".join(lines)


def _candidate_highlights(profile: str) -> str:
    """Extract a short summary of key highlights from the full profile."""
    # Return first 800 chars — enough for the LLM to work with
    return profile[:800]


async def generate_email(
    professor_name: str,
    salutation: str,
    institution: str,
    context: str,
    papers_to_cite: list,
    overlap_summary: str,
    recommended_angle: str,
    candidate_profile: str,
    lang: str = "fr",
    ai: AIHandler = None,
) -> str:
    """
    Generates a targeted cold email body.
    Returns the email body as a plain string.
    """
    if ai is None:
        ai = AIHandler()

    template = EMAIL_PROMPT_FR if lang == "fr" else EMAIL_PROMPT_EN

    prompt = template.format(
        professor_name=professor_name,
        salutation=salutation,
        institution=institution,
        context=context,
        papers_to_cite=_format_papers_for_prompt(papers_to_cite),
        overlap_summary=overlap_summary,
        recommended_angle=recommended_angle,
        candidate_highlights=_candidate_highlights(candidate_profile),
    )

    body = await ai.generate_response(prompt, system_instruction=SYSTEM_PROMPT)
    return body.strip()


def validate_email(body: str, salutation: str) -> list[str]:
    """
    Runs the pre-send checklist from the protocol.
    Returns list of issues found (empty = all good).
    """
    issues = []

    if not body.strip().startswith(salutation):
        issues.append(f"❌ Email ne commence pas par '{salutation}'")

    if "Objet" in body[:50] or "Subject" in body[:50]:
        issues.append("❌ 'Objet:' ou 'Subject:' dans le corps")

    if "M2 Informatique" in body or "M2 en Informatique" in body:
        issues.append("❌ Utilise 'M2 Informatique' → doit être 'Master Informatique'")

    if "sushiant60@gmail.com" not in body:
        issues.append("❌ Email signature manquante ou mauvais email (doit être sushiant60@gmail.com)")

    if "emasalari@gmail.com" in body:
        issues.append("❌ emasalari@gmail.com trouvé — utiliser sushiant60@gmail.com")

    if "Madame, Monsieur" in body:
        issues.append("❌ Salutation générique 'Madame, Monsieur' — utiliser le nom précis")

    # Check at least one year cited (heuristic for specific paper citation)
    import re
    years = re.findall(r'\b(202[0-9]|201[5-9])\b', body)
    if not years:
        issues.append("⚠️  Aucune année détectée — un paper précis doit être cité avec son année")

    word_count = len(body.split())
    if word_count < 150:
        issues.append(f"⚠️  Email trop court ({word_count} mots) — viser 200-280")
    elif word_count > 350:
        issues.append(f"⚠️  Email trop long ({word_count} mots) — viser 200-280")

    return issues
