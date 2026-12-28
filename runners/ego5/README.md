# Five egocentric manipulation rollouts · 五个第一视角操作回放

Each command advances **one CPU world at a time** in MuJoCo 4.1.0. The driver applies scripted position targets to force-limited XYZ stages and YAM 4310 grippers. Only the starting state is initialized. Contacts, passive constraints and gravity determine object motion. No training interface, learned controller or readiness rating is included.

每次只运行一个 MuJoCo 4.1.0 场景。回放器按头戴视频的时钟驱动有限力的 XYZ 平移机构和 YAM 4310 夹爪。工件只在复位时初始化，运动由接触、被动约束和重力产生。交付范围是脚本回放和机理核验，未做训练就绪评估。

| ID | 任务与中文报告 | Task and technical report | Episode · frames (inclusive) | Videos |
| --- | --- | --- | --- | --- |
| C18 | [双夹爪取放已旋松的透明盖](../../cases/C18/REPORT.zh.md) | [Brace the jar, lift and set down the lid](../../cases/C18/REPORT.en.md) | 10 · 399–519 | [实拍对比](../../evidence/video/C18.mp4) · [Contact control](../../evidence/video/C18-mechanism.mp4) |
| C19 | [逐段揭起纸带，保留远端](../../cases/C19/REPORT.zh.md) | [Peel a paper seal progressively](../../cases/C19/REPORT.en.md) | 30 · 307–550 | [实拍对比](../../evidence/video/C19.mp4) · [Contact control](../../evidence/video/C19-mechanism.mp4) |
| C20 | [从纸箱夹出气泡膜包裹并放稳](../../cases/C20/REPORT.zh.md) | [Lift a wrapped parcel over the rim and place it](../../cases/C20/REPORT.en.md) | 32 · 1938–2154 | [实拍对比](../../evidence/video/C20.mp4) · [Contact control](../../evidence/video/C20-mechanism.mp4) |
| C21 | [四次按压并释放喷壶扳机](../../cases/C21/REPORT.zh.md) | [Complete four trigger and return cycles](../../cases/C21/REPORT.en.md) | 50 · 437–614 | [实拍对比](../../evidence/video/C21.mp4) · [Contact control](../../evidence/video/C21-mechanism.mp4) |
| C22 | [掀起调味瓶翻盖，离手后保持打开](../../cases/C22/REPORT.zh.md) | [Open a hinged cap and withdraw](../../cases/C22/REPORT.en.md) | 65 · 280–403 | [实拍对比](../../evidence/video/C22.mp4) · [Contact control](../../evidence/video/C22-mechanism.mp4) |

## Run from the repository root · 从仓库根目录运行

Use a fresh Python 3.12 environment. Headless playback needs no video download, GPU or display. The last two commands are optional and require an OpenGL context and FFmpeg with H.264 support.

建议使用独立的 Python 3.12 环境。无渲染回放无需下载原片，无需显卡或显示器。最后两条命令仅用于录制仿真画面，需要 OpenGL 及支持 H.264 的 FFmpeg。

```sh
cd runners/ego5
python -m pip install -r requirements.txt
python rollout.py C19
python rollout.py
python rollout.py --suite --out work/check
python verify.py
python -m pip install imageio-ffmpeg
python rollout.py C19 --out work/film --video
```

`python rollout.py` runs C18–C22 sequentially. Each JSON line compares `success` to `expected`. An unexpected outcome, a simulation fault or an invalid clock causes a nonzero exit. `--mode no_contact` disables the tool–target interaction with the same drive. `--mode miss` uses a deliberately weak or misplaced action. Both should fail the task. The suite also repeats the nominal and disconnected drives at half the timestep (`fine`, `fine_cut`) and with the visual geometry (`detailed`, `detailed_cut`).

默认按顺序运行五项。每行 JSON 中的 `success` 应等于 `expected`。断开夹爪和目标的接触、偏移或减弱动作时，预期任务失败。`--suite` 在每案执行七组回放，含半步长与完整外观的对照。`python verify.py C19` 可单独复核保存的轨迹、事件、触觉峰值、四组参数扰动、非法输入、独立时钟故障和静止动作。去掉编号即可复核全部案例。

## Evidence and timing · 证据与时钟

- `--out work/film --video` writes a simulation-only `work/film/C19/reference.mp4` for the example above, using the fitted moving camera at 960×540 and 30 Hz. The linked comparison videos pair the ego crop on the left with the simulation on the right. Mechanism videos pair normal and disconnected runs. The five source windows contain 884 frames including reset frames.
- `--out` writes per-case JSON metrics and NPZ data. `frame` and `commanded` include the reset sample at 30 Hz. Each command contains XYZ and half-opening in metres, right then left if present. `qpos`, `qvel`, `ctrl`, `actuator`, `sensors` and `lengths` include reset then each step. `diagnostics` has one row per integration interval, with columns in `signal_names`. `pair_names` indexes `point_contacts`. See [the readout convention](specs/verification.md) for interval timing.
- `rollouts/Cxx/traces.npz` retains 30 Hz poses, fingertip readings and commands plus integration-rate target loads and rupture events. `../../evidence/Cxx/physics.json` records gates, metrics and trace hashes. Native fingertip touch sums contacts within a site. Other surfaces may still register touch with target contact disabled. Only attributed target loads must vanish.
- 图像对照保持 30 Hz 实拍时间轴，首帧是复位状态。比较视频左侧为实拍裁剪，右侧为相机拟合后的仿真。机理视频左右两侧分别为正常和断接触仿真。`--video` 仅生成仿真画面。`--out` 保存各积分步的状态、命令、接触、触觉及断裂事件。原生指尖触觉包含非目标表面的接触。断接触试验要求归属到目标的夹爪载荷归零。

## Interpretation · 适用范围

The fit uses the same monocular clips for setup and timing checks. The glove channels do not measure simulated newtons. No independent hardware or full-arm validation was performed. C18 starts after unscrewing. C19 requires the [stepper](ego5/engine.py) to release tension links over the extension threshold. Opening the XML alone cannot reproduce peeling. C20 uses spring compliance. C21 excludes fluid flow. C22 excludes measured latch mechanics.

相机和动作按同段单目视频拟合，手套读数未标定成牛顿。未验证完整机械臂的可达性、真机受力或迁移效果。C18 不含旋松螺纹。C19 必须通过回放器按伸长阈值断开连接，单独打开 XML 无法复现揭纸。C20 以弹簧近似包裹压缩，C21 不计算液体，C22 未标定真实卡扣。

[来源和许可 · Credits](NOTICE.md) · [Protocol](specs/protocol.json) · [Task predicates](ego5/judge.py) · [Recorded evidence checks](verify.py)
