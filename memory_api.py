#!/usr/bin/env python3
"""
memory_api.py — 사용자 대화 기억 + Q&A 캐시 백엔드
=====================================================
commands:
  init                              # 테이블 생성
  update  <user_id> <msgs_json>     # 대화 요약 + 벡터 임베딩 저장
  context <user_id> <query>         # 요약 + 관련 과거 대화 반환 (LLM 주입용)
  cache-check <user_id> <question>  # 유사 질문 캐시 조회
  cache-save  <user_id> <q> <a>     # Q&A 캐시 저장
"""

import sys, json, os, uuid
import urllib.request
from pathlib import Path

import smart_embed as se

OLLAMA_HOST      = os.getenv("OLLAMA_HOST",  "http://localhost:11435")
OLLAMA_MODEL     = os.getenv("OLLAMA_MODEL", "gemma4:31b")
MEMORY_TOP_K     = int(os.getenv("MEMORY_TOP_K", "3"))

# settings.json에서 cacheThreshold 로드 (없으면 환경변수, 기본 0.93)
def _load_cache_threshold() -> float:
    try:
        import json as _json
        cfg_path = Path(__file__).parent / "tomcat/webapps/chat/WEB-INF/data/settings.json"
        cfg = _json.loads(cfg_path.read_text(encoding="utf-8"))
        return float(cfg.get("cacheThreshold", 0.93))
    except Exception:
        return float(os.getenv("CACHE_THRESHOLD", "0.93"))

CACHE_THRESHOLD = _load_cache_threshold()


_LAST_RESULT = None
_CAPTURE = False

def out(obj):
    # 상주 서버(kb_server)에서 in-process 호출 시에는 출력 대신 결과만 보관한다.
    global _LAST_RESULT
    _LAST_RESULT = obj
    if not _CAPTURE:
        print(json.dumps(obj, ensure_ascii=False))


# ─── DB 테이블 ────────────────────────────────────────────────────────────────

def ensure_tables(conn):
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")

        # 사용자 대화 요약
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_memory (
                user_id    TEXT PRIMARY KEY,
                summary    TEXT NOT NULL DEFAULT '',
                updated_at TIMESTAMPTZ DEFAULT now()
            );
        """)

        # 과거 대화 벡터 (방식 2)
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS user_chat_embed (
                id         TEXT PRIMARY KEY DEFAULT gen_random_uuid()::TEXT,
                user_id    TEXT NOT NULL,
                text       TEXT NOT NULL,
                vector     vector({se.MODEL_DIM}),
                created_at TIMESTAMPTZ DEFAULT now()
            );
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS user_chat_embed_user_idx
            ON user_chat_embed(user_id);
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS user_chat_embed_vec_idx
            ON user_chat_embed USING hnsw (vector vector_cosine_ops)
            WITH (m=16, ef_construction=64);
        """)

        # Q&A 캐시
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS qa_cache (
                id         TEXT PRIMARY KEY DEFAULT gen_random_uuid()::TEXT,
                user_id    TEXT NOT NULL,
                question   TEXT NOT NULL,
                answer     TEXT NOT NULL,
                vector     vector({se.MODEL_DIM}),
                created_at TIMESTAMPTZ DEFAULT now(),
                hit_count  INT DEFAULT 0
            );
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS qa_cache_user_idx ON qa_cache(user_id);
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS qa_cache_vec_idx
            ON qa_cache USING hnsw (vector vector_cosine_ops)
            WITH (m=16, ef_construction=64);
        """)

        conn.commit()


# ─── Ollama 요약 호출 ─────────────────────────────────────────────────────────

def ollama_summarize(conv_text: str) -> str:
    prompt = (
        "다음 대화를 핵심만 3~5줄로 요약하세요.\n"
        "날짜·주제·결론 위주로 간결하게 작성하고, 불필요한 설명은 하지 마세요.\n\n"
        f"대화:\n{conv_text[:3000]}\n\n요약:"
    )
    body = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_HOST}/api/chat", data=body,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read()).get("message", {}).get("content", "").strip()
    except Exception:
        return ""


# ─── update: 대화 요약 + 벡터 임베딩 ─────────────────────────────────────────

def cmd_update(user_id: str, msgs_json: str):
    try:
        msgs = json.loads(msgs_json)
    except Exception:
        out({"ok": False, "error": "invalid messages json"})
        return

    # user/assistant 메시지만 추출
    pairs = [m for m in msgs if m.get("role") in ("user", "assistant")]
    if len(pairs) < 2:
        out({"ok": True, "skipped": "too short"})
        return

    # ① 대화를 텍스트로 변환
    conv_text = "\n".join(
        f"{'사용자' if m['role']=='user' else 'AI'}: {m['content'][:400]}"
        for m in pairs
    )

    # ② Ollama로 요약 생성
    new_summary = ollama_summarize(conv_text)
    if not new_summary:
        out({"ok": False, "error": "summarize failed"})
        return

    conn = se.get_conn()
    ensure_tables(conn)

    # ③ 기존 요약에 누적 (오래된 줄은 자동 잘림)
    with conn.cursor() as cur:
        cur.execute("SELECT summary FROM user_memory WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
        old_summary = row[0] if row else ""

        # 최근 요약을 앞에, 오래된 요약은 뒤에 (최대 2000자 유지)
        combined = (f"[최근]\n{new_summary}\n\n[이전]\n{old_summary}").strip()
        combined = combined[:2000]

        cur.execute("""
            INSERT INTO user_memory (user_id, summary, updated_at)
            VALUES (%s, %s, now())
            ON CONFLICT (user_id) DO UPDATE
            SET summary = EXCLUDED.summary, updated_at = now()
        """, (user_id, combined))

    # ④ 사용자 발화만 벡터 임베딩 저장 (과거 대화 검색용)
    user_msgs = [m["content"] for m in pairs if m["role"] == "user"]
    if user_msgs:
        embeddings = se.embed_texts(user_msgs)
        with conn.cursor() as cur:
            for text, emb in zip(user_msgs, embeddings):
                vec = se.pad_vector(emb, se.MODEL_DIM)
                cur.execute("""
                    INSERT INTO user_chat_embed (user_id, text, vector)
                    VALUES (%s, %s, %s::vector)
                """, (user_id, text[:500], vec))

        # 오래된 임베딩 정리 (최대 500개 유지)
        with conn.cursor() as cur:
            cur.execute("""
                DELETE FROM user_chat_embed
                WHERE user_id = %s
                  AND id NOT IN (
                    SELECT id FROM user_chat_embed
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    LIMIT 500
                  )
            """, (user_id, user_id))

    conn.commit()
    conn.close()
    out({"ok": True, "summary_len": len(combined), "embedded": len(user_msgs)})


# ─── context: 요약 + 관련 과거 대화 반환 ─────────────────────────────────────

def cmd_context(user_id: str, query: str):
    conn = se.get_conn()
    ensure_tables(conn)

    # ① 요약 조회
    with conn.cursor() as cur:
        cur.execute("SELECT summary FROM user_memory WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
    summary = row[0] if row else ""

    # ② 질문과 관련된 과거 대화 벡터 검색
    related = []
    try:
        q_vec = se.pad_vector(se.embed_texts([query])[0], se.MODEL_DIM)
        with conn.cursor() as cur:
            cur.execute("""
                SELECT text, 1 - (vector <=> %s::vector) AS score
                FROM user_chat_embed
                WHERE user_id = %s
                ORDER BY vector <=> %s::vector
                LIMIT %s
            """, (q_vec, user_id, q_vec, MEMORY_TOP_K))
            related = [{"text": r[0], "score": round(r[1], 4)}
                       for r in cur.fetchall() if r[1] >= 0.5]
    except Exception:
        pass

    conn.close()

    # ③ 컨텍스트 조합
    parts = []
    if summary:
        parts.append(f"[이전 대화 요약]\n{summary}")
    if related:
        rel_text = "\n".join(f"- {r['text']}" for r in related)
        parts.append(f"[관련 과거 발화]\n{rel_text}")

    context = "\n\n".join(parts)
    out({"ok": True, "context": context, "has_summary": bool(summary),
         "related_count": len(related)})


# ─── 캐시 오인 방지: 의미 대조어 가드 ────────────────────────────────────────
# 임베딩 모델은 "전/후" 같은 반대말을 거의 같은 문장으로 본다(유사도 0.98+).
# 유사도가 높아도 아래 대조 그룹에서 두 질문이 서로 반대편 단어를 쓰면
# '다른 질문'으로 간주해 캐시 미스 처리한다.
# 실패 모드 = 캐시 미스(재생성)뿐이라 오답을 만들지 않는 안전 설계.
_ANTONYM_PAIRS = [
    ({"전", "이전", "사전", "before", "pre"}, {"후", "이후", "사후", "after", "post"}),
    ({"추가", "생성", "설치", "등록", "add", "create", "install"},
     {"삭제", "제거", "해제", "remove", "delete", "uninstall"}),
    ({"시작", "개시", "start", "begin"}, {"종료", "중지", "정지", "stop", "end"}),
    ({"활성화", "켜기", "enable", "on"}, {"비활성화", "끄기", "disable", "off"}),
    ({"증가", "상승", "확대", "increase"}, {"감소", "하락", "축소", "decrease"}),
    ({"최소", "minimum", "min"}, {"최대", "maximum", "max"}),
    ({"업그레이드", "upgrade"}, {"다운그레이드", "downgrade"}),
    ({"열기", "open"}, {"닫기", "close"}),
    ({"오름차순", "asc"}, {"내림차순", "desc"}),
]


def _meaning_conflict(q1: str, q2: str) -> bool:
    """두 질문이 대조 그룹에서 서로 반대편 단어를 쓰면 True(=다른 질문)."""
    a, b = q1.lower(), q2.lower()

    def has(words, s):
        return any(w in s for w in words)

    for side_a, side_b in _ANTONYM_PAIRS:
        # "활성화" ⊂ "비활성화" 처럼 한쪽이 다른쪽의 부분문자열일 수 있으므로,
        # side_a 존재 여부는 side_b 단어를 제거한 문자열에서 판정한다.
        a_clean, b_clean = a, b
        for w in side_b:
            a_clean = a_clean.replace(w, " ")
            b_clean = b_clean.replace(w, " ")
        a1, b1 = has(side_a, a_clean), has(side_b, a)
        a2, b2 = has(side_a, b_clean), has(side_b, b)
        # q1은 A쪽이고 q2는 B쪽 (또는 그 반대) → 의미가 뒤집힘
        if (a1 and b2 and not b1 and not a2) or (b1 and a2 and not a1 and not b2):
            return True
    return False


# ─── cache-check: 유사 질문 캐시 조회 ────────────────────────────────────────

def cmd_cache_check(user_id: str, question: str):
    conn = se.get_conn()
    ensure_tables(conn)

    q_vec = se.pad_vector(se.embed_texts([question])[0], se.MODEL_DIM)
    with conn.cursor() as cur:
        cur.execute("""
            SELECT id, question, answer, 1 - (vector <=> %s::vector) AS score
            FROM qa_cache
            WHERE user_id = %s
            ORDER BY vector <=> %s::vector
            LIMIT 1
        """, (q_vec, user_id, q_vec))
        row = cur.fetchone()

    # 유사도 통과 + 대조어 충돌 없음 → 히트
    if row and row[3] >= CACHE_THRESHOLD and not _meaning_conflict(question, row[1]):
        # 히트 카운트 증가
        with conn.cursor() as cur:
            cur.execute("UPDATE qa_cache SET hit_count = hit_count + 1 WHERE id = %s", (row[0],))
        conn.commit()
        conn.close()
        out({"ok": True, "hit": True, "answer": row[2],
             "score": round(row[3], 4), "question": row[1]})
    else:
        conn.close()
        # 가드로 막혔는지 표시 (디버깅용)
        blocked = bool(row and row[3] >= CACHE_THRESHOLD)
        out({"ok": True, "hit": False,
             "score": round(row[3], 4) if row else 0,
             "guard_blocked": blocked})


# ─── cache-save: Q&A 캐시 저장 ───────────────────────────────────────────────

def cmd_cache_save(user_id: str, question: str, answer: str):
    conn = se.get_conn()
    ensure_tables(conn)

    q_vec = se.pad_vector(se.embed_texts([question])[0], se.MODEL_DIM)
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO qa_cache (user_id, question, answer, vector)
            VALUES (%s, %s, %s, %s::vector)
        """, (user_id, question[:500], answer[:3000], q_vec))

        # 오래된 캐시 정리 (사용자당 최대 1000개)
        cur.execute("""
            DELETE FROM qa_cache
            WHERE user_id = %s
              AND id NOT IN (
                SELECT id FROM qa_cache
                WHERE user_id = %s
                ORDER BY created_at DESC
                LIMIT 1000
              )
        """, (user_id, user_id))

    conn.commit()
    conn.close()
    out({"ok": True})


# ─── 진입점 ───────────────────────────────────────────────────────────────────

def _dispatch(args):
    if not args:
        out({"ok": False, "error": "no command"})
        return
    cmd = args[0]
    try:
        if cmd == "init":
            conn = se.get_conn()
            ensure_tables(conn)
            conn.close()
            out({"ok": True})
        elif cmd == "update":
            cmd_update(args[1], args[2])
        elif cmd == "context":
            cmd_context(args[1], args[2])
        elif cmd == "cache-check":
            cmd_cache_check(args[1], args[2])
        elif cmd == "cache-save":
            cmd_cache_save(args[1], args[2], args[3])
        else:
            out({"ok": False, "error": "unknown command: " + cmd})
    except Exception as e:
        out({"ok": False, "error": str(e)})


def handle(args):
    """상주 서버(kb_server)에서 in-process 로 호출하는 진입점. dict 를 반환한다.
    이미 로딩된 smart_embed 모델을 그대로 재사용하므로 모델 재로딩이 없다."""
    global _CAPTURE, _LAST_RESULT
    prev = _CAPTURE
    _CAPTURE = True
    _LAST_RESULT = None
    try:
        _dispatch([str(a) for a in args])
        return _LAST_RESULT if _LAST_RESULT is not None else {"ok": False, "error": "no result"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
    finally:
        _CAPTURE = prev


def main():
    _dispatch(sys.argv[1:])


if __name__ == "__main__":
    main()
