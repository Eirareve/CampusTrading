#!/usr/bin/env bash
set -euo pipefail

# 若未配置外部云数据库，则在容器内启动低内存 MariaDB 并自动导入建表/迁移与演示数据
if [ -n "${RENDER:-}" ] && [ -z "${DATABASE_URL:-}" ]; then
  echo "DATABASE_URL is required on Render; refusing ephemeral fallback" >&2
  exit 1
fi
if [ -z "${DATABASE_URL:-}" ]; then
  echo "[CampusTrading] 1/4 Starting embedded MariaDB..."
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

  READY=0
  for _ in $(seq 1 60); do
    if mariadb-admin --socket="$SOCK" ping --silent >/dev/null 2>&1; then
      READY=1
      break
    fi
    sleep 0.5
  done
  if [ "$READY" != "1" ]; then
    echo "[CampusTrading] ERROR: MariaDB failed to start within 30s" >&2
    exit 1
  fi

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
    echo "[CampusTrading] 2/4 Importing schema, seed & migrations (converting MySQL 8 row-alias & collation for MariaDB)..."
    for sql_file in /app/db/init/01_schema.sql /app/db/init/02_seed.sql /app/db/migrations/05_sync_lost_found_image_columns.sql; do
      python - "$sql_file" <<'PY' | mariadb --socket="$SOCK" -u root
import re, sys
with open(sys.argv[1], encoding="utf-8") as f:
    text = f.read()
text = text.replace("utf8mb4_0900_ai_ci", "utf8mb4_unicode_ci")
text = re.sub(r"\bAS\s+`new_\w+`\s*(?=\r?\n?\s*ON\s+DUPLICATE\s+KEY\s+UPDATE)", "", text, flags=re.I)
text = re.sub(r"`new_\w+`\.`(\w+)`", r"VALUES(`\1`)", text)
sys.stdout.write(text)
PY
    done
  fi

  export DATABASE_URL="mysql+pymysql://campus:campus_demo_pwd@127.0.0.1:3306/campus_trading_platform?charset=utf8mb4"
fi

if [ -z "${JWT_SECRET_KEY:-}" ] || [ "${#JWT_SECRET_KEY}" -lt 32 ]; then
  export JWT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
fi

cd /app/backend
export PYTHONPATH=/app/backend

if [ -n "${RENDER:-}" ]; then
  python -m scripts.init_tidb
else
echo "[CampusTrading] 3/4 Initializing demo account passwords..."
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
        print(f"[CampusTrading] initialized {updated} demo account passwords")
PY
fi

echo "[CampusTrading] 4/4 Starting Uvicorn on 0.0.0.0:${PORT:-8000}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
