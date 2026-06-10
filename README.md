# embed

문서 임베딩 / 지식기반(RAG) 적재 및 검색 API 서버.

## 구성
- `kb_api.py`, `kb_server.py`, `memory_api.py` — 지식기반/메모리 API 서버
- `smart_embed.py`, `embed.py`, `openweb_ui_embed.py` — 문서 파싱 → 임베딩 → pgvector 적재
- `check_embed.py` — 임베딩 결과 점검
- `websearch.py`, `xlsx_to_txt.py` — 보조 유틸
- `kb_server_start.sh` — 서버 기동 스크립트

## 실행 전 준비
```bash
cp .env.example .env
set -a && source .env && set +a
python kb_server.py
```

> ⚠️ DB 비밀번호 등은 환경변수로 주입합니다(`.env`). 데이터/문서/모델 파일은 저장소에 포함하지 않습니다.
