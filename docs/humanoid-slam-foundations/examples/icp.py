"""ICP로 두 스캔 사이의 상대 자세를 구한다 (3장).

method="point": 점 대 점 ICP. 대응점 쌍을 SVD로 한 번에 정합한다(Besl·McKay 1992, Arun 외 1987).
method="line" : 점 대 선 ICP. 대응점을 지나는 벽 선(법선 방향)까지의 거리만 줄인다.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

import numpy as np

from pose2d import compose, describe, pose, relative, transform_points, wrap_angle
from sim_world import lidar_angles, loop_path, make_world, noisy_odometry, scan_to_points, simulate_scan


def best_fit_transform(src: np.ndarray, dst: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """대응점 src[i] → dst[i]의 제곱 오차 합을 최소로 하는 회전 R과 이동 t."""
    src_mean, dst_mean = src.mean(axis=0), dst.mean(axis=0)
    h = (src - src_mean).T @ (dst - dst_mean)
    u, _, vt = np.linalg.svd(h)
    r = vt.T @ u.T
    if np.linalg.det(r) < 0:  # 반사 해를 회전 해로 바로잡는다
        vt[1, :] *= -1
        r = vt.T @ u.T
    return r, dst_mean - r @ src_mean


def nearest_neighbors(src: np.ndarray, dst: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    # shortcut: 모든 쌍의 거리를 계산한다(점 수백 개용). 점이 수만 개면 k-d tree를 쓴다.
    d2 = ((src[:, None, :] - dst[None, :, :]) ** 2).sum(axis=2)
    idx = d2.argmin(axis=1)
    return idx, np.sqrt(d2[np.arange(len(src)), idx])


def estimate_normals(points: np.ndarray, k: int = 5) -> np.ndarray:
    """각 점과 가까운 k개 점이 이루는 선에 수직인 단위 벡터."""
    d2 = ((points[:, None, :] - points[None, :, :]) ** 2).sum(axis=2)
    normals = np.empty_like(points)
    for i, nb in enumerate(np.argsort(d2, axis=1)[:, :k]):
        q = points[nb] - points[nb].mean(axis=0)
        _, vecs = np.linalg.eigh(q.T @ q)
        normals[i] = vecs[:, 0]  # 가장 작은 고윳값의 고유벡터 = 점들이 퍼지지 않은 방향
    return normals


def point_to_line_step(p: np.ndarray, q: np.ndarray, n: np.ndarray) -> np.ndarray:
    """작은 보정 (tx, ty, θ)로 Σ(nᵢ·(R pᵢ + t − qᵢ))²를 줄이는 선형 최소제곱 해."""
    residual = ((p - q) * n).sum(axis=1)
    # R(θ)p ≈ p + θ(−p_y, p_x) 로 선형화한 자코비안
    jac = np.column_stack([n[:, 0], n[:, 1], -n[:, 0] * p[:, 1] + n[:, 1] * p[:, 0]])
    return np.linalg.solve(jac.T @ jac, -jac.T @ residual)


@dataclass
class IcpResult:
    pose: np.ndarray  # source 좌표계를 target 좌표계에서 본 자세
    rmse: float  # 대응점 사이 거리의 제곱평균제곱근 (m)
    inlier_ratio: float  # 대응 거리 기준을 통과한 source 점의 비율
    iterations: int


def icp(source, target, initial=None, method="line", max_iterations=50, tolerance=1e-6, max_distance=0.5):
    """source 점들을 target 점들에 겹치는 자세를 반복해서 찾는다."""
    current = pose(0.0, 0.0, 0.0) if initial is None else np.array(initial, dtype=float)
    normals = estimate_normals(target) if method == "line" else None
    for iteration in range(1, max_iterations + 1):
        moved = transform_points(current, source)
        idx, dist = nearest_neighbors(moved, target)
        ok = dist < max_distance
        if ok.sum() < 3:
            break
        if method == "point":
            r, t = best_fit_transform(moved[ok], target[idx[ok]])
            step = pose(t[0], t[1], math.atan2(r[1, 0], r[0, 0]))
        else:
            step = pose(*point_to_line_step(moved[ok], target[idx[ok]], normals[idx[ok]]))
        current = compose(step, current)  # 이번 보정을 target 좌표계 쪽에서 덧붙인다
        if np.hypot(step[0], step[1]) < tolerance and abs(step[2]) < tolerance:
            break
    _, dist = nearest_neighbors(transform_points(current, source), target)
    ok = dist < max_distance
    rmse = float(np.sqrt(np.mean(dist[ok] ** 2))) if ok.any() else math.inf
    return IcpResult(current, rmse, float(ok.mean()), iteration)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=int, default=10, help="loop_path에서 고를 앞 스캔 번호")
    parser.add_argument("--gap", type=int, default=3, help="두 스캔 사이의 자세 간격")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()

    print("대응점 세 쌍으로 구한 강체변환:")
    src = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 2.0]])
    dst = transform_points(pose(0.5, -0.2, math.radians(30)), src)
    r, t = best_fit_transform(src, dst)
    print(f"  회전 {math.degrees(math.atan2(r[1, 0], r[0, 0])):.1f}°, 이동 ({t[0]:.3f}, {t[1]:.3f})\n")

    rng = np.random.default_rng(args.seed)
    world, path, angles = make_world(), loop_path(), lidar_angles()
    points = [scan_to_points(simulate_scan(world, p, angles, rng), angles) for p in path]
    a, b = args.index, args.index + args.gap
    truth = relative(path[a], path[b])
    print(f"스캔 {a} → {b}의 실제 상대 자세:", describe(truth))
    for label, guess in [
        ("초기 추정 없음", pose(0, 0, 0)),
        ("오도메트리 추정", truth + np.array([0.05, -0.04, math.radians(3)])),
        ("방향 90° 틀림", truth + np.array([0.0, 0.0, math.radians(90)])),
    ]:
        for method in ["point", "line"]:
            res = icp(points[b], points[a], guess, method=method)
            err_t = math.hypot(*(res.pose[:2] - truth[:2]))
            err_r = math.degrees(abs(wrap_angle(res.pose[2] - truth[2])))
            print(f"  {label} / {method:5s}: 반복 {res.iterations:2d}, RMSE {res.rmse:.3f} m, "
                  f"대응 비율 {res.inlier_ratio:4.0%}, 오차 {err_t:.3f} m / {err_r:5.2f}°")

    print("\n연속한 스캔을 한 바퀴 내내 정합해 상대 자세를 이어 붙이면:")
    motions = noisy_odometry(path, rng)
    for method in ["point", "line"]:
        yaw_errors = []
        for k in range(1, len(path)):
            res = icp(points[k], points[k - 1], motions[k - 1], method=method)
            yaw_errors.append(wrap_angle(res.pose[2] - relative(path[k - 1], path[k])[2]))
        print(f"  {method:5s}: 걸음당 방향 오차 평균 {math.degrees(np.mean(yaw_errors)):+.3f}°, "
              f"표준편차 {math.degrees(np.std(yaw_errors)):.3f}°, 누적 {math.degrees(np.sum(yaw_errors)):+.2f}°")


if __name__ == "__main__":
    main()
