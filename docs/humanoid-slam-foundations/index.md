---
title: 휴머노이드 SLAM 입문
baseline: Python 3.10+, numpy 1.21+ (Python 3.14 + numpy 2.5.5에서도 같은 출력 확인)
---

# 휴머노이드 SLAM 입문: 지도, 위치·방향 추정과 위험 구역 판단

이 책은 ROS 2와 Python을 다룰 수 있지만 SLAM은 처음인 개발자를 위한 입문서다. 목표 기능은 Unitree G1 EDU 휴머노이드가 작업 공간의 지도를 만들고, 그 지도 위에서 자기 위치와 바라보는 방향을 추정하고, 위험 구역에 들어서면 빠져나오거나 멈춰서 다음 명령을 기다리게 하는 것이다.

원리는 2D로 배운다. 지도 작성, 스캔 정합, 포즈 그래프 최적화, 파티클 필터 위치 추정, 안전 감시기를 numpy만으로 직접 구현하고, 로봇 없이 PC에서 실행해 결과를 확인한다. 마지막 장에서는 같은 구조를 G1 EDU의 센서, 좌표계, ROS 2 노드, 보행 명령 인터페이스에 연결하는 방법을 이론으로 설명한다. 실제 로봇 실습은 다루지 않는다.

## 선행지식

- Python 함수·클래스, numpy 배열의 인덱싱과 벡터 연산
- ROS 2의 노드, 토픽, 메시지, tf2를 써 본 경험
- 삼각함수(sin, cos, atan2), 벡터와 행렬 곱

SLAM, 확률적 추정, 최적화는 처음이라고 가정하고 필요한 만큼 본문에서 설명한다. 2D 회전과 자세 합성은 1장에서 직접 다룬다. 3D 회전을 깊이 알고 싶다면 [로보틱스 기구학 기초](../robotics-kinematics-foundations/index.md)를 함께 본다.

## 이 책을 마치면

- 2D 자세를 합성·역변환하고, quaternion에서 yaw를 꺼내고, map·odom·base_link 좌표계를 구분할 수 있다.
- LiDAR 스캔으로 점유 격자 지도를 만들고, ICP로 두 스캔 사이의 움직임을 추정할 수 있다.
- 포즈 그래프와 루프 클로저로 누적 오차를 되돌리고, 틀린 루프 클로저의 위험을 설명할 수 있다.
- 파티클 필터로 저장한 지도 위의 위치와 방향을 추정하고, 그 불확실성을 보고할 수 있다.
- 발자국과 위치 불확실성을 반영해 위험 구역 진입을 판정하고, 정지·이탈·대기 상태 기계를 설계할 수 있다.
- G1 EDU에서 센서부터 보행 명령까지의 구조도를 그리고, 적용 전에 확인할 항목을 정할 수 있다.

## 목차

| 장 | 학습 대상 | 완료 기준 | 권장 시간 |
|---:|---|---|---|
| 1 | [SLAM이 푸는 문제: 위치, 방향, 좌표계](./01-slam-problem-pose-and-heading.md) | 자세를 합성·역변환하고 오도메트리가 표류하는 이유를 설명한다. | 3–4시간 |
| 2 | [LiDAR 측정과 점유 격자 지도](./02-lidar-and-occupancy-grid.md) | 광선 하나의 칸별 증거를 판정하고 log-odds로 지도를 갱신한다. | 3–4시간 |
| 3 | [스캔 정합: 두 스캔으로 움직임 구하기](./03-scan-matching-icp.md) | ICP를 실행하고 초기 추정·퇴화로 인한 실패를 진단한다. | 4–5시간 |
| 4 | [포즈 그래프와 루프 클로저](./04-pose-graph-and-loop-closure.md) | 포즈 그래프를 최적화해 누적 오차를 되돌리고 루프 클로저를 검증한다. | 6–8시간 |
| 5 | [저장한 지도에서 위치와 방향 추정하기](./05-localization-in-saved-map.md) | 파티클 필터로 위치·방향과 불확실성을 추정하고 확신에 찬 오답을 식별한다. | 5–6시간 |
| 6 | [위험 구역 판단과 안전 정지](./06-hazard-zones-and-safe-stop.md) | 여유 거리와 방향으로 구역 진입을 판정하고 정지·이탈·대기 상태 기계를 설계한다. | 5–6시간 |
| 7 | [G1 EDU에 적용하는 시스템 구조](./07-g1-edu-system-architecture.md) | G1 EDU용 위험 구역 감시 설계서를 쓴다. | 4–6시간 |

!!! tip "학습 순서"
    1~4장은 지도를 만드는 과정(지도 작성 모드), 5~6장은 만든 지도를 쓰는 과정(운용 모드)이다. 5장은 2장의 지도 개념만 있으면 읽을 수 있지만, "SLAM이 만든 지도를 쓴다"는 흐름을 위해 4장 뒤에 두었다. 7장은 앞 장을 모두 마친 뒤 읽는다.

## 예제

예제 프로젝트 루트는 이 책의 폴더(저장소의 `docs/humanoid-slam-foundations/`)이고, `requirements.txt`, `examples/`, `tests/`가 있다. 준비 방법은 [1장의 예제 준비](./01-slam-problem-pose-and-heading.md)를 따른다. 모든 예제는 난수 시드를 고정해 본문과 같은 출력을 낸다.

| 파일 | 장 | 내용 |
|---|---|---|
| [`examples/pose2d.py`](./examples/pose2d.py) | 1 | 자세 합성·역변환, 각도 접기, quaternion→yaw |
| [`examples/odometry_drift.py`](./examples/odometry_drift.py) | 1 | 오도메트리 누적 표류 |
| [`examples/sim_world.py`](./examples/sim_world.py) | 공통 | 격자 세계, 경로, 가상 LiDAR, 오도메트리 잡음, 문자 그림 |
| [`examples/occupancy_grid.py`](./examples/occupancy_grid.py) | 2 | log-odds 점유 격자 |
| [`examples/icp.py`](./examples/icp.py) | 3 | 점 대 점·점 대 선 ICP |
| [`examples/pose_graph.py`](./examples/pose_graph.py) | 4 | 가우스-뉴턴 포즈 그래프 최적화 |
| [`examples/slam_demo.py`](./examples/slam_demo.py) | 4 | ICP + 루프 클로저 + 최적화 전체 흐름 |
| [`examples/mcl.py`](./examples/mcl.py) | 5 | 몬테카를로 위치 추정 |
| [`examples/safety_monitor.py`](./examples/safety_monitor.py) | 6 | 위험 구역·센서 위험 안전 감시기 |
| [`tests/test_examples.py`](./tests/test_examples.py) | 전체 | 핵심 계산 자체 검사 |

## 다루지 않는 것

- 실제 G1 로봇에서의 설치·배선·실습
- 3D SLAM 알고리즘의 구현(원리와 역할만 7장에서 설명한다)
- 시각 SLAM, 학습 기반 인지, 경로 계획, 보행·균형 제어
- 기능 안전 인증 요구사항

휴머노이드의 보행 균형 자체는 [휴머노이드 전신 역기구학과 동적 균형](../humanoid-balance-and-whole-body-ik/index.md)에서 다룬다.

## 참고 자료

본문에서 (저자, 연도)로 언급한 자료다. 소프트웨어와 제품 자료는 2026-12-07에 확인했다.

교재와 논문:

- S. Thrun, W. Burgard, D. Fox, *Probabilistic Robotics*, MIT Press, 2005. 4장(비모수 필터), 6장(측정 모형), 8장(격자·몬테카를로 위치 추정), 9장(점유 격자 지도).
- H. Durrant-Whyte, T. Bailey, "Simultaneous localization and mapping: part I," *IEEE Robotics & Automation Magazine*, 13(2), 2006. [doi:10.1109/MRA.2006.1638022](https://doi.org/10.1109/MRA.2006.1638022)
- C. Cadena 외, "Past, Present, and Future of Simultaneous Localization and Mapping: Toward the Robust-Perception Age," *IEEE Transactions on Robotics*, 32(6), 2016. [doi:10.1109/TRO.2016.2624754](https://doi.org/10.1109/TRO.2016.2624754)
- A. Elfes, "Using occupancy grids for mobile robot perception and navigation," *Computer*, 22(6), 1989. [doi:10.1109/2.30720](https://doi.org/10.1109/2.30720)
- J. E. Bresenham, "Algorithm for computer control of a digital plotter," *IBM Systems Journal*, 4(1), 1965. [doi:10.1147/sj.41.0025](https://doi.org/10.1147/sj.41.0025)
- P. J. Besl, N. D. McKay, "A method for registration of 3-D shapes," *IEEE TPAMI*, 14(2), 1992. [doi:10.1109/34.121791](https://doi.org/10.1109/34.121791)
- K. S. Arun, T. S. Huang, S. D. Blostein, "Least-Squares Fitting of Two 3-D Point Sets," *IEEE TPAMI*, PAMI-9(5), 1987. [doi:10.1109/TPAMI.1987.4767965](https://doi.org/10.1109/TPAMI.1987.4767965)
- G. Grisetti, R. Kümmerle, C. Stachniss, W. Burgard, "A Tutorial on Graph-Based SLAM," *IEEE Intelligent Transportation Systems Magazine*, 2(4), 2010. [doi:10.1109/MITS.2010.939925](https://doi.org/10.1109/MITS.2010.939925)
- F. Dellaert, D. Fox, W. Burgard, S. Thrun, "Monte Carlo localization for mobile robots," *ICRA*, 1999. [doi:10.1109/ROBOT.1999.772544](https://doi.org/10.1109/ROBOT.1999.772544)
- W. Xu, Y. Cai, D. He, J. Lin, F. Zhang, "FAST-LIO2: Fast Direct LiDAR-Inertial Odometry," *IEEE Transactions on Robotics*, 38(4), 2022. [doi:10.1109/TRO.2022.3141876](https://doi.org/10.1109/TRO.2022.3141876)

ROS 관례와 소프트웨어:

- [REP 105: Coordinate Frames for Mobile Platforms](https://www.ros.org/reps/rep-0105.html), [REP 103: Standard Units of Measure and Coordinate Conventions](https://www.ros.org/reps/rep-0103.html)
- [Nav2 AMCL 설정](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/others/configuring_amcl/), [Keepout Filter 튜토리얼](https://docs.nav2.org/rolling/tutorials/general_tutorials/navigation2_with_keepout_filter/navigation2_with_keepout_filter/), [Collision Monitor 설정](https://docs.nav2.org/rolling/configuration_and_development/configuration_guide/core_servers/collision_monitor/configuring_collision_monitor_node/)
- [slam_toolbox](https://github.com/SteveMacenski/slam_toolbox), [pointcloud_to_laserscan](https://github.com/ros-perception/pointcloud_to_laserscan)
- [hku-mars/FAST_LIO](https://github.com/hku-mars/FAST_LIO), [HViktorTsoi/FAST_LIO_LOCALIZATION](https://github.com/HViktorTsoi/FAST_LIO_LOCALIZATION), [deepglint/FAST_LIO_LOCALIZATION_HUMANOID](https://github.com/deepglint/FAST_LIO_LOCALIZATION_HUMANOID)

Unitree G1과 센서:

- [Unitree G1 공식 사양](https://www.unitree.com/g1), [Unitree 개발자 문서](https://support.unitree.com/home/en/G1_developer)
- [unitree_sdk2](https://github.com/unitreerobotics/unitree_sdk2), [unitree_sdk2_python](https://github.com/unitreerobotics/unitree_sdk2_python), [unitree_ros2](https://github.com/unitreerobotics/unitree_ros2)
- [Livox MID-360 사양](https://www.livoxtech.com/mid-360/specs), [livox_ros_driver2](https://github.com/Livox-SDK/livox_ros_driver2)

안전:

- IEC 60204-1의 정지 범주 요약: [Schneider Electric FAQ](https://www.se.com/us/en/faqs/FA122781), [Universal Robots 매뉴얼의 정지 범주](https://www.universal-robots.com/manuals/EN/HTML/SW10_7/Content/prod-usr-man/complianceUR30/stop_categories_UR20_en.htm)

[1장: SLAM이 푸는 문제: 위치, 방향, 좌표계 →](./01-slam-problem-pose-and-heading.md)
