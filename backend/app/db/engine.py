import ssl
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """创建并获取全局共享的数据库引擎。"""

    settings = get_settings()

    if settings.database_url is None:
        raise RuntimeError("DATABASE_URL is not configured")

    url = make_url(settings.database_url.get_secret_value())
    connect_args = {}
    if (url.host or "").endswith(".tidbcloud.com"):
        if url.drivername != "mysql+pymysql":
            raise RuntimeError("TiDB requires mysql+pymysql")
        connect_args = {"ssl": ssl.create_default_context(), "connect_timeout": 12}

    engine = create_engine(
        url,
        connect_args=connect_args,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_recycle=settings.database_pool_recycle,
        pool_timeout=settings.database_pool_timeout,
        pool_pre_ping=True,
        echo=settings.database_echo,
        hide_parameters=True,
    )

    # 统一 MySQL 数据库连接的会话时区为 UTC
    if engine.dialect.name == "mysql":

        @event.listens_for(engine, "connect")
        def set_utc_timezone(
            dbapi_connection,
            connection_record,
        ) -> None:
            with dbapi_connection.cursor() as cursor:
                cursor.execute("SET time_zone = '+00:00'")

    return engine
