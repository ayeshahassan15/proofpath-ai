"""Agent 1 — Profile Intelligence: extracts a structured profile from resume text with source references.

Inputs: numbered resume lines (no email/phone are needed for extraction; they are masked before sending).
Outputs: ExtractedProfile. Tools: none. A rule-based extractor is used when no AI provider is available.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from app.llm.service import wrap_untrusted

PROMPT_VERSION = "profile_extraction.v1"


class SourcedText(BaseModel):
    text: str
    source_refs: list[str] = Field(description="Line references like L3 that support this item")


class ExtractedSkill(BaseModel):
    name: str
    evidence_quote: str = Field(description="Exact short quote from the resume that mentions the skill")
    source_refs: list[str]


class ExtractedExperience(BaseModel):
    title: str
    organization: str
    start_date: str
    end_date: str
    responsibilities: list[str]
    achievements: list[str]
    technologies: list[str]
    source_refs: list[str]


class ExtractedEducation(BaseModel):
    qualification: str
    institution: str
    start_date: str
    end_date: str
    source_refs: list[str]


class ExtractedProject(BaseModel):
    name: str
    description: str
    technologies: list[str]
    url: str
    source_refs: list[str]


class ExtractedCertification(BaseModel):
    name: str
    issuer: str
    date: str
    source_refs: list[str]


class ExtractedProfile(BaseModel):
    headline: str
    skills: list[ExtractedSkill]
    experience: list[ExtractedExperience]
    education: list[ExtractedEducation]
    projects: list[ExtractedProject]
    certifications: list[ExtractedCertification]
    missing_information: list[str] = Field(description="Important profile information that is absent")


SYSTEM = """You are the Profile Intelligence Agent of ProofPath AI, a career-evidence platform.
Extract structured information from a resume. Rules:
- Only extract information that is explicitly present in the resume text. Never infer, embellish or invent.
- Every item must cite the line references (e.g. "L4") where it appears. Use empty strings for unknown fields.
- For each skill, include a short exact quote from the resume that mentions it.
- Listing a skill on a resume is a claim, not proof; do not judge proficiency.
- In missing_information, list important gaps (e.g. no projects, no dates, no links to work samples)."""

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")


def mask_pii(text: str) -> str:
    return _PHONE.sub("[phone]", _EMAIL.sub("[email]", text))


def build_user_prompt(lines: list[list[str]]) -> str:
    body = "\n".join(f"{ref}: {mask_pii(text)}" for ref, text in lines)
    return "Extract the profile from this resume.\n" + wrap_untrusted("resume", body)


# ---------------------------------------------------------------- rule-based fallback
_SECTION = {
    "experience": re.compile(r"^(work\s+)?experience|employment|work history|professional experience", re.I),
    "education": re.compile(r"^education|academic", re.I),
    "projects": re.compile(r"^projects?|portfolio", re.I),
    "certifications": re.compile(r"^certifications?|certificates?|licen[cs]es", re.I),
    "skills": re.compile(r"^(technical\s+)?skills|technologies|tools", re.I),
}
_DATE = re.compile(r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{4})", re.I)


def rule_based_extract(lines: list[list[str]], matcher) -> ExtractedProfile:
    """Deterministic extraction: section detection + taxonomy alias matching. Conservative by design."""
    section = None
    buckets: dict[str, list[list[str]]] = {k: [] for k in _SECTION}
    for ref, text in lines:
        header = text.strip().rstrip(":").strip()
        hit = next((k for k, pat in _SECTION.items() if len(header) < 40 and pat.match(header)), None)
        if hit:
            section = hit
            continue
        if section:
            buckets[section].append([ref, text])

    skills: dict[str, ExtractedSkill] = {}
    for ref, text in lines:
        for slug, offsets in matcher.find_in_text(text).items():
            entry = matcher.exact.get(next(k for k, e in matcher.exact.items() if e.slug == slug))
            name = entry.name if entry else slug
            if name not in skills:
                start = max(0, offsets[0] - 20)
                skills[name] = ExtractedSkill(name=name, evidence_quote=text[start:start + 80], source_refs=[ref])
            elif ref not in skills[name].source_refs:
                skills[name].source_refs.append(ref)

    def dates(text: str) -> tuple[str, str]:
        found = _DATE.findall(text)
        start = found[0] if found else ""
        end = found[1] if len(found) > 1 else ("Present" if re.search(r"present|current", text, re.I) else "")
        return start, end

    experience = []
    for ref, text in buckets["experience"]:
        if _DATE.search(text) and len(text) < 160:
            s, e = dates(text)
            title_part = _DATE.split(text)[0].strip(" -–|,")
            title, _, org = title_part.partition(" at ")
            if not org and "," in title_part:
                title, _, org = title_part.partition(",")
            experience.append(ExtractedExperience(title=title.strip(), organization=org.strip(), start_date=s,
                                                  end_date=e, responsibilities=[], achievements=[], technologies=[],
                                                  source_refs=[ref]))
        elif experience and text.startswith(("-", "•", "*")):
            experience[-1].responsibilities.append(text.lstrip("-•* ").strip())
            experience[-1].source_refs.append(ref)
    education = []
    for ref, text in buckets["education"]:
        s, e = dates(text)
        q, _, inst = _DATE.split(text)[0].strip(" -–|,").partition(",")
        education.append(ExtractedEducation(qualification=q.strip(), institution=inst.strip(), start_date=s,
                                            end_date=e, source_refs=[ref]))
    projects = []
    for ref, text in buckets["projects"]:
        if text.startswith(("-", "•", "*")) and projects:
            projects[-1].description = (projects[-1].description + " " + text.lstrip("-•* ")).strip()
            projects[-1].source_refs.append(ref)
            continue
        name, _, desc = text.partition(":")
        url = (re.search(r"https?://\S+", text) or [""])[0] if re.search(r"https?://\S+", text) else ""
        projects.append(ExtractedProject(name=name.strip()[:120], description=desc.strip(), technologies=[],
                                         url=url, source_refs=[ref]))
    certs = [ExtractedCertification(name=t.lstrip("-•* ").strip(), issuer="", date=(_DATE.findall(t) or [""])[0],
                                    source_refs=[r]) for r, t in buckets["certifications"]]
    missing = []
    if not projects:
        missing.append("No projects listed — add projects with links to show practical work.")
    if not experience:
        missing.append("No dated work experience detected.")
    if not any("github.com" in t.lower() for _, t in lines):
        missing.append("No GitHub or portfolio link found.")
    return ExtractedProfile(headline="", skills=list(skills.values()), experience=experience, education=education,
                            projects=projects, certifications=certs, missing_information=missing)
