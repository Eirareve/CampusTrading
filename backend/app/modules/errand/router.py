from typing import Annotated

from fastapi import APIRouter, Path, Query, status

from app.core.dependencies import CurrentUser, OptionalUser, SessionDep
from app.core.response import ApiResponse, success_response
from app.modules.errand import service
from app.modules.errand.schemas import (
    ErrandCreateInput,
    ErrandDetail,
    ErrandPage,
    ErrandStatus,
    HallStatus,
    Participation,
    PersonalErrandItem,
    PersonalErrandPage,
    SortField,
    SortOrder,
)

router = APIRouter(tags=["Errands"])
personal_router = APIRouter(tags=["My Errands"])

COMMON_ERROR_RESPONSES = {
    401: {"model": ApiResponse[None], "description": "未登录或身份无效"},
    403: {"model": ApiResponse[None], "description": "权限不足或账号停用"},
    404: {"model": ApiResponse[None], "description": "跑腿任务不存在或不可见"},
    409: {"model": ApiResponse[None], "description": "重复接单或当前状态不允许操作"},
}


@router.get(
    "",
    response_model=ApiResponse[ErrandPage],
    summary="任务大厅",
    description="公开任务大厅，默认展示全部未下架任务，支持按四种状态、关键词检索与分页。",
)
def list_errands(
    db: SessionDep,
    page: Annotated[int, Query(ge=1, description="页码，从 1 开始")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    status_filter: Annotated[HallStatus | None, Query(alias="status")] = None,
    sort: SortField = "created_at",
    order: SortOrder = "desc",
):
    keyword_value = keyword.strip() if keyword else None
    data = service.list_hall(
        db,
        page=page,
        page_size=page_size,
        keyword=keyword_value,
        status=status_filter,
        sort=sort,
        order=order,
    )
    return success_response(data=data)


@router.post(
    "",
    response_model=ApiResponse[ErrandDetail],
    status_code=status.HTTP_201_CREATED,
    summary="发布跑腿任务",
    description="发布后任务状态为待接单；联系方式省略时使用当前用户手机号快照。",
    responses=COMMON_ERROR_RESPONSES,
)
def create_errand(
    payload: ErrandCreateInput,
    user: CurrentUser,
    db: SessionDep,
):
    return success_response(
        data=service.create(db, user, payload),
        message="发布成功",
    )


@personal_router.get(
    "",
    response_model=ApiResponse[PersonalErrandPage],
    summary="个人中心跑腿列表",
    responses=COMMON_ERROR_RESPONSES,
)
def list_personal_errands(
    user: CurrentUser,
    db: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    status_filter: Annotated[ErrandStatus | None, Query(alias="status")] = None,
    participation: Participation = "published",
):
    keyword_value = keyword.strip() if keyword else None
    data = service.list_personal(
        db,
        user=user,
        page=page,
        page_size=page_size,
        participation=participation,
        status=status_filter,
        keyword=keyword_value,
    )
    return success_response(data=data)


@personal_router.get(
    "/{errand_id}",
    response_model=ApiResponse[PersonalErrandItem],
    summary="个人中心跑腿详情",
    responses=COMMON_ERROR_RESPONSES,
)
def get_personal_errand_detail(
    errand_id: Annotated[int, Path(gt=0)],
    user: CurrentUser,
    db: SessionDep,
):
    return success_response(data=service.get_personal_detail(db, errand_id, user))


@router.get(
    "/{errand_id}",
    response_model=ApiResponse[ErrandDetail],
    summary="任务详情",
    description="公开查看任务详情；联系方式仅发布者/接单人可见，已完成任务全部隐藏。",
    responses=COMMON_ERROR_RESPONSES,
)
def get_errand_detail(
    errand_id: Annotated[int, Path(gt=0)],
    viewer: OptionalUser,
    db: SessionDep,
):
    viewer_id = viewer.id if viewer else None
    return success_response(data=service.get_detail(db, errand_id, viewer_id))


@router.post(
    "/{errand_id}/accept",
    response_model=ApiResponse[ErrandDetail],
    summary="接单",
    description="仅待接单任务可接取；并发接单只有一人成功，其余返回 409。",
    responses=COMMON_ERROR_RESPONSES,
)
def accept_errand(
    errand_id: Annotated[int, Path(gt=0)],
    user: CurrentUser,
    db: SessionDep,
):
    return success_response(
        data=service.accept(db, user, errand_id),
        message="接单成功",
    )


@router.post(
    "/{errand_id}/deliver",
    response_model=ApiResponse[ErrandDetail],
    summary="确认送达",
    description="仅接单人可对进行中的任务确认送达，成功后状态变为待确认。",
    responses=COMMON_ERROR_RESPONSES,
)
def deliver_errand(
    errand_id: Annotated[int, Path(gt=0)],
    user: CurrentUser,
    db: SessionDep,
):
    return success_response(
        data=service.deliver(db, user, errand_id),
        message="已确认送达，等待发布者确认完成",
    )


@router.post(
    "/{errand_id}/complete",
    response_model=ApiResponse[ErrandDetail],
    summary="确认完成",
    description="仅发布者可对已送达（待确认）的任务确认完成。",
    responses=COMMON_ERROR_RESPONSES,
)
def complete_errand(
    errand_id: Annotated[int, Path(gt=0)],
    user: CurrentUser,
    db: SessionDep,
):
    return success_response(
        data=service.complete(db, user, errand_id),
        message="任务已完成",
    )
