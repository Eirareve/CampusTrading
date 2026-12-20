from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Path, Query, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import AfterValidator

from app.core.dependencies import CurrentUser, SessionDep
from app.core.response import ApiResponse, success_response
from app.db.uow import UnitOfWork
from app.modules.message.image_upload import normalize_image
from app.modules.message.schema import (
    ID_PATTERN,
    ConversationCreate,
    ConversationItem,
    ConversationPage,
    Id,
    MessageCreate,
    MessageItem,
    MessagePage,
    MessageRead,
    ReadResult,
    UnreadCount,
    validate_id,
)
from app.modules.message.service import MessageService
from app.modules.message.websocket import hub


def disable_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(tags=["站内私信"], dependencies=[Depends(disable_cache)])
ConversationId = Annotated[str, Path(pattern=ID_PATTERN), AfterValidator(validate_id)]
Page = Annotated[int, Query(ge=1, le=1000000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def write_response(
    db, response_model, operation, *, background_tasks, recipients, status_code=200
):
    # Repository and service do not commit. Validate and serialize the whole
    # envelope inside the UoW so serialization failures roll back the write.
    with UnitOfWork(db):
        data = operation()
        envelope = response_model(code="SUCCESS", message="ok", data=data)
        response = JSONResponse(
            status_code=status_code,
            content=envelope.model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )
        user_ids = recipients(data)
    # Scheduling is strictly after the database commit succeeded.
    if user_ids:
        background_tasks.add_task(hub.publish, user_ids)
    return response


def conversation_recipients(db, conversation_id: str, user_id: int) -> set[int]:
    row = MessageService(db).require_conversation(int(conversation_id), user_id)
    return {row["buyer_id"], row["seller_id"]}


@router.post("/conversations", response_model=ApiResponse[ConversationItem])
def create_conversation(
    payload: ConversationCreate, user: CurrentUser, db: SessionDep, background_tasks: BackgroundTasks
):
    return write_response(
        db,
        ApiResponse[ConversationItem],
        lambda: MessageService(db).create_conversation(*payload.subject(), user.id),
        background_tasks=background_tasks,
        recipients=lambda data: {int(data.buyer_id), int(data.seller_id)},
    )


@router.get("/conversations", response_model=ApiResponse[ConversationPage])
def list_conversations(user: CurrentUser, db: SessionDep, page: Page = 1, page_size: PageSize = 20):
    return success_response(MessageService(db).list_conversations(user.id, page, page_size))


@router.get("/conversations/{conversation_id}", response_model=ApiResponse[ConversationItem])
def conversation_detail(conversation_id: ConversationId, user: CurrentUser, db: SessionDep):
    return success_response(MessageService(db).detail(int(conversation_id), user.id))


@router.get(
    "/conversations/{conversation_id}/messages", response_model=ApiResponse[MessagePage]
)
def list_messages(
    conversation_id: ConversationId,
    user: CurrentUser,
    db: SessionDep,
    page: Page = 1,
    page_size: PageSize = 20,
    before_id: Annotated[Id | None, Query()] = None,
):
    return success_response(
        MessageService(db).history(
            int(conversation_id),
            user.id,
            page,
            page_size,
            int(before_id) if before_id is not None else None,
        )
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    status_code=201,
    response_model=ApiResponse[MessageItem],
)
def send_message(
    conversation_id: ConversationId,
    payload: MessageCreate,
    user: CurrentUser,
    db: SessionDep,
    background_tasks: BackgroundTasks,
):
    return write_response(
        db,
        ApiResponse[MessageItem],
        lambda: MessageService(db).send(int(conversation_id), user.id, payload.content),
        background_tasks=background_tasks,
        recipients=lambda _: conversation_recipients(db, conversation_id, user.id),
        status_code=201,
    )


@router.post(
    "/conversations/{conversation_id}/images",
    status_code=201,
    response_model=ApiResponse[MessageItem],
)
def send_image(
    conversation_id: ConversationId,
    user: CurrentUser,
    db: SessionDep,
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File()],
):
    service = MessageService(db)
    service.require_conversation(int(conversation_id), user.id)
    image = normalize_image(file)
    return write_response(
        db,
        ApiResponse[MessageItem],
        lambda: service.send(int(conversation_id), user.id, "[图片]", image=image),
        background_tasks=background_tasks,
        recipients=lambda _: conversation_recipients(db, conversation_id, user.id),
        status_code=201,
    )


@router.get("/conversations/{conversation_id}/messages/{message_id}/image")
def get_image(
    conversation_id: ConversationId,
    message_id: ConversationId,
    user: CurrentUser,
    db: SessionDep,
):
    image = MessageService(db).image(int(conversation_id), int(message_id), user.id)
    return Response(
        content=image,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.patch("/conversations/{conversation_id}/read", response_model=ApiResponse[ReadResult])
def read_messages(
    conversation_id: ConversationId,
    payload: MessageRead,
    user: CurrentUser,
    db: SessionDep,
    background_tasks: BackgroundTasks,
):
    return write_response(
        db,
        ApiResponse[ReadResult],
        lambda: MessageService(db).mark_read(
            int(conversation_id), user.id, int(payload.through_message_id)
        ),
        background_tasks=background_tasks,
        recipients=lambda data: (
            conversation_recipients(db, conversation_id, user.id) if data.updated_count else set()
        ),
    )


@router.get("/unread-count", response_model=ApiResponse[UnreadCount])
def unread_count(user: CurrentUser, db: SessionDep):
    return success_response(MessageService(db).unread_count(user.id))
