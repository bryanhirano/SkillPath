"""Tests for the education details in the resume-analysis response."""

import unittest

from tests.fakes import FakeDatabase, fake_firebase, import_main, request

RESUME = """
EDUCATION
Bachelor of Science in Computer Science
University of Houston-Downtown
Expected December 2026

SKILLS
Python, SQL, JavaScript

EXPERIENCE
3 years of experience in technical support
"""


class ResumeIntegrationTests(unittest.TestCase):
    """get_resume_dashboard() returns and saves the education details."""

    def setUp(self):
        """Import main.py against an empty fake database."""
        self.database = FakeDatabase()
        self.main = import_main(self, fake_firebase(self.database))

    def test_analysis_returns_education_details(self):
        """A pasted resume gives the degree list and one detailed education record."""
        out = self.main.get_resume_dashboard(request("test-user", {"resume": {"text": RESUME}}))
        analysis = out["analysis"]
        self.assertEqual(analysis["status"], "success")
        self.assertEqual(analysis["education"], ["Bachelor's Degree"])

        details = analysis["educationDetails"]
        self.assertEqual(len(details), 1)
        self.assertEqual(details[0]["degree_level"], "bachelor")
        self.assertEqual(details[0]["field"], "Computer Science")
        self.assertEqual(details[0]["graduation_status"], "expected")
        self.assertEqual(details[0]["graduation_date"], "December 2026")

        saved = self.database.data["users"]["test-user"]["resumeAnalysis"]["analysis"]
        self.assertEqual(saved["educationDetails"], details)


if __name__ == "__main__":
    unittest.main()
