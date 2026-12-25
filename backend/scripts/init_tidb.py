"""Initialize the dedicated campus database once. Never replay seed data on startup."""

import re
import secrets
from pathlib import Path

from app.core.security import hash_password
from app.db.engine import get_engine

ROOT = Path(__file__).resolve().parents[2] / "db" / "init"
TABLES = {
    "users", "product_categories", "products", "product_images", "lost_found_items",
    "errands", "admin_audit_logs", "conversations", "messages", "message_images",
    "product_uploads", "campus_install",
}


def initial_statements():
    # Only the repository's two fixed scripts. The database is provisioned separately.
    for name in ("01_schema.sql", "02_seed.sql"):
        sql = (ROOT / name).read_text(encoding="utf-8")
        sql = re.sub(r"(?m)^\s*--.*$", "", sql)
        for raw in re.split(r";[ \t]*\r?\n", sql + "\n"):
            stmt = raw.strip().replace("utf8mb4_0900_ai_ci", "utf8mb4_unicode_ci")
            if stmt.startswith("CREATE TABLE"):
                yield stmt
            elif stmt.startswith("INSERT INTO"):
                # Seed an empty database only. Do not update rows on conflicts.
                yield re.split(r"\s+AS\s+`new_\w+`\s+ON DUPLICATE KEY", stmt, flags=re.I)[0]
            elif stmt and not stmt.startswith(("CREATE DATABASE", "USE ", "SET ")):
                raise ValueError("Unexpected initialization statement")


def initialize():
    engine = get_engine()
    if not (engine.url.host or "").endswith(".tidbcloud.com") or engine.url.database != "campus_trading_platform":
        raise RuntimeError("Expected the dedicated TiDB campus database")
    with engine.connect() as conn:
        version = conn.exec_driver_sql("SELECT VERSION()").scalar_one()
        if "tidb" not in version.lower():
            raise RuntimeError("Expected TiDB")
        existing = set(conn.exec_driver_sql("SHOW TABLES").scalars())
        if "campus_install" in existing and conn.exec_driver_sql(
            "SELECT 1 FROM campus_install WHERE id=1"
        ).scalar():
            if not TABLES.issubset(existing):
                raise RuntimeError("Missing application table; refusing to reseed")
            print("[TiDB] Existing installation verified. No schema or seed changes.")
            return
        if existing - TABLES:
            raise RuntimeError("Unexpected tables; refusing to initialize")
        statements = list(initial_statements())
        for stmt in statements:
            if stmt.startswith("CREATE TABLE"):
                conn.exec_driver_sql(stmt)
        conn.exec_driver_sql("""
            CREATE TABLE IF NOT EXISTS product_uploads (
                filename VARCHAR(48) PRIMARY KEY, mime_type VARCHAR(32) NOT NULL,
                content MEDIUMBLOB NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.exec_driver_sql("""
            CREATE TABLE IF NOT EXISTS campus_install (
                id INT PRIMARY KEY, installed_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.commit()

    with engine.begin() as conn:
        if not TABLES.issubset(set(conn.exec_driver_sql("SHOW TABLES").scalars())):
            raise RuntimeError("Incomplete schema")
        for table in TABLES:
            if conn.exec_driver_sql(f"SELECT 1 FROM `{table}` LIMIT 1").first():
                raise RuntimeError("Database contains data; refusing to seed")
        for stmt in statements:
            if stmt.startswith("INSERT INTO"):
                conn.exec_driver_sql(stmt)
        # Public repository demo credentials must not grant access to persistent data.
        for uid in conn.exec_driver_sql("SELECT id FROM users").scalars().all():
            conn.exec_driver_sql(
                "UPDATE users SET password_hash=%s WHERE id=%s",
                (hash_password(secrets.token_urlsafe(32)), uid),
            )
        conn.exec_driver_sql("INSERT INTO campus_install (id) VALUES (1)")
    print("[TiDB] Fresh installation committed. Seed data loaded exactly once.")


if __name__ == "__main__":
    initialize()
