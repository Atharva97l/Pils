"""Schema and PostgreSQL-backed API regression tests for learner profiles."""

import sys
import unittest
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.core.auth import get_current_user_id  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.connection import engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.learner_profile import LearnerProfile  # noqa: E402,F401
from app.schemas.learner_profile import (  # noqa: E402
    LearnerPreferences,
    LearnerProfilePatch,
    LearnerProfilePut,
)


class LearnerProfileSchemaTests(unittest.TestCase):
    def test_supported_preferences_are_accepted(self) -> None:
        preferences = LearnerPreferences.model_validate({
            "explanation_depth": "detailed",
            "learning_pace": "steady",
            "content_formats": ["text", "examples"],
        })
        self.assertEqual(preferences.explanation_depth, "detailed")
        self.assertEqual(preferences.content_formats, ["text", "examples"])

    def test_unknown_unbounded_preferences_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            LearnerPreferences.model_validate({"arbitrary": "value"})

    def test_invalid_values_duplicates_and_oversized_lists_are_rejected(self) -> None:
        for payload in (
            {"explanation_depth": "extreme"},
            {"content_formats": ["text", "text"]},
            {"content_formats": ["text", "video", "audio", "interactive", "examples", "text"]},
        ):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                LearnerPreferences.model_validate(payload)

    def test_put_and_patch_do_not_accept_owner_identity(self) -> None:
        with self.assertRaises(ValueError):
            LearnerProfilePut.model_validate({"user_id": str(uuid4())})
        with self.assertRaises(ValueError):
            LearnerProfilePatch.model_validate({"user_id": str(uuid4())})


class LearnerProfileApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.connection = engine.connect()
        cls.outer_transaction = cls.connection.begin()
        auth_users = Base.metadata.tables["auth.users"]
        cls.owner_id = cls.connection.scalar(select(auth_users.c.id).limit(1))
        if cls.owner_id is None:
            cls.outer_transaction.rollback()
            cls.connection.close()
            raise unittest.SkipTest("No Supabase Auth user exists for the database integration test")

        def test_db_dependency():
            session = Session(bind=cls.connection, join_transaction_mode="create_savepoint")
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_current_user_id] = lambda: cls.owner_id
        app.dependency_overrides[get_db] = test_db_dependency
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        app.dependency_overrides.clear()
        if getattr(cls, "connection", None) is not None:
            if cls.outer_transaction.is_active:
                cls.outer_transaction.rollback()
            cls.connection.close()

    def test_profile_crud_persistence_validation_and_owner_isolation(self) -> None:
        created = self.client.put(
            "/api/learner/profile",
            json={
                "background": "  Temporary profile test  ",
                "experience_level": "intermediate",
                "preferences": {
                    "explanation_depth": "detailed",
                    "learning_pace": "steady",
                    "content_formats": ["text", "examples"],
                },
            },
        )
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["background"], "Temporary profile test")
        self.assertEqual(created.json()["user_id"], str(self.owner_id))

        # A fresh request gets a fresh ORM session, exercising persisted reads.
        retrieved = self.client.get("/api/learner/profile")
        self.assertEqual(retrieved.status_code, 200)
        self.assertEqual(retrieved.json()["preferences"]["explanation_depth"], "detailed")

        patched = self.client.patch(
            "/api/learner/profile",
            json={"preferences": {"learning_pace": "relaxed", "content_formats": ["video"]}},
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["preferences"]["explanation_depth"], "detailed")
        self.assertEqual(patched.json()["preferences"]["learning_pace"], "relaxed")
        self.assertEqual(patched.json()["preferences"]["content_formats"], ["video"])

        refreshed = self.client.get("/api/learner/profile")
        self.assertEqual(refreshed.status_code, 200)
        self.assertEqual(refreshed.json()["preferences"]["learning_pace"], "relaxed")

        for invalid_payload in (
            {"preferences": {"explanation_depth": "unlimited"}},
            {"preferences": {"extra_setting": "value"}},
            {"preferences": {"content_formats": ["text", "text"]}},
            {"preferences": {"content_formats": ["text", "video", "audio", "interactive", "examples", "text"]}},
        ):
            with self.subTest(invalid_payload=invalid_payload):
                self.assertEqual(
                    self.client.put("/api/learner/profile", json=invalid_payload).status_code,
                    422,
                )

        # Profile routes have no user-id selector. A second identity sees its own
        # empty representation, and cannot choose the owner's row in the body.
        other_user_id = uuid4()
        app.dependency_overrides[get_current_user_id] = lambda: other_user_id
        other_profile = self.client.get("/api/learner/profile")
        self.assertEqual(other_profile.status_code, 200)
        self.assertIsNone(other_profile.json()["background"])
        self.assertNotEqual(other_profile.json()["user_id"], str(self.owner_id))
        self.assertEqual(
            self.client.patch(
                "/api/learner/profile",
                json={"user_id": str(self.owner_id), "background": "Should not write"},
            ).status_code,
            422,
        )

    def test_unauthenticated_profile_requests_return_401(self) -> None:
        app.dependency_overrides.pop(get_current_user_id, None)
        unauthenticated_client = TestClient(app)
        self.assertEqual(unauthenticated_client.get("/api/learner/profile").status_code, 401)
        self.assertEqual(
            unauthenticated_client.put("/api/learner/profile", json={}).status_code,
            401,
        )
        app.dependency_overrides[get_current_user_id] = lambda: self.owner_id


if __name__ == "__main__":
    unittest.main()
