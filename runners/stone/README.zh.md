# C10 · Stone 双腕装盒训练环境

[English](README.md) · [技术报告](../../cases/C10/REPORT.zh.md) · [专属 Schema](../../cases/C10/case.zh.schema.json) · [4.1 协议](../../evidence/stone/protocol-4.1.json) · [3.17 协议](../../evidence/stone/protocol.json) · [复算结果](../../evidence/stone/reproduction.json)

双腕抽出折托，撑开四壁，搬入五盒，拨缝斜插末盒，整理后撤手。六盒参考由控制器生成。学到的策略只负责撑开折托。

[完整参考](../../evidence/video/C10.mp4) · [折角特写](../../evidence/stone/corner.mp4) · [越沿倾倒](../../evidence/stone/tip.mp4) · [搭桥](../../evidence/stone/bridge.mp4) · [跌落](../../evidence/stone/drop.mp4)

[4.1 CPU 与 CUDA 同步回放](../../evidence/stone/cpu-cuda.mp4) · [逐帧时钟与位置差](../../evidence/stone/cpu-cuda.csv)

## 安装与快速验证

**新版入口**　[MuJoCo 4.1 与 Newton / MJWarp 运行说明及实测](GPU.zh.md)涵盖单环境、并行训练、保留的物理验收和性能边界。CPU 和 GPU 使用同一份 4.1 动作参考。原技术报告的实验环境为 MuJoCo 3.17.0 和 CPython 3.14.8，复核历史数字请单独安装 [requirements-3.17.txt](requirements-3.17.txt)。

GPU 训练使用 [requirements-gpu.txt](requirements-gpu.txt)。[TensorEnv](stone/gpu/tensor.py) 接收显卡上的 Warp 数组，在设备上完成动作、动力学、观测、奖励、终止和同一步自动重置。Gymnasium 入口支持 NumPy 数组、主机计分和手动掩码重置。默认使用 `sat_bidir`。较大批量可用 `TensorEnv(64, settings="sat_bidir_grouped")` 按几何对分组并按当前约束安排稀疏消元。安装 GPU 依赖后，在本目录执行 `python -m stone.gpu.learn --out "$(mktemp -d)/learn"` 可用 32 个世界试跑策略更新并独立复算。

从仓库根目录开始。实测环境为 Linux x86-64、CPython 3.12.3、MuJoCo 4.1.0 和 Gymnasium 1.4.0。以下命令使用同一终端。目录中的 `stone` 为本地模块，导入时注册环境。使用独立虚拟环境，网站依赖与仿真依赖分开安装。

```sh
cd runners/stone
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 LP_NUM_THREADS=1
python -m stone.paper_quickstart
```

纯本体回放无需渲染。视觉、开盘训练和完整单测需要可用的 OpenGL 后端。下面使用无窗口 Linux 上的 EGL。在有显示器的机器上可选择本机可用的后端。快速验证会检查动作哈希、各环境的第一步和 23 个阶段快照。

```sh
export MUJOCO_GL=egl
python -m stone.paper_quickstart --vision
python -m unittest discover -s stone/tests -v
```

## Gymnasium 接口

| 环境 ID | 用途与输入 |
| --- | --- |
| `StonePackingGusset-v0` | 固定 0.5 ms 步长。默认只给 54 维本体观测。`images=True` 加入头部及左右腕 RGB，默认 256 × 256。 |
| `StonePackingGussetStage-v0` | 仅在 reset 恢复阶段状态和审计历史。可用 `budget` 设置局部截断。 |
| `StonePackingGussetAdaptive-v0` | 诊断用全局变步长，速度触发后改为 0.25 ms，保持 25 Hz 控制。 |
| `StonePackingGussetState-v0` | 835 维特权状态，只用于诊断或教师。 |
| `StonePackingGussetGPU-v0` | 4.1 的 54 维本体观测，14 维增量动作，CUDA 物理积分，支持固定阶段起点。指定 `render_mode="rgb_array"` 后调用 `env.render()` 可查看当前画面，策略输入仍为本体观测。需要 [GPU 依赖](requirements-gpu.txt)。 |
| `StonePaperOpening-v0` | 脚本接近后两次四选一，输入 34 维腕图特征、力矩、阶段和上次深度。 |

```python
import gymnasium as gym
import stone
from stone.paper_gym import episode

with gym.make("StonePackingGusset-v0") as env:
    obs, info = env.reset(seed=0)
    assert obs["proprio"].shape == (54,)
    _, _, actions, transitions = episode("success")
    obs, reward, terminated, truncated, info = env.step(actions[0])
    assert env.observation_space.contains(obs) and info["integrity"]

with gym.make("StonePackingGussetStage-v0",
              stages=("unfold", "insert", "recover_tip"), budget=200) as env:
    obs, info = env.reset(seed=0, options={"stage": "insert"})
    print(info["prefix_steps"])
```

前五个环境接受 14 维 `float32`，每维范围 [−1,1]。每腕依次为 `dx, dy, dz, dyaw, dpitch, dgap, droll`，先左后右。每步平移上限 26 mm，转角上限 0.084 rad，夹距变化上限 5.6 mm。零增量保持伺服目标。每 40 ms 包括 80 个标称物理子步。

本体向量依次为 14 个关节位置、14 个速度、14 个伺服目标和双腕局部六维力与力矩，顺序见[数据清单](stone/reports/gusset/dataset/manifest.json)。训练只读观测，将 `info`、关节真值、轨迹标签和种子留给评分器。默认稠密奖励使用势函数差与动作成本，CPU 传感器接口可传 `reward_mode="sparse"`。完整成功需要从头抽托、空托自持、六次承重交接和撤手稳定 0.8 s。200 s 超时。

## 五条参考和四组动作干预

先核对 4.1 全部 15,302 条转移，包括观测、奖励、越界、任务完成和截断标志。完整积分和独立 XML 核力比快速验证慢，建议按可用 CPU 调整进程数。以下复算将文件写到仓库忽略的 `work/C10`，每次选新目录。

```sh
out=../../work/C10
python -m stone.paper_gym success paced tip bridge drop --workers 5 --out "$out/gym"
for mode in success paced tip bridge drop
do
  python -m stone.reproduce "$mode" --out "$out/$mode" --balance
done
python -m stone.reproduce tip --treatment without_xy --out "$out/without_xy"
python -m stone.reproduce bridge --treatment vertical_pick --out "$out/vertical_pick"
python -m stone.reproduce drop --treatment pitch_0pct --out "$out/pitch_0pct"
python -m stone.reproduce success --treatment no_straightening --out "$out/no_straightening"
```

| 轨迹 | 步数 | 用途与判定 |
| --- | --- | --- |
| success | 3977 | 完成六盒。取消整理时仅 4 盒达标。 |
| paced | 3977 | 抓放时序拟合，与主轨共享前 990 步，不可当留出测试。 |
| tip | 1311 | 盒 0 翻过盘沿并由左爪二次支撑。取消水平推入后无此事件。 |
| bridge | 2532 | 盒 6 未提离而横搭桌面和盘沿。改直提后未搭桥。 |
| drop | 3505 | 盒 7 失触后越桌终止。保持 71 mm 开口指令，取消前冲俯转后仍有接触。 |

4.1 的[观测、奖励、阶段起点与独立核力记录](stone/reports/gusset41/verified.json)由原动作重新积分。3.17 的 15,301 个转移保存在原位置。4.1 重放跌落时，原始 3,504 步结束后纸盒仍在空中，补 1 步零增量保持已有伺服目标，直到越桌判据成立。全程重建可运行 `python -m stone.v41 --verify --out "$out/rebuilt"`。

`episode_end` 是记录边界。tip 和 bridge 的最后一步 `demonstration_cut=True`，同时 `terminated=False` 和 `truncated=False`。学习时保留下一观测以计算自举值，跨轨迹切换时重置。drop 在 `off_table` 终止，未模拟着地。仅对合格参考做正示范学习。阶段起点与参考共享历史，必须单列评估。

[主数据](stone/reports/gusset/dataset/manifest.json)和[时序拟合](stone/reports/gusset/paced/manifest.json)分别提供 `actions.npz` 与 `transitions.npz`。阶段快照仅供课程训练。主轨复算不读取存档物体状态。`comparison.json` 给出初态、模型、轨迹字节、事件和外力检查，`balance.json` 给出 XML 独立积分的冲量闭合结果。跨平台浮点、压缩库或图形后端可造成差异，请检查首个分歧和物理读数。

## 训练与留出评估

从存档训练数据重新拟合，或从仿真起点重新采集。两条路径使用不同输出目录。两次决策分别选插指深度和跟随弧长。进入第二次决策之前的终止记录不自举。

```sh
out=../../work/C10
mkdir -p "$out/refit"
cp stone/reports/gusset/opening/train.jsonl "$out/refit/"
python -m stone.train_opening train --out "$out/refit"
python -m stone.train_opening evaluate --out "$out/refit" --count 64 --workers 4
python -m stone.train_opening all --out "$out/new" --count 64 --workers 4
```

原 3.17 的[开盘基线](stone/reports/gusset/opening/metrics.json)采用有限时域拟合 Q 迭代。在种子 1200–1263 上覆盖 16 对动作，共 1,024 条。留出种子 7200–7263，学习策略、最佳固定动作对和随机动作的成功数为 60、40、6，越界数为 4、20、25。三种分母均为 64。空托在撤手后需自持至少 0.5 s。完整任务的参考控制器与此策略分开计分。

同一冻结策略在 [4.1 留出复测](stone/reports/gusset41/opening/metrics.json)中成功 59/64，固定与随机仍为 40/64 和 6/64。仅种子 7215 的结果改变，非指垫载荷 74.71 N 超过 60 N 门限。

## 物理诊断与边界

```sh
out=../../work/C10
python -m stone.paper_mechanics --workers 4 --out "$out/mechanics"
python -m stone.reproduce success --hold-s 30 --out "$out/dwell"
python -m stone.reproduce tip --dt-ms 0.25 --out "$out/refine"
```

步长或延长静置是标称复算后的附加试验，请读 `sensitivity` 下的 `same_mechanism`、`info.integrity` 和 `retained_success`。延长静置会推迟计分，按持续稳定判断。粗步长可越界。物理门限拒绝的轨迹不能作为真实失败示范。

[模型](stone/scenes/gusset/full.xml)保留可移动的刚性底板、被动折痕、四角斜折翼、离散长边和盒侧压缩。夹爪使用候选 2F-85 网格，保留[来源与哈希](stone/assets/robotiq_2f85/provenance.json)和 [ROS-Industrial 许可](stone/assets/robotiq_2f85/LICENSE)。白色手臂为画面示意。CPU 路径使用原生 MuJoCo。GPU 的分块求解仅作用于本场景的 CUDA 图。

[证据清单](../../evidence/stone/files.json)绑定公开输入、模型、读数与视频。原始实拍留在本地，仓库只有[匿名图像统计](../../evidence/stone/image-priors.json)。新旧模型的腕动作不同，折角特写以短端角度配对。当前假设尚不能精确复现留出末态轮廓。缺实物材料试验和专家签核。
