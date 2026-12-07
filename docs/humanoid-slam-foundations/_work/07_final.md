---
title: 휴머노이드 SLAM 입문 기준 원고 확정 기록
status: final
owner: agent
target_reader: ROS 2와 Python을 다룰 수 있지만 SLAM은 처음인 로봇 개발자
topic: 2D SLAM 원리의 Python 구현과 Unitree G1 EDU 위험 구역 판단 구조
---

# 기준 원고 확정 기록

## 1. 기준 원고의 위치

- 최종 산출물 형식: MkDocs 챕터형 Markdown
- 기준 원고 경로: `docs/humanoid-slam-foundations/`의 `index.md`와 `01`~`07` 챕터 파일
- 기준 원고와 최종 산출물이 같은가: 같다([adr/0001](../../../adr/0001-chapter-body-is-the-canonical-manuscript.md)).

## 2. 확정 목록

- `index.md`
- `01-slam-problem-pose-and-heading.md`
- `02-lidar-and-occupancy-grid.md`
- `03-scan-matching-icp.md`
- `04-pose-graph-and-loop-closure.md`
- `05-localization-in-saved-map.md`
- `06-hazard-zones-and-safe-stop.md`
- `07-g1-edu-system-architecture.md`
- 예제: `examples/` 9개 파일, `tests/test_examples.py`, `requirements.txt`
- 탐색: `.pages`, `docs/.pages`, `docs/index.md`

## 3. 확정 조건 점검

- [x] 학습 목표 8개가 본문과 연습문제에 대응한다(`03_outline.md` 5절 표).
- [x] 기술 검증을 마쳤고 미확인 항목은 `05_review.md` 7절에 구분되어 있다.
- [x] 용어와 표기가 일관적이다. 방향(heading)·진행 방향, 지도 위험 구역·센서 위험, 안전·경고·위반(CLEAR/WARNING/VIOLATION)을 책 전체에서 같은 이름으로 쓴다.
- [x] 새 용어가 설명 없이 먼저 등장하지 않는다(독자 검증 지적 용어 처리, `06_revision.md`).
- [x] 최종 산출물에 내부 작업 메모와 `TODO`, `검증 필요`, `출처 필요` 표시가 없다(검색으로 확인).
- [x] 문서마다 `#` 제목이 하나이고 제목 계층을 건너뛰지 않는다(스크립트로 확인).
- [x] 내부 링크가 대상 `.md` 상대 경로다. 한글 제목 앵커 링크는 쓰지 않는다.
- [x] 코드 블록에 언어 식별자가 있다(스크립트로 확인).
- [x] 참고 자료를 `index.md`의 "참고 자료" 절에 제목·저자·연도·링크로 정리했다.
- [x] OUTPUTS의 책 구조를 따르고, 독자가 실행하는 `examples/`·`tests/`·`requirements.txt`는 adr/0005에 따라 책 폴더 루트에 둔다.

## 4. 확정 시점에 남은 제한

- G1의 `Move` 단위·좌표계, `duration` 의미, `StopMove()`의 균형 유지, `Damp()`·`ZeroTorque()`의 물리 동작, 내장 SLAM 서비스와의 관계는 1차 출처로 확인하지 못해 7장에서 확인 항목으로만 다룬다.
- 7장의 구조는 실제 G1에서 실행하지 않았다. 연산 부하, 주기, LIO 지도의 중력 정렬은 검증하지 않았다.
- 독자 검증(정답을 지운 사본, 검토자 3명)을 반영해 새로 쓴 문제와 문단은 정답을 실행·계산으로 확인했지만, 독립 검토자가 다시 풀어 보지는 않았다(`06_revision.md`).
