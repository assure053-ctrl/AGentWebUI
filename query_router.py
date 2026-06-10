#!/usr/bin/env python3
"""
query_router.py — 질의 유형 라우팅 (식별자형 / 의미형 / 혼합형)
================================================================
RAG 검색에서 두 부류의 질의는 처리 방식이 다르다.

  · 의미형(semantic)   : "연차 며칠?", "징계 사유는?" → Dense+BM25+리랭커(하이브리드)가 잘 처리.
  · 식별자형(identifier): "제30조", "별표 2", "부칙" 처럼 **의미 없는 식별자로 지목**.
                          → 숫자/코드가 본문 곳곳의 다른 숫자와 충돌하고 의미 신호도 없어
                            퍼지 검색(Dense/BM25)이 원천적으로 약함.
                          → 정답은 메타데이터 **정확 조회**.
  · 혼합형(mixed)       : 위 둘이 섞임 → 정확 조회 결과를 하이브리드 결과 앞에 보강.

이 모듈은 식별자형을 담당한다. 새 식별자 유형(별표/부칙/장 등)이 생기면
`Matcher` 를 하나 정의해 `MATCHERS` 에 등록하기만 하면 된다.
hybrid_retriever 는 `exact_lookup()` 으로 정확 조회 결과(forced docs)를 받아 맨 앞에 끼운다.
"""

import re
from typing import List, Tuple, Callable, Optional

import smart_embed as se
from langchain_core.documents import Document

EMBED_TABLE      = "langchain_pg_embedding"
COLLECTION_TABLE = "langchain_pg_collection"

# 정확 조회 결과 과다 방지 상한 (예: "1~100조" 류)
MAX_FORCED_DOCS = 40


# ─── 식별자 추출기들 ─────────────────────────────────────────────────────────

def extract_article_numbers(query: str) -> List[str]:
    """조 번호 추출. 단일/콤마/나열/범위 표기를 모두 인식.
      · 단일/콤마:  '제30조', '29조,30조'           → 단일 정규식이 각각 매칭
      · 나열:       '1,2,3,...,10조' (끝에만 '조')   → 리스트 전체 전개
      · 범위:       '1~10조', '4-6조'                → 시작~끝 전개
    중복 제거, 상한 30개."""
    nums: List[str] = []
    # 범위: "1~10조" / "4-6조"
    for a, b in re.findall(r'(\d+)\s*[~∼〜\-]\s*(\d+)\s*조', query):
        ai, bi = int(a), int(b)
        if 0 < ai <= bi and bi - ai <= 200:
            nums += [str(i) for i in range(ai, bi + 1)]
    # 나열: "1,2,3,...,10조" (콤마/가운뎃점/공백 구분, 마지막에만 '조')
    for grp in re.findall(r'((?:\d+\s*[,，、·]\s*)+\d+)\s*조', query):
        nums += re.findall(r'\d+', grp)
    # 단일/콤마-조: "제30조", "29조,30조"
    nums += re.findall(r'(\d+)\s*조', query)
    return list(dict.fromkeys(nums))[:30]


# ─── Matcher: 식별자 1종(추출 + 메타 조회 조건) ──────────────────────────────

class Matcher:
    """식별자형 질의 1종을 처리. 새 유형은 이 클래스를 상속해 등록한다."""
    name = "base"

    def extract(self, query: str) -> List[str]:
        """질의에서 식별자 값 목록을 뽑는다. 없으면 []."""
        return []

    def condition(self, value: str) -> Tuple[str, str]:
        """값 1개에 대한 (SQL where 조건문, 파라미터). e 는 langchain_pg_embedding 별칭."""
        raise NotImplementedError


class ArticleMatcher(Matcher):
    """제N조 — article 메타로 '제0*N조' 정확 매칭(제129조 등 오매칭 방지)."""
    name = "article"

    def extract(self, query: str) -> List[str]:
        return extract_article_numbers(query)

    def condition(self, value: str) -> Tuple[str, str]:
        return ("e.cmetadata->>'article' ~ ('제0*' || %s || '조')", value)


# 등록된 식별자 매처들. 새 유형(별표/부칙/장 등)은 여기에 추가만 하면 된다.
MATCHERS: List[Matcher] = [
    ArticleMatcher(),
]


# ─── 라우팅 / 정확 조회 ──────────────────────────────────────────────────────

def route(query: str) -> str:
    """질의 유형 분류. 'identifier' | 'semantic'.
    (식별자가 잡히면 hybrid_retriever 가 forced+하이브리드를 합쳐 사실상 'mixed' 로 동작)"""
    return "identifier" if any(m.extract(query) for m in MATCHERS) else "semantic"


def exact_lookup(collections: List[str], query: str) -> List[Document]:
    """등록된 모든 Matcher 로 식별자를 추출해 메타 정확 조회.
    결과 Document 에는 relevance_score=1.0, forced=True, matcher=<이름> 부착."""
    out, seen = [], set()
    conn = se.get_conn()
    try:
        with conn.cursor() as cur:
            for m in MATCHERS:
                for value in dict.fromkeys(m.extract(query)):
                    cond, param = m.condition(value)
                    cur.execute(f"""
                        SELECT e.document, e.cmetadata
                          FROM {EMBED_TABLE} e
                          JOIN {COLLECTION_TABLE} c ON e.collection_id = c.uuid
                         WHERE c.name = ANY(%s) AND {cond}
                      ORDER BY COALESCE((e.cmetadata->>'chunk_idx')::int, 0)
                    """, (list(collections), param))
                    for document, meta in cur.fetchall():
                        meta = meta or {}
                        key = (m.name, meta.get("source", ""),
                               meta.get("article", ""), (document or "")[:40])
                        if key in seen:
                            continue
                        seen.add(key)
                        md = dict(meta)
                        md["relevance_score"] = 1.0   # 최상위 고정, 임계값 통과
                        md["forced"] = True
                        md["matcher"] = m.name
                        out.append(Document(page_content=document or "", metadata=md))
                        if len(out) >= MAX_FORCED_DOCS:
                            return out
    finally:
        conn.close()
    return out
