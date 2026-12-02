"""Checks that the data files are where the code expects them."""
import unittest

from skillpath.catalog import load_catalog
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


if __name__ == "__main__":
    unittest.main()
