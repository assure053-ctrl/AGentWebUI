"""
파일 -> 텍스트 추출 -> 임베딩 -> pgvector 저장
collection_name = knowledge.id  (Open WebUI 지식기반 검색 방식과 동일)

파서:
  txt          - 직접 읽기
  xlsx/xls     - pandas 행별 분리 (Open WebUI 동일 방식, 한국어 컬럼명 보존)
  pptx         - unstructured (슬라이드 단위)
  pdf          - unstructured (페이지 단위)
"""

import os, json, uuid, time, subprocess
from pathlib import Path
from abc import ABC, abstractmethod

import numpy as np
import pandas as pd
import psycopg2
from sentence_transformers import SentenceTransformer

DB_CONFIG = {
    "host": "localhost", "port": 5433,
    "dbname": "vector_1", "user": os.getenv("DB_USER", "myuser"),
    "password": os.getenv("DB_PASS", "changeme"),
}
USER_ID    = "dade1e8d-03f8-4c36-9cca-8d55d2c65de5"
CONTAINER  = "open-webui-gpu2"
UPLOAD_DIR = "/app/backend/data/uploads"
CHUNK_SIZE, CHUNK_OVERLAP, TARGET_DIM = 1000, 100, 1536
CONTENT_TYPES = {
    ".txt":  "text/plain",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls":  "application/vnd.ms-excel",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".pdf":  "application/pdf",
}

model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")


def pad_embedding(vec):
    padded = np.zeros(TARGET_DIM, dtype=np.float32)
    padded[:len(vec)] = vec
    return padded


def split_text(text):
    """긴 텍스트를 겹침 있는 청크로 분할"""
    chunks, start = [], 0
    while start < len(text):
        chunks.append(text[start:start + CHUNK_SIZE])
        start += CHUNK_SIZE - CHUNK_OVERLAP
    return [c for c in chunks if c.strip()]


# ── 파서 ──────────────────────────────────────────────────────────────
class BaseParser(ABC):
    @abstractmethod
    def extract(self, fp) -> list[dict]: pass


class TxtParser(BaseParser):
    def extract(self, fp):
        text = Path(fp).read_text(encoding="utf-8")
        return [{"content": c, "metadata": {"type": "txt", "chunk": i}}
                for i, c in enumerate(split_text(text))]


class ExcelParser(BaseParser):
    """pandas 행별 분리 + ffill로 병합 셀(섹션 제목) 하위 행에 전파"""
    def extract(self, fp):
        chunks = []
        xl = pd.ExcelFile(fp)
        for sheet in xl.sheet_names:
            df = xl.parse(sheet)
            # 병합 셀로 인해 NaN이 된 칸을 위 행 값으로 채움
            df = df.ffill(axis=0).fillna("")
            for i, row in df.iterrows():
                content = " | ".join(
                    f"{col}: {val}"
                    for col, val in row.items()
                    if str(val).strip()
                )
                if content.strip():
                    chunks.append({
                        "content": content,
                        "metadata": {"type": "xlsx", "sheet": sheet, "row": int(i)},
                    })
        return chunks


class UnstructuredPptxParser(BaseParser):
    """unstructured 기반: 슬라이드 단위"""
    def extract(self, fp):
        from unstructured.partition.pptx import partition_pptx
        elements = partition_pptx(fp)
        chunks = []
        for el in elements:
            text = str(el).strip()
            if not text:
                continue
            page = getattr(el.metadata, "page_number", None)
            for i, sub in enumerate(split_text(text)):
                chunks.append({
                    "content": sub,
                    "metadata": {"type": "pptx", "slide": page, "chunk": i},
                })
        return chunks


class UnstructuredPdfParser(BaseParser):
    """unstructured 기반: 페이지 단위"""
    def extract(self, fp):
        from unstructured.partition.pdf import partition_pdf
        elements = partition_pdf(fp)
        chunks = []
        for el in elements:
            text = str(el).strip()
            if not text:
                continue
            page = getattr(el.metadata, "page_number", None)
            for i, sub in enumerate(split_text(text)):
                chunks.append({
                    "content": sub,
                    "metadata": {"type": "pdf", "page": page, "chunk": i},
                })
        return chunks


PARSERS = {
    ".txt":  TxtParser(),
    ".xlsx": ExcelParser(),
    ".xls":  ExcelParser(),
    ".pptx": UnstructuredPptxParser(),
    ".pdf":  UnstructuredPdfParser(),
}


# ── DB 헬퍼 ──────────────────────────────────────────────────────────
def now_ms(): return int(time.time() * 1000)


def upsert_knowledge(cur, name):
    cur.execute("SELECT id FROM knowledge WHERE name = %s AND user_id = %s", (name, USER_ID))
    row = cur.fetchone()
    if row: return row[0]
    kid = str(uuid.uuid4())
    cur.execute(
        "INSERT INTO knowledge (id, user_id, name, description, created_at, updated_at) VALUES (%s,%s,%s,%s,%s,%s)",
        (kid, USER_ID, name, name, now_ms(), now_ms()))
    return kid


def insert_file(cur, path, knowledge_id):
    cur.execute("SELECT id FROM file WHERE user_id = %s AND filename = %s", (USER_ID, path.name))
    row = cur.fetchone()
    if row: return row[0]
    fid  = str(uuid.uuid4())
    meta = {
        "name":            path.name,
        "content_type":    CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream"),
        "size":            path.stat().st_size,
        "data":            {"knowledge_id": knowledge_id},
        "collection_name": knowledge_id,
    }
    cur.execute(
        "INSERT INTO file (id, user_id, filename, meta, created_at, updated_at, path) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (fid, USER_ID, path.name, json.dumps(meta), now_ms(), now_ms(),
         f"{UPLOAD_DIR}/{fid}_{path.name}"))
    return fid


def link_knowledge_file(cur, knowledge_id, file_id):
    cur.execute(
        "INSERT INTO knowledge_file (id, user_id, knowledge_id, file_id, created_at, updated_at) "
        "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
        (str(uuid.uuid4()), USER_ID, knowledge_id, file_id, now_ms(), now_ms()))


def copy_to_container(path, file_id):
    dest = f"{CONTAINER}:{UPLOAD_DIR}/{file_id}_{path.name}"
    r = subprocess.run(["docker", "cp", str(path), dest], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  [경고] 컨테이너 복사 실패: {r.stderr.strip()}")
    else:
        print(f"  -> 컨테이너 업로드 완료")


# ── 메인 처리 ─────────────────────────────────────────────────────────
def process_file(file_path, collection_name):
    path   = Path(file_path).resolve()
    parser = PARSERS.get(path.suffix.lower())
    if not parser:
        raise ValueError(f"지원하지 않는 형식: {path.suffix}")

    print(f"\n[파싱] {path.name}")
    chunks = parser.extract(str(path))
    if not chunks:
        print("  -> 추출 텍스트 없음, 건너뜀"); return

    print(f"  -> {len(chunks)}개 청크, 임베딩 생성 중...")
    embeddings = model.encode([c["content"] for c in chunks], batch_size=32, show_progress_bar=True)

    conn = psycopg2.connect(**DB_CONFIG)
    cur  = conn.cursor()
    try:
        knowledge_id = upsert_knowledge(cur, collection_name)
        file_id      = insert_file(cur, path, knowledge_id)

        # 해당 파일의 기존 청크 삭제 후 재삽입
        cur.execute(
            "DELETE FROM document_chunk WHERE collection_name = %s AND vmetadata->>'file_id' = %s",
            (knowledge_id, file_id))
        link_knowledge_file(cur, knowledge_id, file_id)

        for chunk, emb in zip(chunks, embeddings):
            meta = {
                **chunk["metadata"],
                "source":           path.name,
                "name":             path.name,
                "file_id":          file_id,
                "embedding_config": "{'engine': '', 'model': 'sentence-transformers/all-MiniLM-L6-v2'}",
            }
            cur.execute(
                "INSERT INTO document_chunk (id, vector, collection_name, text, vmetadata) VALUES (%s,%s::vector,%s,%s,%s)",
                (str(uuid.uuid4()), pad_embedding(emb).tolist(), knowledge_id,
                 chunk["content"], json.dumps(meta)))

        conn.commit()
        print(f"  -> 저장 완료: {len(chunks)}개 청크")
        print(f"     지식기반 : [{collection_name}]  (id={knowledge_id})")
        copy_to_container(path, file_id)
    except Exception as e:
        conn.rollback(); print(f"  -> 오류: {e}"); raise
    finally:
        cur.close(); conn.close()


def process_directory(dir_path, collection_name):
    files = [p for p in Path(dir_path).iterdir() if p.suffix.lower() in PARSERS]
    print(f"총 {len(files)}개 파일 처리 시작")
    for f in files:
        try: process_file(str(f), collection_name)
        except Exception as e: print(f"  [건너뜀] {f.name}: {e}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3:
        target, collection = sys.argv[1], sys.argv[2]
        if Path(target).is_dir(): process_directory(target, collection)
        else: process_file(target, collection)
    else:
        print("사용법:")
        print("  단일 파일 : python embed.py ./파일.txt  지식기반명")
        print("  디렉토리  : python embed.py ./docs/     지식기반명")
