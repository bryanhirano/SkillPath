"""Small in-memory stand-ins for Firebase, so Cloud Functions can be tested offline.

Only the calls the functions make are implemented. ``fake_firebase()``
returns modules to put in ``sys.modules`` before importing main.py, and
``import_main()`` does that for one test.
"""
import copy
import importlib
import sys
import types
from unittest.mock import patch


class FakeDatabase:  # pylint: disable=too-few-public-methods
    """Just enough of the Realtime Database for main.py: get() and update()."""

    def __init__(self, data=None):
        self.data = data or {}

    def reference(self, path):
        """A reference to ``path`` (slash-separated) in this fake database."""
        return FakeReference(self, [p for p in path.split("/") if p])


class FakeReference:
    """A path in FakeDatabase."""

    def __init__(self, database, keys):
        self.database = database
        self.keys = keys

    def get(self):
        """A copy of the value at this path, or None."""
        node = self.database.data
        for key in self.keys:
            if not isinstance(node, dict) or key not in node:
                return None
            node = node[key]
        return copy.deepcopy(node)

    def update(self, values):
        """Set each child; None deletes it, like the real database."""
        node = self.database.data
        for key in self.keys:
            node = node.setdefault(key, {})
        for key, value in values.items():
            if value is None:
                node.pop(key, None)
            else:
                node[key] = copy.deepcopy(value)

    def delete(self):
        """Remove this path and everything under it."""
        parent = self.database.data
        for key in self.keys[:-1]:
            parent = parent.get(key, {})
        parent.pop(self.keys[-1], None)


class FakeHttpsError(Exception):
    """Stands in for firebase_functions.https_fn.HttpsError."""

    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.details = details


class FakeBlob:  # pylint: disable=too-few-public-methods
    """A Storage object that can only be deleted."""

    def __init__(self, bucket, name):
        self.bucket = bucket
        self.name = name

    def delete(self):
        """Remove the object from its bucket."""
        self.bucket.files.discard(self.name)


class FakeBucket:
    """A Storage bucket holding a set of object names."""

    def __init__(self, names=()):
        self.files = set(names)

    def get_blob(self, name):
        """The object called ``name``, or None."""
        return FakeBlob(self, name) if name in self.files else None

    def list_blobs(self, prefix=""):
        """Every object whose name starts with ``prefix``."""
        return [FakeBlob(self, n) for n in sorted(self.files) if n.startswith(prefix)]


class FakeUserNotFoundError(Exception):
    """Stands in for firebase_admin.auth.UserNotFoundError."""


class FakeAuth:  # pylint: disable=too-few-public-methods
    """Firebase Authentication accounts, by UID."""

    UserNotFoundError = FakeUserNotFoundError

    def __init__(self, uids=()):
        self.uids = set(uids)

    def delete_user(self, uid):
        """Delete an account; a missing one raises UserNotFoundError."""
        if uid not in self.uids:
            raise FakeUserNotFoundError(uid)
        self.uids.remove(uid)


def fake_firebase(database, bucket=None, accounts=None):
    """Fake firebase_admin and firebase_functions modules backed by the given fakes."""
    bucket = bucket or FakeBucket()
    storage = types.ModuleType("firebase_admin.storage")
    storage.bucket = lambda _name=None: bucket

    admin = types.ModuleType("firebase_admin")
    admin.db = database
    admin.auth = accounts or FakeAuth()
    admin.storage = storage
    admin.initialize_app = lambda **_kwargs: None

    https_fn = types.ModuleType("firebase_functions.https_fn")
    https_fn.HttpsError = FakeHttpsError
    https_fn.FunctionsErrorCode = types.SimpleNamespace(
        UNAUTHENTICATED="unauthenticated",
        NOT_FOUND="not-found",
        INVALID_ARGUMENT="invalid-argument",
        FAILED_PRECONDITION="failed-precondition",
        INTERNAL="internal",
        ABORTED="aborted",
    )
    https_fn.CallableRequest = object
    https_fn.on_call = lambda **_kwargs: (lambda handler: handler)

    options = types.ModuleType("firebase_functions.options")
    options.MemoryOption = types.SimpleNamespace(GB_1="1GB", GB_2="2GB", GB_4="4GB")
    options.set_global_options = lambda **_kwargs: None

    functions = types.ModuleType("firebase_functions")
    functions.https_fn = https_fn
    functions.options = options
    return {
        "firebase_admin": admin,
        "firebase_admin.db": database,
        "firebase_admin.auth": admin.auth,
        "firebase_admin.storage": storage,
        "firebase_functions": functions,
        "firebase_functions.https_fn": https_fn,
        "firebase_functions.options": options,
    }


def request(uid, data, token=None):
    """A callable request from a signed-in user (``token`` holds ID-token claims)."""
    return types.SimpleNamespace(
        auth=types.SimpleNamespace(uid=uid, token=token or {}), data=data
    )


def import_main(test, modules):
    """Import a fresh main.py against fake Firebase ``modules``, undone after ``test``.

    BERT is switched off so only the catalog matcher runs.
    """
    for patcher in (
        patch.dict(sys.modules, modules),
        patch.dict("os.environ", {"SKILLPATH_NER": "off"}),
    ):
        patcher.start()
        test.addCleanup(patcher.stop)
    for name in ("main", "target_job", "account"):
        sys.modules.pop(name, None)
        test.addCleanup(sys.modules.pop, name, None)
    return importlib.import_module("main")
