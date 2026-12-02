"""The get_resume_dashboard function end to end, with Firebase replaced by fakes.

These tests check the privacy promise: a resume is read from the request,
only the results are saved, and nothing that could hold the resume (its text
or a pointer to a stored file) is left in the database.
"""
import json
import types
import unittest

from tests.fakes import FakeDatabase, FakeHttpsError, fake_firebase, import_main, request
from tests.test_resume_check import IT_RESUME, RECIPE


class ResumeFlowTests(unittest.TestCase):
    """get_resume_dashboard() with a fake database and the catalog matcher only."""

    def setUp(self):
        """Import main.py against a fresh fake database, with BERT switched off."""
        self.database = FakeDatabase()
        self.main = import_main(self, fake_firebase(self.database))

    def user(self):
        """Everything saved for the test user."""
        return self.database.data.get("users", {}).get("u1", {})

    def test_pasted_resume_saves_results_but_not_the_text(self):
        """The skills are saved; no part of the saved data contains the resume text."""
        out = self.main.get_resume_dashboard(request("u1", {"resume": {"text": IT_RESUME}}))
        self.assertEqual(out["status"], "success")
        self.assertFalse(out["cached"])
        self.assertIn("python", {s["skillId"] for s in out["skills"]})

        saved = self.user()["resumeAnalysis"]
        self.assertEqual(saved["source"], {"fileName": "Pasted resume",
                                           "characterCount": len(IT_RESUME.strip())})
        self.assertNotIn("text", saved)
        # The short lines each skill was found in are kept (they're shown as
        # "Where we saw this"), but not the resume as a whole or the contact details.
        everything = json.dumps(self.user())
        for private in ("jordan.rivera@example.com", "555 010 2030", "Jordan Rivera",
                        json.dumps(IT_RESUME.strip())[1:-1]):
            self.assertNotIn(private, everything)

    def test_saved_results_are_returned_without_a_resume(self):
        """A second call with no resume returns what was saved."""
        self.main.get_resume_dashboard(request("u1", {"resume": {"text": IT_RESUME}}))
        out = self.main.get_resume_dashboard(request("u1", {}))
        self.assertTrue(out["cached"])
        self.assertIn("python", {s["skillId"] for s in out["skills"]})

    def test_nothing_saved_is_not_found(self):
        """With no results yet, the caller is told to upload a resume."""
        with self.assertRaises(FakeHttpsError) as ctx:
            self.main.get_resume_dashboard(request("u1", {}))
        self.assertEqual(ctx.exception.code, "not-found")

    def test_not_a_resume_stops_until_the_learner_continues(self):
        """A recipe is refused with reasons and nothing saved, then accepted on request."""
        payload = {"resume": {"text": RECIPE}}
        with self.assertRaises(FakeHttpsError) as ctx:
            self.main.get_resume_dashboard(request("u1", payload))
        self.assertEqual(ctx.exception.details["reason"], "not_a_resume")
        self.assertNotIn("resumeAnalysis", self.user())

        out = self.main.get_resume_dashboard(request("u1", {**payload, "acceptNonResume": True}))
        self.assertTrue(out["resumeCheck"]["accepted"])

    def test_unreadable_file_is_an_invalid_argument(self):
        """A file that isn't a PDF or Word document is refused with a reason."""
        payload = {"resume": {"fileName": "x.pdf", "file": "aGVsbG8="}}  # "hello"
        with self.assertRaises(FakeHttpsError) as ctx:
            self.main.get_resume_dashboard(request("u1", payload))
        self.assertEqual(ctx.exception.code, "invalid-argument")

    def test_old_results_lose_the_resume_text(self):
        """Version-1 results (which held the full text) are upgraded in place."""
        self.database.data = {"users": {"u1": {
            "resumePath": "resume/u1",
            "resumeText": "old pasted resume",
            "resumeAnalysis": {
                "cacheVersion": 1,
                "resumeRevision": "r1",
                "text": {"fileName": "resume.pdf", "text": "FULL RESUME", "characterCount": 11},
                "skills": [{"skillId": "python", "name": "Python", "level": 3}],
                "analysis": {"education": []},
            },
        }}}
        out = self.main.get_resume_dashboard(request("u1", {}))
        self.assertEqual(out["source"], {"fileName": "resume.pdf", "characterCount": 11})
        self.assertNotIn("FULL RESUME", json.dumps(self.user()))
        for key in ("resumePath", "resumeText"):
            self.assertNotIn(key, self.user())
        self.assertEqual(self.user()["resumeAnalysis"]["cacheVersion"],
                         self.main.DASHBOARD_CACHE_VERSION)

    def test_signed_out_callers_are_refused(self):
        """No auth means no analysis."""
        anonymous = types.SimpleNamespace(auth=None, data={"resume": {"text": IT_RESUME}})
        with self.assertRaises(FakeHttpsError) as ctx:
            self.main.get_resume_dashboard(anonymous)
        self.assertEqual(ctx.exception.code, "unauthenticated")


if __name__ == "__main__":
    unittest.main()
