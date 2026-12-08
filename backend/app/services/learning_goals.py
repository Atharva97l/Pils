"""User-scoped learning goal operations."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning_goal import LearningGoal
from app.schemas.learning_goal import GoalCreate, GoalUpdate


def list_goals(db: Session, user_id: UUID) -> list[LearningGoal]:
    return list(db.scalars(
        select(LearningGoal).where(LearningGoal.user_id == user_id).order_by(LearningGoal.created_at.desc())
    ))


def get_goal(db: Session, user_id: UUID, goal_id: UUID) -> LearningGoal | None:
    return db.scalar(select(LearningGoal).where(LearningGoal.id == goal_id, LearningGoal.user_id == user_id))


def create_goal(db: Session, user_id: UUID, data: GoalCreate) -> LearningGoal:
    goal = LearningGoal(user_id=user_id, **data.model_dump())
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


def update_goal(db: Session, goal: LearningGoal, data: GoalUpdate) -> LearningGoal:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(goal, field, value)
    db.commit()
    db.refresh(goal)
    return goal


def delete_goal(db: Session, goal: LearningGoal) -> None:
    db.delete(goal)
    db.commit()
