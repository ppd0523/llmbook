"""2D 포즈 그래프를 가우스-뉴턴으로 최적화한다 (4장).

오차와 자코비안은 Grisetti 외, "A Tutorial on Graph-Based SLAM" (2010)의 SE(2) 식을 따른다.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

import numpy as np

from pose2d import pose, relative, rotation, wrap_angle
from sim_world import integrate, loop_path, noisy_odometry


@dataclass
class Edge:
    i: int
    j: int
    measurement: np.ndarray  # 자세 i 기준으로 측정한 자세 j
    information: np.ndarray  # 3×3 정보 행렬 = 측정 공분산의 역행렬


def edge_error(xi: np.ndarray, xj: np.ndarray, z: np.ndarray) -> np.ndarray:
    """측정 z와 현재 추정이 말하는 상대 자세의 차이."""
    return relative(z, relative(xi, xj))


def edge_jacobians(xi: np.ndarray, xj: np.ndarray, z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """edge_error를 xi, xj로 편미분한 3×3 행렬 A, B."""
    c, s = math.cos(xi[2]), math.sin(xi[2])
    ri_t, rz_t = rotation(xi[2]).T, rotation(z[2]).T
    d_ri_t = np.array([[-s, c], [-c, -s]])  # Rᵢᵀ를 θᵢ로 미분한 행렬
    a, b = np.zeros((3, 3)), np.zeros((3, 3))
    a[:2, :2] = -rz_t @ ri_t
    a[:2, 2] = rz_t @ d_ri_t @ (xj[:2] - xi[:2])
    a[2, 2] = -1.0
    b[:2, :2] = rz_t @ ri_t
    b[2, 2] = 1.0
    return a, b


def total_error(poses: np.ndarray, edges: list[Edge]) -> float:
    """모든 간선의 eᵀΩe 합. 최적화가 줄이려는 값."""
    return float(sum(e_ @ edge.information @ e_ for edge in edges
                     for e_ in [edge_error(poses[edge.i], poses[edge.j], edge.measurement)]))


def optimize(initial, edges: list[Edge], iterations: int = 20, tolerance: float = 1e-6):
    """첫 자세를 고정하고 가우스-뉴턴을 반복한다. (최적 자세 배열, 반복별 전체 오차)를 돌려준다."""
    x = np.array(initial, dtype=float)
    n = len(x)
    history = [total_error(x, edges)]
    for _ in range(iterations):
        h, b = np.zeros((3 * n, 3 * n)), np.zeros(3 * n)
        for edge in edges:
            e = edge_error(x[edge.i], x[edge.j], edge.measurement)
            a, bj = edge_jacobians(x[edge.i], x[edge.j], edge.measurement)
            si, sj, om = slice(3 * edge.i, 3 * edge.i + 3), slice(3 * edge.j, 3 * edge.j + 3), edge.information
            h[si, si] += a.T @ om @ a
            h[si, sj] += a.T @ om @ bj
            h[sj, si] += bj.T @ om @ a
            h[sj, sj] += bj.T @ om @ bj
            b[si] += a.T @ om @ e
            b[sj] += bj.T @ om @ e
        # 첫 자세를 고정한다. 고정하지 않으면 그래프 전체를 옮겨도 오차가 같아 해가 하나로 정해지지 않는다.
        dx = np.zeros(3 * n)
        dx[3:] = np.linalg.solve(h[3:, 3:], -b[3:])
        x += dx.reshape(n, 3)
        x[:, 2] = wrap_angle(x[:, 2])
        history.append(total_error(x, edges))
        if np.abs(dx).max() < tolerance:
            break
    return x, history


def odometry_information(u: np.ndarray) -> np.ndarray:
    """sim_world.noisy_odometry와 같은 잡음 모형으로 정한 정보 행렬."""
    d = math.hypot(u[0], u[1])
    sigma_t = 0.05 * d + 0.002
    sigma_r = 0.05 * abs(u[2]) + 0.01 * d + 0.002
    return np.diag([1 / sigma_t**2, 1 / sigma_t**2, 1 / sigma_r**2])


def position_rmse(poses, truth) -> float:
    return float(np.sqrt(np.mean([(p[0] - t[0]) ** 2 + (p[1] - t[1]) ** 2 for p, t in zip(poses, truth)])))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--no-loop", action="store_true", help="루프 클로저 간선을 넣지 않는다")
    parser.add_argument("--bad-loop", action="store_true", help="1 m 틀린 루프 클로저를 넣는다")
    args = parser.parse_args()

    rng = np.random.default_rng(args.seed)
    truth = loop_path()
    motions = noisy_odometry(truth, rng)
    initial = np.array(integrate(truth[0], motions))
    edges = [Edge(k, k + 1, u, odometry_information(u)) for k, u in enumerate(motions)]
    if not args.no_loop:
        z = relative(truth[-1], truth[0])  # 마지막 자세에서 출발 자세를 다시 알아봤다는 측정
        if args.bad_loop:
            z = z + np.array([1.0, 0.0, 0.0])
        edges.append(Edge(len(truth) - 1, 0, z, np.diag([1 / 0.03**2, 1 / 0.03**2, 1 / math.radians(1) ** 2])))

    optimized, history = optimize(initial, edges)
    print(f"자세 {len(truth)}개, 간선 {len(edges)}개 (루프 클로저 {len(edges) - len(motions)}개)")
    print("반복별 전체 오차 eᵀΩe:", " → ".join(f"{h:.1f}" for h in history))
    for label, est in [("최적화 전", initial), ("최적화 후", optimized)]:
        end = math.hypot(*(est[-1][:2] - truth[-1][:2]))
        yaw = math.degrees(abs(wrap_angle(est[-1][2] - truth[-1][2])))
        print(f"{label}: 전체 위치 RMSE {position_rmse(est, truth):.3f} m, 끝 자세 오차 {end:.3f} m / {yaw:.2f}°")


if __name__ == "__main__":
    main()
