"""PostgreSQL integration coverage for sessions and assembled learner context."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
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
from app.models.learning_goal import LearningGoal  # noqa: E402
from app.models.learning_session import LearningSession  # noqa: E402,F401
from app.models.learner_profile import LearnerProfile  # noqa: E402,F401


class LearningContextApiTests(unittest.TestCase):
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
        cls.other_id = uuid4()

        def test_db_dependency():
            session = Session(bind=cls.connection, join_transaction_mode="create_savepoint")
            try:
                yield session
            finally:
                session.close()

        cls.test_db_dependency = test_db_dependency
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

    def test_learning_history_crud_pagination_validation_and_isolation(self) -> None:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        first = self.client.post("/api/learning/sessions", json={
            "title": "Session integration test",
            "started_at": now.isoformat(),
            "summary": "Testing real persistence",
            "notes": "Temporary transaction-scoped data",
        })
        self.assertEqual(first.status_code, 201, first.text)
        session_id = first.json()["id"]
        self.assertEqual(first.json()["source"], "manual")

        second = self.client.post("/api/learning/sessions", json={
            "title": "Second test session",
            "started_at": (now - timedelta(days=1)).isoformat(),
        })
        self.assertEqual(second.status_code, 201, second.text)

        page = self.client.get("/api/learning/sessions?limit=1&offset=0")
        self.assertEqual(page.status_code, 200, page.text)
        self.assertEqual(len(page.json()["items"]), 1)
        self.assertTrue(page.json()["has_more"])

        retrieved = self.client.get(f"/api/learning/sessions/{session_id}")
        self.assertEqual(retrieved.status_code, 200)
        self.assertEqual(retrieved.json()["notes"], "Temporary transaction-scoped data")

        patched = self.client.patch(f"/api/learning/sessions/{session_id}", json={"title": "Updated test session"})
        self.assertEqual(patched.status_code, 200, patched.text)
        self.assertEqual(patched.json()["title"], "Updated test session")
        self.assertEqual(self.client.get(f"/api/learning/sessions/{session_id}").json()["title"], "Updated test session")

        invalid = self.client.post("/api/learning/sessions", json={
            "title": "Invalid dates", "started_at": now.isoformat(),
            "ended_at": (now - timedelta(hours=1)).isoformat(),
        })
        self.assertEqual(invalid.status_code, 422)
        spoofed = self.client.post("/api/learning/sessions", json={
            "title": "Spoofed", "started_at": now.isoformat(), "user_id": str(self.other_id),
        })
        self.assertEqual(spoofed.status_code, 422)
        oversized = self.client.post("/api/learning/sessions", json={
            "title": "Oversized", "started_at": now.isoformat(), "notes": "x" * 20001,
        })
        self.assertEqual(oversized.status_code, 422)

        app.dependency_overrides[get_current_user_id] = lambda: self.other_id
        self.assertEqual(self.client.get(f"/api/learning/sessions/{session_id}").status_code, 404)
        self.assertEqual(self.client.patch(f"/api/learning/sessions/{session_id}", json={"title": "No access"}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/learning/sessions/{session_id}").status_code, 404)
        app.dependency_overrides[get_current_user_id] = lambda: self.owner_id

        self.assertEqual(self.client.delete(f"/api/learning/sessions/{session_id}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/learning/sessions/{session_id}").status_code, 404)

        app.dependency_overrides.pop(get_current_user_id, None)
        unauthenticated = TestClient(app)
        self.assertEqual(unauthenticated.get("/api/learning/sessions").status_code, 401)
        self.assertEqual(
            unauthenticated.get(
                "/api/learning/sessions", headers={"Authorization": "Bearer not-a-jwt"}
            ).status_code,
            401,
        )
        app.dependency_overrides[get_current_user_id] = lambda: self.owner_id

    def test_context_uses_real_profile_active_goals_and_recent_sessions(self) -> None:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        profile = self.client.put("/api/learner/profile", json={
            "background": "Temporary context integration profile",
            "experience_level": "beginner",
            "preferences": {"explanation_depth": "brief", "learning_pace": "steady", "content_formats": ["text"]},
        })
        self.assertEqual(profile.status_code, 200, profile.text)
        active_goal = self.client.post("/api/goals", json={"title": "Temporary context goal", "description": "Integration goal"})
        self.assertEqual(active_goal.status_code, 201, active_goal.text)
        completed_goal = self.client.post("/api/goals", json={"title": "Completed context goal"})
        self.assertEqual(completed_goal.status_code, 201, completed_goal.text)
        self.assertEqual(self.client.patch(f"/api/goals/{completed_goal.json()['id']}", json={"status": "completed"}).status_code, 200)
        session = self.client.post("/api/learning/sessions", json={
            "title": "Temporary context session", "started_at": now.isoformat(),
            "summary": "Actual saved summary", "notes": "N" * 2000,
        })
        self.assertEqual(session.status_code, 201, session.text)

        response = self.client.post("/api/context/retrieve", json={"purpose": "Prepare a review", "max_recent_sessions": 5})
        self.assertEqual(response.status_code, 200, response.text)
        packet = response.json()
        self.assertEqual(packet["profile"]["background"], "Temporary context integration profile")
        active_titles = [goal["title"] for goal in packet["active_goals"]]
        self.assertIn("Temporary context goal", active_titles)
        self.assertNotIn("Completed context goal", active_titles)
        temporary_session = next(item for item in packet["recent_learning"] if item["title"] == "Temporary context session")
        self.assertLessEqual(len(temporary_session["notes"]), 351)
        self.assertLessEqual(packet["metadata"]["character_count"], 16000)
        self.assertTrue(any(source["source_type"] == "profile" for source in packet["sources"]))
        self.assertTrue(any(source["source_type"] == "learning_goal" for source in packet["sources"]))
        self.assertTrue(any(source["source_type"] == "learning_session" for source in packet["sources"]))

        app.dependency_overrides[get_current_user_id] = lambda: self.other_id
        other_packet = self.client.post("/api/context/retrieve", json={})
        self.assertEqual(other_packet.status_code, 200)
        self.assertIsNone(other_packet.json()["profile"])
        self.assertEqual(other_packet.json()["active_goals"], [])
        self.assertEqual(other_packet.json()["recent_learning"], [])
        app.dependency_overrides[get_current_user_id] = lambda: self.owner_id

        invalid = self.client.post("/api/context/retrieve", json={"user_id": str(self.owner_id)})
        self.assertEqual(invalid.status_code, 422)
        app.dependency_overrides.pop(get_current_user_id, None)
        unauthenticated = TestClient(app)
        self.assertEqual(unauthenticated.post("/api/context/retrieve", json={}).status_code, 401)
        self.assertEqual(
            unauthenticated.post(
                "/api/context/retrieve", json={}, headers={"Authorization": "Bearer not-a-jwt"}
            ).status_code,
            401,
        )
        app.dependency_overrides[get_current_user_id] = lambda: self.owner_id


if __name__ == "__main__":
    unittest.main()
