---
title: 산출물 검수
status: final
owner: agent
---

# 산출물 검수

MkDocs 책을 `docs/ebpf-foundations/`에 배치했다. 홈 책 목록과 탐색 메뉴의 책 순서를 맞췄다.

잠금 의존성을 설치한 Python 3.12 가상환경에서 `python -m mkdocs build --strict`에 성공했다. 생성된 HTML에서 챕터 여섯 개와 접힌 해설, 웹서버 실습에서 지연 수집 절로 이어지는 링크, 내부 작업 산출물 제외를 확인했다. `git diff --check`도 통과했다. 브라우저 화면 검수와 실제 커널 추적은 하지 않았다.
