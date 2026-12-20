"""Filesystem and reference data shared between rendering and validation."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("zh", "en")
REPO = "https://github.com/SamdianJ/real2sim-solver"
ENGINES = {
    "source_task": ("原任务", "Source task"),
    "tested_task": ("整项归档", "Task archive"),
    "tested_subtask": ("局部试验", "Subtask trial"),
    "diagnostic": ("诊断", "Diagnostic"),
    "planned": ("计划", "Planned"),
}
PRIORITY = {
    "early_migration": ("优先迁移", "Migrate first"),
    "targeted_validation": ("专项验证", "Targeted checks"),
    "split_and_integrate": ("拆分联调", "Split and integrate"),
}
CLASSES = {
    "rigid": ("纯刚体", "Rigid"),
    "articulated": ("刚体铰链／关节", "Articulated rigid"),
    "deformable_1d": ("1D 可变形体", "1D deformable"),
    "shell_2d": ("2D 可变形体（壳）", "2D shell"),
    "tet_3d": ("3D 可变形体（四面体）", "3D tet"),
    "fluid": ("流体", "Fluid"),
}
VERDICT = {"pass": ("通过", "Pass"), "fail": ("未过", "Fail")}


def translator(lang):
    return lambda zh, en: zh if lang == "zh" else en


def digest(content):
    return hashlib.sha256(content).hexdigest()


def playable(video):
    """Inline video and captions use only archived files and a local frame clock."""
    return bool(
        video
        and video["source"].lower().endswith(".mp4")
        and not any(video[key].startswith("https://") for key in ("source", "clock"))
    )


def parse(path):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"Duplicate JSON key {key} in {path}")
            obj[key] = value
        return obj

    def invalid(n):
        raise ValueError(f"Non-finite number {n} in {path}")

    return json.loads(
        (ROOT / path).read_text("utf-8-sig"),
        object_pairs_hook=unique,
        parse_constant=invalid,
    )


def encode(obj, *, compact=False):
    kwargs = dict(separators=(",", ":")) if compact else dict(indent=2)
    return json.dumps(obj, allow_nan=False, ensure_ascii=False, **kwargs) + "\n"


def cases():
    """All non-hidden directories must contain both editions."""
    return {
        p.name: {lang: parse(p / f"case.{lang}.json") for lang in LANGS}
        for p in sorted((ROOT / "cases").iterdir())
        if p.is_dir() and not p.name.startswith(".")
    }
