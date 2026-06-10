#!/usr/bin/env python3
"""
check_embed.py — 임베딩 품질 검증 도구
========================================
임베딩된 파일의 각 라인(또는 라인 조합)을 RAG 질의로 던져
검색 결과가 원본 파일을 얼마나 정확히 찾아오는지 측정한다.

사용법:
  python3 check_embed.py --mode line
  python3 check_embed.py --mode combo --file ruleopen1_clean.gemini.txt
  python3 check_embed.py --mode full --sample 30
  python3 check_embed.py --mode line --kb smart --delay 1.0
"""

import argparse
import os
import re
import subprocess
import sys
import time
import random
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Tuple, Optional

# ─── 설정 ────────────────────────────────────────────────────────────────────
SMART_EMBED   = Path(__file__).parent / "smart_embed.py"
VENV_PYTHON   = Path(__file__).parent / "venv" / "bin" / "python3"
PYTHON        = str(VENV_PYTHON) if VENV_PYTHON.exists() else sys.executable
SOURCE_DIR    = Path(__file__).parent
TIMEOUT_SEC   = 600   # 10분

# 임베딩 파일 목록에서 실제 원본 파일 경로 매핑에 사용할 탐색 디렉토리
SEARCH_DIRS   = [SOURCE_DIR]

MIN_LINE_LEN  = 10    # 이보다 짧은 라인은 쿼리 제외
COMBO_SIZES   = [2, 3] # 조합 윈도우 크기

# 콘솔 색상
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
RESET  = "\033[0m"
BOLD   = "\033[1m"


# ─── 로거 설정 ────────────────────────────────────────────────────────────────
def setup_logger() -> logging.Logger:
    ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = SOURCE_DIR / f"check_embed_{ts}.log"

    logger = logging.getLogger("check_embed")
    logger.setLevel(logging.DEBUG)

    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(logging.Formatter("%(message)s"))

    logger.addHandler(fh)
    logger.addHandler(ch)
    logger.log_path = str(log_path)
    return logger


# ─── smart_embed.py list 파싱 ─────────────────────────────────────────────────
def get_embedded_files(kb: Optional[str]) -> List[str]:
    """smart_embed.py list 실행 후 파일명 목록 반환"""
    cmd = [PYTHON, str(SMART_EMBED), "list"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                            cwd=str(SOURCE_DIR))
    lines = result.stdout.splitlines()
    files = []
    for line in lines:
        # 파일명 컬럼 파싱: 첫 번째 필드가 파일명 (숫자/─ 제외)
        stripped = line.strip()
        if not stripped or stripped.startswith("─") or stripped.startswith("파일명"):
            continue
        # "파일명   청크수   평균자" 형식에서 파일명 추출
        parts = re.split(r"\s{2,}", stripped)
        if parts:
            fname = parts[0].strip()
            if fname and not fname.startswith("─"):
                files.append(fname)
    return files


def find_source_file(filename: str) -> Optional[Path]:
    """임베딩 파일명에 해당하는 원본 파일 경로 탐색"""
    for d in SEARCH_DIRS:
        p = d / filename
        if p.exists():
            return p
    # 공백 차이 보정 (예: "시앤지원 회사 기본 정책.txt" vs "시앤지원회사기본정책.txt")
    norm = filename.replace(" ", "")
    for d in SEARCH_DIRS:
        for f in d.iterdir():
            if f.is_file() and f.name.replace(" ", "") == norm:
                return f
    return None


# ─── 라인 파싱 ────────────────────────────────────────────────────────────────
def is_meaningful_line(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < MIN_LINE_LEN:
        return False
    # 구분선, 헤더 기호, 숫자만 있는 라인 제외
    if re.fullmatch(r"[─=\-\s\#\*]+", stripped):
        return False
    if re.fullmatch(r"\d+", stripped):
        return False
    return True


def extract_lines(file_path: Path) -> List[str]:
    try:
        text = file_path.read_text(encoding="utf-8")
    except Exception:
        try:
            text = file_path.read_text(encoding="cp949")
        except Exception:
            return []
    return [l.strip() for l in text.splitlines() if is_meaningful_line(l)]


def make_combos(lines: List[str], sizes: List[int]) -> List[str]:
    """연속 N줄 슬라이딩 윈도우 조합 생성"""
    combos = []
    for size in sizes:
        for i in range(len(lines) - size + 1):
            combo = " ".join(lines[i:i+size])
            if len(combo) >= MIN_LINE_LEN:
                combos.append(combo)
    return combos


# ─── RAG 질의 실행 및 파싱 ────────────────────────────────────────────────────
def run_rag(query: str, kb: Optional[str], logger: logging.Logger) -> dict:
    """
    smart_embed.py rag 실행 후 결과 파싱
    반환: {
        "matches": [{"rank": int, "score": float, "file": str, "snippet": str}],
        "llm_answer": str,
        "raw": str,
        "error": str or None
    }
    """
    cmd = [PYTHON, str(SMART_EMBED), "rag", query]
    if kb:
        cmd += ["--kb", kb]

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True,
            timeout=TIMEOUT_SEC, cwd=str(SOURCE_DIR)
        )
        raw = result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        return {"matches": [], "llm_answer": "", "raw": "", "error": "TIMEOUT"}
    except Exception as e:
        return {"matches": [], "llm_answer": "", "raw": "", "error": str(e)}

    matches    = []
    llm_answer = ""
    lines      = raw.splitlines()

    rank        = 0
    score       = 0.0
    file_name   = ""
    snippet_buf = []
    in_llm      = False

    for line in lines:
        # [N] 유사도 X.XXXX  |  filename  [시트: ...]
        m = re.match(r"\[(\d+)\]\s+유사도\s+([\d.]+)\s+\|\s+(.+)", line)
        if m:
            if rank > 0 and file_name:
                matches.append({
                    "rank": rank, "score": score,
                    "file": file_name.strip(),
                    "snippet": " ".join(snippet_buf[:3])
                })
            rank        = int(m.group(1))
            score       = float(m.group(2))
            # "[시트: ...]" 같은 부가 정보 제거, 파일명만 추출
            raw_name    = m.group(3).strip()
            file_name   = re.sub(r"\s*\[.*?\]\s*$", "", raw_name).strip()
            snippet_buf = []
            in_llm      = False
            continue

        if "🤖" in line:
            if rank > 0 and file_name:
                matches.append({
                    "rank": rank, "score": score,
                    "file": file_name.strip(),
                    "snippet": " ".join(snippet_buf[:3])
                })
                rank = 0
            in_llm = True
            continue

        if in_llm:
            llm_answer += line + "\n"
        elif rank > 0:
            snippet_buf.append(line.strip())

    if rank > 0 and file_name:
        matches.append({
            "rank": rank, "score": score,
            "file": file_name.strip(),
            "snippet": " ".join(snippet_buf[:3])
        })

    return {
        "matches": matches,
        "llm_answer": llm_answer.strip(),
        "raw": raw,
        "error": None
    }


# ─── 평가 ─────────────────────────────────────────────────────────────────────
def keyword_match_rate(query: str, llm_answer: str) -> float:
    """쿼리의 핵심 키워드가 LLM 답변에 포함된 비율"""
    # 2자 이상 한글/영문 토큰 추출
    tokens = re.findall(r"[가-힣a-zA-Z]{2,}", query)
    if not tokens:
        return 0.0
    hits = sum(1 for t in tokens if t in llm_answer)
    return hits / len(tokens)


def evaluate_query(query: str, origin_file: str, rag_result: dict) -> dict:
    matches   = rag_result["matches"]
    top1_file = matches[0]["file"] if matches else ""
    top1_score= matches[0]["score"] if matches else 0.0
    top3_files= [m["file"] for m in matches[:3]]

    # 파일명 포함 여부 비교 (공백 무시)
    def norm(s): return s.replace(" ", "").lower()
    origin_norm = norm(origin_file)

    hit1 = norm(top1_file) == origin_norm
    hit3 = any(norm(f) == origin_norm for f in top3_files)
    kw_rate = keyword_match_rate(query, rag_result["llm_answer"])

    return {
        "hit1":       hit1,
        "hit3":       hit3,
        "top1_file":  top1_file,
        "top1_score": top1_score,
        "kw_rate":    kw_rate,
    }


# ─── 쿼리 실행 루프 ───────────────────────────────────────────────────────────
def run_queries(
    queries: List[Tuple[str, str]],  # [(query_text, origin_file), ...]
    kb: Optional[str],
    delay: float,
    logger: logging.Logger,
) -> List[dict]:
    results = []
    total   = len(queries)

    for i, (query, origin_file) in enumerate(queries, 1):
        logger.info(f"\n{'─'*60}")
        logger.info(f"[{i}/{total}] 파일: {origin_file}")
        logger.info(f"  쿼리: {query[:80]}{'...' if len(query) > 80 else ''}")

        rag = run_rag(query, kb, logger)

        if rag["error"]:
            logger.warning(f"  ⚠ 오류: {rag['error']}")
            results.append({
                "query": query, "origin_file": origin_file,
                "error": rag["error"],
                "hit1": False, "hit3": False,
                "top1_file": "", "top1_score": 0.0, "kw_rate": 0.0,
            })
        else:
            ev = evaluate_query(query, origin_file, rag)
            hit1_mark = f"{GREEN}✓ HIT1{RESET}" if ev["hit1"] else (
                        f"{YELLOW}✓ HIT3{RESET}" if ev["hit3"] else f"{RED}✗ MISS{RESET}")
            logger.info(
                f"  {hit1_mark}  유사도={ev['top1_score']:.4f}  "
                f"키워드={ev['kw_rate']:.0%}  매칭파일={ev['top1_file']}"
            )
            # 상세 로그 (DEBUG → 파일에만)
            logger.debug(f"  LLM 답변: {rag['llm_answer'][:200]}")
            logger.debug(f"  전체 출력:\n{rag['raw'][:500]}")

            results.append({
                "query": query, "origin_file": origin_file,
                "error": None, **ev,
            })

        if delay > 0 and i < total:
            time.sleep(delay)

    return results


# ─── 요약 출력 ────────────────────────────────────────────────────────────────
def print_summary(results: List[dict], logger: logging.Logger):
    valid = [r for r in results if not r.get("error")]
    errors = [r for r in results if r.get("error")]

    if not valid:
        logger.info(f"\n{RED}유효한 결과 없음{RESET}")
        return

    hit1_cnt  = sum(1 for r in valid if r["hit1"])
    hit3_cnt  = sum(1 for r in valid if r["hit3"])
    avg_score = sum(r["top1_score"] for r in valid) / len(valid)
    avg_kw    = sum(r["kw_rate"] for r in valid) / len(valid)

    # 파일별 집계
    by_file: dict = {}
    for r in valid:
        fn = r["origin_file"]
        by_file.setdefault(fn, {"total": 0, "hit1": 0, "hit3": 0,
                                 "scores": [], "kw": []})
        by_file[fn]["total"]  += 1
        by_file[fn]["hit1"]   += int(r["hit1"])
        by_file[fn]["hit3"]   += int(r["hit3"])
        by_file[fn]["scores"].append(r["top1_score"])
        by_file[fn]["kw"].append(r["kw_rate"])

    sep = "═" * 70
    logger.info(f"\n{BOLD}{sep}{RESET}")
    logger.info(f"{BOLD}  전체 요약{RESET}")
    logger.info(sep)
    logger.info(f"  총 쿼리       : {len(results)}  (유효: {len(valid)}, 오류: {len(errors)})")
    logger.info(f"  Top-1 정확도  : {hit1_cnt}/{len(valid)} = "
                f"{GREEN if hit1_cnt/len(valid) >= 0.7 else RED}{hit1_cnt/len(valid):.1%}{RESET}")
    logger.info(f"  Top-3 정확도  : {hit3_cnt}/{len(valid)} = {hit3_cnt/len(valid):.1%}")
    logger.info(f"  평균 유사도   : {avg_score:.4f}")
    logger.info(f"  키워드 매칭률 : {avg_kw:.1%}")

    logger.info(f"\n{BOLD}  파일별 상세{RESET}")
    logger.info("─" * 70)
    logger.info(f"  {'파일명':<40} {'쿼리':>5} {'HIT1':>6} {'HIT3':>6} {'유사도':>8}")
    logger.info("─" * 70)
    for fn, s in by_file.items():
        avg_s = sum(s["scores"]) / len(s["scores"])
        h1p   = s["hit1"] / s["total"]
        h3p   = s["hit3"] / s["total"]
        color = GREEN if h1p >= 0.7 else (YELLOW if h1p >= 0.4 else RED)
        logger.info(
            f"  {fn[:40]:<40} {s['total']:>5} "
            f"{color}{s['hit1']:>3}/{s['total']:<3}{RESET} "
            f"{h3p:>5.0%}   {avg_s:>7.4f}"
        )
    logger.info(sep)

    if errors:
        logger.info(f"\n{YELLOW}오류 목록:{RESET}")
        for r in errors:
            logger.info(f"  {r['origin_file']} | {r['query'][:50]} → {r['error']}")


USAGE_TEXT = """
[usage]

  # 전체 파일, 라인별 쿼리 (기본)
  python3 check_embed.py --mode line

  # 특정 파일만 + 2~3줄 조합 쿼리
  python3 check_embed.py --mode combo --file ruleopen1_clean.gemini.txt

  # 라인 + 조합 모두 + 무작위 50개 샘플
  python3 check_embed.py --mode full --sample 50

  # 쿼리 딜레이 없이 빠르게
  python3 check_embed.py --mode line --sample 20 --delay 0

  # 전체 파일 라인 전수 검사 (1,259개 쿼리 — 시간 다소 소요)
  python3 check_embed.py --mode line

  # 빠른 검증: 파일별 균등 샘플 50개
  python3 check_embed.py --mode line --sample 50

  # 취업규칙 파일만 조합 테스트
  python3 check_embed.py --mode combo --file ruleopen1_clean.gemini.txt
"""


# ─── 메인 ─────────────────────────────────────────────────────────────────────
def main():
    if len(sys.argv) == 1:
        print(USAGE_TEXT)
        sys.exit(0)

    parser = argparse.ArgumentParser(description="임베딩 품질 검증")
    parser.add_argument("--mode",   choices=["line", "combo", "full"],
                        default="line", help="질의 모드 (기본: line)")
    parser.add_argument("--file",   help="특정 파일만 검증 (기본: 전체)")
    parser.add_argument("--kb",     default="smart", help="KB 이름 (기본: smart)")
    parser.add_argument("--sample", type=int, default=0,
                        help="무작위 샘플링 수 (0=전체)")
    parser.add_argument("--delay",  type=float, default=0.5,
                        help="쿼리 사이 딜레이 초 (기본: 0.5)")
    args = parser.parse_args()

    logger = setup_logger()
    logger.info(f"{BOLD}=== 임베딩 품질 검증 시작 ==={RESET}")
    logger.info(f"로그 파일: {logger.log_path}")
    logger.info(f"모드: {args.mode} | KB: {args.kb} | 샘플: {args.sample or '전체'}")

    # 1. 임베딩 파일 목록
    logger.info("\n임베딩 파일 목록 조회 중...")
    embedded_files = get_embedded_files(args.kb)
    if not embedded_files:
        logger.error("임베딩된 파일이 없습니다.")
        sys.exit(1)

    if args.file:
        embedded_files = [f for f in embedded_files if args.file in f]
        if not embedded_files:
            logger.error(f"파일 없음: {args.file}")
            sys.exit(1)

    logger.info(f"대상 파일 {len(embedded_files)}개: {embedded_files}")

    # 2. 쿼리 수집
    all_queries: List[Tuple[str, str]] = []

    for fname in embedded_files:
        src = find_source_file(fname)
        if not src:
            logger.warning(f"원본 파일 없음: {fname}")
            continue
        lines = extract_lines(src)
        logger.info(f"  {fname}: 유효 라인 {len(lines)}개")

        if args.mode in ("line", "full"):
            for l in lines:
                all_queries.append((l, fname))

        if args.mode in ("combo", "full"):
            for combo in make_combos(lines, COMBO_SIZES):
                all_queries.append((combo, fname))

    if not all_queries:
        logger.error("생성된 쿼리 없음")
        sys.exit(1)

    # 3. 샘플링
    if args.sample > 0 and args.sample < len(all_queries):
        random.seed(42)
        all_queries = random.sample(all_queries, args.sample)
        logger.info(f"\n샘플링: {args.sample}개 선택")

    logger.info(f"\n총 쿼리 수: {len(all_queries)}개 (예상 소요: ~{len(all_queries)*3//60}분)")

    # 4. 실행
    results = run_queries(all_queries, args.kb, args.delay, logger)

    # 5. 요약
    print_summary(results, logger)
    logger.info(f"\n로그 저장: {logger.log_path}")


if __name__ == "__main__":
    main()
