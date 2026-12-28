# C20 · 取出气泡膜包裹 · 场景验收

2026-12-28 · 案例 v1.0.0 · 流程 v1.0.0 · [English](ACCEPTANCE.en.md) · [六章技术报告](REPORT.zh.md) · [团队评审页](REVIEW.zh.html) · [验收记录](workflow.json) · [流程说明](../../docs/WORKFLOW.zh.md)

**用途**　在单个 MuJoCo 4.1.0 环境中回放与头戴实拍对齐的参考动作，检验接触机理和反事实。

**交付候选 — · L1 待证**　实物确认未定，可核验实物样本 0。有评审记录的步骤 0/14。

限定范围达成 6 · 部分达成 5 · 待评估 3。各步按声明范围判断，不按数量折算总分。工程复核与正式签核分别记录。

| 验收维度 | 结论 | 证据支持的范围 | 依据 |
| --- | --- | --- | --- |
| 任务可行性 | 部分达成 | 双侧载荷超过 0.025 N 至少 80 ms。总压缩量至少 0.5 mm，最低点越过前壁时高出 3 mm 以上。落点误差不超过 35 mm。最后 0.2 s 内有支承、无夹持，漂移小于 5 mm，残余压缩小于 0.5 mm。没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。 | [E01](../../cases/C20/case.en.json) [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C20/physics.json) |
| 物理与动力学 | 部分达成 | 正常与减半步长均通过，断接触和失误动作均失败。目标相关最大单指载荷及右指尖读数的较大值为 3.893 N，最大重叠 0.222 mm。气泡轮廓是外观细节。没有气体流动、爆裂、膜折叠、撕扯和箱壁挠曲。不能据此预测包装损伤。 | [E23](../../evidence/C20/physics.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) |
| 防作弊 | 限定范围达成 | 重置后逐积分区间检查时钟、速度、位置、加速度、触觉、警告和外力。记录实际控制、关节轨迹、接触双方、法向载荷、冲量和作用于目标的竖直分量。用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。 | [E23](../../evidence/C20/physics.json) [E22](../../runners/ego5/ego5/judge.py) [E18](../../runners/ego5/ego5/engine.py) |
| 标定 | 缺关键证据 | 没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。 | [E05](../../evidence/C20/alignment.json) [E14](../../runners/ego5/specs/verification.md) [E04](../../evidence/C20/camera.json) |
| 成功与失败机理 | 限定范围达成 | 双侧法向夹持压缩两只被动滑块，切向摩擦把竖直载荷传给内装物。抬升后跨过前壁，支承由手指转移给垫面，侧面回弹。右指保持 47.5 mm 半开度，F2025 查验包裹两侧是否受力。 | [E23](../../evidence/C20/physics.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) |
| RL 有效性 | 待评估 | 本次只评估单环境脚本回放。未提交或评估训练配置及策略。 | [E13](../../runners/ego5/specs/protocol.json) |

## 按优先级补齐

| 步骤与主责 | 下一步 | 关闭条件 |
| --- | --- | --- |
| [01 Ego 与行业任务分析](#step-01) · Ego | 由独立工艺人员核对阈值并签署适用范围。 | 签字确认阈值并关闭操作范围分歧。 |
| [08 后验与实验辨识](#step-08) · 标定 | 做准静态压缩回线，测卸载后残余位移。两档加载速度并在卸载后跟踪一秒。去除泡膜称重并测量重心。按三档法向载荷做慢速横拉，记录首次滑动的拉力。 | 每项至少十次标定、十次独立留出。留出中位峰力偏差超过 20%、关键位置误差超过 10 mm、角度误差超过 10° 或时间偏差超过 0.15 s 则拒收。 |

## 十四步交付状态

| 步骤 | 主责 → 接收 | 结论 | 尚缺的证据或范围 | 记录 |
| --- | --- | --- | --- | --- |
| [01 Ego 与行业任务分析](#step-01) | Ego → Solver、Task/RL、标定 | 部分达成 | 没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E03](../../evidence/C20/source.json) [E05](../../evidence/C20/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E10](../../evidence/video/C20.mp4) [E11](../../evidence/video/C20-mechanism.mp4) [E12](../../evidence/video/C20.csv) [E08](../../evidence/C20/sensors.npz) [E07](../../evidence/C20/hands.npz) [E09](../../evidence/C20/decoded.json) [E06](../../evidence/C20/alignment.csv) [E37](../../runners/ego5/NOTICE.md) |
| [02 关键物理响应](#step-02) | Solver → 标定、建模、Task/RL | 限定范围达成 | 不可压缩硬芯，圆形上表面为外观、线性弹簧和黏性阻尼、刚性折盖与箱体、刚性夹爪和有限力伺服。、刚性单边支承 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C20/physics.json) [E14](../../runners/ego5/specs/verification.md) |
| [03 模型选择、时间预算与验证计划](#step-03) | Solver → 标定、建模、Rollout | 限定范围达成 | 包装用两个受弹簧约束的侧面建模，内装物有六个自由度。左手稳定纸箱的作用等价成固定边界。气泡轮廓是外观细节。没有气体流动、爆裂、膜折叠、撕扯和箱壁挠曲。不能据此预测包装损伤。 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E16](../../runners/ego5/rollouts/C20/headless.xml) [E24](../../evidence/C20/benchmark.json) [E26](../../evidence/C20/audit-profile.json) [E27](../../evidence/C20/audit-procedure.json) |
| [04 求解器能力与改造](#step-04) | Solver → 建模、Task/RL、Rollout | 限定范围达成 | 双侧法向夹持压缩两只被动滑块，切向摩擦把竖直载荷传给内装物。抬升后跨过前壁，支承由手指转移给垫面，侧面回弹。 | [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E23](../../evidence/C20/physics.json) [E25](../../evidence/C20/audit-physics.json) [E26](../../evidence/C20/audit-profile.json) [E24](../../evidence/C20/benchmark.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) |
| [05 参数与可辨识性](#step-05) | 标定 → Solver、建模 | 部分达成 | 视频不能给出实物参数的可辨识范围。 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E05](../../evidence/C20/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E27](../../evidence/C20/audit-procedure.json) |
| [06 先验与不确定性](#step-06) | 标定 → Solver、建模、Task/RL | 部分达成 | 对两个物理参数分别做 0.70 倍、1.30 倍单因素反事实。记录失败、力和任务结果。未给出实物先验支持的联合不确定度。 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E23](../../evidence/C20/physics.json) [E25](../../evidence/C20/audit-physics.json) [E21](../../runners/ego5/ego5/tasks.py) |
| [07 物理原型 Template](#step-07) | Solver → 标定、建模、Task/RL | 限定范围达成 | 纸箱和打开的箱盖固定。包裹自由静置在箱底，右夹爪在箱外。双侧法向夹持压缩两只被动滑块，切向摩擦把竖直载荷传给内装物。抬升后跨过前壁，支承由手指转移给垫面，侧面回弹。 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E16](../../runners/ego5/rollouts/C20/headless.xml) [E23](../../evidence/C20/physics.json) [E28](../../evidence/C20/audit-asset.json) [E25](../../evidence/C20/audit-physics.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) |
| [08 后验与实验辨识](#step-08) | 标定 → Solver、建模、Task/RL | 部分达成 | 没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E14](../../runners/ego5/specs/verification.md) [E13](../../runners/ego5/specs/protocol.json) [E27](../../evidence/C20/audit-procedure.json) [E08](../../evidence/C20/sensors.npz) [E05](../../evidence/C20/alignment.json) |
| [09 资产与场景精建](#step-09) | 建模 → Solver、Task/RL | 部分达成 | 两侧为相同像素范围的裁切。按视频视场角、人工对应点和名义尺寸拟合针孔相机。像素残差只描述参与拟合的关键帧。 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E03](../../evidence/C20/source.json) [E04](../../evidence/C20/camera.json) [E17](../../runners/ego5/ego5/assets/source.json) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E20](../../runners/ego5/ego5/visual.py) [E23](../../evidence/C20/physics.json) [E28](../../evidence/C20/audit-asset.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E34](../../runners/ego5/ego5/assets/linear_4310.xml) [E35](../../runners/ego5/ego5/assets/cameras.json) [E36](../../runners/ego5/ego5/assets/LICENSE) |
| [10 机器人与任务实例](#step-10) | Task/RL → Rollout、标定 | 限定范围达成 | 以 30 Hz 给每只夹爪下发以米为单位的 XYZ 与半开度绝对目标。伺服器受力限约束，目标在每个控制周期内逐步插值。工件仅在复位时初始化。未验证完整机械臂可达性和真机力控。 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E22](../../runners/ego5/ego5/judge.py) [E23](../../evidence/C20/physics.json) [E19](../../runners/ego5/ego5/model.py) [E13](../../runners/ego5/specs/protocol.json) [E25](../../evidence/C20/audit-physics.json) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C20/safeguards.json) [E31](../../runners/ego5/verify.py) [E33](../../runners/ego5/rollouts/C20/traces.npz) |
| [11 参考轨迹与失败对照](#step-11) | Task/RL → Rollout、标定 | 限定范围达成 | 第一帧为复位。帧 j 的状态对应 j/30 s，之前的 40 个积分区间提供其载荷。片段含首尾帧，同速无变速。正常与减半步长均通过，断接触和失误动作均失败。目标相关最大单指载荷及右指尖读数的较大值为 3.893 N，最大重叠 0.222 mm。 | [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E23](../../evidence/C20/physics.json) [E25](../../evidence/C20/audit-physics.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C20/safeguards.json) [E31](../../runners/ego5/verify.py) |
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
| `observation` | 视频观察 · Ego | F1998 手进入箱内，F2030 包裹越过箱口，F2063 已来到前方，F2117 右手松开。 | 拟合片段关键事件最大偏差 2.62 帧。手套与仿真接触时段 F1 为 0.931，仅作时序诊断。 [E03](../../evidence/C20/source.json) [E05](../../evidence/C20/alignment.json) [E06](../../evidence/C20/alignment.csv) |
| `delivery` | 项目判据 · Task/RL | 双侧载荷超过 0.025 N 至少 80 ms。总压缩量至少 0.5 mm，最低点越过前壁时高出 3 mm 以上。落点误差不超过 35 mm。最后 0.2 s 内有支承、无夹持，漂移小于 5 mm，残余压缩小于 0.5 mm。 | 右指保持 47.5 mm 半开度，F2025 查验包裹两侧是否受力。 [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E23](../../evidence/C20/physics.json) |
| `load` | 项目判据 · Solver | 全程要求状态有限、无警告、最大接触重叠不超过 3 mm，指尖和目标接触载荷不超过 40 N。达标路径、速度和接触时刻可以变化。 | 重置后逐积分区间检查时钟、速度、位置、加速度、触觉、警告和外力。记录实际控制、关节轨迹、接触双方、法向载荷、冲量和作用于目标的竖直分量。 [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C20/physics.json) [E22](../../runners/ego5/ego5/judge.py) |

## 从物理响应追到参数和测量

| 响应与阶段 | 传力与模型 | 参数组与信号 | 可推翻假设的试验 |
| --- | --- | --- | --- |
| **取出气泡膜包裹** `contact-chain`<br>伸入纸箱、夹紧包裹、抬过箱沿、越过前壁、放下并松爪<br>要求 `observation` `delivery` `load` | 双侧法向夹持压缩两只被动滑块，切向摩擦把竖直载荷传给内装物。抬升后跨过前壁，支承由手指转移给垫面，侧面回弹。 包装用两个受弹簧约束的侧面建模，内装物有六个自由度。左手稳定纸箱的作用等价成固定边界。只有机械夹爪的笛卡尔滑台和两根联动指的有限力位置伺服器受控。工件的初始状态仅在复位时指定。 | 包膜侧面等效刚度、侧面滑块阻尼、内装物质量、夹爪表面滑动摩擦<br>`glove` `normal` `touch` `wrap_crush` `support` | 右指保持 47.5 mm 半开度，F2025 查验包裹两侧是否受力。用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。 [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E14](../../runners/ego5/specs/verification.md) [E23](../../evidence/C20/physics.json) |

[通道、单位和采样建议](signals.zh.csv) · [观测表](observations.csv)

## 先验与待辨识量

范围空缺表示缺可信上下界。判据、图像代理量和材料参数的含义不同。

| 标定组 / 参数 | 类型 | 含义 | 名义值与单位 | 范围与依据 | 混淆项 |
| --- | --- | --- | --- | --- | --- |
| `spring` / `prior-spring` | 假设 | 包膜侧面等效刚度的初值为 960.0 N/m。 | 960 N/m | — | 手部遮挡变形，接触深度与刚度耦合。 [E15](../../runners/ego5/rollouts/C20/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |
| `damping` / `prior-damping` | 假设 | 侧面滑块阻尼的初值为 2.7 N s/m。 | 2.7 N s/m | — | 30 Hz 画面无法分辨短暂回弹。 [E15](../../runners/ego5/rollouts/C20/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |
| `mass` / `prior-mass` | 假设 | 内装物质量的初值为 0.094 kg。 | 0.094 kg | — | 夹紧余量与质量耦合。 [E15](../../runners/ego5/rollouts/C20/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |
| `mu` / `prior-mu` | 假设 | 夹爪表面滑动摩擦的初值为 1.2 1。 | 1.2 | — | 视频看得到滑移，无法分离法向载荷和摩擦。 [E15](../../runners/ego5/rollouts/C20/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |

## 参考动作与失败首因

| 轨迹 | 预期 | 涉及响应 | 触发及结果 | 复核和干预 |
| --- | --- | --- | --- | --- |
| `positive` | 成功 | `contact-chain` | 纸箱和打开的箱盖固定。包裹自由静置在箱底，右夹爪在箱外。 | 伸入已打开的纸箱，夹住粉色气泡膜包裹。抬过前壁，向操作者移动，在垫面放稳。 [E23](../../evidence/C20/physics.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) |
| `disconnect` | 失败 | `contact-chain` | 纸箱和打开的箱盖固定。包裹自由静置在箱底，右夹爪在箱外。 | 用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。 [E23](../../evidence/C20/physics.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) |
| `miss` | 失败 | `contact-chain` | 纸箱和打开的箱盖固定。包裹自由静置在箱底，右夹爪在箱外。 | 右指保持 47.5 mm 半开度，F2025 查验包裹两侧是否受力。 [E23](../../evidence/C20/physics.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) |

## 各步依据与退回路径

<a id="step-01"></a>

### 01 Ego 与行业任务分析 · 部分达成

主责 Ego · 协作 Task/RL、标定 · 交给 Solver、Task/RL、标定

**放行条件**　能区分目的、工艺约束与个人习惯，关键分歧有责任人和证据。

**来源、时钟与可观测性**　F1998 手进入箱内，F2030 包裹越过箱口，F2063 已来到前方，F2117 右手松开。第一帧为复位。帧 j 的状态对应 j/30 s，之前的 40 个积分区间提供其载荷。片段含首尾帧，同速无变速。

**行业依据、专家意见与分歧**　全程要求状态有限、无警告、最大接触重叠不超过 3 mm，指尖和目标接触载荷不超过 40 N。达标路径、速度和接触时刻可以变化。没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**目标、等价路径与禁止行为**　伸入已打开的纸箱，夹住粉色气泡膜包裹。抬过前壁，向操作者移动，在垫面放稳。

**缺口**　没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**下一步**　由独立工艺人员核对阈值并签署适用范围。

输入步骤 Ego · 必要时退回 [01](#step-01) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E03](../../evidence/C20/source.json) [E05](../../evidence/C20/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E10](../../evidence/video/C20.mp4) [E11](../../evidence/video/C20-mechanism.mp4) [E12](../../evidence/video/C20.csv) [E08](../../evidence/C20/sensors.npz) [E07](../../evidence/C20/hands.npz) [E09](../../evidence/C20/decoded.json) [E06](../../evidence/C20/alignment.csv) [E37](../../runners/ego5/NOTICE.md)

<a id="step-02"></a>

### 02 关键物理响应 · 限定范围达成

主责 Solver · 协作 Ego、标定、建模 · 交给 标定、建模、Task/RL

**放行条件**　每种关键响应均有施力、传力、独立读数和可推翻的假设。

**材料、本构与耦合边界**　不可压缩硬芯，圆形上表面为外观、线性弹簧和黏性阻尼、刚性折盖与箱体、刚性夹爪和有限力伺服。、刚性单边支承

输入步骤 [01](#step-01) · 必要时退回 [01](#step-01)、[02](#step-02) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C20/physics.json) [E14](../../runners/ego5/specs/verification.md)

<a id="step-03"></a>

### 03 模型选择、时间预算与验证计划 · 限定范围达成

主责 Solver · 协作 标定、Task/RL、Rollout · 交给 标定、建模、Rollout

**放行条件**　模型、排除项、时间预算、拒绝条件与独立验证计划同时明确。

**备选模型、取舍和失效边界**　包装用两个受弹簧约束的侧面建模，内装物有六个自由度。左手稳定纸箱的作用等价成固定边界。气泡轮廓是外观细节。没有气体流动、爆裂、膜折叠、撕扯和箱壁挠曲。不能据此预测包装损伤。

AMD Ryzen 9 8945HX / Windows x64 / Python 3.12.14 · `control_hz` 30 Hz · `dt_ms` 0.8333333333333334 ms · `substeps` 40 substeps · `min_rtf` 1.0 RTF · `min_train_steps_per_s` — · `max_memory_mib` — · `deadline_ms` — · `min_on_time_pct` —

单 CPU 世界，关闭渲染，保留全部逐步遥测。编译和写盘时间不计。每秒至少 30 个完整控制区间。

**数值验证、实物确认、UQ 与动力学**　用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。每项至少十次标定、十次独立留出。留出中位峰力偏差超过 20%、关键位置误差超过 10 mm、角度误差超过 10° 或时间偏差超过 0.15 s 则拒收。

输入步骤 [01](#step-01)、[02](#step-02) · 必要时退回 [01](#step-01)、[02](#step-02)、[03](#step-03) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E16](../../runners/ego5/rollouts/C20/headless.xml) [E24](../../evidence/C20/benchmark.json) [E26](../../evidence/C20/audit-profile.json) [E27](../../evidence/C20/audit-procedure.json)

<a id="step-04"></a>

### 04 求解器能力与改造 · 限定范围达成

主责 Solver · 协作 标定、Rollout · 交给 建模、Task/RL、Rollout

**放行条件**　区分原生能力、模型扩展与性能优化，每种改动通过同条件回归。

**原生能力及缺失机理**　双侧法向夹持压缩两只被动滑块，切向摩擦把竖直载荷传给内装物。抬升后跨过前壁，支承由手指转移给垫面，侧面回弹。

**实现路径与性能对照**　单 CPU 世界，关闭渲染，保留全部逐步遥测。编译和写盘时间不计。每秒至少 30 个完整控制区间。精简几何的中位吞吐为每秒 398.2 个控制区间，完整外观为 375.4。

**越界检测、降级和回归**　若关键事件变化超过 0.10 s，先检查接触参数和离散化。不要跨步长沿用验收结论。

输入步骤 [02](#step-02)、[03](#step-03) · 必要时退回 [02](#step-02)、[03](#step-03)、[04](#step-04) · 证据 [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E23](../../evidence/C20/physics.json) [E25](../../evidence/C20/audit-physics.json) [E26](../../evidence/C20/audit-profile.json) [E24](../../evidence/C20/benchmark.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py)

<a id="step-05"></a>

### 05 参数与可辨识性 · 部分达成

主责 标定 · 协作 Solver、Ego · 交给 Solver、建模

**放行条件**　区分物性、几何、驱动和数值量，声明参数混淆、可行域与最小补测。

**可辨识量与混淆项**　手部遮挡变形，接触深度与刚度耦合。30 Hz 画面无法分辨短暂回弹。夹紧余量与质量耦合。视频看得到滑移，无法分离法向载荷和摩擦。

**激励、读数与拒绝准则**　做准静态压缩回线，测卸载后残余位移。两档加载速度并在卸载后跟踪一秒。去除泡膜称重并测量重心。按三档法向载荷做慢速横拉，记录首次滑动的拉力。每项至少十次标定、十次独立留出。留出中位峰力偏差超过 20%、关键位置误差超过 10 mm、角度误差超过 10° 或时间偏差超过 0.15 s 则拒收。

**缺口**　视频不能给出实物参数的可辨识范围。

**下一步**　做准静态压缩回线，测卸载后残余位移。两档加载速度并在卸载后跟踪一秒。去除泡膜称重并测量重心。按三档法向载荷做慢速横拉，记录首次滑动的拉力。

输入步骤 [02](#step-02)、[03](#step-03)、[04](#step-04) · 必要时退回 [02](#step-02)、[03](#step-03)、[05](#step-05) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E05](../../evidence/C20/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E27](../../evidence/C20/audit-procedure.json)

<a id="step-06"></a>

### 06 先验与不确定性 · 部分达成

主责 标定 · 协作 Ego、Solver、建模 · 交给 Solver、建模、Task/RL

**放行条件**　值、单位和来源可追溯，范围有依据，或已证明未知项不改变目标结论。

**联合变化与结论敏感性**　对两个物理参数分别做 0.70 倍、1.30 倍单因素反事实。记录失败、力和任务结果。未给出实物先验支持的联合不确定度。

**缺口**　对两个物理参数分别做 0.70 倍、1.30 倍单因素反事实。记录失败、力和任务结果。未给出实物先验支持的联合不确定度。

**下一步**　做准静态压缩回线，测卸载后残余位移。两档加载速度并在卸载后跟踪一秒。去除泡膜称重并测量重心。按三档法向载荷做慢速横拉，记录首次滑动的拉力。

输入步骤 [05](#step-05) · 必要时退回 [02](#step-02)、[05](#step-05)、[06](#step-06) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E23](../../evidence/C20/physics.json) [E25](../../evidence/C20/audit-physics.json) [E21](../../runners/ego5/ego5/tasks.py)

<a id="step-07"></a>

### 07 物理原型 Template · 限定范围达成

主责 Solver · 协作 建模、标定、Task/RL · 交给 标定、建模、Task/RL

**放行条件**　关键机制能被激励、测量、独立复跑和反证，原型的必需参数均可配置。

**必要几何、配置与自由度**　纸箱和打开的箱盖固定。包裹自由静置在箱底，右夹爪在箱外。双侧法向夹持压缩两只被动滑块，切向摩擦把竖直载荷传给内装物。抬升后跨过前壁，支承由手指转移给垫面，侧面回弹。

**单机制试验、负对照与输出**　右指保持 47.5 mm 半开度，F2025 查验包裹两侧是否受力。用 2,400 Hz 重放相同指令并要求任务结论一致，关键时刻差不超过 0.10 s。断开工具与目标间的碰撞后应无相应载荷且任务失败。

输入步骤 [03](#step-03)、[04](#step-04)、[05](#step-05)、[06](#step-06) · 必要时退回 [02](#step-02)、[03](#step-03)、[04](#step-04)、[05](#step-05)、[06](#step-06) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E16](../../runners/ego5/rollouts/C20/headless.xml) [E23](../../evidence/C20/physics.json) [E28](../../evidence/C20/audit-asset.json) [E25](../../evidence/C20/audit-physics.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py)

<a id="step-08"></a>

### 08 后验与实验辨识 · 部分达成

主责 标定 · 协作 Ego、Solver · 交给 Solver、建模、Task/RL

**放行条件**　同一组参数解释拟合及独立留出响应。豁免需证明先验不确定性不影响用途。

**样件、仪器、激励和划分**　做准静态压缩回线，测卸载后残余位移。两档加载速度并在卸载后跟踪一秒。去除泡膜称重并测量重心。按三档法向载荷做慢速横拉，记录首次滑动的拉力。每项至少十次标定、十次独立留出。留出中位峰力偏差超过 20%、关键位置误差超过 10 mm、角度误差超过 10° 或时间偏差超过 0.15 s 则拒收。

**拟合结果、区间与留出残差**　没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**补测或豁免的依据**　没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**缺口**　没有独立标定台架、实物留出试验或专家签字。视频与手套只用于参考轨迹和相对时序。

**下一步**　做准静态压缩回线，测卸载后残余位移。两档加载速度并在卸载后跟踪一秒。去除泡膜称重并测量重心。按三档法向载荷做慢速横拉，记录首次滑动的拉力。

输入步骤 [05](#step-05)、[06](#step-06)、[07](#step-07) · 必要时退回 [02](#step-02)、[03](#step-03)、[05](#step-05)、[06](#step-06)、[07](#step-07) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E14](../../runners/ego5/specs/verification.md) [E13](../../runners/ego5/specs/protocol.json) [E27](../../evidence/C20/audit-procedure.json) [E08](../../evidence/C20/sensors.npz) [E05](../../evidence/C20/alignment.json)

<a id="step-09"></a>

### 09 资产与场景精建 · 部分达成

主责 建模 · 协作 Ego、Solver、标定 · 交给 Solver、Task/RL

**放行条件**　渲染、碰撞和惯量几何分别有依据，换资产后关键响应和负对照仍达标。

**图纸、坐标、尺寸与材料**　两侧为相同像素范围的裁切。按视频视场角、人工对应点和名义尺寸拟合针孔相机。像素残差只描述参与拟合的关键帧。气泡轮廓是外观细节。没有气体流动、爆裂、膜折叠、撕扯和箱壁挠曲。不能据此预测包装损伤。

**代理几何和替换前后响应**　增加外观后重放正常和断接触两组轨迹，广义坐标完全一致。

**缺口**　两侧为相同像素范围的裁切。按视频视场角、人工对应点和名义尺寸拟合针孔相机。像素残差只描述参与拟合的关键帧。

**下一步**　实测尺寸、相机外参、质量、惯量和接触面。

输入步骤 [01](#step-01)、[07](#step-07)、[08](#step-08) · 必要时退回 [02](#step-02)、[03](#step-03)、[07](#step-07)、[08](#step-08)、[09](#step-09) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E03](../../evidence/C20/source.json) [E04](../../evidence/C20/camera.json) [E17](../../runners/ego5/ego5/assets/source.json) [E15](../../runners/ego5/rollouts/C20/scene.xml) [E20](../../runners/ego5/ego5/visual.py) [E23](../../evidence/C20/physics.json) [E28](../../evidence/C20/audit-asset.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E34](../../runners/ego5/ego5/assets/linear_4310.xml) [E35](../../runners/ego5/ego5/assets/cameras.json) [E36](../../runners/ego5/ego5/assets/LICENSE)

<a id="step-10"></a>

### 10 机器人与任务实例 · 限定范围达成

主责 Task/RL · 协作 Ego、建模、Solver · 交给 Rollout、标定

**放行条件**　本体能够执行允许的操作。成功、真实失败、超时和数值异常可独立判别。

**本体、可达性、驱动和传感**　以 30 Hz 给每只夹爪下发以米为单位的 XYZ 与半开度绝对目标。伺服器受力限约束，目标在每个控制周期内逐步插值。工件仅在复位时初始化。未验证完整机械臂可达性和真机力控。

**独立判据、工况分布及防作弊**　双侧载荷超过 0.025 N 至少 80 ms。总压缩量至少 0.5 mm，最低点越过前壁时高出 3 mm 以上。落点误差不超过 35 mm。最后 0.2 s 内有支承、无夹持，漂移小于 5 mm，残余压缩小于 0.5 mm。全程要求状态有限、无警告、最大接触重叠不超过 3 mm，指尖和目标接触载荷不超过 40 N。达标路径、速度和接触时刻可以变化。

输入步骤 [01](#step-01)、[03](#step-03)、[09](#step-09) · 必要时退回 [01](#step-01)、[03](#step-03)、[09](#step-09)、[10](#step-10) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E22](../../runners/ego5/ego5/judge.py) [E23](../../evidence/C20/physics.json) [E19](../../runners/ego5/ego5/model.py) [E13](../../runners/ego5/specs/protocol.json) [E25](../../evidence/C20/audit-physics.json) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C20/safeguards.json) [E31](../../runners/ego5/verify.py) [E33](../../runners/ego5/rollouts/C20/traces.npz)

<a id="step-11"></a>

### 11 参考轨迹与失败对照 · 限定范围达成

主责 Task/RL · 协作 Ego、Solver · 交给 Rollout、标定

**放行条件**　从规定初态仅施加允许动作，完整复现成功及指定失败。单变量干预能检验原因。

**参考、对齐与完整复跑**　第一帧为复位。帧 j 的状态对应 j/30 s，之前的 40 个积分区间提供其载荷。片段含首尾帧，同速无变速。正常与减半步长均通过，断接触和失误动作均失败。目标相关最大单指载荷及右指尖读数的较大值为 3.893 N，最大重叠 0.222 mm。

**失败触发、反事实与无效轨迹**　夹爪未压到包裹则无法越过箱沿。未放稳、未松开或侧面无法回弹也失败。右指保持 47.5 mm 半开度，F2025 查验包裹两侧是否受力。

输入步骤 [07](#step-07)、[09](#step-09)、[10](#step-10) · 必要时退回 [01](#step-01)、[02](#step-02)、[07](#step-07)、[08](#step-08)、[09](#step-09)、[10](#step-10) · 证据 [E01](../../cases/C20/case.en.json) [E02](../../cases/C20/case.zh.json) [E23](../../evidence/C20/physics.json) [E25](../../evidence/C20/audit-physics.json) [E33](../../runners/ego5/rollouts/C20/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C20/safeguards.json) [E31](../../runners/ego5/verify.py)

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
| E01 | [英语记录](../../cases/C20/case.en.json) | `case` | `2bbb749118a5` |
| E02 | [中文记录](../../cases/C20/case.zh.json) | `case` | `9b0d1593f795` |
| E03 | [片段与发布版本](../../evidence/C20/source.json) | `optical_summary` | `12ca54c1e3e8` |
| E04 | [相机拟合点](../../evidence/C20/camera.json) | `optical_summary` | `a15c52f7b76f` |
| E05 | [追踪与时序](../../evidence/C20/alignment.json) | `optical_summary` | `e18a162708fe` |
| E06 | [逐帧对照](../../evidence/C20/alignment.csv) | `optical_summary` | `004428a579df` |
| E07 | [手部估计与掩码](../../evidence/C20/hands.npz) | `optical_summary` | `32d72537274b` |
| E08 | [原始手套和时间戳](../../evidence/C20/sensors.npz) | `asset` | `1efbca18540e` |
| E09 | [原始解码帧哈希](../../evidence/C20/decoded.json) | `optical_summary` | `63ca113133a8` |
| E10 | [逐帧对照视频](../../evidence/video/C20.mp4) | `asset` | `025c9244fc5b` |
| E11 | [接触干预视频](../../evidence/video/C20-mechanism.mp4) | `asset` | `40e1de4a9037` |
| E12 | [画面时钟](../../evidence/video/C20.csv) | `asset` | `13ce915bf2db` |
| E13 | [任务验收协议](../../runners/ego5/specs/protocol.json) | `protocol` | `b73b63e7b20b` |
| E14 | [实验和回归设计](../../runners/ego5/specs/verification.md) | `protocol` | `3a664ce8da0c` |
| E15 | [完整场景 XML](../../runners/ego5/rollouts/C20/scene.xml) | `asset` | `2a4be69ab67f` |
| E16 | [无渲染回放场景](../../runners/ego5/rollouts/C20/headless.xml) | `asset` | `bd47a015e02a` |
| E17 | [夹爪网格来源](../../runners/ego5/ego5/assets/source.json) | `asset` | `e27b0a5b5aa6` |
| E18 | [步进器](../../runners/ego5/ego5/engine.py) | `code` | `35f819973448` |
| E19 | [模型生成](../../runners/ego5/ego5/model.py) | `code` | `6f55134c5456` |
| E20 | [外观与相机](../../runners/ego5/ego5/visual.py) | `code` | `3b716ce2dc43` |
| E21 | [参考运动](../../runners/ego5/ego5/tasks.py) | `code` | `120996040963` |
| E22 | [独立判据](../../runners/ego5/ego5/judge.py) | `code` | `a8328a641572` |
| E23 | [物理复核与参数扰动](../../evidence/C20/physics.json) | `simulation_result` | `3e1a6d420feb` |
| E24 | [三组配对耗时](../../evidence/C20/benchmark.json) | `benchmark` | `79c029662de1` |
| E25 | [物理检查](../../evidence/C20/audit-physics.json) | `simulation_result` | `d84e593f9e6d` |
| E26 | [吞吐检查](../../evidence/C20/audit-profile.json) | `benchmark` | `118d612d1f5e` |
| E27 | [协议检查](../../evidence/C20/audit-procedure.json) | `protocol` | `13aba1a1c5fc` |
| E28 | [资产检查](../../evidence/C20/audit-asset.json) | `asset` | `1837864b1e39` |
| E29 | [单环境回放](../../runners/ego5/rollout.py) | `code` | `ae01326f99f1` |
| E30 | [力与事件记录](../../runners/ego5/measure.py) | `code` | `b314452ef619` |
| E31 | [重放复查](../../runners/ego5/verify.py) | `code` | `c4215d683320` |
| E32 | [故障隔离及静止对照](../../evidence/C20/safeguards.json) | `simulation_result` | `e3a408b346d8` |
| E33 | [七组接触与轨迹](../../runners/ego5/rollouts/C20/traces.npz) | `simulation_result` | `39971f9661ea` |
| E34 | [夹爪原始模型](../../runners/ego5/ego5/assets/linear_4310.xml) | `asset` | `92a2eb7ad827` |
| E35 | [回放相机](../../runners/ego5/ego5/assets/cameras.json) | `asset` | `cf013aab6753` |
| E36 | [夹爪许可](../../runners/ego5/ego5/assets/LICENSE) | `asset` | `7cd0a0224a28` |
| E37 | [来源与许可](../../runners/ego5/NOTICE.md) | `asset` | `47012aef0d13` |
