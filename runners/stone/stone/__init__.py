"""C10. Bimanual packing with passive diagonal gussets in MuJoCo."""

import os
import sys

if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
    os.environ.setdefault("MUJOCO_GL", "egl")

from gymnasium.envs.registration import register, registry

from .config import Task
from .env import PackingEnv
from .scene import build_xml

__all__ = ["PackingEnv", "Task", "build_xml"]

if "StonePackingGusset-v0" not in registry:
    register(
        id="StonePackingGusset-v0",
        entry_point="stone.cameras:SensorEnv",
        kwargs={"task": Task.gusset(), "images": False},
    )
if "StonePackingGussetState-v0" not in registry:
    register(
        id="StonePackingGussetState-v0",
        entry_point="stone.env:PackingEnv",
        kwargs={"task": Task.gusset()},
    )
if "StonePackingGussetAdaptive-v0" not in registry:
    register(
        id="StonePackingGussetAdaptive-v0",
        entry_point="stone.adaptive:AdaptiveSensorEnv",
    )
if "StonePaperOpening-v0" not in registry:
    register(id="StonePaperOpening-v0", entry_point="stone.opening_rl:OpeningEnv")
if "StonePackingGussetStage-v0" not in registry:
    register(id="StonePackingGussetStage-v0", entry_point="stone.paper_stages:StageEnv")

if "StonePackingGussetGPU-v0" not in registry:
    register(
        id="StonePackingGussetGPU-v0",
        entry_point="stone.gpu.env:GPUEnv",
        vector_entry_point="stone.gpu.env:GPUVectorEnv",
        nondeterministic=True,
    )
