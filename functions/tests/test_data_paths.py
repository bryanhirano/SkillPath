"""Checks that the data files are where the code expects them."""
import unittest

from skillpath.catalog import load_catalog
from skillpath.engine import ENGINE_VERSION, analyze
from skillpath.onet_job_profiler import CSV_PATH, JobEngine


class DataPathTests(unittest.TestCase):
    """The bundled data files load from their expected paths."""
    def test_real_catalog_loads(self):
        """load_catalog() finds and loads the shipped catalog."""
        catalog = load_catalog()
        self.assertIn("information-security-analyst", catalog.roles)

    def test_role_onet_codes_exist_in_occupation_csv(self):
        """Every role's O*NET code is in the bundled occupation CSV."""
        self.assertTrue(CSV_PATH.exists(), CSV_PATH)
        engine = JobEngine()
        for role in load_catalog().roles.values():
            if role.onet_code:
                # The title lookup is private; it is the simplest way to ask
                # "is this code in the CSV?".
                title = engine._get_occupation_title(  # pylint: disable=protected-access
                    role.onet_code
                )
                self.assertIsNotNone(title, role.id)


class CatalogContentTests(unittest.TestCase):
    """The shipped catalog is complete enough to build useful pathways."""

    def test_every_required_skill_has_a_resource(self):
        """Each skill a role needs has at least one course, guide or book besides the project."""
        catalog = load_catalog()
        covered = {skill for resource in catalog.resources for skill in resource.skills}
        required = {q.skill_id for role in catalog.roles.values() for q in role.requirements}
        self.assertEqual(sorted(required - covered), [])

    def test_analyses_record_the_catalog_version(self):
        """Saved analyses carry the catalog fingerprint the web app compares against."""
        catalog = load_catalog()
        self.assertRegex(catalog.version, r"^[0-9a-f]{12}$")
        payload = {"skills": {"python": 2}, "target": {"roleId": "software-developer"}}
        self.assertEqual(
            analyze(payload, catalog)["catalogVersion"], f"{ENGINE_VERSION}+{catalog.version}"
        )

    def test_steps_include_all_their_resources(self):
        """No step is shorter than its project plus each course's part for its levels."""
        catalog = load_catalog()
        for role_id in catalog.roles:
            payload = {"skills": {"communication": 1}, "target": {"roleId": role_id}}
            for step in analyze(payload, catalog)["pathway"]["steps"]:
                with self.subTest(role=role_id, step=step["skillId"]):
                    project = [r for r in step["resources"] if r["format"] == "project"]
                    courses = [r for r in step["resources"] if r["format"] != "project"]
                    self.assertEqual(len(project), 1)
                    needed = project[0]["hours"] + sum(c["stepHours"] for c in courses)
                    self.assertGreaterEqual(step["hours"], round(needed))


if __name__ == "__main__":
    unittest.main()
