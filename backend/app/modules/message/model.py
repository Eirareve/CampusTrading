"""SQLAlchemy Core mappings; DDL is maintained in db/init and migrations."""

from sqlalchemy import BigInteger, Column, DateTime, Integer, LargeBinary, String, Table
from sqlalchemy.dialects.mysql import BIGINT, DATETIME, MEDIUMBLOB

from app.db.base import Base

unsigned_id = BigInteger().with_variant(BIGINT(unsigned=True), "mysql")
primary_id = unsigned_id.with_variant(Integer(), "sqlite")
utc_timestamp = DateTime().with_variant(DATETIME(fsp=3), "mysql")

# Physical foreign keys, unique indexes and checks are defined in the SQL
# migration. Product has no shared ORM mapping in the current project.
conversations = Table(
    "conversations",
    Base.metadata,
    Column("id", primary_id, primary_key=True, autoincrement=True),
    Column("product_id", unsigned_id),
    Column("lost_found_id", unsigned_id),
    Column("errand_id", unsigned_id),
    Column("buyer_id", unsigned_id, nullable=False),
    Column("seller_id", unsigned_id, nullable=False),
    Column("created_at", utc_timestamp, nullable=False),
    Column("updated_at", utc_timestamp, nullable=False),
)

messages = Table(
    "messages",
    Base.metadata,
    Column("id", primary_id, primary_key=True, autoincrement=True),
    Column("conversation_id", unsigned_id, nullable=False),
    Column("sender_id", unsigned_id, nullable=False),
    Column("content", String(2000), nullable=False),
    Column("read_at", utc_timestamp),
    Column("created_at", utc_timestamp, nullable=False),
)


# Keep binary data out of history queries and out of the public static directory.
message_images = Table(
    "message_images",
    Base.metadata,
    Column("message_id", unsigned_id, primary_key=True, autoincrement=False),
    Column("data", LargeBinary().with_variant(MEDIUMBLOB(), "mysql"), nullable=False),
)
