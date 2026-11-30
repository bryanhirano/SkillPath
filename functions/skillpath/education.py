"""Find the degrees a resume mentions.

Degree names are matched in any case ("Bachelor of Science", "master's").
Short abbreviations are ambiguous: "MS" is also Microsoft, "MA" a US state,
"AS" and "BA" ordinary words or initials. They only count when written as a
degree: with full stops ("M.S."), or in capitals directly before "in" or
"degree" ("MS in Computer Science").
"""
from __future__ import annotations

import re

_FLAGS = re.IGNORECASE


def _dotted(*abbreviations: str) -> str:
    """Case-sensitive pattern for abbreviations written with full stops: B.S., M.A."""
    body = "|".join(re.escape(a) for a in abbreviations)
    return rf"(?<![\w.])(?:{body})\.?(?!\w)"


def _before_degree_words(*abbreviations: str) -> str:
    """Case-sensitive pattern for bare capitals followed by "in" or "degree"."""
    body = "|".join(abbreviations)
    return rf"\b(?:{body})\b(?=\s+(?:in|degree)\b)"


# Highest degree first. Each entry: (name, any-case pattern, case-sensitive pattern).
DEGREES: tuple[tuple[str, re.Pattern, re.Pattern], ...] = (
    (
        "Doctorate",
        re.compile(r"\b(?:ph\.?\s?d|doctorate|doctoral|doctor of|d\.?phil)\b", _FLAGS),
        re.compile(_dotted("Ed.D", "J.D", "M.D")),
    ),
    (
        "Master's Degree",
        re.compile(r"\b(?:master'?s|master of|mba|m\.b\.a|msc|m\.sc|meng|m\.eng)\b", _FLAGS),
        re.compile(_dotted("M.S", "M.A", "M.Ed") + "|" + _before_degree_words("MS", "MA")),
    ),
    (
        "Bachelor's Degree",
        re.compile(r"\b(?:bachelor'?s?|bsc|b\.sc|beng|b\.eng|btech|b\.tech)\b", _FLAGS),
        re.compile(_dotted("B.S", "B.A") + "|" + _before_degree_words("BS", "BA")),
    ),
    (
        "Associate Degree",
        re.compile(
            r"\bassociate'?s?\s+(?:degree|of\s+(?:arts|science|applied))", _FLAGS
        ),
        re.compile(_dotted("A.A.S", "A.A", "A.S") + "|" + r"\b(?:AAS|AA|AS)\b(?=\s+degree\b)"),
    ),
)


def detect_education(text: str) -> list[str]:
    """Return the degree levels mentioned in ``text``, highest first."""
    return [
        name
        for name, any_case, exact_case in DEGREES
        if any_case.search(text) or exact_case.search(text)
    ]
