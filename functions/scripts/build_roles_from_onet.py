#!/usr/bin/env python3
"""Rebuild skillpath/data/roles.json from O*NET for the configured occupations.

The occupations, the focus (cybersecurity) and the number of requirements per
role are set in skillpath/data/target_occupations.json. For each occupation
this script downloads its O*NET profile (skills, knowledge, tasks, work
activities and technology skills) and keeps only the requirements that
profile supports. See skillpath/onet_roles.py for how they are scored.

Needs ONET_API_KEY in the environment or in functions/.env.

    cd functions
    python scripts/build_roles_from_onet.py            # write roles.json
    python scripts/build_roles_from_onet.py --dry-run  # print, write nothing

Then run the tests, check the printed "not mapped" lists, and deploy.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Make the skillpath package importable when the script is run directly.
FUNCTIONS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FUNCTIONS_DIR))

# pylint: disable=wrong-import-position
from skillpath.catalog import (  # noqa: E402
    DATA_DIR,
    Catalog,
    Requirement,
    Role,
    load_catalog,
    validate_catalog,
)
from skillpath.onet_job_profiler import JobEngine  # noqa: E402
from skillpath.onet_roles import role_from_profile  # noqa: E402

CONFIG_PATH = DATA_DIR / "target_occupations.json"
ROLES_PATH = DATA_DIR / "roles.json"


def build(engine, config: dict, catalog) -> tuple[dict, dict]:
    """Return (roles.json document, unmapped items per occupation id)."""
    roles, report = [], {}
    limit = int(config.get("maxRequirements", 10))
    for occupation in config["occupations"]:
        profile = engine.get_occupation_profile(occupation["onetCode"])
        role, unmapped = role_from_profile(occupation, profile, catalog, limit)
        roles.append(role)
        report[occupation["id"]] = unmapped
    document = {
        "focus": config.get("focus"),
        "source": {
            "name": "O*NET Web Services API Version 2.0",
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "note": "Built by scripts/build_roles_from_onet.py; do not edit by hand.",
        },
        "roles": roles,
    }
    return document, report


def check(document: dict, catalog) -> None:
    """Fail before writing if the new roles would not load."""
    roles = {
        r["id"]: Role(
            r["id"], r["title"], r["onetCode"], r["onetTitle"],
            tuple(Requirement(q["skillId"], q["level"], q["importance"])
                   for q in r["requirements"]),
        )
        for r in document["roles"]
    }
    validate_catalog(Catalog(catalog.categories, catalog.skills, roles, catalog.resources))


def main() -> int:
    """Build the roles from O*NET, print them, and write roles.json unless --dry-run.

    Returns the process exit code: 0 on success, 1 if O*NET or the data failed.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--dry-run", action="store_true", help="print the roles, write nothing")
    parser.add_argument("--output", type=Path, default=ROLES_PATH)
    args = parser.parse_args()

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    catalog = load_catalog()
    try:
        document, report = build(JobEngine(), config, catalog)
    except (RuntimeError, ValueError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    check(document, catalog)

    # Print each role and the O*NET items that didn't map to a catalog skill,
    # so new skills or ELEMENT_MAP entries can be added where they're missing.
    for role in document["roles"]:
        reqs = ", ".join(
            f"{catalog.skills[q['skillId']].name} L{q['level']}/I{q['importance']}"
            for q in role["requirements"]
        )
        print(f"{role['title']} ({role['onetCode']}): {reqs}")
        for section, items in report[role["id"]].items():
            if items:
                print(f"    not mapped ({section}): {', '.join(items[:12])}"
                      + (" ..." if len(items) > 12 else ""))

    if args.dry_run:
        print("\nDry run: nothing written.")
        return 0
    # Tabs and real Unicode characters keep the file readable and its diffs small.
    text = json.dumps(document, indent="\t", ensure_ascii=False) + "\n"
    args.output.write_text(text, encoding="utf-8")
    print(f"\nWrote {len(document['roles'])} roles to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
