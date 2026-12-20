"""Check the C10 archive without importing the simulator or requiring a GPU."""

import csv
import json
import unittest
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/stone"
SIM = ROOT / "runners/stone/stone"
DATA = SIM / "reports/gusset"


def read(file):
    return json.loads(file.read_bytes())


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def rows(path):
    with path.open(encoding="utf8", newline="") as handle:
        return list(csv.DictReader(handle))


class StoneArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol = read(EVIDENCE / "protocol.json")
        cls.refs = {r["id"]: r for r in cls.protocol["references"]}

    def test_public_bytes_and_provenance(self):
        files = read(EVIDENCE / "files.json")["files"]
        for path, checksum in files.items():
            file = ROOT / path
            self.assertTrue(file.resolve().is_relative_to(ROOT))
            self.assertEqual(digest(file), checksum, path)
        assets = SIM / "assets/robotiq_2f85"
        for path, meta in read(assets / "provenance.json").items():
            self.assertEqual(digest(assets / path), meta["sha256"])
        inputs = self.protocol["inputs"]
        self.assertEqual(files[inputs["scene"]], inputs["xml_sha256"])
        modern = read(EVIDENCE / "protocol-4.1.json")
        self.assertEqual(self.protocol["version"], "1.0.0")
        self.assertEqual(modern["source_sha256"], files["evidence/stone/protocol.json"])
        self.assertEqual(modern["inputs"]["xml_sha256"], inputs["xml_sha256"])
        self.assertEqual(len(modern["references"]), 10)
        for lang in ("zh", "en"):
            case = read(ROOT / f"cases/C10/case.{lang}.json")
            self.assertEqual(case["version"], modern["version"])
            self.assertEqual(
                case["protocols"][0]["sha256"], files["evidence/stone/protocol.json"]
            )
            self.assertEqual(
                case["protocols"][1]["sha256"], files["evidence/stone/protocol-4.1.json"]
            )
            self.assertEqual(
                case["status"]["simulation_trials"], len(self.refs) + len(modern["references"])
            )
            self.assertEqual(case["status"]["physical_validation"], "inconclusive")
            self.assertEqual(case["status"]["real_samples"], 0)
            self.assertEqual(case["status"]["rl"], "tested")
            self.assertTrue(all(x["href"] in files for x in case["evidence"]))
            self.assertEqual(
                case["stages"][-1]["window_s"][1], self.refs["success"]["duration_s"]
            )

    def test_references_and_controls(self):
        self.assertEqual(set(self.refs), {"success", "paced", "tip", "bridge", "drop"})
        self.assertEqual(sum(r["steps"] for r in self.refs.values()), 15301)
        reruns = read(EVIDENCE / "reproduction.json")["runs"]
        self.assertEqual(len(reruns), 9)
        by_name = {r["treatment"] or r["mode"]: r for r in reruns}
        for mode, ref in self.refs.items():
            m = read(ROOT / ref["manifest"])
            ep = (
                m
                if mode == "paced"
                else next(x for x in m["episodes"] if x["name"] == mode)
            )
            self.assertEqual(ep["commands_sha256"], ref["commands_sha256"])
            for file, checksum in m["files"].items():
                self.assertEqual(
                    digest((ROOT / ref["manifest"]).parent / file), checksum
                )
            rerun = by_name[mode]
            result = read(ROOT / ref["result"])
            bal = read(ROOT / ref["balance"])
            self.assertEqual(
                result["initial_qpos_sha256"],
                self.protocol["inputs"]["initial_qpos_sha256"],
            )
            self.assertEqual(
                result["model"]["fingerprint"], self.protocol["inputs"]["fingerprint"]
            )
            self.assertEqual(result["model"]["mujoco"], "3.17.0")
            self.assertEqual(result["steps"], ref["steps"])
            self.assertEqual(result["sim_s"], ref["duration_s"])
            self.assertEqual(result["outcome"], ref["outcome"])
            self.assertEqual(result["info"]["packed"], ref["packed"])
            self.assertEqual(result["info"]["outcome"], ref["gym_outcome"])
            self.assertEqual(ref["demonstration_cut"], mode in {"tip", "bridge"})
            self.assertEqual(rerun["info"], result["info"])
            self.assertEqual(rerun["events"], result["mechanism_events"])
            for row in (result, bal, rerun):
                self.assertEqual(row["trajectory_sha256"], ref["trajectory_sha256"])
            self.assertTrue(
                all(rerun["checks"].values()) and rerun["checks"]["xml_momentum"]
            )
            self.assertTrue(bal["passed"] and result["info"]["integrity"])
            self.assertFalse(result["audit"]["external_force_detected"])
            self.assertEqual(digest(ROOT / ref["balance"]), rerun["balance_sha256"])
            self.assertEqual(
                max(bal["peak_balance_residual_N"]), ref["peak_balance_residual_N"]
            )
            self.assertLess(ref["peak_balance_residual_N"], 0.001)
            if mode in ("success", "paced"):
                dwell = read(DATA / mode / "replay_hold30.json")
                self.assertTrue(
                    dwell["retained_success"] and result["info"]["is_success"]
                )
                self.assertEqual(dwell["extra_dwell_s"], 30)
                self.assertLess(dwell["extra_drift_mm"], 1)
            else:
                self.assertEqual(len(result["mechanism_events"]), 1)
        for mode, name in self.protocol["controls"].items():
            record = read(EVIDENCE / f"{mode}-controls.json")
            self.assertEqual(
                record["trajectory_sha256"], self.refs[mode]["trajectory_sha256"]
            )
            r = by_name[name]
            self.assertEqual(r["mode"], mode)
            self.assertTrue(all(r["checks"].values()) and r["info"]["integrity"])
            self.assertEqual(r["info"], record["alternatives"][name]["info"])
            self.assertEqual(r["events"], [])
            self.assertFalse(r["info"]["is_success"])

    def test_clocks_and_media(self):
        clips = read(EVIDENCE / "media.json")["clips"]
        self.assertEqual(set(clips), {"success", "corner", "tip", "bridge", "drop"})
        case = read(ROOT / "cases/C10/case.en.json")
        for key in ("source", "sha256", "duration_s", "fps", "clock", "thumbnail"):
            self.assertEqual(clips["success"][key], case["video"][key])
        for name, clip in clips.items():
            self.assertEqual(digest(ROOT / clip["source"]), clip["sha256"])
            self.assertTrue((ROOT / clip["thumbnail"]).is_file())
            clock = rows(ROOT / clip["clock"])
            self.assertEqual(len(clock), clip["frames"])
            self.assertLess(clip["thumbnail_frame"], len(clock))
            self.assertAlmostEqual(len(clock) / clip["fps"], clip["duration_s"])
            for i, r in enumerate(clock):
                self.assertEqual(int(r["frame"]), i)
                self.assertAlmostEqual(float(r["video_s"]), i / clip["fps"])
                if name == "success":
                    self.assertAlmostEqual(float(r["sim_s"]), min(2 * i, 3977) / 25)
                elif name == "corner":
                    self.assertLess(
                        abs(float(r["new_short_deg"]) - float(r["old_short_deg"])), 0.2
                    )
                else:
                    for side in ("baseline", "treatment"):
                        end = self.refs[name]["steps"] + 50 * (
                            name == "drop" and side == "treatment"
                        )
                        step = int(clock[0][side + "_step"]) + i
                        self.assertEqual(int(r[side + "_held"]), int(step > end))
                        self.assertEqual(int(r[side + "_step"]), min(step, end))
                        self.assertAlmostEqual(
                            float(r[side + "_t_s"]), min(step, end) / 25
                        )

    def test_sensitivity_and_invalid_counts(self):
        steps = rows(EVIDENCE / "steps.csv")
        self.assertEqual(len(steps), 28)
        fine = [r for r in steps if float(r["dt_ms"]) <= 0.5]
        self.assertEqual(len(fine), 16)
        self.assertTrue(all(r["mechanism"] == r["integrity"] == "True" for r in fine))
        self.assertEqual(
            sum(float(r["dt_ms"]) == 1 and r["integrity"] == "False" for r in steps), 4
        )
        stress = rows(EVIDENCE / "perturbations.csv")
        self.assertEqual(
            Counter((r["valid"], r["match"]) for r in stress),
            {("True", "True"): 73, ("True", "False"): 2, ("False", "False"): 21},
        )
        controls = rows(EVIDENCE / "interventions.csv")
        self.assertEqual(
            Counter(r["valid"] for r in controls), {"True": 14, "False": 9}
        )
        tests = read(EVIDENCE / "tests.json")
        self.assertEqual(Counter(r["valid"] for r in tests), {True: 33, False: 5})
        bridge = [r for r in rows(EVIDENCE / "adaptive.csv") if r["case"] == "bridge"]
        self.assertEqual(
            {r["impratio"] for r in bridge if r["fixed_valid"] == "False"}, {"18", "22"}
        )
        self.assertTrue(
            all(r["event"] == r["adaptive_valid"] == "True" for r in bridge)
        )

    def test_opening_policy_split_and_denominator(self):
        folder = DATA / "opening"
        metrics = read(folder / "metrics.json")
        train = [
            json.loads(s) for s in (folder / "train.jsonl").read_text().splitlines()
        ]
        test = [json.loads(s) for s in (folder / "eval.jsonl").read_text().splitlines()]
        self.assertEqual(
            Counter(r["seed"] for r in train), dict.fromkeys(range(1200, 1264), 16)
        )
        self.assertEqual(len(test), 192)
        for method, expected in (
            ("policy", (60, 4)),
            ("blind", (40, 20)),
            ("random", (6, 25)),
        ):
            sample = [r for r in test if r["policy"] == method]
            self.assertEqual(sorted(r["seed"] for r in sample), list(range(7200, 7264)))
            self.assertTrue(all(not r["is_success"] or r["integrity"] for r in sample))
            successes = sum(r["is_success"] for r in sample)
            rejected = sum(not r["integrity"] for r in sample)
            self.assertEqual((successes, rejected), expected)
            m = metrics["metrics"][method]
            self.assertEqual((m["success"], m["invalid"]), expected)
            self.assertEqual(successes + rejected + m["clean_miss"], m["episodes"])
            self.assertEqual(m["episodes"], len(sample))


if __name__ == "__main__":
    unittest.main()
