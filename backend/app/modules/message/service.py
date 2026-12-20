from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.modules.message.repository import MessageRepository, subject_from_row
from app.modules.message.schema import (
    ConversationItem,
    ConversationPage,
    MessageItem,
    MessagePage,
    ReadResult,
    UnreadCount,
)


def utc_now() -> datetime:
    now = datetime.now(UTC)
    return now.replace(tzinfo=None, microsecond=now.microsecond // 1000 * 1000)


def not_found() -> AppError:
    # Do not reveal whether a third party's private conversation ID exists.
    return AppError("CONVERSATION_NOT_FOUND", 404, "会话不存在或无权访问")


class MessageService:
    """Business rules only. Router owns the transaction and commits."""

    def __init__(self, db: Session):
        self.repository = MessageRepository(db)

    def require_conversation(self, conversation_id: int, user_id: int, *, lock: bool = False):
        row = self.repository.owned_conversation(conversation_id, user_id, lock=lock)
        if row is None:
            raise not_found()
        return row

    def detail(self, conversation_id: int, user_id: int, *, lock: bool = False):
        row = self.repository.summary(conversation_id, user_id, lock=lock)
        if row is None:
            raise not_found()
        return self.summary_item(row)

    @staticmethod
    def summary_item(row):
        values = dict(row)
        values["can_send"] = bool(row["subject_open"] and row["peer_is_active"])
        image_id = row["subject_image_id"]
        values["subject_image_url"] = (
            f"/api/v1/lost-found/{image_id}/image" if image_id is not None else None
        )
        return ConversationItem.model_validate(values)

    def create_conversation(self, kind: str, subject_id: int, user_id: int):
        # Serialize creation against changes to the underlying business row.
        subject = self.repository.subject(kind, subject_id, lock=True)
        if subject is None or subject["is_deleted"] or subject["moderation_status"] != "normal":
            code = {
                "product": "PRODUCT_NOT_FOUND",
                "lost_found": "LOST_FOUND_NOT_FOUND",
                "errand": "ERRAND_NOT_FOUND",
            }[kind]
            raise AppError(code, 404, "相关信息不存在或不可见")
        owner_id = subject["seller_id"] if kind == "product" else subject["publisher_id"]
        requester_id = user_id
        if kind == "errand":
            requester_id = subject["accepter_id"]
            if requester_id is None or subject["status"] == "pending":
                raise AppError("INVALID_STATE_TRANSITION", 409, "接单后才可发起私信")
            if user_id not in (requester_id, owner_id):
                raise not_found()
        elif user_id == owner_id:
            raise AppError("BAD_REQUEST", 400, "不能联系自己")
        existing = self.repository.existing_conversation_id(kind, subject_id, requester_id)
        if existing is not None:
            return self.detail(existing, user_id, lock=True)
        if (
            (kind == "product" and subject["status"] != "on_sale")
            or (kind == "lost_found" and subject["status"] == "resolved")
            or (kind == "errand" and subject["status"] not in ("in_progress", "pending_confirm"))
        ):
            raise AppError("INVALID_STATE_TRANSITION", 409, "当前状态不允许发起私信")
        peer_id = requester_id if user_id == owner_id else owner_id
        if not self.repository.user_active(peer_id):
            raise AppError("INVALID_STATE_TRANSITION", 409, "对方账号暂不可用")
        conversation_id = self.repository.insert_conversation(
            kind=kind, subject_id=subject_id, buyer_id=requester_id, seller_id=owner_id,
            now=utc_now(),
        )
        return self.detail(conversation_id, user_id, lock=True)

    def list_conversations(self, user_id: int, page: int, page_size: int):
        total, rows = self.repository.list_conversations(user_id, page, page_size)
        return ConversationPage(
            page=page,
            page_size=page_size,
            total=total,
            items=[self.summary_item(row) for row in rows],
        )

    def history(
        self, conversation_id: int, user_id: int, page: int, page_size: int, before_id: int | None
    ):
        self.require_conversation(conversation_id, user_id)
        total, rows = self.repository.list_messages(conversation_id, page, page_size, before_id)
        items = [MessageItem.model_validate(row) for row in rows]
        has_more = page * page_size < total
        return MessagePage(
            page=page,
            page_size=page_size,
            total=total,
            items=items,
            next_before_id=items[-1].id if items and has_more else None,
        )

    def send(
        self, conversation_id: int, user_id: int, content: str, *, image: bytes | None = None
    ):
        row = self.require_conversation(conversation_id, user_id)
        # Consistent lock order: business row, then conversation.
        kind, subject_id = subject_from_row(row)
        subject = self.repository.subject(kind, subject_id, lock=True)
        row = self.require_conversation(conversation_id, user_id, lock=True)
        if (
            subject is None or subject["is_deleted"] or subject["moderation_status"] != "normal"
            or (kind == "lost_found" and subject["status"] == "resolved")
            or (kind == "errand" and (
                subject["status"] not in ("in_progress", "pending_confirm")
                or subject["accepter_id"] != row["buyer_id"]
                or subject["publisher_id"] != row["seller_id"]
            ))
        ):
            raise AppError("INVALID_STATE_TRANSITION", 409, "相关信息已完结或不可用，暂不可发送消息")
        peer_id = row["seller_id"] if user_id == row["buyer_id"] else row["buyer_id"]
        if not self.repository.user_active(peer_id):
            raise AppError("INVALID_STATE_TRANSITION", 409, "对方账号暂不可用")
        message = self.repository.insert_message(
            conversation_id, user_id, content, utc_now(), image=image
        )
        return MessageItem.model_validate(message)

    def image(self, conversation_id: int, message_id: int, user_id: int) -> bytes:
        self.require_conversation(conversation_id, user_id)
        result = self.repository.image(conversation_id, message_id)
        if result is None:
            raise AppError("MESSAGE_NOT_FOUND", 404, "图片不存在或不属于此会话")
        return result

    def mark_read(self, conversation_id: int, user_id: int, through_id: int):
        self.require_conversation(conversation_id, user_id, lock=True)
        changed = self.repository.mark_read(conversation_id, user_id, through_id, utc_now())
        if changed is None:
            raise AppError("MESSAGE_NOT_FOUND", 404, "消息不存在或不属于此会话")
        return ReadResult(updated_count=changed)

    def unread_count(self, user_id: int):
        return UnreadCount(unread_count=self.repository.unread_count(user_id))
