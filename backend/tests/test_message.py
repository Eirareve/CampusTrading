"""Private-messaging REST regression tests on an isolated SQLite database."""

from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from starlette.websockets import WebSocketDisconnect

from app.core import security
from app.core.exceptions import register_exception_handlers
from app.db.session import get_db
from app.modules.message import websocket
from app.modules.message.model import conversations, message_images, messages
from app.modules.message.router import router

PREFIX = "/api/v1/messages"


@pytest.fixture
def environment(monkeypatch, tmp_path):
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: SimpleNamespace(
            jwt_secret_key=SecretStr("test-only-" + "a" * 64),
            jwt_access_token_expire_minutes=120,
        ),
    )
    engine = create_engine(
        f"sqlite+pysqlite:///{(tmp_path / "message_test.db").as_posix()}",
        connect_args={"check_same_thread": False},
    )
    with engine.begin() as conn:
        conn.exec_driver_sql("""CREATE TABLE users (
            id INTEGER PRIMARY KEY, username TEXT NOT NULL, password_hash TEXT NOT NULL,
            nickname TEXT NOT NULL, phone TEXT NOT NULL, avatar_url TEXT NOT NULL,
            role TEXT NOT NULL, is_active BOOLEAN NOT NULL, banned_at DATETIME,
            banned_reason TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
        conn.exec_driver_sql("""INSERT INTO users
            (id, username, password_hash, nickname, phone, avatar_url, role, is_active)
            VALUES (1,'buyer','not-returned','Buyer','13900000001','/a.png','user',1),
                   (2,'seller','not-returned','Seller','13900000002','/b.png','user',1),
                   (3,'admin','not-returned','Other','13900000003','/c.png','admin',1),
                   (4,'banned','not-returned','Banned','13900000004','/d.png','user',0)""")
        conn.exec_driver_sql("""CREATE TABLE products (
            id INTEGER PRIMARY KEY, seller_id INTEGER NOT NULL, title TEXT NOT NULL,
            status TEXT NOT NULL, moderation_status TEXT NOT NULL, is_deleted BOOLEAN NOT NULL
        )""")
        conn.exec_driver_sql("""INSERT INTO products VALUES
            (10,2,'Book','on_sale','normal',0),
            (11,2,'Hidden','off_shelf','normal',0),
            (12,4,'Unavailable','on_sale','normal',0),
            (13,2,'Removed','on_sale','taken_down',0),
            (14,2,'Second product','on_sale','normal',0)""")
        conn.exec_driver_sql("""CREATE TABLE lost_found_items (
            id INTEGER PRIMARY KEY, publisher_id INTEGER NOT NULL, item_name TEXT NOT NULL,
            location TEXT NOT NULL, image_content_type TEXT, status TEXT NOT NULL,
            moderation_status TEXT NOT NULL, is_deleted BOOLEAN NOT NULL
        )""")
        conn.exec_driver_sql("""INSERT INTO lost_found_items VALUES
            (10,2,'Lost wallet','Library',NULL,'searching','normal',0),
            (11,2,'Found keys','Canteen','image/png','unclaimed','normal',0),
            (12,2,'Resolved','Library',NULL,'resolved','normal',0),
            (13,2,'Hidden','Library',NULL,'searching','taken_down',0)""")
        conn.exec_driver_sql("""CREATE TABLE errands (
            id INTEGER PRIMARY KEY, publisher_id INTEGER NOT NULL, accepter_id INTEGER,
            start_location TEXT NOT NULL, end_location TEXT NOT NULL, item_desc TEXT NOT NULL,
            fee_cents INTEGER NOT NULL, status TEXT NOT NULL, moderation_status TEXT NOT NULL,
            is_deleted BOOLEAN NOT NULL
        )""")
        conn.exec_driver_sql("""INSERT INTO errands VALUES
            (10,2,1,'Library','Dorm','Deliver a book',500,'in_progress','normal',0),
            (11,2,NULL,'A','B','Pending task',400,'pending','normal',0),
            (12,2,1,'A','B','Completed task',400,'completed','normal',0),
            (13,2,1,'A','B','Hidden task',400,'in_progress','taken_down',0)""")
    conversations.create(engine)
    messages.create(engine)
    message_images.create(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX uk_conversations_product_buyer "
            "ON conversations(product_id, buyer_id)"
        )
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX uk_conversations_lost_found_buyer "
            "ON conversations(lost_found_id, buyer_id)"
        )
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX uk_conversations_errand ON conversations(errand_id)"
        )
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(router, prefix=PREFIX)
    app.include_router(websocket.router, prefix=PREFIX)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(websocket, "get_session_factory", lambda: factory)
    monkeypatch.setattr(
        websocket, "get_settings",
        lambda: SimpleNamespace(cors_origins=["http://localhost:5173"]),
    )

    def override_db():
        with Session(engine, autoflush=False, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            yield client, engine
    finally:
        engine.dispose()


def headers(user_id):
    return {"Authorization": f"Bearer {security.create_access_token(user_id)}"}


def create(client, product_id="10", user_id=1):
    return client.post(
        PREFIX + "/conversations", headers=headers(user_id), json={"product_id": product_id}
    )


def send(client, conversation_id, user_id, content):
    return client.post(
        f"{PREFIX}/conversations/{conversation_id}/messages",
        headers=headers(user_id),
        json={"content": content},
    )


def data(response, status=200):
    assert response.status_code == status, response.text
    assert response.json()["code"] == "SUCCESS"
    return response.json()["data"]


def test_conversation_creation_and_permissions(environment):
    client, _ = environment
    assert client.post(PREFIX + "/conversations", json={"product_id": "10"}).status_code == 401
    assert create(client, user_id=4).status_code == 403
    assert create(client, user_id=2).status_code == 400
    assert create(client, "11").status_code == 409
    assert create(client, "12").status_code == 409
    assert create(client, "13").status_code == 404
    assert create(client, "18446744073709551616").status_code == 422
    item = data(create(client))
    cid = item["id"]
    assert item["buyer_id"] == "1"
    assert item["seller_id"] == "2"
    assert item["peer_id"] == "2"
    assert "phone" not in item
    assert "password_hash" not in item
    assert data(create(client))["id"] == cid
    path = f"{PREFIX}/conversations/{cid}"
    assert data(client.get(path, headers=headers(2)))["peer_id"] == "1"
    assert client.get(path, headers=headers(3)).status_code == 404
    assert client.get(path + "/messages", headers=headers(3)).status_code == 404
    assert send(client, cid, 3, "not allowed").status_code == 404
    assert client.patch(
        path + "/read", headers=headers(3), json={"through_message_id": "1"}
    ).status_code == 404
    assert data(client.get(PREFIX + "/conversations", headers=headers(3)))["total"] == 0


def test_send_history_and_unread(environment):
    client, _ = environment
    cid = data(create(client))["id"]
    path = f"{PREFIX}/conversations/{cid}"
    for invalid in [" ", "", "x" * 2001]:
        assert send(client, cid, 1, invalid).status_code == 422
    assert client.post(
        path + "/messages", headers=headers(1), json={"content": "x", "sender_id": "2"}
    ).status_code == 422
    first = data(send(client, cid, 1, "Hello"), 201)
    second = data(send(client, cid, 1, "Still available?"), 201)
    reply = data(send(client, cid, 2, "Yes"), 201)
    assert first["sender_id"] == "1"
    assert reply["sender_id"] == "2"
    assert first["created_at"].endswith("Z")
    assert data(client.get(PREFIX + "/unread-count", headers=headers(2)))["unread_count"] == 2
    assert data(client.get(PREFIX + "/unread-count", headers=headers(1)))["unread_count"] == 1
    assert data(client.get(path, headers=headers(1)))["last_message_preview"] == "Yes"

    latest = data(client.get(path + "/messages?page_size=2", headers=headers(2)))
    assert [item["id"] for item in latest["items"]] == [reply["id"], second["id"]]
    older = data(client.get(
        path + "/messages?page_size=2&before_id=" + latest["next_before_id"],
        headers=headers(2),
    ))
    assert [item["id"] for item in older["items"]] == [first["id"]]
    assert older["next_before_id"] is None

    # The first message was displayed but the second has not been read yet.
    assert data(client.patch(
        path + "/read", headers=headers(2), json={"through_message_id": first["id"]}
    ))["updated_count"] == 1
    assert data(client.get(PREFIX + "/unread-count", headers=headers(2)))["unread_count"] == 1
    assert data(client.patch(
        path + "/read", headers=headers(2), json={"through_message_id": first["id"]}
    ))["updated_count"] == 0
    assert data(client.patch(
        path + "/read", headers=headers(2), json={"through_message_id": reply["id"]}
    ))["updated_count"] == 1
    assert data(client.get(PREFIX + "/unread-count", headers=headers(2)))["unread_count"] == 0
    assert data(client.get(PREFIX + "/unread-count", headers=headers(1)))["unread_count"] == 1


def test_unrelated_read_marker_and_moderation(environment):
    client, engine = environment
    first_cid = data(create(client))["id"]
    second_cid = data(create(client, "14"))["id"]
    unrelated = data(send(client, second_cid, 1, "Other"), 201)
    assert client.patch(
        f"{PREFIX}/conversations/{first_cid}/read",
        headers=headers(2),
        json={"through_message_id": unrelated["id"]},
    ).status_code == 404
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE products SET status='off_shelf' WHERE id=10")
    assert send(client, first_cid, 2, "Already sold").status_code == 201
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE products SET moderation_status='taken_down' WHERE id=10")
    assert send(client, first_cid, 2, "blocked").status_code == 409
    assert client.get(
        f"{PREFIX}/conversations/{first_cid}/messages", headers=headers(1)
    ).status_code == 200



def authenticate_socket(socket, user_id):
    socket.send_json({
        "type": "authenticate",
        "access_token": security.create_access_token(user_id),
    })
    assert socket.receive_json() == {"type": "ready"}


def test_socket_notifications_for_participants(environment):
    client, _ = environment
    cid = data(create(client))["id"]
    with client.websocket_connect(PREFIX + "/ws") as buyer, \
         client.websocket_connect(PREFIX + "/ws") as seller, \
         client.websocket_connect(PREFIX + "/ws") as outsider:
        authenticate_socket(buyer, 1)
        authenticate_socket(seller, 2)
        authenticate_socket(outsider, 3)
        message = data(send(client, cid, 1, "Real-time message"), 201)
        assert buyer.receive_json() == {"type": "messages.changed"}
        assert seller.receive_json() == {"type": "messages.changed"}
        outsider.send_text("ping")
        assert outsider.receive_json() == {"type": "pong"}
        data(client.patch(
            f"{PREFIX}/conversations/{cid}/read",
            headers=headers(2),
            json={"through_message_id": message["id"]},
        ))
        assert buyer.receive_json() == {"type": "messages.changed"}
        assert seller.receive_json() == {"type": "messages.changed"}


def test_socket_rejects_invalid_token_and_banned_user(environment):
    client, _ = environment
    with client.websocket_connect(PREFIX + "/ws") as socket:
        socket.send_json({"type": "authenticate", "access_token": "invalid"})
        with pytest.raises(WebSocketDisconnect) as exc:
            socket.receive_json()
        assert exc.value.code == 4401
    with client.websocket_connect(PREFIX + "/ws") as socket:
        socket.send_json({
            "type": "authenticate",
            "access_token": security.create_access_token(4),
        })
        with pytest.raises(WebSocketDisconnect) as exc:
            socket.receive_json()
        assert exc.value.code == 4403



def test_private_image_messages(environment):
    client, _ = environment
    cid = data(create(client))["id"]
    other_cid = data(create(client, "14"))["id"]
    path = f"{PREFIX}/conversations/{cid}"
    png = BytesIO()
    Image.new("RGBA", (32, 24), (255, 0, 0, 128)).save(png, format="PNG")
    payload = {"file": ("photo.png", png.getvalue(), "image/png")}
    assert client.post(path + "/images", files=payload).status_code == 401
    assert client.post(path + "/images", headers=headers(3), files=payload).status_code == 404
    item = data(client.post(path + "/images", headers=headers(1), files=payload), 201)
    assert item["message_type"] == "image"
    assert item["content"] == "[图片]"
    image_path = path + f"/messages/{item['id']}/image"
    assert client.get(image_path).status_code == 401
    assert client.get(image_path, headers=headers(3)).status_code == 404
    assert client.get(image_path, headers=headers(4)).status_code == 403
    for uid in (1, 2):
        response = client.get(image_path, headers=headers(uid))
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert "no-store" in response.headers["cache-control"]
        with Image.open(BytesIO(response.content)) as image:
            assert image.size == (32, 24)
            assert image.format == "JPEG"
    wrong_path = f"{PREFIX}/conversations/{other_cid}/messages/{item['id']}/image"
    assert client.get(wrong_path, headers=headers(1)).status_code == 404
    assert data(client.get(path, headers=headers(2)))["last_message_preview"] == "[图片]"
    assert data(client.get(PREFIX + "/unread-count", headers=headers(2)))["unread_count"] == 1
    text = data(send(client, cid, 1, "[图片]"), 201)
    assert text["message_type"] == "text"
    assert client.get(path + f"/messages/{text['id']}/image", headers=headers(2)).status_code == 404
    history = data(client.get(path + "/messages", headers=headers(2)))["items"]
    assert [entry["message_type"] for entry in history] == ["text", "image"]
    assert data(client.patch(
        path + "/read", headers=headers(2), json={"through_message_id": item["id"]}
    ))["updated_count"] == 1


def test_private_image_rejects_invalid_uploads(environment):
    client, engine = environment
    cid = data(create(client))["id"]
    path = f"{PREFIX}/conversations/{cid}/images"
    for content in (b"<svg></svg>", b"x" * (5 * 1024 * 1024 + 1), b""):
        assert client.post(
            path, headers=headers(1), files={"file": ("fake.jpg", content, "image/jpeg")}
        ).status_code == 400
    png = BytesIO()
    Image.new("RGB", (16, 16)).save(png, format="PNG")
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE products SET moderation_status='taken_down' WHERE id=10")
    assert client.post(
        path, headers=headers(1), files={"file": ("x.png", png.getvalue(), "image/png")}
    ).status_code == 409
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT COUNT(*) FROM messages").scalar() == 0
        assert conn.exec_driver_sql("SELECT COUNT(*) FROM message_images").scalar() == 0


def create_subject(client, field, subject_id, user_id):
    return client.post(
        PREFIX + "/conversations",
        headers=headers(user_id),
        json={field: str(subject_id)},
    )


def test_lost_found_conversations(environment):
    client, engine = environment
    for payload in ({}, {"product_id": "10", "lost_found_id": "10"}):
        assert client.post(
            PREFIX + "/conversations", headers=headers(1), json=payload
        ).status_code == 422
    product_id = data(create(client))["id"]
    item = data(create_subject(client, "lost_found_id", 10, 1))
    cid = item["id"]
    assert cid != product_id
    assert item["subject_type"] == "lost_found"
    assert item["subject_id"] == "10"
    assert item["product_id"] is None
    assert item["subject_title"] == "Lost wallet"
    assert item["subject_location"] == "Library"
    assert item["can_send"] is True
    assert data(create_subject(client, "lost_found_id", 10, 1))["id"] == cid
    assert create_subject(client, "lost_found_id", 10, 2).status_code == 400
    assert create_subject(client, "lost_found_id", 12, 1).status_code == 409
    assert create_subject(client, "lost_found_id", 13, 1).status_code == 404
    other = data(create_subject(client, "lost_found_id", 10, 3))
    assert other["id"] != cid
    assert send(client, cid, 3, "Not allowed").status_code == 404
    assert send(client, cid, 1, "Is it my wallet?").status_code == 201
    assert send(client, cid, 2, "Please describe it").status_code == 201
    photo = data(create_subject(client, "lost_found_id", 11, 1))
    assert photo["subject_image_url"] == "/api/v1/lost-found/11/image"
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE lost_found_items SET status='resolved' WHERE id=10")
    assert send(client, cid, 1, "Closed").status_code == 409
    path = f"{PREFIX}/conversations/{cid}"
    assert data(client.get(path, headers=headers(2)))["can_send"] is False
    assert data(client.get(path + "/messages", headers=headers(2)))["total"] == 2


def test_errand_conversations(environment):
    client, engine = environment
    assert create_subject(client, "errand_id", 11, 1).status_code == 409
    assert create_subject(client, "errand_id", 12, 1).status_code == 409
    assert create_subject(client, "errand_id", 13, 1).status_code == 404
    assert create_subject(client, "errand_id", 10, 3).status_code == 404
    item = data(create_subject(client, "errand_id", 10, 2))
    cid = item["id"]
    assert item["subject_type"] == "errand"
    assert item["peer_id"] == "1"
    assert item["subject_fee_cents"] == "500"
    assert item["subject_end_location"] == "Dorm"
    assert data(create_subject(client, "errand_id", 10, 1))["id"] == cid
    assert send(client, cid, 3, "Not allowed").status_code == 404
    assert send(client, cid, 1, "I'm on my way").status_code == 201
    png = BytesIO()
    Image.new("RGB", (32, 24), "red").save(png, format="PNG")
    path = f"{PREFIX}/conversations/{cid}"
    image = data(client.post(
        path + "/images", headers=headers(2), files={"file": ("x.png", png.getvalue(), "image/png")}
    ), 201)
    image_path = path + f"/messages/{image['id']}/image"
    assert client.get(image_path, headers=headers(1)).status_code == 200
    assert client.get(image_path, headers=headers(3)).status_code == 404
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE errands SET status='pending_confirm' WHERE id=10")
    assert send(client, cid, 2, "Thank you").status_code == 201
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE errands SET status='completed' WHERE id=10")
    assert send(client, cid, 1, "Closed").status_code == 409
    assert data(client.get(path, headers=headers(1)))["can_send"] is False
    assert data(client.get(path + "/messages", headers=headers(1)))["total"] == 3
    assert client.get(image_path, headers=headers(1)).status_code == 200


def test_all_subjects_in_one_inbox(environment):
    client, _ = environment
    first = data(create(client))["id"]
    second = data(create_subject(client, "lost_found_id", 10, 1))["id"]
    third = data(create_subject(client, "errand_id", 10, 1))["id"]
    assert len({first, second, third}) == 3
    for cid in (first, second, third):
        assert send(client, cid, 1, "hello").status_code == 201
    items = data(client.get(PREFIX + "/conversations", headers=headers(2)))["items"]
    assert {item["subject_type"] for item in items} == {"product", "lost_found", "errand"}
    assert data(client.get(PREFIX + "/unread-count", headers=headers(2)))["unread_count"] == 3
