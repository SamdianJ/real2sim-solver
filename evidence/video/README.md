# MuJoCo 4.1 · Comparison videos and credits

The four comparisons pair a recording on the left with a MuJoCo 4.1.0 render on the right. Every clip uses H.264 at 1280 × 720, 30 fps, no audio. Edits include trimming to the listed episode windows, cropping, scaling, labeling and adding simulation readings. Each window plays at original speed, with no dropped intervals, slow motion or fitted time warps. The simulated robot may reach a landmark at a different time. Task phase text cues the viewer. It does not establish contact.

[Camera clocks](camera-clocks.json) records SHA-256 digests and exact input indices for each segment. Zero-based output frame k shows simulation time k/30 s and the source frame below. An input index is local to the archived video file, which may already be trimmed. Segment starts are inclusive. Display duration includes one frame period after the last sampled state.

| Case | Source clock | Camera changes and readout |
| --- | --- | --- |
| [C13 · Ethernet](../C13/README.md) | Episode 0, F260–489, 230 frames | Both views switch from head to right wrist at k=60 and return at k=180. The real robot is a Flexiv system. The illustrated YAM replay uses continuous recorded input, seed 0, without randomization. Depth in mm is from the preceding action's end state. Reset has no preceding action. |
| [C15 · Sponge](../C15/README.md) | Episode 20, F145–1044, 900 frames | The simulation switches from ego to a diagnostic grip camera for k=90–194 inclusive. The recording remains ego. Width is the minimum sponge section in mm. Erasure is simulated stroke coverage. |
| [C16 · Parcel](../C16/README.md) | Episode 29, F0–209, 210 frames | Continuous ego views. Yaw change is relative to the initial simulated parcel orientation. |
| [C17 · Cups](../C17/README.md) | Episode 69, F4–173, 170 frames | Continuous ego views. The two heights are simulated cup base-centre z coordinates above the mat in mm. The task clearance test also accounts for tilt. |

[C16 contact control](C16-contact.mp4) and [C17 contact control](C17-contact.mp4) use simulation in both panels. Identical initial states and robot commands drive each pair. On the right only, collision between the robot and the free objects is disabled, so fingers can pass through them. Mat contact remains active. The source windows and camera clocks match the corresponding comparisons. The baseline and collision-cut renders were produced at different resolutions and resized to equal panels. See each case for the measured response.

## Sources and modifications

- C13 uses [Xense, insert-ethernet-0911](https://huggingface.co/datasets/Xense/insert-ethernet-0911/tree/7e063cafe3d855b1cd4ad0e20c2abc781b686804), [Apache License 2.0](notices/Apache-2.0.txt), excerpted and edited as described above. The simulated arm and gripper use [I2RT Robotics YAM and 4310](../C13/yam.json) with [MIT notice](notices/YAM.txt).
- C15, C16 and C17 use [OpenGraph Labs, ego-tactile-manipulation](https://huggingface.co/datasets/OpenGraphLabs-Research/ego-tactile-manipulation/tree/90c4e304b8e3a9578d5bb938992206358db1a660), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include the edits above and synchronization with glove channels. No endorsement by the recording creators is implied.
- Rendered robots use Google DeepMind's MuJoCo Menagerie [UR5e](https://github.com/google-deepmind/mujoco_menagerie/tree/370c43965323c0944b433b202aac5058b5f907a9/universal_robots_ur5e) and [Shadow Hand](https://github.com/google-deepmind/mujoco_menagerie/tree/370c43965323c0944b433b202aac5058b5f907a9/shadow_hand), with custom mounts, controllers and contact setup. See the [UR5e](notices/UR5e.txt) and [Shadow Hand](notices/Shadow-Hand.txt) notices.
- The [C15 asset notes](../C15/README.md#visual-assets) identify the RH56 mechanism and display geometry, plus the DexUMI-style interface. See [mechanism](notices/RH56-mechanism.txt), [mesh](notices/RH56.txt) and [DexUMI](notices/DexUMI.txt) notices. The submission contains rendered views and measurement extracts. Robot meshes and the full simulation runtimes are separate.
