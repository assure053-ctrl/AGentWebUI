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
import base64
import subprocess
import tempfile
import glob as _glob
import urllib.request
from pathlib import Path

import smart_embed as se

OLLAMA_HOST         = os.getenv("OLLAMA_HOST",         "http://localhost:11435")
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "gemini-3-flash-preview:cloud")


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


def _render_slide_to_b64(pptx_path: str, slide_index: int):
    """LibreOffice headless로 슬라이드를 PNG 변환 후 base64 반환. 실패 시 None."""
    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            subprocess.run(
                ["libreoffice", "--headless", "--convert-to", "png",
                 "--outdir", tmpdir, pptx_path],
                capture_output=True, timeout=60, check=False
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
        stem = Path(pptx_path).stem
        candidates = sorted(_glob.glob(f"{tmpdir}/{stem}*.png"))
        if not candidates:
            return None
        target = candidates[0] if len(candidates) == 1 else candidates[min(slide_index, len(candidates)-1)]
        with open(target, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")


def _has_visual(slide) -> bool:
    """슬라이드에 이미지 또는 차트가 있으면 True"""
    try:
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        for shape in slide.shapes:
            if shape.shape_type in (MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.CHART, MSO_SHAPE_TYPE.GROUP):
                return True
    except Exception:
        pass
    return False


def out(obj):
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

        # 이미지/차트가 있으면 비전 모델로 설명 추가
        if use_vision and _has_visual(slide):
            b64 = _render_slide_to_b64(str(path), i - 1)
            if b64:
                desc = _ollama_vision(
                    b64,
                    "이 프레젠테이션 슬라이드의 내용을 한국어로 상세히 설명해주세요. "
                    "차트·그래프는 수치와 추세를, 이미지는 내용을 설명해주세요.",
                )
                if desc and not desc.startswith("[비전 오류"):
                    lines.append(f"[시각 자료]\n{desc}")

        if lines:
            sections.append(f"=== 슬라이드 {i} ===\n" + "\n".join(lines))

    return "\n\n".join(sections).strip()


def _extract_text(path):
    """smart_embed 가 제대로 못 읽는 형식(PDF/XLSX/DOCX/PPTX)을 텍스트로 변환. 그 외 None."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _read_pdf(path)
    if ext in (".xlsx", ".xls"):
        return _read_xlsx(path)
    if ext == ".docx":
        return _read_docx(path)
    if ext == ".pptx":
        return _read_pptx(path)
    return None


def _ensure_tables(conn):
    if not se.get_table_schema(conn, se.SMART_EMBED_TABLE):
        se.create_smart_embed_table(conn, dim=se.MODEL_DIM)
    if not se.get_table_schema(conn, se.SMART_EMBED_COLLECTIONS):
        with conn.cursor() as cur:
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS {se.SMART_EMBED_COLLECTIONS} (
                    name        TEXT PRIMARY KEY,
                    description TEXT,
                    created_at  TIMESTAMPTZ DEFAULT now()
                );
            """)
            conn.commit()


def cmd_list():
    conn = se.get_conn()
    _ensure_tables(conn)
    with conn.cursor() as cur:
        cur.execute(f"""
            SELECT c.name, c.description, c.created_at,
                   COUNT(s.id) AS chunks,
                   COUNT(DISTINCT s.vmetadata->>'source') AS files
            FROM {se.SMART_EMBED_COLLECTIONS} c
            LEFT JOIN {se.SMART_EMBED_TABLE} s ON s.collection_name = c.name
            GROUP BY c.name, c.description, c.created_at
            ORDER BY c.created_at;
        """)
        rows = cur.fetchall()
    conn.close()
    out({"ok": True, "collections": [
        {"name": r[0], "desc": r[1] or "",
         "date": r[2].strftime("%Y-%m-%d") if r[2] else "",
         "chunks": r[3], "files": r[4]}
        for r in rows
    ]})


def cmd_create(name, desc=""):
    conn = se.get_conn()
    _ensure_tables(conn)
    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO {se.SMART_EMBED_COLLECTIONS} (name, description) VALUES (%s, %s)"
            f" ON CONFLICT (name) DO UPDATE SET description = EXCLUDED.description",
            (name, desc)
        )
        conn.commit()
    conn.close()
    out({"ok": True, "name": name})


def cmd_delete_kb(name):
    conn = se.get_conn()
    _ensure_tables(conn)
    with conn.cursor() as cur:
        cur.execute(f"DELETE FROM {se.SMART_EMBED_TABLE} WHERE collection_name = %s", (name,))
        chunks = cur.rowcount
        cur.execute(f"DELETE FROM {se.SMART_EMBED_COLLECTIONS} WHERE name = %s", (name,))
        conn.commit()
    conn.close()
    out({"ok": True, "deleted_chunks": chunks})


def cmd_files(name):
    conn = se.get_conn()
    _ensure_tables(conn)
    with conn.cursor() as cur:
        cur.execute(f"""
            SELECT vmetadata->>'source' AS src,
                   COUNT(*) AS chunks,
                   SUM(LENGTH(text)) AS chars
            FROM {se.SMART_EMBED_TABLE}
            WHERE collection_name = %s AND vmetadata->>'source' IS NOT NULL
            GROUP BY vmetadata->>'source'
            ORDER BY src;
        """, (name,))
        rows = cur.fetchall()
    conn.close()
    out({"ok": True, "files": [
        {"name": r[0], "chunks": r[1], "chars": r[2] or 0} for r in rows
    ]})


def cmd_add(name, filepath):
    p = Path(filepath)
    if not p.is_file():
        out({"ok": False, "error": "파일 없음: " + filepath})
        return

    conn = se.get_conn()
    _ensure_tables(conn)
    # 컬렉션이 없으면 자동 생성
    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO {se.SMART_EMBED_COLLECTIONS} (name, description) VALUES (%s, '')"
            f" ON CONFLICT (name) DO NOTHING", (name,))
        conn.commit()

    table = se.get_target_table(conn)
    schema = se.get_table_schema(conn, table)
    vec_dim = se.get_vector_dim(conn, table,
                                next(c["col"] for c in schema if c["udt"] == "vector"))

    # ① 텍스트 추출 + 스마트 청킹
    #    PDF/XLSX 는 래퍼에서 텍스트로 변환 후 smart_chunk 재사용,
    #    그 외(txt/md/csv)는 smart_embed.process_file 그대로 사용.
    extracted = _extract_text(p)
    if extracted is not None:
        if not extracted.strip():
            conn.close()
            ext = p.suffix.lower()
            msg = ("PDF에서 텍스트를 추출하지 못했습니다 (스캔 이미지 PDF일 수 있음)."
                   if ext == ".pdf" else "파일에서 추출할 내용이 없습니다.")
            out({"ok": False, "error": msg})
            return
        chunks = se.smart_chunk(extracted)
    else:
        chunks = se.process_file(str(p), verbose=False)

    if not chunks:
        conn.close()
        out({"ok": False, "error": "청크 없음 (빈 파일이거나 지원하지 않는 형식)"})
        return

    # ② 임베딩 (KURE-v1)
    texts = [se.chunk_to_embed_text(c) for c in chunks]
    embeddings = se.embed_texts(texts)

    # ③ 삽입 (collection_name = KB 이름, 동일 파일은 교체)
    se.insert_chunks_to_table(conn, table, schema, vec_dim,
                              str(p), chunks, embeddings, name)
    conn.close()
    out({"ok": True, "file": p.name, "chunks": len(chunks)})


def cmd_search(names, query, top_k=5):
    """여러 컬렉션에서 질의와 유사한 청크를 벡터 검색하여 컨텍스트 텍스트로 반환."""
    conn = se.get_conn()
    _ensure_tables(conn)
    table = se.get_target_table(conn)
    schema = se.get_table_schema(conn, table)
    vec_dim = se.get_vector_dim(conn, table,
                               next(c["col"] for c in schema if c["udt"] == "vector"))
    seen = []
    for nm in [n.strip() for n in names.split(",") if n.strip()]:
        results = se.search_in_table(conn, table, schema, vec_dim,
                                     query, top_k, None, nm)
        for r in results:
            header = ""
            if r.get("chapter"):
                header += "[" + r["chapter"] + "] "
            if r.get("article"):
                header += r["article"]
            seen.append({
                "source": r.get("source", ""),
                "header": header.strip(),
                "score": round(r.get("score", 0), 4),
                "content": r.get("content", ""),
            })
    conn.close()
    # 점수순 정렬 후 상위 top_k
    seen.sort(key=lambda x: x["score"], reverse=True)
    seen = seen[:top_k]
    context = "\n\n".join(
        ("[출처 " + str(i + 1) + "] " + (c["header"] + " " if c["header"] else "")
         + "(" + c["source"] + ")\n" + c["content"])
        for i, c in enumerate(seen)
    )
    out({"ok": True, "context": context, "hits": len(seen)})


def cmd_delete_file(name, source):
    conn = se.get_conn()
    _ensure_tables(conn)
    with conn.cursor() as cur:
        cur.execute(
            f"DELETE FROM {se.SMART_EMBED_TABLE} "
            f"WHERE collection_name = %s AND vmetadata->>'source' = %s",
            (name, source))
        deleted = cur.rowcount
        conn.commit()
    conn.close()
    out({"ok": True, "deleted_chunks": deleted})


def cmd_info():
    """현재 임베딩 모델 정보 + KB 통계 반환."""
    conn = se.get_conn()
    _ensure_tables(conn)
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM {se.SMART_EMBED_TABLE}")
        total_chunks = cur.fetchone()[0]
        cur.execute(f"SELECT COUNT(*) FROM {se.SMART_EMBED_COLLECTIONS}")
        total_kbs = cur.fetchone()[0]
    conn.close()
    out({"ok": True,
         "model": se.MODEL_NAME,
         "dim": se.MODEL_DIM,
         "totalChunks": total_chunks,
         "totalKbs": total_kbs})


def cmd_reindex(kb_name=None):
    """
    지정한 KB(또는 전체 KB)를 재색인합니다.
    기존 청크를 삭제하고, 원본 파일을 다시 임베딩합니다.
    단, 원본 파일이 남아 있어야 하므로 upload 디렉토리를 확인합니다.
    원본이 없으면 skip합니다.
    """
    conn = se.get_conn()
    _ensure_tables(conn)
    table = se.get_target_table(conn)
    schema = se.get_table_schema(conn, table)
    vec_dim = se.get_vector_dim(conn, table,
                                next(c["col"] for c in schema if c["udt"] == "vector"))

    # 재색인할 KB 목록 수집
    with conn.cursor() as cur:
        if kb_name:
            cur.execute(f"SELECT name FROM {se.SMART_EMBED_COLLECTIONS} WHERE name = %s", (kb_name,))
        else:
            cur.execute(f"SELECT name FROM {se.SMART_EMBED_COLLECTIONS} ORDER BY name")
        kbs = [r[0] for r in cur.fetchall()]
    conn.close()

    if not kbs:
        out({"ok": False, "error": "재색인할 KB 없음"})
        return

    results = []
    for kb in kbs:
        # 해당 KB의 파일 목록 (메타데이터에서)
        conn2 = se.get_conn()
        with conn2.cursor() as cur:
            cur.execute(f"""
                SELECT DISTINCT vmetadata->>'source' AS src
                FROM {se.SMART_EMBED_TABLE}
                WHERE collection_name = %s AND vmetadata->>'source' IS NOT NULL
            """, (kb,))
            sources = [r[0] for r in cur.fetchall()]
        conn2.close()

        reindexed = 0
        skipped = []
        for src in sources:
            # 업로드 디렉토리에서 파일 찾기
            upload_dir = Path("/home/cngone1/embed/tomcat/webapps/chat/WEB-INF/data/upload")
            candidate = upload_dir / src
            if not candidate.is_file():
                skipped.append(src)
                continue
            # 청킹 + 임베딩
            extracted = _extract_text(candidate)
            if extracted is not None:
                chunks = se.smart_chunk(extracted) if extracted.strip() else []
            else:
                chunks = se.process_file(str(candidate), verbose=False)
            if not chunks:
                skipped.append(src)
                continue
            texts = [se.chunk_to_embed_text(c) for c in chunks]
            embeddings = se.embed_texts(texts)
            conn3 = se.get_conn()
            se.insert_chunks_to_table(conn3, table, schema, vec_dim,
                                      str(candidate), chunks, embeddings, kb)
            conn3.close()
            reindexed += 1

        results.append({"kb": kb, "reindexed": reindexed, "skipped": skipped})

    out({"ok": True, "results": results})


def main():
    args = sys.argv[1:]
    if not args:
        out({"ok": False, "error": "no command"})
        return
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
            cmd_search(args[1], args[2], int(args[3]) if len(args) > 3 else 5)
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


if __name__ == "__main__":
    main()
