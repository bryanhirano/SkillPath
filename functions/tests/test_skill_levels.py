import unittest

from skillpath.catalog import load_catalog
from skillpath.extraction import apply_level_overrides, explain_level, extract_skills


class ExplainLevelTests(unittest.TestCase):
    def test_years_near_skill_raise_level_and_say_so(self):
        level, reasons = explain_level([("Built pivot tables in Excel for 4 years.", "Excel")])
        self.assertEqual(level, 4)
        self.assertIn("4 years", reasons[1])

    def test_strong_wording_adds_one(self):
        pairs = [("Led the close in Excel.", "Excel"), ("Excel daily.", "Excel"), ("Excel reports.", "Excel")]
        level, reasons = explain_level(pairs)
        self.assertEqual(level, 4)
        self.assertTrue(any("Strong wording" in r for r in reasons))

    def test_weak_wording_caps_at_beginner(self):
        level, reasons = explain_level([("Coursework in SQL for 6 years.", "SQL")])
        self.assertEqual(level, 2)
        self.assertIn("capped", reasons[-1])

    def test_extract_skills_returns_reasons(self):
        out = extract_skills("Bookkeeper. Led payroll processing for 3 years.", load_catalog())
        payroll = next(s for s in out["skills"] if s["skillId"] == "payroll")
        self.assertTrue(payroll["levelReasons"])


class OverrideTests(unittest.TestCase):
    rows = [
        {"skillId": "excel", "name": "Excel", "level": 3, "confidence": 0.9},
        {"skillId": "sql", "name": "SQL", "level": 2, "confidence": 0.9},
    ]

    def test_override_replaces_level_and_keeps_estimate(self):
        out = {r["skillId"]: r for r in apply_level_overrides(self.rows, {"sql": 5})}
        self.assertEqual(out["sql"]["level"], 5)
        self.assertEqual(out["sql"]["estimatedLevel"], 2)
        self.assertTrue(out["sql"]["userSet"])
        self.assertFalse(out["excel"]["userSet"])

    def test_zero_means_user_lacks_skill(self):
        out = {r["skillId"]: r for r in apply_level_overrides(self.rows, {"excel": 0})}
        self.assertEqual(out["excel"]["level"], 0)

    def test_invalid_overrides_ignored(self):
        for bad in ({"sql": 9}, {"sql": "5"}, {"sql": True}, None, "x"):
            out = {r["skillId"]: r for r in apply_level_overrides(self.rows, bad)}
            self.assertEqual(out["sql"]["level"], 2)

    def test_input_rows_not_mutated(self):
        apply_level_overrides(self.rows, {"sql": 5})
        self.assertEqual(self.rows[1]["level"], 2)


if __name__ == "__main__":
    unittest.main()
