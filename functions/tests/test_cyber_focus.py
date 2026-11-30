"""The app's cybersecurity focus: roles, job descriptions, occupations, O*NET import."""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from skillpath import targets
from skillpath.catalog import DATA_DIR, load_catalog
from skillpath.gap import InputError
from skillpath.occupations import detect_occupations
from skillpath.onet_job_profiler import (
    Knowledge, OccupationProfile, Skill, Task, TechnologyCategory, TechnologyExample, WorkActivity,
)
from skillpath.onet_roles import requirements_from_profile, role_from_profile
from skillpath.targets import select_target

CYBER_JD = (
    "We are hiring a SOC Analyst. You must monitor security alerts in Splunk, respond to incidents, "
    "and run vulnerability scans with Nessus. Experience with firewalls and Active Directory is required."
)
BOOKKEEPING_JD = (
    "We need a bookkeeper. You must handle payroll, bank reconciliations and QuickBooks entries every "
    "week. Strong Excel skills are required."
)


class CyberRolesTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()
        self.config = json.loads((DATA_DIR / "target_occupations.json").read_text())

    def test_roles_match_the_configured_occupations(self):
        self.assertEqual(
            [o["id"] for o in self.config["occupations"]], list(self.catalog.roles)
        )
        for occ in self.config["occupations"]:
            self.assertEqual(self.catalog.roles[occ["id"]].onet_code, occ["onetCode"])

    def test_every_role_needs_a_security_skill(self):
        focus = set(self.catalog.focus["categories"])
        for role in self.catalog.roles.values():
            cats = {self.catalog.skills[q.skill_id].category for q in role.requirements}
            self.assertTrue(cats & focus, role.id)

    def test_no_old_jobs_left(self):
        for old in ("bookkeeper", "accountant", "software-developer", "data-analyst"):
            self.assertNotIn(old, self.catalog.roles)


class FocusTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()

    def test_cyber_job_description_is_accepted(self):
        out = select_target({"target": {"title": "SOC Analyst", "jobDescription": CYBER_JD},
                             "skills": {"networking": 3}}, self.catalog)
        self.assertTrue(out["target"]["custom"])
        required = {r["skillId"] for r in out["analysis"]["requirements"]}
        self.assertTrue({"security-monitoring", "vulnerability-management", "network-security"} <= required)

    def test_non_cyber_job_description_is_rejected_with_the_focus_message(self):
        with self.assertRaises(InputError) as ctx:
            select_target({"target": {"title": "Bookkeeper", "jobDescription": BOOKKEEPING_JD}}, self.catalog)
        self.assertIn("cybersecurity", str(ctx.exception))

    def test_catalog_role_always_passes(self):
        out = select_target({"target": {"roleId": "penetration-tester"}}, self.catalog)
        self.assertEqual(out["target"]["resolvedTitle"], "Penetration Tester")

    def test_job_description_is_read_once(self):
        real = targets.resolve_target
        with patch.object(targets, "resolve_target", side_effect=real) as spy:
            select_target({"target": {"title": "SOC", "jobDescription": CYBER_JD},
                           "skills": {"networking": 3}}, self.catalog)
        self.assertEqual(spy.call_count, 1)


class OccupationTests(unittest.TestCase):
    def test_titles_aliases_and_plurals(self):
        c = load_catalog()
        self.assertEqual(detect_occupations("Senior SOC Analyst, 2021-2024", c), ["Information Security Analyst"])
        self.assertEqual(detect_occupations("Led a team of pentesters", c), ["Penetration Tester"])
        self.assertEqual(detect_occupations("Bookkeeper; Security Guard; data analyst", c), [])


def profile(**sections):
    base = dict(soc_code="15-1212.00", occupation_title="Information Security Analysts",
                source="test", education=[], detailed_work_activities=[], skills=[], knowledge=[],
                tasks=[], technology_skills=[])
    base.update(sections)
    return OccupationProfile(**base)


ANALYST = profile(
    skills=[Skill("Critical Thinking", "", 78), Skill("Programming", "", 50), Skill("Speaking", "", 66)],
    knowledge=[Knowledge("Public Safety and Security", "", 88), Knowledge("Telecommunications", "", 70),
               Knowledge("Mathematics", "", 55)],
    tasks=[Task("Monitor network traffic and security alerts for intrusions.", 87, "Core"),
           Task("Perform vulnerability assessments and penetration testing.", 74, "Core")],
    detailed_work_activities=[WorkActivity("Configure firewalls and VPN devices.")],
    technology_skills=[
        TechnologyCategory("Network security or virtual private network VPN equipment software",
                           [TechnologyExample("Wireshark", True), TechnologyExample("Some Obscure Tool", False)]),
        TechnologyCategory("Intrusion detection software", [TechnologyExample("Snort", False)]),
        TechnologyCategory("Transaction security and virus protection software", []),
    ],
)


class OnetImportTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()

    def test_requirements_come_from_the_profile(self):
        reqs, unmapped = requirements_from_profile(ANALYST, self.catalog, max_requirements=20)
        by_id = {r["skillId"]: r for r in reqs}
        # O*NET elements through ELEMENT_MAP
        self.assertEqual(by_id["cybersecurity"]["importance"], 5)
        self.assertIn("problem-solving", by_id)
        self.assertIn("networking", by_id)
        # tasks, activities and technology examples
        self.assertIn("security-monitoring", by_id)
        self.assertIn("penetration-testing", by_id)
        self.assertIn("vulnerability-management", by_id)
        self.assertTrue(any("Wireshark" in b for b in by_id["network-security"]["basis"]))
        # category title only (no example) still counts
        self.assertTrue(any("virus protection" in b for b in by_id["cybersecurity"]["basis"]))
        # nothing outside the profile
        self.assertNotIn("bookkeeping", by_id)
        # unmapped items are reported, low-importance ones dropped
        self.assertIn("Mathematics", unmapped["knowledge"])
        self.assertIn("Programming", unmapped["skill"])
        self.assertIn("Some Obscure Tool", unmapped["technology"])
        for r in reqs:
            self.assertTrue(1 <= r["importance"] <= 5 and 2 <= r["level"] <= 4, r)

    def test_requirements_are_capped_and_sorted(self):
        reqs, _ = requirements_from_profile(ANALYST, self.catalog, max_requirements=4)
        self.assertEqual(len(reqs), 4)
        keys = [(-r["importance"], -r["level"], -r["score"]) for r in reqs]
        self.assertEqual(keys, sorted(keys))

    def test_unrated_items_still_count(self):
        unrated = profile(
            knowledge=[Knowledge("Public Safety and Security", "", None)],
            tasks=[Task("Monitor network traffic and security alerts for intrusions.", None, None),
                   Task("Perform penetration testing of networks.", None, None)],
        )
        reqs, _ = requirements_from_profile(unrated, self.catalog)
        by_id = {r["skillId"]: r for r in reqs}
        self.assertIn("cybersecurity", by_id)
        self.assertTrue(any("not rated" in b for b in by_id["cybersecurity"]["basis"]))
        self.assertIn("penetration-testing", by_id)

    def test_too_few_matches_is_an_error(self):
        with self.assertRaises(ValueError):
            role_from_profile({"id": "x", "onetCode": "15-1212.00"},
                              profile(skills=[Skill("Speaking", "", 70)]), self.catalog)

    def test_script_builds_a_loadable_roles_file(self):
        path = Path(__file__).resolve().parent.parent / "scripts" / "build_roles_from_onet.py"
        spec = importlib.util.spec_from_file_location("build_roles", path)
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)

        class FakeEngine:
            def get_occupation_profile(self, code):
                return profile(soc_code=code, skills=ANALYST.skills, knowledge=ANALYST.knowledge,
                               tasks=ANALYST.tasks, technology_skills=ANALYST.technology_skills)

        config = json.loads((DATA_DIR / "target_occupations.json").read_text())
        document, report = script.build(FakeEngine(), config, self.catalog)
        script.check(document, self.catalog)  # raises if roles.json would not load
        self.assertEqual(len(document["roles"]), len(config["occupations"]))
        self.assertEqual(document["focus"]["name"], "Cybersecurity")
        self.assertEqual(document["roles"][0]["aliases"], config["occupations"][0]["aliases"])
        self.assertIn("technology", report[document["roles"][0]["id"]])


if __name__ == "__main__":
    unittest.main()
