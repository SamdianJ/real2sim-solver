"""Map source simulation windows to edited playback time using archived frame clocks."""

from html import escape
from itertools import groupby
from math import isfinite
from validation import csv_rows, require


def stamp(seconds):
    seconds, millis = divmod(round(seconds * 1000), 1000)
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def timeline(c):
    video = c["video"]
    clock = list(csv_rows(video["clock"]))
    frames = [(int(r["frame"]), float(r["video_s"]), float(r["sim_s"])) for r in clock]
    require(
        frames
        and all(
            i == j and abs(time - j / video["fps"]) < 1e-5 and isfinite(s)
            for j, (i, time, s) in enumerate(frames)
        ),
        c["id"] + " inconsistent video clock",
    )
    require(
        abs(len(frames) / video["fps"] - video["duration_s"]) < 0.025,
        c["id"] + " video duration",
    )
    end = max(x[2] for x in frames)
    phases = []
    for stage in c["stages"]:
        if not stage["window_s"]:
            continue
        start, stop = stage["window_s"]
        indices = [n for n, ts, s in frames if start <= s < stop or (s == stop == end)]
        if not indices:
            continue
        phases.append(
            {
                "label": stage["phase"],
                "start": start,
                "stop": stop,
                "frame": indices[0],
                "time": frames[indices[0]][1],
                "at_end": stop == end,
                "id": stage["id"],
            }
        )
    return {"phases": phases, "source": [f[2] for f in frames], "fps": video["fps"]}


def cues(film):
    def active(i):
        t = film["source"][i]
        return tuple(
            v["label"]
            for v in film["phases"]
            if v["start"] <= t < v["stop"] or (v["at_end"] and t == v["stop"])
        )

    for lines, steps in groupby(range(len(film["source"])), active):
        group = list(steps)
        if lines:
            yield (
                group[0] / film["fps"],
                (group[-1] + 1) / film["fps"],
                "\n".join(lines),
            )


def subtitles(film):
    return (
        "WEBVTT\n\n"
        + "\n\n".join(
            f"{stamp(a)} --> {stamp(b)}\n{escape(text, quote=False)}"
            for a, b, text in cues(film)
        )
        + "\n"
    )
