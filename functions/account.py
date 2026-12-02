"""Callable function behind "Delete account": removes everything SkillPath keeps about a user.

What a user has, and where:

- ``users/<uid>`` in the Realtime Database: name, email, phone, the results
  read from their resume, skill levels, target role, pathways and progress.
- Storage files an older version of the app created (resumes and profile
  pictures). The current app doesn't store files, but old ones may remain.
- Their Firebase Authentication account (the login itself).

The data goes first and the login last, so a failure part-way leaves the
user able to sign in and try again. Each step is safe to repeat.

main.py imports this module *after* initialize_app(), because it uses the
database URL and Storage bucket configured there.
"""
from __future__ import annotations

import logging
import time

from firebase_admin import auth, db, storage
from firebase_functions import https_fn

# Deleting an account needs a fresh sign-in, so a session left open on a
# shared computer can't be used to delete it.
MAX_SIGN_IN_AGE_SECONDS = 5 * 60

log = logging.getLogger(__name__)


def _storage_paths(uid: str) -> tuple[list[str], list[str]]:
    """Storage objects that may belong to ``uid``: exact names, and folder prefixes."""
    exact = [f"resume/{uid}", f"images/{uid}"]
    folders = [f"resumes/{uid}/"]  # the trailing slash keeps other users' files out
    return exact, folders


def delete_user_files(uid: str) -> int:
    """Delete every Storage file that belongs to ``uid`` and return how many there were."""
    bucket = storage.bucket()
    exact, folders = _storage_paths(uid)
    blobs = [blob for blob in (bucket.get_blob(name) for name in exact) if blob is not None]
    for folder in folders:
        blobs.extend(bucket.list_blobs(prefix=folder))
    for blob in blobs:
        blob.delete()
    return len(blobs)


def _signed_in_recently(request: https_fn.CallableRequest) -> bool:
    """Whether the caller signed in (or confirmed their password) in the last few minutes."""
    token = getattr(request.auth, "token", None) or {}
    auth_time = token.get("auth_time")
    if not isinstance(auth_time, (int, float)):
        return False
    return time.time() - auth_time <= MAX_SIGN_IN_AGE_SECONDS


def _delete_login(uid: str) -> None:
    """Delete the Authentication account; one that's already gone counts as done."""
    try:
        auth.delete_user(uid)
    except auth.UserNotFoundError:
        log.info("The login was already deleted.")


@https_fn.on_call()
def delete_my_account(request: https_fn.CallableRequest) -> dict:
    """Delete the caller's data, files and login.

    The caller must have signed in within the last five minutes; the web app
    asks for their password (or Google sign-in) again just before calling.

    Returns:
        ``{"status": "success", "filesDeleted": n}``

    Raises:
        https_fn.HttpsError: UNAUTHENTICATED if not signed in,
            FAILED_PRECONDITION (reason ``requires_recent_login``) if the
            sign-in is too old, INTERNAL if a step fails (safe to retry).
    """
    if request.auth is None or not request.auth.uid:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED, "Please sign in first."
        )
    if not _signed_in_recently(request):
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            "Confirm it's you by signing in again, then delete your account.",
            details={"reason": "requires_recent_login"},
        )

    uid = request.auth.uid
    try:
        files = delete_user_files(uid)
        db.reference(f"users/{uid}").delete()
        _delete_login(uid)
    except Exception as error:
        log.exception("Deleting an account failed part-way.")
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INTERNAL,
            "Your account couldn't be fully deleted. Try again.",
        ) from error

    log.info("Deleted an account and %d stored file(s).", files)
    return {"status": "success", "filesDeleted": files}
