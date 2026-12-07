---
title: 휴머노이드 SLAM 입문 조사
status: final
owner: agent
target_reader: ROS 2와 Python을 다룰 수 있지만 SLAM은 처음인 로봇 개발자
topic: 2D SLAM 원리의 Python 구현과 Unitree G1 EDU 위험 구역 판단 구조
---

# 조사 기록

확인 날짜는 모두 2026-12-07이다. "1차"는 표준·논문·공식 저장소 소스, "2차"는 그 밖의 신뢰할 수 있는 요약이다.

## 1. 알고리즘과 개념

| 주장 | 출처 | 등급 | 적용 조건 |
|---|---|---|---|
| SLAM은 지도와 그 지도 위의 자세를 동시에 추정하는 문제다 | Durrant-Whyte & Bailey, "Simultaneous localization and mapping: part I", IEEE RAM 13(2):99–110, 2006, DOI 10.1109/MRA.2006.1638022 | 1차 | |
| 현대 SLAM은 프런트엔드(데이터 연관·정합)와 백엔드(그래프 최적화)로 나뉜다 | Cadena 외, "Past, Present, and Future of SLAM", IEEE T-RO 32(6):1309–1332, 2016, DOI 10.1109/TRO.2016.2624754 | 1차 | |
| 점유 격자 | Elfes, "Using occupancy grids for mobile robot perception and navigation", Computer 22(6):46–57, 1989, DOI 10.1109/2.30720 | 1차 | |
| log-odds 갱신, 역센서 모형 | Thrun·Burgard·Fox, Probabilistic Robotics, MIT Press 2005, 9장(Occupancy Grid Mapping) | 1차 | 절·표 번호는 확인하지 못해 본문에는 장 번호만 쓴다 |
| 격자 직선 알고리즘 | Bresenham, IBM Systems Journal 4(1):25–30, 1965, DOI 10.1147/sj.41.0025 | 1차 | |
| ICP | Besl & McKay, IEEE TPAMI 14(2):239–256, 1992, DOI 10.1109/34.121791 | 1차 | |
| SVD 최소제곱 강체 정합과 반사 보정 | Arun·Huang·Blostein, IEEE TPAMI PAMI-9(5):698–700, 1987, DOI 10.1109/TPAMI.1987.4767965 | 1차 | det(R)<0 처리 |
| 포즈 그래프 오차·자코비안·가우스-뉴턴, 첫 자세 고정 | Grisetti·Kümmerle·Stachniss·Burgard, "A Tutorial on Graph-Based SLAM", IEEE ITS Magazine 2(4):31–43, 2010, DOI 10.1109/MITS.2010.939925 | 1차 | SE(2) 식. 자코비안은 수치 미분과 대조했다(시험 `test_jacobians_match_finite_differences`) |
| 몬테카를로 위치 추정 | Dellaert·Fox·Burgard·Thrun, ICRA 1999 vol. 2, pp. 1322–1328, DOI 10.1109/ROBOT.1999.772544 | 1차 | |
| 파티클 필터, 저분산 리샘플링, 우도장 모형 | Probabilistic Robotics 4장(Nonparametric Filters), 6장(측정 모형), 8장(Grid and Monte Carlo Localization) | 1차 | 표 번호 미확인. 장 번호만 쓴다 |
| 정지 범주 0/1/2(전원 즉시 차단 / 정지 후 차단 / 전원 유지 정지) | IEC 60204-1의 정의를 요약한 Schneider Electric FAQ FA122781, Universal Robots 매뉴얼 | 2차 | 표준 원문 문구·조항 번호는 미확인. 본문에는 "IEC 60204-1의 정지 범주"라는 개념만 쓰고 조항을 인용하지 않는다 |

## 2. ROS 2 관례와 소프트웨어

| 주장 | 출처 | 등급 | 적용 조건 |
|---|---|---|---|
| map·odom·base_link 정의. odom은 연속이지만 무한히 표류하고, map은 표류가 작지만 불연속으로 뛸 수 있다. 위치 추정기는 map→odom을 발행한다 | REP 105 (ros-infrastructure/rep 저장소 rep-0105.rst) | 1차 | ros.org 렌더링 페이지는 봇 차단으로 원본 rst를 읽었다 |
| x 앞, y 왼쪽, z 위, 오른손 좌표계, 단위 m·rad, yaw는 반시계로 증가 | REP 103 (rep-0103.rst) | 1차 | |
| FAST-LIO2: 반복 칼만 필터, 원시 점을 지도에 직접 정합, ikd-Tree, IMU 역전파로 스캔 내 움직임 보정, 루프 클로저 없음 | Xu·Cai·He·Lin·Zhang, IEEE T-RO 38(4):2053–2073, 2022, DOI 10.1109/TRO.2022.3141876, arXiv:2107.06829 | 1차 | 논문 VI.C절이 "odometry without any loop detection or correction"이라고 밝힌다 |
| hku-mars/FAST_LIO 저장소에 `ROS2` 브랜치가 있고 외부 기여자가 유지보수한다. Humble 권장, `config/mid360.yaml` 존재 | github.com/hku-mars/FAST_LIO | 1차 | |
| FAST_LIO의 LiDAR–IMU 외부 파라미터는 설정 파일 `mapping` 아래 `extrinsic_T`, `extrinsic_R`(회전 행렬만 지원)이고, "IMU 몸체 좌표계에서 본 LiDAR의 자세"로 정의된다. 온라인 추정 여부는 `extrinsic_est_en` | FAST_LIO README 3.2절, `config/mid360.yaml`(main 브랜치) | 1차 | ROS2 브랜치 설정 파일은 열지 않았다. 본문에는 항목 이름과 정의만 쓴다 |
| 사전 점군 지도 위치 추정: FAST-LIO 오도메트리 + 저주파 전역 ICP, 초기 자세를 RViz로 입력, map→odom 발행 | HViktorTsoi/FAST_LIO_LOCALIZATION, deepglint/FAST_LIO_LOCALIZATION_HUMANOID | 1차(저장소) | 커뮤니티 패키지. deepglint는 G1·MID-360 대상, Humble 브랜치 존재. 본문에서는 "이런 구조의 공개 패키지가 있다"로만 쓴다 |
| slam_toolbox: 2D 포즈 그래프, 스캔 정합, 루프 클로저, localization 모드 | github.com/SteveMacenski/slam_toolbox | 1차 | |
| pointcloud_to_laserscan: 높이 범위로 자른 점군을 LaserScan으로 투영 | github.com/ros-perception/pointcloud_to_laserscan | 1차 | |
| Nav2 Keepout Filter: filter mask 이미지로 금지 구역 지정, costmap_filter_info_server와 별도 map_server 필요 | docs.nav2.org (rolling) keepout 튜토리얼·설정 문서 | 1차 | 배포판별 공식 지원표가 없어 본문에는 도입 배포판을 쓰지 않는다 |
| Nav2 Collision Monitor: 로봇 기준 다각형 영역에 점이 들어오면 stop/slowdown/approach(+limit) 동작, 실시간 안전 인증이 아니라고 명시 | docs.nav2.org (rolling) collision monitor 설정 문서 | 1차 | Humble에는 limit 동작이 없다 |

## 3. Unitree G1 EDU

| 주장 | 출처 | 등급 | 본문 사용 |
|---|---|---|---|
| 공식 사양: 센서 "Depth Camera+3D LiDAR", EDU만 2차 개발 가능, EDU 고성능 연산 모듈 선택 가능, 허리 자유도 G1 1(Z±155°), EDU 1+선택 2(X·Y±30°) | unitree.com/g1 | 1차 | 사용 |
| 머리에 Livox MID-360과 RealSense D435i, 개발 연산 유닛은 Jetson Orin NX 16GB | support.unitree.com G1 developer (검색 색인 발췌) | 2차 | "공식 개발자 문서 기준"으로 쓰되 확인 권고를 붙인다 |
| 23 DoF는 허리 yaw만, 29 DoF는 허리 yaw·roll·pitch(허리 잠금 사양 제외) | unitree_sdk2 `example/g1/low_level/g1_ankle_swing_example.cpp` 106–110행 (커밋 b7fec60) | 1차 | 사용 |
| `rt/lowstate`의 `imu_state`는 골반 IMU, `rt/secondary_imu`는 몸통 IMU | 같은 파일 19–20, 210, 251행 | 1차 | 사용 |
| `IMUState`: quaternion(w,x,y,z), gyroscope rad/s, accelerometer m/s², rpy rad | unitree_ros2 `unitree_hg/msg/IMUState.msg`, unitree_sdk2 `terminations.hpp` 21–26행, `example/state_machine/comm.h` 57–60행 | 1차 | 사용 |
| "가속 운동 중에는 IMU로 계산한 자세가 표류한다" | unitree_sdk2 `comm.h` 62행 주석 | 1차 | 사용. 자력계 유무에 대한 공식 언급은 없으므로 yaw 표류는 "자이로 적분의 일반 성질"로 설명한다 |
| LocoClient: `Move(vx, vy, vyaw[, continous_move])`는 `SetVelocity`(API 7105)를 부르고 지속 시간은 1초 또는 864000초. `StopMove()`는 `SetVelocity(0,0,0)`. `Damp()`는 `SetFsmId(1)`, `ZeroTorque()`는 `SetFsmId(0)` | unitree_sdk2 `include/unitree/robot/g1/loco/g1_loco_client.hpp` 164–245행, `g1_loco_api.hpp` 11·29행; unitree_sdk2_python `g1/loco/g1_loco_client.py` 71–153행 | 1차 | 사용 |
| Move의 단위·기준 좌표계, StopMove가 균형을 유지하는지, FSM 0·1의 물리 동작 | — | 미확인 | 단정하지 않는다. 확인 방법(공식 문서, 저속 시험)을 쓴다 |
| unitree_ros2: Ubuntu 22.04 + Humble 권장, Cyclone DDS 0.10.x, G1 메시지 패키지 `unitree_hg` | unitree_ros2 README 14–16, 47–48행 (커밋 668d1ec) | 1차 | 사용 |
| G1 오도메트리 토픽, 내장 SLAM 서비스 API ID, 내장 SLAM의 LiDAR 독점 여부 | 제3자 미러·다른 모델 문서뿐 | 미확인 | 쓰지 않는다. "내장 서비스가 있으면 같은 센서를 동시에 쓰는지 확인한다"는 점검 항목으로만 남긴다 |
| MID-360: 수평 360°, 수직 −7°~52°, 40 m@10% 반사율, 근거리 사각 0.1 m, 200,000 점/s, 10 Hz, 내장 IMU ICM40609 | livoxtech.com/mid-360/specs | 1차 | 사용 |
| livox_ros_driver2: `extrinsic_parameter`(roll·pitch·yaw 도, x·y·z mm)는 점군에만 적용되고 IMU에는 적용되지 않는다. 출력 형식 `xfer_format`(0 PointCloud2, 1 CustomMsg) | Livox-SDK/livox_ros_driver2 `config/MID360_config.json` 31–37행, `src/comm/pub_handler.cpp` 111–124·345–386행, README 154행 | 1차 | 사용 |
| 어떤 G1의 MID-360은 뒤집혀 장착되어 roll 180° 외부 파라미터와 IMU 회전이 필요하다 | deepglint/FAST_LIO_LOCALIZATION_HUMANOID README | 커뮤니티 | 이 책의 대상 구성(정방향 장착, `01_scope.md` 가정)과 다르다. 7장은 정방향을 전제로 쓰고, 뒤집힌 장착을 전제로 한 공개 패키지 설정을 그대로 쓰지 말라고 경고한다 |
| 정방향 MID-360의 가시 범위: 가장 아래 광선 7° 아래, $z_{\min}(d) = h - d\tan7°$, $d_{\text{floor}} = h/\tan7°$ | Livox 수직 시야 사양과 삼각법 | 1차 + 계산 | $h = 1.2$ m 예시: 바닥 9.8 m부터, 0.65 m에서 1.12 m 아래는 보이지 않음. 센서가 수평이라는 가정 |

## 4. 직접 실험으로 확인한 것

예제는 Python 3.14.8 + numpy 2.5.5와 Python 3.10.22 + numpy 1.21.6에서 실행했고 일곱 스크립트의 출력이 바이트 단위로 같았다.

- 점 대 점 ICP는 이 시뮬레이터의 2° 간격 스캔에서 직진 걸음마다 방향을 평균 −0.088° 치우치게 추정해, 한 바퀴 누적 −8.67°가 된다. 점 대 선 ICP는 −0.032°, 누적 −3.10°, 회전 걸음의 표준편차도 크게 줄고 평균 5~6회 반복으로 수렴한다. 성긴 표본점끼리 짝지을 때 생기는 편향이 원인이다. 3장에서 두 방법을 차례로 다루는 근거다.
- 포즈 그래프(시드 1): 루프 클로저 1개로 위치 RMSE 0.491 m → 0.050 m. 1 m 틀린 루프 클로저를 넣으면 0.524 m로 악화되고 최종 오차 합이 5.0 대신 24.5로 남는다.
- 전체 SLAM(시드 1~5): 최적화 후 위치 RMSE 0.016~0.025 m. ICP 연쇄는 0.10~0.14 m. 시드 1에서는 오도메트리(0.093 m)가 ICP 연쇄(0.130 m)보다 우연히 좋다. 기본 시드는 2로 둔다.
- 전역 MCL 성공률(20개 시드, 40걸음 뒤 위치 오차 < 0.3 m): 파티클 300개 5/20, 1000개 11/20, 3000개 17/20, 10000개 18/20. 대칭 세계 3000개는 10/20. 실패의 상당수는 위치 σ가 0.03~0.07 m인 확신에 찬 오답이다. 측정 모형의 광선 간격과 σ_hit를 바꿔도 성공률은 16~17/20으로 거의 같았다.
- 섬이 방 정중앙이고 장애물이 점대칭 위치에 있는 세계에서는 MCL이 180° 회전한 자세로 수렴한다. 그래서 기본 세계는 섬을 왼쪽으로 치우치게 두고 기둥과 칸막이를 점대칭이 아닌 자리에 둔다. 그래도 기본 세계 3000개 실패 시드(3, 14, 16)는 모두 위치 오차 5.16 m로, 180° 회전 자세와의 혼동이 남아 있다.
- 점 대 선 ICP의 남은 편향은 광선 행진 간격을 10배 줄이거나 거리 잡음을 없애도 누적 −2.6°~−3.4°로 같다. 시뮬레이터 양자화와 잡음은 원인이 아니고, 원인은 확정하지 않았다.
- 틀린 루프 클로저(1 m)의 최종 오차 합: 시드 1 24.5(정상 5.0), 시드 2 5.3(정상 5.3, RMSE 0.134 → 0.591 m), 시드 3 13.6(0.7), 시드 4 8.8(3.8), 시드 5 42.0(4.8), 시드 6 25.6(0.8). 자유도 3에서 P(χ² > 5.0) ≈ 0.17, P(χ² > 24.5) ≈ 2×10⁻⁵.

## 5. 남은 불확실성

- G1의 Move 단위·좌표계와 정지 동작은 본문에서 확인 절차로만 다룬다.
- G1의 LiDAR 토픽 이름과 장착 외부 파라미터는 로봇 펌웨어·구성마다 다를 수 있어 값을 쓰지 않는다.
- 독자가 7장 구조를 실제로 구현할 때의 성능(연산 시간, 주기)은 검증하지 않았다.
