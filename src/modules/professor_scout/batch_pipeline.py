"""
Batch Pipeline — runs ResearchPipeline on multiple professors from a YAML file.

YAML format:
  candidate_profile: "AI/ML researcher with background in ..."
  candidate_story: "..."           # optional personal narrative
  lang: fr                         # default: fr
  since_year: 2021
  concurrency: 3                   # max parallel runs
  professors:
    - name: "David Silver"
      institution: "DeepMind / UCL"
      email: ""
      gender: M                    # M or F
      context: ""                  # e.g. "ANR project", "ERC grant"

Output:
  - batch_results_YYYYMMDD.md      comparison table in CWD
  - output/email_draft_Name.txt    individual email per professor
"""
import asyncio
import json
import os
from datetime import date
from typing import Any, Dict, List, Optional

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore

from src.modules.professor_scout.research_pipeline import ResearchPipeline
from src.core.logger import get_logger

_log = get_logger("batch_pipeline")


def load_batch_yaml(path: str) -> Dict[str, Any]:
    if yaml is None:
        raise ImportError("PyYAML is required. Run: uv add pyyaml")
    with open(os.path.expanduser(path), encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


class BatchPipeline:
    def __init__(self, concurrency: int = 3):
        self.concurrency = concurrency
        self._sem = asyncio.Semaphore(concurrency)

    async def run(
        self,
        professors: List[Dict[str, Any]],
        candidate_profile: str = "",
        candidate_story: str = "",
        lang: str = "fr",
        since_year: int = 2021,
        output_dir: str = "output",
    ) -> List[Dict]:
        """
        Run research pipeline on all professors concurrently.
        Returns list of result dicts (one per professor).
        """
        os.makedirs(output_dir, exist_ok=True)
        pipeline = ResearchPipeline()

        async def _run_one(prof: Dict) -> Dict:
            name = prof.get("name", "Unknown")
            async with self._sem:
                print(f"\n{'─'*50}")
                print(f"[batch] → {name}")
                try:
                    res = await pipeline.run(
                        professor_name=name,
                        institution=prof.get("institution", ""),
                        email=prof.get("email", ""),
                        gender=prof.get("gender", "M"),
                        context=prof.get("context", ""),
                        candidate_profile=candidate_profile,
                        candidate_story=candidate_story,
                        lang=lang,
                        since_year=since_year,
                    )
                    res["_name"] = name
                    res["_institution"] = prof.get("institution", "")
                    _save_email_draft(res, output_dir)
                    return res
                except Exception as e:
                    _log.error("batch: %s failed: %s", name, e)
                    return {"_name": name, "error": str(e), "email_body": ""}

        tasks = [_run_one(p) for p in professors]
        results = await asyncio.gather(*tasks)
        return list(results)


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _save_email_draft(result: Dict, output_dir: str):
    body = result.get("email_body", "")
    name = result.get("_name", "unknown").replace(" ", "_")
    if not body:
        return
    path = os.path.join(output_dir, f"email_draft_{name}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"Subject: {result.get('email_subject', '')}\n\n")
        f.write(body)
    print(f"   💾 Draft saved: {path}")


def write_comparison_table(results: List[Dict], output_path: str):
    """
    Write a Markdown comparison table of all batch results.
    """
    today = date.today().isoformat()
    lines = [
        f"# Batch Research Results — {today}",
        "",
        "| # | Professor | Institution | Papers | Overlap | Angle | Draft |",
        "|---|-----------|-------------|--------|---------|-------|-------|",
    ]

    for i, res in enumerate(results, 1):
        name = res.get("_name", "?")
        inst = res.get("_institution", "")
        error = res.get("error")

        if error:
            lines.append(f"| {i} | {name} | {inst} | — | ❌ {error[:40]} | — | — |")
            continue

        papers_count = len(res.get("papers", []))
        sup = res.get("supervisor", {})
        cited = res.get("papers_cited", [])
        overlap = sup.get("overlap_summary", "")[:60].replace("|", "/")
        angle = sup.get("recommended_angle", "")[:50].replace("|", "/")
        draft_file = f"email_draft_{name.replace(' ', '_')}.txt"
        cited_n = len(cited)

        lines.append(
            f"| {i} | **{name}** | {inst} | {papers_count} found, {cited_n} cited "
            f"| {overlap} | {angle} | `{draft_file}` |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## Individual Summaries",
        "",
    ])

    for i, res in enumerate(results, 1):
        name = res.get("_name", "?")
        inst = res.get("_institution", "")
        lines.append(f"### {i}. {name}")
        if res.get("error"):
            lines.append(f"❌ Error: {res['error']}")
            lines.append("")
            continue

        sup = res.get("supervisor", {})
        cited = res.get("papers_cited", [])
        issues = res.get("validation", [])

        lines.append(f"**Institution:** {inst}  ")
        lines.append(f"**Salutation:** {sup.get('salutation', '')}  ")
        lines.append(f"**Research areas:** {', '.join(sup.get('research_areas', []))}  ")
        overlap = sup.get("overlap_summary", "")
        if overlap:
            lines.append(f"**Overlap:** {overlap}  ")
        angle = sup.get("recommended_angle", "")
        if angle:
            lines.append(f"**Angle:** {angle}  ")

        if cited:
            lines.append("")
            lines.append("**Papers to cite:**")
            for p in cited:
                lines.append(f"- {p.get('title', '')} ({p.get('year', '?')})")

        if issues:
            lines.append("")
            lines.append("**⚠️ Validation issues:**")
            for iss in issues:
                lines.append(f"- {iss}")

        lines.append("")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"\n📊 Comparison table saved: {output_path}")
