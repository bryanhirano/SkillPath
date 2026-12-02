"""Find which of the catalog's target jobs a resume mentions.

Each role in roles.json is found by its title, its O*NET title and its
aliases ("SOC analyst" for Information Security Analyst), in any case and in
the singular or plural. Because the list comes from roles.json, it follows the
app's focus: with cyber roles, only cyber job titles are reported.
"""
from __future__ import annotations

import re

from .catalog import Catalog


def _phrase_pattern(phrase: str) -> str:
    """Regex for one job title: its words separated by any whitespace."""
    words = [re.escape(w) for w in phrase.split()]
    if not words:
        return ""
    # Allow a plural on the last word ("Penetration Testers").
    words[-1] += r"(?:e?s)?"
    return r"\s+".join(words)


def _role_pattern(names: list[str]) -> re.Pattern | None:
    """One regex for all of a role's names, or None if it has none.

    Longest names first, so "Information Security Analyst" wins over a shorter
    alias that is part of it. The lookarounds stop matches inside other words.
    """
    patterns = {_phrase_pattern(n) for n in names if n and n.strip()} - {""}
    parts = sorted(patterns, key=len, reverse=True)
    if not parts:
        return None
    return re.compile(rf"(?<![\w/])(?:{'|'.join(parts)})(?![\w/])", re.IGNORECASE)


def detect_occupations(text: str, catalog: Catalog) -> list[str]:
    """Titles of the catalog roles mentioned in ``text``, in catalog order."""
    found = []
    for role in catalog.roles.values():
        pattern = _role_pattern([role.title, role.onet_title or "", *role.aliases])
        if pattern and pattern.search(text):
            found.append(role.title)
    return found
