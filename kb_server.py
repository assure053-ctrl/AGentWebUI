#!/usr/bin/env python3
"""
kb_server.py — KB 백엔드 상주 HTTP 서비스
========================================
임베딩 모델(KURE-v1)을 프로세스 시작 시 1회만 GPU에 로딩하고 메모리에 상주시킨다.
요청마다 python 을 새로 띄우던 방식(요청당 ~20초 모델 재로딩)을 제거한다.

  · 모델 로딩    : 서버 기동 시 1회  (~16초)
  · 이후 검색    : ~0.3초
  · 포트         : KB_SERVER_PORT (기본 8078, embed2/8081 스택)

요청 형식 (POST /):
    {"cmd": "search", "args": ["KB이름", "질의", "5"]}
응답: kb_api 의 해당 명령 JSON 결과 그대로.

  /health  → {"ok": true, "model": "...", "ready": true}
"""

import os
# HF Hub 네트워크 체크 제거 (오프라인 로딩) — 모델 로딩 지연 완화
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import smart_embed as se
import hybrid_retriever as hr
import kb_api
import memory_api

# 서버 모드에서는 cmd 함수가 stdout 으로 결과를 찍지 않게 한다 (로그 소음 방지)
kb_api.PRINT_OUTPUT = False

# 8081(embed2) 신규 스택 기본 포트. 기존 8080 스택(8077)과 분리.
PORT = int(os.getenv("KB_SERVER_PORT", "8078"))


# 메모리 기능 명령은 memory_api 로 라우팅한다 (동일 프로세스의 상주 모델 재사용).
_MEMORY_CMDS = {"context", "cache-check", "cache-save", "update", "init"}


def _run(args):
    """KB/메모리 명령을 인-프로세스로 실행하고 결과 dict 반환.
    메모리 명령(context/cache-check 등)은 memory_api 로 넘겨
    kb_server 가 이미 로딩해둔 KURE-v1 모델을 그대로 재사용한다."""
    try:
        if args and args[0] in _MEMORY_CMDS:
            return memory_api.handle(list(args))
        result = kb_api.dispatch(list(args))
        if result is None:
            result = {"ok": False, "error": "no result"}
        return result
    except Exception as e:
        return {"ok": False, "error": str(e)}


class Handler(BaseHTTPRequestHandler):
    def _send(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=UTF-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/health"):
            self._send({"ok": True, "model": se.MODEL_NAME,
                        "reranker": hr.RERANKER_MODEL, "ready": True})
        else:
            self._send({"ok": False, "error": "use POST /"}, 404)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b"{}"
            req = json.loads(raw.decode("utf-8") or "{}")
        except Exception as e:
            self._send({"ok": False, "error": "bad request: " + str(e)}, 400)
            return

        args = req.get("args")
        if args is None:
            # {"cmd": "...", ...} 또는 그냥 ["cmd", ...] 도 허용
            cmd = req.get("cmd")
            args = ([cmd] if cmd else []) + req.get("rest", [])
        elif req.get("cmd"):
            args = [req["cmd"]] + list(args)

        if not args:
            self._send({"ok": False, "error": "no command"}, 400)
            return

        self._send(_run([str(a) for a in args]))

    def log_message(self, fmt, *a):
        # 기본 액세스 로그는 stderr 로 (간결)
        sys.stderr.write("[kb_server] " + (fmt % a) + "\n")


def main():
    print(f"[kb_server] 임베딩 모델 로딩 중: {se.MODEL_NAME} ...", flush=True)
    se.get_model()  # KURE-v1 1회 로딩하여 상주
    print(f"[kb_server] 리랭커/토크나이저 로딩 중: {hr.RERANKER_MODEL} + Kiwi ...", flush=True)
    hr.warmup()       # bge-reranker-v2-m3 + Kiwi 상주
    try:
        hr.ensure_schema()   # langchain_pg_* 테이블 보장
    except Exception as e:
        print(f"[kb_server] 스키마 준비 경고: {e}", flush=True)
    print(f"[kb_server] 준비 완료. 포트 {PORT} 에서 대기.", flush=True)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("[kb_server] 종료", flush=True)
        server.shutdown()


if __name__ == "__main__":
    main()
