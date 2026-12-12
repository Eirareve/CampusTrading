from datetime import datetime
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
from app.modules.errand.models import Errand
from app.modules.errand.router import personal_router
from app.modules.errand.router import router as errand_router

API = "/api/v1/errands"
PERSONAL_API = "/api/v1/users/me/errands"


def _headers(user_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: SimpleNamespace(
            jwt_secret_key=SecretStr("test-only-" + "e" * 64),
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
            """INSERT INTO users (id, username, password_hash, nickname, phone, role, is_active)
            VALUES (1, 'admin01', 'h', '平台管理员', '13800000001', 'admin', 1),
                   (2, 'lin_stu', 'h', '林同学', '13800000002', 'user', 1),
                   (3, 'zhou_stu', 'h', '周同学', '13800000003', 'user', 1),
                   (4, 'chen_stu', 'h', '陈同学', '13800000004', 'user', 1),
                   (5, 'spam_usr', 'h', '测试封禁号', '13800000005', 'user', 0)"""
        )
    Errand.__table__.create(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with testing_session() as db:
        db.add_all(
            [
                Errand(
                    id=301,
                    publisher_id=3,
                    accepter_id=None,
                    start_location="北门菜鸟驿站",
                    end_location="梅园 5 栋楼下",
                    fee_cents=500,
                    item_desc="代取中号快递一个，18点前送达即可。",
                    contact_info="13800000003",
                    status="pending",
                    created_at=datetime(2026, 11, 22, 9, 0, 0),
                ),
                Errand(
                    id=302,
                    publisher_id=3,
                    accepter_id=2,
                    start_location="西区打印店",
                    end_location="一教 105 教室",
                    fee_cents=300,
                    item_desc="帮忙取已打印好的实验报告两份。",
                    contact_info="13800000003",
                    status="in_progress",
                    accepted_at=datetime(2026, 11, 22, 9, 20, 0),
                    created_at=datetime(2026, 11, 22, 9, 5, 0),
                ),
                Errand(
                    id=303,
                    publisher_id=4,
                    accepter_id=2,
                    start_location="二食堂一楼窗口",
                    end_location="竹园 2 栋宿管处",
                    fee_cents=400,
                    item_desc="代买一份打包米饭，已送到宿管处待确认。",
                    contact_info="13800000004",
                    status="pending_confirm",
                    accepted_at=datetime(2026, 11, 22, 4, 10, 0),
                    delivered_at=datetime(2026, 11, 22, 4, 35, 0),
                    created_at=datetime(2026, 11, 22, 4, 0, 0),
                ),
                Errand(
                    id=304,
                    publisher_id=2,
                    accepter_id=4,
                    start_location="南门丰巢快递柜",
                    end_location="兰园 3 栋楼下",
                    fee_cents=600,
                    item_desc="代取书籍包裹一件，已完成交付。",
                    contact_info="13800000002",
                    status="completed",
                    accepted_at=datetime(2026, 11, 21, 3, 10, 0),
                    delivered_at=datetime(2026, 11, 21, 3, 30, 0),
                    completed_at=datetime(2026, 11, 21, 3, 45, 0),
                    created_at=datetime(2026, 11, 21, 3, 0, 0),
                ),
                Errand(
                    id=305,
                    publisher_id=2,
                    accepter_id=None,
                    start_location="违规测试起点",
                    end_location="违规测试终点",
                    fee_cents=900,
                    item_desc="被管理员下架的跑腿任务。",
                    contact_info="13800000002",
                    status="pending",
                    moderation_status="taken_down",
                    taken_down_reason="信息不合规",
                    created_at=datetime(2026, 11, 20, 3, 0, 0),
                ),
            ]
        )
        db.commit()

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    api_app = FastAPI()
    register_exception_handlers(api_app)
    api_app.include_router(errand_router, prefix=API)
    api_app.include_router(personal_router, prefix=PERSONAL_API)

    api_app.dependency_overrides[get_db] = override_get_db
    with TestClient(api_app, raise_server_exceptions=False) as test_client:
        yield test_client
    api_app.dependency_overrides.clear()
    engine.dispose()


def test_hall_lists_all_normal_statuses(client):
    response = client.get(API)

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == "SUCCESS"
    assert body["data"]["page_size"] == 10
    assert body["data"]["total"] == 4
    assert [item["id"] for item in body["data"]["items"]] == ["302", "301", "303", "304"]
    assert all("contact_info" not in item for item in body["data"]["items"])

    first = body["data"]["items"][0]
    assert first["publisher_id"] == first["publisher"]["id"]
    assert first["publisher_nickname"] == first["publisher"]["nickname"]
    assert first["accepter_id"] == first["accepter"]["id"]
    assert first["accepter_nickname"] == first["accepter"]["nickname"]
    assert "delivered_at" in first
    assert "completed_at" in first
    assert "updated_at" in first

    pending_item = next(item for item in body["data"]["items"] if item["id"] == "301")
    assert pending_item["accepter_id"] is None
    assert pending_item["accepter_nickname"] is None


def test_hall_filters_and_validation(client):
    assert client.get(API, params={"status": "pending"}).json()["data"]["total"] == 1
    assert client.get(API, params={"status": "in_progress"}).json()["data"]["total"] == 1
    assert client.get(API, params={"status": "pending_confirm"}).json()["data"]["total"] == 1
    completed = client.get(API, params={"status": "completed"}).json()["data"]
    assert completed["total"] == 1
    assert completed["items"][0]["id"] == "304"
    assert completed["items"][0]["status"] == "completed"
    assert completed["items"][0]["publisher_id"] == "2"
    assert completed["items"][0]["accepter_id"] == "4"
    assert completed["items"][0]["delivered_at"] is not None
    assert completed["items"][0]["completed_at"] is not None
    assert "contact_info" not in completed["items"][0]
    assert client.get(API, params={"keyword": "打印"}).json()["data"]["items"][0]["id"] == "302"
    assert client.get(API, params={"status": "unknown"}).status_code == 422
    assert client.get(API, params={"page_size": 101}).status_code == 422


def test_hall_keyword_escapes_like_wildcards(client):
    assert client.get(API, params={"keyword": "%"}).json()["data"]["total"] == 0
    assert client.get(API, params={"keyword": "_"}).json()["data"]["total"] == 0
    assert client.get(API, params={"keyword": "打印"}).json()["data"]["total"] == 1


def test_detail_contact_visibility(client):
    visitor = client.get(f"{API}/301").json()["data"]
    assert visitor["contact_info"] is None
    assert visitor["publisher_id"] == visitor["publisher"]["id"]
    assert visitor["publisher_nickname"] == visitor["publisher"]["nickname"]
    assert visitor["accepter_id"] is None
    assert "updated_at" in visitor

    other_user = client.get(f"{API}/301", headers=_headers(2)).json()["data"]
    assert other_user["contact_info"] is None

    publisher = client.get(f"{API}/301", headers=_headers(3)).json()["data"]
    assert publisher["contact_info"] == "13800000003"

    accepter = client.get(f"{API}/302", headers=_headers(2)).json()["data"]
    assert accepter["contact_info"] == "13800000003"
    assert accepter["accepter_id"] == accepter["accepter"]["id"]
    assert accepter["accepter_nickname"] == accepter["accepter"]["nickname"]

    completed = client.get(f"{API}/304", headers=_headers(2)).json()["data"]
    assert completed["contact_info"] is None

    missing = client.get(f"{API}/999")
    assert missing.status_code == 404
    assert missing.json()["code"] == "ERRAND_NOT_FOUND"


def test_create_errand_defaults_contact_to_user_phone(client):
    payload = {
        "start_location": "北门快递点",
        "end_location": "竹园 1 栋",
        "fee_cents": 450,
        "item_desc": "代取一个小包裹，下午五点前送达。",
    }
    response = client.post(API, json=payload, headers=_headers(2))

    assert response.status_code == 201
    body = response.json()
    assert body["code"] == "SUCCESS"
    assert body["data"]["status"] == "pending"
    assert body["data"]["publisher"]["id"] == "2"
    assert body["data"]["publisher_id"] == "2"
    assert body["data"]["publisher_nickname"] == body["data"]["publisher"]["nickname"]
    assert body["data"]["accepter_id"] is None
    assert body["data"]["contact_info"] == "13800000002"
    assert body["data"]["fee_cents"] == 450


def test_create_errand_validation(client):
    base = {
        "start_location": "北门",
        "end_location": "宿舍",
        "fee_cents": 500,
        "item_desc": "代取快递一件。",
    }
    assert client.post(API, json={**base, "fee_cents": 0}, headers=_headers(2)).status_code == 422
    assert (
        client.post(API, json={**base, "item_desc": "   "}, headers=_headers(2)).status_code == 422
    )
    short_desc = client.post(API, json={**base, "item_desc": "取件"}, headers=_headers(2))
    assert short_desc.status_code == 201
    assert client.post(API, json={**base, "unknown": "x"}, headers=_headers(2)).status_code == 422


def test_create_requires_active_user(client):
    payload = {
        "start_location": "北门",
        "end_location": "宿舍",
        "fee_cents": 500,
        "item_desc": "代取快递一件。",
    }
    no_auth = client.post(API, json=payload)
    assert no_auth.status_code == 401
    assert no_auth.json()["code"] == "UNAUTHENTICATED"

    banned = client.post(API, json=payload, headers=_headers(5))
    assert banned.status_code == 403
    assert banned.json()["code"] == "FORBIDDEN"


def test_accept_flow_duplicate_and_self_accept(client):
    first = client.post(f"{API}/301/accept", headers=_headers(4))
    assert first.status_code == 200
    assert first.json()["data"]["status"] == "in_progress"
    assert first.json()["data"]["accepter"]["id"] == "4"
    assert first.json()["data"]["accepted_at"].endswith("Z")

    duplicate = client.post(f"{API}/301/accept", headers=_headers(2))
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "ERRAND_ALREADY_ACCEPTED"

    self_accept = client.post(f"{API}/301/accept", headers=_headers(3))
    assert self_accept.status_code == 409
    assert self_accept.json()["code"] == "SELF_ACCEPT_NOT_ALLOWED"

    created = client.post(
        API,
        json={
            "start_location": "北门",
            "end_location": "宿舍",
            "fee_cents": 500,
            "item_desc": "自己发布的任务不能自己接。",
        },
        headers=_headers(4),
    ).json()["data"]
    own_task = client.post(f"{API}/{created['id']}/accept", headers=_headers(4))
    assert own_task.status_code == 409
    assert own_task.json()["code"] == "SELF_ACCEPT_NOT_ALLOWED"


def test_deliver_and_complete_flow(client):
    delivered = client.post(f"{API}/302/deliver", headers=_headers(2))
    assert delivered.status_code == 200
    assert delivered.json()["data"]["status"] == "pending_confirm"
    assert delivered.json()["data"]["delivered_at"] is not None

    not_accepter = client.post(f"{API}/302/deliver", headers=_headers(3))
    assert not_accepter.status_code == 403

    accepter_complete = client.post(f"{API}/302/complete", headers=_headers(2))
    assert accepter_complete.status_code == 403

    completed = client.post(f"{API}/302/complete", headers=_headers(3))
    assert completed.status_code == 200
    assert completed.json()["data"]["status"] == "completed"
    assert completed.json()["data"]["contact_info"] is None

    repeat = client.post(f"{API}/302/complete", headers=_headers(3))
    assert repeat.status_code == 409
    assert repeat.json()["code"] == "INVALID_STATE_TRANSITION"


def test_state_conflicts(client):
    accept_in_progress = client.post(f"{API}/302/accept", headers=_headers(4))
    assert accept_in_progress.status_code == 409
    assert accept_in_progress.json()["code"] == "ERRAND_ALREADY_ACCEPTED"

    deliver_pending = client.post(f"{API}/301/deliver", headers=_headers(2))
    assert deliver_pending.status_code == 403

    complete_in_progress = client.post(f"{API}/302/complete", headers=_headers(3))
    assert complete_in_progress.status_code == 409
    assert complete_in_progress.json()["code"] == "INVALID_STATE_TRANSITION"


def test_pagination_meta(client):
    response = client.get(API, params={"page": 1, "page_size": 1})

    data = response.json()["data"]
    assert data["page"] == 1
    assert data["page_size"] == 1
    assert data["total"] == 4
    assert len(data["items"]) == 1


def test_personal_errands_list_and_detail(client):
    published = client.get(
        PERSONAL_API,
        params={"participation": "published"},
        headers=_headers(2),
    )
    assert published.status_code == 200
    items = published.json()["data"]["items"]
    assert [item["id"] for item in items] == ["304", "305"]
    taken_down = items[1]
    assert taken_down["moderation_status"] == "taken_down"
    assert taken_down["taken_down_reason"] == "信息不合规"
    assert taken_down["contact_info"] is None
    assert taken_down["publisher_id"] == "2"
    assert taken_down["publisher_nickname"] == "林同学"

    accepted = client.get(
        PERSONAL_API,
        params={"participation": "accepted", "keyword": "打印"},
        headers=_headers(2),
    )
    assert accepted.status_code == 200
    assert [item["id"] for item in accepted.json()["data"]["items"]] == ["302"]
    assert accepted.json()["data"]["items"][0]["accepter_id"] == "2"
    assert accepted.json()["data"]["items"][0]["accepter_nickname"] == "林同学"

    detail_ok = client.get(f"{PERSONAL_API}/302", headers=_headers(2))
    assert detail_ok.status_code == 200
    assert detail_ok.json()["data"]["contact_info"] == "13800000003"

    detail_taken_down = client.get(f"{PERSONAL_API}/305", headers=_headers(2))
    assert detail_taken_down.status_code == 200
    assert detail_taken_down.json()["data"]["taken_down_reason"] == "信息不合规"
    assert detail_taken_down.json()["data"]["contact_info"] is None

    foreign = client.get(f"{PERSONAL_API}/301", headers=_headers(2))
    assert foreign.status_code == 403

    assert client.get(PERSONAL_API).status_code == 401


def test_errand_routes_mounted_in_main_app():
    paths = set(main_app.openapi()["paths"])
    assert "/api/v1/errands" in paths
    assert "/api/v1/errands/mine" not in paths
    assert "/api/v1/errands/accepted" not in paths
    assert "/api/v1/users/me/errands" in paths
    assert "/api/v1/users/me/errands/{errand_id}" in paths
