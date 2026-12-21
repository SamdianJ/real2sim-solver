# C17 · Two clear cups, one pinch at a time

**EgoCupTransfer-v0 · version 1.0.0 · MuJoCo 4.1.0**

The same robot commands that carry both cups produce zero carried frames when finger–cup collisions are disabled. Generic touch still matches the active glove digits with F1 **0.970** in that failed run. Finger contact with a specific cup and clearance of its base distinguish a grasp from fingers touching each other.

This public self-assessment covers one fitted reference, two complete simulated arms, companion controls, a perturbation sweep and single-environment Gymnasium checks. Physical robot samples and independent process reviews both number zero. The controller plays back a fitted reference. No policy was trained.

[Assessment](../../evaluations/C17.json) · [Checklist and acceptance protocol](PROTOCOL.md) · [Comparison](../video/C17.mp4) · [Contact cut](../video/C17-contact.mp4) · [Camera clocks](../video/camera-clocks.json)

## Recount the evidence

From the repository root, run the first command with standard Python 3.11+ and the second with the repository dependencies.

```sh
python evidence/C17/recount.py
python tools/evaluation.py evaluations/C17.json
```

[recount.py](recount.py) checks the original file hashes, recomputes task predicates from [trace.csv](trace.csv) with numerical status from the audit logs, locates the failed episode's first threshold crossings and counts every perturbation row. The review concerns the full arms. Earlier wrist search experiments and their timing are excluded.

| Run | Highest clearance, cups 1 / 2 (mm) | Paired carry frames | Worst endpoint error (mm) | Outcome |
| --- | ---: | ---: | ---: | --- |
| 1,200 Hz reference | 31.36 / 40.42 | 25 / 31 | 0.276 | Both placed |
| 2,400 Hz refinement | 31.89 / 40.38 | 25 / 31 | 0.418 | Both placed |
| 1,200 Hz contact cut | −0.002 / −0.002 | 0 / 0 | 136.269 | Neither lifted |
| Medium disturbance, seed 812 | 0.001 / 41.28 | 0 / 31 | 128.919 | First cup tipped |

The disturbed run first violates the 12 N force gate in the interval ending at F27 (17.19 N). The first carry window ends at F76 without a lift. Cup 1 first reaches 50° of tilt at F121 (53.16°). Its final motion occurs while the second cup is being moved. This multi-input disturbance cannot isolate the effect of any one parameter. The separate contact cut isolates robot–cup collision.

[All 289 runs](perturbation.csv) used fixed controls. A row contains the full draw in `input`, task verdict, contact and endpoint errors, numerical flags and maximum clearances (`first`, `second`, mm). The **77 task failures** remain in the denominator. Every run was finite with zero recorded dynamics warnings. The sweep tests sensitivity, with no required success rate over these artificial disturbances.

| Group | XY per axis (mm) | Yaw (°) | Mass / inertia (%) | Sliding friction (%) | Successful / tested |
| --- | ---: | ---: | ---: | ---: | ---: |
| nominal | 0 | 0 | 0 | 0 | 1 / 1 |
| position_1mm | 1 | 0 | 0 | 0 | 42 / 48 |
| position_3mm | 3 | 0 | 0 | 0 | 28 / 48 |
| physical | 0 | 0 | 25 | 15 | 48 / 48 |
| small | 1 | 0.6 | 12 | 8 | 42 / 48 |
| medium | 3 | 2 | 25 | 15 | 29 / 48 |
| large | 6 | 4 | 40 | 30 | 22 / 48 |

Bounds are symmetric. Each seed from 811 through 858 uses the same normalized uniform draws across groups. Translation, yaw and mass vary by cup. Inertia scales with mass. A shared multiplier affects the support and cup friction inputs, a separate multiplier affects robot friction. The fitted start and hand trajectory were selected after development searches on this clip. These frequencies describe this controller under synthetic offsets.

## Evidence chain

- [source.json](source.json) identifies [OpenGraph Labs, episode 69](https://huggingface.co/datasets/OpenGraphLabs-Research/ego-tactile-manipulation/tree/90c4e304b8e3a9578d5bb938992206358db1a660), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Frames 4–173 were trimmed, synchronized with glove data, tracked and compared with simulated views. No endorsement is implied.
- [protocol.json](protocol.json), [audit.json](audit.json) and the source manifest retain their original bytes. The original filenames refer to the EgoPair archive. [inputs.json](inputs.json) extends its hash list. The audit includes development diagnostics alongside the selected runs. The keys `full`, `halfstep`, `nocontact` and `hold` identify this assessment's reference and controls.
- [model.json](model.json) extracts the MJCF settings, both initial positions, representative collision shapes, all 56 joint drives, reset key and fitted camera landmarks. [replay.json](replay.json) records re-integration on the submitted source version. [gym.json](gym.json) retains just the cups results, rechecked against the original smoke tests. Gymnasium warned that some continuous observations have unbounded Box limits.
- [extract.py](extract.py) documents the transformations. With a separate full EgoPair-4.1 checkout and its study dependencies, run `python -B evidence/C17/extract.py /path/to/EgoPair-4.1 /path/to/new-directory` to verify source hashes, rerun the arm and Gymnasium checks and regenerate extracts. The sweep rows are filtered from the CSV identified by the original protocol. The script replays the selected failed seed and does not rerun the full sweep. The public extracts omit the meshes, controller and full-rate state arrays. Re-integration requires those original inputs.
