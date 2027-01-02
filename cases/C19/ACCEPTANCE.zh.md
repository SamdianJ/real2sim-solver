# C19 · 逐段揭开纸箱胶带 · 场景验收

2026-12-28 · 案例 v1.0.0 · 流程 v1.0.0 · [English](ACCEPTANCE.en.md) · [六章技术报告](REPORT.zh.md) · [团队评审页](REVIEW.zh.html) · [验收记录](workflow.json) · [流程说明](../../docs/WORKFLOW.zh.md)

**用途**　在单个 MuJoCo 4.1.0 环境中回放与头戴实拍对齐的参考动作，检验接触机理和反事实。

**交付候选 — · L1 待证**　实物确认未定，可核验实物样本 0。有评审记录的步骤 0/14。

限定范围达成 6 · 部分达成 5 · 待评估 3。各步按声明范围判断，不按数量折算总分。工程复核与正式签核分别记录。

| 验收维度 | 结论 | 证据支持的范围 | 依据 |
| --- | --- | --- | --- |
| 任务可行性 | 部分达成 | 双侧夹紧至少 80 ms。九个连接中至少六个且少于九个按由近至远顺序断开，覆盖至少三个不同的时刻。末端最后高于起点至少 70 mm。没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。 | [E01](../../cases/C19/case.en.json) [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C19/physics.json) |
| 物理与动力学 | 部分达成 | 正常与减半步长均通过，断接触和失误动作均失败。目标相关最大单指载荷及右指尖读数的较大值为 1.755 N，最大重叠 0.113 mm。一维带没有横向变形或带间自碰。肌腱断裂是自定义材料规则，单独加载 XML 不会断裂，必须使用随附的步进器。 | [E23](../../evidence/C19/physics.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) |
| 防作弊 | 限定范围达成 | 重置后逐积分区间检查时钟、速度、位置、加速度、触觉、警告和外力。记录实际控制、关节轨迹、接触双方、法向载荷、冲量和作用于目标的竖直分量。用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。 | [E23](../../evidence/C19/physics.json) [E22](../../runners/ego5/ego5/judge.py) [E18](../../runners/ego5/ego5/engine.py) |
| 标定 | 缺关键证据 | 没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。 | [E05](../../evidence/C19/alignment.json) [E14](../../runners/ego5/specs/verification.md) [E04](../../evidence/C19/camera.json) |
| 成功与失败机理 | 限定范围达成 | 手指上下夹紧尾端。各关节以扭簧和阻尼抗弯。每个空间肌腱有 4 mm 松弛长度，局部伸长超过 2.5 mm 时失去刚度，断裂时刻由积分状态决定。远端始终可转动但不能平移。将夹爪留在起点并保持张开，到 F380 检查第一个连接。 | [E23](../../evidence/C19/physics.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) |
| RL 有效性 | 待评估 | 本次只评估单环境脚本回放。未提交或评估训练配置及策略。 | [E13](../../runners/ego5/specs/protocol.json) |

## 按优先级补齐

| 步骤与主责 | 下一步 | 关闭条件 |
| --- | --- | --- |
| [01 Ego 与行业任务分析](#step-01) · Ego | 由独立工艺人员核对阈值并签署适用范围。 | 签字确认阈值并关闭操作范围分歧。 |
| [08 后验与实验辨识](#step-08) · 标定 | 做 90°、180° 恒速剥离并测力。放大拍摄裂纹前沿并同步法向拉力。做无胶悬臂挠曲试验，测两种自由长度。按三档法向载荷做慢速横拉，记录首次滑动的拉力。 | 每项至少十次标定、十次独立留出。留出中位峰力偏差超过 20%、关键位置误差超过 10 mm、角度误差超过 10° 或时间偏差超过 0.15 s 则拒收。 |

## 十四步交付状态

| 步骤 | 主责 → 接收 | 结论 | 尚缺的证据或范围 | 记录 |
| --- | --- | --- | --- | --- |
| [01 Ego 与行业任务分析](#step-01) | Ego → Solver、Task/RL、标定 | 部分达成 | 没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E03](../../evidence/C19/source.json) [E05](../../evidence/C19/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E10](../../evidence/video/C19.mp4) [E11](../../evidence/video/C19-mechanism.mp4) [E12](../../evidence/video/C19.csv) [E08](../../evidence/C19/sensors.npz) [E07](../../evidence/C19/hands.npz) [E09](../../evidence/C19/decoded.json) [E06](../../evidence/C19/alignment.csv) [E37](../../runners/ego5/NOTICE.md) |
| [02 关键物理响应](#step-02) | Solver → 标定、建模、Task/RL | 限定范围达成 | 不可伸长的离散弯曲带、仅拉伸的弹性连接，断后不重新粘合、刚性夹爪和有限力伺服。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C19/physics.json) [E14](../../runners/ego5/specs/verification.md) |
| [03 模型选择、时间预算与验证计划](#step-03) | Solver → 标定、建模、Rollout | 限定范围达成 | 只研究松边后的面内弯曲和逐段分离。无起边、切断、折皱、撕裂或纸箱刚体运动。一维带没有横向变形或带间自碰。肌腱断裂是自定义材料规则，单独加载 XML 不会断裂，必须使用随附的步进器。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E16](../../runners/ego5/rollouts/C19/headless.xml) [E24](../../evidence/C19/benchmark.json) [E26](../../evidence/C19/audit-profile.json) [E27](../../evidence/C19/audit-procedure.json) |
| [04 求解器能力与改造](#step-04) | Solver → 建模、Task/RL、Rollout | 限定范围达成 | 手指上下夹紧尾端。各关节以扭簧和阻尼抗弯。每个空间肌腱有 4 mm 松弛长度，局部伸长超过 2.5 mm 时失去刚度，断裂时刻由积分状态决定。远端始终可转动但不能平移。 | [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E23](../../evidence/C19/physics.json) [E25](../../evidence/C19/audit-physics.json) [E26](../../evidence/C19/audit-profile.json) [E24](../../evidence/C19/benchmark.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) |
| [05 参数与可辨识性](#step-05) | 标定 → Solver、建模 | 部分达成 | 视频不能给出实物参数的可辨识范围。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E05](../../evidence/C19/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E27](../../evidence/C19/audit-procedure.json) |
| [06 先验与不确定性](#step-06) | 标定 → Solver、建模、Task/RL | 部分达成 | 对两个物理参数分别做 0.70 倍、1.30 倍单因素反事实。记录失败、力和任务结果。未给出实物先验支持的联合不确定度。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E23](../../evidence/C19/physics.json) [E25](../../evidence/C19/audit-physics.json) [E21](../../runners/ego5/ego5/tasks.py) |
| [07 物理原型 Template](#step-07) | Solver → 标定、建模、Task/RL | 限定范围达成 | 箱体由固定边界代替左手支承，纸带平铺，九个表面连接完好，外侧两节已自由。手指上下夹紧尾端。各关节以扭簧和阻尼抗弯。每个空间肌腱有 4 mm 松弛长度，局部伸长超过 2.5 mm 时失去刚度，断裂时刻由积分状态决定。远端始终可转动但不能平移。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E16](../../runners/ego5/rollouts/C19/headless.xml) [E23](../../evidence/C19/physics.json) [E28](../../evidence/C19/audit-asset.json) [E25](../../evidence/C19/audit-physics.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) |
| [08 后验与实验辨识](#step-08) | 标定 → Solver、建模、Task/RL | 部分达成 | 没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E14](../../runners/ego5/specs/verification.md) [E13](../../runners/ego5/specs/protocol.json) [E27](../../evidence/C19/audit-procedure.json) [E08](../../evidence/C19/sensors.npz) [E05](../../evidence/C19/alignment.json) |
| [09 资产与场景精建](#step-09) | 建模 → Solver、Task/RL | 部分达成 | 两侧为相同像素范围的裁切。按视频视场角、人工对应点和名义尺寸拟合针孔相机。像素残差只描述参与拟合的关键帧。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E03](../../evidence/C19/source.json) [E04](../../evidence/C19/camera.json) [E17](../../runners/ego5/ego5/assets/source.json) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E20](../../runners/ego5/ego5/visual.py) [E23](../../evidence/C19/physics.json) [E28](../../evidence/C19/audit-asset.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E34](../../runners/ego5/ego5/assets/linear_4310.xml) [E35](../../runners/ego5/ego5/assets/cameras.json) [E36](../../runners/ego5/ego5/assets/LICENSE) |
| [10 机器人与任务实例](#step-10) | Task/RL → Rollout、标定 | 限定范围达成 | 以 30 Hz 给每只夹爪下发以米为单位的 XYZ 与半开度绝对目标。伺服器受力限约束，目标在每个控制周期内逐步插值。工件仅在复位时初始化。未验证完整机械臂可达性和真机力控。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E22](../../runners/ego5/ego5/judge.py) [E23](../../evidence/C19/physics.json) [E19](../../runners/ego5/ego5/model.py) [E13](../../runners/ego5/specs/protocol.json) [E25](../../evidence/C19/audit-physics.json) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C19/safeguards.json) [E31](../../runners/ego5/verify.py) [E33](../../runners/ego5/rollouts/C19/traces.npz) |
| [11 参考轨迹与失败对照](#step-11) | Task/RL → Rollout、标定 | 限定范围达成 | 第一帧为复位。帧 j 的状态对应 j/30 s，之前的 40 个积分区间提供其载荷。片段含首尾帧，同速无变速。正常与减半步长均通过，断接触和失误动作均失败。目标相关最大单指载荷及右指尖读数的较大值为 1.755 N，最大重叠 0.113 mm。 | [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E23](../../evidence/C19/physics.json) [E25](../../evidence/C19/audit-physics.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C19/safeguards.json) [E31](../../runners/ego5/verify.py) |
| [12 RL 环境封装](#step-12) | Task/RL → Rollout | 待评估 | — | — |
| [13 Rollout 与策略验收](#step-13) | Rollout → Task/RL、Solver、建模 | 待评估 | — | — |
| [14 场景优化与烘焙](#step-14) | Solver → Rollout、Task/RL | 待评估 | — | — |

## 训练等级与测试范围

一行对应一个固定配置。只统计完整场次的环境步与更新，中断场次保留在分母。缺数值用横线表示。回放、策略训练和实物确认分别计数。

暂无逐配置训练数据。

| 工程目标 | 并行数 ≥ | 环境步 ≥ | 种子 ≥ | 恢复率 < | 随机化 |
| --- | --- | --- | --- | --- | --- |
| L1 | 32 | 100,000 | 3 | 1e-03 | 可选 |
| L2 | 128 | 10,000,000 | 5 | 1e-05 | 基础 |
| L3 | 1024 | 100,000,000 | 10 | 1e-06 | 完整 |

共同条件为无非预期中止、无无效转移入训、显存无持续增长、更新有效。等级只描述工程运行，另查独立策略表现与任务物理。

## 从真实要求到验收判据

| 编号 | 性质与负责人 | 要求或问题 | 检查方式 |
| --- | --- | --- | --- |
| `observation` | 视频观察 · Ego | F314 右手握住边缘，F345 胶带翘起，F417 有明显回折，F550 露出大段箱缝。 | 拟合片段关键事件最大偏差 1.02 帧。手套与仿真接触时段 F1 为 0.911，仅作时序诊断。 [E03](../../evidence/C19/source.json) [E05](../../evidence/C19/alignment.json) [E06](../../evidence/C19/alignment.csv) |
| `delivery` | 项目判据 · Task/RL | 双侧夹紧至少 80 ms。九个连接中至少六个且少于九个按由近至远顺序断开，覆盖至少三个不同的时刻。末端最后高于起点至少 70 mm。 | 将夹爪留在起点并保持张开，到 F380 检查第一个连接。 [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E23](../../evidence/C19/physics.json) |
| `load` | 项目判据 · Solver | 全程要求状态有限、无警告、最大接触重叠不超过 3 mm，指尖和目标接触载荷不超过 40 N。达标路径、速度和接触时刻可以变化。 | 重置后逐积分区间检查时钟、速度、位置、加速度、触觉、警告和外力。记录实际控制、关节轨迹、接触双方、法向载荷、冲量和作用于目标的竖直分量。 [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C19/physics.json) [E22](../../runners/ego5/ego5/judge.py) |

## 从物理响应追到参数和测量

| 响应与阶段 | 传力与模型 | 参数组与信号 | 可推翻假设的试验 |
| --- | --- | --- | --- |
| **逐段揭开纸箱胶带** `contact-chain`<br>夹住自由端、开始起剥、向上回拉、调整剥离方向、保留远端连接<br>要求 `observation` `delivery` `load` | 手指上下夹紧尾端。各关节以扭簧和阻尼抗弯。每个空间肌腱有 4 mm 松弛长度，局部伸长超过 2.5 mm 时失去刚度，断裂时刻由积分状态决定。远端始终可转动但不能平移。 只研究松边后的面内弯曲和逐段分离。无起边、切断、折皱、撕裂或纸箱刚体运动。只有机械夹爪的笛卡尔滑台和两根联动指的有限力位置伺服器受控。工件的初始状态仅在复位时指定。 | 单点拉伸刚度、断裂伸长阈值、离散抗弯刚度、夹爪表面滑动摩擦<br>`glove` `normal` `touch` `fraction` | 将夹爪留在起点并保持张开，到 F380 检查第一个连接。用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。 [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E14](../../runners/ego5/specs/verification.md) [E23](../../evidence/C19/physics.json) |

[通道、单位和采样建议](signals.zh.csv) · [观测表](observations.csv)

## 先验与待辨识量

范围空缺表示缺可信上下界。判据、图像代理量和材料参数的含义不同。

| 标定组 / 参数 | 类型 | 含义 | 名义值与单位 | 范围与依据 | 混淆项 |
| --- | --- | --- | --- | --- | --- |
| `cohesion` / `prior-cohesion` | 假设 | 单点拉伸刚度的初值为 260.0 N/m。 | 260 N/m | — | 单目只能看前沿，不能区分刚度和断裂伸长。 [E15](../../runners/ego5/rollouts/C19/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |
| `extension` / `prior-extension` | 假设 | 断裂伸长阈值的初值为 0.0025 m。 | 0.0025 m | — | 阈值会与刚度及段长耦合。 [E15](../../runners/ego5/rollouts/C19/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |
| `bend` / `prior-bend` | 假设 | 离散抗弯刚度的初值为 0.0016 N m/rad。 | 0.0016 N m/rad | — | 手遮挡折角，弯曲与粘接力相互影响。 [E15](../../runners/ego5/rollouts/C19/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |
| `mu` / `prior-mu` | 假设 | 夹爪表面滑动摩擦的初值为 1.2 1。 | 1.2 | — | 视频看得到滑移，无法分离法向载荷和摩擦。 [E15](../../runners/ego5/rollouts/C19/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |

## 参考动作与失败首因

| 轨迹 | 预期 | 涉及响应 | 触发及结果 | 复核和干预 |
| --- | --- | --- | --- | --- |
| `positive` | 成功 | `contact-chain` | 箱体由固定边界代替左手支承，纸带平铺，九个表面连接完好，外侧两节已自由。 | 从已经松开的胶带尾端开始，沿纸箱接缝逐步剥离，同时保留另一端。 [E23](../../evidence/C19/physics.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) |
| `disconnect` | 失败 | `contact-chain` | 箱体由固定边界代替左手支承，纸带平铺，九个表面连接完好，外侧两节已自由。 | 用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。 [E23](../../evidence/C19/physics.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) |
| `miss` | 失败 | `contact-chain` | 箱体由固定边界代替左手支承，纸带平铺，九个表面连接完好，外侧两节已自由。 | 将夹爪留在起点并保持张开，到 F380 检查第一个连接。 [E23](../../evidence/C19/physics.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) |

## 各步依据与退回路径

<a id="step-01"></a>

### 01 Ego 与行业任务分析 · 部分达成

主责 Ego · 协作 Task/RL、标定 · 交给 Solver、Task/RL、标定

**放行条件**　能区分目的、工艺约束与个人习惯，关键分歧有责任人和证据。

**来源、时钟与可观测性**　F314 右手握住边缘，F345 胶带翘起，F417 有明显回折，F550 露出大段箱缝。第一帧为复位。帧 j 的状态对应 j/30 s，之前的 40 个积分区间提供其载荷。片段含首尾帧，同速无变速。

**行业依据、专家意见与分歧**　全程要求状态有限、无警告、最大接触重叠不超过 3 mm，指尖和目标接触载荷不超过 40 N。达标路径、速度和接触时刻可以变化。没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**目标、等价路径与禁止行为**　从已经松开的胶带尾端开始，沿纸箱接缝逐步剥离，同时保留另一端。

**缺口**　没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**下一步**　由独立工艺人员核对阈值并签署适用范围。

输入步骤 Ego · 必要时退回 [01](#step-01) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E03](../../evidence/C19/source.json) [E05](../../evidence/C19/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E10](../../evidence/video/C19.mp4) [E11](../../evidence/video/C19-mechanism.mp4) [E12](../../evidence/video/C19.csv) [E08](../../evidence/C19/sensors.npz) [E07](../../evidence/C19/hands.npz) [E09](../../evidence/C19/decoded.json) [E06](../../evidence/C19/alignment.csv) [E37](../../runners/ego5/NOTICE.md)

<a id="step-02"></a>

### 02 关键物理响应 · 限定范围达成

主责 Solver · 协作 Ego、标定、建模 · 交给 标定、建模、Task/RL

**放行条件**　每种关键响应均有施力、传力、独立读数和可推翻的假设。

**材料、本构与耦合边界**　不可伸长的离散弯曲带、仅拉伸的弹性连接，断后不重新粘合、刚性夹爪和有限力伺服。

输入步骤 [01](#step-01) · 必要时退回 [01](#step-01)、[02](#step-02) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C19/physics.json) [E14](../../runners/ego5/specs/verification.md)

<a id="step-03"></a>

### 03 模型选择、时间预算与验证计划 · 限定范围达成

主责 Solver · 协作 标定、Task/RL、Rollout · 交给 标定、建模、Rollout

**放行条件**　模型、排除项、时间预算、拒绝条件与独立验证计划同时明确。

**备选模型、取舍和失效边界**　只研究松边后的面内弯曲和逐段分离。无起边、切断、折皱、撕裂或纸箱刚体运动。一维带没有横向变形或带间自碰。肌腱断裂是自定义材料规则，单独加载 XML 不会断裂，必须使用随附的步进器。

AMD Ryzen 9 8945HX / Windows x64 / Python 3.12.14 · `control_hz` 30 Hz · `dt_ms` 0.8333333333333334 ms · `substeps` 40 substeps · `min_rtf` 1.0 RTF · `min_train_steps_per_s` — · `max_memory_mib` — · `deadline_ms` — · `min_on_time_pct` —

单 CPU 世界，关闭渲染，保留全部逐步遥测。编译和写盘时间不计。每秒至少 30 个完整控制区间。

**数值验证、实物确认、UQ 与动力学**　用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。每项至少十次标定、十次独立留出。留出中位峰力偏差超过 20%、关键位置误差超过 10 mm、角度误差超过 10° 或时间偏差超过 0.15 s 则拒收。

输入步骤 [01](#step-01)、[02](#step-02) · 必要时退回 [01](#step-01)、[02](#step-02)、[03](#step-03) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E16](../../runners/ego5/rollouts/C19/headless.xml) [E24](../../evidence/C19/benchmark.json) [E26](../../evidence/C19/audit-profile.json) [E27](../../evidence/C19/audit-procedure.json)

<a id="step-04"></a>

### 04 求解器能力与改造 · 限定范围达成

主责 Solver · 协作 标定、Rollout · 交给 建模、Task/RL、Rollout

**放行条件**　区分原生能力、模型扩展与性能优化，每种改动通过同条件回归。

**原生能力及缺失机理**　手指上下夹紧尾端。各关节以扭簧和阻尼抗弯。每个空间肌腱有 4 mm 松弛长度，局部伸长超过 2.5 mm 时失去刚度，断裂时刻由积分状态决定。远端始终可转动但不能平移。

**实现路径与性能对照**　单 CPU 世界，关闭渲染，保留全部逐步遥测。编译和写盘时间不计。每秒至少 30 个完整控制区间。精简几何的中位吞吐为每秒 187.5 个控制区间，完整外观为 184.7。

**越界检测、降级和回归**　若关键事件变化超过 0.10 s，先检查接触参数和离散化。不要跨步长沿用验收结论。

输入步骤 [02](#step-02)、[03](#step-03) · 必要时退回 [02](#step-02)、[03](#step-03)、[04](#step-04) · 证据 [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E23](../../evidence/C19/physics.json) [E25](../../evidence/C19/audit-physics.json) [E26](../../evidence/C19/audit-profile.json) [E24](../../evidence/C19/benchmark.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py)

<a id="step-05"></a>

### 05 参数与可辨识性 · 部分达成

主责 标定 · 协作 Solver、Ego · 交给 Solver、建模

**放行条件**　区分物性、几何、驱动和数值量，声明参数混淆、可行域与最小补测。

**可辨识量与混淆项**　单目只能看前沿，不能区分刚度和断裂伸长。阈值会与刚度及段长耦合。手遮挡折角，弯曲与粘接力相互影响。视频看得到滑移，无法分离法向载荷和摩擦。

**激励、读数与拒绝准则**　做 90°、180° 恒速剥离并测力。放大拍摄裂纹前沿并同步法向拉力。做无胶悬臂挠曲试验，测两种自由长度。按三档法向载荷做慢速横拉，记录首次滑动的拉力。每项至少十次标定、十次独立留出。留出中位峰力偏差超过 20%、关键位置误差超过 10 mm、角度误差超过 10° 或时间偏差超过 0.15 s 则拒收。

**缺口**　视频不能给出实物参数的可辨识范围。

**下一步**　做 90°、180° 恒速剥离并测力。放大拍摄裂纹前沿并同步法向拉力。做无胶悬臂挠曲试验，测两种自由长度。按三档法向载荷做慢速横拉，记录首次滑动的拉力。

输入步骤 [02](#step-02)、[03](#step-03)、[04](#step-04) · 必要时退回 [02](#step-02)、[03](#step-03)、[05](#step-05) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E05](../../evidence/C19/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E27](../../evidence/C19/audit-procedure.json)

<a id="step-06"></a>

### 06 先验与不确定性 · 部分达成

主责 标定 · 协作 Ego、Solver、建模 · 交给 Solver、建模、Task/RL

**放行条件**　值、单位和来源可追溯，范围有依据，或已证明未知项不改变目标结论。

**联合变化与结论敏感性**　对两个物理参数分别做 0.70 倍、1.30 倍单因素反事实。记录失败、力和任务结果。未给出实物先验支持的联合不确定度。

**缺口**　对两个物理参数分别做 0.70 倍、1.30 倍单因素反事实。记录失败、力和任务结果。未给出实物先验支持的联合不确定度。

**下一步**　做 90°、180° 恒速剥离并测力。放大拍摄裂纹前沿并同步法向拉力。做无胶悬臂挠曲试验，测两种自由长度。按三档法向载荷做慢速横拉，记录首次滑动的拉力。

输入步骤 [05](#step-05) · 必要时退回 [02](#step-02)、[05](#step-05)、[06](#step-06) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E23](../../evidence/C19/physics.json) [E25](../../evidence/C19/audit-physics.json) [E21](../../runners/ego5/ego5/tasks.py)

<a id="step-07"></a>

### 07 物理原型 Template · 限定范围达成

主责 Solver · 协作 建模、标定、Task/RL · 交给 标定、建模、Task/RL

**放行条件**　关键机制能被激励、测量、独立复跑和反证，原型的必需参数均可配置。

**必要几何、配置与自由度**　箱体由固定边界代替左手支承，纸带平铺，九个表面连接完好，外侧两节已自由。手指上下夹紧尾端。各关节以扭簧和阻尼抗弯。每个空间肌腱有 4 mm 松弛长度，局部伸长超过 2.5 mm 时失去刚度，断裂时刻由积分状态决定。远端始终可转动但不能平移。

**单机制试验、负对照与输出**　将夹爪留在起点并保持张开，到 F380 检查第一个连接。用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。

输入步骤 [03](#step-03)、[04](#step-04)、[05](#step-05)、[06](#step-06) · 必要时退回 [02](#step-02)、[03](#step-03)、[04](#step-04)、[05](#step-05)、[06](#step-06) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E16](../../runners/ego5/rollouts/C19/headless.xml) [E23](../../evidence/C19/physics.json) [E28](../../evidence/C19/audit-asset.json) [E25](../../evidence/C19/audit-physics.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py)

<a id="step-08"></a>

### 08 后验与实验辨识 · 部分达成

主责 标定 · 协作 Ego、Solver · 交给 Solver、建模、Task/RL

**放行条件**　同一组参数解释拟合及独立留出响应。豁免需证明先验不确定性不影响用途。

**样件、仪器、激励和划分**　做 90°、180° 恒速剥离并测力。放大拍摄裂纹前沿并同步法向拉力。做无胶悬臂挠曲试验，测两种自由长度。按三档法向载荷做慢速横拉，记录首次滑动的拉力。每项至少十次标定、十次独立留出。留出中位峰力偏差超过 20%、关键位置误差超过 10 mm、角度误差超过 10° 或时间偏差超过 0.15 s 则拒收。

**拟合结果、区间与留出残差**　没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**补测或豁免的依据**　没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**缺口**　没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**下一步**　做 90°、180° 恒速剥离并测力。放大拍摄裂纹前沿并同步法向拉力。做无胶悬臂挠曲试验，测两种自由长度。按三档法向载荷做慢速横拉，记录首次滑动的拉力。

输入步骤 [05](#step-05)、[06](#step-06)、[07](#step-07) · 必要时退回 [02](#step-02)、[03](#step-03)、[05](#step-05)、[06](#step-06)、[07](#step-07) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E14](../../runners/ego5/specs/verification.md) [E13](../../runners/ego5/specs/protocol.json) [E27](../../evidence/C19/audit-procedure.json) [E08](../../evidence/C19/sensors.npz) [E05](../../evidence/C19/alignment.json)

<a id="step-09"></a>

### 09 资产与场景精建 · 部分达成

主责 建模 · 协作 Ego、Solver、标定 · 交给 Solver、Task/RL

**放行条件**　渲染、碰撞和惯量几何分别有依据，换资产后关键响应和负对照仍达标。

**图纸、坐标、尺寸与材料**　两侧为相同像素范围的裁切。按视频视场角、人工对应点和名义尺寸拟合针孔相机。像素残差只描述参与拟合的关键帧。一维带没有横向变形或带间自碰。肌腱断裂是自定义材料规则，单独加载 XML 不会断裂，必须使用随附的步进器。

**代理几何和替换前后响应**　增加外观后重放正常和断接触两组轨迹，广义坐标完全一致。

**缺口**　两侧为相同像素范围的裁切。按视频视场角、人工对应点和名义尺寸拟合针孔相机。像素残差只描述参与拟合的关键帧。

**下一步**　实测尺寸、相机外参、质量、惯量和接触面。

输入步骤 [01](#step-01)、[07](#step-07)、[08](#step-08) · 必要时退回 [02](#step-02)、[03](#step-03)、[07](#step-07)、[08](#step-08)、[09](#step-09) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E03](../../evidence/C19/source.json) [E04](../../evidence/C19/camera.json) [E17](../../runners/ego5/ego5/assets/source.json) [E15](../../runners/ego5/rollouts/C19/scene.xml) [E20](../../runners/ego5/ego5/visual.py) [E23](../../evidence/C19/physics.json) [E28](../../evidence/C19/audit-asset.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E34](../../runners/ego5/ego5/assets/linear_4310.xml) [E35](../../runners/ego5/ego5/assets/cameras.json) [E36](../../runners/ego5/ego5/assets/LICENSE)

<a id="step-10"></a>

### 10 机器人与任务实例 · 限定范围达成

主责 Task/RL · 协作 Ego、建模、Solver · 交给 Rollout、标定

**放行条件**　本体能够执行允许的操作。成功、真实失败、超时和数值异常可独立判别。

**本体、可达性、驱动和传感**　以 30 Hz 给每只夹爪下发以米为单位的 XYZ 与半开度绝对目标。伺服器受力限约束，目标在每个控制周期内逐步插值。工件仅在复位时初始化。未验证完整机械臂可达性和真机力控。

**独立判据、工况分布及防作弊**　双侧夹紧至少 80 ms。九个连接中至少六个且少于九个按由近至远顺序断开，覆盖至少三个不同的时刻。末端最后高于起点至少 70 mm。全程要求状态有限、无警告、最大接触重叠不超过 3 mm，指尖和目标接触载荷不超过 40 N。达标路径、速度和接触时刻可以变化。

输入步骤 [01](#step-01)、[03](#step-03)、[09](#step-09) · 必要时退回 [01](#step-01)、[03](#step-03)、[09](#step-09)、[10](#step-10) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E22](../../runners/ego5/ego5/judge.py) [E23](../../evidence/C19/physics.json) [E19](../../runners/ego5/ego5/model.py) [E13](../../runners/ego5/specs/protocol.json) [E25](../../evidence/C19/audit-physics.json) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C19/safeguards.json) [E31](../../runners/ego5/verify.py) [E33](../../runners/ego5/rollouts/C19/traces.npz)

<a id="step-11"></a>

### 11 参考轨迹与失败对照 · 限定范围达成

主责 Task/RL · 协作 Ego、Solver · 交给 Rollout、标定

**放行条件**　从规定初态仅施加允许动作，完整复现成功及指定失败。单变量干预能检验原因。

**参考、对齐与完整复跑**　第一帧为复位。帧 j 的状态对应 j/30 s，之前的 40 个积分区间提供其载荷。片段含首尾帧，同速无变速。正常与减半步长均通过，断接触和失误动作均失败。目标相关最大单指载荷及右指尖读数的较大值为 1.755 N，最大重叠 0.113 mm。

**失败触发、反事实与无效轨迹**　没有尾端夹紧则胶带留在纸箱上。拉得过远导致所有连接断开也算失败。将夹爪留在起点并保持张开，到 F380 检查第一个连接。

输入步骤 [07](#step-07)、[09](#step-09)、[10](#step-10) · 必要时退回 [01](#step-01)、[02](#step-02)、[07](#step-07)、[08](#step-08)、[09](#step-09)、[10](#step-10) · 证据 [E01](../../cases/C19/case.en.json) [E02](../../cases/C19/case.zh.json) [E23](../../evidence/C19/physics.json) [E25](../../evidence/C19/audit-physics.json) [E33](../../runners/ego5/rollouts/C19/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C19/safeguards.json) [E31](../../runners/ego5/verify.py)

<a id="step-12"></a>

### 12 RL 环境封装 · 待评估

主责 Task/RL · 协作 Solver、Rollout · 交给 Rollout

**放行条件**　接口、奖励、重置、故障隔离与特权信息边界经测试，目标等级有对应测试方案。

输入步骤 [03](#step-03)、[10](#step-10)、[11](#step-11) · 必要时退回 [03](#step-03)、[10](#step-10)、[11](#step-11)、[12](#step-12) · 证据 —

<a id="step-13"></a>

### 13 Rollout 与策略验收 · 待评估

主责 Rollout · 协作 Task/RL、Solver、标定 · 交给 Task/RL、Solver、建模

**放行条件**　同一交付配置满足声明等级。四项 RL 结论按任务范围独立报告。

输入步骤 [10](#step-10)、[11](#step-11)、[12](#step-12) · 必要时退回 [03](#step-03)、[04](#step-04)、[08](#step-08)、[09](#step-09)、[10](#step-10)、[11](#step-11)、[12](#step-12) · 证据 —

<a id="step-14"></a>

### 14 场景优化与烘焙 · 待评估

主责 Solver · 协作 建模、Task/RL、Rollout · 交给 Rollout、Task/RL

**放行条件**　冻结优化前后配置，在同一预算下复测物理、失败分布、策略和性能。达标可有据跳过。

输入步骤 [03](#step-03)、[09](#step-09)、[13](#step-13) · 必要时退回 [03](#step-03)、[04](#step-04)、[07](#step-07)、[09](#step-09)、[10](#step-10)、[11](#step-11)、[12](#step-12)、[13](#step-13) · 证据 —

## 证据索引

完整文件哈希和双语案例版本见验收记录。实验摘要只支持表内范围，复跑所需的原始输入和权重以各协议的可用性为准。

| 编号 | 来源 | 类别 | SHA-256 前 12 位 |
| --- | --- | --- | --- |
| E01 | [英语记录](../../cases/C19/case.en.json) | `case` | `cab9d56ec946` |
| E02 | [中文记录](../../cases/C19/case.zh.json) | `case` | `f2a0535fc945` |
| E03 | [片段与发布版本](../../evidence/C19/source.json) | `optical_summary` | `fc7b62c64d2b` |
| E04 | [相机拟合点](../../evidence/C19/camera.json) | `optical_summary` | `ca9b0a8688e8` |
| E05 | [追踪与时序](../../evidence/C19/alignment.json) | `optical_summary` | `6de0e3636cec` |
| E06 | [逐帧对照](../../evidence/C19/alignment.csv) | `optical_summary` | `d709f7060bc6` |
| E07 | [手部估计与掩码](../../evidence/C19/hands.npz) | `optical_summary` | `895e0c9596ce` |
| E08 | [原始手套和时间戳](../../evidence/C19/sensors.npz) | `asset` | `79cf85abbe91` |
| E09 | [原始解码帧哈希](../../evidence/C19/decoded.json) | `optical_summary` | `0ed2bcca31a5` |
| E10 | [逐帧对照视频](../../evidence/video/C19.mp4) | `asset` | `c65f2075b81d` |
| E11 | [接触干预视频](../../evidence/video/C19-mechanism.mp4) | `asset` | `d9598da082c7` |
| E12 | [画面时钟](../../evidence/video/C19.csv) | `asset` | `485159fc17ac` |
| E13 | [任务验收协议](../../runners/ego5/specs/protocol.json) | `protocol` | `b73b63e7b20b` |
| E14 | [实验和回归设计](../../runners/ego5/specs/verification.md) | `protocol` | `3a664ce8da0c` |
| E15 | [完整场景 XML](../../runners/ego5/rollouts/C19/scene.xml) | `asset` | `cff2642380b5` |
| E16 | [无渲染回放场景](../../runners/ego5/rollouts/C19/headless.xml) | `asset` | `6084b4004404` |
| E17 | [夹爪网格来源](../../runners/ego5/ego5/assets/source.json) | `asset` | `e27b0a5b5aa6` |
| E18 | [步进器](../../runners/ego5/ego5/engine.py) | `code` | `35f819973448` |
| E19 | [模型生成](../../runners/ego5/ego5/model.py) | `code` | `6f55134c5456` |
| E20 | [外观与相机](../../runners/ego5/ego5/visual.py) | `code` | `3b716ce2dc43` |
| E21 | [参考运动](../../runners/ego5/ego5/tasks.py) | `code` | `120996040963` |
| E22 | [独立判据](../../runners/ego5/ego5/judge.py) | `code` | `a8328a641572` |
| E23 | [物理复核与参数扰动](../../evidence/C19/physics.json) | `simulation_result` | `5c7239b851a4` |
| E24 | [三组配对耗时](../../evidence/C19/benchmark.json) | `benchmark` | `8e593db7d732` |
| E25 | [物理检查](../../evidence/C19/audit-physics.json) | `simulation_result` | `2c703a78d666` |
| E26 | [吞吐检查](../../evidence/C19/audit-profile.json) | `benchmark` | `b988fac0faa6` |
| E27 | [协议检查](../../evidence/C19/audit-procedure.json) | `protocol` | `d5920f7132fc` |
| E28 | [资产检查](../../evidence/C19/audit-asset.json) | `asset` | `6d339b4d258f` |
| E29 | [单环境回放](../../runners/ego5/rollout.py) | `code` | `ae01326f99f1` |
| E30 | [力与事件记录](../../runners/ego5/measure.py) | `code` | `b314452ef619` |
| E31 | [重放复查](../../runners/ego5/verify.py) | `code` | `c4215d683320` |
| E32 | [故障隔离及静止对照](../../evidence/C19/safeguards.json) | `simulation_result` | `4afc00221e3a` |
| E33 | [七组接触与轨迹](../../runners/ego5/rollouts/C19/traces.npz) | `simulation_result` | `747723e44b25` |
| E34 | [夹爪原始模型](../../runners/ego5/ego5/assets/linear_4310.xml) | `asset` | `92a2eb7ad827` |
| E35 | [回放相机](../../runners/ego5/ego5/assets/cameras.json) | `asset` | `cf013aab6753` |
| E36 | [夹爪许可](../../runners/ego5/ego5/assets/LICENSE) | `asset` | `7cd0a0224a28` |
| E37 | [来源与许可](../../runners/ego5/NOTICE.md) | `asset` | `47012aef0d13` |
