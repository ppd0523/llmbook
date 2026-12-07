---
title: 휴머노이드 SLAM 입문 산출물 검수
status: final
owner: agent
target_reader: ROS 2와 Python을 다룰 수 있지만 SLAM은 처음인 로봇 개발자
topic: 2D SLAM 원리의 Python 구현과 Unitree G1 EDU 위험 구역 판단 구조
---

# 최종 산출물 구성과 검수

## 1. 최종 산출물 계획

- 기준 원고 Markdown: `docs/humanoid-slam-foundations/index.md`, `01`~`07` 챕터
- 최종 산출물 형식: MkDocs 챕터형 Markdown
- 최종 산출물 경로: `docs/humanoid-slam-foundations/`
- MkDocs 책 폴더명: `humanoid-slam-foundations`
- 챕터 파일명 규칙: `NN-<chapter-slug>.md`, 책 폴더 바로 아래
- 보조 산출물: 예제 `examples/`, 자체 검사 `tests/`, `requirements.txt`
- 구성 도구: MkDocs 1.6.1, mkdocs-material 9.7.6, mkdocs-awesome-pages-plugin 2.10.1(저장소 `requirements.txt` 고정 버전)
- 구성 명령: 저장소 루트에서 `python -m mkdocs build --strict`
- 출판 변환(PDF 등): 범위 밖

## 2. 산출 결과

| 형식 | 파일 | 상태 | 비고 |
|---|---|---|---|
| Chapter Markdown | `index.md`, 챕터 7개 | 완료 | strict 빌드 통과 |
| 게시 사이트 | `site/humanoid-slam-foundations/` | 빌드 확인 | 직접 편집하지 않음 |
| 예제 | `examples/` 9개, `tests/test_examples.py` | 완료 | Python 3.14 + numpy 2.5.5, Python 3.10 + numpy 1.21.6에서 실행 |

## 3. 공통 검수

- [x] `01_scope.md`의 최종 산출물 형식·경로와 실제 결과가 일치한다.
- [x] 책 폴더 루트에서 `index.md`와 챕터 파일이 바로 식별된다.
- [x] 단계 파일은 `_work/` 아래에만 있고, `mkdocs.yml`의 `exclude_docs`로 게시에서 제외된다(빌드 결과에 `_work`가 없음을 확인).
- [x] 최종 산출물에 내부 메모와 금지 표시가 없다.
- [x] 제목 계층이 유지되고 목차가 생성된다.
- [x] 내부 링크가 strict 빌드에서 경고 없이 해석된다. 외부 링크는 `index.md` 참고 자료와 본문 인용 위치에 있으며 2026-12-07에 출처 조사로 확인했다.
- [x] 탐색 등록: `docs/.pages`에 책 순서를 `humanoid-balance-and-whole-body-ik` 다음으로 넣고, `docs/index.md` 책 목록의 같은 위치에 넣었으며, 책 `.pages`에 표시 이름 "휴머노이드 SLAM 입문"을 두었다.

## 4. 렌더링 검수

빌드한 HTML을 스크립트로 검사했다.

| 페이지 | 수식 요소 | 접힌 정답 | 경고 상자 | 표 |
|---|---:|---:|---:|---:|
| index | 0 | 0 | 1 | 2 |
| 01 | 125 | 1 | 0 | 4 |
| 02 | 61 | 1 | 0 | 3 |
| 03 | 69 | 1 | 0 | 1 |
| 04 | 114 | 1 | 0 | 0 |
| 05 | 62 | 1 | 0 | 1 |
| 06 | 93 | 1 | 1 | 4 |
| 07 | 34 | 1 | 1 | 7 |

- 변환되지 않은 `$$`나 `??? note` 흔적이 HTML에 없다.
- 예제 파일 링크(`examples/*.py`)가 빌드 결과의 파일을 가리킨다.
- 브라우저로 화면을 직접 검수하지는 않았다. 수식의 실제 조판, 넓은 표와 긴 문자 그림의 모바일 가독성은 확인하지 않았다.

## 5. 예제 검수

- `python -m unittest discover -s tests`: 15개 통과(두 환경).
- 본문의 명령-출력 쌍 12개와 부분 발췌 문자 그림이 실제 실행 출력과 글자 단위로 일치한다(대조 스크립트).
- 일곱 예제의 출력이 두 Python·numpy 환경에서 바이트 단위로 같다.
- `git diff --check`(새 파일 포함): 줄 끝 공백 없음.
