"""스캔 정합 + 루프 클로저 + 포즈 그래프 최적화로 지도를 만드는 전체 흐름 (4장).

1. 프런트엔드: 연속한 두 스캔을 ICP로 정합해 상대 자세 간선을 만든다. 실패하면 오도메트리를 쓴다.
2. 루프 탐지: 현재 추정 위치 근처에 오래전 자세가 있으면 그 스캔과 ICP를 시도한다.
3. 백엔드: 모든 간선을 만족하도록 포즈 그래프를 최적화한다.
4. 최적화한 자세로 점유 격자 지도를 다시 만든다.
"""

from __future__ import annotations

import argparse
import math

import numpy as np

from icp import icp
from occupancy_grid import build_map, wall_precision
from pose2d import compose, describe, relative
from pose_graph import Edge, odometry_information, optimize, position_rmse
from sim_world import (
    integrate,
    lidar_angles,
    loop_path,
    make_world,
    noisy_odometry,
    render,
    scan_to_points,
    simulate_scan,
)

ICP_INFORMATION = np.diag([1 / 0.02**2, 1 / 0.02**2, 1 / math.radians(0.5) ** 2])


def accepted(result, max_rmse: float, min_inliers: float) -> bool:
    return result.rmse < max_rmse and result.inlier_ratio > min_inliers


def run_slam(points, motions, start, loop_radius=1.0, min_gap=20, use_loops=True):
    """(최적화 전 자세, 최적화 후 자세, 간선 목록, 루프 클로저 수)를 돌려준다."""
    edges, estimate, loops = [], [start], 0
    for k in range(1, len(points)):
        guess = motions[k - 1]
        res = icp(points[k], points[k - 1], guess)
        if accepted(res, max_rmse=0.10, min_inliers=0.80):
            edges.append(Edge(k - 1, k, res.pose, ICP_INFORMATION))
        else:
            edges.append(Edge(k - 1, k, guess, odometry_information(guess)))
        estimate.append(compose(estimate[-1], edges[-1].measurement))

        if not use_loops or k < min_gap:
            continue
        # 가장 가까운 오래된 자세 하나만 후보로 삼는다.
        old = np.array(estimate[: k - min_gap + 1])
        dist = np.hypot(old[:, 0] - estimate[k][0], old[:, 1] - estimate[k][1])
        j = int(dist.argmin())
        if dist[j] > loop_radius:
            continue
        res = icp(points[k], points[j], relative(estimate[j], estimate[k]))
        # 루프 클로저는 틀리면 지도 전체를 망치므로 연속 정합보다 엄격하게 받아들인다.
        if accepted(res, max_rmse=0.08, min_inliers=0.90):
            edges.append(Edge(j, k, res.pose, ICP_INFORMATION))
            loops += 1
    optimized, _ = optimize(estimate, edges)
    return np.array(estimate), optimized, edges, loops


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2)
    parser.add_argument("--no-loop", action="store_true", help="루프 탐지를 끈다")
    args = parser.parse_args()

    rng = np.random.default_rng(args.seed)
    world, truth = make_world(), loop_path()
    angles, max_range = lidar_angles(), 8.0
    scans = [simulate_scan(world, p, angles, rng, max_range=max_range) for p in truth]
    points = [scan_to_points(s, angles) for s in scans]
    motions = noisy_odometry(truth, rng)
    odom = np.array(integrate(truth[0], motions))

    chained, optimized, edges, loops = run_slam(points, motions, truth[0], use_loops=not args.no_loop)
    print(f"자세 {len(truth)}개, 간선 {len(edges)}개, 받아들인 루프 클로저 {loops}개\n")
    print(f"{'자세 출처':16s} | 위치 RMSE | 끝 위치 오차 | 끝 방향 오차 | 벽 정밀도")
    for label, est in [("오도메트리만", odom), ("ICP 연쇄", chained), ("포즈 그래프 최적화", optimized)]:
        cells = build_map(world, est, scans, angles, max_range).cells()
        end = math.hypot(*(est[-1][:2] - truth[-1][:2]))
        yaw = math.degrees(abs(relative(truth[-1], est[-1])[2]))
        print(f"{label:16s} |  {position_rmse(est, truth):.3f} m  |   {end:.3f} m    |   {yaw:5.2f}°    | "
              f"{wall_precision(world, cells):.1%}")

    print("\n추정한 마지막 자세:", describe(optimized[-1]))
    print("실제 마지막 자세  :", describe(truth[-1]))
    print("\n최적화한 자세로 만든 지도:")
    print(render(build_map(world, optimized, scans, angles, max_range).cells(), world.resolution, optimized))


if __name__ == "__main__":
    main()
