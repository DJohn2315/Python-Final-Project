import math
import os
import random

import pygame

from monkeyConfig import *
from monkeySpline import build_ramp_spline, smooth_flight_path_points
from monkeyPhysics import PhysicsEngine


class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Monkey Flight Program")
        self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("arial", 22)
        self.big_font = pygame.font.SysFont("arial", 30, bold=True)

        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.background = self.load_background("background.jpg")
        self.board_img = self.load_png("board.png", width=140)
        self.monkey_img = self.load_png("monkey.png", height=120)
        self.hill_layers = self.make_hill_layers()

        self.physics = PhysicsEngine()
        self.points = []
        self.spline = None
        self.ramp_points = []
        self.camera_x = 0.0
        self.camera_target_x = 0.0

        self.platform_top_y = PLATFORM_Y
        self.platform_right_x = PLATFORM_X + PLATFORM_W

        self.state = "edit"  # edit, ready, rolling, falling_to_ramp, on_ramp, falling_off_ramp, flying, done, failed
        self.slide_index = 0
        self.entry_y = self.platform_top_y
        self.current_manual_speed = 0.0
        self.flight_points = []
        self.flight_result = None
        self.message = "Draw a ramp in front of the platform, then press SPACE to lock it in."

        self.trick_angle = 0.0
        self.total_trick_rotation = 0.0
        self.next_trick_popup_turn = 360.0
        self.jump_used = False
        self.popups = []

        self.exclamations = ["SICK!", "NICE!", "RAD!", "AWESOME!", "CLEAN!", "WOW!", "BIG AIR!"]
        self.popup_colors = [
            (255, 80, 80), (255, 170, 40), (255, 230, 70),
            (80, 220, 120), (90, 180, 255), (200, 120, 255)
        ]

        self.reset_sprite_to_platform()

    def reset_sprite_to_platform(self):
        self.monkey_world_x = self.platform_right_x - 35
        self.monkey_world_y = self.platform_top_y - MONKEY_RIDE_OFFSET_Y - 20
        self.monkey_vx = 0.0
        self.monkey_vy = 0.0
        self.monkey_angle = 0.0
        self.board_world_x = self.platform_right_x - 35
        self.board_world_y = self.platform_top_y - 20
        self.board_vy = 0.0
        self.board_angle = 0.0

    def load_background(self, name):
        path = os.path.join(self.base_dir, name)
        if os.path.exists(path):
            img = pygame.image.load(path).convert()
            return pygame.transform.smoothscale(img, (SCREEN_W, SCREEN_H))
        surf = pygame.Surface((SCREEN_W, SCREEN_H))
        surf.fill((205, 235, 255))
        return surf

    def load_png(self, name, width=None, height=None):
        path = os.path.join(self.base_dir, name)
        if os.path.exists(path):
            img = pygame.image.load(path).convert_alpha()
        else:
            img = pygame.Surface((200, 120), pygame.SRCALPHA)
            pygame.draw.rect(img, (170, 170, 170), img.get_rect(), border_radius=12)
            pygame.draw.rect(img, (60, 60, 60), img.get_rect(), 3, border_radius=12)

        w, h = img.get_size()
        if width is not None:
            scale = width / w
            return pygame.transform.smoothscale(img, (int(w * scale), int(h * scale)))
        if height is not None:
            scale = height / h
            return pygame.transform.smoothscale(img, (int(w * scale), int(h * scale)))
        return img

    def make_hill_layers(self):
        layers = []
        for width, amp, color, top_y in [
            (SCREEN_W * 3, 14, (82, 186, 62), 520),
            (SCREEN_W * 3, 22, (58, 158, 46), 548),
        ]:
            surf = pygame.Surface((width, SCREEN_H), pygame.SRCALPHA)
            pts = []
            for x in range(0, width + 1, 10):
                y = top_y + amp * math.sin(x / 120.0) + 8 * math.sin(x / 47.0)
                pts.append((x, y))
            pts.extend([(width, SCREEN_H), (0, SCREEN_H)])
            pygame.draw.polygon(surf, color, pts)
            layers.append(surf)
        return layers

    def add_popup(self, text, world_x, world_y):
        self.popups.append({
            "text": text,
            "x": world_x,
            "y": world_y,
            "age": 0.0,
            "duration": 1.0,
            "color": random.choice(self.popup_colors),
        })

    def clear(self):
        self.points = []
        self.spline = None
        self.ramp_points = []
        self.flight_points = []
        self.physics.reset()
        self.state = "edit"
        self.camera_x = 0.0
        self.camera_target_x = 0.0
        self.flight_result = None
        self.current_manual_speed = 0.0
        self.jump_used = False
        self.trick_angle = 0.0
        self.total_trick_rotation = 0.0
        self.next_trick_popup_turn = 360.0
        self.popups = []
        self.reset_sprite_to_platform()
        self.message = "Draw a ramp in front of the platform, then press SPACE to lock it in."

    def lock_ramp(self):
        try:
            self.spline, self.ramp_points = build_ramp_spline(self.points, MIN_POINTS, RAMP_SAMPLE_DX)
        except ValueError as e:
            self.message = str(e)
            return

        if self.ramp_points[0][0] <= self.platform_right_x + 20:
            self.message = "Start the ramp a bit farther in front of the platform."
            return

        self.state = "ready"
        self.current_manual_speed = 0.0
        self.jump_used = False
        self.trick_angle = 0.0
        self.total_trick_rotation = 0.0
        self.next_trick_popup_turn = 360.0
        self.flight_points = []
        self.flight_result = None
        self.physics.reset()
        self.popups = []
        self.reset_sprite_to_platform()
        self.message = "Ramp locked. Use RIGHT ARROW to roll toward the ramp."

    def world_to_screen(self, x, y):
        return int(x - self.camera_x), int(y)

    def add_point(self, pos):
        x, y = pos
        y = max(120, min(y, GROUND_Y - 40))
        world_x = x + self.camera_x
        if self.points and world_x <= self.points[-1][0] + 8:
            self.message = "Each new point must be farther right than the previous point."
            return
        if world_x < self.platform_right_x + 30:
            self.message = "Draw the ramp in front of the platform."
            return
        self.points.append((world_x, y))
        self.message = f"Added point {len(self.points)}."

    def begin_ramp_entry_from_landing(self):
        self.state = "on_ramp"
        self.jump_used = False
        nearest_index = min(range(len(self.ramp_points)), key=lambda i: abs(self.ramp_points[i][0] - self.board_world_x))
        self.slide_index = nearest_index
        self.entry_y = self.platform_top_y

        # carrying speed from fall onto ramp
        entry_speed = max(math.hypot(self.monkey_vx, self.monkey_vy), RAMP_ENTRY_SPEED_PXPS)
        self.physics.start_with_entry_speed(entry_speed)

        self.board_world_x, ramp_y = self.ramp_points[self.slide_index]
        self.board_world_y = ramp_y
        self.monkey_world_x = self.board_world_x
        self.monkey_world_y = ramp_y - MONKEY_RIDE_OFFSET_Y
        self.board_vy = 0.0
        self.monkey_vy = 0.0
        self.message = "Ride the ramp. Press UP at the end for a jump boost."

    def begin_fall_off_ramp(self):
        self.state = "falling_off_ramp"
        self.monkey_vx = 0.0
        self.monkey_vy = 0.0
        self.board_vy = 0.0
        self.message = "Out of speed!"

    def try_jump_boost(self):
        if self.state != "on_ramp" or self.jump_used or not self.ramp_points:
            return
        end_x = self.ramp_points[-1][0]
        if abs(self.board_world_x - end_x) <= BOOST_WINDOW_PX:
            self.jump_used = True
            self.add_popup(random.choice(self.exclamations), self.monkey_world_x, self.monkey_world_y - 50)
        else:
            self.jump_used = True

    def launch_from_ramp(self):
        launch_index = self.physics.state.last_launch_index
        launch_x, launch_y = self.ramp_points[launch_index]
        tangent_angle_rad = math.atan2(self.spline.derivative(launch_x), 1.0)
        launch_angle_deg = -math.degrees(tangent_angle_rad)

        self.flight_result, base_vx, base_vy = self.physics.build_flight_result(
            self.ramp_points, launch_index, launch_angle_deg, entry_y=self.entry_y
        )

        self.monkey_world_x = launch_x
        self.monkey_world_y = launch_y - MONKEY_RIDE_OFFSET_Y
        self.board_world_x = launch_x
        self.board_world_y = launch_y + BOARD_OFFSET_Y
        self.monkey_vx = base_vx
        self.monkey_vy = base_vy

        if self.jump_used and abs(launch_x - self.ramp_points[-1][0]) <= BOOST_WINDOW_PX + 2:
            self.monkey_vx, self.monkey_vy = self.physics.add_jump_boost_pxps(self.monkey_vx, self.monkey_vy, BOOST_SPEED_PXPS)
            speed_mps = math.hypot(self.monkey_vx, self.monkey_vy) / PIXELS_PER_METER
            self.flight_result.launch_speed_mps = speed_mps
            self.flight_result.launch_angle_deg = -math.degrees(math.atan2(self.monkey_vy, max(1e-6, self.monkey_vx)))

        self.monkey_angle = math.degrees(tangent_angle_rad) if self.monkey_vx or self.monkey_vy else 0.0
        self.board_angle = self.monkey_angle
        self.board_vy = 80.0
        self.flight_points = [(self.monkey_world_x, self.monkey_world_y)]
        self.trick_angle = 0.0
        self.total_trick_rotation = 0.0
        self.next_trick_popup_turn = 360.0
        self.state = "flying"
        self.message = "Flying..."

    def update_ready_or_rolling(self, dt, keys):
        if self.state == "ready":
            self.state = "rolling"
        if keys[pygame.K_RIGHT]:
            self.current_manual_speed = min(MANUAL_MAX_SPEED_PXPS, self.current_manual_speed + PUSH_ACCEL_PXPS2 * dt)
        else:
            self.current_manual_speed = max(0.0, self.current_manual_speed - BRAKE_ACCEL_PXPS2 * dt)

        self.monkey_world_x += self.current_manual_speed * dt
        self.board_world_x = self.monkey_world_x
        self.monkey_world_y = self.platform_top_y - MONKEY_RIDE_OFFSET_Y
        self.board_world_y = self.platform_top_y

        if self.board_world_x >= self.platform_right_x:
            self.state = "falling_to_ramp"
            self.monkey_vx = self.current_manual_speed
            self.board_vy = 0.0
            self.monkey_vy = 0.0
            self.message = "Off the platform!"

    def update_falling_to_ramp(self, dt):
        self.monkey_vy += GRAVITY_PXPS2 * dt
        self.board_vy += GRAVITY_PXPS2 * dt
        self.monkey_world_x += self.monkey_vx * dt
        self.board_world_x += self.monkey_vx * dt
        self.monkey_world_y += self.monkey_vy * dt
        self.board_world_y += self.board_vy * dt
        self.monkey_angle = math.degrees(math.atan2(self.monkey_vy, max(1e-6, self.monkey_vx)))
        self.board_angle = self.monkey_angle

        if self.ramp_points and self.ramp_points[0][0] <= self.board_world_x <= self.ramp_points[-1][0]:
            ramp_y = self.spline.evaluate(self.board_world_x)
            if self.board_world_y >= ramp_y:
                self.begin_ramp_entry_from_landing()
                return

        if self.board_world_y >= GROUND_Y:
            self.board_world_y = GROUND_Y
            self.monkey_world_y = GROUND_Y - MONKEY_RIDE_OFFSET_Y
            self.state = "failed"
            self.current_manual_speed = 0.0
            self.message = "Fail! The monkey hit the ground."

    def update_on_ramp(self, dt):
        steps = max(1, int(260 * dt))
        for _ in range(steps):
            action, value = self.physics.update_on_ramp(self.ramp_points, self.slide_index)
            if action == "launch":
                self.slide_index = value
                self.launch_from_ramp()
                return
            if action == "fall":
                self.slide_index = value
                self.board_world_x, self.board_world_y = self.ramp_points[self.slide_index]
                self.monkey_world_x = self.board_world_x
                self.monkey_world_y = self.board_world_y - MONKEY_RIDE_OFFSET_Y
                self.begin_fall_off_ramp()
                return
            self.slide_index = value

        self.board_world_x, self.board_world_y = self.ramp_points[self.slide_index]
        look_index = min(self.slide_index + 2, len(self.ramp_points) - 1)
        nx, ny = self.ramp_points[look_index]
        self.board_angle = math.degrees(math.atan2(ny - self.board_world_y, nx - self.board_world_x))
        self.monkey_world_x = self.board_world_x
        self.monkey_world_y = self.board_world_y - MONKEY_RIDE_OFFSET_Y
        self.monkey_angle = self.board_angle

    def update_falling_off_ramp(self, dt):
        self.monkey_vy += GRAVITY_PXPS2 * dt
        self.board_vy += GRAVITY_PXPS2 * dt

        self.monkey_world_y += self.monkey_vy * dt
        self.board_world_y += self.board_vy * dt

        self.monkey_angle = math.degrees(math.atan2(self.monkey_vy, 1e-6))
        self.board_angle = self.monkey_angle

        if self.board_world_y >= GROUND_Y:
            self.board_world_y = GROUND_Y
            self.monkey_world_y = GROUND_Y - MONKEY_RIDE_OFFSET_Y
            self.state = "failed"
            self.message = "Fail! The monkey ran out of speed and fell off the ramp."

    def update_flying(self, dt, keys):
        rotation_delta = 0.0
        if keys[pygame.K_LEFT]:
            rotation_delta -= TRICK_ROT_SPEED_DPS * dt
        if keys[pygame.K_RIGHT]:
            rotation_delta += TRICK_ROT_SPEED_DPS * dt

        self.trick_angle += rotation_delta
        self.total_trick_rotation += abs(rotation_delta)

        while self.total_trick_rotation >= self.next_trick_popup_turn:
            self.add_popup(random.choice(self.exclamations), self.monkey_world_x, self.monkey_world_y - 50)
            self.next_trick_popup_turn += 360.0

        self.monkey_vy += GRAVITY_PXPS2 * dt
        self.monkey_world_x += self.monkey_vx * dt
        self.monkey_world_y += self.monkey_vy * dt

        base_angle = math.degrees(math.atan2(self.monkey_vy, max(1e-6, self.monkey_vx)))
        self.monkey_angle = base_angle + self.trick_angle
        self.board_angle = base_angle + self.trick_angle

        if not self.flight_points or math.hypot(
            self.monkey_world_x - self.flight_points[-1][0],
            self.monkey_world_y - self.flight_points[-1][1]
        ) > 10:
            self.flight_points.append((self.monkey_world_x, self.monkey_world_y))

        self.board_vy += GRAVITY_PXPS2 * 0.85 * dt
        self.board_world_x += self.monkey_vx * dt
        self.board_world_y += self.board_vy * dt

        self.camera_target_x = max(0.0, self.monkey_world_x - WORLD_PAN_MARGIN) * CAMERA_PAN_SCALE

        if self.monkey_world_y >= GROUND_Y - 60:
            self.monkey_world_y = GROUND_Y - 60
            if not self.flight_points or self.flight_points[-1] != (self.monkey_world_x, self.monkey_world_y):
                self.flight_points.append((self.monkey_world_x, self.monkey_world_y))
            self.state = "done"
            self.message = "Flight complete. Press C to clear or SPACE to lock a new ramp."

    def update_popups(self, dt):
        kept = []
        for p in self.popups:
            p["age"] += dt
            p["y"] -= 25 * dt
            if p["age"] < p["duration"]:
                kept.append(p)
        self.popups = kept

    def update(self, dt, keys):
        if self.state in ("ready", "rolling"):
            self.update_ready_or_rolling(dt, keys)
        elif self.state == "falling_to_ramp":
            self.update_falling_to_ramp(dt)
        elif self.state == "on_ramp":
            self.update_on_ramp(dt)
        elif self.state == "falling_off_ramp":
            self.update_falling_off_ramp(dt)
        elif self.state == "flying":
            self.update_flying(dt, keys)

        self.update_popups(dt)
        self.camera_x += (self.camera_target_x - self.camera_x) * min(1.0, dt * 5.0)

    def draw_background(self):
        self.screen.blit(self.background, (0, 0))
        layer1, layer2 = self.hill_layers
        x1 = -((self.camera_x * HILL_SPEED_FACTOR_1) % layer1.get_width())
        x2 = -((self.camera_x * HILL_SPEED_FACTOR_2) % layer2.get_width())
        self.screen.blit(layer1, (x1, 0))
        self.screen.blit(layer1, (x1 + layer1.get_width(), 0))
        self.screen.blit(layer2, (x2, 0))
        self.screen.blit(layer2, (x2 + layer2.get_width(), 0))
        pygame.draw.rect(self.screen, (84, 185, 67), (0, GROUND_Y, SCREEN_W, SCREEN_H - GROUND_Y))

    def draw_platform(self):
        sx, sy = self.world_to_screen(PLATFORM_X, PLATFORM_Y)
        pygame.draw.rect(self.screen, PLATFORM_COLOR, (sx, sy, PLATFORM_W, PLATFORM_H))
        pygame.draw.rect(self.screen, (80, 80, 90), (sx, sy, PLATFORM_W, PLATFORM_H), 3)
        support_w = 36
        support_x = sx + PLATFORM_W // 2 - support_w // 2
        support_y = sy + PLATFORM_H
        support_h = GROUND_Y - support_y
        pygame.draw.rect(self.screen, (120, 120, 130), (support_x, support_y, support_w, max(0, support_h)))
        pygame.draw.rect(self.screen, (80, 80, 90), (support_x, support_y, support_w, max(0, support_h)), 3)

    def draw_ramp(self):
        if self.ramp_points:
            pts = [self.world_to_screen(x, y) for x, y in self.ramp_points]
            if len(pts) >= 2:
                fill_pts = pts + [(pts[-1][0], SCREEN_H), (pts[0][0], SCREEN_H)]
                pygame.draw.polygon(self.screen, (240, 240, 240), fill_pts)
                pygame.draw.lines(self.screen, RAMP_COLOR, False, pts, 6)

        for p in self.points:
            sp = self.world_to_screen(*p)
            pygame.draw.circle(self.screen, POINT_COLOR, sp, 6)

    def draw_flight_path(self):
        smooth_points = smooth_flight_path_points(self.flight_points)
        if len(smooth_points) < 2:
            return
        pts = [self.world_to_screen(x, y) for x, y in smooth_points]
        pygame.draw.lines(self.screen, PATH_COLOR, False, pts, 3)

    def draw_sprite(self, image, world_x, world_y, angle_deg):
        rotated = pygame.transform.rotozoom(image, -angle_deg, 1.0)
        sx, sy = self.world_to_screen(world_x, world_y)
        rect = rotated.get_rect(center=(sx, sy))
        self.screen.blit(rotated, rect)

    def draw_popups(self):
        for p in self.popups:
            alpha = max(0, int(255 * (1.0 - p["age"] / p["duration"])))
            img = self.big_font.render(p["text"], True, p["color"])
            img = img.convert_alpha()
            img.set_alpha(alpha)
            sx, sy = self.world_to_screen(p["x"], p["y"])
            rect = img.get_rect(center=(sx, sy))
            self.screen.blit(img, rect)

    def draw_ui(self):
        lines = [
            "Left click: add ramp point | U: undo | C: clear | SPACE: lock ramp | RIGHT: move | UP: jump boost | LEFT/RIGHT in air: trick",
            self.message,
            f"Scale: {PIXELS_PER_METER:.0f} px/m   Mass: {SPRITE_MASS_KG:.1f} kg   Gravity: {GRAVITY_MPS2:.2f} m/s^2",
        ]
        if self.flight_result is not None:
            lines.append(
                f"Net vertical drop: {self.flight_result.net_vertical_drop_m:.2f} m   Launch speed: {self.flight_result.launch_speed_mps:.2f} m/s   Launch angle: {self.flight_result.launch_angle_deg:.1f} deg"
            )
            lines.append(
                f"Flight distance: {self.flight_result.flight_distance_m:.2f} m   Total distance: {self.flight_result.total_distance_m:.2f} m"
            )
            lines.append(
                f"Net PE change: {self.flight_result.potential_change_j:.2f} J   Friction loss: {self.flight_result.friction_loss_j:.2f} J   Launch KE: {self.flight_result.launch_ke_j:.2f} J"
            )
        y = 12
        for i, line in enumerate(lines):
            img = self.big_font.render(line, True, TEXT_COLOR) if i == 1 else self.font.render(line, True, TEXT_COLOR)
            self.screen.blit(img, (12, y))
            y += img.get_height() + 8

    def draw(self):
        self.draw_background()
        self.draw_platform()
        self.draw_ramp()
        self.draw_flight_path()
        self.draw_sprite(self.board_img, self.board_world_x, self.board_world_y + BOARD_OFFSET_Y, self.board_angle)
        self.draw_sprite(self.monkey_img, self.monkey_world_x, self.monkey_world_y, self.monkey_angle)
        self.draw_popups()
        self.draw_ui()
        pygame.display.flip()

    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0
            keys = pygame.key.get_pressed()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_c:
                        self.clear()
                    elif event.key == pygame.K_u and self.state == "edit" and self.points:
                        self.points.pop()
                        self.message = "Removed last point."
                    elif event.key == pygame.K_SPACE:
                        if self.state in ("edit", "done", "failed"):
                            self.lock_ramp()
                    elif event.key == pygame.K_UP:
                        self.try_jump_boost()
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self.state == "edit":
                        self.add_point(event.pos)

            self.update(dt, keys)
            self.draw()

        pygame.quit()


if __name__ == "__main__":
    Game().run()
