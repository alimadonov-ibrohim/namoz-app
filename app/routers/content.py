"""Public content endpoints backed by the content_items table."""

from __future__ import annotations

from collections import OrderedDict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ContentItem
from ..schemas import ContentItemOut

router = APIRouter(prefix="/api/content", tags=["content"])


@router.get("/kinds")
def list_kinds(db: Session = Depends(get_db)) -> dict:
    rows = db.execute(
        select(ContentItem.kind, ContentItem.id).order_by(ContentItem.kind)
    ).all()
    counts: dict[str, int] = {}
    for kind, _ in rows:
        counts[kind] = counts.get(kind, 0) + 1
    return {"kinds": counts}


@router.get("")
def all_content(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(
        select(ContentItem).order_by(ContentItem.kind, ContentItem.sort_order, ContentItem.id)
    ).all()
    grouped: "OrderedDict[str, list]" = OrderedDict()
    for item in rows:
        grouped.setdefault(item.kind, []).append(item.data)
    return {"content": grouped}


@router.get("/{kind}", response_model=list[ContentItemOut])
def content_by_kind(
    kind: str,
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ContentItem]:
    rows = db.scalars(
        select(ContentItem)
        .where(ContentItem.kind == kind)
        .order_by(ContentItem.sort_order, ContentItem.id)
        .limit(limit)
        .offset(offset)
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail=f"Content kind topilmadi: {kind}")
    return list(rows)
