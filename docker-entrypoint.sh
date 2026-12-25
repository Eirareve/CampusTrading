#!/usr/bin/env bash
set -euo pipefail

# 若未配置外部云数据库，则在容器内启动低内存 MariaDB 并自动导入建表/迁移与演示数据
if [ -z "${DATABASE_URL:-}" ]; then
  DATA_DIR="/tmp/mariadb-data"
  RUN_DIR="/tmp/mariadb-run"
  SOCK="$RUN_DIR/mysqld.sock"
  mkdir -p "$DATA_DIR" "$RUN_DIR"

  USER_FLAG=""
  if [ "$(id -u)" = "0" ]; then
    chown -R mysql:mysql "$DATA_DIR" "$RUN_DIR"
    USER_FLAG="--user=mysql"
  fi

  if [ ! -d "$DATA_DIR/mysql" ]; then
    mariadb-install-db $USER_FLAG --datadir="$DATA_DIR" --auth-root-authentication-method=normal >/dev/null
  fi

  mariadbd $USER_FLAG \
    --datadir="$DATA_DIR" \
    --socket="$SOCK" \
    --pid-file="$RUN_DIR/mysqld.pid" \
    --bind-address=127.0.0.1 \
    --port=3306 \
    --default-time-zone='+00:00' \
    --character-set-server=utf8mb4 \
    --collation-server=utf8mb4_unicode_ci \
    --innodb-buffer-pool-size=32M \
    --innodb-log-buffer-size=4M \
    --max-connections=30 \
    --performance-schema=OFF \
    --skip-name-resolve &

  for _ in $(seq 1 40); do
    if mariadb-admin --socket="$SOCK" ping --silent >/dev/null 2>&1; then
      break
    fi
    sleep 0.5
  done

  mariadb --socket="$SOCK" -u root <<'SQL'
CREATE DATABASE IF NOT EXISTS `campus_trading_platform`
  DEFAULT CHARACTER SET utf8mb4 DEFAULT COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'campus'@'127.0.0.1' IDENTIFIED BY 'campus_demo_pwd';
CREATE USER IF NOT EXISTS 'campus'@'localhost' IDENTIFIED BY 'campus_demo_pwd';
GRANT ALL PRIVILEGES ON `campus_trading_platform`.* TO 'campus'@'127.0.0.1';
GRANT ALL PRIVILEGES ON `campus_trading_platform`.* TO 'campus'@'localhost';
FLUSH PRIVILEGES;
SQL

  HAS_USERS=$(mariadb --socket="$SOCK" -u root -N -B -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='campus_trading_platform' AND table_name='users';" || echo 0)
  if [ "$HAS_USERS" = "0" ]; then
    sed 's/utf8mb4_0900_ai_ci/utf8mb4_unicode_ci/g' /app/db/init/01_schema.sql | mariadb --socket="$SOCK" -u root
    sed 's/utf8mb4_0900_ai_ci/utf8mb4_unicode_ci/g' /app/db/init/02_seed.sql | mariadb --socket="$SOCK" -u root
    sed 's/utf8mb4_0900_ai_ci/utf8mb4_unicode_ci/g' /app/db/migrations/05_sync_lost_found_image_columns.sql | mariadb --socket="$SOCK" -u root
  fi

  export DATABASE_URL="mysql+pymysql://campus:campus_demo_pwd@127.0.0.1:3306/campus_trading_platform?charset=utf8mb4"
fi

if [ -z "${JWT_SECRET_KEY:-}" ]; then
  export JWT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
fi

cd /app/backend

# 将 02_seed.sql 中的占位密码初始化为演示密码（默认 Demo123456）
python - <<'PY'
import os
from sqlalchemy import select
from app.core.security import hash_password
from app.db.session import get_session_factory
from app.db.uow import UnitOfWork
from app.modules.auth.model import User

demo_pwd = os.environ.get("DEMO_PASSWORD", "Demo123456")
with get_session_factory()() as db:
    with UnitOfWork(db):
        users = db.scalars(select(User)).all()
        updated = 0
        for u in users:
            if "PLACEHOLDER_HASH_" in u.password_hash:
                u.password_hash = hash_password(demo_pwd)
                updated += 1
        print(f"[CampusTrading Init] initialized {updated} demo account passwords")
PY

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
