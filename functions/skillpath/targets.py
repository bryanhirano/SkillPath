"""Target-job selection: list the roles a user can aim for and analyze a chosen one.

Pure Python (no Firebase imports) so the callable handlers stay thin and testable.
"""
from __future__ import annotations

from typing import Callable

from .catalog import Catalog
from .engine import analyze
from .extraction import SpanTagger
from .gap import InputError, TargetProfile, resolve_target, sanitize_levels

MAX_JD_CHARS = 20_000


def role_options(catalog: Catalog) -> list[dict]:
    """Return catalog roles as dropdown options, sorted by title."""
    return sorted(
        (
            {
                "id": r.id,
                "title": r.title,
                "onetCode": r.onet_code,
                "onetTitle": r.onet_title,
                "requirementCount": len(r.requirements),
            }
            for r in catalog.roles.values()
        ),
        key=lambda r: r["title"].casefold(),
    )


def skill_options(catalog: Catalog) -> list[dict]:
    """Return catalog skills for the "Add a skill" search, sorted by name.

    A few aliases are included so typing "PostgreSQL" finds SQL.
    """
    return sorted(
        (
            {
                "id": s.id,
                "name": s.name,
                "category": s.category,
                "aliases": list(s.aliases)[:8],
            }
            for s in catalog.skills.values()
        ),
        key=lambda s: s["name"].casefold(),
    )


def clean_target(raw) -> dict:
    """Validate the client's target selection and keep only the fields we store."""
    if not isinstance(raw, dict):
        raise InputError("Choose a target job or paste a job description.")
    role_id = raw.get("roleId")
    if role_id:
        if not isinstance(role_id, str):
            raise InputError("Choose a target job from the list.")
        return {"roleId": role_id}
    jd = raw.get("jobDescription")
    if not isinstance(jd, str) or not jd.strip():
        raise InputError("Choose a target job or paste a job description.")
    title = raw.get("title") if isinstance(raw.get("title"), str) else ""
    return {
        "title": title.strip()[:80] or "Custom target role",
        "jobDescription": jd.strip()[:MAX_JD_CHARS],
    }


def check_focus(profile: TargetProfile, catalog: Catalog) -> None:
    """Reject a pasted job description that is outside the app's focus.

    With a focus such as {"categories": ["security"]}, at least one of the
    job's required skills must be in one of those categories. Catalog roles
    always pass: they are the focus jobs. No focus set: everything passes.
    """
    focus = catalog.focus or {}
    categories = set(focus.get("categories", []))
    if not profile.custom or not categories:
        return
    if any(catalog.skills[q.skill_id].category in categories for q in profile.requirements):
        return
    raise InputError(
        focus.get("message")
        or f"SkillPath focuses on {focus.get('name', 'specific')} jobs. Choose a job from the list."
    )


def select_target(
    payload: dict,
    catalog: Catalog,
    tagger_factory: Callable[[], SpanTagger | None] = lambda: None,
) -> dict:
    """Validate a target selection and, when skills are supplied, analyze it.

    payload = {target: {roleId} | {title, jobDescription}, skills?, preferences?, currentRole?}

    Returns {"target": <stored selection>, "analysis": <engine output or None>}.
    The BERT tagger is only loaded for pasted job descriptions; catalog roles
    never need it.
    """
    if not isinstance(payload, dict):
        raise InputError("Request body must be an object.")
    target = clean_target(payload.get("target"))
    tagger = tagger_factory() if "jobDescription" in target else None

    # Resolve once: rejects an unknown role, an unusable job description, or
    # one outside the app's focus before anything is saved or analyzed.
    profile = resolve_target(target, catalog, tagger)
    check_focus(profile, catalog)
    stored = {**target, "resolvedTitle": profile.title, "custom": profile.custom}

    levels = sanitize_levels(payload.get("skills") or [], catalog)
    if not levels:
        return {"target": stored, "analysis": None}

    analysis = analyze(
        {
            "skills": levels,
            "target": target,
            "preferences": payload.get("preferences"),
            "currentRole": payload.get("currentRole"),
        },
        catalog,
        tagger,
        target_profile=profile,
    )
    return {"target": stored, "analysis": analysis}
