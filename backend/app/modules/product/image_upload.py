from io import BytesIO
import os
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from PIL import Image
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import AppError

CONTENT_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000

STATIC_ROOT = Path(__file__).resolve().parents[3] / "static"
PRODUCT_UPLOAD_DIR = STATIC_ROOT / "uploads" / "products"


def _ensure_upload_dir() -> None:
    PRODUCT_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def validate_and_read(file: UploadFile) -> tuple[bytes, str, str]:
    """流式读取并校验图片，返回 (content, mime_type, extension)。"""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = file.file.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_FILE_BYTES:
            raise AppError(code="BAD_REQUEST", status_code=413, message="图片大小不能超过 5 MB")
        chunks.append(chunk)

    content = b"".join(chunks)
    if not content:
        raise AppError(code="BAD_REQUEST", status_code=400, message="图片内容不能为空")

    try:
        with Image.open(BytesIO(content), formats=list(CONTENT_TYPES)) as photo:
            if photo.width * photo.height > MAX_PIXELS or getattr(photo, "n_frames", 1) != 1:
                raise AppError(
                    code="BAD_REQUEST",
                    status_code=415,
                    message="请上传不超过 2000 万像素的静态照片",
                )
            photo.load()
            fmt = photo.format
            if fmt not in CONTENT_TYPES:
                raise AppError(code="BAD_REQUEST", status_code=415, message="仅支持 JPEG、PNG、WebP 图片")
            return content, CONTENT_TYPES[fmt], EXTENSIONS[fmt]
    except AppError:
        raise
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise AppError(
            code="BAD_REQUEST",
            status_code=415,
            message="请上传有效的 JPEG、PNG 或 WebP 图片",
        ) from exc


def save_product_image(file: UploadFile, db: Session) -> tuple[str, int, str]:
    content, mime_type, ext = validate_and_read(file)
    filename = f"{uuid4().hex}{ext}"
    if os.getenv("RENDER"):
        db.execute(
            text("INSERT INTO product_uploads (filename, mime_type, content) VALUES (:name, :mime, :body)"),
            {"name": filename, "mime": mime_type, "body": content},
        )
        db.commit()
    else:
        _ensure_upload_dir()
        (PRODUCT_UPLOAD_DIR / filename).write_bytes(content)

    return f"/static/uploads/products/{filename}", len(content), mime_type