"""2D 자세 (x, y, θ)를 다루는 함수 모음 (1장).

자세는 numpy 배열 [x, y, theta]로 표현한다. 단위는 m와 rad이다.
"""

from __future__ import annotations

import math

import numpy as np


def wrap_angle(angle):
    """각도를 [-π, π) 범위로 접는다. 스칼라와 배열 모두 받는다."""
    return (np.asarray(angle) + np.pi) % (2.0 * np.pi) - np.pi


def pose(x: float, y: float, theta: float) -> np.ndarray:
    return np.array([x, y, float(wrap_angle(theta))])


def rotation(theta: float) -> np.ndarray:
    c, s = math.cos(theta), math.sin(theta)
    return np.array([[c, -s], [s, c]])


def compose(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """a ⊕ b. a 좌표계에서 표현한 자세 b를 a의 바깥 좌표계로 옮긴다.

    a가 지도 위 로봇 자세이고 b가 로봇 기준 이동이면, 결과는 이동 후의 지도 위 자세다.
    """
    x, y = a[:2] + rotation(a[2]) @ b[:2]
    return pose(x, y, a[2] + b[2])


def inverse(p: np.ndarray) -> np.ndarray:
    """⊖p. p ⊕ inverse(p)가 원점 자세 [0, 0, 0]이 되는 자세."""
    x, y = -(rotation(p[2]).T @ p[:2])
    return pose(x, y, -p[2])


def relative(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """⊖a ⊕ b. 같은 좌표계에서 표현한 두 자세 중 b를 a 기준으로 다시 표현한다."""
    return compose(inverse(a), b)


def transform_points(p: np.ndarray, points: np.ndarray) -> np.ndarray:
    """p 좌표계에서 표현한 점들 (N, 2)를 바깥 좌표계로 옮긴다."""
    return points @ rotation(p[2]).T + p[:2]


def yaw_from_quaternion(w: float, x: float, y: float, z: float) -> float:
    """단위 quaternion (w, x, y, z)에서 z축 회전각 yaw를 구한다(ZYX 오일러 순서)."""
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


def describe(p: np.ndarray) -> str:
    return f"x={p[0]:+.3f} m, y={p[1]:+.3f} m, θ={math.degrees(p[2]):+7.2f}°"


def main() -> None:
    robot = pose(2.0, 1.0, math.radians(90))
    step = pose(0.5, 0.0, math.radians(-30))  # 로봇 기준으로 앞으로 0.5 m, 오른쪽으로 30° 회전
    moved = compose(robot, step)
    print("현재 자세      :", describe(robot))
    print("로봇 기준 이동 :", describe(step))
    print("이동 후 자세   :", describe(moved))
    print("되찾은 이동    :", describe(relative(robot, moved)))
    print()
    # z축으로 90° 회전한 quaternion: (cos 45°, 0, 0, sin 45°)
    h = math.sqrt(0.5)
    print(f"quaternion (w={h:.4f}, x=0, y=0, z={h:.4f}) → yaw = {math.degrees(yaw_from_quaternion(h, 0, 0, h)):.1f}°")
    print(f"170° - (-170°) 를 그냥 빼면 {170 - (-170)}°, wrap_angle로 접으면 "
          f"{math.degrees(wrap_angle(math.radians(170) - math.radians(-170))):.1f}°")


if __name__ == "__main__":
    main()
