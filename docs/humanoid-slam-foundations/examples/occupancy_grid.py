"""알려진 자세에서 LiDAR 스캔으로 점유 격자 지도를 만든다 (2장).

--poses true 는 실제 자세, --poses odom 은 표류한 오도메트리 자세를 쓴다.
"""

from __future__ import annotations

import argparse
import math

import numpy as np

from sim_world import (
    FREE,
    OCCUPIED,
    UNKNOWN,
    integrate,
    lidar_angles,
    loop_path,
    make_world,
    noisy_odometry,
    render,
    simulate_scan,
)


def logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def bresenham(r0: int, c0: int, r1: int, c1: int) -> list[tuple[int, int]]:
    """두 칸을 잇는 직선이 지나는 칸 목록. 시작과 끝 칸을 포함한다."""
    cells = []
    dr, dc = abs(r1 - r0), abs(c1 - c0)
    sr, sc = (1 if r1 > r0 else -1), (1 if c1 > c0 else -1)
    err = dc - dr
    r, c = r0, c0
    while True:
        cells.append((r, c))
        if (r, c) == (r1, c1):
            return cells
        e2 = 2 * err
        if e2 > -dr:
            err -= dr
            c += sc
        if e2 < dc:
            err += dc
            r += sr


class OccupancyGrid:
    def __init__(self, shape, resolution, p_hit=0.7, p_miss=0.4, l_min=-4.0, l_max=4.0):
        self.log_odds = np.zeros(shape)  # 0 = 확률 0.5, 아직 모름
        self.resolution = resolution
        self.l_hit, self.l_miss = logit(p_hit), logit(p_miss)
        self.l_min, self.l_max = l_min, l_max

    def _cell(self, x: float, y: float) -> tuple[int, int]:
        return math.floor(y / self.resolution), math.floor(x / self.resolution)

    def _inside(self, r: int, c: int) -> bool:
        return 0 <= r < self.log_odds.shape[0] and 0 <= c < self.log_odds.shape[1]

    def update(self, p: np.ndarray, ranges: np.ndarray, angles: np.ndarray, max_range: float) -> None:
        r0, c0 = self._cell(p[0], p[1])
        for rng, ang in zip(ranges, angles):
            hit = np.isfinite(rng) and rng < max_range
            d = rng if hit else max_range
            r1, c1 = self._cell(p[0] + d * math.cos(p[2] + ang), p[1] + d * math.sin(p[2] + ang))
            ray = bresenham(r0, c0, r1, c1)
            for r, c in ray[:-1]:  # 광선이 지나간 칸은 비어 있다는 증거
                if self._inside(r, c):
                    self.log_odds[r, c] += self.l_miss
            if self._inside(r1, c1):  # 끝 칸은 벽이면 점유, 최대 거리면 빈 칸 증거
                self.log_odds[r1, c1] += self.l_hit if hit else self.l_miss
        np.clip(self.log_odds, self.l_min, self.l_max, out=self.log_odds)

    def probability(self) -> np.ndarray:
        return 1.0 - 1.0 / (1.0 + np.exp(self.log_odds))

    def cells(self, occupied_above: float = 0.65, free_below: float = 0.35) -> np.ndarray:
        prob = self.probability()
        out = np.full(prob.shape, UNKNOWN)
        out[prob > occupied_above] = OCCUPIED
        out[prob < free_below] = FREE
        return out


def build_map(world, poses, scans, angles, max_range):
    grid = OccupancyGrid(world.shape, world.resolution)
    for p, ranges in zip(poses, scans):
        grid.update(p, ranges, angles, max_range)
    return grid


def wall_precision(world, cells: np.ndarray) -> float:
    """지도가 점유라고 한 칸 중 실제 벽(한 칸 여유 포함)에 해당하는 비율."""
    truth = world.occupied
    near = truth.copy()
    near[1:, :] |= truth[:-1, :]
    near[:-1, :] |= truth[1:, :]
    near[:, 1:] |= truth[:, :-1]
    near[:, :-1] |= truth[:, 1:]
    occupied = cells == OCCUPIED
    return float((occupied & near).sum() / max(occupied.sum(), 1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--poses", choices=["true", "odom"], default="true", help="지도 작성에 쓸 자세")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    print("한 칸의 log-odds 변화 (p_hit=0.7, p_miss=0.4):")
    grid = OccupancyGrid((1, 1), 1.0)
    l = 0.0
    for event in ["hit", "hit", "miss"]:
        l += grid.l_hit if event == "hit" else grid.l_miss
        print(f"  {event:4s} → l = {l:+.3f}, p = {1 - 1 / (1 + math.exp(l)):.3f}")

    rng = np.random.default_rng(args.seed)
    world, truth = make_world(), loop_path()
    angles, max_range = lidar_angles(), 8.0
    scans = [simulate_scan(world, p, angles, rng, max_range=max_range) for p in truth]
    poses = truth if args.poses == "true" else integrate(truth[0], noisy_odometry(truth, rng))

    grid = build_map(world, poses, scans, angles, max_range)
    cells = grid.cells()
    counts = {name: int((cells == v).sum()) for name, v in [("점유", OCCUPIED), ("빈 칸", FREE), ("미지", UNKNOWN)]}
    print(f"\n자세 출처: {args.poses}, 칸 수: {counts}, 벽 정밀도: {wall_precision(world, cells):.1%}")
    print(render(cells, world.resolution, poses))


if __name__ == "__main__":
    main()
