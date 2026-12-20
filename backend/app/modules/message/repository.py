from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    String,
    and_,
    case,
    column,
    func,
    insert,
    or_,
    select,
    table,
    update,
)
from sqlalchemy.orm import Session

from app.modules.auth.model import User
from app.modules.message.model import conversations, message_images, messages

C = conversations.c
M = messages.c
IMG = message_images.c
U = User.__table__.c

# Product is currently implemented with SQL, not a shared ORM model.
# Project only the public fields needed by messaging.
products = table(
    "products",
    column("id", BigInteger),
    column("seller_id", BigInteger),
    column("title", String),
    column("status", String),
    column("moderation_status", String),
    column("is_deleted", Boolean),
)
P = products.c
lost_found = table(
    "lost_found_items",
    column("id", BigInteger),
    column("publisher_id", BigInteger),
    column("item_name", String),
    column("location", String),
    column("image_content_type", String),
    column("status", String),
    column("moderation_status", String),
    column("is_deleted", Boolean),
)
L = lost_found.c
errands = table(
    "errands",
    column("id", BigInteger),
    column("publisher_id", BigInteger),
    column("accepter_id", BigInteger),
    column("start_location", String),
    column("end_location", String),
    column("item_desc", String),
    column("fee_cents", BigInteger),
    column("status", String),
    column("moderation_status", String),
    column("is_deleted", Boolean),
)
E = errands.c
SUBJECTS = {"product": products, "lost_found": lost_found, "errand": errands}


def subject_from_row(row):
    for kind in SUBJECTS:
        value = row[f"{kind}_id"]
        if value is not None:
            return kind, value
    raise ValueError("Conversation has no subject")


def subject_visible(columns):
    return and_(columns.is_deleted.is_(False), columns.moderation_status == "normal")



def participant(user_id: int):
    return or_(C.buyer_id == user_id, C.seller_id == user_id)


class MessageRepository:
    def __init__(self, db: Session):
        self.db = db

    def subject(self, kind: str, subject_id: int, *, lock: bool = False):
        source = SUBJECTS[kind]
        stmt = select(source).where(source.c.id == subject_id)
        if lock:
            stmt = stmt.with_for_update()
        return self.db.execute(stmt).mappings().one_or_none()

    def user_active(self, user_id: int) -> bool:
        return bool(self.db.scalar(select(U.is_active).where(U.id == user_id)))

    def owned_conversation(self, conversation_id: int, user_id: int, *, lock: bool = False):
        stmt = select(conversations).where(C.id == conversation_id, participant(user_id))
        if lock:
            stmt = stmt.with_for_update()
        return self.db.execute(stmt).mappings().one_or_none()

    def existing_conversation_id(self, kind: str, subject_id: int, buyer_id: int):
        # A locking read sees the committed row even when auth established an
        # earlier MySQL REPEATABLE READ snapshot.
        stmt = (
            select(C.id)
            .where(C[f"{kind}_id"] == subject_id, C.buyer_id == buyer_id)
            .with_for_update()
        )
        return self.db.scalar(stmt)

    def insert_conversation(
        self, *, kind: str, subject_id: int, buyer_id: int, seller_id: int, now: datetime
    ):
        result = self.db.execute(
            insert(conversations).values(
                **{f"{kind}_id": subject_id},
                buyer_id=buyer_id,
                seller_id=seller_id,
                created_at=now,
                updated_at=now,
            )
        )
        return result.inserted_primary_key[0]

    def summary_query(self, user_id: int):
        peer_id = case((C.buyer_id == user_id, C.seller_id), else_=C.buyer_id)
        last_message = (
            select(func.substr(M.content, 1, 160))
            .where(M.conversation_id == C.id)
            .order_by(M.id.desc())
            .limit(1)
            .correlate(conversations)
            .scalar_subquery()
        )
        unread = (
            select(func.count())
            .select_from(messages)
            .where(M.conversation_id == C.id, M.sender_id != user_id, M.read_at.is_(None))
            .correlate(conversations)
            .scalar_subquery()
        )
        product_visible = subject_visible(P)
        lost_visible = subject_visible(L)
        errand_visible = subject_visible(E)
        errand_participants = (E.accepter_id == C.buyer_id) & (E.publisher_id == C.seller_id)
        subject_type = case(
            (C.product_id.is_not(None), "product"),
            (C.lost_found_id.is_not(None), "lost_found"),
            else_="errand",
        )
        return (
            select(
                *C,
                subject_type.label("subject_type"),
                func.coalesce(C.product_id, C.lost_found_id, C.errand_id).label("subject_id"),
                func.coalesce(
                    P.title, L.item_name, func.substr(E.item_desc, 1, 120)
                ).label("subject_title"),
                func.coalesce(P.status, L.status, E.status).label("subject_status"),
                case((lost_visible, L.location), (errand_visible, E.start_location)).label(
                    "subject_location"
                ),
                case((errand_visible, E.end_location)).label("subject_end_location"),
                case((errand_visible, E.fee_cents)).label("subject_fee_cents"),
                case(
                    (C.product_id.is_not(None), product_visible),
                    (C.lost_found_id.is_not(None), lost_visible & (L.status != "resolved")),
                    else_=errand_visible & errand_participants
                    & E.status.in_(("in_progress", "pending_confirm")),
                ).label("subject_open"),
                case((lost_visible & L.image_content_type.is_not(None), L.id)).label(
                    "subject_image_id"
                ),
                P.title.label("product_title"),
                P.status.label("product_status"),
                U.id.label("peer_id"),
                U.nickname.label("peer_nickname"),
                U.avatar_url.label("peer_avatar_url"),
                U.is_active.label("peer_is_active"),
                last_message.label("last_message_preview"),
                unread.label("unread_count"),
            )
            .select_from(
                conversations.outerjoin(products, P.id == C.product_id)
                .outerjoin(lost_found, L.id == C.lost_found_id)
                .outerjoin(errands, E.id == C.errand_id)
                .join(User.__table__, U.id == peer_id)
            )
            .where(participant(user_id))
        )

    def summary(self, conversation_id: int, user_id: int, *, lock: bool = False):
        stmt = self.summary_query(user_id).where(C.id == conversation_id)
        if lock:
            stmt = stmt.with_for_update()
        return self.db.execute(stmt).mappings().one_or_none()

    def list_conversations(self, user_id: int, page: int, page_size: int):
        total = self.db.scalar(
            select(func.count()).select_from(conversations).where(participant(user_id))
        ) or 0
        stmt = (
            self.summary_query(user_id)
            .order_by(C.updated_at.desc(), C.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return total, list(self.db.execute(stmt).mappings())

    def list_messages(
        self, conversation_id: int, page: int, page_size: int, before_id: int | None
    ):
        filters = [M.conversation_id == conversation_id]
        if before_id is not None:
            filters.append(M.id < before_id)
        total = self.db.scalar(select(func.count()).select_from(messages).where(*filters)) or 0
        stmt = (
            select(
                *M,
                case(
                    (IMG.message_id.is_not(None), "image"), else_="text"
                ).label("message_type"),
            )
            .select_from(messages.outerjoin(message_images, IMG.message_id == M.id))
            .where(*filters)
            .order_by(M.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return total, list(self.db.execute(stmt).mappings())

    def insert_message(
        self, conversation_id: int, sender_id: int, content: str, now: datetime,
        *, image: bytes | None = None,
    ):
        result = self.db.execute(
            insert(messages).values(
                conversation_id=conversation_id,
                sender_id=sender_id,
                content=content,
                created_at=now,
            )
        )
        message_id = result.inserted_primary_key[0]
        if image is not None:
            self.db.execute(insert(message_images).values(message_id=message_id, data=image))
        self.db.execute(
            update(conversations).where(C.id == conversation_id).values(updated_at=now)
        )
        row = self.db.execute(select(messages).where(M.id == message_id)).mappings().one()
        return {**row, "message_type": "image" if image is not None else "text"}

    def image(self, conversation_id: int, message_id: int):
        return self.db.scalar(
            select(IMG.data)
            .select_from(message_images.join(messages, M.id == IMG.message_id))
            .where(M.conversation_id == conversation_id, M.id == message_id)
        )

    def mark_read(self, conversation_id: int, user_id: int, through_id: int, now: datetime):
        exists = self.db.scalar(
            select(M.id)
            .where(M.conversation_id == conversation_id, M.id == through_id)
            .with_for_update()
        )
        if exists is None:
            return None
        result = self.db.execute(
            update(messages)
            .where(
                M.conversation_id == conversation_id,
                M.id <= through_id,
                M.sender_id != user_id,
                M.read_at.is_(None),
            )
            .values(read_at=now)
        )
        return result.rowcount

    def unread_count(self, user_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(messages.join(conversations, C.id == M.conversation_id))
            .where(participant(user_id), M.sender_id != user_id, M.read_at.is_(None))
        )
        return self.db.scalar(stmt) or 0
