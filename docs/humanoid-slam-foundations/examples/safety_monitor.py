"""지도 위험 구역과 센서 위험을 판단해 속도 명령을 통과·차단·대체하는 안전 감시기 (6장).

입력: 추정 자세와 불확실성, 조작자의 몸체 기준 속도 명령, 센서 위험 보고, 조작자의 재개 신호
출력: 보행 제어기로 보낼 몸체 기준 속도 명령 (vx, vy, wz)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from pose2d import compose, rotation

NORMAL, RETREAT, STOP_WAIT = "NORMAL", "RETREAT", "STOP_WAIT"
CLEAR, WARNING, VIOLATION = "CLEAR", "WARNING", "VIOLATION"
ZERO = np.zeros(3)


def point_in_polygon(pt, polygon: np.ndarray) -> bool:
    """점에서 +x 방향으로 쏜 반직선이 변을 홀수 번 지나면 안쪽이다."""
    x, y = pt
    inside = False
    for (x0, y0), (x1, y1) in zip(polygon, np.roll(polygon, -1, axis=0)):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def nearest_on_boundary(pt, polygon: np.ndarray) -> tuple[float, np.ndarray]:
    """다각형 경계 위에서 pt와 가장 가까운 점과 그 거리."""
    best, best_pt = math.inf, None
    for a, b in zip(polygon, np.roll(polygon, -1, axis=0)):
        t = np.clip(np.dot(pt - a, b - a) / np.dot(b - a, b - a), 0.0, 1.0)
        q = a + t * (b - a)
        d = float(np.hypot(*(pt - q)))
        if d < best:
            best, best_pt = d, q
    return best, best_pt


def signed_distance(pt, polygon: np.ndarray) -> float:
    """경계까지의 거리. 바깥이면 양수, 안쪽이면 음수."""
    d, _ = nearest_on_boundary(np.asarray(pt, dtype=float), polygon)
    return -d if point_in_polygon(pt, polygon) else d


def stopping_distance(speed: float, latency: float, decel: float) -> float:
    """반응 지연 동안 그대로 가는 거리 + 등감속으로 멈추는 거리."""
    return speed * latency + speed**2 / (2.0 * decel)


@dataclass
class SafetyConfig:
    footprint_radius: float = 0.35  # 팔 흔들림까지 감싸는 원 반지름 (m)
    sigma_k: float = 2.0  # 위치 표준편차의 몇 배를 여유로 둘지
    warning_band: float = 0.5  # 위반 경계 바깥으로 경고를 시작할 폭 (m)
    hysteresis: float = 0.15  # 이탈 완료로 볼 추가 거리 (m)
    retreat_speed: float = 0.15  # 이탈 속도 (m/s)
    retreat_timeout: int = 60  # 이탈에 허용할 최대 주기 수
    max_sigma_xy: float = 0.3  # 이보다 위치 불확실성이 크면 지도를 믿지 않는다 (m)
    max_sigma_theta: float = math.radians(10)
    min_match_ratio: float = 0.6  # 스캔 끝점 중 지도 벽 근처에 떨어진 비율의 하한


def zone_level(position, sigma_xy: float, zone: np.ndarray, cfg: SafetyConfig) -> tuple[str, float]:
    """(수준, 여유 거리). 여유 거리가 음수면 로봇 몸이 구역에 걸쳤을 수 있다."""
    margin = signed_distance(position, zone) - (cfg.footprint_radius + cfg.sigma_k * sigma_xy)
    if margin <= 0.0:
        return VIOLATION, margin
    if margin <= cfg.warning_band:
        return WARNING, margin
    return CLEAR, margin


def approaching(est_pose, cmd_body, zone: np.ndarray) -> bool:
    """몸체 기준 명령을 map 기준으로 바꿨을 때 구역 쪽으로 다가가는가. 방향 θ가 없으면 판단할 수 없다."""
    v_map = rotation(est_pose[2]) @ cmd_body[:2]
    _, nearest = nearest_on_boundary(est_pose[:2], zone)
    return float(v_map @ (nearest - est_pose[:2])) > 1e-9


def obstacle_in_path(points_body: np.ndarray, cmd_body, half_width: float, length: float) -> bool:
    """명령 방향으로 폭 2×half_width, 길이 length인 통로 안에 점이 있는가."""
    speed = math.hypot(cmd_body[0], cmd_body[1])
    if speed < 1e-6 or len(points_body) == 0:
        return False
    d = np.array(cmd_body[:2]) / speed
    along = points_body @ d
    across = np.abs(points_body @ np.array([-d[1], d[0]]))
    return bool(np.any((along > 0) & (along < length) & (across < half_width)))


def drop_ahead(ground_heights: np.ndarray, max_step_down: float, min_valid_ratio: float = 0.7) -> bool:
    """발바닥 평면 기준 앞쪽 지면 높이 표본에서 낙차를 찾는다. NaN은 지면이 안 보인 표본이다."""
    valid = np.isfinite(ground_heights)
    if valid.mean() < min_valid_ratio:  # 지면이 안 보이면 구덩이인지 센서 문제인지 모르므로 위험으로 본다
        return True
    return bool(np.any(ground_heights[valid] < -max_step_down))


@dataclass
class SafetyMonitor:
    zones: list[np.ndarray]
    cfg: SafetyConfig = field(default_factory=SafetyConfig)
    state: str = NORMAL
    last_safe: np.ndarray | None = None
    retreat_ticks: int = 0

    def localization_ok(self, sigma_xy, sigma_theta, match_ratio) -> bool:
        c = self.cfg
        return sigma_xy <= c.max_sigma_xy and sigma_theta <= c.max_sigma_theta and match_ratio >= c.min_match_ratio

    def step(self, est_pose, sigma_xy, sigma_theta, match_ratio, cmd_body, sensor_hazard: bool, resume: bool):
        """한 주기 판단. (출력 명령, 가장 나쁜 구역 수준, 판단 이유)를 돌려준다."""
        loc_ok = self.localization_ok(sigma_xy, sigma_theta, match_ratio)
        levels = [zone_level(est_pose[:2], sigma_xy, z, self.cfg) for z in self.zones]
        worst = min(levels, key=lambda lv: lv[1])[0] if levels else CLEAR
        cmd = np.asarray(cmd_body, dtype=float)

        if self.state == STOP_WAIT:
            if resume and loc_ok and not sensor_hazard and worst != VIOLATION:
                self.state = NORMAL
                return ZERO, worst, "조작자 재개: 다음 주기부터 명령을 받는다"
            return ZERO, worst, "정지 상태에서 다음 명령을 기다린다"

        if sensor_hazard:
            return self._stop(worst, "센서가 진행 방향의 위험을 감지했다")
        if not loc_ok:
            return self._stop(worst, "위치 추정을 믿을 수 없다")

        if self.state == RETREAT:
            self.retreat_ticks += 1
            if all(m > self.cfg.hysteresis for _, m in levels):
                return self._stop(worst, "구역을 벗어났다. 다음 명령을 기다린다")
            if self.retreat_ticks > self.cfg.retreat_timeout:
                return self._stop(worst, "이탈 시간이 초과되었다")
            return self._retreat_command(est_pose), worst, "마지막 안전 자세 쪽으로 이탈 중"

        # NORMAL
        if worst == VIOLATION:
            if self.last_safe is None:
                return self._stop(worst, "구역 위반, 돌아갈 안전 자세가 없다")
            self.state, self.retreat_ticks = RETREAT, 0
            return self._retreat_command(est_pose), worst, "구역 위반: 이탈을 시작한다"
        if worst == CLEAR:
            self.last_safe = np.array(est_pose, dtype=float)
        for (level, _), zone in zip(levels, self.zones):
            if level == WARNING and approaching(est_pose, cmd, zone):
                return np.array([0.0, 0.0, cmd[2]]), worst, "경고 구역 쪽 이동을 막는다(회전만 허용)"
        return cmd, worst, "명령 통과"

    def _stop(self, worst, reason):
        self.state = STOP_WAIT
        return ZERO, worst, reason

    def _retreat_command(self, est_pose) -> np.ndarray:
        """map 기준 이탈 방향을 현재 방향 θ로 몸체 기준 속도로 바꾼다. 몸은 돌리지 않는다."""
        to_safe = self.last_safe[:2] - est_pose[:2]
        dist = float(np.hypot(*to_safe))
        if dist < 1e-6:
            return ZERO
        v_body = rotation(est_pose[2]).T @ (to_safe / dist * self.cfg.retreat_speed)
        return np.array([v_body[0], v_body[1], 0.0])


def main() -> None:
    dt = 0.1
    zone = np.array([[2.0, 0.5], [3.0, 0.5], [3.0, 2.5], [2.0, 2.5]])  # 금지 구역 (map 좌표, m)
    monitor = SafetyMonitor([zone])
    truth = np.array([1.0, 1.0, math.radians(90)])  # +y를 바라본다. 금지 구역은 로봇의 오른쪽에 있다
    offset = np.array([-0.6, 0.0, 0.0])  # 처음에는 위치 추정이 실제보다 0.6 m 왼쪽으로 틀려 있다

    print(f"stopping_distance(0.5 m/s, 0.2 s, 1.0 m/s²) = {stopping_distance(0.5, 0.2, 1.0):.3f} m\n")
    print("주기 | 추정 x, y, θ          | 구역      | 상태      | 출력 vx, vy, wz       | 이유")
    last_line = None
    look_ahead = stopping_distance(0.3, 0.2, 0.5) + 0.5  # 통로 길이 = 정지 거리 + 여유
    for tick in range(71):
        cmd, resume = np.array([0.0, -0.3, 0.0]), False  # 조작자: 오른쪽으로 걸어라
        if tick == 20:
            offset = np.zeros(3)  # 위치 추정이 보정되며 추정 자세가 0.6 m 뛴다 (REP 105의 map 불연속)
        if tick >= 40:
            cmd = np.array([0.3, 0.0, 0.0])  # 조작자: 앞으로 걸어라
            resume = tick == 40
        # 55주기부터 로봇 몸체 기준 앞 0.6 m에 사람이 서 있다(LiDAR 점 두 개로 흉내 낸다).
        people = np.array([[0.6, 0.0], [0.6, 0.1]]) if tick >= 55 else np.empty((0, 2))
        hazard = obstacle_in_path(people, cmd, half_width=0.4, length=look_ahead)
        est = truth + offset
        out, worst, reason = monitor.step(est, 0.05, math.radians(2), 0.9, cmd, hazard, resume)
        out = np.round(out, 6) + 0.0  # cos 90° 같은 반올림 오차로 생기는 -0.00 표시를 없앤다
        line = (worst, monitor.state, reason)
        if line != last_line or tick % 10 == 0:
            print(f"{tick:4d} | {est[0]:5.2f}, {est[1]:5.2f}, {math.degrees(est[2]):6.1f}° | {worst:9s} | "
                  f"{monitor.state:9s} | {out[0]:+.2f}, {out[1]:+.2f}, {out[2]:+.2f} | {reason}")
            last_line = line
        truth = compose(truth, out * dt)


if __name__ == "__main__":
    main()
