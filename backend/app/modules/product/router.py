from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Path, Query, UploadFile

from app.core.dependencies import CurrentUser, SessionDep
from app.core.response import ApiResponse, success_response

from .image_upload import save_product_image
from .schema import (
    MyProductStatus,
    PersonalProductItem,
    PersonalProductPage,
    ProductCategoryItem,
    ProductCreate,
    ProductDetailData,
    ProductImageUploadData,
    ProductListData,
    ProductOffShelfData,
    ProductSort,
    ProductUpdate,
    SortOrder,
)
from .service import (
    create_product,
    get_personal_product_detail,
    get_product_detail,
    get_products_from_db,
    list_categories,
    list_personal_products,
    off_shelf_product,
    on_shelf_product,
    update_product,
)

router = APIRouter()
personal_router = APIRouter(tags=["My Products"])


@router.get("", response_model=ApiResponse[ProductListData])
def get_products(
    db: SessionDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    category_id: Annotated[int | None, Query(gt=0)] = None,
    sort: ProductSort = "created_at",
    order: SortOrder = "desc",
):
    data = get_products_from_db(
        db,
        page,
        page_size,
        keyword=keyword.strip() if keyword else None,
        category_id=category_id,
        sort=sort,
        order=order,
    )
    return success_response(data=data)


@router.get("/categories", response_model=ApiResponse[list[ProductCategoryItem]])
def get_product_categories(db: SessionDep):
    return success_response(data=list_categories(db))


@router.post("/images", response_model=ApiResponse[ProductImageUploadData])
def upload_product_image(
    user: CurrentUser,
    db: SessionDep,
    file: Annotated[UploadFile, File()],
):
    url, size, mime = save_product_image(file, db)
    return success_response(
        data=ProductImageUploadData(url=url, file_size_bytes=size, mime_type=mime),
        message="图片上传成功",
    )


@router.get("/{product_id}", response_model=ApiResponse[ProductDetailData])
def get_product(product_id: Annotated[int, Path(gt=0)], db: SessionDep):
    data = get_product_detail(db, product_id)
    if not data:
        raise HTTPException(status_code=404, detail="商品不存在或已失效")
    return success_response(data=data)


@router.put("/{product_id}/off-shelf", response_model=ApiResponse[ProductOffShelfData])
def off_shelf(product_id: Annotated[int, Path(gt=0)], user: CurrentUser, db: SessionDep):
    off_shelf_product(db, product_id, user.id)
    return success_response(
        data=ProductOffShelfData(id=product_id, status="off_shelf"),
        message="下架成功",
    )


@router.put("/{product_id}/on-shelf", response_model=ApiResponse[ProductOffShelfData])
def on_shelf(product_id: Annotated[int, Path(gt=0)], user: CurrentUser, db: SessionDep):
    on_shelf_product(db, product_id, user.id)
    return success_response(
        data=ProductOffShelfData(id=product_id, status="on_sale"),
        message="上架成功",
    )


@router.put("/{product_id}", response_model=ApiResponse[dict])
def edit_product(
    product_id: Annotated[int, Path(gt=0)],
    payload: ProductUpdate,
    user: CurrentUser,
    db: SessionDep,
):
    data = payload.model_dump(exclude_unset=True)
    update_product(db, product_id, user.id, data)
    return success_response(message="修改成功")


@router.post("", response_model=ApiResponse[dict])
def publish_product(payload: ProductCreate, user: CurrentUser, db: SessionDep):
    product_id = create_product(db, user.id, payload)
    return success_response(data={"id": product_id}, message="发布成功")


@personal_router.get("", response_model=ApiResponse[PersonalProductPage])
def get_my_products(
    user: CurrentUser,
    db: SessionDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    status: MyProductStatus = "all",
):
    keyword_value = keyword.strip() if keyword else None
    data = list_personal_products(
        db,
        seller_id=user.id,
        page=page,
        page_size=page_size,
        keyword=keyword_value,
        status_filter=status,
    )
    return success_response(data=data)


@personal_router.get("/{product_id}", response_model=ApiResponse[PersonalProductItem])
def get_my_product_detail(
    product_id: Annotated[int, Path(gt=0)],
    user: CurrentUser,
    db: SessionDep,
):
    return success_response(data=get_personal_product_detail(db, product_id, user.id))