from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.deps import AuthContext, get_app_settings, get_current_auth, get_db
from app.models import WeightGoal
from app.schemas import (
    WeightGoalActionRequest,
    WeightGoalCreateRequest,
    WeightGoalResponse,
    WeightGoalsBundleResponse,
    parse_weight_kg_to_grams,
)
from app.services.statistics import serialize_goal
from app.time_utils import utc_now

router = APIRouter(prefix="/goals", tags=["goals"])


def _ensure_adult_mode(auth: AuthContext) -> None:
    if auth.user.age_mode != "adult":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅已确认成年的用户可设置或管理体重目标，当前为生活习惯记录模式",
        )


def _get_owned_goal(db: Session, user_id: str, goal_id: str) -> WeightGoal:
    goal = db.scalar(
        select(WeightGoal).where(
            WeightGoal.id == goal_id,
            WeightGoal.user_id == user_id,
        )
    )
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="体重目标不存在")
    return goal


def _conflict_response(goal: WeightGoal) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "code": "VERSION_CONFLICT",
            "detail": "该目标已在其他设备更新，请刷新后再操作",
            "current": serialize_goal(goal).model_dump(mode="json"),
        },
    )


@router.get("", response_model=WeightGoalsBundleResponse)
def list_goals(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> WeightGoalsBundleResponse:
    if auth.user.age_mode != "adult":
        return WeightGoalsBundleResponse(
            goals_enabled=False,
            age_mode=auth.user.age_mode,
            active_goal=None,
            history=[],
        )

    rows = db.scalars(
        select(WeightGoal)
        .where(WeightGoal.user_id == auth.user.id)
        .order_by(WeightGoal.effective_from.desc(), WeightGoal.created_at.desc())
    ).all()
    active = next((g for g in rows if g.status in ("active", "paused")), None)
    return WeightGoalsBundleResponse(
        goals_enabled=True,
        age_mode=auth.user.age_mode,
        active_goal=serialize_goal(active) if active else None,
        history=[serialize_goal(g) for g in rows],
    )


@router.post("", response_model=WeightGoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: WeightGoalCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> WeightGoalResponse:
    _ensure_adult_mode(auth)
    try:
        grams = parse_weight_kg_to_grams(
            payload.target_weight_kg,
            min_grams=settings.MIN_WEIGHT_GRAMS,
            max_grams=settings.MAX_WEIGHT_GRAMS,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    now = utc_now()
    current_goals = db.scalars(
        select(WeightGoal).where(
            WeightGoal.user_id == auth.user.id,
            WeightGoal.status.in_(("active", "paused")),
        )
    ).all()
    prev_id: str | None = None
    for old in current_goals:
        prev_id = old.id
        old.status = "superseded"
        old.effective_to = now
        old.version += 1
        old.updated_at = now

    goal = WeightGoal(
        user_id=auth.user.id,
        target_weight_grams=grams,
        target_date=payload.target_date,
        status="active",
        effective_from=now,
        effective_to=None,
        previous_goal_id=prev_id,
        note=payload.note,
        version=1,
        created_at=now,
        updated_at=now,
    )
    db.add(goal)
    db.commit()
    return serialize_goal(goal)


@router.post("/{goal_id}/adjust", response_model=WeightGoalResponse)
def adjust_goal(
    goal_id: str,
    payload: WeightGoalActionRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    _ensure_adult_mode(auth)
    goal = _get_owned_goal(db, auth.user.id, goal_id)
    if goal.version != payload.expected_version:
        return _conflict_response(goal)
    if goal.status not in ("active", "paused"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前目标状态不可调整")

    grams = goal.target_weight_grams
    if payload.target_weight_kg is not None:
        try:
            grams = parse_weight_kg_to_grams(
                payload.target_weight_kg,
                min_grams=settings.MIN_WEIGHT_GRAMS,
                max_grams=settings.MAX_WEIGHT_GRAMS,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc

    new_target_date = (
        None
        if payload.clear_target_date
        else (payload.target_date if payload.target_date is not None else goal.target_date)
    )
    new_note = payload.note if payload.note is not None else goal.note

    now = utc_now()
    previous_status = goal.status
    goal.status = "superseded"
    goal.effective_to = now
    goal.version += 1
    goal.updated_at = now

    adjusted = WeightGoal(
        user_id=auth.user.id,
        target_weight_grams=grams,
        target_date=new_target_date,
        status=previous_status,
        effective_from=now,
        effective_to=None,
        previous_goal_id=goal.id,
        note=new_note,
        version=1,
        created_at=now,
        updated_at=now,
    )
    db.add(adjusted)
    db.commit()
    return serialize_goal(adjusted)


@router.post("/{goal_id}/pause", response_model=WeightGoalResponse)
def pause_goal(
    goal_id: str,
    payload: WeightGoalActionRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _ensure_adult_mode(auth)
    goal = _get_owned_goal(db, auth.user.id, goal_id)
    if goal.version != payload.expected_version:
        return _conflict_response(goal)
    if goal.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="仅进行中的目标可暂停")

    now = utc_now()
    goal.status = "paused"
    goal.version += 1
    goal.updated_at = now
    db.commit()
    return serialize_goal(goal)


@router.post("/{goal_id}/resume", response_model=WeightGoalResponse)
def resume_goal(
    goal_id: str,
    payload: WeightGoalActionRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _ensure_adult_mode(auth)
    goal = _get_owned_goal(db, auth.user.id, goal_id)
    if goal.version != payload.expected_version:
        return _conflict_response(goal)
    if goal.status != "paused":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="仅已暂停的目标可恢复")

    now = utc_now()
    goal.status = "active"
    goal.version += 1
    goal.updated_at = now
    db.commit()
    return serialize_goal(goal)


@router.post("/{goal_id}/cancel", response_model=WeightGoalResponse)
def cancel_goal(
    goal_id: str,
    payload: WeightGoalActionRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _ensure_adult_mode(auth)
    goal = _get_owned_goal(db, auth.user.id, goal_id)
    if goal.version != payload.expected_version:
        return _conflict_response(goal)
    if goal.status not in ("active", "paused"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该目标已结束")

    now = utc_now()
    goal.status = "cancelled"
    goal.effective_to = now
    goal.version += 1
    goal.updated_at = now
    db.commit()
    return serialize_goal(goal)
