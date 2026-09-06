#!/usr/bin/env bash
# SQLite DB 백업. cron 에 등록해두면 좋다.
#   0 4 * * * /home/ubuntu/threads-auto/deploy/backup.sh
set -euo pipefail
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP_DIR="${APP_DIR}/data/backup"
mkdir -p "$BACKUP_DIR"
STAMP="$(date +%Y%m%d-%H%M%S)"

if [ -f "${APP_DIR}/data/threads_auto.db" ]; then
    # sqlite3 가 있으면 안전한 온라인 백업을 쓴다
    if command -v sqlite3 >/dev/null 2>&1; then
        sqlite3 "${APP_DIR}/data/threads_auto.db" ".backup '${BACKUP_DIR}/threads_auto-${STAMP}.db'"
    else
        cp "${APP_DIR}/data/threads_auto.db" "${BACKUP_DIR}/threads_auto-${STAMP}.db"
    fi
    echo "백업 완료: ${BACKUP_DIR}/threads_auto-${STAMP}.db"
fi

# 14일 지난 백업은 지운다
find "$BACKUP_DIR" -name 'threads_auto-*.db' -mtime +14 -delete
