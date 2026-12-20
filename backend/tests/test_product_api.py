from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import security
from app.core.exceptions import register_exception_handlers
from app.core.security import create_access_token
from app.db.session import get_db
from app.main import app as main_app
from app.modules.product.router import personal_router
from app.modules.product.router import router as product_router

API = "/api/v1/products"
PERSONAL_API = "/api/v1/users/me/products"


def _headers(user_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: SimpleNamespace(
            jwt_secret_key=SecretStr("test-only-" + "p" * 64),
            jwt_access_token_expire_minutes=120,
        ),
    )
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        conn.exec_driver_sql(
            """CREATE TABLE users (
                id INTEGER PRIMARY KEY, username TEXT NOT NULL, password_hash TEXT NOT NULL,
                nickname TEXT NOT NULL, phone TEXT NOT NULL,
                avatar_url TEXT NOT NULL DEFAULT '/static/avatars/default.png',
                role TEXT NOT NULL DEFAULT 'user', is_active BOOLEAN NOT NULL DEFAULT 1,
                banned_at DATETIME, banned_reason TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"""
        )
        conn.exec_driver_sql(
            """CREATE TABLE product_categories (
                id INTEGER PRIMARY KEY,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                is_enabled BOOLEAN NOT NULL DEFAULT 1
            )"""
        )
        conn.exec_driver_sql(
            """CREATE TABLE products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                category_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                price_cents INTEGER NOT NULL,
                description TEXT NOT NULL,
                contact_info TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'on_sale',
                off_shelf_at DATETIME,
                moderation_status TEXT NOT NULL DEFAULT 'normal',
                taken_down_reason TEXT,
                taken_down_at DATETIME,
                is_deleted BOOLEAN NOT NULL DEFAULT 0,
                deleted_at DATETIME,
                deleted_by INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"""
        )
        conn.exec_driver_sql(
            """CREATE TABLE product_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                image_url TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL DEFAULT 100000,
                mime_type TEXT NOT NULL DEFAULT 'image/jpeg',
                sort_order INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"""
        )
        conn.exec_driver_sql(
            """INSERT INTO users (id, username, password_hash, nickname, phone, role, is_active)
            VALUES (2, 'lin_stu', 'h', '林同学', '13800000002', 'user', 1),
                   (3, 'zhou_stu', 'h', '周同学', '13800000003', 'user', 1),
                   (5, 'spam_usr', 'h', '测试封禁号', '13800000005', 'user', 0)"""
        )
        conn.exec_driver_sql(
            """INSERT INTO product_categories (id, code, name, sort_order)
            VALUES (1, 'books', '书籍教材', 10), (2, 'electronics', '数码电子', 20)"""
        )
        conn.exec_driver_sql(
            """INSERT INTO products
                (id, seller_id, category_id, title, price_cents, description, contact_info,
                 status, off_shelf_at, moderation_status, taken_down_reason, is_deleted, created_at)
            VALUES
                (101, 2, 1, '软件工程导论', 2500, '九成新课本', '13800000002',
                 'on_sale', NULL, 'normal', NULL, 0, '2026-11-21 06:00:00'),
                (102, 3, 2, '无线鼠标', 6800, '带接收器', '13800000003',
                 'on_sale', NULL, 'normal', NULL, 0, '2026-11-21 07:30:00'),
                (103, 2, 1, '已下架风扇', 1800, '已成交', '13800000002',
                 'off_shelf', '2026-11-22 05:00:00', 'normal', NULL, 0, '2026-11-21 08:00:00'),
                (104, 2, 2, '违规广告商品', 100, '测试违规', '13800000002',
                 'on_sale', NULL, 'taken_down', '包含站外广告', 0, '2026-11-21 09:00:00')"""
        )
        conn.exec_driver_sql(
            """INSERT INTO product_images (product_id, image_url, sort_order)
            VALUES (101, '/static/uploads/products/101_1.jpg', 1)"""
        )

    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    api_app = FastAPI()
    register_exception_handlers(api_app)
    api_app.include_router(product_router, prefix=API)
    api_app.include_router(personal_router, prefix=PERSONAL_API)
    api_app.dependency_overrides[get_db] = override_get_db

    with TestClient(api_app, raise_server_exceptions=False) as test_client:
        yield test_client

    api_app.dependency_overrides.clear()
    engine.dispose()


def test_public_product_list_and_detail(client):
    res = client.get(API)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total"] == 2
    assert [item["id"] for item in data["items"]] == [102, 101]

    detail = client.get(f"{API}/101")
    assert detail.status_code == 200
    d = detail.json()["data"]
    assert d["seller_id"] == "2"
    assert d["price_cents"] == 2500
    assert d["contact_info"] == "13800000002"
    assert d["images"] == ["/static/uploads/products/101_1.jpg"]

    off_shelf_detail = client.get(f"{API}/103")
    assert off_shelf_detail.status_code == 200
    assert off_shelf_detail.json()["data"]["contact_info"] is None


def test_create_product_uses_authenticated_seller_id(client):
    payload = {
        "title": "机械键盘",
        "price": "199.50",
        "category_id": 2,
        "description": "青轴，成色很好",
        "contact_info": "13800000003",
        "images": [],
    }

    # 验证认证与账号权限
    assert client.post(API, json=payload).status_code == 401
    assert client.post(
        API, json=payload, headers=_headers(5)
    ).status_code == 403

    # 验证不允许发布无图片商品
    assert client.post(
        API, json=payload, headers=_headers(3)
    ).status_code == 400

    # 提供合法格式的商品图片地址
    payload["images"] = [
        "/static/uploads/products/test_keyboard_1.jpg"
    ]

    created = client.post(
        API, json=payload, headers=_headers(3)
    )
    assert created.status_code == 200
    new_id = created.json()["data"]["id"]

    detail = client.get(f"{API}/{new_id}").json()["data"]
    assert detail["seller_id"] == "3"
    assert detail["seller_name"] == "周同学"
    assert detail["price_cents"] == 19950
    assert detail["images"] == payload["images"]


def test_off_shelf_and_update_enforce_ownership_and_state(client):
    assert client.put(f"{API}/101/off-shelf").status_code == 401
    assert client.put(f"{API}/101/off-shelf", headers=_headers(3)).status_code == 403
    assert client.put(f"{API}/103/off-shelf", headers=_headers(2)).status_code == 409
    assert client.put(f"{API}/104/off-shelf", headers=_headers(2)).status_code == 409

    ok = client.put(f"{API}/101/off-shelf", headers=_headers(2))
    assert ok.status_code == 200
    assert ok.json()["data"]["status"] == "off_shelf"

    assert client.put(f"{API}/102", json={"title": "篡改"}, headers=_headers(2)).status_code == 403
    edit_ok = client.put(f"{API}/102", json={"title": "罗技鼠标新版"}, headers=_headers(3))
    assert edit_ok.status_code == 200
    assert client.get(f"{API}/102").json()["data"]["title"] == "罗技鼠标新版"


def test_personal_products_list_and_detail(client):
    assert client.get(PERSONAL_API).status_code == 401

    res = client.get(PERSONAL_API, headers=_headers(2))
    assert res.status_code == 200
    items = res.json()["data"]["items"]
    assert [item["id"] for item in items] == ["104", "103", "101"]
    assert items[0]["moderation_status"] == "taken_down"
    assert items[0]["taken_down_reason"] == "包含站外广告"
    assert items[0]["contact_info"] is None
    assert items[1]["contact_info"] is None
    assert items[2]["contact_info"] == "13800000002"
    assert items[2]["cover_url"] == "/static/uploads/products/101_1.jpg"
    assert items[2]["publisher_nickname"] == "林同学"

    filtered = client.get(PERSONAL_API, params={"keyword": "风扇"}, headers=_headers(2))
    assert [item["id"] for item in filtered.json()["data"]["items"]] == ["103"]

    assert client.get(f"{PERSONAL_API}/102", headers=_headers(2)).status_code == 403
    mine_detail = client.get(f"{PERSONAL_API}/104", headers=_headers(2))
    assert mine_detail.status_code == 200
    assert mine_detail.json()["data"]["taken_down_reason"] == "包含站外广告"


def test_product_personal_routes_mounted_in_main_app():
    paths = set(main_app.openapi()["paths"])
    assert "/api/v1/products" in paths
    assert "/api/v1/users/me/products" in paths
    assert "/api/v1/users/me/products/{product_id}" in paths
