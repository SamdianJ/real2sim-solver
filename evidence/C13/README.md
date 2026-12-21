# C13 · Ethernet plug seating with a short flexible tail

**CableInsert-v1 · case 1.1.0 · YAM v1 and linear 4310 · CPU MuJoCo 4.1.0.** This public assessment covers a pre-positioned grasp through release and withdrawal. It excludes finding and picking up the plug, routing a full cable, latch engagement and electrical continuity.

The right arm finished **32 of 32** randomized simulated starts. The hand-set controller and the controller without pad feedback also finished their 12 matched starts each. The data cannot establish a benefit from tactile feedback. Three open-jaw controls exceeded the penetration guard. They remain in the intervention denominator and cannot demonstrate a physically valid drop.

## Two separate input paths

| Input | Population and readout | Interpretation |
| --- | --- | --- |
| Native simulated cameras | [Protocol](native.json) and [94 trial rows](trials.csv), selected by `embodiment == yam` from 282 trials. [Action tapes](actions.npz) include all 94, with one float32 array per `action_key`. | Primary assessment. Native RGB is rendered on demand. Seeds 730100–730131 vary the fixture, start and pad friction. Training used the same camera family. |
| Recorded continuous input | [Protocol](stream.json) §insert, [commands](commands.csv), [step metrics](metrics.csv), [run and verification](recorded.json). Seed 0, randomization disabled. | The [comparison](../video/C13.mp4) shows this supplementary run. Neither this run nor its frozen-image control enters the 94. |

The source is [Xense, insert-ethernet-0911, episode 0](https://huggingface.co/datasets/Xense/insert-ethernet-0911/tree/7e063cafe3d855b1cd4ad0e20c2abc781b686804), [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). The recorded setup used a different robot. Both views are excerpted and labeled. The recording window starts at frame 260. Command k consumes frames 260+k at 30 Hz through frame 488 and metrics row k+1 records the resulting state. Reset through terminal spans frames 260–489. The original stream also allows frame 490. No timing fit removes the difference between visual and simulated release.

The recorded-input controller reads the first ten head and right wrist images and measured right TCP poses for localization. It uses right wrist marker separation for release. A first opening command at frame 457 precedes the recorded aperture threshold at 460 and simulated unloading at 461. Holding images at k=9 from k=10 onward leaves the simulated hand loaded at source end, with no withdrawal. This intervention reached the recording limit, not the environment timeout. The recording cannot respond to actions.

The head and right wrist mean transferred landmark errors are 1.14 px (36 points) and 8.97 px (40 points). Source annotations and fitted geometry share a recording. The archived action replay matched all 229 steps, while 4,445 head RGB channels differed by one code value on re-render. Neither image similarity nor these timing checks establish physical validation.

## Native outcomes

The [native protocol](native.json) fixes the engineering gates and seeds. The [audit](audit.md) maps each submitted quantity to its population and test. Only rows with condition `cem` contribute to the main success count. The action replay below checks the physics with the logged commands, without retraining or running camera inference.

| Condition | Trials | Observed outcome |
| --- | ---: | --- |
| `cem` | 32 | All seat while pinched, release, withdraw and finish 15 stable ticks at step 229. Peak seat force spans 3.766–3.897 N. Maximum penetration is 0.505 mm rounded up. |
| `reference`, `no_touch` | 12 + 12 | 12 successes each. The second condition zeros both triaxial loads for the actor. |
| `blank_rgb` | 4 | No visual lock. Four truncations at 278 steps. |
| `low_friction` | 6 | Pad friction ×0.01 with matched command prefixes. All six lose the grasp at step 2. |
| `offset` | 6 | +6 mm on the socket X estimate. All six jam on the rim at step 80. |
| `open` | 6 | Only the jaw command changes. Three early releases and three penetration stops at step 2. Seeds 730100, 730101 and 730103 reach 2.122, 2.062 and 2.260 mm respectively, exceeding 1.9 mm. |
| `dt_1200`, `dt_2400` | 8 + 8 | All eight pairs finish matched 244-step tapes including 15 extra hold commands. Maximum absolute peak seat force change is 0.0495 N and impulse change is 0.0229 N·s. These are observed differences. No separate convergence bound on force was specified. |

Times in `trials.csv` are event indices on a common 260 + step axis, not observations of real contact. The four event columns record first entry (depth > 0 and radial error < 2.1 mm), seating while held, unloaded release and the first sustained-clearance candidate. Empty events were never reached. Terminal metrics use SI except where labeled. The extra holds are a verification harness only. Their episode returns are omitted. The `slip_m` field is the norm of plug-origin to TCP displacement, a grasp-loss proxy, not slip along a material surface.

## Recount and provenance

Use Python 3.11+ from the project root to run `python evidence/C13/recount.py` and `python tools/evaluation.py evaluations/C13.json`. Recount uses the included tables and checks the submitted measurements. [Source digests](inputs.json) identify the upstream case, report, original files before filtering, model assembly, local tape bundle and runner components. Each raw action digest covers little-endian contiguous float32 values. The trial rows omit unused columns. Commands, metrics, the two protocols and [YAM provenance](yam.json) are byte copies. The external inputs are identified for audit and are not all distributed here.

The additional [replay run](replay.json) used [replay.py](replay.py), Gymnasium 1.4.0 and the original `mujoco41.aligned` package with the versions and fingerprints in [inputs.json](inputs.json). With that installation available, run `python evidence/C13/replay.py`. The script needs NumPy and the original model, robot assets and runner. This public submission alone supports the offline recount. The script compares logged dynamics and event fields, checks passive object motion at each control boundary, and probes two interleaved environment instances. No collision model, hardware sample or independent expert approval is inferred from exact replay.

## Open questions

The hardware still needs synchronized port metrology, pad force, bending and withdrawal measurements. Camera fit, load estimates and short-tail stability are conditional on one reconstructed workcell. No full-task policy test, training scale, benchmark speedup or hardware success rate is claimed. Three open-jaw contacts need geometry and step-size investigation before those controls can support a physical conclusion.
