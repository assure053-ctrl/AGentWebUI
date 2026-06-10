#!/usr/bin/env python3
"""
smart_embed.py — 스마트 임베딩 파이프라인
==========================================
▸ 목차(TOC) 자동 감지 및 제거
▸ 한국어 제N조 패턴 기반 스마트 청킹
▸ OpenWebUI 기존 벡터 테이블에 직접 삽입 (검색 즉시 반영)
▸ HNSW 벡터 인덱스 사용 (pgvector)

사용법:
  python smart_embed.py db-inspect                   # DB 테이블 구조 확인 (먼저 실행)
  python smart_embed.py index <파일 또는 디렉토리>   # 인덱싱
  python smart_embed.py search "제2조 적용범위"      # 검색 테스트
  python smart_embed.py list                         # 인덱싱된 파일 목록
  python smart_embed.py show <파일명>                # 청크 구조 확인
  python smart_embed.py delete <파일명>              # 특정 파일 삭제

환경변수 (선택):
  DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASS
  EMBED_MODEL  (기본: paraphrase-multilingual-mpnet-base-v2)
  TOP_K        (기본: 5)
"""

import os
import re
import sys
import json
import uuid
import hashlib
import argparse
import textwrap
import subprocess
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

psycopg2              = _require("psycopg2",              "psycopg2-binary")
psycopg2_extras_mod   = __import__("psycopg2.extras",    fromlist=["extras"])
np                    = _require("numpy",                  "numpy")
_                     = _require("sentence_transformers",  "sentence-transformers")
from sentence_transformers import SentenceTransformer

# ═══════════════════════════════════════════════════════════════════════════════
#  ① 설정
# ═══════════════════════════════════════════════════════════════════════════════
DB_CONFIG = {
    "host":     os.getenv("DB_HOST",  "localhost"),
    "port":     int(os.getenv("DB_PORT",  "5433")),      # pgvector-db-gpu 포트
    "dbname":   os.getenv("DB_NAME",  "vector_1"),
    "user":     os.getenv("DB_USER",  "myuser"),
    "password": os.getenv("DB_PASS", "changeme"),
}

MODEL_NAME      = os.getenv("EMBED_MODEL", "nlpai-lab/KURE-v1")
MODEL_DIM       = 1024    # KURE-v1 출력 차원
MAX_CHUNK_CHARS = 700     # 제N조 단위 최대 자수
MIN_CHUNK_CHARS = 40      # 이보다 짧으면 이전 청크와 병합
TOP_K           = int(os.getenv("TOP_K", "10"))

# ─── Ollama 설정 ──────────────────────────────────────────────────────────────
OLLAMA_HOST         = os.getenv("OLLAMA_HOST",         "http://localhost:11435")  # ollama-gpu 포트
OLLAMA_MODEL        = os.getenv("OLLAMA_MODEL",        "gemma2:9b-instruct-q4_K_M")
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "gemini-3-flash-preview:cloud")

# ─── 대상 테이블 ──────────────────────────────────────────────────────────────
# smart_embed 전용 테이블을 기본으로 사용합니다.
# OpenWebUI의 document_chunk 테이블과 완전히 분리됩니다.
TARGET_TABLE     = os.getenv("TARGET_TABLE",      "smart_embed")
SMART_EMBED_TABLE       = "smart_embed"              # 전용 테이블명 (고정)
SMART_EMBED_COLLECTIONS = "smart_embed_collections"  # 컬렉션 관리 테이블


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

# 줄머리의 마크다운 헤딩 마커(#, ##, ### …)와 공백을 허용한다.
# (Gemini/마크다운 변환 문서는 "### 제62조(징계)" 형태라 # 미허용 시 조문 인식 실패)
_ARTICLE_RE = re.compile(
    r'^#{0,6}\s*(제\s*\d+\s*조(?:의\s*\d+)?\s*[\(\（【〔][^\)\）】〕]+[\)\）】〕])',
    re.MULTILINE
)
_CHAPTER_RE = re.compile(r'^#{0,6}\s*(제\s*\d+\s*장\s+.+)', re.MULTILINE)
_ITEM_RE    = re.compile(r'(?=^[①②③④⑤⑥⑦⑧⑨⑩]|^\d+\.\s)', re.MULTILINE)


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


# xlsx_to_txt 변환 결과의 섹션 헤더 (=== 시트명 ===)
_XLSX_SECTION_RE = re.compile(r'^={3}\s*(.+?)\s*={3}$', re.MULTILINE)
# SOP 스타일 번호 단계 (1.0, 2.0, 10.0 ... )
_SOP_STEP_RE     = re.compile(r'^\s*(\d+\.\d+)\s+\S', re.MULTILINE)


def _split_sop_section(section_title: str, section_text: str) -> List[Dict]:
    """
    SOP/매뉴얼 섹션을 번호 단계 또는 줄 수 기준으로 분할합니다.
    (1.0 hostname 설정, 2.0 설치 파일 다운로드 … 패턴)
    """
    step_matches = list(_SOP_STEP_RE.finditer(section_text))
    chunks = []

    if step_matches:
        # 단계별 분할
        positions = [m.start() for m in step_matches] + [len(section_text)]
        header_text = section_text[:step_matches[0].start()].strip()

        for idx, (start, end) in enumerate(zip(positions[:-1], positions[1:])):
            step_text  = section_text[start:end].strip()
            step_label = step_matches[idx].group(1)

            # 단계가 MAX_CHUNK_CHARS 초과이면 줄 단위로 분할
            if len(step_text) <= MAX_CHUNK_CHARS:
                content = (header_text + "\n" + step_text) if (header_text and idx == 0) else step_text
                chunks.append({"type": "sop_step", "chapter": section_title,
                                "article": f"Step {step_label}", "content": content})
            else:
                # 줄 단위로 그룹핑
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
        # 단계 번호 없음 → 줄 묶음으로 분할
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
    """
    xlsx_to_txt 변환 결과(=== 시트명 === 헤더 포함)를 섹션 단위로 분할합니다.
    해당 패턴이 없으면 None 반환 → 기존 paragraph 방식으로 폴백.
    """
    section_matches = list(_XLSX_SECTION_RE.finditer(text))
    if not section_matches:
        return None

    chunks = []
    for i, match in enumerate(section_matches):
        title  = match.group(1).strip()
        start  = match.end()
        end    = section_matches[i + 1].start() if i + 1 < len(section_matches) else len(text)
        body   = text[start:end].strip()

        if not body:
            continue

        if len(body) <= MAX_CHUNK_CHARS:
            chunks.append({"type": "xlsx_section", "chapter": title,
                            "article": "", "content": f"=== {title} ===\n{body}"})
        else:
            # 큰 섹션 → SOP 단계 또는 줄 단위로 세분화
            sub = _split_sop_section(title, body)
            # 섹션 제목 prefix 추가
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
    # ① xlsx_to_txt 변환 결과 (=== 시트명 === 패턴)
    xlsx_chunks = _split_xlsx_sections(text)
    if xlsx_chunks:
        return xlsx_chunks

    chapter_matches = list(_CHAPTER_RE.finditer(text))
    article_matches = list(_ARTICLE_RE.finditer(text))

    # ② 한국어 법률/규정 (제N조 패턴)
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
#  ④ 파일 처리 (txt / xlsx / csv / docx 지원)
# ═══════════════════════════════════════════════════════════════════════════════

def _read_docx(file_path: str) -> str:
    """python-docx로 Word 문서(.docx) 텍스트 추출"""
    try:
        from docx import Document
        doc = Document(file_path)
        parts = []
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text)
        # 표 내용도 추출
        for table in doc.tables:
            for row in table.rows:
                row_text = "\t".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    parts.append(row_text)
        return "\n".join(parts)
    except Exception as e:
        return f"[docx 파싱 오류: {e}]"


def _read_xlsx(file_path: str) -> str:
    """
    xlsx 파일을 텍스트로 변환합니다.
    각 시트를 섹션으로, 각 행을 줄로 변환합니다.
    """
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

        # 헤더 행 (첫 번째 행)
        headers = []
        for cell in next(ws.iter_rows(max_row=1), []):
            headers.append(str(cell.value or "").strip())

        # 데이터 행
        for row in ws.iter_rows(min_row=2, values_only=True):
            # 빈 행 스킵
            if all(v is None or str(v).strip() == "" for v in row):
                continue
            cells = [str(v or "").strip() for v in row]

            if headers and any(h for h in headers):
                # 헤더가 있으면 "헤더: 값" 형태로
                parts = [f"{h}: {v}" for h, v in zip(headers, cells) if h or v]
                rows_text.append("  ".join(parts))
            else:
                rows_text.append("  ".join(c for c in cells if c))

        if rows_text:
            section = f"### {sheet_name}\n" + "\n".join(rows_text)
            sections.append(section)

    return "\n\n".join(sections)


def _read_csv(file_path: str) -> str:
    """csv 파일을 텍스트로 변환"""
    import csv
    rows_text = []
    headers = []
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
    """텍스트 파일 읽기 (인코딩 자동 감지)"""
    for enc in ("utf-8", "utf-8-sig", "cp949", "euc-kr", "latin-1"):
        try:
            with open(file_path, 'r', encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, Exception):
            continue
    return ""


# ── PPTX 파서 ──────────────────────────────────────────────────────────────────

def _ollama_vision(image_b64: str, prompt: str, model: str = OLLAMA_VISION_MODEL) -> str:
    """Ollama 비전 모델로 이미지 설명 생성"""
    url  = f"{OLLAMA_HOST}/api/chat"
    body = json.dumps({
        "model":    model,
        "messages": [{"role": "user", "content": prompt, "images": [image_b64]}],
        "stream":   False,
    }).encode("utf-8")
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read())
            return data.get("message", {}).get("content", "").strip()
    except Exception as e:
        return f"[비전 오류: {e}]"


def _render_slide_to_png_b64(pptx_path: str, slide_index: int) -> Optional[str]:
    """
    LibreOffice headless 로 특정 슬라이드를 PNG 로 변환 후 base64 반환.
    libreoffice 미설치 시 None 반환.
    """
    import tempfile, base64, glob as _glob
    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            result = subprocess.run(
                ["libreoffice", "--headless", "--convert-to", "png",
                 "--outdir", tmpdir, pptx_path],
                capture_output=True, text=True, timeout=60
            )
        except FileNotFoundError:
            return None
        except subprocess.TimeoutExpired:
            return None

        # libreoffice 는 모든 슬라이드를 한 번에 변환 (파일명-숫자.png)
        stem = Path(pptx_path).stem
        # 파일명 패턴: stem.png (1장) 또는 stem-N.png (여러 장, 1-indexed)
        candidates = sorted(_glob.glob(f"{tmpdir}/{stem}*.png"))
        if not candidates:
            return None

        # 슬라이드 인덱스 0-based → 파일 선택
        # libreoffice 출력: slide-1.png, slide-2.png ... 또는 stem.png (1장짜리)
        if len(candidates) == 1:
            target = candidates[0]
        else:
            idx = min(slide_index, len(candidates) - 1)
            target = candidates[idx]

        with open(target, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")


def _has_visual_content(slide) -> bool:
    """슬라이드에 이미지 또는 차트가 있으면 True"""
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    for shape in slide.shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            return True
        if shape.shape_type == MSO_SHAPE_TYPE.CHART:
            return True
        # 그룹 도형 안에 이미지가 있을 수 있음
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            return True
    return False


def _extract_slide_text(slide) -> str:
    """슬라이드에서 텍스트 (제목, 텍스트박스, 표) 추출"""
    parts = []
    for shape in slide.shapes:
        if shape.has_text_frame:
            t = shape.text_frame.text.strip()
            if t:
                parts.append(t)
        if shape.has_table:
            rows = []
            for row in shape.table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    rows.append(" | ".join(cells))
            if rows:
                parts.append("\n".join(rows))
        if shape.has_chart and shape.chart.has_title:
            title = shape.chart.chart_title.text_frame.text.strip()
            if title:
                parts.append(f"[차트: {title}]")
    return "\n".join(parts)


def _read_pptx(file_path: str, use_vision: bool = True,
               verbose: bool = True) -> List[Dict]:
    """
    PPTX 파일을 슬라이드 단위로 파싱합니다.
    - 텍스트만 있는 슬라이드: 텍스트 직접 추출
    - 이미지/차트 있는 슬라이드: 텍스트 + 비전 모델 설명 병합
    use_vision=False 이면 비전 모델 호출 없이 텍스트만 추출합니다.
    """
    try:
        from pptx import Presentation
    except ImportError:
        print("  [오류] python-pptx 필요: pip install python-pptx")
        return []

    prs    = Presentation(file_path)
    slides_data: List[Dict] = []

    for i, slide in enumerate(prs.slides):
        slide_num  = i + 1
        text_part  = _extract_slide_text(slide)
        has_visual = _has_visual_content(slide)
        vision_desc = ""

        if has_visual and use_vision:
            if verbose:
                print(f"    슬라이드 {slide_num}: 이미지 감지 → 비전 모델 호출...")
            from pptx.enum.shapes import MSO_SHAPE_TYPE as _MSO
            import base64 as _b64
            def _collect_imgs(shapes):
                imgs = []
                for s in shapes:
                    if s.shape_type == _MSO.PICTURE:
                        try: imgs.append(_b64.b64encode(s.image.blob).decode("utf-8"))
                        except: pass
                    elif s.shape_type == _MSO.GROUP:
                        try: imgs.extend(_collect_imgs(s.shapes))
                        except: pass
                return imgs
            img_descs = []
            for img_b64 in _collect_imgs(slide.shapes):
                d = _ollama_vision(img_b64,
                    "이 이미지에 보이는 텍스트를 빠짐없이 그대로 추출해주세요. "
                    "해석, 설명, 추론은 하지 마세요. "
                    "보이는 글자만 마크다운 형식으로 출력하세요.",
                    model=OLLAMA_VISION_MODEL)
                if d and not d.startswith("[비전 오류"): img_descs.append(d)
            vision_desc = "\n".join(img_descs)

        # 제목 추출 (있으면)
        title = ""
        if slide.shapes.title and slide.shapes.title.text.strip():
            title = slide.shapes.title.text.strip()

        content_parts = []
        if title:
            content_parts.append(f"[슬라이드 {slide_num}] {title}")
        elif text_part or vision_desc:
            content_parts.append(f"[슬라이드 {slide_num}]")

        if text_part:
            content_parts.append(text_part)
        if vision_desc:
            content_parts.append(f"[시각 자료 설명]\n{vision_desc}")

        content = "\n".join(content_parts).strip()
        if content:
            slides_data.append({
                "slide":      slide_num,
                "title":      title,
                "has_visual": has_visual,
                "content":    content,
            })

    return slides_data


def _pptx_slides_to_chunks(slides_data: List[Dict], file_path: str) -> List[Dict]:
    """슬라이드 데이터를 smart_embed 청크 형식으로 변환"""
    chunks = []
    for slide in slides_data:
        content = slide["content"]
        if not content.strip():
            continue
        # 슬라이드가 MAX_CHUNK_CHARS 초과면 분할
        if len(content) <= MAX_CHUNK_CHARS:
            chunks.append({
                "type":    "pptx_slide",
                "chapter": slide["title"],
                "article": f"슬라이드 {slide['slide']}",
                "content": content,
            })
        else:
            # 긴 슬라이드는 단락 단위로 분할
            sub_chunks = _split_by_paragraphs(content)
            for j, sc in enumerate(sub_chunks):
                sc["type"]    = "pptx_slide_part"
                sc["chapter"] = slide["title"]
                sc["article"] = f"슬라이드 {slide['slide']}-{j+1}"
            chunks.extend(sub_chunks)
    return chunks


def process_file(file_path: str, verbose: bool = True,
                 pptx_vision: bool = True) -> List[Dict]:
    ext = Path(file_path).suffix.lower()

    # ── PPTX 전용 경로 ───────────────────────────────────────────────────────
    if ext in (".pptx", ".ppt"):
        if verbose:
            print(f"  ✓ PPTX 파일 파싱 중...")
        slides_data = _read_pptx(file_path, use_vision=pptx_vision, verbose=verbose)
        chunks = _pptx_slides_to_chunks(slides_data, file_path)
        if verbose:
            visual_cnt = sum(1 for s in slides_data if s["has_visual"])
            print(f"  ✓ {len(slides_data)}슬라이드 → {len(chunks)}개 청크  "
                  f"(시각자료 포함 슬라이드: {visual_cnt}개)")
        return chunks

    if ext in (".xlsx", ".xls"):
        text = _read_xlsx(file_path)
        toc_removed = False
        if verbose:
            print(f"  ✓ Excel 파일 변환  ({len(text)}자)")
    elif ext == ".docx":
        text = _read_docx(file_path)
        toc_removed = False
        if verbose:
            print(f"  ✓ Word 문서 변환  ({len(text)}자)")
    elif ext == ".csv":
        text = _read_csv(file_path)
        toc_removed = False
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
        return []

    chunks = smart_chunk(text)

    if verbose:
        avg = sum(len(c["content"]) for c in chunks) // max(len(chunks), 1)
        print(f"  ✓ {len(chunks)}개 청크  (평균 {avg}자/청크)")

    return chunks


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


def embed_texts(texts: List[str]) -> "np.ndarray":
    return get_model().encode(
        texts, normalize_embeddings=True,
        show_progress_bar=(len(texts) > 20), batch_size=32
    )


def pad_vector(vec: "np.ndarray", target_dim: int) -> List[float]:
    """모델 출력(768) → 테이블 벡터 차원(예: 1536) 으로 제로패딩"""
    if len(vec) == target_dim:
        return vec.tolist()
    padded = np.zeros(target_dim, dtype=np.float32)
    padded[:len(vec)] = vec
    return padded.tolist()


def chunk_to_embed_text(chunk: Dict) -> str:
    parts = []
    if chunk.get("source"):
        parts.append(chunk["source"])
    if chunk.get("chapter"):
        parts.append(chunk["chapter"])
    if chunk.get("article"):
        parts.append(chunk["article"])
    parts.append(chunk["content"])
    return " ".join(parts)


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑥ DB 관리
# ═══════════════════════════════════════════════════════════════════════════════

def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def _file_hash(file_path: str) -> str:
    with open(file_path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


# ── smart_embed 전용 테이블 생성 ─────────────────────────────────────────────

def create_smart_embed_table(conn, dim: int = MODEL_DIM) -> bool:
    """
    smart_embed 전용 테이블과 인덱스를 생성합니다.
    이미 존재하면 건너뜁니다.
    """
    with conn.cursor() as cur:
        # pgvector 확장 활성화 (없으면 생성)
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")

        # 테이블 생성
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS {SMART_EMBED_TABLE} (
                id              TEXT        PRIMARY KEY DEFAULT gen_random_uuid()::TEXT,
                collection_name TEXT        NOT NULL,
                "text"          TEXT        NOT NULL,
                vmetadata       JSONB,
                "vector"        vector({dim})
            );
        """)

        # HNSW 벡터 인덱스 (코사인 유사도)
        cur.execute(f"""
            CREATE INDEX IF NOT EXISTS {SMART_EMBED_TABLE}_vector_hnsw_idx
            ON {SMART_EMBED_TABLE}
            USING hnsw ("vector" vector_cosine_ops)
            WITH (m = 16, ef_construction = 64);
        """)

        # collection_name 인덱스 (필터링 속도)
        cur.execute(f"""
            CREATE INDEX IF NOT EXISTS {SMART_EMBED_TABLE}_collection_idx
            ON {SMART_EMBED_TABLE} (collection_name);
        """)

        # vmetadata 인덱스 (파일 소스 검색)
        cur.execute(f"""
            CREATE INDEX IF NOT EXISTS {SMART_EMBED_TABLE}_vmetadata_idx
            ON {SMART_EMBED_TABLE} USING gin (vmetadata);
        """)

        # 컬렉션 관리 테이블
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS {SMART_EMBED_COLLECTIONS} (
                name        TEXT PRIMARY KEY,
                description TEXT,
                created_at  TIMESTAMPTZ DEFAULT now()
            );
        """)

        conn.commit()

    # 생성 확인
    schema = get_table_schema(conn, SMART_EMBED_TABLE)
    return len(schema) > 0


def ensure_smart_embed_table(conn) -> bool:
    """
    smart_embed 테이블이 없으면 자동 생성합니다.
    반환: True(준비 완료) / False(생성 실패)
    """
    schema = get_table_schema(conn, SMART_EMBED_TABLE)
    if schema:
        return True   # 이미 존재

    print(f"  📋 '{SMART_EMBED_TABLE}' 테이블 없음 → 자동 생성 중...")
    try:
        ok = create_smart_embed_table(conn, dim=MODEL_DIM)
        if ok:
            print(f"  ✓ '{SMART_EMBED_TABLE}' 테이블 생성 완료  (vector dim={MODEL_DIM})")
        return ok
    except Exception as e:
        print(f"  [오류] 테이블 생성 실패: {e}")
        return False


# ── 테이블 스키마 자동 감지 ───────────────────────────────────────────────────

def get_vector_tables(conn) -> List[Dict]:
    """DB에서 vector 타입 컬럼을 가진 테이블 목록 반환"""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT
                c.table_name,
                c.column_name          AS vec_col,
                c.udt_name,
                obj_description(pc.oid, 'pg_class') AS table_comment,
                (SELECT COUNT(*) FROM information_schema.columns
                 WHERE table_name = c.table_name) AS col_count
            FROM information_schema.columns c
            JOIN pg_class pc ON pc.relname = c.table_name
            WHERE c.udt_name = 'vector'
              AND c.table_schema = 'public'
            ORDER BY c.table_name;
        """)
        rows = cur.fetchall()
    return [{"table": r[0], "vec_col": r[1], "udt": r[2]} for r in rows]


def get_table_schema(conn, table_name: str) -> List[Dict]:
    """테이블 컬럼 목록 반환"""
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
    """벡터 컬럼의 차원 수 반환"""
    with conn.cursor() as cur:
        cur.execute(f"""
            SELECT atttypmod
            FROM pg_attribute a
            JOIN pg_class c ON c.oid = a.attrelid
            WHERE c.relname = %s AND a.attname = %s;
        """, (table_name, vec_col))
        row = cur.fetchone()
        return row[0] if row else MODEL_DIM


def auto_detect_table(conn) -> Optional[str]:
    """
    사용할 벡터 테이블 자동 감지.
    smart_embed 전용 테이블을 최우선으로 반환합니다.
    """
    tables = get_vector_tables(conn)

    # 1순위: smart_embed 전용 테이블
    for t in tables:
        if t["table"] == SMART_EMBED_TABLE:
            return SMART_EMBED_TABLE

    # 2순위: 아직 없으면 None (호출 측에서 자동 생성)
    return None


# ── 삽입 / 삭제 ──────────────────────────────────────────────────────────────

def _build_insert(table_name: str, schema_cols: List[Dict],
                  chunk: Dict, embedding: List[float],
                  file_path: str, chunk_idx: int,
                  collection_name: str) -> Tuple[str, tuple]:
    """
    테이블 스키마에 따라 INSERT 문과 값을 동적으로 생성합니다.
    OpenWebUI 테이블 컬럼 이름 패턴을 자동으로 맞춥니다.
    """
    col_names = {c["col"] for c in schema_cols}
    fname     = Path(file_path).name
    fhash     = _file_hash(file_path)
    meta      = json.dumps({
        "source":     fname,
        "file_hash":  fhash,
        "chunk_idx":  chunk_idx,
        "chapter":    chunk.get("chapter", ""),
        "article":    chunk.get("article", ""),
        "chunk_type": chunk.get("type", ""),
    }, ensure_ascii=False)

    # 컬럼 UDT 타입 조회 (::jsonb / ::vector 캐스팅용)
    col_udt = {c["col"]: c["udt"] for c in schema_cols}

    # 공통 매핑
    col_map = {}

    # id 컬럼
    if "id" in col_names:
        col_map["id"] = str(uuid.uuid4())

    # 컨텐츠 컬럼 (document, content, text, page_content 등)
    for cname in ["content", "document", "text", "page_content"]:
        if cname in col_names:
            col_map[cname] = chunk["content"]
            break

    # 메타데이터 컬럼 — vmetadata(OpenWebUI) 우선
    for cname in ["vmetadata", "metadata", "cmetadata", "meta"]:
        if cname in col_names:
            col_map[cname] = meta
            break

    # 컬렉션 / 파일명
    for cname in ["collection_name", "collection", "namespace", "source"]:
        if cname in col_names:
            col_map[cname] = collection_name
            break

    # 벡터 컬럼 (나중에 처리)
    vec_col = None
    for c in schema_cols:
        if c["udt"] == "vector":
            vec_col = c["col"]
            break

    if vec_col:
        col_map[vec_col] = embedding   # 리스트 → 나중에 ::vector 캐스팅

    # NULL 허용 컬럼 중 자주 있는 것들 채우기
    for cname in ["user_id", "file_id"]:
        if cname in col_names and cname not in col_map:
            col_map[cname] = None

    cols   = list(col_map.keys())
    values = list(col_map.values())

    # 예약어 컬럼명 큰따옴표 처리 + 타입 인식 캐스팅
    quoted_cols  = [f'"{c}"' for c in cols]
    placeholders = []
    for col in cols:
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
    return sql, tuple(values)


def delete_file_from_table(conn, table_name: str, schema_cols: List[Dict],
                            fname: str, fhash: str) -> int:
    """파일 관련 기존 청크 삭제 (메타데이터 JSON 또는 source 컬럼 기준)"""
    col_names = {c["col"] for c in schema_cols}
    deleted = 0

    with conn.cursor() as cur:
        # metadata JSON 필드에서 file_hash 로 삭제
        for meta_col in ["vmetadata", "metadata", "cmetadata", "meta"]:
            if meta_col in col_names:
                try:
                    cur.execute(
                        f'DELETE FROM {table_name} WHERE "{meta_col}"::jsonb->>\'file_hash\' = %s',
                        (fhash,)
                    )
                    deleted += cur.rowcount
                    break
                except Exception:
                    pass

        # source/collection 컬럼으로 삭제 (보조)
        if deleted == 0:
            for src_col in ["source", "collection_name", "collection"]:
                if src_col in col_names:
                    try:
                        cur.execute(
                            f'DELETE FROM {table_name} WHERE "{src_col}" = %s',
                            (fname,)
                        )
                        deleted += cur.rowcount
                        break
                    except Exception:
                        pass

        conn.commit()
    return deleted


def insert_chunks_to_table(conn, table_name: str, schema_cols: List[Dict],
                            vec_dim: int, file_path: str,
                            chunks: List[Dict], embeddings: "np.ndarray",
                            collection_name: str):
    fname = Path(file_path).name
    fhash = _file_hash(file_path)

    # 기존 동일 파일 삭제
    old_cnt = delete_file_from_table(conn, table_name, schema_cols, fname, fhash)
    if old_cnt:
        print(f"  ♻ 기존 {old_cnt}개 청크 교체")

    inserted = 0
    with conn.cursor() as cur:
        for i, (chunk, vec) in enumerate(zip(chunks, embeddings)):
            padded = pad_vector(vec, vec_dim)
            sql, values = _build_insert(
                table_name, schema_cols, chunk, padded,
                file_path, i, collection_name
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


# ── 검색 ─────────────────────────────────────────────────────────────────────

def resolve_collection(kb_filter: str) -> str:
    """컬렉션 이름을 그대로 반환 (smart_embed는 OpenWebUI와 무관)."""
    return kb_filter


# ── 컬렉션(KB) 관리 ──────────────────────────────────────────────────────────

def cmd_kb_create(name: str, description: str = ""):
    conn = get_conn()

    # smart_embed 테이블이 없으면 먼저 생성
    if not get_table_schema(conn, SMART_EMBED_TABLE):
        print(f"  '{SMART_EMBED_TABLE}' 테이블 없음 → 자동 생성 중...")
        create_smart_embed_table(conn, dim=MODEL_DIM)

    # smart_embed_collections 테이블이 없으면 생성
    if not get_table_schema(conn, SMART_EMBED_COLLECTIONS):
        with conn.cursor() as cur:
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS {SMART_EMBED_COLLECTIONS} (
                    name        TEXT PRIMARY KEY,
                    description TEXT,
                    created_at  TIMESTAMPTZ DEFAULT now()
                );
            """)
            conn.commit()

    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO {SMART_EMBED_COLLECTIONS} (name, description) VALUES (%s, %s)"
            f" ON CONFLICT (name) DO UPDATE SET description = EXCLUDED.description",
            (name, description)
        )
        conn.commit()
    conn.close()
    print(f"✅ 컬렉션 생성: '{name}'")
    print(f"   이제 인덱싱: python smart_embed.py index <파일> --collection \"{name}\"")
    print(f"   RAG 검색:    python smart_embed.py rag \"질문\" --kb \"{name}\"")


def cmd_kb_list_local():
    conn = get_conn()

    # smart_embed_collections 테이블이 없으면 빈 목록
    if not get_table_schema(conn, SMART_EMBED_COLLECTIONS):
        print("컬렉션 없음  (python smart_embed.py kb-create <이름>)")
        conn.close()
        return

    with conn.cursor() as cur:
        cur.execute(f"""
            SELECT c.name, c.description, c.created_at,
                   COUNT(s.id) AS chunks
            FROM {SMART_EMBED_COLLECTIONS} c
            LEFT JOIN {SMART_EMBED_TABLE} s ON s.collection_name = c.name
            GROUP BY c.name, c.description, c.created_at
            ORDER BY c.created_at;
        """)
        rows = cur.fetchall()
    conn.close()

    if not rows:
        print("컬렉션 없음  (python smart_embed.py kb-create <이름>)")
        return

    print(f"\n{'컬렉션 이름':<30} {'청크':>6}  설명")
    print("─" * 60)
    for name, desc, created_at, chunks in rows:
        print(f"{name:<30} {chunks:>6}  {desc or ''}")


def search_in_table(conn, table_name: str, schema_cols: List[Dict],
                    vec_dim: int, query: str, top_k: int,
                    file_filter: Optional[str] = None,
                    collection_filter: Optional[str] = None) -> List[Dict]:
    vec = pad_vector(embed_texts([query])[0], vec_dim)

    col_names = {c["col"] for c in schema_cols}
    vec_col   = next((c["col"] for c in schema_cols if c["udt"] == "vector"), None)
    con_col   = next((c for c in ["content", "document", "text", "page_content"]
                      if c in col_names), None)
    meta_col  = next((c for c in ["vmetadata", "metadata", "cmetadata", "meta"]
                      if c in col_names), None)
    coll_col  = next((c for c in ["collection_name", "collection", "namespace"]
                      if c in col_names), None)

    if not vec_col or not con_col:
        print("[오류] 벡터 컬럼 또는 컨텐츠 컬럼을 찾을 수 없음")
        return []

    # 예약어 컬럼명 큰따옴표 처리
    q_vec  = f'"{vec_col}"'
    q_con  = f'"{con_col}"'
    q_meta = f'"{meta_col}"' if meta_col else None

    conditions = []
    extra_params = []

    if collection_filter and coll_col:
        conditions.append(f'"{coll_col}" = %s')
        extra_params.append(collection_filter)
    elif file_filter and q_meta:
        conditions.append(f"{q_meta}::text ILIKE %s")
        extra_params.append(f"%{file_filter}%")

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params = [vec] + extra_params + [vec, top_k]

    with conn.cursor(cursor_factory=psycopg2_extras_mod.DictCursor) as cur:
        # ef_search를 높이면 HNSW 탐색 범위가 넓어져 검색 일관성 향상
        cur.execute("SET hnsw.ef_search = 200")
        meta_select = f"{q_meta} AS meta," if q_meta else "NULL AS meta,"
        cur.execute(f"""
            SELECT {q_con} AS content,
                   {meta_select}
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
            "content":  row["content"],
            "score":    float(row["score"]),
            "chapter":  meta.get("chapter", ""),
            "article":  meta.get("article", ""),
            "source":   meta.get("source", ""),
        })
    return results


def fetch_full_article(conn, table_name: str, source: str, article: str) -> Optional[str]:
    """동일 조항(source+article)의 분할 청크를 chunk_idx 순으로 재조립해 전체 원문 반환.
    분할되지 않았으면 단일 청크 그대로 반환. 메타데이터가 없으면 None.
    """
    if not source or not article:
        return None
    with conn.cursor() as cur:
        cur.execute(f"""
            SELECT string_agg(text, E'\n'
                       ORDER BY COALESCE((vmetadata->>'chunk_idx')::int, 0)) AS full_text
            FROM {table_name}
            WHERE vmetadata->>'source' = %s
              AND vmetadata->>'article' = %s
        """, (source, article))
        row = cur.fetchone()
    return row[0] if row and row[0] else None


def hybrid_expand(conn, table_name: str, results: List[Dict]) -> List[Dict]:
    """하이브리드 2단계: 벡터 검색 결과(results)의 각 조항을
    SQL로 전체 원문(분할 청크 재조립)으로 치환한다.
    - article 메타데이터가 있는 청크 → 같은 조항의 모든 분할을 합쳐 1개로 (잘림 방지)
    - 같은 조항이 여러 청크로 검색되면 1개로 중복 제거(최고 점수 유지)
    - article 이 없는 청크(서문/단락 등)는 그대로 둔다
    """
    expanded, seen_articles = [], {}
    for r in results:
        src, art = r.get("source", ""), r.get("article", "")
        if art:
            key = (src, art)
            if key in seen_articles:
                # 이미 추가된 조항 → 점수만 최고치로 갱신
                idx = seen_articles[key]
                if r["score"] > expanded[idx]["score"]:
                    expanded[idx]["score"] = r["score"]
                continue
            full = fetch_full_article(conn, table_name, src, art)
            seen_articles[key] = len(expanded)
            expanded.append({**r, "content": full if full else r["content"]})
        else:
            expanded.append(r)
    # 점수 내림차순 재정렬 (조항 통합 후 순위 안정화)
    expanded.sort(key=lambda x: x["score"], reverse=True)
    return expanded


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑦ CLI 명령
# ═══════════════════════════════════════════════════════════════════════════════

def get_target_table(conn, auto_create: bool = True) -> Optional[str]:
    """
    사용할 테이블 반환.
    smart_embed 테이블이 없으면 auto_create=True 일 때 자동 생성합니다.
    """
    # 환경변수로 다른 테이블 지정된 경우
    if TARGET_TABLE and TARGET_TABLE != SMART_EMBED_TABLE:
        return TARGET_TABLE

    # smart_embed 테이블 존재 확인
    schema = get_table_schema(conn, SMART_EMBED_TABLE)
    if schema:
        return SMART_EMBED_TABLE

    # 없으면 자동 생성
    if auto_create:
        ok = ensure_smart_embed_table(conn)
        if ok:
            return SMART_EMBED_TABLE

    return None


def cmd_db_inspect():
    """DB의 벡터 테이블 구조를 출력합니다."""
    print(f"\n🔌 DB 연결: {DB_CONFIG['dbname']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}")
    conn = get_conn()
    print("  ✓ 연결 성공\n")

    # smart_embed 전용 테이블 상태
    se_schema = get_table_schema(conn, SMART_EMBED_TABLE)
    print(f"{'='*60}")
    if se_schema:
        vec_dim = get_vector_dim(conn, SMART_EMBED_TABLE,
                                  next(c["col"] for c in se_schema if c["udt"] == "vector"))
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM {SMART_EMBED_TABLE};")
            row_count = cur.fetchone()[0]
        print(f" ✅ smart_embed 전용 테이블: 준비됨  ({row_count:,}행, dim={vec_dim})")
    else:
        print(f" ⚠️  smart_embed 전용 테이블: 없음")
        print(f"    → 'python smart_embed.py create-table' 로 생성하세요.")
    print(f"{'='*60}\n")

    # 전체 벡터 테이블 목록
    tables = get_vector_tables(conn)
    if tables:
        print(f" DB 내 벡터 테이블 목록:\n")
        for t in tables:
            tname  = t["table"]
            schema = get_table_schema(conn, tname)
            vec_dim = get_vector_dim(conn, tname, t["vec_col"])
            with conn.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) FROM {tname};")
                row_count = cur.fetchone()[0]
            marker = " ◀ 현재 사용" if tname == SMART_EMBED_TABLE else ""
            print(f"  📋 {tname}  ({row_count:,}행, dim={vec_dim}){marker}")
            for c in schema:
                typ = c["udt"] if c["type"] == "USER-DEFINED" else c["type"]
                print(f"     {c['col']:<28} {typ}")
            print()

    conn.close()


def cmd_create_table():
    """smart_embed 전용 테이블을 생성합니다."""
    print(f"\n🔧 '{SMART_EMBED_TABLE}' 테이블 생성")
    print(f"   DB: {DB_CONFIG['dbname']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}")
    print(f"   벡터 차원: {MODEL_DIM}\n")

    conn = get_conn()
    schema = get_table_schema(conn, SMART_EMBED_TABLE)

    if schema:
        vec_dim = get_vector_dim(conn, SMART_EMBED_TABLE,
                                  next(c["col"] for c in schema if c["udt"] == "vector"))
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM {SMART_EMBED_TABLE};")
            cnt = cur.fetchone()[0]
        print(f"  이미 존재합니다  (dim={vec_dim}, {cnt:,}행)")
        conn.close()
        return

    ok = create_smart_embed_table(conn, dim=MODEL_DIM)
    conn.close()

    if ok:
        print(f"  ✅ 완료!")
        print(f"\n  테이블 컬럼:")
        print(f"    id              TEXT (UUID, PK)")
        print(f"    collection_name TEXT (파일명 또는 그룹)")
        print(f"    text            TEXT (청크 내용)")
        print(f"    vmetadata       JSONB (소스, 챕터, 조항 등)")
        print(f"    vector          vector({MODEL_DIM}) (임베딩 벡터)")
        print(f"\n  인덱스:")
        print(f"    HNSW (코사인 유사도) + collection_name + GIN(vmetadata)")
        print(f"\n  이제 인덱싱 가능: python smart_embed.py index <파일>")
    else:
        print(f"  [오류] 테이블 생성 실패")


def cmd_index(paths: List[str], collection: str = "", pptx_vision: bool = True):
    conn = get_conn()
    table_name = get_target_table(conn)

    if not table_name:
        print("[오류] 사용할 테이블을 찾을 수 없습니다.")
        print("  먼저 'python smart_embed.py db-inspect' 실행 후")
        print("  TARGET_TABLE 환경변수를 설정하세요.")
        conn.close()
        return

    schema = get_table_schema(conn, table_name)
    vec_dim = get_vector_dim(conn, table_name,
                              next(c["col"] for c in schema if c["udt"] == "vector"))
    conn.close()

    print(f"\n📌 대상 테이블: {table_name}  (벡터 dim={vec_dim})")

    files: List[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            for ext in ("*.txt", "*.md", "*.pptx", "*.ppt", "*.docx"):
                files.extend(path.glob(ext))
        elif path.is_file():
            files.append(path)
        else:
            print(f"[경고] 경로 없음: {p}")

    if not files:
        print("인덱싱할 파일 없음")
        return

    for file_path in files:
        fname = file_path.name
        coll  = collection or fname  # collection_name 기본값 = 파일명
        print(f"\n📄 {fname}  (collection={coll})")

        chunks = process_file(str(file_path), pptx_vision=pptx_vision)
        if not chunks:
            print("  ⚠ 청크 없음, 건너뜀")
            continue

        print(f"  🔢 임베딩 생성 중 ({len(chunks)}개)...")
        texts      = [chunk_to_embed_text(c) for c in chunks]
        embeddings = embed_texts(texts)

        conn = get_conn()
        insert_chunks_to_table(conn, table_name, schema, vec_dim,
                                str(file_path), chunks, embeddings, coll)
        conn.close()

    print("\n✅ 인덱싱 완료! OpenWebUI 검색에서 바로 확인 가능합니다.")


def cmd_search(query: str, top_k: int = TOP_K, file_filter: Optional[str] = None,
               full: bool = False, kb_filter: Optional[str] = None):
    conn = get_conn()
    table_name = get_target_table(conn)
    if not table_name:
        print("[오류] 테이블 없음. db-inspect 실행 후 TARGET_TABLE 설정하세요.")
        conn.close()
        return

    schema  = get_table_schema(conn, table_name)
    vec_dim = get_vector_dim(conn, table_name,
                              next(c["col"] for c in schema if c["udt"] == "vector"))

    collection_filter = None
    if kb_filter:
        collection_filter = resolve_collection(kb_filter)
        print(f"\n🔍 검색: \"{query}\"  (테이블: {table_name}, KB: {kb_filter})")
    elif file_filter:
        print(f"\n🔍 검색: \"{query}\"  (테이블: {table_name}, 파일: {file_filter})")
    else:
        print(f"\n🔍 검색: \"{query}\"  (테이블: {table_name})")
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
        print(f"\n[{i}] 유사도 {r['score']:.4f}  |  파일: {r['source']}")
        if r["chapter"]: print(f"     장: {r['chapter']}")
        if r["article"]: print(f"     조: {r['article']}")
        print(f"     내용:\n{textwrap.indent(preview, '     ')}")


def cmd_list():
    conn = get_conn()
    table_name = get_target_table(conn)
    if not table_name:
        print("[오류] 테이블 없음")
        conn.close()
        return

    schema    = get_table_schema(conn, table_name)
    col_names = {c["col"] for c in schema}
    meta_col  = next((c for c in ["vmetadata", "metadata", "cmetadata", "meta"]
                      if c in col_names), None)
    con_col   = next((c for c in ["content", "document", "text", "page_content"]
                      if c in col_names), None)
    coll_col  = next((c for c in ["collection_name", "collection", "namespace"]
                      if c in col_names), None)

    if not con_col:
        print(f"[오류] 컨텐츠 컬럼 없음")
        conn.close()
        return

    with conn.cursor() as cur:
        if meta_col:
            cur.execute(f"""
                SELECT "{meta_col}"::jsonb->>'source' AS fname,
                       "{meta_col}"::jsonb->>'source' AS src,
                       COUNT(*) AS chunks,
                       AVG(LENGTH("{con_col}"))::INT AS avg_chars
                FROM {table_name}
                WHERE "{meta_col}"::text LIKE '%source%'
                  AND "{meta_col}" IS NOT NULL
                GROUP BY 1, 2
                ORDER BY 1;
            """)
        elif coll_col:
            cur.execute(f"""
                SELECT "{coll_col}" AS fname,
                       "{coll_col}" AS src,
                       COUNT(*) AS chunks,
                       AVG(LENGTH("{con_col}"))::INT AS avg_chars
                FROM {table_name}
                GROUP BY "{coll_col}"
                ORDER BY "{coll_col}";
            """)
        else:
            print("[오류] 파일 구분 컬럼 없음")
            conn.close()
            return
        rows = cur.fetchall()
    conn.close()

    if not rows:
        print("인덱싱된 파일 없음")
        return

    print(f"\n{'파일명':<50} {'청크':>5} {'평균자':>7}")
    print("─" * 65)
    for fname, src, cnt, avg in rows:
        display = str(fname or src or "?")
        print(f"{display:<50} {cnt:>5} {avg:>7}자")


def cmd_show(file_name: str):
    conn = get_conn()
    table_name = get_target_table(conn)
    if not table_name:
        conn.close()
        return

    schema    = get_table_schema(conn, table_name)
    col_names = {c["col"] for c in schema}
    meta_col  = next((c for c in ["vmetadata", "metadata", "cmetadata", "meta",
                                   "doc_metadata", "extra_info"]
                      if c in col_names), None)
    con_col   = next((c for c in ["content", "document", "text", "page_content"]
                      if c in col_names), None)
    coll_col  = next((c for c in ["collection_name", "collection",
                                   "namespace", "source"]
                      if c in col_names), None)

    if not con_col:
        print("[오류] 컨텐츠 컬럼 없음 — db-inspect 로 컬럼 확인 필요")
        conn.close()
        return

    with conn.cursor() as cur:
        if meta_col:
            # smart_embed 메타데이터 JSON 에서 source 로 필터
            cur.execute(f"""
                SELECT "{meta_col}" AS raw_meta,
                       "{con_col}"  AS content,
                       LENGTH("{con_col}") AS chars
                FROM {table_name}
                WHERE "{meta_col}"::text ILIKE %s
                ORDER BY ("{meta_col}"::jsonb->>'chunk_idx')::INT NULLS LAST;
            """, (f"%{file_name}%",))
        elif coll_col:
            # 메타데이터 컬럼 없으면 collection_name 으로 필터
            cur.execute(f"""
                SELECT NULL AS raw_meta,
                       "{con_col}"  AS content,
                       LENGTH("{con_col}") AS chars
                FROM {table_name}
                WHERE "{coll_col}" ILIKE %s
                ORDER BY ctid;
            """, (f"%{file_name}%",))
        else:
            print(f"[오류] 파일 필터 컬럼 없음. 사용 가능한 컬럼: {sorted(col_names)}")
            conn.close()
            return

        rows = cur.fetchall()
    conn.close()

    if not rows:
        print(f"'{file_name}' 관련 데이터 없음")
        print(f"  힌트: db-inspect 로 실제 컬럼명 확인 후 collection_name 등 확인")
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


def ollama_list_models() -> List[str]:
    """Ollama 에서 사용 가능한 모델 목록 반환"""
    try:
        req = urllib.request.Request(f"{OLLAMA_HOST}/api/tags")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            return [m["name"] for m in data.get("models", [])]
    except Exception:
        return []


def ollama_chat(prompt: str, model: str = OLLAMA_MODEL, stream: bool = True,
                system: Optional[str] = None):
    """Ollama /api/chat 호출 (스트리밍)
    system: 시스템 프롬프트 (모델 동작 방식을 못박음)
    """
    url  = f"{OLLAMA_HOST}/api/chat"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    body = {
        "model":    model,
        "messages": messages,
        "stream":   stream,
    }
    # OLLAMA_NUM_CTX 환경변수가 있을 때만 options 추가 (없으면 모델 기본값 사용)
    num_ctx = os.getenv("OLLAMA_NUM_CTX")
    if num_ctx:
        body["options"] = {"num_ctx": int(num_ctx)}

    payload = json.dumps(body).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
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
        body = e.read().decode("utf-8", errors="ignore")
        print(f"\n[오류] Ollama HTTP {e.code}: {body}")
        models = ollama_list_models()
        if models:
            print(f"  사용 가능한 모델: {', '.join(models)}")
            print(f"  예) python smart_embed.py ask \"질문\" --model {models[0]}")
        else:
            print(f"  모델이 없습니다. 먼저 실행: docker exec -it ollama ollama pull gemma3:4b")
    except urllib.error.URLError as e:
        print(f"\n[오류] Ollama 연결 실패: {e}")
        print(f"  확인: docker ps | grep ollama")
        print(f"  포트 확인: curl http://localhost:11434/api/tags")


def cmd_ask(prompt: str, model: str = OLLAMA_MODEL):
    """RAG 없이 Ollama 에 직접 프롬프트 전송"""
    print(f"🤖 {model}\n{'─'*50}")
    ollama_chat(prompt, model=model)


def cmd_rag(query: str, top_k: int = TOP_K,
            model: str = OLLAMA_MODEL,
            file_filter: Optional[str] = None,
            use_llm: bool = True,
            kb_filter: Optional[str] = None):
    """
    벡터 검색 결과 있음 → 원문 그대로 출력 후 LLM 에 컨텍스트 전달.
    벡터 검색 결과 없음 → LLM 자체 추론 모드.
    (플래그 없이 내부 로직으로 자동 전환)
    """

    # ── 1) 벡터 검색 ──────────────────────────────────────────────────────────
    conn       = get_conn()
    table_name = get_target_table(conn)
    if not table_name:
        print("[오류] 테이블 없음. db-inspect 실행 후 TARGET_TABLE 설정하세요.")
        conn.close()
        return

    schema  = get_table_schema(conn, table_name)
    vec_dim = get_vector_dim(conn, table_name,
                              next(c["col"] for c in schema if c["udt"] == "vector"))

    collection_filter = None
    if kb_filter:
        collection_filter = resolve_collection(kb_filter)
        print(f"🔍 관련 문서 검색 중... (top={top_k}, KB: {kb_filter})")
    else:
        print(f"🔍 관련 문서 검색 중... (top={top_k})")
    results = search_in_table(conn, table_name, schema, vec_dim,
                               query, top_k, file_filter, collection_filter)
    # 하이브리드 2단계: 검색된 조항을 SQL로 전체 원문(분할 청크 재조립)으로 치환
    results = hybrid_expand(conn, table_name, results)
    conn.close()

    # ── 2) 결과 있음 → 원문 출력 + LLM 에 컨텍스트 전달 ─────────────────────
    if results:
        context_parts = []
        print(f"\n📄 검색 결과 {len(results)}개:\n{'═'*60}")
        for i, r in enumerate(results, 1):
            header = ""
            if r.get("chapter"): header += f"[{r['chapter']}] "
            if r.get("article"): header += f"{r['article']}"
            src   = r.get("source", "")
            score = r["score"]

            print(f"\n[{i}] 유사도 {score:.4f}  |  {src}  {header}")
            print("─" * 60)
            print(r["content"])          # 원문 전체, 생략 없이
            print()
            context_parts.append(f"[출처 {i}] {header.strip()}\n{r['content']}")

        if not use_llm:
            return

        # ── 결과 있음: ①코드가 원문 직접 출력 + ②LLM 분석 ─────────────────────
        # ① 키워드 매칭으로 가장 관련 높은 청크 선택 후 코드가 직접 verbatim 출력
        #    (LLM verbatim 복사는 visudo/<<heredoc 등에서 비결정적으로 멈추므로 사용 안 함)
        query_words = set(query.lower().split())
        def _relevance(r):
            text = r["content"].lower()
            hits = sum(1 for w in query_words if w in text)
            return (hits, r["score"])

        best = max(results, key=_relevance)
        b_header = ""
        if best.get("chapter"): b_header += f"[{best['chapter']}] "
        if best.get("article"): b_header += f"{best['article']}"

        print(f"{'═'*60}")
        print(f"📌 가장 관련 높은 원문  |  {best.get('source','')}  {b_header}\n")
        print(best["content"])

        if not use_llm:
            return

        # ② LLM: verbatim 복사(X), 문서 기반 질문 답변(O)
        context = "\n\n".join(context_parts)
        RAG_SYSTEM = (
            "당신은 문서 기반 질의응답 도우미입니다. "
            "제공된 참고 문서의 내용만을 근거로 질문에 답하세요. "
            "문서에 없는 내용은 추가하지 마세요."
        )
        prompt = f"""아래 참고 문서들을 빠짐없이 모두 읽고, 질문에서 요청한 모든 항목에 대해 답하세요.
참고 문서에 해당 내용이 있으면 반드시 포함해야 합니다. "관련 내용이 없습니다"는 문서를 전부 확인한 후에만 사용하세요.

참고 문서:
{context}

질문: {query}

위 참고 문서를 바탕으로 질문에서 요청한 각 항목을 빠짐없이 답하세요."""

        print(f"\n{'═'*60}")
        print(f"🤖 {model} 분석:\n")
        ollama_chat(prompt, model=model, system=RAG_SYSTEM)
        return

    # ── 3) 결과 없음 → LLM 자체 추론 모드 ───────────────────────────────────
    print("[결과 없음] 임베딩된 문서에서 관련 내용을 찾지 못했습니다.")

    if not use_llm:
        return

    print(f"\n🤖 {model} 추론 모드 (임베딩 문서 없음):\n")
    ollama_chat(query, model=model)


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑧ OpenWebUI 연동 (KB 등록 + 올바른 collection_name 으로 인덱싱)
# ═══════════════════════════════════════════════════════════════════════════════

OPENWEBUI_CONTAINER = os.getenv("OPENWEBUI_CONTAINER", "open-webui-gpu")
OPENWEBUI_DB_PATH   = "/app/backend/data/webui.db"


def _docker_python(script: str, container: str = "") -> str:
    """Docker 컨테이너에서 Python 스크립트를 stdin 으로 실행"""
    ctr = container or OPENWEBUI_CONTAINER
    try:
        result = subprocess.run(
            ["docker", "exec", "-i", ctr, "python3", "-"],
            input=script, capture_output=True, text=True, timeout=15
        )
        if result.returncode != 0 and result.stderr:
            print(f"  [docker 오류] {result.stderr.strip()[:200]}")
        return result.stdout.strip()
    except FileNotFoundError:
        print("  [경고] docker 명령어를 찾을 수 없음 — OpenWebUI 연동 불가")
        return ""
    except Exception as e:
        print(f"  [경고] docker exec 실패: {e}")
        return ""


def get_openwebui_kbs() -> List[Dict]:
    """OpenWebUI Knowledge Base 목록 반환"""
    script = f"""
import sqlite3
conn = sqlite3.connect("{OPENWEBUI_DB_PATH}")
cur = conn.cursor()
try:
    cur.execute("SELECT id, name FROM knowledge ORDER BY name")
    for r in cur.fetchall():
        print(r[0] + "|" + (r[1] or ""))
except Exception as e:
    import sys; print("ERROR:" + str(e), file=sys.stderr)
conn.close()
"""
    output = _docker_python(script)
    kbs = []
    for line in output.splitlines():
        if "|" in line:
            kb_id, name = line.split("|", 1)
            kbs.append({"id": kb_id.strip(), "name": name.strip()})
    return kbs


def get_openwebui_admin_user() -> Optional[str]:
    """OpenWebUI 어드민 사용자 ID 반환"""
    script = f"""
import sqlite3
conn = sqlite3.connect("{OPENWEBUI_DB_PATH}")
cur = conn.cursor()
cur.execute("SELECT id FROM user WHERE role='admin' LIMIT 1")
r = cur.fetchone()
print(r[0] if r else "")
conn.close()
"""
    result = _docker_python(script)
    return result.strip() or None


def register_file_in_openwebui(file_path: str, kb_id: str, user_id: str) -> str:
    """
    파일을 OpenWebUI SQLite 의 file + knowledge_file 테이블에 등록합니다.
    이미 등록된 경우 기존 ID 를 재사용합니다.
    반환: "EXISTS:<id>|LINKED" 등 상태 메시지
    """
    fname = Path(file_path).name
    with open(file_path, "rb") as f:
        raw = f.read()
    fhash   = hashlib.sha256(raw).hexdigest()
    fsize   = len(raw)
    file_id = str(uuid.uuid4())
    now     = int(_time.time())
    ext     = Path(file_path).suffix.lower()
    ctype   = {
        ".txt":  "text/plain",
        ".md":   "text/markdown",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".csv":  "text/csv",
    }.get(ext, "application/octet-stream")
    meta_dict = {
        "name": fname,
        "content_type": ctype,
        "size": fsize,
        "data": {"knowledge_id": kb_id},
        "collection_name": kb_id,
    }
    # JSON → 큰따옴표 탈출 (Python f-string 내 삽입용)
    meta_json_escaped = json.dumps(meta_dict, ensure_ascii=False).replace("\\", "\\\\").replace('"', '\\"')

    script = f"""
import sqlite3, uuid as _uuid
conn = sqlite3.connect("{OPENWEBUI_DB_PATH}")
cur  = conn.cursor()

fname    = "{fname}"
fhash    = "{fhash}"
kb_id    = "{kb_id}"
user_id  = "{user_id}"
now      = {now}
meta_raw = "{meta_json_escaped}"
file_id_new = "{file_id}"

cur.execute("SELECT id FROM file WHERE hash=?", (fhash,))
row = cur.fetchone()
if row:
    file_id = row[0]
    print("EXISTS:" + file_id)
else:
    file_id = file_id_new
    cur.execute(
        "INSERT INTO file (id,user_id,filename,meta,hash,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
        (file_id, user_id, fname, meta_raw, fhash, now, now)
    )
    conn.commit()
    print("INSERTED:" + file_id)

cur.execute("SELECT id FROM knowledge_file WHERE knowledge_id=? AND file_id=?", (kb_id, file_id))
if not cur.fetchone():
    kf_id = str(_uuid.uuid4())
    cur.execute(
        "INSERT INTO knowledge_file (id,user_id,knowledge_id,file_id,created_at,updated_at) VALUES (?,?,?,?,?,?)",
        (kf_id, user_id, kb_id, file_id, now, now)
    )
    conn.commit()
    print("LINKED")
else:
    print("ALREADY_LINKED")

conn.close()
"""
    return _docker_python(script)


def cmd_kb_list():
    """OpenWebUI Knowledge Base 목록 출력"""
    kbs = get_openwebui_kbs()
    if not kbs:
        print("[오류] OpenWebUI KB 목록을 가져올 수 없습니다.")
        print(f"  컨테이너: {OPENWEBUI_CONTAINER}")
        print(f"  환경변수: export OPENWEBUI_CONTAINER=<컨테이너명>")
        return
    print(f"\n{'KB 이름':<30} {'UUID'}")
    print("─" * 70)
    for kb in kbs:
        print(f"{kb['name']:<30} {kb['id']}")
    print(f"\n사용 예) python smart_embed.py register /path/file.txt --kb {kbs[0]['id']}")


def cmd_register(paths: List[str], kb_id: str, pptx_vision: bool = True):
    """
    파일을 OpenWebUI KB 에 등록하고 올바른 collection UUID 로 인덱싱합니다.
    OpenWebUI 검색 즉시 반영됩니다.

    예) python smart_embed.py register ruleopen1.txt --kb 3f08ad89-7c89-...
        python smart_embed.py register ruleopen1.txt --kb "111"   # 이름으로도 가능
    """
    # KB UUID or 이름 → UUID 조회
    kbs = get_openwebui_kbs()
    matched = [k for k in kbs
               if k["id"] == kb_id or k["name"].lower() == kb_id.lower()]
    if matched:
        kb_id   = matched[0]["id"]
        kb_name = matched[0]["name"]
    else:
        if len(kb_id) > 30:  # UUID 직접 입력, 조회 실패해도 진행
            kb_name = kb_id
            print(f"  [경고] OpenWebUI KB 조회 실패 — UUID 직접 사용: {kb_id}")
        else:
            print(f"[오류] KB '{kb_id}' 를 찾을 수 없습니다.")
            if kbs:
                print("  사용 가능한 KB:")
                for k in kbs:
                    print(f"    {k['name']:<25} {k['id']}")
            else:
                print("  kb-list 명령어로 KB 목록을 확인하세요.")
            return

    user_id = get_openwebui_admin_user()
    if not user_id:
        print("  [경고] OpenWebUI 사용자 ID 조회 실패 — SQLite 등록 건너뜀")

    # DB 초기화
    conn = get_conn()
    table_name = get_target_table(conn)
    if not table_name:
        print("[오류] 벡터 테이블 없음")
        conn.close()
        return
    schema  = get_table_schema(conn, table_name)
    vec_dim = get_vector_dim(conn, table_name,
                              next(c["col"] for c in schema if c["udt"] == "vector"))
    conn.close()

    print(f"\n📌 테이블: {table_name}  |  KB: {kb_name} ({kb_id})\n")

    # 파일 목록 수집
    files: List[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            for ext_pat in ("*.txt", "*.md", "*.xlsx", "*.csv", "*.pptx", "*.ppt", "*.docx"):
                files.extend(sorted(path.glob(ext_pat)))
        elif path.is_file():
            files.append(path)
        else:
            print(f"[경고] 경로 없음: {p}")

    if not files:
        print("처리할 파일 없음")
        return

    for file_path in files:
        fname = file_path.name
        print(f"📄 {fname}")

        # ① OpenWebUI SQLite 등록
        if user_id:
            reg_out = register_file_in_openwebui(str(file_path), kb_id, user_id)
            for line in reg_out.splitlines():
                if line.startswith("INSERTED:"):
                    print(f"  ✓ OpenWebUI 등록  (id={line[9:]})")
                elif line.startswith("EXISTS:"):
                    print(f"  - OpenWebUI 이미 등록됨  (id={line[7:]})")
                elif line == "LINKED":
                    print(f"  ✓ KB '{kb_name}' 에 연결")
                elif line == "ALREADY_LINKED":
                    print(f"  - KB 이미 연결됨")

        # ② 청킹
        chunks = process_file(str(file_path), pptx_vision=pptx_vision)
        if not chunks:
            print("  ⚠ 청크 없음, 건너뜀\n")
            continue

        # ③ 임베딩
        print(f"  🔢 임베딩 중 ({len(chunks)}개)...")
        texts      = [chunk_to_embed_text(c) for c in chunks]
        embeddings = embed_texts(texts)

        # ④ document_chunk 삽입 (collection_name = KB UUID)
        conn = get_conn()
        insert_chunks_to_table(conn, table_name, schema, vec_dim,
                                str(file_path), chunks, embeddings, kb_id)
        conn.close()
        print()

    print("✅ 완료! OpenWebUI 채팅에서 KB 선택 후 검색하세요.")


def cmd_delete(file_name: str):
    conn = get_conn()
    table_name = get_target_table(conn)
    if not table_name:
        conn.close()
        return

    schema   = get_table_schema(conn, table_name)
    col_names = {c["col"] for c in schema}
    meta_col  = next((c for c in ["vmetadata", "metadata", "cmetadata", "meta"]
                      if c in col_names), None)

    if not meta_col:
        print("[오류] 메타데이터 컬럼 없음")
        conn.close()
        return

    with conn.cursor() as cur:
        cur.execute(
            f'DELETE FROM {table_name} WHERE "{meta_col}"::jsonb->>\'source\' ILIKE %s',
            (f"%{file_name}%",)
        )
        deleted = cur.rowcount
        conn.commit()
    conn.close()
    print(f"✓ '{file_name}' 관련 {deleted}개 청크 삭제 완료")


# ═══════════════════════════════════════════════════════════════════════════════
#  ⑧ 진입점
# ═══════════════════════════════════════════════════════════════════════════════

USAGE = """
사용법:
  python3 smart_embed.py <명령> [옵션]

# 1. 테이블 생성 (최초 1회)
python3 smart_embed.py create-table

# 2. 컬렉션 생성
python3 smart_embed.py create "내규_2024"
python3 smart_embed.py create "내규_2024" --desc "2024년 내부 규정"

# 3. 파일 인덱싱
python3 smart_embed.py register ruleopen1.txt --kb "내규_2024"
python3 smart_embed.py register ./docs/ --kb "내규_2024"

# 4. 검색 / RAG
python3 smart_embed.py search "검색어" --kb "내규_2024"
python3 smart_embed.py rag "질문" --kb "내규_2024"

# 컬렉션 목록 확인
python3 smart_embed.py kb-list
"""


def main():
    if len(sys.argv) == 1:
        print(USAGE)
        sys.exit(0)

    parser = argparse.ArgumentParser(
        description=f"스마트 임베딩 파이프라인 — 전용 테이블({SMART_EMBED_TABLE}) 사용",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(f"""
        빠른 시작:
          1) python smart_embed.py create-table          # 전용 테이블 생성 (최초 1회)
          2) python smart_embed.py create "내규"           # 컬렉션 생성
          3) python smart_embed.py register <파일> --kb "내규"  # 인덱싱
          4) python smart_embed.py search "검색어" --kb "내규"  # 검색 확인
          5) python smart_embed.py rag "질문" --kb "내규"       # AI 답변

        테이블: {SMART_EMBED_TABLE}
        """)
    )
    sub = parser.add_subparsers(dest="cmd", metavar="명령")
    sub.required = True

    sub.add_parser("create-table", help=f"'{SMART_EMBED_TABLE}' 전용 테이블 생성 (최초 1회)")
    sub.add_parser("db-inspect",   help="DB 테이블 구조 확인")

    p = sub.add_parser("create", help="컬렉션(KB) 생성")
    p.add_argument("name",                      help="컬렉션 이름")
    p.add_argument("--desc", "-d", default="",  help="설명 (선택)")

    p = sub.add_parser("register", help="파일/디렉토리를 KB에 인덱싱")
    p.add_argument("paths",        nargs="+",   help="파일 또는 디렉토리 경로")
    p.add_argument("--kb",  "-b",  default="",  help="컬렉션(KB) 이름 (기본: 파일명)")
    p.add_argument("--no-vision",  action="store_true", dest="no_vision",
                   help="PPTX 이미지/차트 비전 설명 생략 (텍스트만 추출)")

    p = sub.add_parser("search", help="검색 테스트 (벡터 검색 결과만 출력)")
    p.add_argument("query")
    p.add_argument("--file", "-f", default=None,  help="파일명 필터")
    p.add_argument("--kb",   "-b", default=None,  help="컬렉션(KB) 이름 필터")
    p.add_argument("--top",  "-k", default=TOP_K, type=int)
    p.add_argument("--full",       action="store_true", help="청크 전체 내용 출력 (기본: 400자 미리보기)")

    p = sub.add_parser("ask", help="Ollama 에 직접 질문 (RAG 없음, 연결 테스트용)")
    p.add_argument("prompt",       help="프롬프트")
    p.add_argument("--model", "-m",default=OLLAMA_MODEL, help=f"Ollama 모델 (기본: {OLLAMA_MODEL})")

    p = sub.add_parser("rag",
        help="질문 → 벡터 검색 → 원문 출력 + AI 답변 (기본) / --no-llm 으로 원문만 출력")
    p.add_argument("query",        help="질문")
    p.add_argument("--model", "-m",default=OLLAMA_MODEL, help=f"Ollama 모델 (기본: {OLLAMA_MODEL})")
    p.add_argument("--file",  "-f",default=None,         help="파일명 필터")
    p.add_argument("--kb",    "-b",default=None,         help="컬렉션(KB) 이름 필터")
    p.add_argument("--top",   "-k",default=TOP_K, type=int)
    p.add_argument("--no-llm",     action="store_true", dest="no_llm",
                   help="원문만 출력하고 Ollama 호출 생략")

    sub.add_parser("list",    help="인덱싱된 파일 목록")
    sub.add_parser("kb-list", help="컬렉션(KB) 목록 및 청크 수 확인")

    p = sub.add_parser("show",   help="청크 구조 확인")
    p.add_argument("file")

    p = sub.add_parser("delete", help="파일 삭제")
    p.add_argument("file")

    args = parser.parse_args()

    if   args.cmd == "create-table": cmd_create_table()
    elif args.cmd == "db-inspect":   cmd_db_inspect()
    elif args.cmd == "create":       cmd_kb_create(args.name, args.desc)
    elif args.cmd == "register":     cmd_index(args.paths, args.kb,
                                               pptx_vision=not getattr(args, "no_vision", False))
    elif args.cmd == "search":       cmd_search(args.query, args.top, args.file, args.full, args.kb)
    elif args.cmd == "ask":          cmd_ask(args.prompt, args.model)
    elif args.cmd == "rag":          cmd_rag(args.query, args.top, args.model, args.file, not args.no_llm, args.kb)
    elif args.cmd == "list":         cmd_list()
    elif args.cmd == "kb-list":      cmd_kb_list_local()
    elif args.cmd == "show":         cmd_show(args.file)
    elif args.cmd == "delete":       cmd_delete(args.file)


if __name__ == "__main__":
    main()
