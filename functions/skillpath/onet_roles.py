"""Turn O*NET occupation profiles into catalog role requirements.

Used by ``scripts/build_roles_from_onet.py``. Pure Python: it takes the
``OccupationProfile`` objects that ``onet_job_profiler.JobEngine`` returns, so
it can be tested without the O*NET API.

Every requirement comes only from the occupation's own O*NET data:

- **Skills and knowledge** (e.g. "Critical Thinking", "Telecommunications"),
  mapped to catalog skills through ``ELEMENT_MAP``, with O*NET's importance.
- **Tasks** (e.g. "Perform penetration testing"), scanned for catalog skill
  names, aliases and phrase patterns, with the task's importance.
- **Detailed work activities**, scanned the same way (no importance given).
- **Technology skills** (e.g. "Splunk Enterprise", hot technology or not),
  scanned for catalog aliases; their category titles are matched by keyword.

Each skill's evidence is combined into one score from 0 to 100, which sets
its importance (1-5) and required level (2-4). Skills scoring under
``MIN_SCORE`` are left out, and only the top ``max_requirements`` are kept.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from .catalog import Catalog

# O*NET Skills and Knowledge element names -> catalog skill ids. Elements not
# listed here (e.g. "Mathematics", "Equipment Maintenance") are reported as
# unmapped so the catalog can be extended deliberately.
ELEMENT_MAP = {
    # Skills
    "Active Listening": "communication",
    "Speaking": "communication",
    "Writing": "communication",
    "Reading Comprehension": "communication",
    "Critical Thinking": "problem-solving",
    "Complex Problem Solving": "problem-solving",
    "Judgment and Decision Making": "problem-solving",
    "Systems Analysis": "systems-analysis",
    "Systems Evaluation": "systems-analysis",
    "Operations Analysis": "systems-analysis",
    "Troubleshooting": "troubleshooting",
    "Operations Monitoring": "security-monitoring",
    "Quality Control Analysis": "software-testing",
    "Technology Design": "software-design",
    "Management of Personnel Resources": "leadership",
    "Coordination": "teamwork",
    "Instructing": "leadership",
    "Management of Financial Resources": "budgeting",
    "Time Management": "project-management",
    "Service Orientation": "customer-service",
    # Knowledge
    "Telecommunications": "networking",
    "Public Safety and Security": "cybersecurity",
    "Law and Government": "security-compliance",
    "English Language": "communication",
    "Customer and Personal Service": "customer-service",
    "Administration and Management": "project-management",
    "Personnel and Human Resources": "leadership",
}

# Keywords in O*NET technology category titles -> catalog skill ids.
TECH_CATEGORY_RULES = (
    ("intrusion", "network-security"),
    ("network security", "network-security"),
    ("virtual private network", "network-security"),
    ("virus protection", "incident-response"),
    ("transaction security", "cybersecurity"),
    ("network monitoring", "networking"),
    ("authentication", "iam"),
    ("access software", "iam"),
    ("encryption", "cryptography"),
    ("program testing", "software-testing"),
    ("database", "sql"),
    ("cloud", "cloud-security"),
)

SCORE_TASK_DEFAULT = 60       # a task without an importance value
SCORE_ELEMENT_UNRATED = 55    # a skill/knowledge element O*NET did not rate
SCORE_ACTIVITY = 55           # detailed work activities carry no importance
SCORE_TECH_HOT = 80           # a "hot technology" example
SCORE_TECH = 62               # any other technology example
SCORE_TECH_CATEGORY = 58      # only the category title matched
MULTI_SOURCE_BONUS = 3        # per extra piece of evidence, up to MULTI_SOURCE_CAP
MULTI_SOURCE_CAP = 12
MIN_SCORE = 50


@dataclass
class Evidence:
    """One reason a skill is required, from one part of the O*NET profile."""

    score: float
    source: str


def skills_in_text(text: str, catalog: Catalog) -> list[tuple[str, str]]:
    """Catalog skills named or described in ``text``, as (skill id, matched text)."""
    found: dict[str, str] = {}
    for m in catalog.alias_pattern.finditer(text):
        sid = catalog.resolve_alias(m.group(0))
        if sid:
            found.setdefault(sid, m.group(0))
    for pattern, sid in catalog.phrase_patterns:
        m = pattern.search(text)
        if m:
            found.setdefault(sid, m.group(0))
    return list(found.items())


def _category_skills(title: str, catalog: Catalog) -> list[str]:
    """Catalog skills implied by a technology category title ("Database software")."""
    lowered = title.lower()
    return [
        sid for keyword, sid in TECH_CATEGORY_RULES
        if keyword in lowered and sid in catalog.skills
    ]


def _importance(score: float) -> int:
    """Requirement importance (2-5) from an evidence score (0-100)."""
    return 5 if score >= 85 else 4 if score >= 72 else 3 if score >= 60 else 2


def _level(score: float) -> int:
    """Required level (2-4) from an evidence score (0-100)."""
    return 4 if score >= 85 else 3 if score >= 65 else 2


Evidences = dict[str, list[Evidence]]
Unmapped = dict[str, list[str]]


def _element_evidence(profile, catalog: Catalog, evidence: Evidences, unmapped: Unmapped) -> None:
    """O*NET skills and knowledge areas, mapped through ELEMENT_MAP."""
    for kind, items in (("skill", profile.skills), ("knowledge", profile.knowledge)):
        for item in items:
            sid = ELEMENT_MAP.get(item.name)
            if not (sid and sid in catalog.skills):
                unmapped[kind].append(item.name)
            elif item.importance is None:
                source = f"O*NET {kind}: {item.name} (not rated)"
                evidence[sid].append(Evidence(SCORE_ELEMENT_UNRATED, source))
            else:
                source = f"O*NET {kind}: {item.name} ({item.importance})"
                evidence[sid].append(Evidence(float(item.importance), source))


def _task_evidence(profile, catalog: Catalog, evidence: Evidences) -> None:
    """Tasks and detailed work activities that name or describe a catalog skill."""
    for task in profile.tasks:
        for sid, _ in skills_in_text(task.title, catalog):
            score = float(task.importance) if task.importance is not None else SCORE_TASK_DEFAULT
            evidence[sid].append(Evidence(score, f"Task: {task.title}"))

    for activity in profile.detailed_work_activities:
        for sid, _ in skills_in_text(activity.title, catalog):
            evidence[sid].append(Evidence(SCORE_ACTIVITY, f"Work activity: {activity.title}"))


def _technology_evidence(
    profile, catalog: Catalog, evidence: Evidences, unmapped: Unmapped
) -> None:
    """Technology examples, falling back to the category when no example maps."""
    for category in profile.technology_skills:
        mapped_example = False
        for example in category.examples:
            hits = skills_in_text(example.title, catalog)
            if not hits:
                unmapped["technology"].append(example.title)
            # Hot technologies (in demand in job postings) count a little more.
            score = SCORE_TECH_HOT if example.hot_technology else SCORE_TECH
            hot = ", hot technology" if example.hot_technology else ""
            for sid, _ in hits:
                mapped_example = True
                evidence[sid].append(Evidence(score, f"Technology: {example.title}{hot}"))
        if not mapped_example:
            source = f"Technology category: {category.category}"
            for sid in _category_skills(category.category, catalog):
                evidence[sid].append(Evidence(SCORE_TECH_CATEGORY, source))


def collect_evidence(profile, catalog: Catalog) -> tuple[Evidences, Unmapped]:
    """Gather, per catalog skill, every piece of the profile that points to it.

    Returns (evidence by skill id, unmapped items by profile section).
    """
    evidence: Evidences = defaultdict(list)
    unmapped: Unmapped = defaultdict(list)
    _element_evidence(profile, catalog, evidence, unmapped)
    _task_evidence(profile, catalog, evidence)
    _technology_evidence(profile, catalog, evidence, unmapped)
    return evidence, unmapped


def requirements_from_profile(
    profile, catalog: Catalog, max_requirements: int = 10
) -> tuple[list[dict], Unmapped]:
    """Requirements for one occupation, strongest first, plus what could not be mapped.

    Each requirement is ``{skillId, level, importance, score, basis}``; ``basis``
    lists the strongest O*NET evidence so the numbers can be checked.
    """
    evidence, unmapped = collect_evidence(profile, catalog)
    rows = []
    for sid, items in evidence.items():
        items = sorted(items, key=lambda e: -e.score)
        bonus = min(MULTI_SOURCE_CAP, MULTI_SOURCE_BONUS * (len(items) - 1))
        score = min(100.0, items[0].score + bonus)
        if score < MIN_SCORE:
            continue
        rows.append({
            "skillId": sid,
            "level": _level(score),
            "importance": _importance(score),
            "score": round(score),
            "basis": [e.source for e in items[:3]],
        })
    rows.sort(key=lambda r: (-r["importance"], -r["level"], -r["score"], r["skillId"]))
    return rows[:max_requirements], {k: sorted(set(v)) for k, v in unmapped.items()}


def role_from_profile(
    occupation: dict, profile, catalog: Catalog, max_requirements: int = 10
) -> tuple[dict, dict]:
    """A roles.json entry for one configured occupation, plus its unmapped items."""
    requirements, unmapped = requirements_from_profile(profile, catalog, max_requirements)
    if len(requirements) < 3:
        raise ValueError(
            f"Only {len(requirements)} catalog skills matched O*NET {profile.soc_code}; "
            "extend skills.json or ELEMENT_MAP before using this occupation."
        )
    role = {
        "id": occupation["id"],
        "title": occupation.get("title") or profile.occupation_title or occupation["onetCode"],
        "onetCode": profile.soc_code,
        "onetTitle": profile.occupation_title,
        "aliases": occupation.get("aliases", []),
        "requirements": requirements,
    }
    return role, unmapped


SLUG = re.compile(r"[^a-z0-9]+")


def slugify(title: str) -> str:
    """Lower-case, hyphen-separated id from a title."""
    return SLUG.sub("-", title.lower()).strip("-")
