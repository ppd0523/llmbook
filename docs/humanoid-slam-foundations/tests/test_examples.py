"""예제 코드의 핵심 계산을 확인한다. 책 폴더에서 python -m unittest discover -s tests -v 로 실행한다."""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))

from icp import best_fit_transform, icp  # noqa: E402
from mcl import circular_mean, low_variance_resample  # noqa: E402
from occupancy_grid import OccupancyGrid, bresenham  # noqa: E402
from pose2d import compose, inverse, pose, relative, transform_points, wrap_angle, yaw_from_quaternion  # noqa: E402
from pose_graph import Edge, edge_error, edge_jacobians, optimize  # noqa: E402
from safety_monitor import (  # noqa: E402
    RETREAT,
    STOP_WAIT,
    VIOLATION,
    SafetyMonitor,
    approaching,
    drop_ahead,
    point_in_polygon,
    signed_distance,
    stopping_distance,
)

SQUARE = np.array([[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0]])


class Pose2dTests(unittest.TestCase):
    def test_inverse_and_relative(self):
        a, b = pose(2.0, 1.0, math.radians(90)), pose(0.5, 0.0, math.radians(-30))
        np.testing.assert_allclose(compose(a, inverse(a)), [0, 0, 0], atol=1e-12)
        np.testing.assert_allclose(relative(a, compose(a, b)), b, atol=1e-12)
        np.testing.assert_allclose(compose(a, b), [2.0, 1.5, math.radians(60)], atol=1e-12)

    def test_angles(self):
        self.assertAlmostEqual(float(wrap_angle(math.radians(340))), math.radians(-20))
        h = math.sqrt(0.5)
        self.assertAlmostEqual(yaw_from_quaternion(h, 0, 0, h), math.pi / 2)
        q = math.radians(-170) / 2
        self.assertAlmostEqual(yaw_from_quaternion(math.cos(q), 0, 0, math.sin(q)), math.radians(-170))


class OccupancyTests(unittest.TestCase):
    def test_bresenham_connects_endpoints(self):
        cells = bresenham(0, 0, 3, 7)
        self.assertEqual(cells[0], (0, 0))
        self.assertEqual(cells[-1], (3, 7))
        for (r0, c0), (r1, c1) in zip(cells[:-1], cells[1:]):
            self.assertLessEqual(max(abs(r1 - r0), abs(c1 - c0)), 1)

    def test_single_beam_update(self):
        grid = OccupancyGrid((1, 10), 1.0)
        grid.update(pose(0.5, 0.5, 0.0), np.array([5.0]), np.array([0.0]), max_range=8.0)
        self.assertTrue(np.all(grid.log_odds[0, 0:5] < 0))  # 지나간 칸은 빈 칸 쪽
        self.assertGreater(grid.log_odds[0, 5], 0)  # 끝 칸은 점유 쪽
        self.assertEqual(grid.log_odds[0, 6], 0)  # 벽 뒤는 모름 그대로
        self.assertAlmostEqual(2 * grid.l_hit + grid.l_miss, 1.289, places=3)


class IcpTests(unittest.TestCase):
    def setUp(self):
        xs = np.linspace(0.0, 3.0, 31)
        self.target = np.vstack([np.column_stack([xs, np.zeros_like(xs)]), np.column_stack([np.zeros_like(xs), xs])])

    def test_svd_recovers_exact_transform(self):
        truth = pose(0.4, -0.3, math.radians(25))
        r, t = best_fit_transform(self.target, transform_points(truth, self.target))
        self.assertAlmostEqual(math.atan2(r[1, 0], r[0, 0]), truth[2])
        np.testing.assert_allclose(t, truth[:2], atol=1e-12)

    def test_icp_both_methods_from_close_guess(self):
        truth = pose(0.1, 0.05, math.radians(4))
        source = transform_points(inverse(truth), self.target)
        guess = truth + np.array([0.03, -0.02, math.radians(1)])
        for method in ["point", "line"]:
            res = icp(source, self.target, guess, method=method)
            np.testing.assert_allclose(res.pose, truth, atol=2e-3, err_msg=method)


class PoseGraphTests(unittest.TestCase):
    def test_jacobians_match_finite_differences(self):
        xi, xj, z = pose(1.0, 2.0, 0.3), pose(1.5, 2.4, 0.9), pose(0.5, 0.2, 0.5)
        a, b = edge_jacobians(xi, xj, z)
        eps = 1e-6
        for k in range(3):
            d = np.zeros(3)
            d[k] = eps
            num_a = (edge_error(xi + d, xj, z) - edge_error(xi - d, xj, z)) / (2 * eps)
            num_b = (edge_error(xi, xj + d, z) - edge_error(xi, xj - d, z)) / (2 * eps)
            np.testing.assert_allclose(a[:, k], num_a, atol=1e-6)
            np.testing.assert_allclose(b[:, k], num_b, atol=1e-6)

    def test_hand_example_distributes_loop_error(self):
        eye = np.eye(3)
        edges = [Edge(0, 1, pose(1.0, 0, 0), eye), Edge(1, 2, pose(1.0, 0, 0), eye), Edge(0, 2, pose(1.8, 0, 0), eye)]
        x, _ = optimize([pose(0, 0, 0), pose(1, 0, 0), pose(2, 0, 0)], edges)
        self.assertAlmostEqual(x[1][0], 2.8 / 3, places=6)
        self.assertAlmostEqual(x[2][0], 5.6 / 3, places=6)


class MclTests(unittest.TestCase):
    def test_circular_mean_across_pi(self):
        mean, _ = circular_mean(np.radians([179.0, -179.0]), np.array([0.5, 0.5]))
        self.assertAlmostEqual(abs(mean), math.pi, places=6)

    def test_low_variance_resample(self):
        rng = np.random.default_rng(0)
        np.testing.assert_array_equal(low_variance_resample(np.array([0, 1.0, 0, 0]), rng), [1, 1, 1, 1])
        np.testing.assert_array_equal(low_variance_resample(np.full(4, 0.25), rng), [0, 1, 2, 3])


class SafetyTests(unittest.TestCase):
    def test_geometry(self):
        self.assertTrue(point_in_polygon((1.0, 1.0), SQUARE))
        self.assertFalse(point_in_polygon((3.0, 1.0), SQUARE))
        self.assertAlmostEqual(signed_distance((1.0, 1.5), SQUARE), -0.5)
        self.assertAlmostEqual(signed_distance((3.0, 1.0), SQUARE), 1.0)
        self.assertAlmostEqual(stopping_distance(0.5, 0.2, 1.0), 0.225)

    def test_same_body_command_depends_on_heading(self):
        cmd = np.array([0.0, -0.3, 0.0])  # 몸체 기준 오른쪽
        self.assertTrue(approaching(pose(-1.0, 1.0, math.radians(90)), cmd, SQUARE))  # 오른쪽 = +x = 구역 쪽
        self.assertFalse(approaching(pose(-1.0, 1.0, math.radians(-90)), cmd, SQUARE))  # 오른쪽 = -x

    def test_drop_detection(self):
        self.assertFalse(drop_ahead(np.array([0.0, 0.01, -0.02, 0.0]), max_step_down=0.1))
        self.assertTrue(drop_ahead(np.array([0.0, 0.0, -0.3, 0.0]), max_step_down=0.1))
        self.assertTrue(drop_ahead(np.array([0.0, np.nan, np.nan, np.nan]), max_step_down=0.1))

    def test_violation_without_safe_pose_stops(self):
        m = SafetyMonitor([SQUARE])
        out, level, _ = m.step(pose(1.0, 1.0, 0.0), 0.05, 0.02, 0.9, np.array([0.3, 0, 0]), False, False)
        self.assertEqual((level, m.state), (VIOLATION, STOP_WAIT))
        np.testing.assert_array_equal(out, np.zeros(3))

    def test_retreat_then_wait_for_resume(self):
        m = SafetyMonitor([SQUARE])
        m.step(pose(-2.0, 1.0, 0.0), 0.05, 0.02, 0.9, np.zeros(3), False, False)  # 안전 자세 기록
        m.step(pose(-0.2, 1.0, 0.0), 0.05, 0.02, 0.9, np.zeros(3), False, False)
        self.assertEqual(m.state, RETREAT)
        m.step(pose(-1.0, 1.0, 0.0), 0.05, 0.02, 0.9, np.zeros(3), False, False)
        self.assertEqual(m.state, STOP_WAIT)
        m.step(pose(-1.0, 1.0, 0.0), 0.05, 0.02, 0.9, np.array([0.3, 0, 0]), False, False)
        self.assertEqual(m.state, STOP_WAIT)  # 재개 신호 없이는 움직이지 않는다
        m.step(pose(-1.0, 1.0, 0.0), 0.5, 0.02, 0.9, np.zeros(3), False, True)
        self.assertEqual(m.state, STOP_WAIT)  # 위치 추정을 믿을 수 없으면 재개하지 않는다


if __name__ == "__main__":
    unittest.main()
