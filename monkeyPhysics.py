import math
from dataclasses import dataclass

from monkeyConfig import (
    GRAVITY_MPS2,
    GRAVITY_PXPS2,
    GROUND_Y,
    PIXELS_PER_METER,
    ROLLING_FRICTION_COEFF,
    SPRITE_MASS_KG,
    LAUNCH_SPEED_SCALE,
)
from monkeySpline import FlightResult


@dataclass
class RampMotionState:
    current_ke_j: float = 0.0
    cumulative_friction_j: float = 0.0
    has_started_ramp_motion: bool = False
    last_launch_index: int = 0


class PhysicsEngine:
    def __init__(self):
        self.reset()

    def reset(self):
        self.state = RampMotionState()

    def start_with_entry_speed(self, entry_speed_pxps):
        entry_speed_mps = entry_speed_pxps / PIXELS_PER_METER
        self.state = RampMotionState(
            current_ke_j=0.5 * SPRITE_MASS_KG * entry_speed_mps * entry_speed_mps
        )

    def segment_energy_update(self, ramp_points, i0, i1):
        x0, y0 = ramp_points[i0]
        x1, y1 = ramp_points[i1]

        ds_m = math.hypot(x1 - x0, y1 - y0) / PIXELS_PER_METER
        dy_m = (y1 - y0) / PIXELS_PER_METER

        delta_pe_to_ke_j = SPRITE_MASS_KG * GRAVITY_MPS2 * dy_m
        friction_j = ROLLING_FRICTION_COEFF * SPRITE_MASS_KG * GRAVITY_MPS2 * ds_m
        new_ke = self.state.current_ke_j + delta_pe_to_ke_j - friction_j
        return new_ke, friction_j

    def update_on_ramp(self, ramp_points, current_index):
        if current_index >= len(ramp_points) - 1:
            self.state.last_launch_index = current_index
            return ("launch", current_index)

        next_index = current_index + 1
        _, curr_y = ramp_points[current_index]
        _, next_y = ramp_points[next_index]

        if not self.state.has_started_ramp_motion:
            if next_y > curr_y:
                self.state.has_started_ramp_motion = True
            else:
                self.state.last_launch_index = current_index
                self.state.current_ke_j = 0.0
                return ("fall", current_index)

        new_ke, friction_j = self.segment_energy_update(ramp_points, current_index, next_index)

        # fail when energy is exhausted anywhere on the ramp
        if new_ke <= 0:
            self.state.last_launch_index = current_index
            self.state.current_ke_j = 0.0
            return ("fall", current_index)

        self.state.current_ke_j = new_ke
        self.state.cumulative_friction_j += friction_j
        return ("advance", next_index)

    def add_jump_boost_pxps(self, current_vx_pxps, current_vy_pxps, boost_pxps):
        speed = math.hypot(current_vx_pxps, current_vy_pxps)
        boosted_vy = current_vy_pxps - boost_pxps
        boosted_speed = math.hypot(current_vx_pxps, boosted_vy)
        added_ke_j = 0.5 * SPRITE_MASS_KG * (
            (boosted_speed / PIXELS_PER_METER) ** 2
            - (speed / PIXELS_PER_METER) ** 2
        )
        if added_ke_j > 0:
            self.state.current_ke_j += added_ke_j
        return current_vx_pxps, boosted_vy

    def compute_net_vertical_drop_m(self, ramp_points, launch_index, entry_y=None):
        if launch_index < 0:
            return 0.0
        start_y = entry_y if entry_y is not None else ramp_points[0][1]
        net_drop_px = max(0.0, ramp_points[0][1] - start_y)
        for i in range(1, launch_index + 1):
            net_drop_px += ramp_points[i][1] - ramp_points[i - 1][1]
        return net_drop_px / PIXELS_PER_METER

    def estimate_flight_distance_px(self, x0_px, y0_px, vx_pxps, vy_pxps):
        if abs(vx_pxps) < 1e-6:
            return 0.0

        a = 0.5 * GRAVITY_PXPS2
        b = vy_pxps
        c = y0_px - (GROUND_Y - 60)

        disc = b * b - 4 * a * c
        if disc < 0:
            return 0.0

        t1 = (-b + math.sqrt(disc)) / (2 * a)
        t2 = (-b - math.sqrt(disc)) / (2 * a)
        t = max(t1, t2, 0.0)
        return max(0.0, vx_pxps * t)

    def build_flight_result(self, ramp_points, launch_index, launch_angle_deg, entry_y=None):
        launch_x, launch_y = ramp_points[launch_index]
        launch_ke_j = max(0.0, self.state.current_ke_j)
        launch_speed_mps = math.sqrt(2.0 * launch_ke_j / SPRITE_MASS_KG) if launch_ke_j > 0 else 0.0
        launch_speed_pxps = launch_speed_mps * PIXELS_PER_METER * LAUNCH_SPEED_SCALE

        if launch_index == 0 or launch_speed_mps <= 1e-9:
            vx_pxps = 0.0
            vy_pxps = 0.0
            launch_angle_deg = 0.0
        else:
            angle_rad = math.radians(-launch_angle_deg)
            vx_pxps = launch_speed_pxps * math.cos(angle_rad)
            vy_pxps = launch_speed_pxps * math.sin(angle_rad)

        flight_distance_px = self.estimate_flight_distance_px(
            launch_x, launch_y - 56.0, vx_pxps, vy_pxps
        )
        total_distance_px = (launch_x - ramp_points[0][0]) + flight_distance_px
        net_vertical_drop_m = self.compute_net_vertical_drop_m(
            ramp_points, launch_index, entry_y=entry_y
        )
        potential_change_j = SPRITE_MASS_KG * GRAVITY_MPS2 * net_vertical_drop_m

        result = FlightResult(
            launch_speed_mps=launch_speed_mps * LAUNCH_SPEED_SCALE,
            launch_angle_deg=launch_angle_deg,
            flight_distance_m=flight_distance_px / PIXELS_PER_METER,
            total_distance_m=total_distance_px / PIXELS_PER_METER,
            net_vertical_drop_m=net_vertical_drop_m,
            potential_change_j=potential_change_j,
            friction_loss_j=self.state.cumulative_friction_j,
            launch_ke_j=launch_ke_j,
        )
        return result, vx_pxps, vy_pxps
