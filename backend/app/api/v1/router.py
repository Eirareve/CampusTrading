from fastapi import APIRouter

from app.modules.admin import router as admin_router
from app.modules.auth import router as auth_router
from app.modules.errand import router as errand_router
from app.modules.lost_found import router as lost_found_router
from app.modules.message import router as message_router
from app.modules.message import websocket as message_ws
from app.modules.product import router as product_router
from app.modules.user import router as user_router

api_router = APIRouter()

api_router.include_router(
    auth_router.router,
    prefix="/auth",
)

api_router.include_router(
    user_router.router,
    prefix="/users",
)

api_router.include_router(
    product_router.router,
    prefix="/products",
    tags=["二手商品"],
)

api_router.include_router(
    product_router.personal_router,
    prefix="/users/me/products",
    tags=["我的商品"],
)

api_router.include_router(
    lost_found_router.router,
    prefix="/lost-found",
    tags=["失物招领"],
)

api_router.include_router(
    lost_found_router.personal_router,
    prefix="/users/me/lost-found",
    tags=["我的失物"],
)

api_router.include_router(
    errand_router.router,
    prefix="/errands",
    tags=["跑腿服务"],
)

api_router.include_router(
    errand_router.personal_router,
    prefix="/users/me/errands",
    tags=["我的跑腿"],
)

api_router.include_router(
    admin_router.router,
    prefix="/admin",
)

api_router.include_router(
    message_router.router,
    prefix="/messages",
)

api_router.include_router(
    message_ws.router,
    prefix="/messages",
)
