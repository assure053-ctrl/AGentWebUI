#!/usr/bin/env python3
"""
xlsx_to_txt.py — Excel 파일을 텍스트 파일로 변환
=================================================
사용법:
  python xlsx_to_txt.py <파일.xlsx>              # 단일 파일 변환
  python xlsx_to_txt.py <디렉토리>               # 디렉토리 내 모든 xlsx 변환
  python xlsx_to_txt.py <파일.xlsx> -o out.txt   # 출력 파일명 지정
  python xlsx_to_txt.py <디렉토리> --outdir /tmp # 출력 디렉토리 지정

옵션:
  -o, --output   출력 파일 경로 (단일 파일 변환 시)
  -d, --outdir   출력 디렉토리 (디렉토리 변환 시, 기본: 입력과 같은 위치)
  --sep          셀 구분자 (기본: 탭)
  --no-header    첫 행을 헤더로 처리하지 않음
  --encoding     출력 인코딩 (기본: utf-8)
"""

import sys
import os
import argparse
from pathlib import Path


def _require_openpyxl():
    try:
        import openpyxl
        return openpyxl
    except ImportError:
        print("[오류] openpyxl 패키지가 없습니다.")
        print("  설치: pip install openpyxl")
        sys.exit(1)


def xlsx_to_text(
    file_path: str,
    separator: str = "\t",
    use_header: bool = True,
) -> str:
    """
    xlsx 파일을 텍스트로 변환합니다.

    - 시트별로 구분자(=== 시트명 ===)를 삽입합니다.
    - 헤더 행이 있으면 "헤더: 값" 형태로 변환합니다.
    - 빈 행은 건너뜁니다.
    """
    openpyxl = _require_openpyxl()

    wb = openpyxl.load_workbook(file_path, data_only=True)
    sections = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        all_rows = list(ws.iter_rows(values_only=True))

        if not all_rows:
            continue

        # 헤더 추출
        headers = []
        data_start = 0
        if use_header and all_rows:
            headers = [str(v).strip() if v is not None else "" for v in all_rows[0]]
            data_start = 1

        rows_text = []
        for row in all_rows[data_start:]:
            # 완전히 빈 행 스킵
            if all(v is None or str(v).strip() == "" for v in row):
                continue

            cells = [str(v).strip() if v is not None else "" for v in row]

            if headers and any(h for h in headers):
                # "헤더: 값" 형태
                parts = []
                for h, c in zip(headers, cells):
                    if h or c:
                        parts.append(f"{h}: {c}" if h else c)
                # 헤더보다 셀이 많으면 뒤에 그냥 추가
                for c in cells[len(headers):]:
                    if c:
                        parts.append(c)
                rows_text.append(separator.join(parts))
            else:
                rows_text.append(separator.join(c for c in cells if c))

        if rows_text:
            section_lines = [f"=== {sheet_name} ==="]
            if headers and use_header:
                section_lines.append("컬럼: " + separator.join(h for h in headers if h))
            section_lines.extend(rows_text)
            sections.append("\n".join(section_lines))

    return "\n\n".join(sections)


def convert_file(
    input_path: Path,
    output_path: Path,
    separator: str = "\t",
    use_header: bool = True,
    encoding: str = "utf-8",
) -> bool:
    """단일 파일 변환. 성공하면 True 반환."""
    try:
        print(f"  변환 중: {input_path.name}")
        text = xlsx_to_text(str(input_path), separator=separator, use_header=use_header)

        if not text.strip():
            print(f"  ⚠ 내용 없음: {input_path.name}")
            return False

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding=encoding) as f:
            f.write(text)

        size_kb = output_path.stat().st_size / 1024
        line_cnt = text.count("\n") + 1
        print(f"  ✓ 저장: {output_path}  ({line_cnt}줄, {size_kb:.1f}KB)")
        return True

    except Exception as e:
        print(f"  [오류] {input_path.name}: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Excel(.xlsx) 파일을 텍스트 파일로 변환합니다.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("input", help="xlsx 파일 또는 디렉토리 경로")
    parser.add_argument("-o", "--output",   default="",      help="출력 파일 경로 (단일 파일)")
    parser.add_argument("-d", "--outdir",   default="",      help="출력 디렉토리 (기본: 입력 위치)")
    parser.add_argument("--sep",            default="\t",    help="셀 구분자 (기본: 탭)")
    parser.add_argument("--no-header",      action="store_true", help="첫 행을 헤더로 처리하지 않음")
    parser.add_argument("--encoding",       default="utf-8", help="출력 인코딩 (기본: utf-8)")
    args = parser.parse_args()

    input_path = Path(args.input)
    use_header = not args.no_header
    separator  = args.sep.replace("\\t", "\t").replace("\\n", "\n")

    # ── 디렉토리 처리 ──────────────────────────────────────────────────────────
    if input_path.is_dir():
        xlsx_files = sorted(input_path.glob("*.xlsx")) + sorted(input_path.glob("*.xls"))
        if not xlsx_files:
            print(f"[오류] '{input_path}' 에 xlsx/xls 파일이 없습니다.")
            sys.exit(1)

        outdir = Path(args.outdir) if args.outdir else input_path
        print(f"\n📁 디렉토리 변환: {input_path}  ({len(xlsx_files)}개 파일)\n")

        ok, fail = 0, 0
        for f in xlsx_files:
            out = outdir / (f.stem + ".txt")
            if convert_file(f, out, separator, use_header, args.encoding):
                ok += 1
            else:
                fail += 1

        print(f"\n완료: 성공 {ok}개 / 실패 {fail}개")

    # ── 단일 파일 처리 ─────────────────────────────────────────────────────────
    elif input_path.is_file():
        if input_path.suffix.lower() not in (".xlsx", ".xls"):
            print(f"[경고] xlsx/xls 파일이 아닙니다: {input_path}")

        if args.output:
            out_path = Path(args.output)
        elif args.outdir:
            out_path = Path(args.outdir) / (input_path.stem + ".txt")
        else:
            out_path = input_path.with_suffix(".txt")

        print(f"\n📄 파일 변환: {input_path}\n")
        success = convert_file(input_path, out_path, separator, use_header, args.encoding)
        sys.exit(0 if success else 1)

    else:
        print(f"[오류] 경로를 찾을 수 없습니다: {input_path}")
        sys.exit(1)


if __name__ == "__main__":
    main()
