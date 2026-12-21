# 내한선교사 아카이브 통합 완결판

내한선교사 인물 사전(1–1520쪽), 1차 사료 DB(KMF · 기독신보 · MECS 연회록 등), 선교사별 저서·서신·보고서를 하나로 통합한 정적 웹앱입니다.

## 포함된 파일
- `index.html`: 별도 서버 없이 브라우저에서 바로 실행되는 단일 HTML 웹앱 (모든 데이터·이미지 내장)
- `.nojekyll`: GitHub Pages에서 정적 파일을 그대로 서빙하기 위한 설정 파일

## GitHub Pages로 배포하여 주소 공유하기
1. GitHub에서 새 저장소(Repository)를 생성합니다. (예: `korea-missionary-archive`)
2. 저장소를 **Public**으로 설정합니다. (무료 계정 기준)
3. 이 압축 파일 안의 `index.html`과 `.nojekyll` 파일을 저장소 최상위(root)에 업로드하고 **Commit changes**를 누릅니다.
4. 저장소 상단의 **Settings → Pages** 메뉴로 이동합니다.
5. **Build and deployment** 아래의 **Source**를 `Deploy from a branch`로 두고, **Branch**를 `main` / `/ (root)`로 선택한 뒤 **Save**를 누릅니다.
6. 약 1–2분 후 아래 주소로 누구나 접속할 수 있습니다:
   `https://<깃허브아이디>.github.io/<저장소이름>/`

## 참고
- 단일 HTML 파일 크기가 약 14MB이므로 최초 접속 시 로딩에 몇 초 정도 걸릴 수 있으며, GitHub 파일 업로드 한도(웹 업로드 25MB, 저장소 단일 파일 100MB) 이내에서 정상 동작합니다.
- 모든 모달(서신·편지, 저서·단행본, 인물 상세, 페이지 뷰어)은 상단 `×` 버튼, 하단 `닫기` 버튼, 배경 클릭, `Esc` 키로 닫을 수 있습니다.
