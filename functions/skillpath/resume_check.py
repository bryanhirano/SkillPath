"""Does this text look like a resume? A quick, explainable check with no AI.

It runs on the extracted text before the JobBERT skill reader, so obviously
wrong uploads (an essay, a recipe, a book) are caught before the expensive
model runs. Every point it gives or withholds comes with a plain-language
reason that can be shown to the learner.

Scoring (see check_resume):

    section headings (Experience, Education, Skills...)  +2 each, up to 3 kinds
    dates or date ranges                                 +2 for 2 or more, +1 for 1
    contact details (email, phone, LinkedIn)             +1
    skills the word-list matcher recognizes              +3 for 3 or more, +1 for 1-2
    typical length (150-3,000 words)                     +1
    very long (over 10,000 words)                        -2

    5 or more: "resume"    3-4: "unsure"    2 or less: "not_resume"

The result is advice, not a gate on its own: callers must always let the
learner continue anyway. People with no work history yet, career changers,
non-English resumes and short pasted summaries can all score low, and a wrong
rejection would shut out exactly the people the app is meant to help.
Headings in Spanish, French, German and Dutch are recognized for that reason.
"""
from __future__ import annotations

import re

from .catalog import Catalog
from .extraction import extract_skills
from .text_extract import clean_text

RESUME = "resume"
UNSURE = "unsure"
NOT_RESUME = "not_resume"

RESUME_MIN_SCORE = 5
UNSURE_MIN_SCORE = 3

# Kinds of section heading, with the words that name them in a few languages.
HEADINGS = {
    "experience": [
        r"(?:work|professional|relevant|employment|career)\s+(?:experience|history)",
        r"experience",
        r"employment",
        r"work",
        r"experiencia(?:\s+laboral|\s+profesional)?",
        r"exp[ée]rience(?:s)?\s+professionnelles?",
        r"berufserfahrung",
        r"werkervaring",
        r"ervaring",
    ],
    "education": [
        r"education(?:\s+and\s+training)?",
        r"academic\s+(?:background|history)",
        r"qualifications",
        r"educaci[óo]n",
        r"formaci[óo]n(?:\s+acad[ée]mica)?",
        r"formation",
        r"ausbildung",
        r"opleiding(?:en)?",
    ],
    "skills": [
        r"(?:technical|core|key|professional)?\s*skills(?:\s+and\s+\w+)?",
        r"competenc(?:ies|es)",
        r"technologies",
        r"tools",
        r"habilidades",
        r"comp[ée]tences",
        r"kenntnisse",
        r"vaardigheden",
    ],
    "projects": [
        r"(?:selected\s+|personal\s+)?projects",
        r"portfolio",
        r"proyectos",
        r"projets",
        r"projecten",
    ],
    "certifications": [
        r"certifications?",
        r"licen[cs]es(?:\s+and\s+certifications)?",
        r"courses",
        r"training",
        r"certificaciones",
    ],
    "summary": [
        r"(?:professional\s+)?summary",
        r"profile",
        r"objective",
        r"about\s+me",
        r"perfil",
        r"profiel",
    ],
    "other": [
        r"volunteer(?:ing)?(?:\s+experience)?",
        r"awards",
        r"achievements",
        r"publications",
        r"languages",
        r"references",
        r"idiomas",
        r"talen",
    ],
}

_HEADING_RES = {
    kind: re.compile(r"^[\s#*•\-–—|]*(?:" + "|".join(words) + r")\s*:?\s*$", re.IGNORECASE)
    for kind, words in HEADINGS.items()
}
_INLINE_HEADING_RES = {
    kind: re.compile(r"^[\s#*•\-–—|]*(?:" + "|".join(words) + r")\s*:", re.IGNORECASE)
    for kind, words in HEADINGS.items()
}

_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_YEAR = r"(?:19|20)\d{2}"
_DATE_RES = [
    # 2019 - 2021, 2019 – present, Jan 2020 - Mar 2022, 03/2020 - 06/2022
    re.compile(
        rf"(?:{_MONTH}\s+|\d{{1,2}}/)?{_YEAR}\s*(?:-|–|—|to|until)\s*"
        rf"(?:(?:{_MONTH}\s+|\d{{1,2}}/)?{_YEAR}|present|current|now|today|heute|actualidad|hoy)",
        re.IGNORECASE,
    ),
    # Jan 2020, September 2018
    re.compile(rf"\b{_MONTH}\s+{_YEAR}\b", re.IGNORECASE),
]
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"(?<!\d)\+?\d[\d\s().-]{7,}\d(?!\d)")
_LINKEDIN_RE = re.compile(r"linkedin\.com/", re.IGNORECASE)

TYPICAL_WORDS = (150, 3000)
TOO_MANY_WORDS = 10_000


def _heading_kinds(text: str) -> set[str]:
    """Kinds of section heading found, e.g. {"experience", "education"}.

    A heading is a short line (6 words or fewer) that is just the heading word,
    optionally with a colon. "Education: B.S. in Biology" also counts for the
    three main kinds, even on a longer line.
    """
    kinds: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        short = 0 < len(line.split()) <= 6
        for kind in HEADINGS:
            inline = _INLINE_HEADING_RES[kind].match(line)
            if short and (_HEADING_RES[kind].match(line) or inline):
                kinds.add(kind)
            elif inline and kind in ("experience", "education", "skills"):
                kinds.add(kind)
    return kinds


def _count_dates(text: str) -> int:
    """How many dates or date ranges appear (whichever pattern finds more)."""
    ranges = len(_DATE_RES[0].findall(text))
    singles = len(_DATE_RES[1].findall(text))
    return max(ranges, singles)


# Each scoring rule returns (points, reason). The reason says what was missing
# and is None when the rule found what it looked for.
Rule = tuple[int, str | None]


def _score_headings(kinds: set[str]) -> Rule:
    """+2 per kind of section heading, up to 3 kinds."""
    named = kinds - {"other"}
    reason = None if named else (
        "We didn't find sections such as Experience, Education or Skills."
    )
    return 2 * min(3, len(kinds)), reason


def _score_dates(dates: int) -> Rule:
    """+2 for two or more dates, +1 for one."""
    if dates >= 2:
        return 2, None
    if dates == 1:
        return 1, None
    return 0, "We didn't find any dates, such as when you held a job or studied."


def _score_skills(skills: int) -> Rule:
    """+3 for three or more recognized skills, +1 for one or two."""
    if skills >= 3:
        return 3, None
    if skills >= 1:
        return 1, f"We recognized only {skills} skill{'s' if skills > 1 else ''}."
    return 0, "We didn't recognize any skills."


def _score_length(words: int) -> Rule:
    """+1 for a typical resume length, -2 for something book-length."""
    if TYPICAL_WORDS[0] <= words <= TYPICAL_WORDS[1]:
        return 1, None
    if words > TOO_MANY_WORDS:
        return -2, f"It's much longer than a resume ({words:,} words)."
    if words < TYPICAL_WORDS[0]:
        return 0, f"It's very short ({words} words)."
    return 0, None


def _has_contact(text: str) -> bool:
    """Whether the text has an email address, phone number or LinkedIn link."""
    return bool(
        _EMAIL_RE.search(text) or _PHONE_RE.search(text) or _LINKEDIN_RE.search(text)
    )


def check_resume(text: str, catalog: Catalog) -> dict:
    """Score how much ``text`` looks like a resume.

    Returns {"verdict", "score", "reasons", "signals"} where reasons are short
    sentences about what was missing (empty for a clear resume).
    """
    text = text or ""
    signals = {
        "headings": sorted(_heading_kinds(text)),
        "dates": _count_dates(text),
        "contact": _has_contact(text),
        # The fast word-list matcher only (no BERT), so this costs milliseconds.
        "skills": len(extract_skills(clean_text(text), catalog, None)["skills"]),
        "words": len(text.split()),
    }
    rules = [
        _score_headings(set(signals["headings"])),
        _score_dates(signals["dates"]),
        (1 if signals["contact"] else 0, None),  # contact details are a bonus only
        _score_skills(signals["skills"]),
        _score_length(signals["words"]),
    ]
    score = sum(points for points, _ in rules)
    reasons = [reason for _, reason in rules if reason]

    if score >= RESUME_MIN_SCORE:
        verdict = RESUME
    elif score >= UNSURE_MIN_SCORE:
        verdict = UNSURE
    else:
        verdict = NOT_RESUME

    return {
        "verdict": verdict,
        "score": score,
        "reasons": reasons if verdict != RESUME else [],
        "signals": signals,
    }
