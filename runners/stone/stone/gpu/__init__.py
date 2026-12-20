"""Newton and MuJoCo Warp backend for the Stone C10 scene (CUDA only).

Importing stone does not import Warp or initialize CUDA. See stone.gpu.env
for the Gymnasium and batched entry points.
"""

# Only presets retaining native CCD may be submitted to the speed gate.
NATIVE_PRESET = "symbolic"
# Both recommended paths reject unsupported deep mesh witnesses. Switching
# to the throughput preset changes scheduling only, including launch width.
DEFAULT_PRESET = "sat_bidir"
BATCH_PRESET = "sat_bidir_grouped"
