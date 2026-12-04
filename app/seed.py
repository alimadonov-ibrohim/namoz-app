"""Database seeding: import content from data/seed_content.json and create admin."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import settings
from .database import Base, SessionLocal, engine
from .models import ContentItem, User
from .security import hash_password
from .utils import slugify

logger = logging.getLogger(__name__)

KIND_MAP: dict[str, str] = {
    "prayers": "prayer",
    "wuduStepsData": "wudu_step",
    "prayerStepsData": "prayer_step",
    "guslData": "gusl",
    "qazoData": "qazo",
    "breakBadData": "break_bad",
    "breakOkData": "break_ok",
    "lugatData": "lugat",
    "farzGroups": "farz_group",
    "asmaData": "asma",
    "surahData": "surah",
    "duas": "dua",
    "faqData": "faq",
}


def _item_text(item: object) -> str:
    if isinstance(item, dict):
        for key in ("title", "name", "q"):
            value = item.get(key)
            if isinstance(value, dict):
                return str(value.get("uz") or next(iter(value.values()), ""))
            if isinstance(value, str):
                return value
        return ""
    if isinstance(item, list) and item:
        first = item[0]
        return str(first) if not isinstance(first, (dict, list)) else ""
    return str(item) if isinstance(item, str) else ""


def seed_content(db: Session, force: bool = False) -> int:
    path: Path = settings.seed_file
    if not path.exists():
        logger.warning("Seed file topilmadi: %s", path)
        return 0

    if force:
        db.execute(delete(ContentItem))
        db.commit()
    elif (db.scalar(select(func.count(ContentItem.id))) or 0) > 0:
        logger.info("Kontent allaqachon mavjud — seed o'tkazib yuborildi")
        return 0

    payload = json.loads(path.read_text(encoding="utf-8"))
    created = 0
    for source_key, kind in KIND_MAP.items():
        items = payload.get(source_key) or []
        used_slugs: set[str] = set()
        for index, item in enumerate(items):
            base = slugify(_item_text(item), fallback=f"{kind}-{index + 1}")[:150]
            slug = base
            counter = 2
            while slug in used_slugs:
                slug = f"{base[:145]}-{counter}"
                counter += 1
            used_slugs.add(slug)
            db.add(
                ContentItem(kind=kind, slug=slug, sort_order=index, data=item)
            )
            created += 1

    db.commit()
    logger.info("%s ta kontent elementi qo'shildi", created)
    return created


def ensure_admin(db: Session) -> User:
    admin = db.scalar(select(User).where(User.email == settings.admin_email))
    if admin is not None:
        return admin
    admin = User(
        email=settings.admin_email,
        name="Administrator",
        hashed_password=hash_password(settings.admin_password),
        is_admin=True,
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    logger.info("Admin yaratildi: %s", admin.email)
    return admin


def init_db(seed: bool | None = None) -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if seed is None:
            seed = settings.seed_on_startup
        if seed:
            seed_content(db)
        ensure_admin(db)


def main() -> None:
    parser = argparse.ArgumentParser(description="Namoz bazasini seed qilish")
    parser.add_argument("--force", action="store_true", help="Mavjud kontentni o'chirib qayta yuklash")
    parser.add_argument("--no-admin", action="store_true", help="Admin foydalanuvchini yaratmaslik")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        created = seed_content(db, force=args.force)
        if not args.no_admin:
            ensure_admin(db)
    print(f"Seed tugadi: {created} ta element.")


if __name__ == "__main__":
    main()
