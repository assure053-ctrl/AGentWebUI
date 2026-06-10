#!/usr/bin/env bash
# kb_server 상주 감시 스크립트 — 죽으면 자동 재시작
# 사용: nohup ./kb_server_watchdog.sh &
set -e
cd /home/cngone1/embed2

export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export KB_SERVER_PORT=8078
LOG="/home/cngone1/embed2/kb_server.log"

while true; do
    if ! pgrep -f "embed2/kb_server.py" > /dev/null 2>&1; then
        echo "[watchdog] $(date '+%Y-%m-%d %H:%M:%S') kb_server 재기동" >> "$LOG"
        /home/cngone1/embed2/venv/bin/python /home/cngone1/embed2/kb_server.py >> "$LOG" 2>&1 &
        sleep 30   # 모델 로딩 대기
    fi
    sleep 10
done
