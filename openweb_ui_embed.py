#!/usr/bin/env python3
"""
openweb_ui_embed.py — OpenWebUI document_chunk 테이블 전용 임베딩 파이프라인
============================================================================
smart_embed.py 의 모든 기능(청킹·임베딩·RAG)을 그대로 사용하되,
OpenWebUI 가 실제 검색에 사용하는 document_chunk 테이블에 직접 삽입합니다.

▸ 대상 DB    : PostgreSQL vector_1 (OpenWebUI 메인 DB + 벡터 DB 통합)
▸ 대상 테이블 : document_chunk  (자동 생성하지 않음)
▸ KB 등록    : knowledge + file + knowledge_file 테이블에 직접 삽입 (SQLite 없음)
▸ collection_name = KB UUID  (OpenWebUI 검색 필터 기준)
▸ 임베딩 모델 : nlpai-lab/KURE-v1 (한국어 검색 SOTA, bge-m3 기반, 1024차원, 접두사 없음)
              ※ OpenWebUI RAG_EMBEDDING_MODEL 과 반드시 동일하게 설정해야 함

사용법:
  python openweb_ui_embed.py db-inspect                           # DB 구조 확인
  python openweb_ui_embed.py kb-list                              # KB 목록 확인
  python openweb_ui_embed.py create-kb <이름> [--desc <설명>]     # KB 생성
  python openweb_ui_embed.py register <파일> --kb <UUID|이름>     # 임베딩 + KB 등록 (권장)
  python openweb_ui_embed.py index    <파일> --kb <UUID>          # 벡터만 삽입
  python openweb_ui_embed.py search   "검색어" [--kb UUID]        # 검색 테스트
  python openweb_ui_embed.py rag      "질문"   [--kb UUID]        # RAG 답변
  python openweb_ui_embed.py list              [--kb UUID]        # 인덱싱된 파일 목록
  python openweb_ui_embed.py show     <파일명>                    # 청크 구조 확인
  python openweb_ui_embed.py delete   <파일명>                    # 파일 청크 삭제
  python openweb_ui_embed.py ask      "질문"                      # Ollama 직접 질문

환경변수 (선택):
  DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASS
  EMBED_MODEL   (기본: nlpai-lab/KURE-v1 — OpenWebUI 와 동일해야 함)
  EMBED_DIM     (기본: 1024 — 모델 출력 차원)
  OLLAMA_HOST   (기본: http://localhost:11435)
  OLLAMA_MODEL  (기본: gemma4:31b)
  TOP_K         (기본: 5)
"""

import os
import re
import sys
import json
import uuid
import hashlib
import argparse
import textwrap
import time as _time
import urllib.request
import urllib.error
from pathlib import Path
from typing import List, Dict, Tuple, Optional

# ─── 패키지 확인 ────────────────────────────────────────────────────────────────
def _require(pkg, install):
    try:
        return __import__(pkg)
    except ImportError:
        print(f"[오류] 패키지 없음: {pkg}\n  설치: pip install {install}")
        sys.exit(1)

psycopg2            = _require("psycopg2",             "psycopg2-binary")
psycopg2_extras_mod = __import__("psycopg2.extras",   fromlist=["extras"])
np                  = _require("numpy",                 "numpy")
_                   = _require("sentence_transformers", "sentence-transformers")
from sentence_transformers import SentenceTransformer

# ═══════════════════════════════════════════════════════════════════════════════
#  ① 설정
# ═══════════════════════════════════════════════════════════════════════════════
DB_CONFIG = {
    "host":     os.getenv("DB_HOST",  "localhost"),
    "port":     int(os.getenv("DB_PORT",  "5433")),
    "dbname":   os.getenv("DB_NAME",  "vector_1"),
    "user":     os.getenv("DB_USER",  "myuser"),
    "password": os.getenv("DB_PASS", "changeme"),
}

# OpenWebUI 와 동일한 임베딩 모델 사용 (반드시 OpenWebUI RAG_EMBEDDING_MODEL 과 일치해야 함)
#  ※ 한국어 검색 SOTA 모델 (고려대, bge-m3 기반). 차원 1024. 접두사 없음.
MODEL_NAME      = os.getenv("EMBED_MODEL", "nlpai-lab/KURE-v1")
MODEL_DIM       = int(os.getenv("EMBED_DIM", "1024"))
MAX_CHUNK_CHARS = 700
MIN_CHUNK_CHARS = 40
TOP_K           = int(os.getenv("TOP_K", "5"))

# ─── Ollama 설정 ──────────────────────────────────────────────────────────────
OLLAMA_HOST  = os.getenv("OLLAMA_HOST",  "http://localhost:11435")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma4:31b")

# ─── 대상 테이블 ──────────────────────────────────────────────────────────────
OWUI_TABLE = "document_chunk"


# ═══════════════════════════════════════════════════════════════════════════════
#  ② 전처리: 목차(TOC) 자동 감지 및 제거
# ═══════════════════════════════════════════════════════════════════════════════

_TOC_START_PATTERNS = [
    re.compile(r'[■□▶▷◆◇●○]\s*목\s*차'),
    re.compile(r'^목\s*차\s*$',          re.MULTILINE),
    re.compile(r'^【\s*목\s*차\s*】',    re.MULTILINE),
    re.compile(r'^〔\s*목\s*차\s*〕',    re.MULTILINE),
    re.compile(r'^\s*<목\s*차>',         re.MULTILINE),
]

_CONTENT_START_PATTERNS = [
    re.compile(r'^제\s*정\s*\d{4}\s*년',    re.MULTILINE),
    re.compile(r'^개\s*정\s*\d{4}\s*년',    re.MULTILINE),
    re.compile(r'^제\s*1\s*장\s+\S',        re.MULTILINE),
    re.compile(r'^제1장\s+\S',              re.MULTILINE),
    re.compile(r'^\s*총\s*칙\s*$',          re.MULTILINE),
    re.compile(r'^\s*제\s*1\s*조\s*[\(（]', re.MULTILINE),
]

def remove_toc(text: str) -> Tuple[str, bool]:
    lines = text.splitlines(keepends=True)
    toc_start_line = None

    for i, line in enumerate(lines):
        for pat in _TOC_START_PATTERNS:
            if pat.search(line.strip()):
                toc_start_line = i
                break
        if toc_start_line is not None:
            break

    if toc_start_line is None:
        return text, False

    content_start_line = None
    search_text = ''.join(lines[toc_start_line + 3:])

    for pat in _CONTENT_START_PATTERNS:
        m = pat.search(search_text)
        if m:
            offset_chars = sum(len(l) for l in lines[:toc_start_line + 3])
            abs_pos = offset_chars + m.start()
            cumsum = 0
            for i, l in enumerate(lines):
                if cumsum >= abs_pos:
                    content_start_line = i
                    break
                cumsum += len(l)
            break

    if content_start_line is None:
        return text, False

    cleaned = ''.join(lines[:toc_start_line] + lines[content_start_line:])
    return cleaned, True


# ═══════════════════════════════════════════════════════════════════════════════
#  ③ 스마트 청킹: 제N조 기준 분할
# ═══════════════════════════════════════════════════════════════════════════════

_ARTICLE_RE = re.compile(
    r'^(제\s*\d+\s*조(?:의\s*\d+)?\s*[\(\（【〔][^\)\）】〕]+[\)\）】〕])',
    re.MULTILINE
)
_CHAPTER_RE = re.compile(r'^(제\s*\d+\s*장\s+.+)', re.MULTILINE)
_ITEM_RE    = re.compile(r'(?=^[①②③④⑤⑥⑦⑧⑨⑩]|^\d+\.\s)', re.MULTILINE)

_XLSX_SECTION_RE = re.compile(r'^={3}\s*(.+?)\s*={3}$', re.MULTILINE)
_SOP_STEP_RE     = re.compile(r'^\s*(\d+\.\d+)\s+\S', re.MULTILINE)


def _get_chapter_at(pos: int, chapter_matches) -> str:
    current = ""
    for m in chapter_matches:
        if m.start() <= pos:
            current = m.group(1).strip()
        else:
            break
    return current


def _split_long_article(title: str, content: str, chapter: str) -> List[Dict]:
    parts = _ITEM_RE.split(content)
    result, buf = [], ""
    for part in parts:
        if not part.strip():
            continue
        if len(buf) + len(part) <= MAX_CHUNK_CHARS:
            buf += part
        else:
            if buf.strip():
                result.append({"type": "article_part", "chapter": chapter,
                                "article": title, "content": buf.strip()})
            buf = part
    if buf.strip():
        result.append({"type": "article_part", "chapter": chapter,
                        "article": title, "content": buf.strip()})
    return result or [{"type": "article", "chapter": chapter,
                        "article": title, "content": content.strip()}]


def _split_sop_section(section_title: str, section_text: str) -> List[Dict]:
    step_matches = list(_SOP_STEP_RE.finditer(section_text))
    chunks = []

    if step_matches:
        positions   = [m.start() for m in step_matches] + [len(section_text)]
        header_text = section_text[:step_matches[0].start()].strip()

        for idx, (start, end) in enumerate(zip(positions[:-1], positions[1:])):
            step_text  = section_text[start:end].strip()
            step_label = step_matches[idx].group(1)

            if len(step_text) <= MAX_CHUNK_CHARS:
                content = (header_text + "\n" + step_text) if (header_text and idx == 0) else step_text
                chunks.append({"type": "sop_step", "chapter": section_title,
                                "article": f"Step {step_label}", "content": content})
            else:
                lines = step_text.splitlines()
                buf   = header_text + "\n" if (header_text and idx == 0) else ""
                for line in lines:
                    if len(buf) + len(line) + 1 <= MAX_CHUNK_CHARS:
                        buf += line + "\n"
                    else:
                        if buf.strip():
                            chunks.append({"type": "sop_step", "chapter": section_title,
                                            "article": f"Step {step_label}", "content": buf.strip()})
                        buf = line + "\n"
                if buf.strip():
                    chunks.append({"type": "sop_step", "chapter": section_title,
                                    "article": f"Step {step_label}", "content": buf.strip()})
    else:
        lines = section_text.splitlines()
        buf   = ""
        for line in lines:
            if len(buf) + len(line) + 1 <= MAX_CHUNK_CHARS:
                buf += line + "\n"
            else:
                if buf.strip():
                    chunks.append({"type": "sop_section", "chapter": section_title,
                                    "article": "", "content": buf.strip()})
                buf = line + "\n"
        if buf.strip():
            chunks.append({"type": "sop_section", "chapter": section_title,
                            "article": "", "content": buf.strip()})

    return chunks


def _split_xlsx_sections(text: str) -> Optional[List[Dict]]:
    section_matches = list(_XLSX_SECTION_RE.finditer(text))
    if not section_matches:
        return None

    chunks = []
    for i, match in enumerate(section_matches):
        title = match.group(1).strip()
        start = match.end()
        end   = section_matches[i + 1].start() if i + 1 < len(section_matches) else len(text)
        body  = text[start:end].strip()

        if not body:
            continue

        if len(body) <= MAX_CHUNK_CHARS:
            chunks.append({"type": "xlsx_section", "chapter": title,
                            "article": "", "content": f"=== {title} ===\n{body}"})
        else:
            sub = _split_sop_section(title, body)
            for c in sub:
                if not c["content"].startswith(f"=== {title}"):
                    c["content"] = f"[{title}] " + c["content"]
            chunks.extend(sub)

    return chunks if chunks else None


def _split_by_paragraphs(text: str) -> List[Dict]:
    chunks, buf = [], ""
    for para in re.split(r'\n{2,}', text):
        para = para.strip()
        if not para:
            continue
        if len(buf) + len(para) <= MAX_CHUNK_CHARS:
            buf += ("\n\n" if buf else "") + para
        else:
            if buf:
                chunks.append({"type": "paragraph", "chapter": "", "article": "", "content": buf})
            buf = para
    if buf:
        chunks.append({"type": "paragraph", "chapter": "", "article": "", "content": buf})
    return chunks


def smart_chunk(text: str) -> List[Dict]:
    xlsx_chunks = _split_xlsx_sections(text)
    if xlsx_chunks:
        return xlsx_chunks

    chapter_matches = list(_CHAPTER_RE.finditer(text))
    article_matches = list(_ARTICLE_RE.finditer(text))

    if not article_matches:
        return _split_by_paragraphs(text)

    chunks = []
    preamble = text[:article_matches[0].start()].strip()
    if len(preamble) >= MIN_CHUNK_CHARS:
        chunks.append({"type": "preamble", "chapter": "", "article": "", "content": preamble})

    prev_tail = ""
    for i, match in enumerate(article_matches):
        end           = article_matches[i + 1].start() if i + 1 < len(article_matches) else len(text)
        article_text  = text[match.start():end].strip()
        article_title = match.group(1).strip()
        chapter       = _get_chapter_at(match.start(), chapter_matches)

        if len(article_text) < MIN_CHUNK_CHARS:
            prev_tail += ("\n" if prev_tail else "") + article_text
            continue

        if prev_tail:
            if chunks:
                chunks[-1]["content"] += "\n" + prev_tail
            prev_tail = ""

        if len(article_text) > MAX_CHUNK_CHARS:
            chunks.extend(_split_long_article(article_title, article_text, chapter))
        else:
            chunks.append({"type": "article", "chapter": chapter,
                           "article": article_title, "content": article_text})

    if prev_tail and chunks:
        chunks[-1]["content"] += "\n" + prev_tail

    return chunks


# ═══════════════════════════════════════════════════════════════════════════════
#  ④ 파일 처리 (txt / xlsx / csv 지원)
# ═══════════════════════════════════════════════════════════════════════════════

def _read_xlsx(file_path: str) -> str:
    try:
        import openpyxl
    except ImportError:
        print("  [오류] openpyxl 필요: pip install openpyxl")
        return ""

    wb = openpyxl.load_workbook(file_path, data_only=True)
    sections = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows_text = []
        headers = []
        for cell in next(ws.iter_rows(max_row=1), []):
            headers.append(str(cell.value or "").strip())

        for row in ws.iter_rows(min_row=2, values_only=True):
            if all(v is None or str(v).strip() == "" for v in row):
                continue
            cells = [str(v or "").strip() for v in row]
            if headers and any(h for h in headers):
                parts = [f"{h}: {v}" for h, v in zip(headers, cells) if h or v]
                rows_text.append("  ".join(parts))
            else:
                rows_text.append("  ".join(c for c in cells if c))

        if rows_text:
            sections.append(f"### {sheet_name}\n" + "\n".join(rows_text))

    return "\n\n".join(sections)


def _read_csv(file_path: str) -> str:
    import csv
    rows_text = []
    for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            with open(file_path, encoding=enc, newline="") as f:
                reader = csv.reader(f)
                rows = list(reader)
            headers = [h.strip() for h in (rows[0] if rows else [])]
            for row in rows[1:]:
                if not any(v.strip() for v in row):
                    continue
                if headers:
                    parts = [f"{h}: {v.strip()}" for h, v in zip(headers, row) if h or v.strip()]
                    rows_text.append("  ".join(parts))
                else:
                    rows_text.append("  ".join(v.strip() for v in row if v.strip()))
            break
        except (UnicodeDecodeError, Exception):
            continue
    return "\n".join(rows_text)


def _read_text(file_path: str) -> str:
    for enc in ("utf-8", "utf-8-sig", "cp949", "euc-kr", "latin-1"):
        try:
            with open(file_path, 'r', encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, Exception):
            continue
    return ""


def process_file(file_path: str, verbose: bool = True) -> Tuple[str, List[Dict]]:
    """파일을 (전체 텍스트, 청크 리스트) 로 반환합니다."""
    ext = Path(file_path).suffix.lower()

    if ext in (".xlsx", ".xls"):
        text = _read_xlsx(file_path)
        if verbose:
            print(f"  ✓ Excel 파일 변환  ({len(text)}자)")
    elif ext == ".csv":
        text = _read_csv(file_path)
        if verbose:
            print(f"  ✓ CSV 파일 변환  ({len(text)}자)")
    else:
        text = _read_text(file_path)
        original_len = len(text)
        text, toc_removed = remove_toc(text)
        if verbose:
            if toc_removed:
                print(f"  ✓ 목차(TOC) 제거됨  ({original_len}자 → {len(text)}자)")
            else:
                print(f"  - 목차 없음  ({len(text)}자)")

    if not text.strip():
        if verbose:
            print("  ⚠ 내용 없음")
        return "", []

    chunks = smart_chunk(text)

    if verbose:
        avg = sum(len(c["content"]) for c in chunks) // max(len(chunks), 1)
        print(f"  ✓ {len(chunks)}개 청크  (평균 {avg}자/청크)")

    return text, chunks


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑤ 임베딩
# ═══════════════════════════════════════════════════════════════════════════════
_model_instance = None

def get_model() -> SentenceTransformer:
    global _model_instance
    if _model_instance is None:
        print(f"  📦 모델 로딩: {MODEL_NAME}")
        _model_instance = SentenceTransformer(MODEL_NAME)
    return _model_instance


def embed_texts(texts: List[str], is_query: bool = False) -> "np.ndarray":
    """
    문서/쿼리 임베딩.
    모델이 'query'/'document' prompt 를 정의한 경우(예: snowflake-arctic-embed-*-ko)
    쿼리에는 자동으로 'query: ' 접두사를 적용합니다. 문서는 접두사 없음.
    """
    model  = get_model()
    kwargs = {"normalize_embeddings": True,
              "show_progress_bar": (len(texts) > 20), "batch_size": 32}
    prompts = getattr(model, "prompts", None) or {}
    if is_query and "query" in prompts:
        kwargs["prompt_name"] = "query"
    elif (not is_query) and "document" in prompts:
        kwargs["prompt_name"] = "document"
    return model.encode(texts, **kwargs)


def pad_vector(vec: "np.ndarray", target_dim: int) -> List[float]:
    """모델 출력(768) → 테이블 벡터 차원으로 제로패딩"""
    if len(vec) == target_dim:
        return vec.tolist()
    padded = np.zeros(target_dim, dtype=np.float32)
    padded[:len(vec)] = vec
    return padded.tolist()


def chunk_to_embed_text(chunk: Dict) -> str:
    parts = []
    if chunk.get("chapter"):
        parts.append(chunk["chapter"])
    if chunk.get("article"):
        parts.append(chunk["article"])
    parts.append(chunk["content"])
    return " ".join(parts)


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑥ DB 연결 및 스키마 유틸
# ═══════════════════════════════════════════════════════════════════════════════

def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def _file_hash(file_path: str) -> str:
    with open(file_path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def get_table_schema(conn, table_name: str) -> List[Dict]:
    with conn.cursor() as cur:
        cur.execute("""
            SELECT column_name, data_type, udt_name,
                   character_maximum_length, is_nullable
            FROM information_schema.columns
            WHERE table_name = %s AND table_schema = 'public'
            ORDER BY ordinal_position;
        """, (table_name,))
        return [{"col": r[0], "type": r[1], "udt": r[2],
                 "len": r[3], "nullable": r[4]} for r in cur.fetchall()]


def get_vector_dim(conn, table_name: str, vec_col: str) -> int:
    with conn.cursor() as cur:
        cur.execute("""
            SELECT atttypmod
            FROM pg_attribute a
            JOIN pg_class c ON c.oid = a.attrelid
            WHERE c.relname = %s AND a.attname = %s;
        """, (table_name, vec_col))
        row = cur.fetchone()
        return row[0] if row else MODEL_DIM


def get_target_table(conn) -> Optional[str]:
    schema = get_table_schema(conn, OWUI_TABLE)
    if schema:
        return OWUI_TABLE
    print(f"[오류] '{OWUI_TABLE}' 테이블이 없습니다.")
    print(f"  DB: {DB_CONFIG['dbname']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}")
    print(f"  OpenWebUI 가 실행 중인지 확인하세요.")
    return None


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑦ OpenWebUI KB / 파일 관리 (PostgreSQL 직접 사용)
# ═══════════════════════════════════════════════════════════════════════════════

def get_admin_user_id(conn) -> Optional[str]:
    """PostgreSQL user 테이블에서 어드민 ID 조회"""
    with conn.cursor() as cur:
        cur.execute('SELECT id FROM "user" WHERE role=\'admin\' ORDER BY created_at LIMIT 1')
        row = cur.fetchone()
        return row[0] if row else None


def get_openwebui_kbs(conn) -> List[Dict]:
    """PostgreSQL knowledge 테이블에서 KB 목록 조회"""
    with conn.cursor() as cur:
        cur.execute("SELECT id, name, description FROM knowledge ORDER BY name")
        return [{"id": r[0], "name": r[1], "desc": r[2] or ""} for r in cur.fetchall()]


def create_kb(conn, name: str, description: str = "") -> str:
    """knowledge 테이블에 새 KB 생성 → KB UUID 반환"""
    admin_id = get_admin_user_id(conn)
    if not admin_id:
        print("[오류] 어드민 사용자를 찾을 수 없습니다.")
        return ""
    kb_id = str(uuid.uuid4())
    now   = int(_time.time())
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO knowledge (id, user_id, name, description, meta, created_at, updated_at, data) "
            "VALUES (%s, %s, %s, %s, %s::json, %s, %s, %s::json)",
            (kb_id, admin_id, name, description, '{}', now, now, '{}')
        )
    conn.commit()
    return kb_id


def _resolve_kb(kb_id: str, kbs: List[Dict]) -> Tuple[str, str]:
    """KB UUID 또는 이름 → (uuid, name)"""
    for k in kbs:
        if k["id"] == kb_id or k["name"].lower() == kb_id.lower():
            return k["id"], k["name"]
    return kb_id, kb_id


def register_file_in_openwebui(conn, file_path: str, kb_id: str,
                                text_content: str, content_hash: str) -> Dict:
    """
    file 테이블 + knowledge_file 테이블 + knowledge.data 를 OpenWebUI 네이티브 업로드와
    동일한 형식으로 채웁니다.

      • file.data = {"status": "completed", "content": <전체 텍스트>}  ← UI 가 '처리완료'로 인식
      • file.meta = {name, content_type, size, data:{knowledge_id}, collection_name}
      • file.hash = 텍스트 content 의 sha256  (네이티브와 동일, 중복 판단 기준)
      • knowledge.data.file_ids 에 file_id 추가

    반환: {"file_id", "created_by", "file_status", "link_status"}
    """
    admin_id = get_admin_user_id(conn)
    if not admin_id:
        return {}

    fname = Path(file_path).name
    fsize = Path(file_path).stat().st_size
    now   = int(_time.time())
    ext   = Path(file_path).suffix.lower()
    ctype = {
        ".txt":  "text/plain",
        ".md":   "text/markdown",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".csv":  "text/csv",
    }.get(ext, "application/octet-stream")

    meta = json.dumps({
        "name": fname, "content_type": ctype, "size": fsize,
        "data": {"knowledge_id": kb_id},
        "collection_name": kb_id,
    }, ensure_ascii=False)
    # OpenWebUI 가 '처리 완료'로 인식하려면 status + content 가 반드시 있어야 함
    data = json.dumps({"status": "completed", "content": text_content},
                      ensure_ascii=False)

    result = {"created_by": admin_id}

    with conn.cursor() as cur:
        # 기존 file 레코드 찾기:
        #  ① 이 KB 에 같은 '파일명'으로 연결된 레코드 (내용이 바뀌어도 갱신 대상)
        #  ② 없으면 동일 content 해시 (네이티브 dedup 과 동일)
        cur.execute(
            "SELECT f.id FROM file f "
            "JOIN knowledge_file kf ON kf.file_id = f.id "
            "WHERE kf.knowledge_id = %s AND f.filename = %s LIMIT 1",
            (kb_id, fname)
        )
        row = cur.fetchone()
        if not row:
            cur.execute("SELECT id FROM file WHERE hash = %s LIMIT 1", (content_hash,))
            row = cur.fetchone()

        if row:
            file_id = row[0]
            # 기존 레코드를 새 내용/해시/메타로 갱신 (in-place 교체 → 중복 방지)
            cur.execute(
                "UPDATE file SET filename = %s, meta = %s::json, hash = %s, "
                "data = %s::json, updated_at = %s WHERE id = %s",
                (fname, meta, content_hash, data, now, file_id)
            )
            result["file_status"] = "updated"
        else:
            file_id = str(uuid.uuid4())
            cur.execute(
                "INSERT INTO file (id, user_id, filename, meta, hash, data, created_at, updated_at, path) "
                "VALUES (%s, %s, %s, %s::json, %s, %s::json, %s, %s, %s)",
                (file_id, admin_id, fname, meta, content_hash, data, now, now, "")
            )
            result["file_status"] = "inserted"

        result["file_id"] = file_id

        # knowledge_file 테이블 — 중복 체크
        cur.execute(
            "SELECT id FROM knowledge_file WHERE knowledge_id = %s AND file_id = %s",
            (kb_id, file_id)
        )
        if cur.fetchone():
            result["link_status"] = "already_linked"
        else:
            kf_id = str(uuid.uuid4())
            cur.execute(
                "INSERT INTO knowledge_file (id, user_id, knowledge_id, file_id, created_at, updated_at) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (kf_id, admin_id, kb_id, file_id, now, now)
            )
            result["link_status"] = "linked"

        # knowledge.data.file_ids 갱신 (UI 가 KB 파일 목록을 읽는 경로)
        cur.execute("SELECT data FROM knowledge WHERE id = %s", (kb_id,))
        krow = cur.fetchone()
        kdata = krow[0] if krow else {}
        if isinstance(kdata, str):
            try:
                kdata = json.loads(kdata)
            except Exception:
                kdata = {}
        if not isinstance(kdata, dict):
            kdata = {}
        file_ids = kdata.get("file_ids", [])
        if file_id not in file_ids:
            file_ids.append(file_id)
        kdata["file_ids"] = file_ids
        cur.execute(
            "UPDATE knowledge SET data = %s::json, updated_at = %s WHERE id = %s",
            (json.dumps(kdata, ensure_ascii=False), now, kb_id)
        )

    conn.commit()
    return result


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑧ 벡터 삽입 / 삭제 / 검색
# ═══════════════════════════════════════════════════════════════════════════════

def _build_insert(table_name: str, schema_cols: List[Dict],
                  chunk: Dict, embedding: List[float],
                  file_path: str, chunk_idx: int,
                  collection_name: str,
                  file_id: Optional[str] = None,
                  content_hash: Optional[str] = None,
                  created_by: Optional[str] = None) -> Tuple[str, tuple]:
    col_names = {c["col"] for c in schema_cols}
    fname     = Path(file_path).name
    fhash     = _file_hash(file_path)
    # OpenWebUI 네이티브 청크 메타데이터 필드(file_id, name, source, hash, created_by)
    # + 우리 스마트청킹 부가정보(chapter, article, chunk_type, chunk_idx, file_hash)
    meta_dict = {
        "source":     fname,
        "name":       fname,
        "file_hash":  fhash,
        "chunk_idx":  chunk_idx,
        "chapter":    chunk.get("chapter", ""),
        "article":    chunk.get("article", ""),
        "chunk_type": chunk.get("type", ""),
        "embedding_config": {"engine": "", "model": MODEL_NAME},
    }
    if file_id:
        meta_dict["file_id"] = file_id
    if content_hash:
        meta_dict["hash"] = content_hash
    if created_by:
        meta_dict["created_by"] = created_by
    meta = json.dumps(meta_dict, ensure_ascii=False)

    col_udt = {c["col"]: c["udt"] for c in schema_cols}
    col_map = {}

    if "id" in col_names:
        col_map["id"] = str(uuid.uuid4())

    # 컨텐츠 컬럼 (document_chunk → "text")
    for cname in ["text", "document", "content", "page_content"]:
        if cname in col_names:
            col_map[cname] = chunk["content"]
            break

    # 메타데이터 컬럼 (document_chunk → "vmetadata")
    for cname in ["vmetadata", "cmetadata", "metadata", "meta"]:
        if cname in col_names:
            col_map[cname] = meta
            break

    # 컬렉션 컬럼 (document_chunk → "collection_name")
    for cname in ["collection_name", "collection", "namespace"]:
        if cname in col_names:
            col_map[cname] = collection_name
            break

    # 벡터 컬럼
    vec_col = next((c["col"] for c in schema_cols if c["udt"] == "vector"), None)
    if vec_col:
        col_map[vec_col] = embedding

    quoted_cols  = [f'"{c}"' for c in col_map]
    placeholders = []
    for col in col_map:
        if col == vec_col:
            placeholders.append("%s::vector")
        elif col_udt.get(col) == "jsonb":
            placeholders.append("%s::jsonb")
        else:
            placeholders.append("%s")

    sql = (
        f"INSERT INTO {table_name} ({', '.join(quoted_cols)}) "
        f"VALUES ({', '.join(placeholders)}) "
        f"ON CONFLICT DO NOTHING"
    )
    return sql, tuple(col_map.values())


def delete_file_from_table(conn, table_name: str, schema_cols: List[Dict],
                            fname: str, fhash: str,
                            collection_name: Optional[str] = None) -> int:
    """
    같은 파일의 기존 청크를 삭제합니다.
    내용이 바뀌어도 안전하도록 '파일명(source)' 기준으로 삭제하며,
    collection_name(KB) 범위로 한정해 다른 KB 의 동명 파일은 건드리지 않습니다.
    """
    col_names = {c["col"] for c in schema_cols}
    meta_col  = next((c for c in ["vmetadata", "cmetadata", "metadata", "meta"]
                      if c in col_names), None)
    coll_col  = next((c for c in ["collection_name", "collection", "namespace"]
                      if c in col_names), None)
    deleted = 0

    with conn.cursor() as cur:
        if meta_col:
            # 1순위: (KB 범위 안에서) 파일명 기준 삭제 — 내용 변경에도 안전
            conds  = [f'"{meta_col}"::jsonb->>\'source\' = %s']
            params = [fname]
            if coll_col and collection_name:
                conds.append(f'"{coll_col}" = %s')
                params.append(collection_name)
            try:
                cur.execute(
                    f'DELETE FROM {table_name} WHERE ' + " AND ".join(conds),
                    tuple(params)
                )
                deleted += cur.rowcount
            except Exception:
                conn.rollback()

            # 보조: 동일 file_hash 잔여분 정리
            if fhash:
                try:
                    cur.execute(
                        f'DELETE FROM {table_name} WHERE "{meta_col}"::jsonb->>\'file_hash\' = %s',
                        (fhash,)
                    )
                    deleted += cur.rowcount
                except Exception:
                    conn.rollback()

        conn.commit()
    return deleted


def insert_chunks_to_table(conn, table_name: str, schema_cols: List[Dict],
                            vec_dim: int, file_path: str,
                            chunks: List[Dict], embeddings: "np.ndarray",
                            collection_name: str,
                            file_id: Optional[str] = None,
                            content_hash: Optional[str] = None,
                            created_by: Optional[str] = None):
    fname = Path(file_path).name
    fhash = _file_hash(file_path)

    old_cnt = delete_file_from_table(conn, table_name, schema_cols, fname, fhash,
                                     collection_name=collection_name)
    if old_cnt:
        print(f"  ♻ 기존 {old_cnt}개 청크 교체")

    inserted = 0
    with conn.cursor() as cur:
        for i, (chunk, vec) in enumerate(zip(chunks, embeddings)):
            padded = pad_vector(vec, vec_dim)
            sql, values = _build_insert(
                table_name, schema_cols, chunk, padded,
                file_path, i, collection_name,
                file_id=file_id, content_hash=content_hash, created_by=created_by
            )
            try:
                cur.execute(sql, values)
                inserted += 1
            except Exception as e:
                print(f"  [경고] 청크 {i} 삽입 실패: {e}")
                conn.rollback()
                continue
        conn.commit()

    print(f"  ✓ {inserted}/{len(chunks)}개 청크 저장 완료")


def search_in_table(conn, table_name: str, schema_cols: List[Dict],
                    vec_dim: int, query: str, top_k: int,
                    file_filter: Optional[str] = None,
                    collection_filter: Optional[str] = None) -> List[Dict]:
    vec = pad_vector(embed_texts([query], is_query=True)[0], vec_dim)

    col_names = {c["col"] for c in schema_cols}
    vec_col   = next((c["col"] for c in schema_cols if c["udt"] == "vector"), None)
    con_col   = next((c for c in ["text", "document", "content", "page_content"] if c in col_names), None)
    meta_col  = next((c for c in ["vmetadata", "cmetadata", "metadata", "meta"] if c in col_names), None)
    coll_col  = next((c for c in ["collection_name", "collection"] if c in col_names), None)

    if not vec_col or not con_col:
        print("[오류] 벡터 컬럼 또는 컨텐츠 컬럼을 찾을 수 없음")
        return []

    q_vec  = f'"{vec_col}"'
    q_con  = f'"{con_col}"'
    q_meta = f'"{meta_col}"' if meta_col else None
    q_coll = f'"{coll_col}"' if coll_col else None

    where_parts = []
    params_pre  = [vec]

    if collection_filter and q_coll:
        where_parts.append(f"{q_coll} = %s")
        params_pre.append(collection_filter)

    if file_filter and q_meta:
        where_parts.append(f"{q_meta}::text ILIKE %s")
        params_pre.append(f"%{file_filter}%")

    where_clause = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""
    params = params_pre + [vec, top_k]

    with conn.cursor(cursor_factory=psycopg2_extras_mod.DictCursor) as cur:
        meta_select = f"{q_meta} AS meta," if q_meta else "NULL AS meta,"
        coll_select = f"{q_coll} AS coll," if q_coll else "NULL AS coll,"
        cur.execute(f"""
            SELECT {q_con} AS content,
                   {meta_select}
                   {coll_select}
                   1 - ({q_vec} <=> %s::vector) AS score
            FROM {table_name}
            {where_clause}
            ORDER BY {q_vec} <=> %s::vector
            LIMIT %s
        """, params)
        rows = cur.fetchall()

    results = []
    for row in rows:
        meta = {}
        if meta_col and row.get("meta"):
            try:
                meta = json.loads(row["meta"]) if isinstance(row["meta"], str) else row["meta"]
            except Exception:
                pass
        results.append({
            "content":    row["content"],
            "score":      float(row["score"]),
            "chapter":    meta.get("chapter", ""),
            "article":    meta.get("article", ""),
            "source":     meta.get("source", ""),
            "collection": str(row.get("coll") or ""),
        })
    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑨ CLI 명령
# ═══════════════════════════════════════════════════════════════════════════════

def cmd_db_inspect():
    print(f"\n🔌 DB 연결: {DB_CONFIG['dbname']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}")
    conn = get_conn()
    print("  ✓ 연결 성공\n")

    # document_chunk 상태
    schema = get_table_schema(conn, OWUI_TABLE)
    print(f"{'='*60}")
    if schema:
        vec_col = next((c["col"] for c in schema if c["udt"] == "vector"), None)
        vec_dim = get_vector_dim(conn, OWUI_TABLE, vec_col) if vec_col else 0
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM {OWUI_TABLE}")
            cnt = cur.fetchone()[0]
        print(f" ✅ {OWUI_TABLE}: 준비됨  ({cnt:,}행, dim={vec_dim})")
        print(f"\n  컬럼:")
        for c in schema:
            typ = c["udt"] if c["type"] == "USER-DEFINED" else c["type"]
            print(f"    {c['col']:<28} {typ}")
    else:
        print(f" ❌ '{OWUI_TABLE}' 테이블 없음")
    print(f"{'='*60}\n")

    # collection_name 별 현황
    if schema:
        coll_col = next((c["col"] for c in schema if c["col"] in ("collection_name", "collection")), None)
        if coll_col:
            with conn.cursor() as cur:
                cur.execute(f'SELECT "{coll_col}", COUNT(*) FROM {OWUI_TABLE} GROUP BY "{coll_col}" ORDER BY COUNT(*) DESC LIMIT 20')
                rows = cur.fetchall()
            if rows:
                print(" collection_name 별 청크 수:\n")
                for coll, cnt in rows:
                    print(f"  {str(coll):<50} {cnt:>6}개")
                print()

    # KB 목록
    kbs = get_openwebui_kbs(conn)
    print(f" OpenWebUI KB 목록 ({len(kbs)}개):")
    if kbs:
        for kb in kbs:
            print(f"  {kb['name']:<30} {kb['id']}")
    else:
        print("  (KB 없음 — create-kb 명령으로 생성하세요)")

    # 어드민 사용자
    admin_id = get_admin_user_id(conn)
    print(f"\n 어드민 사용자: {admin_id or '없음'}")
    print()
    conn.close()


def cmd_kb_list():
    conn = get_conn()
    kbs  = get_openwebui_kbs(conn)
    conn.close()

    if not kbs:
        print("[안내] KB 가 없습니다.")
        print("  생성: python openweb_ui_embed.py create-kb <이름>")
        return

    print(f"\n{'KB 이름':<30} {'설명':<20} {'UUID'}")
    print("─" * 85)
    for kb in kbs:
        print(f"{kb['name']:<30} {kb['desc'][:20]:<20} {kb['id']}")
    print(f"\n사용 예) python openweb_ui_embed.py register 파일.txt --kb \"{kbs[0]['name']}\"")


def cmd_create_kb(name: str, description: str = ""):
    conn   = get_conn()
    kb_id  = create_kb(conn, name, description)
    conn.close()

    if kb_id:
        print(f"\n✅ KB 생성 완료!")
        print(f"  이름: {name}")
        print(f"  UUID: {kb_id}")
        print(f"\n  다음 단계:")
        print(f"  python openweb_ui_embed.py register <파일> --kb \"{name}\"")
    else:
        print("[오류] KB 생성 실패")


def cmd_register(paths: List[str], kb_id: str):
    """
    파일을 OpenWebUI KB 에 등록하고 document_chunk 에 임베딩까지 삽입합니다.
    OpenWebUI 에서 즉시 검색 가능합니다.
    """
    conn = get_conn()
    kbs  = get_openwebui_kbs(conn)
    kb_id, kb_name = _resolve_kb(kb_id, kbs)

    if not any(k["id"] == kb_id for k in kbs):
        if len(kb_id) > 30:
            print(f"  [경고] KB 조회 실패 — UUID 직접 사용: {kb_id}")
        else:
            print(f"[오류] KB '{kb_id}' 를 찾을 수 없습니다.")
            if kbs:
                print("  사용 가능한 KB:")
                for k in kbs:
                    print(f"    {k['name']:<25} {k['id']}")
            else:
                print("  create-kb 명령으로 KB 를 먼저 생성하세요.")
            conn.close()
            return

    table_name = get_target_table(conn)
    if not table_name:
        conn.close()
        return

    schema  = get_table_schema(conn, table_name)
    vec_col = next(c["col"] for c in schema if c["udt"] == "vector")
    vec_dim = get_vector_dim(conn, table_name, vec_col)

    print(f"\n📌 테이블: {table_name}  |  KB: {kb_name} ({kb_id})  (dim={vec_dim})\n")

    files: List[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            for ext_pat in ("*.txt", "*.md", "*.xlsx", "*.csv"):
                files.extend(sorted(path.glob(ext_pat)))
        elif path.is_file():
            files.append(path)
        else:
            print(f"[경고] 경로 없음: {p}")

    if not files:
        print("처리할 파일 없음")
        conn.close()
        return

    for file_path in files:
        fname = file_path.name
        print(f"📄 {fname}")

        # ① 청킹 + 전체 텍스트 추출
        text, chunks = process_file(str(file_path))
        if not chunks:
            print("  ⚠ 청크 없음, 건너뜀\n")
            continue
        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

        # ② OpenWebUI KB 파일 등록 (file.data.content/status + knowledge.data.file_ids)
        reg = register_file_in_openwebui(conn, str(file_path), kb_id, text, content_hash)
        file_id    = reg.get("file_id")
        created_by = reg.get("created_by")
        if reg.get("file_status") == "inserted":
            print(f"  ✓ 파일 등록  (id={file_id})")
        elif reg.get("file_status") == "updated":
            print(f"  ↻ 파일 갱신  (id={file_id})")
        if reg.get("link_status") == "linked":
            print(f"  ✓ KB '{kb_name}' 에 연결")
        elif reg.get("link_status") == "already_linked":
            print(f"  - KB 이미 연결됨")

        # ③ 임베딩
        print(f"  🔢 임베딩 중 ({len(chunks)}개)...")
        texts      = [chunk_to_embed_text(c) for c in chunks]
        embeddings = embed_texts(texts)

        # ④ document_chunk 삽입 (collection_name = KB UUID, 메타에 file_id 포함)
        insert_chunks_to_table(conn, table_name, schema, vec_dim,
                                str(file_path), chunks, embeddings, kb_id,
                                file_id=file_id, content_hash=content_hash,
                                created_by=created_by)
        print()

    conn.close()
    print("✅ 완료! OpenWebUI 채팅에서 KB 선택 후 검색하세요.")


def cmd_index(paths: List[str], kb_id: str):
    """document_chunk 에만 삽입 (file/knowledge_file 등록 생략)"""
    conn = get_conn()
    kbs  = get_openwebui_kbs(conn)
    kb_id, kb_name = _resolve_kb(kb_id, kbs)

    table_name = get_target_table(conn)
    if not table_name:
        conn.close()
        return

    schema  = get_table_schema(conn, table_name)
    vec_col = next(c["col"] for c in schema if c["udt"] == "vector")
    vec_dim = get_vector_dim(conn, table_name, vec_col)

    print(f"\n📌 테이블: {table_name}  |  collection_name: {kb_id}  (dim={vec_dim})")

    files: List[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            for ext_pat in ("*.txt", "*.md", "*.xlsx", "*.csv"):
                files.extend(sorted(path.glob(ext_pat)))
        elif path.is_file():
            files.append(path)
        else:
            print(f"[경고] 경로 없음: {p}")

    if not files:
        print("인덱싱할 파일 없음")
        conn.close()
        return

    for file_path in files:
        print(f"\n📄 {file_path.name}")
        text, chunks = process_file(str(file_path))
        if not chunks:
            print("  ⚠ 청크 없음, 건너뜀")
            continue
        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

        print(f"  🔢 임베딩 생성 중 ({len(chunks)}개)...")
        texts      = [chunk_to_embed_text(c) for c in chunks]
        embeddings = embed_texts(texts)

        insert_chunks_to_table(conn, table_name, schema, vec_dim,
                                str(file_path), chunks, embeddings, kb_id,
                                content_hash=content_hash)

    conn.close()
    print(f"\n✅ 인덱싱 완료! OpenWebUI 채팅 → KB '{kb_name}' 선택 후 검색하세요.")


def cmd_search(query: str, top_k: int = TOP_K,
               file_filter: Optional[str] = None,
               collection_filter: Optional[str] = None,
               full: bool = False):
    conn = get_conn()
    kbs  = get_openwebui_kbs(conn)
    # KB 이름 또는 UUID → UUID 변환
    if collection_filter:
        collection_filter, _ = _resolve_kb(collection_filter, kbs)

    table_name = get_target_table(conn)
    if not table_name:
        conn.close()
        return

    schema  = get_table_schema(conn, table_name)
    vec_col = next(c["col"] for c in schema if c["udt"] == "vector")
    vec_dim = get_vector_dim(conn, table_name, vec_col)

    print(f"\n🔍 검색: \"{query}\"  (테이블: {table_name})")
    if collection_filter:
        kb_name = next((k["name"] for k in kbs if k["id"] == collection_filter), collection_filter)
        print(f"   KB 필터: {kb_name} ({collection_filter[:8]}...)")
    if file_filter:
        print(f"   파일 필터: {file_filter}")
    print("─" * 60)

    results = search_in_table(conn, table_name, schema, vec_dim,
                               query, top_k, file_filter, collection_filter)
    conn.close()

    if not results:
        print("결과 없음")
        return

    for i, r in enumerate(results, 1):
        content = r["content"]
        preview = content if full else (content[:400] + ("..." if len(content) > 400 else ""))
        coll_short = r["collection"][:8] + "..." if len(r["collection"]) > 8 else r["collection"]
        print(f"\n[{i}] 유사도 {r['score']:.4f}  |  파일: {r['source']}  |  KB: {coll_short}")
        if r["chapter"]: print(f"     장: {r['chapter']}")
        if r["article"]: print(f"     조: {r['article']}")
        print(f"     내용:\n{textwrap.indent(preview, '     ')}")


def cmd_list(collection_filter: Optional[str] = None):
    conn = get_conn()
    kbs  = get_openwebui_kbs(conn)
    if collection_filter:
        collection_filter, _ = _resolve_kb(collection_filter, kbs)

    table_name = get_target_table(conn)
    if not table_name:
        conn.close()
        return

    schema    = get_table_schema(conn, table_name)
    col_names = {c["col"] for c in schema}
    meta_col  = next((c for c in ["vmetadata", "cmetadata", "metadata", "meta"] if c in col_names), None)
    con_col   = next((c for c in ["text", "document", "content", "page_content"] if c in col_names), None)
    coll_col  = next((c for c in ["collection_name", "collection"] if c in col_names), None)

    if not con_col:
        print("[오류] 컨텐츠 컬럼 없음")
        conn.close()
        return

    with conn.cursor() as cur:
        where_parts = []
        params = []

        if meta_col and coll_col:
            where_parts += [f'"{meta_col}"::text LIKE \'%%source%%\'', f'"{meta_col}" IS NOT NULL']
            if collection_filter:
                where_parts.append(f'"{coll_col}" = %s')
                params.append(collection_filter)
            where = "WHERE " + " AND ".join(where_parts)
            cur.execute(f"""
                SELECT "{meta_col}"::jsonb->>'source' AS fname,
                       "{coll_col}" AS coll,
                       COUNT(*) AS chunks,
                       AVG(LENGTH("{con_col}"))::INT AS avg_chars
                FROM {table_name} {where}
                GROUP BY 1, 2 ORDER BY 1;
            """, params)
        elif coll_col:
            if collection_filter:
                where_parts.append(f'"{coll_col}" = %s')
                params.append(collection_filter)
            where = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""
            cur.execute(f"""
                SELECT "{coll_col}" AS fname, "{coll_col}" AS coll,
                       COUNT(*) AS chunks, AVG(LENGTH("{con_col}"))::INT AS avg_chars
                FROM {table_name} {where}
                GROUP BY "{coll_col}" ORDER BY "{coll_col}";
            """, params)
        else:
            print("[오류] 파일 구분 컬럼 없음")
            conn.close()
            return

        rows = cur.fetchall()
    conn.close()

    if not rows:
        print("인덱싱된 파일 없음")
        return

    print(f"\n{'파일명':<45} {'KB(앞8자)':<12} {'청크':>5} {'평균자':>7}")
    print("─" * 75)
    for fname, coll, cnt, avg in rows:
        coll_short = str(coll or "")[:8] if coll else "-"
        print(f"{str(fname or '?'):<45} {coll_short:<12} {cnt:>5} {avg:>7}자")


def cmd_show(file_name: str):
    conn = get_conn()
    table_name = get_target_table(conn)
    if not table_name:
        conn.close()
        return

    schema    = get_table_schema(conn, table_name)
    col_names = {c["col"] for c in schema}
    meta_col  = next((c for c in ["vmetadata", "cmetadata", "metadata", "meta"] if c in col_names), None)
    con_col   = next((c for c in ["text", "document", "content", "page_content"] if c in col_names), None)

    if not con_col or not meta_col:
        print("[오류] 컨텐츠 또는 메타데이터 컬럼 없음")
        conn.close()
        return

    with conn.cursor() as cur:
        cur.execute(f"""
            SELECT "{meta_col}" AS raw_meta, "{con_col}" AS content, LENGTH("{con_col}") AS chars
            FROM {table_name}
            WHERE "{meta_col}"::text ILIKE %s
            ORDER BY ("{meta_col}"::jsonb->>'chunk_idx')::INT NULLS LAST;
        """, (f"%{file_name}%",))
        rows = cur.fetchall()
    conn.close()

    if not rows:
        print(f"'{file_name}' 관련 데이터 없음")
        print("  힌트: list 명령으로 등록된 파일 확인")
        return

    print(f"\n📋 청크 구조: {file_name}  (총 {len(rows)}개)\n")
    for idx, (raw_meta, content, chars) in enumerate(rows):
        meta = {}
        if raw_meta:
            try:
                meta = json.loads(raw_meta) if isinstance(raw_meta, str) else (raw_meta or {})
            except Exception:
                meta = {}
        chunk_idx = meta.get("chunk_idx", idx)
        ctype     = meta.get("chunk_type", "")
        print(f"  [{str(chunk_idx):>02}] {ctype:<14} | {chars:>4}자")
        if meta.get("chapter"): print(f"        장: {meta['chapter']}")
        if meta.get("article"): print(f"        조: {meta['article']}")
        print(f"        내용: {content[:120].replace(chr(10), ' ')}...")
        print()


def cmd_delete(file_name: str, kb_id: Optional[str] = None):
    """
    파일을 완전히 삭제합니다:
      ① document_chunk 청크   ② knowledge_file 연결   ③ knowledge.data.file_ids   ④ file 레코드
    --kb 를 주면 해당 KB 범위로만, 없으면 전체에서 삭제합니다.
    """
    conn = get_conn()

    # KB 이름 → UUID
    if kb_id:
        kbs = get_openwebui_kbs(conn)
        kb_id, _ = _resolve_kb(kb_id, kbs)

    table_name = get_target_table(conn)
    if not table_name:
        conn.close()
        return

    schema    = get_table_schema(conn, table_name)
    col_names = {c["col"] for c in schema}
    meta_col  = next((c for c in ["vmetadata", "cmetadata", "metadata", "meta"] if c in col_names), None)
    coll_col  = next((c for c in ["collection_name", "collection"] if c in col_names), None)

    if not meta_col:
        print("[오류] 메타데이터 컬럼 없음")
        conn.close()
        return

    with conn.cursor() as cur:
        # ① 청크 삭제
        conds  = [f'"{meta_col}"::jsonb->>\'source\' ILIKE %s']
        params = [f"%{file_name}%"]
        if kb_id and coll_col:
            conds.append(f'"{coll_col}" = %s')
            params.append(kb_id)
        cur.execute(f'DELETE FROM {table_name} WHERE ' + " AND ".join(conds), tuple(params))
        chunk_deleted = cur.rowcount

        # ② 대상 file 레코드 찾기 (파일명 매칭, --kb 주면 그 KB 연결분만)
        if kb_id:
            cur.execute(
                "SELECT DISTINCT f.id FROM file f "
                "JOIN knowledge_file kf ON kf.file_id = f.id "
                "WHERE kf.knowledge_id = %s AND f.filename ILIKE %s",
                (kb_id, f"%{file_name}%")
            )
        else:
            cur.execute("SELECT id FROM file WHERE filename ILIKE %s", (f"%{file_name}%",))
        file_ids = [r[0] for r in cur.fetchall()]

        link_deleted = 0
        for fid in file_ids:
            # ③ knowledge_file 연결 삭제 (+ 해당 KB knowledge.data.file_ids 정리)
            if kb_id:
                cur.execute("DELETE FROM knowledge_file WHERE knowledge_id = %s AND file_id = %s",
                            (kb_id, fid))
                link_deleted += cur.rowcount
                affected_kbs = [kb_id]
            else:
                cur.execute("SELECT knowledge_id FROM knowledge_file WHERE file_id = %s", (fid,))
                affected_kbs = [r[0] for r in cur.fetchall()]
                cur.execute("DELETE FROM knowledge_file WHERE file_id = %s", (fid,))
                link_deleted += cur.rowcount

            for k in affected_kbs:
                cur.execute("SELECT data FROM knowledge WHERE id = %s", (k,))
                kr = cur.fetchone()
                if not kr:
                    continue
                kd = kr[0] if not isinstance(kr[0], str) else json.loads(kr[0] or "{}")
                if isinstance(kd, dict) and fid in kd.get("file_ids", []):
                    kd["file_ids"] = [x for x in kd["file_ids"] if x != fid]
                    cur.execute("UPDATE knowledge SET data = %s::json WHERE id = %s",
                                (json.dumps(kd, ensure_ascii=False), k))

            # ④ 다른 KB 에도 안 쓰이면 file 레코드 자체 삭제
            cur.execute("SELECT COUNT(*) FROM knowledge_file WHERE file_id = %s", (fid,))
            if cur.fetchone()[0] == 0:
                cur.execute("DELETE FROM file WHERE id = %s", (fid,))

        conn.commit()
    conn.close()
    scope = f"KB '{kb_id[:8]}...' 에서 " if kb_id else ""
    print(f"✓ {scope}'{file_name}' 삭제 완료  (청크 {chunk_deleted}개, 파일 {len(file_ids)}개, 연결 {link_deleted}개)")


# ── Ollama ─────────────────────────────────────────────────────────────────────

def ollama_list_models() -> List[str]:
    try:
        req = urllib.request.Request(f"{OLLAMA_HOST}/api/tags")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            return [m["name"] for m in data.get("models", [])]
    except Exception:
        return []


def ollama_chat(prompt: str, model: str = OLLAMA_MODEL, stream: bool = True,
                system: Optional[str] = None):
    url      = f"{OLLAMA_HOST}/api/chat"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    body    = {"model": model, "messages": messages, "stream": stream}
    num_ctx = os.getenv("OLLAMA_NUM_CTX")
    if num_ctx:
        body["options"] = {"num_ctx": int(num_ctx)}

    payload = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload,
        headers={"Content-Type": "application/json"}, method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8").strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                token = obj.get("message", {}).get("content", "")
                if token:
                    print(token, end="", flush=True)
                if obj.get("done"):
                    break
        print()
    except urllib.error.HTTPError as e:
        body_text = e.read().decode("utf-8", errors="ignore")
        print(f"\n[오류] Ollama HTTP {e.code}: {body_text}")
        models = ollama_list_models()
        if models:
            print(f"  사용 가능한 모델: {', '.join(models)}")
    except urllib.error.URLError as e:
        print(f"\n[오류] Ollama 연결 실패: {e}")
        print(f"  확인: docker ps | grep ollama")


def cmd_ask(prompt: str, model: str = OLLAMA_MODEL):
    print(f"🤖 {model}\n{'─'*50}")
    ollama_chat(prompt, model=model)


def cmd_rag(query: str, top_k: int = TOP_K,
            model: str = OLLAMA_MODEL,
            file_filter: Optional[str] = None,
            collection_filter: Optional[str] = None,
            use_llm: bool = True):
    conn = get_conn()
    kbs  = get_openwebui_kbs(conn)
    if collection_filter:
        collection_filter, _ = _resolve_kb(collection_filter, kbs)

    table_name = get_target_table(conn)
    if not table_name:
        conn.close()
        return

    schema  = get_table_schema(conn, table_name)
    vec_col = next(c["col"] for c in schema if c["udt"] == "vector")
    vec_dim = get_vector_dim(conn, table_name, vec_col)

    print(f"🔍 관련 문서 검색 중... (top={top_k})")
    results = search_in_table(conn, table_name, schema, vec_dim,
                               query, top_k, file_filter, collection_filter)
    conn.close()

    if results:
        context_parts = []
        print(f"\n📄 검색 결과 {len(results)}개:\n{'═'*60}")
        for i, r in enumerate(results, 1):
            header = ""
            if r.get("chapter"): header += f"[{r['chapter']}] "
            if r.get("article"): header += f"{r['article']}"
            print(f"\n[{i}] 유사도 {r['score']:.4f}  |  {r.get('source', '')}  {header}")
            print("─" * 60)
            print(r["content"])
            print()
            context_parts.append(f"[출처 {i}] {header.strip()}\n{r['content']}")

        query_words = set(query.lower().split())
        def _relevance(r):
            hits = sum(1 for w in query_words if w in r["content"].lower())
            return (hits, r["score"])

        best     = max(results, key=_relevance)
        b_header = ""
        if best.get("chapter"): b_header += f"[{best['chapter']}] "
        if best.get("article"): b_header += f"{best['article']}"

        print(f"{'═'*60}")
        print(f"📌 가장 관련 높은 원문  |  {best.get('source', '')}  {b_header}\n")
        print(best["content"])

        if not use_llm:
            return

        context = "\n\n".join(context_parts)
        RAG_SYSTEM = (
            "당신은 문서 기반 질의응답 도우미입니다. "
            "제공된 참고 문서의 내용만을 근거로 질문에 답하세요. "
            "문서에 없는 내용은 추가하지 마세요."
        )
        prompt_text = f"참고 문서:\n{context}\n\n질문: {query}\n\n위 참고 문서를 바탕으로 질문에 답하세요."
        print(f"\n{'═'*60}")
        print(f"🤖 {model} 분석:\n")
        ollama_chat(prompt_text, model=model, system=RAG_SYSTEM)
        return

    print("[결과 없음] document_chunk 에서 관련 내용을 찾지 못했습니다.")
    if not use_llm:
        return
    print(f"\n🤖 {model} 추론 모드 (임베딩 문서 없음):\n")
    ollama_chat(query, model=model)


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑩ 진입점
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description=f"OpenWebUI {OWUI_TABLE} 전용 임베딩 파이프라인",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(f"""
        빠른 시작:
          1) python openweb_ui_embed.py create-kb "내 KB이름"           # KB 생성
          2) python openweb_ui_embed.py register <파일> --kb "내 KB이름"  # 임베딩 + 등록
          3) python openweb_ui_embed.py search "검색어" --kb "내 KB이름"  # 검색 확인
          4) python openweb_ui_embed.py rag "질문" --kb "내 KB이름"       # AI 답변

        DB: {DB_CONFIG['dbname']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}
        테이블: {OWUI_TABLE}  |  모델: {MODEL_NAME}
        """)
    )
    sub = parser.add_subparsers(dest="cmd", metavar="명령")
    sub.required = True

    sub.add_parser("db-inspect", help="DB 및 KB 구조 확인")
    sub.add_parser("kb-list",    help="OpenWebUI Knowledge Base 목록")

    p = sub.add_parser("create-kb", help="새 Knowledge Base 생성")
    p.add_argument("name",              help="KB 이름")
    p.add_argument("--desc", default="", help="설명 (선택)")

    p = sub.add_parser("register",
        help="파일을 KB 에 등록 + document_chunk 임베딩 (권장)")
    p.add_argument("paths", nargs="+", help="파일 또는 디렉토리 경로")
    p.add_argument("--kb", "-b", required=True, help="KB UUID 또는 이름")

    p = sub.add_parser("index",
        help="document_chunk 에만 삽입 (KB 파일 등록 생략)")
    p.add_argument("paths", nargs="+", help="파일 또는 디렉토리 경로")
    p.add_argument("--kb", "-b", required=True, help="KB UUID 또는 이름")

    p = sub.add_parser("search", help="벡터 검색 테스트")
    p.add_argument("query")
    p.add_argument("--kb",   "-b", default=None, help="KB UUID 필터 (없으면 전체)")
    p.add_argument("--file", "-f", default=None, help="파일명 필터")
    p.add_argument("--top",  "-k", default=TOP_K, type=int)
    p.add_argument("--full",       action="store_true", help="청크 전체 내용 출력")

    p = sub.add_parser("ask", help="Ollama 에 직접 질문 (RAG 없음)")
    p.add_argument("prompt")
    p.add_argument("--model", "-m", default=OLLAMA_MODEL)

    p = sub.add_parser("rag",
        help="질문 → 벡터 검색 → 원문 출력 + AI 답변")
    p.add_argument("query")
    p.add_argument("--kb",    "-b", default=None,         help="KB UUID 필터")
    p.add_argument("--model", "-m", default=OLLAMA_MODEL)
    p.add_argument("--file",  "-f", default=None,         help="파일명 필터")
    p.add_argument("--top",   "-k", default=TOP_K, type=int)
    p.add_argument("--no-llm",      action="store_true", dest="no_llm")

    p = sub.add_parser("list", help="인덱싱된 파일 목록")
    p.add_argument("--kb", "-b", default=None, help="KB UUID 필터")

    p = sub.add_parser("show",   help="청크 구조 확인")
    p.add_argument("file")

    p = sub.add_parser("delete", help="파일 완전 삭제 (청크+파일레코드+KB연결)")
    p.add_argument("file")
    p.add_argument("--kb", "-b", default=None, help="KB UUID/이름 (지정 시 해당 KB 에서만 삭제)")

    args = parser.parse_args()

    if   args.cmd == "db-inspect": cmd_db_inspect()
    elif args.cmd == "kb-list":    cmd_kb_list()
    elif args.cmd == "create-kb":  cmd_create_kb(args.name, args.desc)
    elif args.cmd == "register":   cmd_register(args.paths, args.kb)
    elif args.cmd == "index":      cmd_index(args.paths, args.kb)
    elif args.cmd == "search":     cmd_search(args.query, args.top, args.file, args.kb, args.full)
    elif args.cmd == "ask":        cmd_ask(args.prompt, args.model)
    elif args.cmd == "rag":        cmd_rag(args.query, args.top, args.model,
                                          args.file, args.kb, not args.no_llm)
    elif args.cmd == "list":       cmd_list(args.kb)
    elif args.cmd == "show":       cmd_show(args.file)
    elif args.cmd == "delete":     cmd_delete(args.file, args.kb)


if __name__ == "__main__":
    main()
