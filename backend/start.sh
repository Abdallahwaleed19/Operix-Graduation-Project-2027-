#!/bin/sh
set -e

PORT="${PORT:-7860}"
REDIS_URL="${REDIS_URL:-redis://127.0.0.1:6379/0}"
export REDIS_URL

# Ensure runtime storage directories exist inside writable container paths
mkdir -p "${EVIDENCE_STORAGE_DIR:-/tmp/operix_storage/evidence}" "${REPORTS_STORAGE_DIR:-/tmp/operix_storage/reports}" 2>/dev/null || true

# Start embedded localhost Redis automatically when REDIS_URL points to loopback
case "$REDIS_URL" in
  redis://127.0.0.1*|redis://localhost*)
    echo "[operix] Starting embedded Redis on 127.0.0.1:6379..."
    redis-server \
      --bind 127.0.0.1 \
      --port 6379 \
      --save "" \
      --appendonly no \
      --dir /tmp \
      --daemonize yes \
      --logfile /tmp/redis.log
    i=0
    while [ "$i" -lt 25 ]; do
      if redis-cli -h 127.0.0.1 -p 6379 ping 2>/dev/null | grep -q PONG; then
        echo "[operix] Embedded Redis is ready."
        break
      fi
      i=$((i + 1))
      sleep 0.2
    done
    ;;
esac

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "$PORT" \
  --workers 1 \
  --proxy-headers \
  --forwarded-allow-ips="*"
