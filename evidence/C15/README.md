# C15 · Pinch a deformable sponge and wipe a whiteboard

**MuJoCo 4.1.0 · TactileWipeFlex-v0 · UR5e with RH56 · four-digit glove schedule**

[Comparison](../video/C15.mp4) · [Audit by metric](AUDIT.md) · [Original protocol](protocol.json) · [New replay controls](REPLAY.md)

With the recorded robot commands, the free sponge left the tray and cleared both rows. Switching off hand contact removed lift and erasure. Reducing finger friction to 4% of nominal made the grasp exceed its load limit before lift. Neither result measures real grip force.

## What was tested

| Test | Observation |
|---|---|
| Same commands, same reset | All 900 generalized position samples including reset reproduced byte for byte. Events occurred at control steps 1, 151, 176, 215, 842 and 899. |
| No hand contact | No opposed grasp and zero coverage through action 899. The input stream ended before timeout. |
| Finger friction 0.05 instead of 1.25 | Peak finger load rose from 19.525 N at step 145 to 29.986 N at 146. The 24 N safety predicate ended the trial. Repeating this in an interleaved pair reproduced the same position history. |
| Young modulus 90, 118 and 150 kPa | Minimum widths through step 176 were 32.404, 33.040 and 33.887 mm. All three trials completed. |
| 1,200 and 2,400 Hz, same commands | Both met the task gates. Peak board load changed from 13.476 to 14.942 N. Absolute gate agreement leaves peak-force convergence open. |
| Idle hand | No erasure. Truncated at 955, without physical failure. |

These seven trials include the shared baseline once. See [results](replay.json) and the [separate isolation test](mixed.json). A predicted adverse outcome counts as evidence for a correctly detected failure mechanism. It is never a successful wipe.

## Source and scope

[OpenGraph Labs, episode 20](https://huggingface.co/datasets/OpenGraphLabs-Research/ego-tactile-manipulation/tree/90c4e304b8e3a9578d5bb938992206358db1a660) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We selected a segment, fitted hand and sponge motion, extracted the middle-finger contact schedule and aligned camera views. [Input hashes](input.json) cover the recorded prefix and start frame. Exposure k maps to source frame 145 + k at 30 Hz. The footage and glove data also informed the controller. Contact timing measures same-clip fit. Real glove counts have no newton calibration. The grasp is partly occluded. The nominal mean back-centre error is 49.73 px at grasp and 6.57 px during wiping.

The [nominal episode](nominal.json) uses a real first image. [Glove timing](glove.json) modulates the middle and ring targets. [Study design](study.json) retains only RH56 jobs from the four-digit supplement. Its [trial ledger](trials.csv) has all 75 RH56 evaluations, with the tray release kept separately. The nominal, fixed-four and half-step starts use the recorded exposure. The 32 + 32 paired variants and eight refined starts use simulated reset images. All 75 passed the simulator task. All 72 rerendered randomized reset images differed in hash, although registration features and dynamics reproduced. Raw-image reproducibility remains unresolved.

This assessment excludes Shadow, YAM and the older tripod policy search. No independent expert sign-off, calibrated mechanical samples, identified uncertainty bounds, trained four-digit policy or training-scale evidence is claimed. The [parent protocol](protocol.json) retains those other branches for provenance. Only its common RH56 setup and gates apply here. The [study](study.json) supplies the supplemental job list and design. R1 adds fixed-action trials on the four-digit input.

## Audit and reuse

- [Source file hashes](sources.json) refer to the original project tree. [Instrumentation](instrumentation.json) compares 30 Hz position, control and actuator-force arrays with the compiled model and hashes the packed little-endian float64 position sequence. [Actions](actions.csv) preserves all 899 float32 commands in order. No object poses are fed back.
- [Trial ledger](trials.csv) selects robot dexumi from glove/trials.csv, drops the local record pointer and joins glove/replay.json by mode and seed, checking episode hashes. The study includes parameter and signal definitions from the parent case. Source-relative paths inside captured JSON refer to the original archive.
- Run the first two commands below from the repository root with Python 3.11+ and repository requirements. The check uses the included public extracts. The last two commands additionally require the separate C15 1.0.0 runtime with flexwipe41, sponge41, mujoco41 and their robot assets installed. Raw episode arrays, robot packages and meshes are outside this public submission.

```sh
python evidence/C15/verify.py
python tools/evaluation.py evaluations/C15.json
python evidence/C15/replay.py new-replay.json
python evidence/C15/mixed.py
```

## Visual assets

The [UR5e](https://github.com/google-deepmind/mujoco_menagerie/tree/370c43965323c0944b433b202aac5058b5f907a9/universal_robots_ur5e) carries the [Airuxn RH56 mechanism](https://github.com/Airuxn/airux-inspire-dexterous-hand-teleop/tree/42f78387c515fe1fbed6b731ca6d316222083af6/inspire_teleop/twin/model) with a separate [display mesh](https://github.com/ookkshirsagar/rh56dfx_description/tree/ce567a7cfc3a5fae4f5aff86bff3300a43d4c2a7). The software follows a [DexUMI-style interface](https://github.com/real-stanford/dexumi/tree/acddb8f8a89a8f0186868bbec44306eb7808114a). Distal collision surfaces retain the RH56 rubber geometry. Extra pads and sleeves were removed. A procedural, massless textured skin follows the trilinear sponge nodes with radius inflation. The board, ledge and stroke layout use the source image. The simulated erasure changes displayed ink based on a local loading rule. No handle, hidden rigid sponge, weld or adhesion supplies lift.
