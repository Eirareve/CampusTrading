from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    StringConstraints,
    model_validator,
)

MAX_ID = 2**64 - 1
ID_PATTERN = r"^[1-9][0-9]{0,19}$"


def validate_id(value: str) -> str:
    if int(value) > MAX_ID:
        raise ValueError("ID exceeds the unsigned BIGINT range")
    return value


def utc_datetime(value: datetime) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return value


def stringify_id(value: object) -> str:
    return str(value)


Id = Annotated[str, StringConstraints(pattern=ID_PATTERN), AfterValidator(validate_id)]
OutputId = Annotated[Id, BeforeValidator(stringify_id)]
UtcTime = Annotated[datetime, BeforeValidator(utc_datetime)]
MessageContent = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConversationCreate(RequestModel):
    product_id: Id | None = None
    lost_found_id: Id | None = None
    errand_id: Id | None = None

    @model_validator(mode="after")
    def exactly_one_subject(self):
        if sum(value is not None for value in (
            self.product_id, self.lost_found_id, self.errand_id
        )) != 1:
            raise ValueError("Exactly one of product_id, lost_found_id or errand_id is required")
        return self

    def subject(self) -> tuple[str, int]:
        if self.product_id is not None:
            return "product", int(self.product_id)
        if self.lost_found_id is not None:
            return "lost_found", int(self.lost_found_id)
        return "errand", int(self.errand_id)


class MessageCreate(RequestModel):
    content: MessageContent


class MessageRead(RequestModel):
    # The latest message that was actually displayed; never mark unseen arrivals.
    through_message_id: Id


class ConversationItem(BaseModel):
    id: OutputId
    product_id: OutputId | None
    lost_found_id: OutputId | None
    errand_id: OutputId | None
    subject_type: Literal["product", "lost_found", "errand"]
    subject_id: OutputId
    subject_title: str
    subject_status: str
    subject_location: str | None
    subject_end_location: str | None
    subject_fee_cents: OutputId | None = None
    subject_image_url: str | None = None
    can_send: bool
    buyer_id: OutputId
    seller_id: OutputId
    product_title: str | None
    product_status: str | None
    peer_id: OutputId
    peer_nickname: str
    peer_avatar_url: str
    peer_is_active: bool
    last_message_preview: str | None
    unread_count: int
    created_at: UtcTime
    updated_at: UtcTime


class MessageItem(BaseModel):
    id: OutputId
    conversation_id: OutputId
    sender_id: OutputId
    content: str
    message_type: Literal["text", "image"] = "text"
    read_at: UtcTime | None
    created_at: UtcTime


class ConversationPage(BaseModel):
    page: int
    page_size: int
    total: int
    items: list[ConversationItem]


class MessagePage(BaseModel):
    page: int
    page_size: int
    total: int
    items: list[MessageItem]
    next_before_id: Id | None


class ReadResult(BaseModel):
    updated_count: int


class UnreadCount(BaseModel):
    unread_count: int
