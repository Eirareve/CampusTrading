from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.modules.errand import repository
from app.modules.errand.models import Errand, User, utc_now
from app.modules.errand.schemas import (
    ErrandCreateInput,
    ErrandDetail,
    ErrandListItem,
    ErrandPage,
    ErrandStatus,
    Participation,
    PersonalErrandItem,
    PersonalErrandPage,
    SortField,
    SortOrder,
    UserBrief,
)

ALL_STATUSES: tuple[str, ...] = ("pending", "in_progress", "pending_confirm", "completed")
HALL_STATUSES: tuple[str, ...] = ALL_STATUSES


def _brief(user: User) -> UserBrief:
    return UserBrief(id=str(user.id), nickname=user.nickname, avatar_url=user.avatar_url)


def _contact_for(errand: Errand, viewer_id: int | None) -> str | None:
    """已完成或违规下架任务对所有角色隐藏联系方式；其余状态仅发布者与接单人可见。"""
    if errand.status == "completed" or errand.moderation_status != "normal" or viewer_id is None:
        return None
    if viewer_id in (errand.publisher_id, errand.accepter_id):
        return errand.contact_info
    return None


def _to_list_item(errand: Errand) -> ErrandListItem:
    return ErrandListItem(
        id=str(errand.id),
        publisher_id=str(errand.publisher_id),
        publisher_nickname=errand.publisher.nickname,
        accepter_id=str(errand.accepter_id) if errand.accepter_id is not None else None,
        accepter_nickname=errand.accepter.nickname if errand.accepter else None,
        publisher=_brief(errand.publisher),
        accepter=_brief(errand.accepter) if errand.accepter else None,
        start_location=errand.start_location,
        end_location=errand.end_location,
        fee_cents=errand.fee_cents,
        item_desc=errand.item_desc,
        status=errand.status,
        accepted_at=errand.accepted_at,
        delivered_at=errand.delivered_at,
        completed_at=errand.completed_at,
        created_at=errand.created_at,
        updated_at=errand.updated_at,
    )


def _to_detail(errand: Errand, viewer_id: int | None) -> ErrandDetail:
    return ErrandDetail(
        id=str(errand.id),
        publisher_id=str(errand.publisher_id),
        publisher_nickname=errand.publisher.nickname,
        accepter_id=str(errand.accepter_id) if errand.accepter_id is not None else None,
        accepter_nickname=errand.accepter.nickname if errand.accepter else None,
        publisher=_brief(errand.publisher),
        accepter=_brief(errand.accepter) if errand.accepter else None,
        start_location=errand.start_location,
        end_location=errand.end_location,
        fee_cents=errand.fee_cents,
        item_desc=errand.item_desc,
        contact_info=_contact_for(errand, viewer_id),
        status=errand.status,
        accepted_at=errand.accepted_at,
        delivered_at=errand.delivered_at,
        completed_at=errand.completed_at,
        created_at=errand.created_at,
        updated_at=errand.updated_at,
    )


def _not_found() -> AppError:
    return AppError(code="ERRAND_NOT_FOUND", status_code=404, message="跑腿任务不存在")


def _forbidden(message: str) -> AppError:
    return AppError(code="FORBIDDEN", status_code=403, message=message)


def _self_accept_not_allowed() -> AppError:
    return AppError(
        code="SELF_ACCEPT_NOT_ALLOWED",
        status_code=409,
        message="不能接取自己发布的任务",
    )


def _already_accepted() -> AppError:
    return AppError(
        code="ERRAND_ALREADY_ACCEPTED",
        status_code=409,
        message="任务已被其他同学接取",
    )


def _invalid_state(message: str) -> AppError:
    return AppError(
        code="INVALID_STATE_TRANSITION",
        status_code=409,
        message=message,
    )


def _get_visible(db: Session, errand_id: int) -> Errand:
    errand = repository.get_by_id(db, errand_id)
    if errand is None:
        raise _not_found()
    return errand


def _orders(sort: SortField, order: SortOrder) -> Sequence:
    if sort == "id":
        return (Errand.id.asc() if order == "asc" else Errand.id.desc(),)
    primary = Errand.created_at.asc() if order == "asc" else Errand.created_at.desc()
    secondary = Errand.id.asc() if order == "asc" else Errand.id.desc()
    return (primary, secondary)


def _page(
    items: list[Errand],
    total: int,
    page: int,
    page_size: int,
) -> ErrandPage:
    return ErrandPage(
        page=page,
        page_size=page_size,
        total=total,
        items=[_to_list_item(item) for item in items],
    )


def list_hall(
    db: Session,
    *,
    page: int,
    page_size: int,
    keyword: str | None,
    status: str | None,
    sort: SortField,
    order: SortOrder,
) -> ErrandPage:
    statuses = (status,) if status else HALL_STATUSES
    items, total = repository.paginate(
        db,
        page=page,
        page_size=page_size,
        statuses=statuses,
        keyword=keyword,
        order_by=_orders(sort, order),
    )
    return _page(items, total, page, page_size)


def _to_personal_item(errand: Errand, viewer_id: int) -> PersonalErrandItem:
    return PersonalErrandItem(
        id=str(errand.id),
        publisher_id=str(errand.publisher_id),
        publisher_nickname=errand.publisher.nickname,
        accepter_id=str(errand.accepter_id) if errand.accepter_id is not None else None,
        accepter_nickname=errand.accepter.nickname if errand.accepter else None,
        publisher=_brief(errand.publisher),
        accepter=_brief(errand.accepter) if errand.accepter else None,
        start_location=errand.start_location,
        end_location=errand.end_location,
        fee_cents=errand.fee_cents,
        item_desc=errand.item_desc,
        contact_info=_contact_for(errand, viewer_id),
        status=errand.status,
        moderation_status=errand.moderation_status,
        taken_down_reason=errand.taken_down_reason,
        accepted_at=errand.accepted_at,
        delivered_at=errand.delivered_at,
        completed_at=errand.completed_at,
        created_at=errand.created_at,
        updated_at=errand.updated_at,
    )


def list_personal(
    db: Session,
    *,
    user: User,
    page: int,
    page_size: int,
    participation: Participation,
    status: ErrandStatus | None,
    keyword: str | None,
) -> PersonalErrandPage:
    is_accepted = participation == "accepted"
    items, total = repository.paginate(
        db,
        page=page,
        page_size=page_size,
        statuses=(status,) if status else ALL_STATUSES,
        keyword=keyword,
        publisher_id=None if is_accepted else user.id,
        accepter_id=user.id if is_accepted else None,
        include_taken_down=True,
        order_by=(
            (Errand.accepted_at.desc(), Errand.id.desc())
            if is_accepted
            else _orders("created_at", "desc")
        ),
    )
    return PersonalErrandPage(
        page=page,
        page_size=page_size,
        total=total,
        items=[_to_personal_item(item, user.id) for item in items],
    )


def get_personal_detail(db: Session, errand_id: int, user: User) -> PersonalErrandItem:
    errand = repository.get_by_id_not_deleted(db, errand_id)
    if errand is None:
        raise _not_found()
    if user.id not in (errand.publisher_id, errand.accepter_id):
        raise _forbidden("仅发布者或接单人可查看该跑腿任务详情")
    return _to_personal_item(errand, user.id)


def get_detail(db: Session, errand_id: int, viewer_id: int | None) -> ErrandDetail:
    errand = _get_visible(db, errand_id)
    return _to_detail(errand, viewer_id)


def create(db: Session, user: User, payload: ErrandCreateInput) -> ErrandDetail:
    errand = Errand(
        publisher_id=user.id,
        start_location=payload.start_location,
        end_location=payload.end_location,
        fee_cents=payload.fee_cents,
        item_desc=payload.item_desc,
        contact_info=payload.contact_info or user.phone,
        status="pending",
    )
    repository.create(db, errand)
    created = _get_visible(db, errand.id)
    return _to_detail(created, user.id)


def accept(db: Session, user: User, errand_id: int) -> ErrandDetail:
    errand = _get_visible(db, errand_id)
    if errand.publisher_id == user.id:
        raise _self_accept_not_allowed()
    if errand.accepter_id is not None:
        raise _already_accepted()
    if errand.status != "pending":
        raise _invalid_state("当前任务状态不允许接单")

    updated = repository.accept_atomic(db, errand_id, user.id, utc_now())
    if updated != 1:
        db.rollback()
        latest = _get_visible(db, errand_id)
        if latest.publisher_id == user.id:
            raise _self_accept_not_allowed()
        if latest.accepter_id is not None:
            raise _already_accepted()
        raise _invalid_state("当前任务状态不允许接单")

    db.commit()
    db.expire_all()
    return _to_detail(_get_visible(db, errand_id), user.id)


def deliver(db: Session, user: User, errand_id: int) -> ErrandDetail:
    errand = _get_visible(db, errand_id)
    if errand.accepter_id != user.id:
        raise _forbidden("仅接单人可确认送达")
    if errand.status != "in_progress":
        raise _invalid_state("当前任务状态不允许确认送达")

    updated = repository.deliver_atomic(db, errand_id, user.id, utc_now())
    if updated != 1:
        db.rollback()
        latest = _get_visible(db, errand_id)
        if latest.accepter_id != user.id:
            raise _forbidden("仅接单人可确认送达")
        raise _invalid_state("当前任务状态不允许确认送达")

    db.commit()
    db.expire_all()
    return _to_detail(_get_visible(db, errand_id), user.id)


def complete(db: Session, user: User, errand_id: int) -> ErrandDetail:
    errand = _get_visible(db, errand_id)
    if errand.publisher_id != user.id:
        raise _forbidden("仅发布者可确认完成")
    if errand.status != "pending_confirm":
        raise _invalid_state("任务尚未送达，不能确认完成")

    updated = repository.complete_atomic(db, errand_id, user.id, utc_now())
    if updated != 1:
        db.rollback()
        latest = _get_visible(db, errand_id)
        if latest.publisher_id != user.id:
            raise _forbidden("仅发布者可确认完成")
        raise _invalid_state("任务尚未送达，不能确认完成")

    db.commit()
    db.expire_all()
    return _to_detail(_get_visible(db, errand_id), user.id)
