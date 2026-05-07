from dataclasses import dataclass
import numpy as np


class NaturalCubicSpline:
    def __init__(self, x, y):
        x = np.array(x, dtype=float)
        y = np.array(y, dtype=float)

        if len(x) < 2:
            raise ValueError("Need at least 2 points")
        if np.any(np.diff(x) <= 0):
            raise ValueError("x values must be strictly increasing")

        self.x = x
        self.y = y
        self.n = len(x)

        h = np.diff(x)
        alpha = np.zeros(self.n)

        for i in range(1, self.n - 1):
            alpha[i] = 3 / h[i] * (y[i + 1] - y[i]) - 3 / h[i - 1] * (y[i] - y[i - 1])

        l = np.ones(self.n)
        mu = np.zeros(self.n)
        z = np.zeros(self.n)

        for i in range(1, self.n - 1):
            l[i] = 2 * (x[i + 1] - x[i - 1]) - h[i - 1] * mu[i - 1]
            mu[i] = h[i] / l[i]
            z[i] = (alpha[i] - h[i - 1] * z[i - 1]) / l[i]

        c = np.zeros(self.n)
        b = np.zeros(self.n - 1)
        d = np.zeros(self.n - 1)
        a = y[:-1].copy()

        for j in range(self.n - 2, -1, -1):
            c[j] = z[j] - mu[j] * c[j + 1]
            b[j] = ((y[j + 1] - y[j]) / h[j]) - h[j] * (c[j + 1] + 2 * c[j]) / 3
            d[j] = (c[j + 1] - c[j]) / (3 * h[j])

        self.a = a
        self.b = b
        self.c = c[:-1]
        self.d = d

    def _segment_index(self, xq):
        if xq <= self.x[0]:
            return 0
        if xq >= self.x[-1]:
            return self.n - 2
        return np.searchsorted(self.x, xq) - 1

    def evaluate(self, xq):
        i = self._segment_index(xq)
        dx = xq - self.x[i]
        return self.a[i] + self.b[i] * dx + self.c[i] * dx * dx + self.d[i] * dx * dx * dx

    def derivative(self, xq):
        i = self._segment_index(xq)
        dx = xq - self.x[i]
        return self.b[i] + 2 * self.c[i] * dx + 3 * self.d[i] * dx * dx


def build_ramp_spline(points, min_points, sample_dx):
    if len(points) < min_points:
        raise ValueError(f"Need at least {min_points} points.")

    pts = sorted(points, key=lambda p: p[0])
    cleaned = [pts[0]]
    for p in pts[1:]:
        if p[0] > cleaned[-1][0] + 8:
            cleaned.append(p)

    if len(cleaned) < min_points:
        raise ValueError("Points must have unique x positions and move right.")

    x = [p[0] for p in cleaned]
    y = [p[1] for p in cleaned]

    spline = NaturalCubicSpline(x, y)
    ramp_points = []
    xq = x[0]
    while xq <= x[-1]:
        ramp_points.append((xq, spline.evaluate(xq)))
        xq += sample_dx
    ramp_points.append((x[-1], spline.evaluate(x[-1])))
    return spline, ramp_points


def smooth_flight_path_points(flight_points, step=6.0):
    if len(flight_points) < 3:
        return flight_points

    xs = []
    ys = []
    last_x = None
    for x, y in flight_points:
        if last_x is None or x > last_x + 0.5:
            xs.append(x)
            ys.append(y)
            last_x = x

    if len(xs) < 3:
        return flight_points

    try:
        spline = NaturalCubicSpline(xs, ys)
        smoothed = []
        xq = xs[0]
        while xq <= xs[-1]:
            smoothed.append((xq, spline.evaluate(xq)))
            xq += step
        smoothed.append((xs[-1], ys[-1]))
        return smoothed
    except ValueError:
        return flight_points


@dataclass
class FlightResult:
    launch_speed_mps: float
    launch_angle_deg: float
    flight_distance_m: float
    total_distance_m: float
    net_vertical_drop_m: float
    potential_change_j: float
    friction_loss_j: float
    launch_ke_j: float
