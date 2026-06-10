#!/usr/bin/env python3
"""웹검색 CLI: python websearch.py <engine> <query> [top_k] [apiKey] [engineUrl]

engine:
  duckduckgo  무료(키 불필요). news()+text() 병합, 제목 포함.
  google      Google Custom Search JSON API.
              apiKey   = Google API 키
              engineUrl= 검색엔진 ID(cx)   ← 설정의 'webSearchEngineUrl' 칸 사용
              무료 100회/일. https://programmablesearchengine.google.com 에서 cx 발급,
              https://console.cloud.google.com 에서 'Custom Search API' 키 발급.
"""
import sys, json, urllib.parse, urllib.request


# ─── DuckDuckGo ──────────────────────────────────────────────
def _get_ddgs():
    try:
        from ddgs import DDGS
    except ImportError:
        from duckduckgo_search import DDGS
    return DDGS


def _fmt(title, body):
    title = (title or "").strip()
    body = (body or "").strip()
    if title and body:
        return f"{title} — {body}"
    return title or body


def search_ddg(query, top_k):
    DDGS = _get_ddgs()
    lines, seen = [], set()

    def add(items):
        for r in items:
            line = _fmt(r.get("title"), r.get("body"))
            if line and line not in seen:
                seen.add(line)
                lines.append(line)

    try:
        add(DDGS().news(query, max_results=top_k))
    except Exception:
        pass
    try:
        add(DDGS().text(query, max_results=top_k))
    except Exception:
        pass
    return lines[: top_k * 2]


# ─── Google Custom Search JSON API ───────────────────────────
def search_google(query, top_k, api_key, cx):
    if not api_key or not cx:
        raise ValueError("google 검색에는 API 키와 검색엔진 ID(cx)가 필요합니다. "
                         "설정에서 'API 키'와 '검색엔진 ID'를 입력하세요.")
    num = max(1, min(int(top_k), 10))  # CSE 는 호출당 최대 10개
    params = urllib.parse.urlencode({
        "key": api_key,
        "cx": cx,
        "q": query,
        "num": num,
        "hl": "ko",
    })
    url = "https://www.googleapis.com/customsearch/v1?" + params
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    lines = []
    for item in data.get("items", []):
        line = _fmt(item.get("title"), item.get("snippet"))
        if line:
            lines.append(line)
    return lines


# ─── SearXNG (자체호스팅 메타검색, 무료·무제한) ───────────────
def search_searxng(query, top_k, base_url):
    # engineUrl 칸에 주소가 없거나(또는 google cx 잔재가 남아있으면) 기본값 사용
    base = base_url if (base_url or "").startswith("http") else "http://localhost:8888"
    params = urllib.parse.urlencode({
        "q": query,
        "format": "json",
        "language": "ko",
    })
    url = base.rstrip("/") + "/search?" + params
    req = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "kb-chat/1.0",
    })
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    lines = []
    for r in data.get("results", [])[: top_k * 2]:
        line = _fmt(r.get("title"), r.get("content"))
        if line:
            lines.append(line)
    return lines


# ─── 진입점 ──────────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(json.dumps({"ok": False, "error": "usage: websearch.py <engine> <query> [top_k] [apiKey] [engineUrl]"}))
        sys.exit(1)

    engine = (sys.argv[1] or "").strip().lower()
    query = sys.argv[2]
    top_k = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else 5
    api_key = sys.argv[4] if len(sys.argv) > 4 else ""
    engine_url = sys.argv[5] if len(sys.argv) > 5 else ""

    try:
        if engine == "google":
            snippets = search_google(query, top_k, api_key, engine_url)
        elif engine in ("searxng", "searx"):
            snippets = search_searxng(query, top_k, engine_url)
        elif engine in ("duckduckgo", "ddg", ""):
            snippets = search_ddg(query, top_k)
        else:
            print(json.dumps({"ok": False, "error": f"지원하지 않는 엔진: {engine}"}))
            sys.exit(0)

        context = "\n".join("- " + s for s in snippets if s)
        print(json.dumps({"ok": True, "result": context, "hits": len(snippets)}, ensure_ascii=False))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8")[:300]
        except Exception:
            pass
        print(json.dumps({"ok": False, "error": f"google HTTP {e.code}: {body}"}, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
