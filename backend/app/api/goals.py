"""Authenticated learning goals API."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user_id
from app.database.connection import get_db
from app.schemas.learning_goal import GoalCreate, GoalRead, GoalUpdate
from app.services import learning_goals

router = APIRouter(prefix="/api/goals", tags=["learning goals"])


@router.get("", response_model=list[GoalRead])
def list_goals(
    user_id: UUID = Depends(get_current_user_id), db: Session = Depends(get_db)
) -> list[GoalRead]:
    return learning_goals.list_goals(db, user_id)


@router.post("", response_model=GoalRead, status_code=status.HTTP_201_CREATED)
def create_goal(
    data: GoalCreate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> GoalRead:
    return learning_goals.create_goal(db, user_id, data)


@router.get("/{goal_id}", response_model=GoalRead)
def get_goal(
    goal_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> GoalRead:
    goal = learning_goals.get_goal(db, user_id, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Learning goal not found")
    return goal


@router.patch("/{goal_id}", response_model=GoalRead)
def patch_goal(
    goal_id: UUID,
    data: GoalUpdate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> GoalRead:
    goal = learning_goals.get_goal(db, user_id, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Learning goal not found")
    return learning_goals.update_goal(db, goal, data)


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_goal(
    goal_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Response:
    goal = learning_goals.get_goal(db, user_id, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Learning goal not found")
    learning_goals.delete_goal(db, goal)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
