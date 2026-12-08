"""Regression checks for the Supabase-owned auth foreign key mapping."""

import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.database.base import Base  # noqa: E402
from app.models.learning_goal import LearningGoal  # noqa: E402


class LearningGoalMetadataTests(unittest.TestCase):
    def test_supabase_user_foreign_key_resolves_for_orm_flush(self) -> None:
        foreign_key = next(iter(LearningGoal.__table__.foreign_keys))
        self.assertEqual(foreign_key.column.table.fullname, "auth.users")
        self.assertIn(LearningGoal.__table__, LearningGoal.__mapper__._sorted_tables)

    def test_auth_users_is_external_to_application_migrations(self) -> None:
        auth_users = Base.metadata.tables["auth.users"]
        self.assertTrue(auth_users.info["skip_autogenerate"])


if __name__ == "__main__":
    unittest.main()
