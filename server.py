#!/usr/bin/env python3
"""
내한선교사 전문 검색형 아카이브 백엔드 서버 (SQLite FTS5 + Gemini RAG)
- 325개 PDF, 23,614페이지 단위 인덱스(page_archive.db) 실시간 전문 검색
- 원문에 없는 정보(날씨, 원문 면수 등)는 반드시 "기록 없음"으로 응답하는 환각 방지 프롬프트 적용
실행:
  python3 server.py --port 8080
  (AI 질의응답 기능 사용 시: export GEMINI_API_KEY="...")
"""
import argparse
import json
import os
import sqlite3
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "page_archive.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def call_gemini_rag(question: str, pages: list[dict]) -> str:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        out = [
            "[API 키 없이 원문 조회 모드] 검색된 원문 페이지 목록입니다. "
            "원하시는 페이지를 복사해 제미나이 채팅창에 붙여넣으시면 바로 한국어로 해석해 드립니다.\n"
        ]
        for idx, p in enumerate(pages, 1):
            out.append(
                f"--- ({idx}) {p['docSeries']} | {p['volume']} | PDF {p['pdfPage']}쪽 (원문면수: {p['origPage']}) ---\n"
                f"파일: {p['filename']} | 발행일: {p['pubDate']} | 날씨: {p['weather']} | 상태: {p['ocrStatus']}\n"
                f"기존 번역/요지: {p['koTranslation']}\n"
                f"원문 발췌:\n{(p['rawText'] or '(스캔 영인본 — OCR 대기)')[:1200]}\n"
            )
        return "\n".join(out)

    context_blocks = []
    for p in pages:
        context_blocks.append(
            f"=== [문헌: {p['docSeries']} | 권/연도: {p['volume']} | 파일: {p['filename']} | "
            f"PDF쪽: {p['pdfPage']} | 원문면수: {p['origPage']} | 발행일: {p['pubDate']} | "
            f"날씨: {p['weather']} | 상태: {p['ocrStatus']}] ===\n"
            f"원문:\n{p['rawText'][:3000]}\n"
            f"기존 번역/요지:\n{p['koTranslation']}\n"
        )

    system_instruction = (
        "당신은 한국 기독교 선교사 1차 사료 전문 번역·아카이브 연구원입니다.\n"
        "반드시 아래 제공된 [검색된 페이지 원문]만을 근거로 한국어로 답변하고 번역하세요.\n"
        "원칙:\n"
        "1. 모든 사실과 번역에는 반드시 [문헌명 / 권 / PDF쪽 / 원문면수] 출처를 명시하세요.\n"
        "2. 원문에 명시되지 않은 정보(예: 날씨, 구체적 날짜, 인물명, 수치 등)는 절대 추측하거나 지어내지 말고, "
        "반드시 '기록 없음'이라고 명시하세요.\n"
        "3. 상태가 'ocr_needed'인 페이지는 아직 스캔 판독 전이므로 내용을 추정하지 마세요."
    )

    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": f"질문: {question}\n\n[검색된 페이지 원문]\n"
                        + "\n".join(context_blocks)
                    }
                ],
            }
        ],
        "generationConfig": {"temperature": 0.1},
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
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            return res["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        return f"[Gemini API 호출 오류] {e}"


class ArchiveHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def _send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/stats":
            conn = get_conn()
            rows = conn.execute(
                """
                SELECT doc_series,
                       COUNT(*) AS total_pages,
                       SUM(CASE WHEN ocr_status='extracted' THEN 1 ELSE 0 END) AS extracted_pages,
                       SUM(CASE WHEN ocr_status='curated' THEN 1 ELSE 0 END) AS curated_pages,
                       SUM(CASE WHEN ocr_status='ocr_needed' THEN 1 ELSE 0 END) AS ocr_needed_pages,
                       SUM(has_korea_kw) AS korea_pages
                FROM pages GROUP BY doc_series ORDER BY total_pages DESC
                """
            ).fetchall()
            conn.close()
            self._send_json({"stats": [dict(r) for r in rows]})
            return

        if parsed.path == "/api/search":
            qs = urllib.parse.parse_qs(parsed.query)
            q = (qs.get("q", [""])[0] or "").strip()
            doc = (qs.get("doc", ["ALL"])[0] or "ALL").strip()
            volume = (qs.get("volume", ["ALL"])[0] or "ALL").strip()
            page = (qs.get("page", [""])[0] or "").strip()
            status = (qs.get("status", ["ALL"])[0] or "ALL").strip()
            korea_only = qs.get("korea_only", ["0"])[0] == "1"
            limit = min(int(qs.get("limit", ["40"])[0]), 200)
            offset = max(int(qs.get("offset", ["0"])[0]), 0)

            conn = get_conn()
            where = ["1=1"]
            params = []
            if doc != "ALL":
                where.append("p.doc_series = ?")
                params.append(doc)
            if volume != "ALL":
                where.append("p.volume = ?")
                params.append(volume)
            if page:
                where.append("(CAST(p.pdf_page AS TEXT) = ? OR p.orig_page = ?)")
                params.extend([page, page])
            if status != "ALL":
                where.append("p.ocr_status = ?")
                params.append(status)
            if korea_only:
                where.append("p.has_korea_kw = 1")

            if q:
                # Use FTS5 match
                safe_q = '"' + q.replace('"', '""') + '"'
                sql = f"""
                    SELECT p.id, p.doc_series AS docSeries, p.volume, p.filename,
                           p.pdf_page AS pdfPage, p.orig_page AS origPage,
                           p.pub_date AS pubDate, p.weather, p.ocr_status AS ocrStatus,
                           substr(p.raw_text, 1, 1200) AS rawText,
                           p.ko_translation AS koTranslation, p.char_count AS charCount,
                           p.has_korea_kw AS hasKoreaKw
                    FROM pages_fts f
                    JOIN pages p ON p.id = f.rowid
                    WHERE pages_fts MATCH ? AND {' AND '.join(where)}
                    ORDER BY rank
                    LIMIT ? OFFSET ?
                """
                rows = conn.execute(sql, [safe_q] + params + [limit, offset]).fetchall()
                cnt = conn.execute(
                    f"SELECT COUNT(*) FROM pages_fts f JOIN pages p ON p.id=f.rowid WHERE pages_fts MATCH ? AND {' AND '.join(where)}",
                    [safe_q] + params,
                ).fetchone()[0]
            else:
                sql = f"""
                    SELECT p.id, p.doc_series AS docSeries, p.volume, p.filename,
                           p.pdf_page AS pdfPage, p.orig_page AS origPage,
                           p.pub_date AS pubDate, p.weather, p.ocr_status AS ocrStatus,
                           substr(p.raw_text, 1, 1200) AS rawText,
                           p.ko_translation AS koTranslation, p.char_count AS charCount,
                           p.has_korea_kw AS hasKoreaKw
                    FROM pages p
                    WHERE {' AND '.join(where)}
                    ORDER BY p.doc_series, p.volume, p.pdf_page
                    LIMIT ? OFFSET ?
                """
                rows = conn.execute(sql, params + [limit, offset]).fetchall()
                cnt = conn.execute(
                    f"SELECT COUNT(*) FROM pages p WHERE {' AND '.join(where)}", params
                ).fetchone()[0]

            conn.close()
            self._send_json({"total": cnt, "results": [dict(r) for r in rows]})
            return

        if parsed.path == "/api/page":
            qs = urllib.parse.parse_qs(parsed.query)
            pid = int(qs.get("id", ["0"])[0])
            conn = get_conn()
            row = conn.execute(
                """
                SELECT id, doc_series AS docSeries, volume, filename,
                       pdf_page AS pdfPage, orig_page AS origPage,
                       pub_date AS pubDate, weather, ocr_status AS ocrStatus,
                       raw_text AS rawText, ko_translation AS koTranslation,
                       char_count AS charCount, has_korea_kw AS hasKoreaKw
                FROM pages WHERE id = ?
                """,
                (pid,),
            ).fetchone()
            conn.close()
            if not row:
                self._send_json({"error": "Page not found"}, status=404)
            else:
                self._send_json({"page": dict(row)})
            return

        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/ask":
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            question = (body.get("question") or "").strip()
            query = (body.get("query") or question).strip()
            doc = (body.get("doc") or "ALL").strip()
            top_k = min(int(body.get("topK", 5)), 10)

            conn = get_conn()
            safe_q = '"' + query.replace('"', '""') + '"'
            where = ["pages_fts MATCH ?"]
            params = [safe_q]
            if doc != "ALL":
                where.append("p.doc_series = ?")
                params.append(doc)
            rows = conn.execute(
                f"""
                SELECT p.id, p.doc_series AS docSeries, p.volume, p.filename,
                       p.pdf_page AS pdfPage, p.orig_page AS origPage,
                       p.pub_date AS pubDate, p.weather, p.ocr_status AS ocrStatus,
                       p.raw_text AS rawText, p.ko_translation AS koTranslation
                FROM pages_fts f
                JOIN pages p ON p.id = f.rowid
                WHERE {' AND '.join(where)}
                ORDER BY rank LIMIT ?
                """,
                params + [top_k],
            ).fetchall()
            conn.close()
            pages = [dict(r) for r in rows]
            if not pages:
                self._send_json(
                    {
                        "answer": "검색된 원문 페이지가 없습니다. (원문에 기록 없음)",
                        "sources": [],
                    }
                )
                return
            answer = call_gemini_rag(question, pages)
            self._send_json({"answer": answer, "sources": pages})
            return

        self._send_json({"error": "Not found"}, status=404)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    print(f"Serving archive at http://localhost:{args.port}/1_1520_1.html")
    ThreadingHTTPServer(("0.0.0.0", args.port), ArchiveHandler).serve_forever()
