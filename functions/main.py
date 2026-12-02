"""Authenticated Cloud Functions that read a resume and save what they find.

Resumes are never stored. The web app sends the file (or pasted text) inside
the ``get_resume_dashboard`` request; it is read in memory, checked, analysed,
and dropped when the request ends. Only the results are saved, under
``users/<uid>/resumeAnalysis``: the skills found (with the short lines they
were found in), education, the resume check and the file's name and length.
"""

import logging
import re
import time
import uuid

from firebase_admin import db, initialize_app
from firebase_functions import https_fn
from firebase_functions.options import MemoryOption, set_global_options

from skillpath.catalog import load_catalog
from skillpath.education import degree_names, extract_education
from skillpath.extraction import (
    apply_level_overrides,
    extract_skills,
    get_default_tagger,
)
from skillpath.occupations import detect_occupations
from skillpath.resume_check import NOT_RESUME, check_resume
from skillpath.resume_input import ResumeInputError, read_resume
from skillpath.text_extract import clean_text

PROJECT_ID = "mynotes-ae8c6"
DATABASE_URL = "https://mynotes-ae8c6-default-rtdb.firebaseio.com"
# Resumes aren't stored here any more; the bucket is only used to delete
# files an older version left behind when a user deletes their account.
STORAGE_BUCKET = "mynotes-ae8c6.firebasestorage.app"

# Keys an older version of the app used to keep the resume itself (a pointer
# to the Storage file, or the pasted text). They are cleared whenever results
# are saved, so no copy of a resume is left in the database.
LEGACY_RESUME_KEYS = ("resumePath", "resumeFileName", "resumeContentType", "resumeText")

set_global_options(max_instances=10)
initialize_app(
    options={
        "projectId": PROJECT_ID,
        "databaseURL": DATABASE_URL,
        "storageBucket": STORAGE_BUCKET,
    }
)

# Imported after initialize_app() so these handlers share the configured app.
# Firebase deploys the functions that main.py exposes, so they're imported here.
# pylint: disable=wrong-import-position,unused-import
from account import delete_my_account  # noqa: E402,F401
from target_job import list_target_roles, select_target_role  # noqa: E402,F401

# pylint: enable=wrong-import-position,unused-import


def _require_uid(request: https_fn.CallableRequest) -> str:
    """Return the caller's UID, or refuse the request if they aren't signed in."""
    if request.auth is None:
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.UNAUTHENTICATED,
            message="Please sign in first.",
        )
    return request.auth.uid


def _load_level_overrides(uid):
    """Return the skill levels the user set themselves ({skillId: level}).

    Written by the Skills page to ``users/<uid>/skillLevels``. A read failure
    only means estimates are shown, so it is logged rather than raised.
    """
    try:
        overrides = db.reference(f"users/{uid}/skillLevels").get()
    except Exception:  # pylint: disable=broad-exception-caught
        logging.exception("Could not read skill level overrides.")
        return {}
    return overrides if isinstance(overrides, dict) else {}


# Only reads saved results, so the default memory is enough.
@https_fn.on_call()
def identify_resume_skills(request: https_fn.CallableRequest):
    """Return the skills saved from the caller's last resume.

    The resume itself isn't kept, so this reads the saved results; a new
    resume is analysed by ``get_resume_dashboard``. Levels the user set on
    the Skills page (``users/<uid>/skillLevels``) replace the estimates.

    Args:
        request: The Firebase callable request, including authentication data.

    Returns:
        A mapping with success status and the identified skills, each with
        ``skillId``, ``name``, ``category``, ``level`` (0-5, the user's own
        value if they set one), ``estimatedLevel``, ``userSet``,
        ``levelReasons`` (how the estimate was made), ``evidence`` and
        ``confidence``. Also ``unmapped``: up to 15 phrases the models tagged
        as skills that are not in the catalog (``{text, count}``), and
        ``model``: which tagger ran.

    Raises:
        https_fn.HttpsError: If the caller is unauthenticated or no resume
            has been analysed yet.
    """
    uid = _require_uid(request)
    snapshot = _saved_dashboard(uid)
    return {
        "status": "success",
        "skills": apply_level_overrides(snapshot["skills"], _load_level_overrides(uid)),
        "unmapped": snapshot.get("unmapped", []),
        "model": snapshot.get("model", "taxonomy-only"),
    }


def _analyze_resume_text(file_name: str, resume_text: str) -> dict:
    """Rule-based summary of the resume: keyword skills, degrees, years of experience, past jobs."""
    skills_catalog = {
        "Bookkeeping": ["bookkeeping", "bookkeeper"],
        "Accounting": ["accounting"],
        "QuickBooks": ["quickbooks"],
        "Microsoft 365": ["microsoft 365", "office 365"],
        "Microsoft Excel": ["excel", "spreadsheets"],
        "Financial Analysis": ["financial analysis", "financial data analysis"],
        "Data Entry": ["data entry"],
        "Administrative Support": [
            "administrative assistant",
            "administrative skills",
        ],
        "Payroll": ["payroll"],
        "Budgeting": ["budgeting", "budget management"],
        "Project Management": ["project management"],
        "Customer Service": ["customer service"],
        "Python": ["python"],
        "JavaScript": ["javascript"],
        "SQL": ["sql"],
        "Cybersecurity": ["cybersecurity", "cyber security"],
        "Data Analysis": ["data analysis", "data analytics"],
        "Leadership": ["leadership"],
        "Training": ["trained", "training"],
        "Communication": ["communication"],
        "Spanish": ["spanish"],
    }

    def contains_keyword(keyword):
        """Return whether a case-insensitive whole-word match exists."""
        return re.search(
            r"(?<!\w)" + re.escape(keyword) + r"(?!\w)",
            resume_text,
            flags=re.IGNORECASE,
        )

    identified_skills = [
        skill
        for skill, keywords in skills_catalog.items()
        if any(contains_keyword(keyword) for keyword in keywords)
    ]

    # One record per degree (field, school, dates), read from the Education
    # section when there is one; the summary list is built from the same records.
    education_details = extract_education(resume_text)
    education = degree_names(education_details)

    experience_match = re.search(
        r"\b(\d{1,2})\s*\+?\s*years?\s+(?:of\s+)?experience\b",
        resume_text,
        re.IGNORECASE,
    )
    years_experience = (
        int(experience_match.group(1)) if experience_match else None
    )

    # Target jobs from roles.json (their titles and aliases) mentioned in the resume.
    possible_occupations = detect_occupations(resume_text, load_catalog())

    return {
        "status": "success",
        "analysisType": "rule-based",
        "fileName": file_name,
        "skills": identified_skills,
        "education": education,
        "educationDetails": education_details,
        "yearsExperience": years_experience,
        "possibleOccupations": possible_occupations,
        "skillsCount": len(identified_skills),
    }


# Increment this when the saved dashboard shape or extraction logic changes.
# Version 1 also saved the full resume text; version 2 saves only results.
DASHBOARD_CACHE_VERSION = 2


def _not_found() -> https_fn.HttpsError:
    """The error for "nothing analysed yet": the web app sends the user to the upload page."""
    return https_fn.HttpsError(
        code=https_fn.FunctionsErrorCode.NOT_FOUND,
        message="No resume has been read yet. Upload your resume to find your skills.",
    )


def _not_a_resume_error(check: dict) -> https_fn.HttpsError:
    """Stop before the skill reader runs, saying why; the learner can override."""
    reasons = " ".join(check["reasons"])
    return https_fn.HttpsError(
        code=https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
        message=f"This doesn't look like a resume. {reasons}".strip(),
        details={
            "reason": "not_a_resume",
            "reasons": check["reasons"],
            "score": check["score"],
        },
    )


def _is_current(saved) -> bool:
    """Whether saved results have the current shape (and so contain no resume text)."""
    return (
        isinstance(saved, dict)
        and saved.get("cacheVersion") == DASHBOARD_CACHE_VERSION
        and isinstance(saved.get("skills", []), list)
        and isinstance(saved.get("source"), dict)
        and isinstance(saved.get("analysis"), dict)
    )


def _without_resume_text(saved: dict) -> dict:
    """Turn version-1 results into version 2 by dropping the copy of the resume text."""
    old_text = saved.get("text") if isinstance(saved.get("text"), dict) else {}
    upgraded = {key: value for key, value in saved.items() if key != "text"}
    upgraded["cacheVersion"] = DASHBOARD_CACHE_VERSION
    if not isinstance(upgraded.get("skills"), list):
        upgraded["skills"] = []
    upgraded["source"] = {
        "fileName": old_text.get("fileName") or "resume",
        "characterCount": old_text.get("characterCount") or 0,
    }
    return upgraded


def _save_results(uid: str, snapshot: dict) -> None:
    """Save the results and clear any resume an older app version left behind.

    One multi-path update, so the results and the cleanup land together.
    Admin SDK: the database rules only let the client delete these keys.
    """
    updates = dict.fromkeys(LEGACY_RESUME_KEYS)
    updates["resumeAnalysis"] = snapshot
    updates["resumeRevision"] = snapshot.get("resumeRevision") or uuid.uuid4().hex
    db.reference(f"users/{uid}").update(updates)


def _saved_dashboard(uid: str) -> dict:
    """Return the saved results, upgrading old ones that still hold resume text.

    Raises:
        https_fn.HttpsError: NOT_FOUND if no resume has been analysed.
    """
    saved = db.reference(f"users/{uid}/resumeAnalysis").get()
    if _is_current(saved):
        saved["skills"] = saved.get("skills") or []
        return saved
    # Results from version 1 still contain the resume text: drop it and keep the rest.
    if isinstance(saved, dict) and isinstance(saved.get("analysis"), dict):
        upgraded = _without_resume_text(saved)
        _save_results(uid, upgraded)
        return upgraded
    # Nothing usable: also clear any resume text an older version stored.
    db.reference(f"users/{uid}").update(dict.fromkeys(LEGACY_RESUME_KEYS))
    raise _not_found()


def _resume_from_request(payload) -> tuple[str, str]:
    """Read the resume sent with the request, turning problems into user-facing errors."""
    try:
        return read_resume(payload)
    except ResumeInputError as error:
        # Only the reason is logged, never the resume.
        logging.info("Resume not readable: %s", error)
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            message=str(error),
        ) from error
    except Exception as error:
        logging.exception("Reading the resume failed.")
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.INTERNAL,
            message="We couldn't read that file. Try again, or paste your resume.",
        ) from error


def _analyze_new_resume(uid: str, payload, accept_non_resume: bool) -> dict:
    """Check and analyse the resume in ``payload``, save the results and return them.

    Before the (expensive) skill reader runs, the text is checked to see if it
    looks like a resume. A clear "not a resume" stops here with the reasons,
    unless ``accept_non_resume`` is set because the learner chose to continue
    (the web app then sends the same file again).
    """
    file_name, resume_text = _resume_from_request(payload)
    catalog = load_catalog()
    check = check_resume(resume_text, catalog)
    if check["verdict"] == NOT_RESUME and not accept_non_resume:
        logging.info("Upload doesn't look like a resume (score %s).", check["score"])
        raise _not_a_resume_error(check)

    revision_ref = db.reference(f"users/{uid}/resumeRevision")
    revision_before = revision_ref.get()
    try:
        extracted = extract_skills(clean_text(resume_text), catalog, get_default_tagger())
    except Exception as error:
        logging.exception("Skill extraction failed.")
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.INTERNAL,
            message="Skill identification failed.",
        ) from error

    # Another upload finished while this one was being read: keep the newer one.
    if revision_ref.get() != revision_before:
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.ABORTED,
            message="A newer resume was added while this one was being read.",
        )

    snapshot = {
        "cacheVersion": DASHBOARD_CACHE_VERSION,
        "resumeRevision": uuid.uuid4().hex,
        "generatedAt": int(time.time() * 1000),
        # What was read, but not the text itself.
        "source": {"fileName": file_name, "characterCount": len(resume_text)},
        "skills": extracted["skills"],  # raw estimates; user overrides applied on read
        "unmapped": extracted.get("unmapped", []),
        "model": extracted.get("model", "taxonomy-only"),
        "analysis": _analyze_resume_text(file_name, resume_text),
        # How much the text looked like a resume, and whether the learner
        # chose to continue after a "not a resume" result.
        "resumeCheck": {
            "verdict": check["verdict"],
            "score": check["score"],
            "reasons": check["reasons"],
            "accepted": check["verdict"] == NOT_RESUME and accept_non_resume,
        },
    }
    _save_results(uid, snapshot)
    return snapshot


# Loads two BERT models (about 430 MB each), so it needs far more than the
# default 256 MB. One request per instance keeps a single model copy per request.
@https_fn.on_call(
    memory=MemoryOption.GB_4,
    cpu=2,
    concurrency=1,
    timeout_sec=300,
)
def get_resume_dashboard(request: https_fn.CallableRequest):
    """Analyse a new resume, or return the results saved from the last one.

    data = {resume?: {fileName, file} | {text}, acceptNonResume?: bool}

    - With ``resume``: the file (base64) or pasted text is read in memory,
      checked, analysed and its results saved. The resume itself is not kept.
    - Without it: the saved results are returned (NOT_FOUND if there are none).

    acceptNonResume=true means the learner saw "This doesn't look like a
    resume" and chose to continue with the same document.
    """
    uid = _require_uid(request)
    data = request.data if isinstance(request.data, dict) else {}
    if "resume" in data:
        snapshot = _analyze_new_resume(
            uid, data["resume"], accept_non_resume=data.get("acceptNonResume") is True
        )
        cached = False
    else:
        snapshot = _saved_dashboard(uid)
        cached = True
    return {
        "status": "success",
        **snapshot,
        "skills": apply_level_overrides(snapshot["skills"], _load_level_overrides(uid)),
        "cached": cached,
    }
