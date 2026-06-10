#!/usr/bin/env bash
# kb_server.py 상주 서비스 기동 스크립트 (8081 / embed2 신규 스택)
# 사용: ./kb_server_start.sh   (이미 떠 있으면 재시작)
set -e
cd /home/cngone1/embed2

PORT="${KB_SERVER_PORT:-8078}"
LOG="/home/cngone1/embed2/kb_server.log"

# 기존 인스턴스 종료 — embed2 경로로 한정 (8080 스택의 kb_server 는 건드리지 않음)
pkill -f "/home/cngone1/embed2/kb_server.py" 2>/dev/null || true
sleep 1

export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export KB_SERVER_PORT="$PORT"

nohup /home/cngone1/embed2/venv/bin/python /home/cngone1/embed2/kb_server.py \
    >> "$LOG" 2>&1 &

echo "kb_server(embed2) 기동 (PORT=$PORT, PID=$!). 로그: $LOG"
echo "임베딩+리랭커 로딩에 시간이 걸립니다. 상태 확인:"
echo "  curl -s http://127.0.0.1:$PORT/health"
