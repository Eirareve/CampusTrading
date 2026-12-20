"""Decode and re-encode private images before persistence (never trust file names)."""
from io import BytesIO

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.exceptions import AppError

MAX_UPLOAD = 5 * 1024 * 1024
MAX_OUTPUT = 2 * 1024 * 1024
MAX_PIXELS = 20_000_000
FORMATS = {"JPEG", "PNG", "WEBP"}


def normalize_image(file: UploadFile) -> bytes:
    raw = file.file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise AppError("BAD_REQUEST", 400, "图片不能超过 5MB")
    try:
        with Image.open(BytesIO(raw), formats=list(FORMATS)) as source:
            if source.width * source.height > MAX_PIXELS:
                raise AppError("BAD_REQUEST", 400, "图片像素过大")
            if getattr(source, "n_frames", 1) != 1:
                raise AppError("BAD_REQUEST", 400, "暂不支持动图")
            # Apply orientation, cap dimensions and flatten transparency onto white.
            oriented = ImageOps.exif_transpose(source)
            oriented.thumbnail((2000, 2000))
            rgba = oriented.convert("RGBA")
            clean = Image.new("RGB", rgba.size, "white")
            clean.paste(rgba, mask=rgba.getchannel("A"))
            for quality in (88, 76, 60):
                output = BytesIO()
                clean.save(output, format="JPEG", quality=quality, optimize=True)
                if output.tell() <= MAX_OUTPUT:
                    return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise AppError("BAD_REQUEST", 400, "请选择有效的 JPG、PNG 或 WebP 图片") from exc
    raise AppError("BAD_REQUEST", 400, "图片压缩后仍过大")
