#!/usr/bin/env python3
"""
kb_api.py — Agent WebUI 지식기반 백엔드 (JSON 출력)
====================================================
smart_embed.py 의 임베딩 코드를 그대로 재사용하여
KB(컬렉션) 생성 / 파일 추가(임베딩) / 목록 / 삭제를 JSON 으로 처리합니다.

테이블: smart_embed, smart_embed_collections  (smart_embed.py 와 동일)

명령:
  python kb_api.py list                         # 컬렉션 목록 (JSON)
  python kb_api.py create <name> [desc]         # 컬렉션 생성
  python kb_api.py delete-kb <name>             # 컬렉션 + 청크 삭제
  python kb_api.py files <name>                 # 컬렉션 내 파일 목록
  python kb_api.py add <name> <filepath>        # 파일 임베딩하여 추가
  python kb_api.py delete-file <name> <source>  # 특정 파일 청크 삭제
"""

import sys
import json
import os
import re
import base64
import subprocess
import tempfile
import glob as _glob
import urllib.request
from pathlib import Path

import smart_embed as se
import hybrid_retriever as hr

OLLAMA_HOST         = os.getenv("OLLAMA_HOST",         "http://localhost:11435")
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "gemini-3-flash-preview:cloud")

# RAG 최소 유사도: 이 점수 미만의 청크는 "관련 없음"으로 보고 컨텍스트에서 제외한다.
# (무관한 질문에 엉뚱한 KB 내용이 주입되는 것을 방지)
RAG_MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.45"))


def _ollama_vision(image_b64: str, prompt: str) -> str:
    """Ollama 비전 모델로 슬라이드 이미지 설명 생성"""
    url  = f"{OLLAMA_HOST}/api/chat"
    body = json.dumps({
        "model":    OLLAMA_VISION_MODEL,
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


def _extract_images_from_slide(slide) -> list:
    """슬라이드에서 이미지 블롭을 base64 리스트로 직접 추출 (LibreOffice 불필요)."""
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    def _collect(shapes, result):
        for shape in shapes:
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    result.append(base64.b64encode(shape.image.blob).decode("utf-8"))
                except Exception:
                    pass
            elif shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                try:
                    _collect(shape.shapes, result)
                except Exception:
                    pass

    images = []
    _collect(slide.shapes, images)
    return images


def _has_visual(slide) -> bool:
    """슬라이드에 이미지가 있으면 True"""
    try:
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        for shape in slide.shapes:
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                return True
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                try:
                    for child in shape.shapes:
                        if child.shape_type == MSO_SHAPE_TYPE.PICTURE:
                            return True
                except Exception:
                    pass
    except Exception:
        pass
    return False


# 상주 서버(kb_server.py)에서 재사용하기 위한 결과 보관/출력 토글
_last_result = None
PRINT_OUTPUT = True


def out(obj):
    global _last_result
    _last_result = obj
    if PRINT_OUTPUT:
        print(json.dumps(obj, ensure_ascii=False))


# ─── 추가 형식 추출기 (smart_embed.py 미지원분을 래퍼에서 보강) ───────────────

def _read_pdf(path):
    """PDF 본문 텍스트 추출 (pdfplumber 우선, 실패 시 pypdf 폴백)."""
    text_parts = []
    try:
        import pdfplumber
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                t = page.extract_text() or ""
                if t.strip():
                    text_parts.append(t)
    except Exception:
        text_parts = []

    # pdfplumber 가 비었으면 pypdf 로 재시도
    if not any(p.strip() for p in text_parts):
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            text_parts = []
            for page in reader.pages:
                t = page.extract_text() or ""
                if t.strip():
                    text_parts.append(t)
        except Exception:
            pass

    return "\n\n".join(text_parts).strip()


def _read_xlsx(path):
    """
    XLSX → '=== 시트명 ===' 헤더 형식 텍스트로 변환.
    이 형식이면 smart_embed.smart_chunk 가 시트/단계 단위로 잘게 청킹합니다.
    """
    import openpyxl
    wb = openpyxl.load_workbook(str(path), data_only=True)
    sections = []
    for sn in wb.sheetnames:
        ws = wb[sn]
        headers = [str(c.value or "").strip() for c in next(ws.iter_rows(max_row=1), [])]
        rows = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            if all(v is None or str(v).strip() == "" for v in row):
                continue
            cells = [str(v or "").strip() for v in row]
            if any(h for h in headers):
                parts = [f"{h}: {v}" for h, v in zip(headers, cells) if h or v]
                rows.append("  ".join(parts))
            else:
                rows.append("  ".join(c for c in cells if c))
        if rows:
            sections.append(f"=== {sn} ===\n" + "\n".join(rows))
    return "\n\n".join(sections).strip()


def _read_docx(path):
    """DOCX 본문 추출 (문단 + 표 셀)."""
    import docx
    doc = docx.Document(str(path))
    parts = []
    for para in doc.paragraphs:
        t = (para.text or "").strip()
        if t:
            parts.append(t)
    # 표 내용
    for table in doc.tables:
        for row in table.rows:
            cells = [(c.text or "").strip() for c in row.cells]
            line = "  ".join(c for c in cells if c)
            if line:
                parts.append(line)
    return "\n\n".join(parts).strip()


def _extract_shape_lines(shape, lines):
    """shape(및 GroupShape 하위)에서 텍스트를 재귀 추출."""
    if shape.shape_type == 6:  # GROUP
        try:
            for child in shape.shapes:
                _extract_shape_lines(child, lines)
        except Exception:
            pass
        return
    if shape.has_text_frame:
        for para in shape.text_frame.paragraphs:
            t = (para.text or "").strip()
            if t:
                lines.append(t)
    if shape.has_table:
        for row in shape.table.rows:
            cells = [(c.text_frame.text if c.text_frame else "").strip() for c in row.cells]
            line = "  ".join(c for c in cells if c)
            if line:
                lines.append(line)
    if shape.has_chart and shape.chart.has_title:
        t = shape.chart.chart_title.text_frame.text.strip()
        if t:
            lines.append(f"[차트: {t}]")


def _read_pptx(path, use_vision=True):
    """PPTX 슬라이드별 텍스트 추출. 이미지/차트 슬라이드는 비전 모델로 보완.
    '=== 슬라이드 N ===' 헤더로 섹션화."""
    from pptx import Presentation

    prs = Presentation(str(path))
    sections = []
    for i, slide in enumerate(prs.slides, 1):
        lines = []
        for shape in slide.shapes:
            _extract_shape_lines(shape, lines)

        # 발표자 노트
        try:
            if slide.has_notes_slide:
                note = (slide.notes_slide.notes_text_frame.text or "").strip()
                if note:
                    lines.append("[노트] " + note)
        except Exception:
            pass

        # 이미지가 있으면 블롭을 직접 추출해 비전 모델로 텍스트 인식
        if use_vision and _has_visual(slide):
            imgs = _extract_images_from_slide(slide)
            for img_b64 in imgs:
                desc = _ollama_vision(
                    img_b64,
                    "이 이미지에 보이는 텍스트를 빠짐없이 그대로 추출해주세요. "
                    "해석, 설명, 추론은 하지 마세요. "
                    "보이는 글자만 마크다운 형식으로 출력하세요.",
                )
                if desc and not desc.startswith("[비전 오류"):
                    lines.append(desc)

        if lines:
            sections.append(f"=== 슬라이드 {i} ===\n" + "\n".join(lines))

    return "\n\n".join(sections).strip()


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff", ".tif"}


def _read_image(path) -> str:
    """이미지 파일에서 비전 모델로 텍스트 추출."""
    with open(str(path), "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return _ollama_vision(
        b64,
        "이 이미지에 보이는 텍스트를 빠짐없이 그대로 추출해주세요. "
        "해석, 설명, 추론은 하지 마세요. "
        "보이는 글자만 마크다운 형식으로 출력하세요.",
    )


def _read_hwp(path):
    """HWP5 파일 텍스트 추출.
    ① pyhwp(hwp5) BodyText 파싱
    ② LibreOffice headless 변환
    ③ OLE PrvText (미리보기) 폴백 — 내용이 잘릴 수 있으나 핵심 텍스트 포함
    """
    import tempfile, zlib, re as _re

    # ① pyhwp subprocess
    try:
        r = subprocess.run(
            [sys.executable, "-m", "hwp5.hwp5txt", str(path)],
            capture_output=True, timeout=30
        )
        if r.returncode == 0 and len(r.stdout) > 100:
            return r.stdout.decode("utf-8", errors="replace")
    except Exception:
        pass

    # ② LibreOffice
    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            r = subprocess.run(
                ["libreoffice", "--headless", "--convert-to", "txt:Text",
                 "--outdir", tmpdir, str(path)],
                capture_output=True, text=True, timeout=60
            )
            txt_files = list(Path(tmpdir).glob("*.txt"))
            if txt_files:
                for enc in ("utf-8", "utf-8-sig", "cp949", "euc-kr", "latin-1"):
                    try:
                        t = txt_files[0].read_text(encoding=enc)
                        if len(t) > 50:
                            return t
                    except UnicodeDecodeError:
                        continue
        except Exception:
            pass

    # ③ OLE PrvText 폴백 (HWP5 한정)
    try:
        import olefile
        ole = olefile.OleFileIO(str(path))
        if ole.exists("PrvText"):
            raw = ole.openstream("PrvText").read()
            text = raw.decode("utf-16-le", errors="replace").strip()
            if len(text) > 50:
                return text
        # BodyText/Section0 zlib 압축 해제 후 UTF-16LE 텍스트 블록 추출
        if ole.exists(["BodyText", "Section0"]):
            data = zlib.decompress(ole.openstream(["BodyText", "Section0"]).read(), -15)
            parts = []
            i = 0
            while i < len(data) - 1:
                # 태그 레코드 헤더 파싱 (HWP5 바이너리)
                header = int.from_bytes(data[i:i+4], "little")
                tag_id = header & 0x3FF
                level  = (header >> 10) & 0x3FF
                size   = (header >> 20) & 0xFFF
                if size == 0xFFF:
                    size = int.from_bytes(data[i+4:i+8], "little")
                    i += 8
                else:
                    i += 4
                # HWPTAG_PARA_TEXT = 66
                if tag_id == 66 and size > 0 and i + size <= len(data):
                    chunk = data[i:i+size]
                    j = 0
                    while j + 1 < len(chunk):
                        ch = int.from_bytes(chunk[j:j+2], "little")
                        if ch == 0:
                            parts.append("\n")
                        elif 0x20 <= ch <= 0xD7FF or 0xE000 <= ch <= 0xFFFD:
                            parts.append(chr(ch))
                        j += 2
                i += size
            text = "".join(parts).strip()
            if len(text) > 50:
                return text
    except Exception:
        pass

    return "[HWP 텍스트 추출 실패]"


def _extract_text(path):
    """smart_embed 가 제대로 못 읽는 형식을 텍스트로 변환. 그 외 None."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _read_pdf(path)
    if ext in (".xlsx", ".xls"):
        return _read_xlsx(path)
    if ext == ".docx":
        return _read_docx(path)
    if ext == ".pptx":
        return _read_pptx(path)
    if ext in (".hwp", ".hwpx"):
        return _read_hwp(path)
    if ext in IMAGE_EXTS:
        return _read_image(path)
    return None


def cmd_list():
    hr.ensure_schema()
    out({"ok": True, "collections": [
        {"name": c["name"], "desc": c["desc"], "date": "",
         "chunks": c["chunks"], "files": c["files"]}
        for c in hr.list_collections()
        if not c["name"].startswith("_schema_init_")
    ]})


def cmd_create(name, desc=""):
    hr.create_collection(name, desc)
    out({"ok": True, "name": name})


def cmd_delete_kb(name):
    n = hr.delete_collection(name)
    out({"ok": True, "deleted_chunks": n})


def cmd_files(name):
    hr.ensure_schema()
    out({"ok": True, "files": hr.list_files(name)})


def cmd_add(name, filepath):
    p = Path(filepath)
    if not p.is_file():
        out({"ok": False, "error": "파일 없음: " + filepath})
        return
    hr.ensure_schema()

    # ① 텍스트 추출 + 스마트 청킹 (smart_embed 재사용)
    #    PDF/XLSX/DOCX/PPTX/이미지 는 래퍼에서 텍스트로 변환 후 smart_chunk,
    #    그 외(txt/md/csv)는 smart_embed.process_file 그대로 사용.
    extracted = _extract_text(p)
    if extracted is not None:
        if not extracted.strip():
            ext = p.suffix.lower()
            msg = ("PDF에서 텍스트를 추출하지 못했습니다 (스캔 이미지 PDF일 수 있음)."
                   if ext == ".pdf" else "파일에서 추출할 내용이 없습니다.")
            out({"ok": False, "error": msg})
            return
        chunks = se.smart_chunk(extracted)
    else:
        chunks = se.process_file(str(p), verbose=False)

    if not chunks:
        out({"ok": False, "error": "청크 없음 (빈 파일이거나 지원하지 않는 형식)"})
        return

    # ② LangChain Document 로 변환하여 PGVector(langchain_pg_embedding)에 적재
    #    임베딩은 hybrid_retriever 내부에서 KURE-v1(상주)로 수행됨
    n = hr.add_file_chunks(name, str(p), chunks)
    out({"ok": True, "file": p.name, "chunks": n})


def cmd_search(names, query, top_k=None, raw=False):
    """하이브리드 검색(BM25+Dense → RRF → CrossEncoder 리랭크 → 조항 재조립).

    raw=True  (모델 주입용): 리랭커 점수 임계값 미적용 → 항상 top_k 컨텍스트 제공
    raw=False (표시용)     : 임계값 미만(무관) 제외
    """
    hr.ensure_schema()
    k = int(top_k) if top_k else hr.RERANK_TOP_K
    docs = hr.hybrid_search(
        names, query, top_k=k,
        min_score=(None if raw else hr.RERANK_MIN_SCORE),
    )

    seen = []
    for d in docs:
        src  = d.metadata.get("source", "")
        chap = d.metadata.get("chapter", "")
        art  = d.metadata.get("article", "")
        kb   = d.metadata.get("collection_name", "") or d.metadata.get("kb", "")
        header = (("[" + chap + "] ") if chap else "") + (art or "")
        seen.append({
            "source":  src,
            "kb":      kb,
            "header":  header.strip(),
            "score":   round(float(d.metadata.get("relevance_score") or 0), 4),
            "content": d.page_content,
        })

    context = "\n\n".join(
        ("[" + c["source"] + "] " + (c["header"] + " " if c["header"] else "")
         + "\n" + c["content"])
        for c in seen
    )
    sources = list(dict.fromkeys(c["source"] for c in seen if c.get("source")))
    # sources_meta: [{file, kb}] — 파일 다운로드 URL 생성용
    seen_keys = set()
    sources_meta = []
    for c in seen:
        src = c.get("source", "")
        kb  = c.get("kb", "")
        key = (src, kb)
        if src and key not in seen_keys:
            seen_keys.add(key)
            sources_meta.append({"file": src, "kb": kb})
    out({"ok": True, "context": context, "hits": len(seen), "sources": sources,
         "sources_meta": sources_meta})


def cmd_delete_file(name, source):
    n = hr.delete_file(name, source)
    out({"ok": True, "deleted_chunks": n})


def cmd_info():
    hr.ensure_schema()
    conn = se.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM langchain_pg_embedding")
            total_chunks = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM langchain_pg_collection "
                        "WHERE name NOT LIKE '\\_schema\\_init\\_%%'")
            total_kbs = cur.fetchone()[0]
    finally:
        conn.close()
    out({"ok": True,
         "model": se.MODEL_NAME,
         "dim": se.MODEL_DIM,
         "reranker": hr.RERANKER_MODEL,
         "totalChunks": total_chunks,
         "totalKbs": total_kbs})


def cmd_index():
    """embedding 컬럼에 HNSW(cosine) 인덱스 생성 (데이터 적재 후 1회 권장)."""
    out(hr.ensure_hnsw_index())


def cmd_reindex(kb_name=None):
    """지정 KB(또는 전체)를 upload 디렉토리의 원본으로 재색인."""
    hr.ensure_schema()
    cols = [c["name"] for c in hr.list_collections()
            if not c["name"].startswith("_schema_init_")]
    if kb_name:
        cols = [c for c in cols if c == kb_name]
    if not cols:
        out({"ok": False, "error": "재색인할 KB 없음"})
        return

    upload_dir = Path("/home/cngone1/embed2/tomcat/webapps/chat/WEB-INF/data/upload")
    results = []
    for kb in cols:
        sources = [f["name"] for f in hr.list_files(kb)]
        reindexed, skipped = 0, []
        for src in sources:
            cand = upload_dir / src
            if not cand.is_file():
                skipped.append(src)
                continue
            extracted = _extract_text(cand)
            if extracted is not None:
                chunks = se.smart_chunk(extracted) if extracted.strip() else []
            else:
                chunks = se.process_file(str(cand), verbose=False)
            if not chunks:
                skipped.append(src)
                continue
            hr.add_file_chunks(kb, str(cand), chunks)
            reindexed += 1
        results.append({"kb": kb, "reindexed": reindexed, "skipped": skipped})

    out({"ok": True, "results": results})


def dispatch(args):
    """명령 인자 리스트를 처리하고 결과 dict 를 반환한다.
    CLI(main) 와 상주 서버(kb_server.py) 가 공유한다."""
    global _last_result
    _last_result = None
    if not args:
        out({"ok": False, "error": "no command"})
        return _last_result
    cmd = args[0]
    try:
        if cmd == "list":
            cmd_list()
        elif cmd == "create":
            cmd_create(args[1], args[2] if len(args) > 2 else "")
        elif cmd == "delete-kb":
            cmd_delete_kb(args[1])
        elif cmd == "files":
            cmd_files(args[1])
        elif cmd == "add":
            cmd_add(args[1], args[2])
        elif cmd == "delete-file":
            cmd_delete_file(args[1], args[2])
        elif cmd == "search":
            raw_flag = (len(args) > 4 and args[4].strip() == "1")
            cmd_search(args[1], args[2], int(args[3]) if len(args) > 3 else 10, raw=raw_flag)
        elif cmd == "reindex":
            # 선택적으로 kb 이름 지정 가능
            kb_name = args[1] if len(args) > 1 else None
            cmd_reindex(kb_name)
        elif cmd == "info":
            cmd_info()
        else:
            out({"ok": False, "error": "unknown command: " + cmd})
    except Exception as e:
        out({"ok": False, "error": str(e)})
    return _last_result


def main():
    dispatch(sys.argv[1:])


if __name__ == "__main__":
    main()
