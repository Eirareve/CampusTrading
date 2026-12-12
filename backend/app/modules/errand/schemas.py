from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints

ErrandStatus = Literal["pending", "in_progress", "pending_confirm", "completed"]
HallStatus = ErrandStatus
SortField = Literal["created_at", "id"]
SortOrder = Literal["asc", "desc"]

LocationText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
DescText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
ContactText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def _to_utc_z(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    value = value.astimezone(UTC)
    return value.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


UtcDatetime = Annotated[datetime, PlainSerializer(_to_utc_z, return_type=str, when_used="json")]


class ErrandCreateInput(BaseModel):
    """发布跑腿任务。联系方式可省略，默认使用当前用户资料中的手机号快照。"""

    model_config = ConfigDict(extra="forbid")

    start_location: LocationText
    end_location: LocationText
    fee_cents: int = Field(gt=0, le=10_000_000, description="跑腿费，单位：分")
    item_desc: DescText
    contact_info: ContactText | None = None


class UserBrief(BaseModel):
    id: str
    nickname: str
    avatar_url: str


class ErrandListItem(BaseModel):
    id: str
    publisher_id: str
    publisher_nickname: str
    accepter_id: str | None = None
    accepter_nickname: str | None = None
    publisher: UserBrief
    accepter: UserBrief | None = None
    start_location: str
    end_location: str
    fee_cents: int
    item_desc: str
    status: ErrandStatus
    accepted_at: UtcDatetime | None = None
    delivered_at: UtcDatetime | None = None
    completed_at: UtcDatetime | None = None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class ErrandDetail(BaseModel):
    id: str
    publisher_id: str
    publisher_nickname: str
    accepter_id: str | None = None
    accepter_nickname: str | None = None
    publisher: UserBrief
    accepter: UserBrief | None = None
    start_location: str
    end_location: str
    fee_cents: int
    item_desc: str
    contact_info: str | None = None
    status: ErrandStatus
    accepted_at: UtcDatetime | None = None
    delivered_at: UtcDatetime | None = None
    completed_at: UtcDatetime | None = None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class ErrandPage(BaseModel):
    page: int
    page_size: int
    total: int
    items: list[ErrandListItem]


Participation = Literal["published", "accepted"]


class PersonalErrandItem(BaseModel):
    id: str
    publisher_id: str
    publisher_nickname: str
    accepter_id: str | None = None
    accepter_nickname: str | None = None
    publisher: UserBrief
    accepter: UserBrief | None = None
    start_location: str
    end_location: str
    fee_cents: int
    item_desc: str
    contact_info: str | None = None
    status: ErrandStatus
    moderation_status: str
    taken_down_reason: str | None = None
    accepted_at: UtcDatetime | None = None
    delivered_at: UtcDatetime | None = None
    completed_at: UtcDatetime | None = None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class PersonalErrandPage(BaseModel):
    page: int
    page_size: int
    total: int
    items: list[PersonalErrandItem]
