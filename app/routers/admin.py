"""Admin-only endpoints: stats, users, content CRUD, settings, gold price."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_admin
from ..models import ContentItem, Setting, TrackerEntry, User
from ..schemas import (
    AdminStatsOut,
    AdminUserOut,
    AdminUserUpdate,
    ContentItemIn,
    ContentItemOut,
    ContentItemUpdate,
    GoldPriceIn,
    SettingIn,
    SettingOut,
)
from ..services import gold
from ..utils import slugify

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(get_current_admin)])


def _make_slug(db: Session, kind: str, slug: str | None, data: object, item_id: int | None = None) -> str:
    if slug:
        base = slugify(slug, fallback=kind)
    else:
        text = ""
        if isinstance(data, dict):
            for key in ("title", "name", "q"):
                value = data.get(key)
                if isinstance(value, dict):
                    text = str(value.get("uz") or next(iter(value.values()), ""))
                    break
                if isinstance(value, str):
                    text = value
                    break
        elif isinstance(data, list) and data:
            first = data[0]
            text = str(first) if not isinstance(first, (dict, list)) else ""
        base = slugify(text, fallback=kind)

    candidate = base[:150]
    counter = 2
    while True:
        query = select(ContentItem).where(
            ContentItem.kind == kind, ContentItem.slug == candidate
        )
        if item_id is not None:
            query = query.where(ContentItem.id != item_id)
        if db.scalar(query) is None:
            return candidate
        candidate = f"{base[:145]}-{counter}"
        counter += 1


@router.get("/stats", response_model=AdminStatsOut)
def stats(db: Session = Depends(get_db)) -> AdminStatsOut:
    by_kind_rows = db.execute(
        select(ContentItem.kind, func.count(ContentItem.id)).group_by(ContentItem.kind)
    ).all()
    return AdminStatsOut(
        users=db.scalar(select(func.count(User.id))) or 0,
        admins=db.scalar(select(func.count(User.id)).where(User.is_admin.is_(True))) or 0,
        tracker_entries=db.scalar(select(func.count(TrackerEntry.id))) or 0,
        content_items=db.scalar(select(func.count(ContentItem.id))) or 0,
        content_by_kind={kind: count for kind, count in by_kind_rows},
    )


@router.get("/users", response_model=list[AdminUserOut])
def list_users(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[AdminUserOut]:
    counts = dict(
        db.execute(
            select(TrackerEntry.user_id, func.count(TrackerEntry.id)).group_by(TrackerEntry.user_id)
        ).all()
    )
    users = db.scalars(select(User).order_by(User.id).limit(limit).offset(offset)).all()
    return [
        AdminUserOut(
            id=user.id,
            email=user.email,
            name=user.name,
            is_admin=user.is_admin,
            is_active=user.is_active,
            created_at=user.created_at,
            tracker_days=counts.get(user.id, 0),
        )
        for user in users
    ]


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(
    user_id: int,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> AdminUserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi")
    if user.id == admin.id and payload.is_admin is False:
        raise HTTPException(status_code=400, detail="O'zingizni adminlikdan mahrum qila olmaysiz")
    if payload.name is not None:
        user.name = payload.name.strip()
    if payload.is_admin is not None:
        user.is_admin = payload.is_admin
    if payload.is_active is not None:
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return AdminUserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        is_admin=user.is_admin,
        is_active=user.is_active,
        created_at=user.created_at,
        tracker_days=db.scalar(
            select(func.count(TrackerEntry.id)).where(TrackerEntry.user_id == user.id)
        )
        or 0,
    )


@router.get("/content", response_model=list[ContentItemOut])
def list_content(
    kind: str | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ContentItem]:
    query = select(ContentItem).order_by(ContentItem.kind, ContentItem.sort_order, ContentItem.id)
    if kind:
        query = query.where(ContentItem.kind == kind)
    return list(db.scalars(query.limit(limit).offset(offset)).all())


@router.post("/content", response_model=ContentItemOut, status_code=status.HTTP_201_CREATED)
def create_content(payload: ContentItemIn, db: Session = Depends(get_db)) -> ContentItem:
    item = ContentItem(
        kind=payload.kind.strip(),
        slug=_make_slug(db, payload.kind.strip(), payload.slug, payload.data),
        sort_order=payload.sort_order,
        data=payload.data,
    )
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:  # pragma: no cover - race protection
        db.rollback()
        raise HTTPException(status_code=409, detail="Slug allaqachon mavjud") from exc
    db.refresh(item)
    return item


@router.patch("/content/{item_id}", response_model=ContentItemOut)
def update_content(
    item_id: int, payload: ContentItemUpdate, db: Session = Depends(get_db)
) -> ContentItem:
    item = db.get(ContentItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Kontent topilmadi")

    new_kind = payload.kind.strip() if payload.kind else item.kind
    new_data = payload.data if payload.data is not None else item.data

    if payload.kind is not None or payload.slug is not None:
        item.slug = _make_slug(
            db, new_kind, payload.slug if payload.slug is not None else item.slug, new_data, item.id
        )
    if payload.kind is not None:
        item.kind = new_kind
    if payload.data is not None:
        item.data = payload.data
    if payload.sort_order is not None:
        item.sort_order = payload.sort_order

    db.commit()
    db.refresh(item)
    return item


@router.delete("/content/{item_id}")
def delete_content(item_id: int, db: Session = Depends(get_db)) -> dict:
    item = db.get(ContentItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Kontent topilmadi")
    db.delete(item)
    db.commit()
    return {"deleted": item_id}


@router.put("/gold-price", response_model=SettingOut)
def set_gold(
    payload: GoldPriceIn, db: Session = Depends(get_db)
) -> SettingOut:
    gold.set_gold_price(db, payload.price_per_gram_uzs)
    row = db.get(Setting, gold.SETTING_PRICE)
    assert row is not None
    return SettingOut.model_validate(row)


@router.get("/settings", response_model=list[SettingOut])
def list_settings(
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[Setting]:
    return list(db.scalars(select(Setting).order_by(Setting.key).limit(limit).offset(offset)).all())


@router.put("/settings/{key}", response_model=SettingOut)
def set_setting(key: str, payload: SettingIn, db: Session = Depends(get_db)) -> Setting:
    row = db.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=payload.value)
        db.add(row)
    else:
        row.value = payload.value
    db.commit()
    db.refresh(row)
    return row


@router.delete("/settings/{key}")
def delete_setting(key: str, db: Session = Depends(get_db)) -> dict:
    row = db.get(Setting, key)
    if row is None:
        raise HTTPException(status_code=404, detail="Setting topilmadi")
    db.delete(row)
    db.commit()
    return {"deleted": key}
