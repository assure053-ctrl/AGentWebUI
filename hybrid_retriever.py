#!/usr/bin/env python3
"""
hybrid_retriever.py — LangChain 하이브리드 검색 파이프라인 (8081 / embed2 전용)
================================================================================
요청 구조:
  · 키워드(BM25, Kiwi 토크나이저) + 벡터(Dense, KURE-v1) 를 병렬 수행
  · EnsembleRetriever 가 RRF(Reciprocal Rank Fusion) 로 자동 융합·정렬
  · CrossEncoderReranker(BAAI/bge-reranker-v2-m3) 로 재정렬
  · 조항(條) 전체 원문 재조립(hybrid_expand) 유지

스키마: LangChain 네이티브 PGVector
  langchain_pg_collection(name, uuid, cmetadata)
  langchain_pg_embedding(id, collection_id, embedding vector, document, cmetadata jsonb)

임베딩 모델은 smart_embed.get_model() 의 상주 인스턴스를 재사용한다(중복 로딩 방지).
"""

import os
import operator
import warnings
from pathlib import Path
from typing import List, Optional, Sequence
from urllib.parse import quote_plus

# langchain-community sunset 경고 소음 제거 (BM25/CrossEncoder 가 community 소속)
warnings.filterwarnings("ignore", message=".*langchain-community.*")

import smart_embed as se
import query_router as qr

from langchain_core.embeddings import Embeddings
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.callbacks import CallbackManagerForRetrieverRun

from langchain_postgres import PGVector
from langchain_postgres.vectorstores import DistanceStrategy

from langchain_community.retrievers import BM25Retriever
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from langchain_classic.retrievers import (
    EnsembleRetriever,
    ContextualCompressionRetriever,
)
from langchain_classic.retrievers.document_compressors import CrossEncoderReranker

from kiwipiepy import Kiwi

# ── 설정 ─────────────────────────────────────────────────────────────────────
_cfg = se.DB_CONFIG
CONN = (
    f"postgresql+psycopg://{quote_plus(_cfg['user'])}:{quote_plus(_cfg['password'])}"
    f"@{_cfg['host']}:{_cfg['port']}/{_cfg['dbname']}"
)

RERANKER_MODEL    = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
RERANK_CANDIDATES = int(os.getenv("RERANK_CANDIDATES", "20"))   # 앙상블이 리랭커에 넘기는 후보 수
RERANK_TOP_K      = int(os.getenv("RERANK_TOP_K", "5"))         # 최종 반환 청크 수
# 리랭커 점수(bge-reranker-v2-m3, sigmoid 정규화 0~1)가 이 값 미만이면 "관련 없음"으로 제외.
# 관련 청크는 ~0.95+, 무관 청크는 ~0.00 으로 갈림 → 0.3 이면 무관 질문 컷.
# (표시용 검색에만 적용. 모델 주입용 raw=True 경로는 min_score=None 으로 미적용)
RERANK_MIN_SCORE  = float(os.getenv("RERANK_MIN_SCORE", "0.3"))
_weights = [float(x) for x in os.getenv("ENSEMBLE_WEIGHTS", "0.5,0.5").split(",")]
ENSEMBLE_WEIGHTS  = _weights if len(_weights) == 2 else [0.5, 0.5]

EMBED_TABLE      = "langchain_pg_embedding"
COLLECTION_TABLE = "langchain_pg_collection"


class ScoringCrossEncoderReranker(CrossEncoderReranker):
    """기본 CrossEncoderReranker 는 점수를 버리므로, relevance_score 를
    각 Document.metadata 에 부착하도록 확장 (무관 질문 임계값 필터에 필요)."""

    def compress_documents(self, documents: Sequence[Document], query: str,
                           callbacks=None) -> Sequence[Document]:
        documents = list(documents)
        if not documents:
            return []
        scores = self.model.score([(query, d.page_content) for d in documents])
        ranked = sorted(zip(documents, scores), key=operator.itemgetter(1), reverse=True)
        result = []
        for doc, score in ranked[: self.top_n]:
            doc.metadata["relevance_score"] = float(score)
            result.append(doc)
        return result


# ── 임베딩 래퍼 (상주 KURE-v1 재사용) ────────────────────────────────────────
class KureEmbeddings(Embeddings):
    """smart_embed 에 이미 로딩된 KURE-v1 모델을 그대로 사용하는 LangChain Embeddings."""

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        vecs = se.embed_texts(list(texts))
        return [v.tolist() for v in vecs]

    def embed_query(self, text: str) -> List[float]:
        return se.embed_texts([text])[0].tolist()


# ── 싱글톤들 ─────────────────────────────────────────────────────────────────
_emb: Optional[KureEmbeddings] = None
_kiwi: Optional[Kiwi] = None
_reranker = None
_stores: dict = {}
_bm25_cache: dict = {}   # key=tuple(sorted(collections)) -> (signature, BM25Retriever)


def get_embeddings() -> KureEmbeddings:
    global _emb
    if _emb is None:
        _emb = KureEmbeddings()
    return _emb


def _get_kiwi() -> Kiwi:
    global _kiwi
    if _kiwi is None:
        _kiwi = Kiwi()
    return _kiwi


def kiwi_tokenize(text: str) -> List[str]:
    """한국어 형태소 토큰화 (BM25 전처리). 단음절·공백 토큰은 제거."""
    if not text:
        return []
    return [t.form for t in _get_kiwi().tokenize(text) if t.form.strip()]


def get_reranker() -> HuggingFaceCrossEncoder:
    global _reranker
    if _reranker is None:
        _reranker = HuggingFaceCrossEncoder(model_name=RERANKER_MODEL)
    return _reranker


def get_store(collection: str) -> PGVector:
    """컬렉션별 PGVector 스토어 (캐시). 없으면 add_documents 시 자동 생성."""
    if collection not in _stores:
        _stores[collection] = PGVector(
            embeddings=get_embeddings(),
            collection_name=collection,
            connection=CONN,
            embedding_length=se.MODEL_DIM,            # vector(1024) 고정 → HNSW 인덱스 가능
            distance_strategy=DistanceStrategy.COSINE,
            use_jsonb=True,
        )
    return _stores[collection]


_schema_ready = False


def ensure_schema():
    """langchain_pg_* 테이블 + vector 확장이 존재하도록 보장 (정크 컬렉션 미생성)."""
    global _schema_ready
    if _schema_ready:
        return
    store = PGVector(
        embeddings=get_embeddings(),
        collection_name="_schema_init_",
        connection=CONN,
        embedding_length=se.MODEL_DIM,
        distance_strategy=DistanceStrategy.COSINE,
        use_jsonb=True,
    )
    store.create_vector_extension()
    store.create_tables_if_not_exists()
    _schema_ready = True


def create_collection(name: str, description: str = ""):
    """빈 컬렉션 생성 + 설명 저장."""
    ensure_schema()
    get_store(name).create_collection()
    conn = _raw()
    try:
        with conn.cursor() as cur:
            # langchain_pg_collection.cmetadata 는 json(not jsonb) 타입이고,
            # PGVector.create_collection() 이 json 'null' 로 채워둔다.
            # jsonb 의 'null' || object 는 배열이 되므로, 좌변이 object 가 아니면 '{}' 로 시작.
            cur.execute(
                f"UPDATE {COLLECTION_TABLE} SET cmetadata = "
                f"(CASE WHEN jsonb_typeof(COALESCE(cmetadata::jsonb, '{{}}'::jsonb)) = 'object' "
                f"      THEN COALESCE(cmetadata::jsonb, '{{}}'::jsonb) "
                f"      ELSE '{{}}'::jsonb END "
                f" || jsonb_build_object('description', %s::text))::json "
                f"WHERE name = %s",
                (description, name))
            conn.commit()
    finally:
        conn.close()


def ensure_hnsw_index():
    """embedding 컬럼에 HNSW(cosine) 인덱스 생성 (데이터 적재 후 1회 권장).
    이미 있으면 건너뜀. 컬럼이 dim 미지정이면 실패할 수 있어 예외는 메시지로 반환."""
    ensure_schema()
    conn = _raw()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                CREATE INDEX IF NOT EXISTS {EMBED_TABLE}_embedding_hnsw_idx
                ON {EMBED_TABLE}
                USING hnsw (embedding vector_cosine_ops)
                WITH (m = 16, ef_construction = 64);
            """)
            conn.commit()
        return {"ok": True}
    except Exception as e:
        conn.rollback()
        return {"ok": False, "error": str(e)}
    finally:
        conn.close()


def warmup():
    """서버 기동 시 무거운 자원(임베딩·리랭커·토크나이저)을 미리 로딩한다."""
    get_embeddings()
    _get_kiwi()
    get_reranker()


# ── 적재 (ingest) ────────────────────────────────────────────────────────────
def add_file_chunks(collection: str, file_path: str, chunks: List[dict]) -> int:
    """청크 리스트를 LangChain Document 로 변환해 컬렉션에 적재.
    동일 파일(source) 의 기존 청크는 먼저 삭제하여 교체(replace) 한다."""
    fname = Path(file_path).name
    try:
        fhash = se._file_hash(file_path)
    except Exception:
        fhash = ""
    docs = []
    for idx, c in enumerate(chunks):
        docs.append(Document(
            page_content=c["content"],
            metadata={
                "source":     fname,
                "file_hash":  fhash,
                "chunk_idx":  idx,
                "chapter":    c.get("chapter", ""),
                "article":    c.get("article", ""),
                "chunk_type": c.get("type", ""),
            },
        ))
    store = get_store(collection)
    delete_file(collection, fname)   # 교체 시맨틱
    store.add_documents(docs)
    _bm25_cache.clear()              # 코퍼스 변경 → BM25 캐시 무효화
    return len(docs)


# ── 원시 SQL 헬퍼 (langchain_pg_* 테이블, psycopg2 재사용) ────────────────────
def _raw():
    return se.get_conn()


def list_collections() -> List[dict]:
    conn = _raw()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT c.name,
                       c.cmetadata->>'description' AS descr,
                       COUNT(e.id) AS chunks,
                       COUNT(DISTINCT e.cmetadata->>'source') AS files
                  FROM {COLLECTION_TABLE} c
             LEFT JOIN {EMBED_TABLE} e ON e.collection_id = c.uuid
              GROUP BY c.name, (c.cmetadata->>'description')
              ORDER BY c.name;
            """)
            rows = cur.fetchall()
    finally:
        conn.close()
    return [{"name": r[0], "desc": r[1] or "", "chunks": r[2], "files": r[3]} for r in rows]


def list_files(collection: str) -> List[dict]:
    conn = _raw()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT e.cmetadata->>'source' AS src,
                       COUNT(*) AS chunks,
                       SUM(LENGTH(e.document)) AS chars
                  FROM {EMBED_TABLE} e
                  JOIN {COLLECTION_TABLE} c ON e.collection_id = c.uuid
                 WHERE c.name = %s AND e.cmetadata->>'source' IS NOT NULL
              GROUP BY e.cmetadata->>'source'
              ORDER BY src;
            """, (collection,))
            rows = cur.fetchall()
    finally:
        conn.close()
    return [{"name": r[0], "chunks": r[1], "chars": r[2] or 0} for r in rows]


def delete_file(collection: str, source: str) -> int:
    conn = _raw()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                DELETE FROM {EMBED_TABLE} e
                 USING {COLLECTION_TABLE} c
                 WHERE e.collection_id = c.uuid
                   AND c.name = %s
                   AND e.cmetadata->>'source' = %s
            """, (collection, source))
            n = cur.rowcount
            conn.commit()
    finally:
        conn.close()
    _bm25_cache.clear()
    return n


def delete_collection(collection: str) -> int:
    """컬렉션(청크 포함) 삭제."""
    conn = _raw()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                DELETE FROM {EMBED_TABLE} e
                 USING {COLLECTION_TABLE} c
                 WHERE e.collection_id = c.uuid AND c.name = %s
            """, (collection,))
            n = cur.rowcount
            cur.execute(f"DELETE FROM {COLLECTION_TABLE} WHERE name = %s", (collection,))
            conn.commit()
    finally:
        conn.close()
    _stores.pop(collection, None)
    _bm25_cache.clear()
    return n


def _corpus_signature(collections: List[str]) -> int:
    """BM25 캐시 무효화 신호: 해당 컬렉션들의 청크 총수.
    (다른 프로세스로 적재되어도 수가 바뀌면 재구축됨)"""
    conn = _raw()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT COUNT(*) FROM {EMBED_TABLE} e
                  JOIN {COLLECTION_TABLE} c ON e.collection_id = c.uuid
                 WHERE c.name = ANY(%s)
            """, (list(collections),))
            return cur.fetchone()[0]
    finally:
        conn.close()


def _load_docs(collections: List[str]) -> List[Document]:
    conn = _raw()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT e.document, e.cmetadata, c.name
                  FROM {EMBED_TABLE} e
                  JOIN {COLLECTION_TABLE} c ON e.collection_id = c.uuid
                 WHERE c.name = ANY(%s)
            """, (list(collections),))
            rows = cur.fetchall()
    finally:
        conn.close()
    docs = []
    for document, meta, coll_name in rows:
        m = dict(meta) if meta else {}
        if "collection_name" not in m:
            m["collection_name"] = coll_name
        docs.append(Document(page_content=document or "", metadata=m))
    return docs


def _fetch_full_article(conn, collections, source, article) -> Optional[str]:
    if not source or not article:
        return None
    with conn.cursor() as cur:
        cur.execute(f"""
            SELECT string_agg(e.document, E'\n'
                       ORDER BY COALESCE((e.cmetadata->>'chunk_idx')::int, 0))
              FROM {EMBED_TABLE} e
              JOIN {COLLECTION_TABLE} c ON e.collection_id = c.uuid
             WHERE c.name = ANY(%s)
               AND e.cmetadata->>'source'  = %s
               AND e.cmetadata->>'article' = %s
        """, (list(collections), source, article))
        row = cur.fetchone()
    return row[0] if row and row[0] else None


def _expand_articles(collections: List[str], docs: List[Document]) -> List[Document]:
    """조항(條) 전체 원문 재조립: article 메타가 있는 청크는 같은 조의 분할을
    chunk_idx 순으로 합쳐 잘리지 않은 전체 조문으로 치환. 같은 조 중복 제거."""
    out, seen = [], set()
    conn = _raw()
    try:
        for d in docs:
            src = d.metadata.get("source", "")
            art = d.metadata.get("article", "")
            if art:
                key = (src, art)
                if key in seen:
                    continue
                seen.add(key)
                full = _fetch_full_article(conn, collections, src, art)
                if full:
                    d.page_content = full
            out.append(d)
    finally:
        conn.close()
    return out


# ── Dense 리트리버 (다중 컬렉션) ─────────────────────────────────────────────
class MultiCollectionDenseRetriever(BaseRetriever):
    """선택된 여러 컬렉션에 대해 PGVector 벡터검색을 수행하고
    거리(cosine) 오름차순으로 병합해 상위 k개 Document 반환."""

    collections: List[str]
    k: int = 20

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun = None
    ) -> List[Document]:
        scored = []
        for c in self.collections:
            try:
                for doc, dist in get_store(c).similarity_search_with_score(query, k=self.k):
                    if "collection_name" not in doc.metadata:
                        doc.metadata["collection_name"] = c
                    scored.append((dist, doc))
            except Exception:
                continue
        scored.sort(key=lambda x: x[0])   # cosine distance: 작을수록 유사
        return [d for _, d in scored[: self.k]]


def get_bm25(collections: List[str], k: int) -> BM25Retriever:
    """컬렉션별 BM25 리트리버 (코퍼스 청크 수 기준 캐시 무효화)."""
    key = tuple(sorted(collections))
    sig = _corpus_signature(collections)
    cached = _bm25_cache.get(key)
    if cached and cached[0] == sig:
        r = cached[1]
        r.k = k
        return r
    docs = _load_docs(collections)
    if not docs:
        docs = [Document(page_content="", metadata={})]   # BM25Retriever 는 최소 1개 필요
    r = BM25Retriever.from_documents(docs, preprocess_func=kiwi_tokenize)
    r.k = k
    _bm25_cache[key] = (sig, r)
    return r


def build_retriever(collections: List[str], candidates: int, top_k: int):
    dense = MultiCollectionDenseRetriever(collections=collections, k=candidates)
    bm25 = get_bm25(collections, k=candidates)
    ensemble = EnsembleRetriever(retrievers=[dense, bm25], weights=ENSEMBLE_WEIGHTS)
    compressor = ScoringCrossEncoderReranker(model=get_reranker(), top_n=top_k)
    return ContextualCompressionRetriever(base_compressor=compressor, base_retriever=ensemble)


def hybrid_search(names, query: str,
                  top_k: int = RERANK_TOP_K,
                  candidates: int = RERANK_CANDIDATES,
                  min_score: float = RERANK_MIN_SCORE) -> List[Document]:
    """하이브리드 검색 본체. Document 리스트 반환(메타에 relevance_score 포함)."""
    if isinstance(names, str):
        collections = [n.strip() for n in names.split(",") if n.strip()]
    else:
        collections = [str(n).strip() for n in names if str(n).strip()]
    # "*" 또는 빈 리스트면 전체 KB 검색
    if collections == ["*"] or not collections:
        collections = [c["name"] for c in list_collections() if c["name"] != "_schema_init_"]
    if not collections or not (query or "").strip():
        return []

    retr = build_retriever(collections, candidates, top_k)
    docs = retr.invoke(query)

    # 리랭커 점수 임계값 미만 제외 (무관 질문 → 빈 결과)
    if min_score is not None:
        kept = [d for d in docs
                if d.metadata.get("relevance_score") is None
                or d.metadata.get("relevance_score") >= min_score]
        docs = kept

    # 식별자형 질의(제N조 등) 정확 매칭 부스트: query_router 가 메타로 직접 조회한
    # 결과를 리랭커·임계값 무시하고 맨 앞에 강제 포함 (의미·BM25 가 약한 부류 보강)
    forced = qr.exact_lookup(collections, query)
    if forced:
        fkeys = {(d.metadata.get("source", ""), d.metadata.get("article", "")) for d in forced}
        rest = [d for d in docs
                if (d.metadata.get("source", ""), d.metadata.get("article", "")) not in fkeys]
        docs = forced + rest
        # forced 가 top_k 보다 많을 수 있으므로 둘 중 큰 값으로 자른다
        docs = docs[: max(top_k, len(forced))]

    # 조항 전체 원문 재조립
    docs = _expand_articles(collections, docs)
    return docs
