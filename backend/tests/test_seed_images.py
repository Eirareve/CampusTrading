"""Keep the demo database's static URLs in sync with the Docker build context."""

import re
from pathlib import Path

from PIL import Image


def test_seed_images():
    backend = Path(__file__).resolve().parents[1]
    sql = (backend.parent / "db/init/02_seed.sql").read_text(encoding="utf-8")
    urls = set(re.findall(r"'(/static/[^']+)'", sql))
    assert urls, "Expected static images in the demo seed"
    products = {
        url: (int(size), mime)
        for url, size, mime in re.findall(
            r"'(/static/uploads/products/[^']+)',\s*(\d+),\s*'(image/[^']+)'", sql
        )
    }
    for url in sorted(urls):
        path = backend / url.lstrip("/")
        with Image.open(path) as image:
            image.load()
            if url.startswith("/static/uploads/products/"):
                assert (path.stat().st_size, image.get_format_mimetype()) == products[url], url
