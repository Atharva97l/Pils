"""Alembic environment using the same settings and SQLAlchemy metadata as the app."""

from logging.config import fileConfig
from pathlib import Path
import sys

from alembic import context

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.database.base import Base
from app.models.learning_goal import LearningGoal  # noqa: F401
from app.models.learner_profile import LearnerProfile  # noqa: F401
from app.models.learning_session import LearningSession  # noqa: F401
from app.models.learner_knowledge_observation import LearnerKnowledgeObservation  # noqa: F401
from app.models.companion_oauth import (  # noqa: F401
    CompanionAuthorizationCode,
    CompanionAuthorizationRequest,
    CompanionOAuthClient,
    CompanionOAuthToken,
)
from app.database.connection import engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def include_object(object_, name, type_, reflected, compare_to):
    """Keep externally managed Supabase tables out of app migration diffs."""
    if type_ == "table" and object_.info.get("skip_autogenerate", False):
        return False
    return True


config.set_main_option(
    "sqlalchemy.url",
    engine.url.render_as_string(hide_password=False).replace("%", "%%"),
)


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
