"""저장한 지도에서 파티클 필터로 위치와 방향을 추정한다 (5장, 몬테카를로 위치 추정).

지도는 시뮬레이터의 실제 격자를 쓴다. 4장 SLAM이 만든 지도를 저장해 두었다고 보는 것과 같다.
"""

from __future__ import annotations

import argparse
import math

import numpy as np

from pose2d import describe, wrap_angle
from sim_world import lidar_angles, loop_path, make_world, noisy_odometry, simulate_scan


def likelihood_field(world) -> np.ndarray:
    """각 칸의 중심에서 가장 가까운 점유 칸 중심까지의 거리 (m)."""
    occupied = np.argwhere(world.occupied)
    rows, cols = np.indices(world.shape)
    cells = np.column_stack([rows.ravel(), cols.ravel()])
    d2 = ((cells[:, None, :] - occupied[None, :, :]) ** 2).sum(axis=2).min(axis=1)
    return np.sqrt(d2).reshape(world.shape) * world.resolution


def circular_mean(angles: np.ndarray, weights: np.ndarray) -> tuple[float, float]:
    """가중 원형 평균과 원형 표준편차 (rad). 각도는 산술 평균하면 ±π 근처에서 틀린다."""
    s, c = (weights * np.sin(angles)).sum(), (weights * np.cos(angles)).sum()
    r = min(math.hypot(s, c) / weights.sum(), 1.0)
    return math.atan2(s, c), math.sqrt(-2.0 * math.log(max(r, 1e-12)))


def low_variance_resample(weights: np.ndarray, rng) -> np.ndarray:
    """간격이 1/N인 빗을 한 번의 난수로 놓아 파티클 번호를 고른다."""
    n = len(weights)
    positions = (rng.random() + np.arange(n)) / n
    return np.minimum(np.searchsorted(np.cumsum(weights), positions), n - 1)


class ParticleFilter:
    def __init__(self, world, count: int, rng, sigma_hit: float = 0.2, z_hit: float = 0.9):
        self.world, self.rng = world, rng
        self.field = likelihood_field(world)
        self.sigma_hit, self.z_hit = sigma_hit, z_hit
        free = np.argwhere(~world.occupied)
        pick = free[rng.integers(len(free), size=count)]
        # 위치를 모르는 출발: 빈 칸 전체에 고르게, 방향도 -180°~180°에 고르게 뿌린다.
        self.particles = np.column_stack([
            (pick[:, 1] + rng.random(count)) * world.resolution,
            (pick[:, 0] + rng.random(count)) * world.resolution,
            rng.uniform(-math.pi, math.pi, count),
        ])
        self.weights = np.full(count, 1.0 / count)

    def predict(self, u: np.ndarray) -> None:
        """모든 파티클을 오도메트리 이동 u만큼 옮기되, 파티클마다 다른 잡음을 더한다."""
        n = len(self.particles)
        d = math.hypot(u[0], u[1])
        noisy = u + self.rng.normal(0.0, [0.08 * d + 0.01, 0.08 * d + 0.01, 0.08 * abs(u[2]) + 0.02 * d + 0.01],
                                    size=(n, 3))
        th = self.particles[:, 2]
        self.particles[:, 0] += np.cos(th) * noisy[:, 0] - np.sin(th) * noisy[:, 1]
        self.particles[:, 1] += np.sin(th) * noisy[:, 0] + np.cos(th) * noisy[:, 1]
        self.particles[:, 2] = wrap_angle(th + noisy[:, 2])

    def update(self, ranges: np.ndarray, angles: np.ndarray, beam_step: int = 4) -> None:
        """스캔 끝점이 지도의 벽 가까이 떨어지는 파티클일수록 가중치를 키운다."""
        ok = np.isfinite(ranges)
        ok[np.arange(len(ok)) % beam_step != 0] = False
        r, a = ranges[ok], angles[ok]
        x, y, th = (self.particles[:, i : i + 1] for i in range(3))
        ex, ey = x + r * np.cos(th + a), y + r * np.sin(th + a)  # (파티클 수, 광선 수)
        rows, cols = self.world.to_cell(ex, ey)
        inside = (rows >= 0) & (rows < self.world.shape[0]) & (cols >= 0) & (cols < self.world.shape[1])
        dist = np.where(inside, self.field[np.clip(rows, 0, self.world.shape[0] - 1),
                                           np.clip(cols, 0, self.world.shape[1] - 1)], 2.0)
        beam = self.z_hit * np.exp(-0.5 * (dist / self.sigma_hit) ** 2) + (1.0 - self.z_hit)
        # 벽 안이나 지도 밖에 놓인 파티클은 불가능한 자세이므로 가중치를 0으로 만든다.
        rows0, cols0 = self.world.to_cell(self.particles[:, 0], self.particles[:, 1])
        valid = (rows0 >= 0) & (rows0 < self.world.shape[0]) & (cols0 >= 0) & (cols0 < self.world.shape[1])
        valid[valid] = ~self.world.occupied[rows0[valid], cols0[valid]]
        with np.errstate(divide="ignore"):  # 이미 0인 가중치의 log는 -inf로 둔다
            log_w = np.log(self.weights) + np.log(beam).sum(axis=1)
        log_w[~valid] = -np.inf
        if not np.isfinite(log_w).any():  # 모든 파티클이 불가능하면 가중치를 고르게 되돌린다
            self.weights = np.full(len(log_w), 1.0 / len(log_w))
            return
        w = np.exp(log_w - log_w.max())  # 아주 작은 수끼리 곱하다 0이 되는 것을 막는다
        self.weights = w / w.sum()

    def effective_count(self) -> float:
        return 1.0 / float((self.weights**2).sum())

    def resample_if_needed(self) -> bool:
        if self.effective_count() > len(self.weights) / 2:
            return False
        self.particles = self.particles[low_variance_resample(self.weights, self.rng)]
        self.weights = np.full(len(self.particles), 1.0 / len(self.particles))
        return True

    def estimate(self) -> tuple[np.ndarray, float, float]:
        """(추정 자세, 위치 표준편차 m, 방향 표준편차 rad)."""
        w, p = self.weights, self.particles
        mean_xy = (w[:, None] * p[:, :2]).sum(axis=0)
        sigma_xy = math.sqrt(float((w * ((p[:, :2] - mean_xy) ** 2).sum(axis=1)).sum()))
        theta, sigma_theta = circular_mean(p[:, 2], w)
        return np.array([mean_xy[0], mean_xy[1], theta]), sigma_xy, sigma_theta


def run(world, count: int, seed: int, steps: int, report=None):
    """경로를 따라 steps 걸음 동안 필터를 돌린다. (필터, 실제 자세 목록)을 돌려준다."""
    rng = np.random.default_rng(seed)
    truth, angles = loop_path(), lidar_angles()
    motions = noisy_odometry(truth, rng)
    pf = ParticleFilter(world, count, rng)
    for k in range(steps + 1):
        if k > 0:
            pf.predict(motions[k - 1])
        pf.update(simulate_scan(world, truth[k], angles, rng), angles)
        if report is not None:
            report(k, pf, truth[k])
        pf.resample_if_needed()
    return pf, truth


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--particles", type=int, default=3000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--steps", type=int, default=40, help="경로에서 진행할 자세 수")
    parser.add_argument("--symmetric", action="store_true", help="180° 회전 대칭인 방에서 실행한다")
    parser.add_argument("--trials", type=int, default=0, help="시드 0부터 이 개수만큼 반복해 성공률만 출력한다")
    args = parser.parse_args()
    world = make_world(symmetric=args.symmetric)

    if args.trials:
        ok = 0
        for seed in range(args.trials):
            pf, truth = run(world, args.particles, seed, args.steps)
            est, s_xy, _ = pf.estimate()
            err = math.hypot(*(est[:2] - truth[args.steps][:2]))
            ok += err < 0.3
            print(f"시드 {seed:2d}: 위치 오차 {err:5.2f} m, 위치 σ {s_xy:.2f} m{'' if err < 0.3 else '  ← 실패'}")
        print(f"성공 {ok}/{args.trials} (마지막 위치 오차 0.3 m 미만)")
        return

    def report(k, pf, true_pose):
        if k % 4 == 0 or k == args.steps:
            est, s_xy, s_th = pf.estimate()
            err = math.hypot(*(est[:2] - true_pose[:2]))
            yaw = math.degrees(abs(wrap_angle(est[2] - true_pose[2])))
            print(f"{k:4d} | {err:7.2f} m | {yaw:7.1f}°  | {s_xy:5.2f} m | {math.degrees(s_th):5.1f}°  | "
                  f"{pf.effective_count():8.0f}")

    print("걸음 | 위치 오차 | 방향 오차 | 위치 σ  | 방향 σ  | 유효 파티클 수")
    pf, truth = run(world, args.particles, args.seed, args.steps, report)
    est, s_xy, s_th = pf.estimate()
    print(f"\n추정 자세: {describe(est)}  (위치 ±{2 * s_xy:.2f} m, 방향 ±{math.degrees(2 * s_th):.1f}°, 2σ)")
    print(f"실제 자세: {describe(truth[args.steps])}")
    print(f"로봇은 map 좌표계의 +x축에서 반시계로 {math.degrees(est[2]):.1f}° 돌아간 방향을 보고 있다.")


if __name__ == "__main__":
    main()
