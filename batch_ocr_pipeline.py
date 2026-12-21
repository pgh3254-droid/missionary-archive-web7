#!/usr/bin/env python3
"""
영인본(스캔 PDF) 페이지 단위 일괄 비전 OCR + 현대어 번역 배치 파이프라인
대상: 『기독신보』 세로쓰기·국한문 영인본(7,507쪽) 및 WMA 스캔본(2,588쪽) 등 ocr_status='ocr_needed' 페이지
사용법:
  export GEMINI_API_KEY="your-api-key"
  python3 batch_ocr_pipeline.py --pdf-dir /path/to/pdfs --series "기독신보" --limit 50
"""
import argparse
import base64
import json
import os
import sqlite3
import subprocess
import tempfile
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "page_archive.db")

OCR_PROMPT = """이 이미지는 한국 근대 기독교 사료(세로쓰기·국한문 혼용 신문 『기독신보』 또는 영문 선교지)의 한 페이지입니다.
반드시 아래 JSON 스키마로만 정확히 판독·번역하여 반환하세요.
규칙:
1. 원문 판독(raw_text): 세로쓰기(우→좌) 또는 가로쓰기 본문 전체를 원문 표기 그대로 판독하세요.
2. 원문 면수(orig_page): 지면 상단/하단에 인쇄된 면수(예: "1", "제3면")를 적고, 없으면 반드시 "기록 없음"으로 표기하세요.
3. 발행일(pub_date): 호수 상단에 인쇄된 발행 연월일(예: "1920.03.15")을 적고, 없으면 반드시 "기록 없음"으로 표기하세요.
4. 날씨(weather): 기행문·통신문·일기체 기사에 날씨가 명시된 경우에만 적고, 없으면 절대 추측하지 말고 반드시 "기록 없음"으로 표기하세요.
5. 현대어 번역/요지(ko_translation): 판독한 원문을 현대 한국어로 충실히 번역·요약하세요.

JSON 형식:
{
  "orig_page": "...",
  "pub_date": "...",
  "weather": "기록 없음",
  "raw_text": "...",
  "ko_translation": "..."
}"""


def ocr_page_with_gemini(png_path: str, api_key: str) -> dict:
    with open(png_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": OCR_PROMPT},
                    {"inline_data": {"mime_type": "image/png", "data": b64}},
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "response_mime_type": "application/json",
        },
    }
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={urllib.parse.quote(api_key)}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        txt = res["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(txt)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf-dir", required=True, help="원본 PDF들이 있는 폴더 경로")
    parser.add_argument("--series", default="ALL", help="특정 문헌명만 처리 (예: 기독신보)")
    parser.add_argument("--limit", type=int, default=20, help="이번 실행에서 처리할 최대 페이지 수")
    args = parser.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("GEMINI_API_KEY 환경변수를 먼저 설정하세요.")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    where = "ocr_status = 'ocr_needed'"
    params = []
    if args.series != "ALL":
        where += " AND doc_series = ?"
        params.append(args.series)

    rows = cur.execute(
        f"SELECT id, doc_series, filename, pdf_page FROM pages WHERE {where} ORDER BY id LIMIT ?",
        params + [args.limit],
    ).fetchall()

    print(f"Target ocr_needed pages: {len(rows)}")
    updated = 0
    with tempfile.TemporaryDirectory() as tmpdir:
        for pid, series, fname, pnum in rows:
            pdf_path = os.path.join(args.pdf_dir, fname)
            if not os.path.exists(pdf_path):
                print(f"SKIP (file missing): {fname}")
                continue
            prefix = os.path.join(tmpdir, f"p_{pid}")
            subprocess.run(
                ["pdftoppm", "-png", "-r", "180", "-f", str(pnum), "-l", str(pnum), pdf_path, prefix],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            pngs = [os.path.join(tmpdir, x) for x in os.listdir(tmpdir) if x.startswith(f"p_{pid}") and x.endswith(".png")]
            if not pngs:
                continue
            try:
                res = ocr_page_with_gemini(pngs[0], api_key)
                raw_text = (res.get("raw_text") or "").strip()
                ko_trans = (res.get("ko_translation") or "").strip()
                orig_page = (res.get("orig_page") or "기록 없음").strip() or "기록 없음"
                pub_date = (res.get("pub_date") or "기록 없음").strip() or "기록 없음"
                weather = (res.get("weather") or "기록 없음").strip() or "기록 없음"
                cur.execute(
                    """
                    UPDATE pages
                    SET raw_text = ?, ko_translation = ?, orig_page = ?, pub_date = ?, weather = ?,
                        ocr_status = 'extracted', char_count = ?
                    WHERE id = ?
                    """,
                    (raw_text, ko_trans, orig_page, pub_date, weather, len(raw_text), pid),
                )
                updated += 1
                print(f"[{updated}] OK: {series} | {fname} p.{pnum} (orig: {orig_page}, date: {pub_date})")
            except Exception as e:
                print(f"ERR {fname} p.{pnum}: {e}")

    if updated > 0:
        cur.execute("INSERT INTO pages_fts(pages_fts) VALUES('rebuild')")
        conn.commit()
    conn.close()
    print(f"Completed: {updated} pages updated & FTS5 rebuilt.")


if __name__ == "__main__":
    main()
