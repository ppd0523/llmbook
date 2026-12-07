"""여러 장이 함께 쓰는 2D 시뮬레이터.

- 격자 세계: 8 m × 6 m 방, 0.1 m 칸. 가운데 섬 모양 장애물과 비대칭 장애물 몇 개가 있다.
- 경로: 섬 둘레를 반시계 방향으로 한 바퀴 돌아 출발 자세로 돌아온다.
- 가상 LiDAR: 360° 수평 스캔. 광선을 따라 걸으며 처음 만나는 벽까지 거리를 잰다.
- 오도메트리: 실제 이동에 잡음을 더한 로봇 기준 이동량.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from pose2d import compose, pose, relative

UNKNOWN, FREE, OCCUPIED = 0, 1, 2


@dataclass
class World:
    occupied: np.ndarray  # (행, 열) bool. 행은 y, 열은 x 방향
    resolution: float = 0.1

    @property
    def shape(self) -> tuple[int, int]:
        return self.occupied.shape

    def to_cell(self, x, y):
        return np.floor(np.asarray(y) / self.resolution).astype(int), np.floor(
            np.asarray(x) / self.resolution
        ).astype(int)


def make_world(resolution: float = 0.1, symmetric: bool = False) -> World:
    """symmetric=True면 방 중심에 대해 180° 회전 대칭인 방(벽과 가운데 섬만)을 만든다."""
    width, height = 8.0, 6.0
    rows, cols = round(height / resolution), round(width / resolution)
    occ = np.zeros((rows, cols), dtype=bool)

    def box(x0, x1, y0, y1):
        occ[round(y0 / resolution) : round(y1 / resolution), round(x0 / resolution) : round(x1 / resolution)] = True

    box(0.0, width, 0.0, 0.1)  # 아래 벽
    box(0.0, width, height - 0.1, height)  # 위 벽
    box(0.0, 0.1, 0.0, height)  # 왼쪽 벽
    box(width - 0.1, width, 0.0, height)  # 오른쪽 벽
    if symmetric:
        box(3.0, 5.0, 2.2, 3.8)  # 방 한가운데의 섬
        return World(occ, resolution)
    box(2.6, 4.6, 2.2, 3.8)  # 왼쪽으로 치우친 섬(탁자)
    box(0.5, 1.0, 4.9, 5.4)  # 왼쪽 위 상자
    box(7.2, 8.0, 2.0, 2.5)  # 오른쪽 벽에서 튀어나온 부분
    box(4.4, 4.7, 5.4, 5.9)  # 위쪽 기둥
    box(2.0, 2.3, 0.1, 0.5)  # 아래쪽 낮은 칸막이
    return World(occ, resolution)


def loop_path(step: float = 0.2, turn_step_deg: float = 30.0) -> list[np.ndarray]:
    """섬 둘레를 반시계로 도는 자세 목록. 모서리에서는 제자리에서 90° 돈다."""
    corners = [(1.5, 1.2), (6.5, 1.2), (6.5, 4.8), (1.5, 4.8), (1.5, 1.2)]
    poses = [pose(1.5, 1.2, 0.0)]
    for (x0, y0), (x1, y1) in zip(corners[:-1], corners[1:]):
        heading = poses[-1][2]
        n = round(math.hypot(x1 - x0, y1 - y0) / step)
        for k in range(1, n + 1):
            poses.append(pose(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n, heading))
        turns = round(90.0 / turn_step_deg)
        for k in range(1, turns + 1):
            poses.append(pose(x1, y1, heading + math.radians(turn_step_deg) * k))
    return poses


def lidar_angles(resolution_deg: float = 2.0) -> np.ndarray:
    return np.radians(np.arange(-180.0, 180.0, resolution_deg))


def raycast(world: World, p: np.ndarray, angles: np.ndarray, max_range: float = 8.0) -> np.ndarray:
    """자세 p에서 각 광선이 처음 만나는 벽까지의 거리. 벽이 없으면 inf."""
    step = world.resolution / 4
    dists = np.arange(step, max_range + step / 2, step)
    directions = p[2] + angles
    xs = p[0] + np.cos(directions)[:, None] * dists
    ys = p[1] + np.sin(directions)[:, None] * dists
    rows, cols = world.to_cell(xs, ys)
    inside = (rows >= 0) & (rows < world.shape[0]) & (cols >= 0) & (cols < world.shape[1])
    hit = inside & world.occupied[np.clip(rows, 0, world.shape[0] - 1), np.clip(cols, 0, world.shape[1] - 1)]
    first = hit.argmax(axis=1)
    return np.where(hit.any(axis=1), dists[first], np.inf)


def simulate_scan(world, p, angles, rng, noise_std: float = 0.02, max_range: float = 8.0):
    ranges = raycast(world, p, angles, max_range)
    finite = np.isfinite(ranges)
    ranges[finite] += rng.normal(0.0, noise_std, finite.sum())
    return ranges


def scan_to_points(ranges: np.ndarray, angles: np.ndarray) -> np.ndarray:
    """측정 거리를 로봇 좌표계의 점 (N, 2)로 바꾼다. 벽을 못 만난 광선은 버린다."""
    ok = np.isfinite(ranges)
    return np.column_stack([ranges[ok] * np.cos(angles[ok]), ranges[ok] * np.sin(angles[ok])])


def noisy_odometry(true_poses, rng, trans_frac: float = 0.05, rot_frac: float = 0.05):
    """실제 연속 자세 사이의 로봇 기준 이동에 잡음을 더한 측정값 목록."""
    motions = []
    for a, b in zip(true_poses[:-1], true_poses[1:]):
        u = relative(a, b)
        d = math.hypot(u[0], u[1])
        sigma_t = trans_frac * d + 0.002
        sigma_r = rot_frac * abs(u[2]) + 0.01 * d + 0.002
        motions.append(u + rng.normal(0.0, [sigma_t, sigma_t, sigma_r]))
    return motions


def integrate(start: np.ndarray, motions) -> list[np.ndarray]:
    """로봇 기준 이동을 차례로 합성해 자세 목록을 만든다(추측 항법)."""
    poses = [start]
    for u in motions:
        poses.append(compose(poses[-1], u))
    return poses


def render(cells: np.ndarray, resolution: float, path=None, scale: int = 2) -> str:
    """격자를 문자로 그린다. '#' 점유, '.' 빈 칸, ' ' 미지, 'o' 경로, '@' 마지막 자세."""
    rows, cols = cells.shape[0] // scale, cells.shape[1] // scale
    blocks = cells[: rows * scale, : cols * scale].reshape(rows, scale, cols, scale).max(axis=(1, 3))
    canvas = np.full((rows, cols), " ")
    canvas[blocks == FREE] = "."
    canvas[blocks == OCCUPIED] = "#"
    if path is not None:
        for i, p in enumerate(path):
            # 1e-6: 1.4 / 0.1 = 13.999…처럼 경계에서 한 칸 아래로 내려가는 부동소수점 오차를 막는다.
            r = math.floor(p[1] / resolution + 1e-6) // scale
            c = math.floor(p[0] / resolution + 1e-6) // scale
            if 0 <= r < rows and 0 <= c < cols:
                canvas[r, c] = "@" if i == len(path) - 1 else "o"
    return "\n".join("".join(line).rstrip() for line in canvas[::-1])  # 줄 끝 미지 칸의 공백은 지운다


def truth_cells(world: World) -> np.ndarray:
    return np.where(world.occupied, OCCUPIED, FREE)


if __name__ == "__main__":
    w = make_world()
    path = loop_path()
    print(f"세계 {w.shape[1]}×{w.shape[0]} 칸, 경로 자세 {len(path)}개")
    print(render(truth_cells(w), w.resolution, path))
