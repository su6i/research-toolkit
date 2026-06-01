"""
Email writer — generates a human-sounding cold email to a PhD supervisor.

Core principle: the email should read like a person who genuinely read a paper,
found a specific gap, and has a concrete research direction that fills it.
It should NOT read like a compressed CV or a list of achievements.

Anti-patterns (enforced in prompt):
- "I am writing to express my strong interest in..."
- Stacking statistics: "processed 18,000+ records achieving 500% speed"
- "Your work inspired me" (generic)
- Mentioning projects by name without explaining the research insight
- More than 1-2 concrete numbers (one is enough to establish credibility)

Structure (3 short paragraphs, 200-260 words total):
  P1: Open with the gap, not with yourself
  P2: Connect your direction to the gap — one concrete example from your work
  P3: Practical closing (funding, attachments)
"""
import os
import asyncio
from typing import Dict, List

from src.core.ai_handler import AIHandler


def _candidate_info() -> Dict[str, str]:
    """Load candidate identity from env vars with empty fallbacks."""
    return {
        "name":       os.getenv("CANDIDATE_NAME", ""),
        "email":      os.getenv("CANDIDATE_EMAIL", ""),
        "linkedin":   os.getenv("CANDIDATE_LINKEDIN", ""),
        "degree":     os.getenv("CANDIDATE_DEGREE", ""),
        "university": os.getenv("CANDIDATE_UNIVERSITY", ""),
        "location":   os.getenv("CANDIDATE_LOCATION", ""),
    }


def _signature_fr(c: Dict[str, str]) -> str:
    lines = [c["name"]]
    if c["degree"] and c["university"]:
        lines.append(f"{c['degree']} — {c['university']}")
    parts = [p for p in [c["email"], c["linkedin"], c["location"]] if p]
    if parts:
        lines.append(" | ".join(parts))
    return "\\n".join(lines)


def _signature_en(c: Dict[str, str]) -> str:
    return _signature_fr(c)


SYSTEM_PROMPT_FR = """Tu es un expert en rédaction de cold emails pour candidatures PhD.
Tu écris en français académique formel mais naturel — comme un chercheur, pas un robot.
Le résultat doit sonner comme une vraie personne qui a lu un vrai papier.
Réponds UNIQUEMENT avec le corps de l'email. Pas de JSON. Pas de balises markdown."""

SYSTEM_PROMPT_EN = """You are an expert at writing cold PhD application emails.
You write in formal but natural academic English — like a researcher, not a chatbot.
The result must sound like a real person who read a real paper and has a genuine question.
Output ONLY the email body. No JSON. No markdown headers."""

EMAIL_PROMPT_FR = """## Données

Candidat : {candidate_name} — {candidate_degree}, {candidate_university}
{candidate_contact}

Superviseur : {salutation} — {institution}

## Le gap identifié dans les travaux du superviseur
{research_gap}

## L'angle d'accroche (commence avec cette idée, reformule naturellement) :
{email_angle}

## Papers à citer (obligatoire — titre exact + venue + année) :
{papers_block}

## Histoire vraie du candidat (à utiliser pour rendre l'email humain) :
{candidate_story}

## Règles STRICTES :
1. Commence directement par "{salutation}," — JAMAIS par "Je me permets de vous écrire"
2. P1 : ouvre avec le gap ou la question de recherche — pas avec "je candidate"
3. P2 : connecte la direction du candidat au gap — UN seul exemple concret, pas de liste
4. P3 : clôture pratique — financement, pièces jointes (CV + relevés)
5. 200-260 mots maximum
6. Signature : "{signature}"
7. INTERDIT : "je me permets", "je suis passionné", "vos travaux m'ont inspiré", listes de chiffres
8. Citer AU MOINS un paper avec titre exact entre guillemets + venue + année

Écris l'email maintenant."""

EMAIL_PROMPT_EN = """## Data

Candidate: {candidate_name} — {candidate_degree}, {candidate_university}
{candidate_contact}

Supervisor: {salutation} — {institution}

## The gap identified in the supervisor's work:
{research_gap}

## Opening angle (start with this idea, rephrase naturally):
{email_angle}

## Papers to cite (mandatory — exact title + venue + year):
{papers_block}

## Candidate's genuine story (use this to make the email sound human):
{candidate_story}

## STRICT RULES:
1. Start directly with "{salutation}," — NEVER with "I am writing to express my interest"
2. P1: open with the research gap or question — not with "I am applying"
3. P2: connect candidate's direction to the gap — ONE concrete example, no lists
4. P3: practical closing — funding, attachments (CV + transcripts)
5. 200-260 words maximum
6. Signature: "{signature}"
7. FORBIDDEN: "I am passionate about", "your work inspired me", stacking statistics,
   listing project names without explaining the research insight
8. Cite AT LEAST one paper with exact title in quotes + venue + year

Write the email now."""


def _format_papers(papers: List[Dict]) -> str:
    lines = []
    for p in papers:
        line = f'"{p["title"]}" — {p.get("venue", "arXiv")}, {p.get("year", "")}'
        if p.get("open_question"):
            line += f'\n  Gap: {p["open_question"]}'
        lines.append(line)
    return "\n".join(lines)


async def generate_email(
    professor_name: str,
    salutation: str,
    institution: str,
    context: str,
    papers_to_cite: List[Dict],
    research_gap: str,
    email_angle: str,
    candidate_profile: str,
    candidate_story: str = "",
    lang: str = "fr",
    ai: AIHandler = None,
) -> str:
    if ai is None:
        ai = AIHandler()

    c = _candidate_info()
    story = candidate_story or candidate_profile[:600]

    contact_parts = [p for p in [c["email"], c["linkedin"], c["location"]] if p]
    contact_line = " | ".join(contact_parts) if contact_parts else ""

    template = EMAIL_PROMPT_FR if lang == "fr" else EMAIL_PROMPT_EN
    system   = SYSTEM_PROMPT_FR if lang == "fr" else SYSTEM_PROMPT_EN
    sig      = _signature_fr(c) if lang == "fr" else _signature_en(c)

    prompt = template.format(
        salutation=salutation,
        institution=institution,
        research_gap=research_gap,
        email_angle=email_angle,
        papers_block=_format_papers(papers_to_cite),
        candidate_story=story,
        candidate_name=c["name"] or "Candidate",
        candidate_degree=c["degree"] or "",
        candidate_university=c["university"] or "",
        candidate_contact=contact_line,
        signature=sig,
    )

    body = await ai.generate_response(prompt, system_instruction=system)
    return body.strip()


def build_subject(professor_name: str, context: str, lang: str) -> str:
    c = _candidate_info()
    name = c["name"] or "Candidate"
    if lang == "fr":
        return f"Candidature thèse PhD — {context or 'IA & Finance'} — {name}"
    return f"PhD application — {context or 'AI & Finance'} — {name}"


def validate_email(body: str, salutation: str) -> List[str]:
    c = _candidate_info()
    issues = []

    if not body.strip().startswith(salutation):
        issues.append(f"❌ Ne commence pas par '{salutation}'")

    forbidden_generic = [
        ("je me permets",               "opening trop formel/robotique"),
        ("I am writing to express",      "opening robotique"),
        ("vos travaux m'ont inspiré",    "générique"),
        ("your work inspired me",        "générique"),
        ("je suis passionné",            "générique"),
        ("I am passionate",              "générique"),
        ("M2 Informatique",              "utiliser 'Master Informatique'"),
        ("Madame, Monsieur",             "salutation générique"),
    ]
    for phrase, reason in forbidden_generic:
        if phrase.lower() in body.lower():
            issues.append(f"❌ '{phrase}' trouvé — {reason}")

    if c["email"] and c["email"] not in body:
        issues.append(f"❌ Signature email manquante ({c['email']})")

    import re
    years = re.findall(r'\b(202[0-9]|201[5-9])\b', body)
    if not years:
        issues.append("⚠️  Aucun paper cité avec année")

    words = len(body.split())
    if words < 150:
        issues.append(f"⚠️  Trop court ({words} mots)")
    elif words > 320:
        issues.append(f"⚠️  Trop long ({words} mots) — viser 200-260")

    return issues
