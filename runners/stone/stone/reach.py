"""Out-of-plane wrist approach. Only changes the wrist action, never the objects."""

from math import atan2

from .config import PILE_DRAW, REGISTERED_DRAW
from .policy import at, tray_pose
from .tight import Tight


class Reach(Tight):
    feed_roll = -0.76
    open_roll = 0.195
    rear_roll = 0.515
    front_roll = 0.43
    last_roll = 0.57
    roll_gain = 1.0
    anticipatory = 0.011
    tip_right = 0.0
    tip_left = 0.31
    bridge_roll = 0.51
    bridge_height = 0.008
    bridge_pull = 0.120
    catch_x = -0.243
    catch_z = 0.078
    natural_press = -0.19
    pile_clearance = True
    vertical_exit = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.draw_command = (
            (0.270, 3.2) if self.scenario == "overdraw" else (0.080, 1.4)
        )
        if self.t.pile_layers and self.scenario != "overdraw":
            # Fixed population medians in SI. A single remaining tray
            # slides on the tabletop and needs a slower loaded draw.
            travel, duration = REGISTERED_DRAW if self.t.paired_camera else PILE_DRAW
            self.draw_command = (travel, 1.75 if self.t.pile_layers == 1 else duration)
        if self.scenario in ("natural", "guided_fan"):
            self.left_press = self.natural_press
        if self.scenario in ("adjusted", "less_spread", "guided", "guided_fan"):
            self.spread_angle = 0.30
        if self.scenario == "fixed":
            self.spread_angle = 0.31

    def squeeze(self, n):
        # 3 mm less free-space aperture on the final lift clears the
        # follower link when it passes the third carton. No model changes.
        if (
            n == 5
            and self.scenario in ("adjusted", "firmer", "fixed", "guided", "guided_fan")
            and self.closure_mm is None
        ):
            return self.t.width - 0.03274
        return super().squeeze(n)

    def draw(self, travel=0.080, duration=1.4):
        """Index the folded top tray by bearing against its inner front lip."""
        origin, a = tray_pose(self.d)
        row = -self.t.tray_x / 2
        h = origin[2] + 0.023

        def pos(u, z):
            return [*at(origin, a, u, 0, z), 0.0, 0.0, 0.002, 0.0]

        yield from self.move("over stack", 1.25, L=pos(row + 0.099, 0.134))
        yield from self.move("enter tray", 0.91, L=pos(row + 0.099, h))
        yield from self.move("engage lip", 0.62, L=pos(row + 0.064, h))
        yield from self.move("draw", duration, L=pos(row + 0.061 - travel, h))
        yield from self.move("relieve", 0.35, L=pos(row + 0.093 - travel, h + 0.008))
        yield from self.move("above lip", 0.86, L=pos(row + 0.093 - travel, 0.163))

    def transfer(self):
        if self.t.draw_required:
            yield from self.draw(*self.draw_command)
        yield from super().transfer()

    def actions(self):
        if self.scenario == "overdraw":
            yield from self.draw(*self.draw_command)
            yield from self.move("settle", 1.5)
            return
        yield from super().actions()

    def move(self, phase, secs=0.2, L=None, R=None):
        if (
            self.t.pile_layers
            and self.pile_clearance
            and phase
            in ("over stack", "above lip", "feed approach", "raise tray", "turn")
        ):
            # Preserve clearance relative to the starting top deck up
            # through rotation. Lower only after clearing the feeder.
            L = list(L)
            L[2] += max(0.0, self.env.audit.initial_deck_z - 0.018)
        if self.t.pile_layers and self.vertical_exit and phase == "clear edge":
            # Lift in the gap between opened tray and feeder instead of
            # sweeping leftward into the remaining stock.
            L = [None, None, max(0.196, self.env.audit.initial_deck_z + 0.115)]

        def tilt(pos, angle):
            if pos is None:
                pos = []
            return list(pos) + [None] * (6 - len(pos)) + [angle]

        if phase == "feed approach":
            L = tilt(L, self.feed_roll)
        elif phase == "turn":
            R = tilt(R, self.open_roll)
        elif phase == "reorient":
            L = tilt(L, self.open_roll)
        elif phase == "above folds":
            L = tilt(L, self.open_roll)
            R = tilt(R, self.open_roll)
        elif phase == "park left":
            L = tilt(L, 0.0)
        elif phase == "approach":
            angle = (
                self.last_roll
                if self.index == 7
                else (self.rear_roll if self.index >= 5 else self.front_roll)
            )
            if self.scenario == "tip":
                angle = self.tip_right
            if self.scenario == "bridge" and self.index == 6:
                angle = self.bridge_roll
            R = tilt(R, angle)
        elif phase == "approach tray":
            L = tilt(L, self.tip_left)
        elif self.index >= 0 and phase in ("align", "aim", "place"):
            box = self.d.body(f"box{self.index}")
            error = atan2(box.xmat[7], box.xmat[8])
            R = tilt(
                R,
                self.env.drive.target[1, 6]
                - self.roll_gain * error
                - (self.anticipatory if phase == "place" else 0.0),
            )
        elif phase in ("retreat", "home"):
            R = tilt(R, 0.0)
        yield from super().move(phase, secs, L, R)
