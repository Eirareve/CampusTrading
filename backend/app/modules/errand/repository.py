from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.orm import Session

from app.modules.errand.models import Errand


def _visible(stmt: Select) -> Select:
    return stmt.where(
        Errand.is_deleted.is_(False),
        Errand.moderation_status == "normal",
    )


def _like_pattern(keyword: str) -> str:
    """转义 LIKE 通配符，避免用户输入 % 或 _ 时命中全部数据。"""
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def get_by_id(db: Session, errand_id: int) -> Errand | None:
    stmt = _visible(select(Errand).where(Errand.id == errand_id))
    return db.scalars(stmt).first()


def get_by_id_not_deleted(db: Session, errand_id: int) -> Errand | None:
    stmt = select(Errand).where(Errand.id == errand_id, Errand.is_deleted.is_(False))
    return db.scalars(stmt).first()


def paginate(
    db: Session,
    *,
    page: int,
    page_size: int,
    statuses: Sequence[str],
    keyword: str | None = None,
    publisher_id: int | None = None,
    accepter_id: int | None = None,
    include_taken_down: bool = False,
    order_by: Sequence,
) -> tuple[list[Errand], int]:
    conditions = [
        Errand.is_deleted.is_(False),
        Errand.status.in_(statuses),
    ]
    if not include_taken_down:
        conditions.append(Errand.moderation_status == "normal")
    if publisher_id is not None:
        conditions.append(Errand.publisher_id == publisher_id)
    if accepter_id is not None:
        conditions.append(Errand.accepter_id == accepter_id)
    if keyword:
        pattern = _like_pattern(keyword)
        conditions.append(
            or_(
                Errand.start_location.like(pattern, escape="\\"),
                Errand.end_location.like(pattern, escape="\\"),
                Errand.item_desc.like(pattern, escape="\\"),
            )
        )

    total = db.scalar(select(func.count()).select_from(Errand).where(*conditions)) or 0
    stmt = (
        select(Errand)
        .where(*conditions)
        .order_by(*order_by)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = list(db.scalars(stmt).all())
    return items, total


def create(db: Session, errand: Errand) -> Errand:
    db.add(errand)
    db.commit()
    return errand


def accept_atomic(db: Session, errand_id: int, user_id: int, now: datetime) -> int:
    """原子接单：只有 pending 且未被接取的任务能被更新，返回受影响行数。"""
    stmt = (
        update(Errand)
        .where(
            Errand.id == errand_id,
            Errand.is_deleted.is_(False),
            Errand.moderation_status == "normal",
            Errand.status == "pending",
            Errand.accepter_id.is_(None),
            Errand.publisher_id != user_id,
        )
        .values(
            accepter_id=user_id,
            status="in_progress",
            accepted_at=now,
        )
    )
    return db.execute(stmt).rowcount


def deliver_atomic(db: Session, errand_id: int, user_id: int, now: datetime) -> int:
    stmt = (
        update(Errand)
        .where(
            Errand.id == errand_id,
            Errand.is_deleted.is_(False),
            Errand.moderation_status == "normal",
            Errand.status == "in_progress",
            Errand.accepter_id == user_id,
        )
        .values(
            status="pending_confirm",
            delivered_at=now,
        )
    )
    return db.execute(stmt).rowcount


def complete_atomic(db: Session, errand_id: int, user_id: int, now: datetime) -> int:
    stmt = (
        update(Errand)
        .where(
            Errand.id == errand_id,
            Errand.is_deleted.is_(False),
            Errand.moderation_status == "normal",
            Errand.status == "pending_confirm",
            Errand.publisher_id == user_id,
        )
        .values(
            status="completed",
            completed_at=now,
        )
    )
    return db.execute(stmt).rowcount
