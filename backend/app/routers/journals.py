from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import AuthContext, get_current_auth, get_db
from app.models import JournalEntry
from app.schemas import JournalCreateRequest, JournalResponse, JournalUpdateRequest
from app.time_utils import parse_iso_date, utc_now, validate_not_future_hk

router = APIRouter(prefix="/journals", tags=["journals"])


def _serialize_journal(entry: JournalEntry) -> JournalResponse:
    return JournalResponse(
        id=entry.id,
        entry_date=entry.entry_date,
        title=entry.title,
        content=entry.content,
        version=entry.version,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


@router.get("", response_model=list[JournalResponse])
def list_journals(
    from_date: str | None = Query(default=None, alias="from"),
    to_date: str | None = Query(default=None, alias="to"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[JournalResponse]:
    stmt = select(JournalEntry).where(JournalEntry.user_id == auth.user.id)
    try:
        if from_date:
            stmt = stmt.where(JournalEntry.entry_date >= parse_iso_date(from_date).isoformat())
        if to_date:
            stmt = stmt.where(JournalEntry.entry_date <= parse_iso_date(to_date).isoformat())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    stmt = (
        stmt.order_by(JournalEntry.entry_date.desc(), JournalEntry.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = db.scalars(stmt).all()
    return [_serialize_journal(r) for r in rows]


@router.get("/{journal_id}", response_model=JournalResponse)
def get_journal(
    journal_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> JournalResponse:
    entry = db.scalar(
        select(JournalEntry).where(
            JournalEntry.id == journal_id,
            JournalEntry.user_id == auth.user.id,
        )
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="日记不存在")
    return _serialize_journal(entry)


@router.post("", response_model=JournalResponse, status_code=status.HTTP_201_CREATED)
def create_journal(
    payload: JournalCreateRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    idem_key = (idempotency_key_header or payload.idempotency_key or "").strip()
    if not idem_key or len(idem_key) > 128:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="创建日记必须提供有效的幂等标识（Idempotency-Key）",
        )

    try:
        parsed_date = parse_iso_date(payload.entry_date)
        validate_not_future_hk(parsed_date)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    existing = db.scalar(
        select(JournalEntry).where(
            JournalEntry.user_id == auth.user.id,
            JournalEntry.idempotency_key == idem_key,
        )
    )
    if existing is not None:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=_serialize_journal(existing).model_dump(mode="json"),
        )

    now = utc_now()
    entry = JournalEntry(
        user_id=auth.user.id,
        entry_date=parsed_date.isoformat(),
        title=payload.title,
        content=payload.content,
        idempotency_key=idem_key,
        version=1,
        created_at=now,
        updated_at=now,
    )
    db.add(entry)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        deduped = db.scalar(
            select(JournalEntry).where(
                JournalEntry.user_id == auth.user.id,
                JournalEntry.idempotency_key == idem_key,
            )
        )
        if deduped is not None:
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content=_serialize_journal(deduped).model_dump(mode="json"),
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="日记保存冲突，请重试"
        ) from None

    return _serialize_journal(entry)


@router.put("/{journal_id}", response_model=JournalResponse)
def update_journal(
    journal_id: str,
    payload: JournalUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    entry = db.scalar(
        select(JournalEntry).where(
            JournalEntry.id == journal_id,
            JournalEntry.user_id == auth.user.id,
        )
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="日记不存在")

    if entry.version != payload.expected_version:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "code": "VERSION_CONFLICT",
                "detail": "该篇日记已在其他设备更新，请刷新后再保存",
                "current": _serialize_journal(entry).model_dump(mode="json"),
            },
        )

    entry.title = payload.title
    entry.content = payload.content
    entry.version += 1
    entry.updated_at = utc_now()
    db.commit()
    return _serialize_journal(entry)


@router.delete("/{journal_id}")
def delete_journal(
    journal_id: str,
    expected_version: int = Query(..., ge=1),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    entry = db.scalar(
        select(JournalEntry).where(
            JournalEntry.id == journal_id,
            JournalEntry.user_id == auth.user.id,
        )
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="日记不存在")

    if entry.version != expected_version:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "code": "VERSION_CONFLICT",
                "detail": "该篇日记已在其他设备更新，请刷新后再确认删除",
                "current": _serialize_journal(entry).model_dump(mode="json"),
            },
        )

    db.delete(entry)
    db.commit()
    return {"deleted": True, "id": journal_id}
