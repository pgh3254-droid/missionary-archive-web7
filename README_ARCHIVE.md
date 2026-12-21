# 내한선교사 전문 검색형 페이지 아카이브 패키지

## 구성 파일
1. `1_1520_1.html` — 기존 내한선교사 아카이브(2,059명 선교사·1,111건 1차 사료·지도·3축 연계도·화보·가계도) + **전문 검색(페이지 DB) 탭** 통합 웹앱
2. `page_archive.db` — 전체 **325개 PDF · 23,614페이지**를 `문헌명 / 권 / PDF 쪽수 / 원문 면수 / 발행일 / 날씨 / 원문 / 번역문 / 판독상태` 단위로 인덱싱한 SQLite FTS5 데이터베이스
3. `data_splits/*.json` — 문헌별 분할 JSON 파일 (웹앱 내 `분할 JSON 불러오기` 기능으로 브라우저에 직접 로드 가능)
   - `manifest.json`
   - `mecs_minutes_pages.json` (3,588쪽)
   - `wmc_pages.json` (4,002쪽)
   - `wfms_pages.json` (1,908쪽)
   - `whms_pages.json` (1,454쪽)
   - `wma_pages.json` (3,233쪽)
   - `korea_magazine_pages.json` (1,352쪽)
   - `sm30_pages.json` (570쪽)
   - `kidok_sinbo_pages.json` (7,507쪽)
4. `server.py` — 로컬 전문 검색 및 AI 질의응답 백엔드 서버
5. `batch_ocr_pipeline.py` — 『기독신보』 세로쓰기·국한문 영인본 등 `ocr_needed` 페이지 일괄 비전 OCR/번역 파이프라인

## 실행 방법
```bash
# 1) 검색 서버 실행 (SQLite FTS5 전문 검색)
python3 server.py --port 8080

# 2) API 키 없이도 원문 조회 및 채팅창 복사·해석 요청이 바로 동작합니다.
# (선택) 로컬 서버에서 자동 AI 응답까지 원할 경우에만 GEMINI_API_KEY를 설정하세요.

# 3) 『기독신보』 등 스캔 영인본 일괄 비전 OCR 실행 시
python3 batch_ocr_pipeline.py --pdf-dir /path/to/pdfs --series "기독신보" --limit 50
```

## 환각 방지 원칙 ("기록 없음" 처리)
- 원문 텍스트에 없는 **원문 면수(`orig_page`)**, **발행일(`pub_date`)**, **날씨(`weather`)**는 절대 추정하지 않고 **`기록 없음`**으로 저장·표시합니다.
- 스캔 영인본(`ocr_needed`)은 판독 완료 전까지 **`OCR/비전 판독 대기`** 상태로 구분됩니다.
