"""All quantities in SI. Geometry is conditional on a candidate retail SKU."""

import json
from dataclasses import asdict, dataclass, replace
from math import isfinite, pi
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIDES = ("left", "right")
WALLS = ("west", "east", "south", "north")
STARTS = ("full", "folded", "open")
# Fallback values reproduce the original shared material parameters exactly.
PAIR_FRICTION = {
    "pile_mu": "tray_mu",
    "table_tray_mu": "table_mu",
    "pad_tray_mu": "pad_mu",
}
# Effective centered pinhole fitted jointly to carton and printed rail
# measurements. Retain the earlier expert camera as a separate view.
PAIRED_CAMERA = (
    101.4110910137,
    161.0290033705,
    0.85859378723,
    0.01833367669,
    0.01280978617,
    0.10511282414,
    -0.64958314014,
    0.76084613981,
)
PILE_DRAW = (0.09342616952493998, 1.1475000759605631)
REGISTERED_DRAW = (0.10027678984977076, 1.1474474718962007)


@dataclass(frozen=True)
class Task:
    start: str = (
        "full"  # full includes transfer, folded starts on table, open isolates packing
    )
    count: int = 5
    slots: int = 5
    hand: str = "ideal"
    wrist_roll: bool = False
    reach_limit: float = 0.0
    shoulder_x: float = -0.00519
    shoulder_y: float = -0.80383
    shoulder_z: float = 0.74572
    shoulder_span: float = 0.54540
    tool_to_wrist: float = 0.26937
    closed_loop_k: float = 80.0
    drive_torque: float = 4.6
    face_height: float = 0.055
    chamfer_drop: float = 0.0038
    lip_width: float = 0.002
    max_gap: float = 0.112
    rows: int = 2
    # 3.1 x 9.4 x 13.55 in. The vertical axis is last.
    width: float = 0.07874
    depth: float = 0.23876
    height: float = 0.34417
    mass: float = 0.84
    com_z: float = 0.0  # relative to the geometric center
    carton_mu: float = 0.38
    # A low-order model of local indentation under the opposing flat pads.
    # With compliant=False the carton is a single rigid prism.
    compliant: bool = True
    face_k: float = 11500.0
    face_c: float = 13.0
    face_stroke: float = 0.006
    # Optional independent pair of lower compressive panels.
    lower: bool = False
    lower_k: float = 1700.0
    lower_c: float = 12.0
    lower_stroke: float = 0.011
    toe_width: float = 0.007
    toe_height: float = 0.013
    shoulder: float = 0.0038
    stock_gap: float = 0.004
    row_gap: float = 0.006
    stock_left: float = 0.299
    stock_front: float = -0.174
    table_length: float = 1.66
    table_depth: float = 0.736
    table_y: float = 0.034
    table_mu: float = 0.44
    tray_x: float = 0.430
    tray_y: float = 0.250
    tray_h: float = 0.052
    board: float = 0.003
    floor: float = 0.004
    base_mass: float = 0.085
    wall_density: float = 0.70  # kg/m^2
    tray_mu: float = 0.48
    crease_k: float = 0.15
    crease_c: float = 0.0026
    corner_k: float = 0.24
    fold_angle: float = 0.225
    open_angle: float = pi / 2
    feed_x: float = -0.594
    overhang: float = 0.044
    spare: bool = True
    feed_stagger: float = 0.061
    # Two independent driven jaws per wrist, synchronized commands only.
    pad_mu: float = 0.90
    pad_t: float = 0.004
    pad_length: float = 0.048
    pad_breadth: float = 0.034
    force_limit: float = 28.0
    jaw_k: float = 6000.0
    dt: float = 0.001
    control_dt: float = 0.04
    solref: float = 0.002
    impratio: float = 20.0
    horizon_s: float = 100.0
    dwell: float = 0.8
    tilt_tolerance_deg: float = 4.0
    # Jitter amplitudes. Zero is the deterministic reference experiment.
    jitter_xy: float = 0.0
    jitter_yaw: float = 0.0
    material_variation: float = 0.0
    # Legacy panel stop in rad. Zero removes the joint range entirely.
    wall_limit: float = 1.675
    # N m/rad of extra passive resistance only beyond the open angle.
    overfold_k: float = 0.0
    # Begin inside the near table edge. Expose a graspable lip by contact.
    draw_required: bool = False
    # 0 selects the historical one/two-tray geometry. Explicit piles count
    # the target tray too, and enable contact with its own folded panels.
    pile_layers: int = 0
    paired_camera: bool = False
    pile_mu: float | None = None
    table_tray_mu: float | None = None
    pad_tray_mu: float | None = None
    # Optional, explicitly folded target. Legacy profiles omit these keys in exports.
    gussets: bool = False
    seam_k: float = 1800.0
    seam_c: float = 0.55
    short_fold: float = 0.168
    crease_drag: float = 0.018
    crease_loss: float = 0.012
    rail_ratio: float = 0.52
    diagonal_drag: float = 0.00165
    rail_cells: int = 0
    rail_root: float = 1.65
    rail_shear: float = 0.028
    rail_bend: float = 0.012
    # Kept for serialized scene compatibility. The current model uses
    # panel_tc and strip_slack instead of a linear membrane spring.
    rail_membrane: float = 3200.0
    panel_tc: float = 0.003
    # Slack in the adhesive corner and the paper mesh before a tensile
    # reaction develops. These distances are not opening-angle limits.
    corner_slack: float = 0.0012
    strip_slack: float = 0.0009
    tension_tc: float = 0.001

    @property
    def pair_keys(self):
        return tuple(k for k in PAIR_FRICTION if getattr(self, k) is not None)

    def friction(self, key):
        value = getattr(self, key)
        return getattr(self, PAIR_FRICTION[key]) if value is None else value

    def __post_init__(self):
        if any(
            not isinstance(x, (int, float)) or not isfinite(x)
            for k, x in self.to_dict().items()
            if k not in ("start", "hand")
        ):
            raise ValueError("non-finite or invalid task parameter")
        if any(type(n) is not int for n in (self.count, self.slots, self.rows)):
            raise ValueError("carton and row counts must be integers")
        if any(
            isinstance(getattr(self, k), bool) or getattr(self, k) < 0
            for k in self.pair_keys
        ):
            raise ValueError("invalid material pair friction")
        if (
            self.start not in STARTS
            or not 1 <= self.count <= min(self.slots, self.ncartons)
            or self.slots not in (5, 6)
            or self.rows not in (1, 2)
        ):
            raise ValueError(
                "start=full|folded|open, count=1..min(slots, stock), slots=5|6, rows=1..2"
            )
        if (
            min(
                self.width,
                self.depth,
                self.height,
                self.mass,
                self.pad_t,
                self.base_mass,
                self.floor,
                self.board,
                self.tray_h,
                self.dt,
                self.control_dt,
                self.solref,
                self.jaw_k,
                self.force_limit,
                self.dwell,
                self.horizon_s,
                self.impratio,
                self.max_gap,
                self.closed_loop_k,
                self.drive_torque,
                self.face_height,
                self.face_stroke,
                self.pad_length,
                self.pad_breadth,
                self.table_length,
                self.table_depth,
                self.wall_density,
                self.shoulder,
                self.lip_width,
                self.chamfer_drop,
            )
            <= 0
        ):
            raise ValueError("positive scales required")
        if (
            min(
                self.jitter_xy,
                self.jitter_yaw,
                self.face_k,
                self.face_c,
                self.carton_mu,
                self.table_mu,
                self.tray_mu,
                self.pad_mu,
                self.crease_c,
                self.crease_k,
                self.corner_k,
                self.overfold_k,
            )
            < 0
        ):
            raise ValueError("negative friction, stiffness, damping or jitter")
        if not 0 <= self.fold_angle < self.open_angle <= 1.75:
            raise ValueError("invalid fold angles")
        if self.wall_limit and not self.open_angle <= self.wall_limit <= pi:
            raise ValueError("wall_limit must be zero or between open_angle and pi")
        if self.draw_required and (
            not self.wrist_roll or self.overhang > 0 or self.feed_stagger != 0
        ):
            raise ValueError(
                "tray draw requires aligned inboard folded trays and wrist roll"
            )
        if type(self.pile_layers) is not int or not 0 <= self.pile_layers <= 24:
            raise ValueError("pile_layers must be an integer from 0 through 24")
        if type(self.paired_camera) is not bool or (
            self.paired_camera and not self.pile_layers
        ):
            raise ValueError("the registered rig requires explicit folded trays")
        if (
            type(self.gussets) is not bool
            or self.gussets
            and (
                not self.paired_camera
                or not 0.04 < self.short_fold < 0.50
                or min(
                    self.seam_k,
                    self.seam_c,
                    self.crease_drag,
                    self.crease_loss,
                    self.rail_ratio,
                    self.diagonal_drag,
                    self.rail_root,
                    self.rail_shear,
                    self.rail_bend,
                    self.rail_membrane,
                    self.panel_tc,
                )
                < 0
                or self.tray_h * 2.5 >= self.tray_y
                or not (
                    0 <= self.corner_slack < 0.003
                    and 0 <= self.strip_slack < 0.0025
                    and self.tension_tc > 0
                    and self.panel_tc > 0
                )
                or type(self.rail_cells) is not int
                or self.rail_cells not in (0, 4, 6, 8, 10, 12)
            )
        ):
            raise ValueError("invalid diagonal-fold data or incompatible scene")
        if self.rail_cells and not self.gussets:
            raise ValueError("the faceted rail requires diagonal folds")
        if self.pile_layers and (
            not self.draw_required
            or self.wall_limit
            or not self.overfold_k
            or self.spare != (self.pile_layers > 1)
            or not self.crease_k
        ):
            raise ValueError("use Task.pile(layers=...) for aligned passive stacks")
        narrowest = self.width - 2 * self.lower_stroke if self.lower else self.width
        if (
            self.stock_gap < 0
            or self.row_gap < 0
            or self.tray_x < narrowest * self.slots + self.board
            or self.tray_y < self.depth + self.board
        ):
            raise ValueError("overlapping cartons or impossible tray capacity")
        if self.lower and (
            not self.compliant
            or self.hand != "2f85"
            or min(self.lower_stroke, self.lower_k, self.toe_height) <= 0
            or self.lower_c < 0
            or not 0 <= self.toe_width <= self.lower_stroke
            or self.lower_stroke * 4 >= self.width
        ):
            raise ValueError("invalid lower panel configuration")
        if self.hand not in ("ideal", "2f85"):
            raise ValueError("unknown gripper")
        if self.wrist_roll and (not self.lower or self.hand != "2f85"):
            raise ValueError("use Task.reach() for the 6-DoF wrist model")
        if self.reach_limit < 0 or self.tool_to_wrist <= 0 or self.shoulder_span <= 0:
            raise ValueError("invalid arm envelope dimensions")
        if not 0 < self.tilt_tolerance_deg <= 12:
            raise ValueError("unsupported seated tilt tolerance")
        if (self.hand == "2f85") != (self.slots == 6):
            raise ValueError("Use Task.display() for the 2F-85 six-slot geometry")
        if self.hand == "2f85" and self.max_gap > 0.085:
            raise ValueError("2F-85 has an 85 mm nominal stroke")
        if (
            (self.face_stroke + self.lip_width) * 2 >= self.width
            or (self.shoulder + self.lip_width) * 2 >= self.width
            or not self.chamfer_drop < self.face_height < self.height
            or (
                self.lower
                and 2 * self.toe_height >= self.height - self.face_height - 0.0001
            )
        ):
            raise ValueError("invalid carton face or stroke")
        if abs(self.com_z) >= self.height / 2 or not 0 <= self.material_variation < 1:
            raise ValueError("invalid center of mass or randomization range")
        if self.substeps < 1 or abs(self.substeps * self.dt - self.control_dt) > 1e-9:
            raise ValueError("control_dt must be a multiple of dt")

    @classmethod
    def display(cls, **kw):
        """Six-carton experiment using 2F-85 linkages. Model hypotheses, not measured values."""
        pars = {
            "count": 6,
            "slots": 6,
            "hand": "2f85",
            "max_gap": 0.085,
            "pad_t": 0.008,
            "pad_breadth": 0.022,
            "pad_length": 0.0375,
            "tray_x": 0.495,
            "tray_y": 0.250,
            "face_k": 2200.0,
            "face_c": 9.0,
            "face_stroke": 0.0165,
            "face_height": 0.063,
            "shoulder": 0.005,
            "chamfer_drop": 0.015,
            "lip_width": 0.0175,
            "stock_gap": 0.004,
            "feed_stagger": 0.079,
            "horizon_s": 200.0,
        }
        pars.update(kw)
        return cls(**pars)

    @classmethod
    def tight(cls, **kw):
        """Narrow tray hypothesis with contact-driven compression below the shoulder."""
        return cls.display(**({"lower": True, "tray_x": 0.430} | kw))

    @classmethod
    def reach(cls, **kw):
        """Add a roll servo and a necessary radial reach condition, not arm IK."""
        return cls.tight(**({"wrist_roll": True, "reach_limit": 0.928} | kw))

    @classmethod
    def elastic(cls, **kw):
        """No mechanical stops at the tray folds. Post-opening stiffness is a prior."""
        return cls.reach(**({"wall_limit": 0.0, "overfold_k": 3.0} | kw))

    @classmethod
    def stack(cls, **kw):
        """Start with the front rims aligned, 35 mm inside the table edge."""
        return cls.reach(
            **({"draw_required": True, "feed_stagger": 0.0, "overhang": -0.035} | kw)
        )

    @classmethod
    def stack_elastic(cls, **kw):
        """Combine the inboard start with passive post-opening resistance."""
        return cls.stack(**({"wall_limit": 0.0, "overfold_k": 3.0} | kw))

    @classmethod
    def pile(cls, layers=11, **kw):
        """A stack of separate folded trays. A layer count is a hypothesis."""
        if type(layers) is not int or layers < 1:
            raise ValueError("at least one explicit layer is required")
        return cls.stack_elastic(
            **(
                {
                    "overhang": 0.0,
                    "dt": 0.0005,
                    "pile_layers": layers,
                    "spare": layers > 1,
                }
                | kw
            )
        )

    @classmethod
    def registered(cls, layers=11, **kw):
        """Joint rail/carton camera fit and BL2 shoulder estimate, in SI."""
        return cls.pile(
            layers,
            **(
                {
                    "paired_camera": True,
                    "tray_x": 0.450,
                    "feed_x": -0.578,
                    "table_y": 0.018,
                    "table_length": 1.8,
                    "stock_left": 0.411,
                    "stock_gap": 0.0083,
                    "stock_front": -0.142,
                    "row_gap": 0.001,
                    "shoulder_x": 0.12792,
                    "shoulder_y": -0.76511,
                    "shoulder_z": 0.73243,
                }
                | kw
            ),
        )

    @property
    def tray_prefixes(self):
        if self.start != "full" or not self.spare:
            return ("",)
        return ("", "reserve_") + tuple(
            f"reserve{i}_" for i in range(2, self.pile_layers)
        )

    @classmethod
    def gusset(cls, layers=11, **kw):
        """A folding tray with four diagonal flaps joined to the long sides."""
        return cls.registered(layers, **({"gussets": True, "rail_cells": 6} | kw))

    @property
    def pre_roll_s(self):
        return 0.48 if self.pile_layers and self.start == "full" else 0.12

    @property
    def profile(self):
        if self.gussets:
            return "gusset"
        if self.paired_camera:
            return "registered"
        if self.pile_layers:
            return "pile"
        if self.draw_required:
            return (
                "stack_elastic" if not self.wall_limit and self.overfold_k else "stack"
            )
        if self.wrist_roll:
            return "elastic" if not self.wall_limit and self.overfold_k else "reach"
        if self.lower:
            return "tight"
        return "display" if self.hand == "2f85" else "baseline"

    @classmethod
    def observed(cls, **kw):
        """Stable display allowing the outer lean visible after real release."""
        return cls.reach(**({"tilt_tolerance_deg": 10.0} | kw))

    @property
    def substeps(self):
        return round(self.control_dt / self.dt)

    @property
    def ncartons(self):
        return 5 * self.rows

    @property
    def pitch(self):
        return self.width + self.stock_gap

    @property
    def slot(self):
        return (self.tray_x - self.board) / self.slots

    @property
    def tray_start(self):
        if self.start == "full":
            return (
                self.feed_x,
                self.table_y - self.table_depth / 2 - self.overhang + self.tray_x / 2,
                pi / 2,
            )
        if self.gussets:
            # Tabletop curricula begin near the first expert empty-tray pose.
            return 0.0, -0.044, -0.035
        return 0.0, 0.0, 0.0

    def stock(self, i):
        return (
            self.stock_left + (i % 5) * self.pitch + self.width / 2,
            self.stock_front + (i // 5) * (self.depth + self.row_gap) + self.depth / 2,
        )

    def variant(self, **kw):
        return replace(self, **kw)

    def to_dict(self):
        data = asdict(self)
        if not self.gussets:
            for key in (
                "gussets",
                "seam_k",
                "seam_c",
                "short_fold",
                "crease_drag",
                "crease_loss",
                "rail_ratio",
                "diagonal_drag",
                "rail_cells",
                "rail_root",
                "rail_shear",
                "rail_bend",
                "rail_membrane",
                "panel_tc",
                "corner_slack",
                "strip_slack",
                "tension_tc",
            ):
                del data[key]
        if not self.pile_layers:
            del data["pile_layers"]
        if not self.paired_camera:
            del data["paired_camera"]
        for k in PAIR_FRICTION:
            if data[k] is None:
                del data[k]
        return data

    @classmethod
    def load(cls, file):
        return cls(**json.loads(Path(file).read_text()))
