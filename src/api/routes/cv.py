import io
import re
import pdfplumber
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse

router = APIRouter()

# Sections to keep for research profile matching
_KEEP_SECTIONS = re.compile(
    r"(research interest|education|publication|skill|experience|project|thesis|dissertation|award|language)",
    re.IGNORECASE,
)

# PII patterns to remove
_PII = [
    re.compile(r"\+?\d[\d\s\-\(\)]{7,}\d"),          # phone numbers
    re.compile(r"[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}"),     # emails
    re.compile(r"\(cid:\d+\)"),                        # PDF encoding artifacts
    re.compile(r"https?://\S+"),                       # URLs (keep section headers, drop links)
    re.compile(r"linkedin\.com\S*", re.IGNORECASE),
    re.compile(r"github\.com\S*", re.IGNORECASE),
    re.compile(r"orcid\S*", re.IGNORECASE),
]


# Section headers that are relevant for research matching
_RELEVANT_SECTIONS = re.compile(
    r"^(research interests?|interests?|skills?|technical skills?|publications?|selected publications?|projects?|research experience)",
    re.IGNORECASE | re.MULTILINE,
)

# Section headers that signal end of relevant content
_STOP_SECTIONS = re.compile(
    r"^(education|work experience|employment|references?|awards?|honors?|certificates?|languages?|hobbies)",
    re.IGNORECASE | re.MULTILINE,
)


def _strip_pii(text: str) -> str:
    for pattern in _PII:
        text = pattern.sub("", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_relevant(text: str) -> str:
    """Extract only research-relevant sections from CV text."""
    lines = text.split("\n")
    result = []
    in_relevant = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if in_relevant:
                result.append("")
            continue

        # Check if this line starts a relevant section
        if _RELEVANT_SECTIONS.match(stripped):
            in_relevant = True
            result.append(stripped)
            continue

        # Stop at education/experience sections (grades, dates not needed)
        if _STOP_SECTIONS.match(stripped) and in_relevant:
            in_relevant = False
            continue

        if in_relevant:
            # Skip lines that are mostly grades, years, or bullets with numbers
            if re.match(r"^[•\-]\s*\d{4}", stripped):  # "• 2019–2021..."
                continue
            if re.match(r"^\d{4}[–\-]", stripped):  # "2019–2021..."
                continue
            if re.search(r"\d+\.\d+/20", stripped):  # grades like "16.33/20"
                continue
            if re.match(r"^\d{4}[–\-]\d{4}", stripped):  # "2019–2021"
                continue
            if re.match(r"^\(\d+\s*(pages?|stocks?|records?)\)", stripped):
                continue
            result.append(stripped)

    relevant = "\n".join(result).strip()

    # Fallback: if no sections found, use first 600 chars (usually the summary)
    if not relevant:
        relevant = text[:600]

    return _strip_pii(relevant)


@router.post("/api/cv/extract")
async def extract_cv(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported")

    content = await file.read()
    text_parts = []

    with pdfplumber.open(io.BytesIO(content)) as pdf:
        for page in pdf.pages:
            t = page.extract_text()
            if t:
                text_parts.append(t)

    raw = "\n".join(text_parts).strip()
    if not raw:
        raise HTTPException(422, "Could not extract text from PDF")

    profile_text = _extract_relevant(raw)
    return JSONResponse({"text": profile_text[:1500]})
