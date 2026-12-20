"""Audit rejected learner updates without importing a GPU runtime.

An old error line contains no pose. Only a capture made before a same-step
reset can establish which contacts and loads were present on that step.
"""

import json
import re
from hashlib import sha256
from io import BytesIO

import numpy as np

from ..config import Task
from ..env import PackingEnv
from ..paper_stages import load_start
from .incidents import RAW_KEYS, audit_frame

_FIELDS = re.compile(
    r"invalid rollout before update (\d+)"
    r"(?:, step (\d+), world (\d+), errors=(0x[0-9a-f]+) "
    r"\([^)]+\), (\d+) rejected transitions)?"
)


def error_fields(text):
    match = _FIELDS.fullmatch(text)
    if match is None:
        raise ValueError("unrecognized rejection message")
    return {
        k: int(v, 0) if v is not None else None
        for k, v in zip(
            ("update", "step", "world", "flags", "count"), match.groups(), strict=True
        )
    }


def key(group, row):
    return f"learner_{group}_fault_{row['step']}_{row['world']}"


def include(folder, arrays):
    meta = json.loads((folder / "rejected.json").read_text())
    if (folder / "result.json").exists():
        raise ValueError("a rejected trace cannot be a successful trial")
    meta.setdefault("group", folder.name)
    meta["failure"] = error_fields(meta["error"])
    for r in meta["records"]:
        name = f"fault-{r['step']}-{r['world']}.npz"
        prefix = key(meta["group"], r)
        if r["file"] != name or prefix in arrays:
            raise ValueError("invalid fault archive path or duplicate")
        arrays[prefix] = np.frombuffer((folder / name).read_bytes(), dtype=np.uint8)
    return meta


def read_snapshot(data, row):
    if (
        data.dtype != np.uint8
        or data.ndim != 1
        or sha256(data).hexdigest() != row["sha256"]
    ):
        raise ValueError("incorrect fault sample checksum")
    with np.load(BytesIO(data.tobytes()), allow_pickle=False) as z:
        if set(z.files) != {*RAW_KEYS, "action", "final"}:
            raise ValueError("incomplete fault record")
        return dict(z)


def verify(meta, arrays, initial):
    n, horizon, updates = (meta[k] for k in ("worlds", "horizon", "updates"))
    error = error_fields(meta["error"])
    update = error["update"]
    if (
        error != meta["failure"]
        or min(n, horizon, updates) < 1
        or not 1 <= update <= updates
        or not meta["preset"]
        or not isinstance(meta["seed"], int)
        or error["step"] is not None
        and (
            error["step"] // horizon != update - 1
            or not 0 <= error["world"] < n
            or not 1 <= error["count"] <= n * horizon
            or not error["flags"]
        )
    ):
        raise ValueError("rejection incompatible with rollout")
    rows = meta["records"]
    if meta["schema"] == "C10/RejectedLog-1":
        # Raw stderr included local file paths. Preserve its exact final line.
        line = ("FloatingPointError: " + meta["error"] + "\n").encode()
        if rows or sha256(line).hexdigest() != meta["line_sha256"]:
            raise ValueError("unverified error line or inferred trajectory")
        return []
    if (
        meta["schema"] != "C10/RejectedRollout-1"
        or meta["versions"]["mjwarp"] != "4.1.0"
        or meta["versions"]["runtime"] != "4.1.0"
        or len(meta["stages"]) != n
        or len(meta["initial_sha256"]) != n
        or not rows
        or len(rows) != error["count"]
        or any(rows[0][k] != error[k] for k in ("step", "world", "flags"))
    ):
        raise ValueError("invalid rejected rollout")
    starts = {"reset": initial}
    for stage, digest in zip(meta["stages"], meta["initial_sha256"], strict=True):
        if stage not in starts:
            starts[stage] = sha256(load_start(stage).state.tobytes()).hexdigest()
        if starts[stage] != digest:
            raise ValueError("unexpected initial state for rejected rollout")
    previous = (-1, -1)
    results = []
    with PackingEnv(Task.gusset()) as env:
        for r in rows:
            step, world = r["step"], r["world"]
            if (
                (step, world) <= previous
                or not 0 <= world < n
                or step // horizon != update - 1
                or r["file"] != f"fault-{step}-{world}.npz"
                or not r["flags"]
            ):
                raise ValueError("rejection outside the recorded update")
            previous = (step, world)
            data = read_snapshot(arrays[key(meta["group"], r)], r)
            flags = int(np.bitwise_or.reduce(data["stats"][:, 0]))
            if (
                flags != r["flags"] & 0xFFFF
                or data["action"].shape != (14,)
                or np.max(abs(data["action"])) > 1
                or data["final"].shape != (54,)
            ):
                raise ValueError("inconsistent device rejection")
            env.reset(seed=0)
            results.append(audit_frame(env, data))
    return results
