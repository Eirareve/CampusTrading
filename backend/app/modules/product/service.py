import os
import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import AppError

from .image_upload import PRODUCT_UPLOAD_DIR
from .schema import (
    PersonalProductItem,
    PersonalProductPage,
    ProductCategoryItem,
    ProductCreate,
    ProductDetailData,
    ProductItem,
    ProductListData,
    format_utc_iso,
)

ALLOWED_UPDATE_FIELDS = frozenset(
    {"title", "price_cents", "description", "category_id", "contact_info"}
)

IMAGE_URL_RE = re.compile(
    r"^/static/uploads/products/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)$",
    re.IGNORECASE,
)

MIME_BY_EXT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _escape_like(keyword: str) -> str:
    return keyword.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _format_price(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def _parse_price_cents(price_cents: int | None, price_str: str | None) -> int:
    if price_cents is not None:
        if price_cents <= 0:
            raise AppError(code="BAD_REQUEST", status_code=400, message="商品价格必须大于 0")
        return price_cents
    if price_str is not None and price_str.strip():
        try:
            dec = Decimal(price_str.strip())
        except (InvalidOperation, ValueError) as exc:
            raise AppError(code="BAD_REQUEST", status_code=400, message="商品价格格式不正确") from exc
        if dec <= 0:
            raise AppError(code="BAD_REQUEST", status_code=400, message="商品价格必须大于 0")
        if dec.as_tuple().exponent < -2:
            raise AppError(code="BAD_REQUEST", status_code=400, message="商品价格最多保留两位小数")
        cents = int(dec * 100)
        if cents <= 0:
            raise AppError(code="BAD_REQUEST", status_code=400, message="商品价格必须大于 0")
        return cents
    raise AppError(code="BAD_REQUEST", status_code=400, message="商品价格不能为空")


def _validate_image_urls(images: list[str], *, required: bool = True) -> list[str]:
    cleaned = [str(img).strip() for img in images if str(img).strip()]
    if required and not cleaned:
        raise AppError(code="BAD_REQUEST", status_code=400, message="商品至少需要上传 1 张图片")
    if len(cleaned) > 6:
        raise AppError(code="BAD_REQUEST", status_code=400, message="商品图片最多 6 张")
    if len(cleaned) != len(set(cleaned)):
        raise AppError(code="BAD_REQUEST", status_code=400, message="商品图片不能重复")
    for url in cleaned:
        if ".." in url or "\\" in url or not IMAGE_URL_RE.match(url):
            raise AppError(
                code="BAD_REQUEST",
                status_code=400,
                message="商品图片地址无效，仅支持本站上传的图片",
            )
    return cleaned


def _image_metadata(db: Session, url: str) -> tuple[int, str]:
    filename = url.rsplit("/", 1)[-1]
    if os.getenv("RENDER") and re.fullmatch(r"[0-9a-f]{32}\.(?:jpg|png|webp)", filename):
        row = db.execute(
            text("SELECT OCTET_LENGTH(content), mime_type FROM product_uploads WHERE filename=:name"),
            {"name": filename},
        ).first()
        if row is None:
            raise AppError(code="BAD_REQUEST", status_code=400, message="商品图片不存在，请重新上传")
        return row[0], row[1]
    path = PRODUCT_UPLOAD_DIR / filename
    if path.is_file():
        size = path.stat().st_size
        if 0 < size <= 5 * 1024 * 1024:
            return size, MIME_BY_EXT.get(path.suffix.lower(), "image/jpeg")
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    return 100000, MIME_BY_EXT.get(ext, "image/jpeg")


def _ensure_category_exists(db: Session, category_id: int) -> None:
    exists = db.execute(
        text("SELECT id FROM product_categories WHERE id = :id AND is_enabled = 1"),
        {"id": category_id},
    ).scalar()
    if not exists:
        raise AppError(code="BAD_REQUEST", status_code=400, message="商品分类不存在或已停用")


def _insert_images(db: Session, product_id: int, images: list[str]) -> None:
    for index, image_url in enumerate(images, start=1):
        size, mime_type = _image_metadata(db, image_url)
        db.execute(
            text(
                """
                INSERT INTO product_images
                    (product_id, image_url, file_size_bytes, mime_type, sort_order)
                VALUES
                    (:product_id, :image_url, :file_size_bytes, :mime_type, :sort_order)
                """
            ),
            {
                "product_id": product_id,
                "image_url": image_url,
                "file_size_bytes": size,
                "mime_type": mime_type,
                "sort_order": index,
            },
        )


def _visible_contact(row) -> str | None:
    if row["status"] == "off_shelf" or row["moderation_status"] == "taken_down":
        return None
    return row["contact_info"]


def _to_personal_item(row) -> PersonalProductItem:
    return PersonalProductItem(
        id=str(row["id"]),
        seller_id=str(row["seller_id"]),
        publisher_nickname=row["seller_name"],
        title=row["title"],
        price_cents=int(row["price_cents"]),
        description=row["description"],
        category_id=int(row["category_id"]),
        category_name=row["category_name"],
        cover_url=row["cover_url"],
        contact_info=_visible_contact(row),
        status=row["status"],
        moderation_status=row["moderation_status"],
        taken_down_reason=row["taken_down_reason"],
        off_shelf_at=format_utc_iso(row["off_shelf_at"]),
        created_at=format_utc_iso(row["created_at"]),
        updated_at=format_utc_iso(row["updated_at"]),
    )


def list_categories(db: Session) -> list[ProductCategoryItem]:
    rows = db.execute(
        text(
            "SELECT id, code, name, sort_order FROM product_categories "
            "WHERE is_enabled = 1 ORDER BY sort_order ASC, id ASC"
        )
    ).mappings().all()
    return [
        ProductCategoryItem(
            id=int(row["id"]),
            code=row["code"],
            name=row["name"],
            sort_order=int(row["sort_order"]),
        )
        for row in rows
    ]


def get_products_from_db(
    db: Session,
    page: int,
    page_size: int,
    *,
    keyword: str | None = None,
    category_id: int | None = None,
    sort: str = "created_at",
    order: str = "desc",
) -> ProductListData:
    conditions = [
        "p.is_deleted = 0",
        "p.moderation_status = 'normal'",
        "p.status = 'on_sale'",
    ]
    params: dict = {"limit": page_size, "offset": (page - 1) * page_size}

    if keyword:
        conditions.append(
            "(p.title LIKE :kw ESCAPE '!' OR p.description LIKE :kw ESCAPE '!' "
            "OR u.nickname LIKE :kw ESCAPE '!' OR c.name LIKE :kw ESCAPE '!')"
        )
        params["kw"] = f"%{_escape_like(keyword)}%"

    if category_id:
        conditions.append("p.category_id = :category_id")
        params["category_id"] = category_id

    where_sql = " AND ".join(conditions)
    order_column = {"created_at": "p.created_at", "price": "p.price_cents"}.get(
        sort, "p.created_at"
    )
    order_dir = "ASC" if order == "asc" else "DESC"

    count_sql = text(
        f"""
        SELECT COUNT(*)
        FROM products p
        JOIN users u ON p.seller_id = u.id
        JOIN product_categories c ON p.category_id = c.id
        WHERE {where_sql}
        """
    )
    total = db.execute(count_sql, params).scalar() or 0

    query_sql = text(
        f"""
        SELECT p.id, p.seller_id, p.category_id, p.title, p.price_cents,
               p.status, p.moderation_status, p.created_at,
               u.nickname AS seller_name,
               c.name AS category_name,
               (SELECT pi.image_url FROM product_images pi
                WHERE pi.product_id = p.id
                ORDER BY pi.sort_order ASC, pi.id ASC LIMIT 1) AS cover_image_url
        FROM products p
        JOIN users u ON p.seller_id = u.id
        JOIN product_categories c ON p.category_id = c.id
        WHERE {where_sql}
        ORDER BY {order_column} {order_dir}, p.id DESC
        LIMIT :limit OFFSET :offset
        """
    )
    rows = db.execute(query_sql, params).mappings().all()

    items = [
        ProductItem(
            id=row["id"],
            seller_id=str(row["seller_id"]),
            title=row["title"],
            price=_format_price(int(row["price_cents"])),
            price_cents=int(row["price_cents"]),
            category_id=int(row["category_id"]),
            category_name=row["category_name"],
            seller_name=row["seller_name"],
            cover_image_url=row["cover_image_url"],
            status=row["status"],
            moderation_status=row["moderation_status"],
            created_at=format_utc_iso(row["created_at"]),
        )
        for row in rows
    ]

    return ProductListData(page=page, page_size=page_size, total=total, items=items)


def get_product_detail(db: Session, product_id: int) -> ProductDetailData | None:
    sql = text(
        """
        SELECT p.*, u.nickname AS seller_name, c.name AS category_name
        FROM products p
        JOIN users u ON p.seller_id = u.id
        JOIN product_categories c ON p.category_id = c.id
        WHERE p.id = :id AND p.is_deleted = 0
        """
    )
    row = db.execute(sql, {"id": product_id}).mappings().first()
    if not row:
        return None

    img_sql = text(
        "SELECT image_url FROM product_images WHERE product_id = :id ORDER BY sort_order ASC, id ASC"
    )
    imgs = list(db.execute(img_sql, {"id": product_id}).scalars().all())

    return ProductDetailData(
        id=row["id"],
        seller_id=str(row["seller_id"]),
        title=row["title"],
        price=_format_price(int(row["price_cents"])),
        price_cents=int(row["price_cents"]),
        category_id=int(row["category_id"]),
        category_name=row["category_name"],
        seller_name=row["seller_name"],
        description=row["description"],
        contact_info=_visible_contact(row),
        status=row["status"],
        moderation_status=row["moderation_status"],
        off_shelf_at=format_utc_iso(row["off_shelf_at"]),
        created_at=format_utc_iso(row["created_at"]),
        updated_at=format_utc_iso(row["updated_at"]),
        images=imgs,
    )


def list_personal_products(
    db: Session,
    *,
    seller_id: int,
    page: int,
    page_size: int,
    keyword: str | None = None,
    status_filter: str | None = None,
) -> PersonalProductPage:
    conditions = ["p.is_deleted = 0", "p.seller_id = :seller_id"]
    params: dict = {"seller_id": seller_id}

    if status_filter == "taken_down":
        conditions.append("p.moderation_status = 'taken_down'")
    elif status_filter in ("on_sale", "off_shelf"):
        conditions.append("p.moderation_status = 'normal'")
        conditions.append("p.status = :status")
        params["status"] = status_filter

    if keyword:
        conditions.append(
            "(p.title LIKE :kw ESCAPE '!' OR p.description LIKE :kw ESCAPE '!')"
        )
        params["kw"] = f"%{_escape_like(keyword)}%"

    where_sql = " AND ".join(conditions)
    total = (
        db.execute(text(f"SELECT COUNT(*) FROM products p WHERE {where_sql}"), params).scalar()
        or 0
    )

    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    rows = (
        db.execute(
            text(
                f"""
                SELECT p.*, u.nickname AS seller_name, c.name AS category_name,
                       (SELECT pi.image_url FROM product_images pi
                        WHERE pi.product_id = p.id
                        ORDER BY pi.sort_order ASC, pi.id ASC LIMIT 1) AS cover_url
                FROM products p
                JOIN users u ON p.seller_id = u.id
                JOIN product_categories c ON p.category_id = c.id
                WHERE {where_sql}
                ORDER BY p.created_at DESC, p.id DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
        .mappings()
        .all()
    )

    return PersonalProductPage(
        page=page,
        page_size=page_size,
        total=total,
        items=[_to_personal_item(row) for row in rows],
    )


def get_personal_product_detail(
    db: Session, product_id: int, seller_id: int
) -> PersonalProductItem:
    sql = text(
        """
        SELECT p.*, u.nickname AS seller_name, c.name AS category_name,
               (SELECT pi.image_url FROM product_images pi
                WHERE pi.product_id = p.id
                ORDER BY pi.sort_order ASC, pi.id ASC LIMIT 1) AS cover_url
        FROM products p
        JOIN users u ON p.seller_id = u.id
        JOIN product_categories c ON p.category_id = c.id
        WHERE p.id = :id AND p.is_deleted = 0
        """
    )
    row = db.execute(sql, {"id": product_id}).mappings().first()
    if not row:
        raise AppError(code="PRODUCT_NOT_FOUND", status_code=404, message="商品不存在")
    if int(row["seller_id"]) != seller_id:
        raise AppError(code="FORBIDDEN", status_code=403, message="仅卖家本人可查看该商品记录")
    return _to_personal_item(row)


def off_shelf_product(db: Session, product_id: int, seller_id: int) -> None:
    row = (
        db.execute(
            text(
                "SELECT seller_id, status, moderation_status FROM products "
                "WHERE id = :id AND is_deleted = 0"
            ),
            {"id": product_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise AppError(code="PRODUCT_NOT_FOUND", status_code=404, message="商品不存在")
    if int(row["seller_id"]) != seller_id:
        raise AppError(code="FORBIDDEN", status_code=403, message="仅卖家本人可下架该商品")
    if row["moderation_status"] != "normal":
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            status_code=409,
            message="该商品已违规下架，无法重复操作",
        )
    if row["status"] != "on_sale":
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            status_code=409,
            message="商品当前不处于在售状态",
        )

    db.execute(
        text(
            "UPDATE products SET status = 'off_shelf', off_shelf_at = :now "
            "WHERE id = :id AND is_deleted = 0"
        ),
        {"id": product_id, "now": _utc_now()},
    )
    db.commit()


def on_shelf_product(db: Session, product_id: int, seller_id: int) -> None:
    row = (
        db.execute(
            text(
                "SELECT seller_id, status, moderation_status FROM products "
                "WHERE id = :id AND is_deleted = 0"
            ),
            {"id": product_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise AppError(code="PRODUCT_NOT_FOUND", status_code=404, message="商品不存在")
    if int(row["seller_id"]) != seller_id:
        raise AppError(code="FORBIDDEN", status_code=403, message="仅卖家本人可重新上架该商品")
    if row["moderation_status"] != "normal":
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            status_code=409,
            message="违规下架商品不可由卖家恢复",
        )
    if row["status"] != "off_shelf":
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            status_code=409,
            message="商品当前不处于已下架状态",
        )

    db.execute(
        text(
            "UPDATE products SET status = 'on_sale', off_shelf_at = NULL "
            "WHERE id = :id AND is_deleted = 0"
        ),
        {"id": product_id},
    )
    db.commit()


def update_product(db: Session, product_id: int, seller_id: int, data: dict) -> None:
    row = (
        db.execute(
            text(
                "SELECT seller_id, moderation_status FROM products WHERE id = :id AND is_deleted = 0"
            ),
            {"id": product_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise AppError(code="PRODUCT_NOT_FOUND", status_code=404, message="商品不存在")
    if int(row["seller_id"]) != seller_id:
        raise AppError(code="FORBIDDEN", status_code=403, message="仅卖家本人可编辑该商品")
    if row["moderation_status"] != "normal":
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            status_code=409,
            message="违规下架商品不可编辑",
        )

    payload = dict(data)

    if "price" in payload or "price_cents" in payload:
        price_str = payload.pop("price", None)
        price_cents = payload.pop("price_cents", None)
        if price_str is not None or price_cents is not None:
            payload["price_cents"] = _parse_price_cents(price_cents, price_str)

    images = payload.pop("images", None)
    validated_images: list[str] | None = None
    if images is not None:
        validated_images = _validate_image_urls(images, required=True)

    if "category_id" in payload and payload["category_id"] is not None:
        _ensure_category_exists(db, int(payload["category_id"]))

    set_clauses = []
    params: dict = {"id": product_id}
    for key, value in payload.items():
        if key in ALLOWED_UPDATE_FIELDS and value is not None:
            if key in ("title", "description", "contact_info"):
                value = str(value).strip()
                if not value:
                    raise AppError(code="BAD_REQUEST", status_code=400, message="字段不能为空")
            set_clauses.append(f"{key} = :{key}")
            params[key] = value

    if not set_clauses and validated_images is None:
        raise AppError(code="BAD_REQUEST", status_code=400, message="没有提供要修改的数据")

    try:
        if set_clauses:
            db.execute(
                text(f"UPDATE products SET {', '.join(set_clauses)} WHERE id = :id AND is_deleted = 0"),
                params,
            )
        if validated_images is not None:
            db.execute(text("DELETE FROM product_images WHERE product_id = :id"), {"id": product_id})
            _insert_images(db, product_id, validated_images)
        db.commit()
    except AppError:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise AppError(code="INTERNAL_ERROR", status_code=500, message="商品修改失败") from exc


def create_product(db: Session, seller_id: int, data: ProductCreate) -> int:
    price_cents = _parse_price_cents(data.price_cents, data.price)
    images = _validate_image_urls(data.images, required=True)
    _ensure_category_exists(db, data.category_id)

    title = data.title.strip()
    description = data.description.strip()
    contact_info = data.contact_info.strip()
    if not title or not description or not contact_info:
        raise AppError(
            code="BAD_REQUEST",
            status_code=400,
            message="商品标题、描述和联系方式不能为空",
        )

    try:
        result = db.execute(
            text(
                """
                INSERT INTO products
                    (seller_id, category_id, title, price_cents, description, contact_info, status)
                VALUES
                    (:seller_id, :category_id, :title, :price_cents, :description, :contact_info, 'on_sale')
                """
            ),
            {
                "seller_id": seller_id,
                "category_id": data.category_id,
                "title": title,
                "price_cents": price_cents,
                "description": description,
                "contact_info": contact_info,
            },
        )
        product_id = int(result.lastrowid)
        _insert_images(db, product_id, images)
        db.commit()
        return product_id
    except AppError:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise AppError(
            code="INTERNAL_ERROR",
            status_code=500,
            message="商品发布失败，请检查分类和输入信息",
        ) from exc