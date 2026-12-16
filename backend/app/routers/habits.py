from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deps import AuthContext, get_current_auth, get_db, seed_default_habits
from app.models import HabitDefinition
from app.schemas import (
    HabitDefinitionCreateRequest,
    HabitDefinitionResponse,
    HabitDefinitionUpdateRequest,
)
from app.time_utils import utc_now

router = APIRouter(prefix="/habits", tags=["habits"])


def _serialize_habit(habit: HabitDefinition) -> HabitDefinitionResponse:
    return HabitDefinitionResponse.model_validate(habit)


@router.get("", response_model=list[HabitDefinitionResponse])
def list_habits(
    include_archived: bool = False,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[HabitDefinitionResponse]:
    seed_default_habits(db, auth.user.id)
    db.commit()

    stmt = select(HabitDefinition).where(HabitDefinition.user_id == auth.user.id)
    if not include_archived:
        stmt = stmt.where(HabitDefinition.is_active.is_(True))
    stmt = stmt.order_by(HabitDefinition.sort_order, HabitDefinition.created_at)
    rows = db.scalars(stmt).all()
    return [_serialize_habit(r) for r in rows]


@router.post("", response_model=HabitDefinitionResponse, status_code=status.HTTP_201_CREATED)
def create_habit(
    payload: HabitDefinitionCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> HabitDefinitionResponse:
    active_count = len(
        db.scalars(
            select(HabitDefinition.id).where(
                HabitDefinition.user_id == auth.user.id,
                HabitDefinition.is_active.is_(True),
            )
        ).all()
    )
    if active_count >= 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="启用中的习惯项最多保留 30 个，可先停用不再需要的习惯",
        )

    habit = HabitDefinition(
        user_id=auth.user.id,
        name=payload.name,
        is_preset=False,
        is_active=True,
        sort_order=payload.sort_order,
    )
    db.add(habit)
    db.commit()
    return _serialize_habit(habit)


@router.patch("/{habit_id}", response_model=HabitDefinitionResponse)
def update_habit(
    habit_id: str,
    payload: HabitDefinitionUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    habit = db.scalar(
        select(HabitDefinition).where(
            HabitDefinition.id == habit_id,
            HabitDefinition.user_id == auth.user.id,
        )
    )
    if habit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="习惯项不存在")

    if habit.version != payload.expected_version:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "code": "VERSION_CONFLICT",
                "detail": "该习惯项已在其他设备更新，请刷新后再操作",
                "current": _serialize_habit(habit).model_dump(mode="json"),
            },
        )

    if payload.name is not None:
        habit.name = payload.name
    if payload.is_active is not None:
        habit.is_active = payload.is_active
    if payload.sort_order is not None:
        habit.sort_order = payload.sort_order
    habit.version += 1
    habit.updated_at = utc_now()
    db.commit()
    return _serialize_habit(habit)
