"""Tests for the "does this look like a resume?" check (skillpath/resume_check.py)."""
import unittest

from skillpath.catalog import load_catalog
from skillpath.resume_check import NOT_RESUME, RESUME, check_resume

# Sample documents. The three resumes should pass, the summary may be "unsure",
# and the rest should be rejected.
IT_RESUME = """Jordan Rivera
jordan.rivera@example.com | +1 555 010 2030 | linkedin.com/in/jordanrivera

Experience
IT Support Specialist, Riverside Health Network, Jan 2021 - Present
- Managed Active Directory accounts and firewall rules for 4 clinics.
- Wrote Python scripts to automate onboarding; built SQL reports for managers.
- Monitored alerts in Splunk and escalated security incidents.
Help Desk Technician, CityTech, 2019 - 2021
- Customer service for 400 users; basic Linux administration.

Education
B.S. in Information Technology, State University, 2019

Skills
Python, SQL, Linux, Networking, Git
"""

STUDENT_RESUME = """Amira Haddad
amira.haddad@example.com

Education
B.Sc. Computer Science (expected 2026), City College

Projects
- Built a React and Node.js web app for a student club, deployed on AWS.
- Wrote Python scripts to analyze survey data with SQL.

Skills
JavaScript, React, Python, SQL, Git
"""

SPANISH_CV = """Lucía Fernández
lucia.fernandez@example.com

Experiencia laboral
Analista de datos, Banco Sol, 2020 - actualidad
- Informes en SQL y Power BI; automatización con Python.

Educación
Grado en Estadística, Universidad de Sevilla, 2015 - 2019

Habilidades
SQL, Python, Power BI, Excel
"""

PASTED_SUMMARY = """I have worked in IT support for four years. I manage Active Directory
accounts, troubleshoot networking problems, write Python scripts to automate
tasks and build SQL reports. I also monitor security alerts in Splunk and want
to move into a security analyst role."""

RECIPE = """Grandma's apple pie

Ingredients: 6 apples, 200 g flour, 100 g butter, sugar, cinnamon.
Peel and slice the apples. Rub the butter into the flour until it looks like
breadcrumbs, add a little cold water and roll out the pastry. Fill with the
apples, sugar and cinnamon, cover and bake for 45 minutes at 190 degrees.
Serve warm with cream or ice cream. It keeps for three days in the fridge."""

ESSAY = " ".join(
    ["The history of the printing press shows how a single invention can change"
     " how ideas spread, how people learn to read, and how power is shared in a"
     " society over several centuries of slow and uneven change."] * 40
)

BOOK = ESSAY * 12  # far longer than any resume


class ResumeCheckTest(unittest.TestCase):
    """check_resume() tells resumes apart from other documents."""
    @classmethod
    def setUpClass(cls):
        """Load the catalog once; it is only read."""
        cls.catalog = load_catalog()

    def verdict(self, text):
        """Run the resume check on ``text``."""
        return check_resume(text, self.catalog)

    def test_real_resumes_pass(self):
        """Work, student and Spanish-language resumes all pass with no reasons."""
        for name, text in [("it", IT_RESUME), ("student", STUDENT_RESUME), ("spanish", SPANISH_CV)]:
            result = self.verdict(text)
            self.assertEqual(result["verdict"], RESUME, (name, result))
            self.assertEqual(result["reasons"], [])

    def test_pasted_summary_is_not_blocked(self):
        # The upload page invites a summary, so it must never be rejected outright.
        """A plain-text summary of experience is never rejected outright."""
        result = self.verdict(PASTED_SUMMARY)
        self.assertNotEqual(result["verdict"], NOT_RESUME, result)

    def test_non_resumes_are_caught_with_reasons(self):
        """A recipe, an essay and a book are rejected, each with reasons."""
        for name, text in [("recipe", RECIPE), ("essay", ESSAY), ("book", BOOK)]:
            result = self.verdict(text)
            self.assertEqual(result["verdict"], NOT_RESUME, (name, result))
            self.assertTrue(result["reasons"], name)

    def test_very_long_text_says_so(self):
        """Text far longer than a resume gets a reason that says so."""
        reasons = " ".join(self.verdict(BOOK)["reasons"])
        self.assertIn("much longer than a resume", reasons)

    def test_signals_are_reported(self):
        """The result shows which headings, dates and contact details were found."""
        signals = self.verdict(IT_RESUME)["signals"]
        self.assertTrue({"experience", "education", "skills"} <= set(signals["headings"]))
        self.assertGreaterEqual(signals["dates"], 2)
        self.assertTrue(signals["contact"])

    def test_empty_text(self):
        """Empty text is not a resume."""
        self.assertEqual(self.verdict("")["verdict"], NOT_RESUME)


if __name__ == "__main__":
    unittest.main()
