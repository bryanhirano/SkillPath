"""The delete_my_account function, with Firebase replaced by fakes (tests/fakes.py)."""
import time
import unittest

from tests.fakes import (
    FakeAuth,
    FakeBucket,
    FakeDatabase,
    FakeHttpsError,
    fake_firebase,
    import_main,
    request,
)

ME = "uid-me"
OTHER = "uid-me2"  # starts with ME, to check that prefixes don't reach other users


def fresh_token():
    """ID-token claims for someone who signed in a moment ago."""
    return {"auth_time": time.time() - 10}


class DeleteAccountTests(unittest.TestCase):
    """delete_my_account() removes the caller's data, files and login, and nobody else's."""

    def setUp(self):
        """Two users with data, old Storage files and logins."""
        self.database = FakeDatabase({"users": {
            ME: {"name": "Me", "resumeAnalysis": {"skills": []}, "skillLevels": {"sql": 3},
                 "analyses": {"a1": {"readiness": 40}}, "progress": {"a1": {"sql": 1}}},
            OTHER: {"name": "Someone else", "skillLevels": {"python": 2}},
        }})
        self.bucket = FakeBucket([
            f"resume/{ME}", f"images/{ME}", f"resumes/{ME}/cv.pdf",
            f"resume/{OTHER}", f"resumes/{OTHER}/cv.pdf",
        ])
        self.accounts = FakeAuth([ME, OTHER])
        self.main = import_main(self, fake_firebase(self.database, self.bucket, self.accounts))

    def delete(self, token):
        """Call the function as ME with the given token claims."""
        return self.main.delete_my_account(request(ME, {}, token))

    def test_everything_of_mine_is_deleted(self):
        """Database record, every old file and the login all go."""
        out = self.delete(fresh_token())
        self.assertEqual(out, {"status": "success", "filesDeleted": 3})
        self.assertNotIn(ME, self.database.data["users"])
        self.assertFalse(any(ME + "/" in f or f.endswith(ME) for f in self.bucket.files))
        self.assertNotIn(ME, self.accounts.uids)

    def test_other_users_are_untouched(self):
        """Another user's data, files and login are left alone."""
        self.delete(fresh_token())
        self.assertEqual(self.database.data["users"][OTHER]["name"], "Someone else")
        self.assertEqual(self.bucket.files, {f"resume/{OTHER}", f"resumes/{OTHER}/cv.pdf"})
        self.assertIn(OTHER, self.accounts.uids)

    def test_old_sign_in_must_be_confirmed_first(self):
        """A sign-in older than five minutes (or none recorded) deletes nothing."""
        for token in ({"auth_time": time.time() - 3600}, {}):
            with self.subTest(token=token):
                with self.assertRaises(FakeHttpsError) as ctx:
                    self.delete(token)
                self.assertEqual(ctx.exception.details["reason"], "requires_recent_login")
        self.assertIn(ME, self.database.data["users"])
        self.assertIn(ME, self.accounts.uids)

    def test_repeating_after_a_partial_delete_finishes_the_job(self):
        """If the login is already gone, the rest is still deleted without an error."""
        self.accounts.uids.discard(ME)
        out = self.delete(fresh_token())
        self.assertEqual(out["status"], "success")
        self.assertNotIn(ME, self.database.data["users"])

    def test_signed_out_callers_are_refused(self):
        """No auth means nothing is deleted."""
        anonymous = request(ME, {})
        anonymous.auth = None
        with self.assertRaises(FakeHttpsError) as ctx:
            self.main.delete_my_account(anonymous)
        self.assertEqual(ctx.exception.code, "unauthenticated")
        self.assertIn(ME, self.database.data["users"])


if __name__ == "__main__":
    unittest.main()
