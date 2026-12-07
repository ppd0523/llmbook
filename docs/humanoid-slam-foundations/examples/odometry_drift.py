"""오도메트리만으로 자세를 누적하면 왜 표류하는가 (1장).

같은 경로를 잡음 시드만 바꿔 여러 번 걷게 하고, 출발점으로 돌아왔을 때의 오차를 잰다.
"""

from __future__ import annotations

import argparse
import math

import numpy as np

from pose2d import describe, wrap_angle
from sim_world import integrate, loop_path, make_world, noisy_odometry, render, truth_cells


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=5, help="잡음 시드를 바꿔 반복할 횟수")
    parser.add_argument("--rot-frac", type=float, default=0.05, help="회전량에 비례하는 회전 잡음 비율")
    args = parser.parse_args()

    truth = loop_path()
    length = sum(math.hypot(*(b[:2] - a[:2])) for a, b in zip(truth[:-1], truth[1:]))
    print(f"경로 길이 {length:.1f} m, 자세 {len(truth)}개. 실제로는 출발 자세 {describe(truth[0])}로 돌아온다.\n")
    print(" 시드 | 끝 위치 오차 | 끝 방향 오차")
    for seed in range(args.trials):
        rng = np.random.default_rng(seed)
        odom = integrate(truth[0], noisy_odometry(truth, rng, rot_frac=args.rot_frac))
        pos_err = math.hypot(*(odom[-1][:2] - truth[-1][:2]))
        yaw_err = math.degrees(wrap_angle(odom[-1][2] - truth[-1][2]))
        print(f"  {seed:3d} |   {pos_err:6.2f} m   |  {yaw_err:+7.2f}°")

    world = make_world()
    odom = integrate(truth[0], noisy_odometry(truth, np.random.default_rng(0), rot_frac=args.rot_frac))
    print("\n시드 0의 오도메트리 경로를 실제 방 위에 그린 그림('@'가 오도메트리가 믿는 마지막 위치):")
    print(render(truth_cells(world), world.resolution, odom))


if __name__ == "__main__":
    main()
