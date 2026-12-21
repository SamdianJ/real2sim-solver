# C16 · Turn a parcel and redistribute the grasp

**EgoParcelTurn-v0 · version 1.0.0 · MuJoCo 4.1.0 · dual UR5e and Shadow Hands**

The parcel ends within 0.52 mm of the target in **both** the reference and the disturbed replay. Only the reference has the required right-hand brace. The endpoint alone would miss this failure.

[Real vs Sim](../video/C16.mp4) · [Contact on/off](../video/C16-contact.mp4) · [Camera clocks](../video/camera-clocks.json) · [Audit protocol](PROTOCOL.md) · [Assessment](../../evaluations/C16.json)

| Replay | Turn (°) | Slide toward operator (mm) | End error (mm) | Left opposition / 38 | Right brace frames | Task |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1,200 Hz | 23.174 | 32.140 | 0.492 | 38 | 38 | Pass |
| 2,400 Hz | 23.172 | 32.171 | 0.482 | 38 | 38 | Pass |
| Robot–parcel contact disabled | ≈0 | ≈0 | 32.456 | 0 | 0 | Fail |
| Medium disturbance, seed 813 | 23.888 | 33.015 | 0.514 | 38 | 0 | Fail |

In the [frame table](trace.csv), right-hand load first exceeds 0.065 N in the brace window at F162 on the reference. On seed 813 the load never reaches that threshold from F155 through F209. By the end of F204 only five samples remain, so the required six frames have become impossible. A replay of this failure still earns a positive shaped return. The success flag uses physical event gates independently of reward.

[Replay results](replay.json) match all 8,360 baseline substeps for position, velocity, digit load, touch and overlap. The 2,400 Hz repeat agrees on the binary task outcome. Mean table support during the turn changes from 1.404 to 1.255 N. Peak digit touch changes from 4.557 to 4.156 N. Contact-force convergence and hardware accuracy remain open.

**Robot feasibility (10.1) fails under a strict joint-range check.** Five simulated finger joints exceeded their specified ranges during 4,064 of the 8,360 substeps. The largest excess was 0.00017617 rad (0.0101°) on the right little finger. Commands and actuator efforts stayed within range. The original event gates do not include this joint-position check.

## Fixed control sensitivity

The [sweep](perturbation.csv) retains **239 successful tasks and 50 failures**. All 289 rows report finite states and zero warnings. Each of the six groups uses the same 48 normalized uniform draws (seeds 811–858). The single nominal run uses seed 811. The columns below are symmetric deviations from nominal. Mass and inertia scale together. Table and parcel share one sliding friction multiplier, the robot has a separate multiplier. The controller was never refitted within this sweep.

| Group | XY per axis (mm) | Yaw (°) | Mass (%) | Friction (%) | Successes |
| --- | ---: | ---: | ---: | ---: | ---: |
| nominal | 0 | 0 | 0 | 0 | 1/1 |
| position_1mm | 1 | 0 | 0 | 0 | 41/48 |
| position_3mm | 3 | 0 | 0 | 0 | 36/48 |
| physical | 0 | 0 | 25 | 15 | 48/48 |
| small | 1 | 0.6 | 12 | 8 | 41/48 |
| medium | 3 | 2 | 25 | 15 | 36/48 |
| large | 6 | 4 | 40 | 30 | 36/48 |

In the CSV, `first` is yaw change in degrees and `second` is the right brace frame count. Each row stores the actual draws. The sweep tests sensitivity to engineering offsets. No acceptance rate or measured prior distribution was specified. A missed grasp counts as a task failure. Detecting and reproducing that failure can satisfy a separate diagnostic check.

## Recount and provenance

Run the first command offline with Python 3.11+ and the second with the repository dependencies.

```sh
python evidence/C16/recount.py
python tools/evaluation.py evaluations/C16.json
```

- [OpenGraph Labs episode 29](https://huggingface.co/datasets/OpenGraphLabs-Research/ego-tactile-manipulation/tree/90c4e304b8e3a9578d5bb938992206358db1a660) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Source manifest](source.json) and [editing notes](../video/README.md) document trimming, association with glove signals and rendering. No endorsement is implied.
- [C16-ego-1.0](protocol.json) hashes the input scene, control plan, sensors, original time series and code. [Additional hashes](inputs.json) cover the failure trace and supporting files. [Model extract](model.json) contains collision and actuator parameters. [Dynamics audit](audit.json) retains the original runs including development variants. Only full, halfstep, nocontact and the stationary control enter this review.
- The public extracts support recounting, without meshes or the full controller. With a separate EgoPair-4.1 distribution and its study dependencies, run `python -B evidence/C16/extract.py /path/to/EgoPair-4.1 /path/to/new-directory` and `python -B evidence/C16/replay.py /path/to/EgoPair-4.1`. The second command prints the replay record. It re-integrates the two rates, contact cut and failure seed, exercises Gymnasium and verifies 26 protocol hashes. The remaining sweep rows were counted from the original CSV.
- This is a self-assessment against a reference used during fitting. Zero instrumented hardware trials, independent process sign-offs or learned-policy evaluations are available. The scope ends before tape peeling.
