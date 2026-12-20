# C10 · Stone 双腕撑开折叠纸托并装入六盒 · 场景验收

2026-12-20 · 案例 v1.1.0 · 流程 v1.0.0 · [English](ACCEPTANCE.en.md) · [六章技术报告](REPORT.zh.md) · [团队评审页](REVIEW.zh.html) · [验收记录](workflow.json) · [流程说明](../../docs/WORKFLOW.zh.md)

**用途**　可用于双腕撑托和六盒装盘机理研究、带异常检查的训练试验。此次选取 4.1 分组纯 GPU 路径评估 L1。整臂真机执行与实时控制另评。

**交付候选 gpu-grouped · L1 未通过**　实物确认未定，可核验实物样本 0。有评审记录的步骤 0/14。

限定范围达成 4 · 部分达成 8 · 缺关键证据 1 · 实测未过 1。各步按声明范围判断，不按数量折算总分。工程复核与正式签核分别记录。

| 验收维度 | 结论 | 证据支持的范围 | 依据 |
| --- | --- | --- | --- |
| 任务可行性 | 限定范围达成 | 双腕代理从折平初态完成六盒交接和撤手。真实整臂可行性待确认。 | [E12](../../evidence/stone/workflow/cpu.json) [E06](../../evidence/stone/handoffs.json) [E05](../../evidence/stone/protocol-4.1.json) |
| 物理与动力学 | 部分达成 | 步长、接触与求解系统已有数值复核。实测载荷、末态跨度、横搭接缝仍限制适用范围。 | [E12](../../evidence/stone/workflow/cpu.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E01](../../evidence/stone/image-priors.json) [E14](../../evidence/stone/workflow/drives500.json) |
| 防作弊 | 限定范围达成 | 限定在现有参考动作。只驱动腕爪，要求空托自持和逐盒承重交接，保留干预及超限。策略探索仍须复查。 | [E05](../../evidence/stone/protocol-4.1.json) [E13](../../evidence/stone/workflow/controls.json) [E07](../../runners/stone/stone/paper_gym.py) [E26](../../runners/stone/stone/audit.py) [E25](../../runners/stone/stone/scenes/gusset/models.json) |
| 标定 | 缺关键证据 | 有光学约束和建议试验。台架样本为零，未得到可追溯的力学后验。 | [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv) |
| 成功与失败机理 | 部分达成 | CPU 三种失败与配对干预可复现。GPU 横搭对步长敏感。缺独立真机失败样本及其频度。 | [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) [E14](../../evidence/stone/workflow/drives500.json) [E15](../../evidence/stone/workflow/drives250.json) |
| RL 有效性 | 实测未过 | 接口能更新，开盘策略有留出结果。交付候选尚未通过 L1，六盒整盘自主成功率未测。 | [E09](../../runners/stone/stone/reports/gusset41/opening/metrics.json) [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json) |

## 按优先级补齐

| 步骤与主责 | 下一步 | 关闭条件 |
| --- | --- | --- |
| [01 Ego 与行业任务分析](#step-01) · Ego | 和工艺、质检及机器人负责人确认作业边界与验收条件。 | 明确允许手法、可接受外倾和本体配置，保留分歧与签核。 |
| [08 后验与实验辨识](#step-08) · 标定 | 拆托测角片、胶线、内宽和盒厚，先做同步双侧撑开与卸载试验。 | 同一组参数预测独立样件的角度、力矩和末态跨度，公布残差与区间。 |
| [04 求解器能力与改造](#step-04) · Solver | 用同初态重放横搭越界及训练中止。 | 保留失败原档，确认接触方向、冲量及边界，对同一候选复测五轨和动作干预。 |
| [13 Rollout 与策略验收](#step-13) · Rollout | 对同一交付配置做连续 L1 验收，并独立训练和评估整盘策略。 | 同配置满足全部 L1 条件，另报含随机和固定基线的整盘留出结果。 |

## 十四步交付状态

| 步骤 | 主责 → 接收 | 结论 | 尚缺的证据或范围 | 记录 |
| --- | --- | --- | --- | --- |
| [01 Ego 与行业任务分析](#step-01) | Ego → Solver、Task/RL、标定 | 部分达成 | 原片不可公开复提。缺现场工艺、允许的替代手法和失败频度的独立签核。 | [E01](../../evidence/stone/image-priors.json) [E05](../../evidence/stone/protocol-4.1.json) [E26](../../runners/stone/stone/audit.py) [E06](../../evidence/stone/handoffs.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| [02 关键物理响应](#step-02) | Solver → 标定、建模、Task/RL | 限定范围达成 | 已识别叠层摩擦、折痕储能与耗散、角片传力、长边柔顺、指垫夹持、盒侧压缩与二次支撑。未主张能预测湿度、破坏或长期蠕变。 | [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E13](../../evidence/stone/workflow/controls.json) [E05](../../evidence/stone/protocol-4.1.json) |
| [03 模型选择、时间预算与验证计划](#step-03) | Solver → 标定、建模、Rollout | 部分达成 | 缺端到端训练吞吐、显存上限和允许漏期比例。实物力与定量外形验收尚未闭合。 | [E05](../../evidence/stone/protocol-4.1.json) [E19](../../evidence/stone/workflow/native.json) [E01](../../evidence/stone/image-priors.json) [E12](../../evidence/stone/workflow/cpu.json) [E21](../../evidence/stone/workflow/sat.json) |
| [04 求解器能力与改造](#step-04) | Solver → 建模、Task/RL、Rollout | 部分达成 | 纯 GPU 训练中止仍存在。临界接触修正只通过局部复核，未形成整场训练结论。 | [E19](../../evidence/stone/workflow/native.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E18](../../evidence/stone/workflow/precision.json) [E22](../../evidence/stone/workflow/strict.json) [E14](../../evidence/stone/workflow/drives500.json) |
| [05 参数与可辨识性](#step-05) | 标定 → Solver、建模 | 部分达成 | 尚缺逐参数可行范围、灵敏度与相关性。相似角度曲线可以对应不同折矩。 | [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv) [E05](../../evidence/stone/protocol-4.1.json) |
| [06 先验与不确定性](#step-06) | 标定 → Solver、建模、Task/RL | 部分达成 | 关键物性的可信区间、批次变化和联合分布缺实测依据。 | [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E04](../../evidence/stone/validation.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E29](../../runners/stone/stone/paper.py) |
| [07 物理原型 Template](#step-07) | Solver → 标定、建模、Task/RL | 限定范围达成 | 自由顶托、四折轴、四角折翼、柔顺侧壁、双腕与可压盒已在可运行模型中联动。原型具有运行所需的有效参数，真实值仍待第 8 步。 | [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E25](../../runners/stone/stone/scenes/gusset/models.json) [E05](../../evidence/stone/protocol-4.1.json) [E13](../../evidence/stone/workflow/controls.json) [E12](../../evidence/stone/workflow/cpu.json) [E01](../../evidence/stone/image-priors.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E29](../../runners/stone/stone/paper.py) |
| [08 后验与实验辨识](#step-08) | 标定 → Solver、建模、Task/RL | 缺关键证据 | 可核验台架样本 0。无同步测力、独立拟合与留出残差或后验范围。 | [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv) |
| [09 资产与场景精建](#step-09) | 建模 → Solver、Task/RL | 部分达成 | 刀模、胶线、装载与实机相机误差未核实。末态仿真盒顶与盘沿跨度比 1.025，低于 12 段留出影像的 1.119–1.276。 | [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) |
| [10 机器人与任务实例](#step-10) | Task/RL → Rollout、标定 | 部分达成 | 代理本体可执行仿真任务，尚缺实际夹爪型号、整臂运动、驱动限制及现场工艺容差。 | [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E25](../../runners/stone/stone/scenes/gusset/models.json) [E26](../../runners/stone/stone/audit.py) [E05](../../evidence/stone/protocol-4.1.json) [E06](../../evidence/stone/handoffs.json) |
| [11 参考轨迹与失败对照](#step-11) | Task/RL → Rollout、标定 | 限定范围达成 | 仅对 CPU 4.1 参考任务判达成。两条同源成功参考、三条失败，从初态在 0.5、0.25、0.125 ms 下共通过 15/15。成功参考各 3,977 步。 | [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E14](../../evidence/stone/workflow/drives500.json) [E15](../../evidence/stone/workflow/drives250.json) [E16](../../evidence/stone/workflow/pairs.json) [E05](../../evidence/stone/protocol-4.1.json) |
| [12 RL 环境封装](#step-12) | Task/RL → Rollout | 限定范围达成 | 仅对封装与接口检查判达成。Gymnasium 和 GPU 张量路径，54 维本体量、14 维动作。全态用于审计，奖励按进度与独立终态判据计算。 | [E10](../../runners/stone/stone/gpu/tensor.py) [E07](../../runners/stone/stone/paper_gym.py) [E08](../../runners/stone/stone/reports/gusset41/verified.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json) |
| [13 Rollout 与策略验收](#step-13) | Rollout → Task/RL、Solver、建模 | 实测未过 | 目标分组纯 GPU 路径 16 场中止 5 场。缺同一配置的显存稳态趋势与训练数据无污染审计，未证明六盒全任务可学习性。 | [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json) [E24](../../evidence/stone/workflow/launches.json) [E09](../../runners/stone/stone/reports/gusset41/opening/metrics.json) [E20](../../evidence/stone/workflow/throughput.json) |
| [14 场景优化与烘焙](#step-14) | Solver → Rollout、Task/RL | 部分达成 | 缺同一烘焙版本的性能、全轨、干预与训练共同验收。单环境定时 25 Hz 准时率仅 50.04% 与 51.14%。 | [E20](../../evidence/stone/workflow/throughput.json) [E21](../../evidence/stone/workflow/sat.json) [E19](../../evidence/stone/workflow/native.json) [E22](../../evidence/stone/workflow/strict.json) [E16](../../evidence/stone/workflow/pairs.json) |

## 训练等级与测试范围

一行对应一个固定配置。只统计完整场次的环境步与更新，中断场次保留在分母。缺数值用横线表示。回放、策略训练和实物确认分别计数。

| 配置 | 并行 | 完成/启动 | 中止 | 完成种子 | 环境步 | 最长完整单场 | 更新 | 恢复步占比 | 最高等级 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `gpu-regular` | 32 | 12/16 | 4 | 12 | 153,600 | 12,800 | 300 | — | 未获级 |
| `gpu-grouped` | 32 | 11/16 | 5 | 11 | 140,800 | 12,800 | 275 | — | 未获级 |
| `hybrid-regular` | 32 | 4/4 | 0 | 4 | 51,200 | 12,800 | 100 | 2 / 51,200 (3.91e-05) | 未获级 |
| `hybrid-grouped` | 32 | 4/4 | 0 | 4 | 51,200 | 12,800 | 100 | 1 / 51,200 (1.95e-05) | 未获级 |

| 配置 | 预设 | L1 未满足 | 未证实 | 依据 |
| --- | --- | --- | --- | --- |
| `gpu-regular` | `sat_edges_ridge` | 中止 | 恢复率、无效数据入训、显存趋势 | [E22](../../evidence/stone/workflow/strict.json) [E24](../../evidence/stone/workflow/launches.json) |
| `gpu-grouped` | `sat_edges_ridge_grouped` | 中止 | 恢复率、无效数据入训、显存趋势 | [E22](../../evidence/stone/workflow/strict.json) [E24](../../evidence/stone/workflow/launches.json) |
| `hybrid-regular` | `sat_edges_ridge` | 环境步数 | 无效数据入训、显存趋势 | [E23](../../evidence/stone/workflow/hybrid.json) |
| `hybrid-grouped` | `sat_edges_ridge_grouped` | 环境步数 | 无效数据入训、显存趋势 | [E23](../../evidence/stone/workflow/hybrid.json) |

**gpu-regular / gpu-grouped** · C10 / MuJoCo 4.1.0 / Newton 1.9.0 / MJWarp 4.1.0 / Warp 1.20.1 / RTX 5070 Ti Laptop　32 环境，四类重置，每场 25 次更新，采样长度 16。 完整场次记录了策略和价值网络更新。异常批次在更新前被拒绝。中止摘要保存了预设和种子，缺完整超参数和求解开关，整场数据审计和显存趋势待补。

**hybrid-regular / hybrid-grouped** · C10 / MuJoCo 4.1.0 / Newton 1.9.0 / MJWarp 4.1.0 / Warp 1.20.1 / RTX 5070 Ti Laptop　32 环境，四类重置，每场 25 次更新，采样长度 16。 按环境和动作记录 CPU 重新积分。缺逐步污染审计和显存趋势，计时有共卡样本。

| 工程目标 | 并行数 ≥ | 环境步 ≥ | 种子 ≥ | 恢复率 < | 随机化 |
| --- | --- | --- | --- | --- | --- |
| L1 | 32 | 100,000 | 3 | 1e-03 | 可选 |
| L2 | 128 | 10,000,000 | 5 | 1e-05 | 基础 |
| L3 | 1024 | 100,000,000 | 10 | 1e-06 | 完整 |

共同条件为无非预期中止、无无效转移入训、显存无持续增长、更新有效。等级只描述工程运行，另查独立策略表现与任务物理。

## 独立策略评估

**子任务** · CPU 4.1 脚本接近后的双腕撑开　沿用冻结策略，训练种子 1200–1263，留出 7200–7263，三组起点配对。 [E09](../../runners/stone/stone/reports/gusset41/opening/metrics.json)

| 组别 | 方法编号 | 成功/总数 | 有效未成功 | 无效 |
| --- | --- | --- | --- | --- |
| 策略 | `policy` | 59/64 | 0 | 5 |
| 基线 | `blind` | 40/64 | 4 | 20 |
| 基线 | `random` | 6/64 | 33 | 25 |

## 从真实要求到验收判据

| 编号 | 性质与负责人 | 要求或问题 | 检查方式 |
| --- | --- | --- | --- |
| `top` | 项目判据 · Ego | 只抽出顶托。 | 记录下层随动与误带。 [E05](../../evidence/stone/protocol-4.1.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| `order` | 视频观察 · Ego | 可读样本中长边先起。 | 按原时钟比较左右腕色带阈值与遮挡，记录不可读分母。 [E01](../../evidence/stone/image-priors.json) |
| `self_hold` | 项目判据 · Task/RL | 放首盒前空托脱手自持至少 160 ms。 | 查两腕分离和空托保持，禁止直接写角度。 [E05](../../evidence/stone/protocol-4.1.json) [E26](../../runners/stone/stone/audit.py) |
| `assist` | 待决 · Ego | 现场能否让首盒辅助开托？ | 请工艺与质检核对允许手法。若允许，分开验收两种任务定义。 [E05](../../evidence/stone/protocol-4.1.json) [E01](../../evidence/stone/image-priors.json) |
| `transfer` | 项目判据 · Task/RL | 六次可追溯的载荷交接。 | 逐盒检查夹持、提离、转运与承重，分开记录失触和二次支撑。 [E05](../../evidence/stone/protocol-4.1.json) [E06](../../evidence/stone/handoffs.json) |
| `finish` | 待决 · Ego | 撤手后的允许外倾和包装受损标准待定。 | 请质检复核项目倾角和保持时间。损伤当前不在模型范围。 [E05](../../evidence/stone/protocol-4.1.json) [E01](../../evidence/stone/image-priors.json) |

## 从物理响应追到参数和测量

| 响应与阶段 | 传力与模型 | 参数组与信号 | 可推翻假设的试验 |
| --- | --- | --- | --- |
| **抽托与搬运** `draw`<br>抽出顶托、悬提落桌<br>要求 `top` | 指垫夹住顶层，牵引克服层间摩擦，下层与桌面提供反力。 自由叠层与指垫接触，观察下层跟随。 | 叠层摩擦和预压、垫面摩擦和夹力<br>`draw_y` `gap_r` `pad_n` `wrist_fz` | 改变预压，检验起滑位移和带起下层的趋势。 [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E05](../../evidence/stone/protocol-4.1.json) |
| **折翼带动与回弹** `erect`<br>双腕撑开、压长边并卸载<br>要求 `order` `self_hold` `assist` | 两腕对推短端，斜折翼受拉，长边先起，卸载后空托自持。 被动折轴、斜折翼、弹性接缝与可弯长边。 | 主折痕刚度与损耗、角片形状与接缝刚度、长边弯曲与残余量<br>`fold_q` `fold_m` `lag` `bow` `pad_n` | 比较同一短端角度下的长边响应及撤手后保持。旧四板同步展开是反例。 [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E14](../../evidence/stone/workflow/drives500.json) |
| **夹持和逐盒交接** `carry`<br>首盒交接、连续装四盒<br>要求 `transfer` | 双垫摩擦承重，托底接管，桌面反力改变。 闭链夹爪、垫面摩擦、托底接触。 | 垫面摩擦和夹力、桌面摩擦与托盘质量<br>`gap_r` `pad_n` `wrist_fz` `deck_fz` | 同步检查双垫接触和托底承重。仅有落座记录不计成功。 [E05](../../evidence/stone/protocol-4.1.json) [E06](../../evidence/stone/handoffs.json) |
| **末盒拨缝、斜插与稳定** `insert`<br>拨缝、末盒斜插、整理撤手<br>要求 `transfer` `finish` | 夹爪与相邻纸盒传力，长边挠曲，盒侧受压，撤手后回闭。 上下两段侧压行程与柔顺侧壁。 | 盒厚、重量和侧压曲线、长边弯曲与残余量、撤手后漂移、桌面摩擦与托盘质量<br>`compression` `bow` `tilt` `deck_fz` | 变换入射角并取消整理，核对侧压、倾角、末态跨度和撤手漂移。 [E13](../../evidence/stone/workflow/controls.json) [E01](../../evidence/stone/image-priors.json) [E05](../../evidence/stone/protocol-4.1.json) |
| **丢失夹持后的三种结果** `loss`<br>首盒交接、连续装四盒、末盒斜插<br>要求 `transfer` `finish` | 失触后，腕部、盘沿和桌面的二次支撑决定倾覆、横搭或越沿。 自由刚体、接触史与桌沿边界。 | 垫面摩擦和夹力、失触与二次支撑<br>`pad_n` `tilt` `deck_fz` `edge_y` | 只改水平分量、提起方向或俯仰，检查原失效是否消失。数值超限单列。 [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) [E14](../../evidence/stone/workflow/drives500.json) |

[通道、单位和采样建议](signals.zh.csv) · [观测表](observations.csv)

## 先验与待辨识量

范围空缺表示缺可信上下界。判据、图像代理量和材料参数的含义不同。

| 标定组 / 参数 | 类型 | 含义 | 名义值与单位 | 范围与依据 | 混淆项 |
| --- | --- | --- | --- | --- | --- |
| `stack` / `tray_mu` | 假设 | 托盘表面摩擦输入，叠层共用 | 0.48 | — | 预压、层间法向力 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| `grip` / `pad_mu` | 假设 | 指垫表面摩擦输入 | 0.9 | — | 夹力、重量和垫面磨损 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) |
| `crease` / `crease_k` | 假设 | 折矩曲线的正尺度 k，短端关节的一次项为 −k，另有三次项 | 0.15 N·m/rad | — | 角部结构与参考角 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `crease` / `rail_ratio` | 假设 | 长边折矩、阻尼和干摩擦项相对短端的倍率 | 0.52 | — | 纸纹与角片传力 [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E01](../../evidence/stone/image-priors.json) |
| `crease` / `crease_drag` | 假设 | 短端等效转动阻尼 | 0.018 N·m·s/rad | — | 加载速度、接缝阻尼 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `crease` / `crease_loss` | 假设 | 短端折轴摩擦损失力矩 | 0.012 N·m | — | 速率相关耗散与迟滞 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `seam` / `seam_k` | 假设 | 弹性连接刚度，另有高拉伸约束 | 1800 N/m | — | 胶线、折翼尺寸与主折矩 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `seam` / `seam_c` | 假设 | 接缝阻尼 | 0.55 N·s/m | — | 折轴耗散 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `seam` / `board` | 假设 | 侧壁厚度，角片按其一半构造 | 0.003 m | — | 胶层厚度、堆叠预压 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `bow` / `rail_root` | 假设 | 长边上部各格分摊的等效根部转动刚度 | 1.65 N·m/rad | — | 侧壁边界、压痕、折角 [E27](../../runners/stone/stone/config.py) [E29](../../runners/stone/stone/paper.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| `bow` / `rail_bend` | 假设 | 侧壁转角二阶差分的弯曲系数 | 0.012 N·m²/rad | — | 离散尺度、透视与真实弯曲 [E27](../../runners/stone/stone/config.py) [E29](../../runners/stone/stone/paper.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| `slide` / `table_mu` | 假设 | 桌面几何的摩擦输入，接触对有效值另查 | 0.44 | — | 摩擦合成、托底质量与交接冲量 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E06](../../evidence/stone/handoffs.json) |
| `slide` / `base_mass` | 假设 | 仅托底质量，另有侧壁与角片 | 0.085 kg | — | 面密度与预压 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `fit` / `tray_x` | 假设 | 长向折轴间距 | 0.45 m | — | 折角和侧壁弯曲 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) |
| `fit` / `width` | 假设 | 候选单盒宽度 | 0.07874 m | — | 倾角与侧压 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) |
| `fit` / `mass` | 假设 | 候选盒质量 | 0.84 kg | — | 夹力与重心 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E06](../../evidence/stone/handoffs.json) |
| `fit` / `face_k` | 假设 | 盒上段侧压刚度 | 2200 N/m | — | 包装与内容物 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) |
| `fit` / `lower_k` | 假设 | 盒下段侧压刚度 | 1700 N/m | — | 内容物与行程限制 [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) |
| `dwell` / `dwell` | 判据 | 计分保持时长，早期另查 30 秒 | 0.8 s | — | 观察时长与蠕变 [E27](../../runners/stone/stone/config.py) [E04](../../evidence/stone/validation.json) [E05](../../evidence/stone/protocol-4.1.json) |
| `loss` / `loss_event` | 推断 | 失触、倾覆与越沿按事件判别 | — s, N | — | 遮挡与二次支撑 [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) |

## 参考动作与失败首因

| 轨迹 | 预期 | 涉及响应 | 触发及结果 | 复核和干预 |
| --- | --- | --- | --- | --- |
| `success` | 成功 | `draw` `erect` `carry` `insert` | 从折平初态逐盒装入，整理后撤手。 | 取消整理检验合格盒数是否减少。 [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) |
| `paced` | 成功 | `draw` `erect` `carry` `insert` | 同源时序参考，仍须六次承重交接。 | 用原时钟和相同物理判据复核，不能当作独立真机成功样本。 [E12](../../evidence/stone/workflow/cpu.json) [E14](../../evidence/stone/workflow/drives500.json) [E05](../../evidence/stone/protocol-4.1.json) |
| `tip` | 失败 | `carry` `loss` | 横向推入后失触，左侧二次支撑，盒体倾覆。 | 去掉水平分量，检查倾覆是否消失。 [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) |
| `bridge` | 失败 | `carry` `loss` | 浅夹未提离，桌面与盘沿共同承重。 | 同一初态改为直提。接缝超限单列无效。 [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) [E14](../../evidence/stone/workflow/drives500.json) [E15](../../evidence/stone/workflow/drives250.json) |
| `drop` | 失败 | `carry` `loss` | 转出时失夹，随后越过桌沿。未模拟触地结果。 | 保留夹距并取消俯转，检查是否仍脱手。 [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) |

## 各步依据与退回路径

<a id="step-01"></a>

### 01 Ego 与行业任务分析 · 部分达成

主责 Ego · 协作 Task/RL、标定 · 交给 Solver、Task/RL、标定

**放行条件**　能区分目的、工艺约束与个人习惯，关键分歧有责任人和证据。

**来源、时钟与可观测性**　仓库主片是仿真。实拍仅有匿名统计。另 97 段有 38 段双侧可读，38 段均长边先起。

**行业依据、专家意见与分歧**　先撑托、再交接和末盒斜插是示范路径。六盒排列以外的硬性工艺要求尚待现场复核。

**目标、等价路径与禁止行为**　先独立撑开顶托，再完成六盒交接和撤手自立。允许不同腕路径，禁止直接写入纸托或纸盒状态。

**缺口**　原片不可公开复提。缺现场工艺、允许的替代手法和失败频度的独立签核。

**下一步**　请操作与质检人员复核空托能否靠第一盒撑开、哪些整理动作可省、如何判断外倾。

输入步骤 Ego · 必要时退回 [01](#step-01) · 证据 [E01](../../evidence/stone/image-priors.json) [E05](../../evidence/stone/protocol-4.1.json) [E26](../../runners/stone/stone/audit.py) [E06](../../evidence/stone/handoffs.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml)

<a id="step-02"></a>

### 02 关键物理响应 · 限定范围达成

主责 Solver · 协作 Ego、标定、建模 · 交给 标定、建模、Task/RL

**放行条件**　每种关键响应均有施力、传力、独立读数和可推翻的假设。

**材料、本构与耦合边界**　已识别叠层摩擦、折痕储能与耗散、角片传力、长边柔顺、指垫夹持、盒侧压缩与二次支撑。未主张能预测湿度、破坏或长期蠕变。

输入步骤 [01](#step-01) · 必要时退回 [01](#step-01)、[02](#step-02) · 证据 [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E13](../../evidence/stone/workflow/controls.json) [E05](../../evidence/stone/protocol-4.1.json)

<a id="step-03"></a>

### 03 模型选择、时间预算与验证计划 · 部分达成

主责 Solver · 协作 标定、Task/RL、Rollout · 交给 标定、建模、Rollout

**放行条件**　模型、排除项、时间预算、拒绝条件与独立验证计划同时明确。

**备选模型、取舍和失效边界**　纸托在实物上按薄壳理解，仿真选被动折面。底板刚性，胶接不破坏。适合比较展开顺序和传力，不评价损伤。

NVIDIA GeForce RTX 5070 Ti Laptop GPU · `control_hz` 25 Hz · `dt_ms` 0.5 ms · `substeps` 80 substeps · `min_rtf` 0.8 RTF · `min_train_steps_per_s` — · `max_memory_mib` — · `deadline_ms` 40 ms · `min_on_time_pct` —

RTF 目标仅适用于原生碰撞六盒回放。40 ms 是控制周期，实时准时率另报。

**数值验证、实物确认、UQ 与动力学**　分别检查步长、守恒与边界，比较实拍角部时序和留出终态，扰动几何与摩擦观察判定翻转。

**缺口**　缺端到端训练吞吐、显存上限和允许漏期比例。实物力与定量外形验收尚未闭合。

**下一步**　在定版前约定训练预算和物理误差容限，为在线控制另定截止时刻通过率。

输入步骤 [01](#step-01)、[02](#step-02) · 必要时退回 [01](#step-01)、[02](#step-02)、[03](#step-03) · 证据 [E05](../../evidence/stone/protocol-4.1.json) [E19](../../evidence/stone/workflow/native.json) [E01](../../evidence/stone/image-priors.json) [E12](../../evidence/stone/workflow/cpu.json) [E21](../../evidence/stone/workflow/sat.json)

<a id="step-04"></a>

### 04 求解器能力与改造 · 部分达成

主责 Solver · 协作 标定、Rollout · 交给 建模、Task/RL、Rollout

**放行条件**　区分原生能力、模型扩展与性能优化，每种改动通过同条件回归。

**原生能力及缺失机理**　MuJoCo 4.1.0 经 Newton 1.9.0 和 MJWarp 4.1.0 执行。被动折翼由模型提供，接触方向、薄壁碰撞和退化接触另做检查。

**实现路径与性能对照**　原生碰撞路径固定 0.5 ms、关闭接触缩减，配对 RTF 0.454 → 0.815。固定接触的装配与求解对照另计 1.48×。

**越界检测、降级和回归**　临界精度扩展在两种调度中各将 729 个固定姿态的报警从 10 降为 0，9/9 次重启通过。CPU 重算单列为混合路径。

**缺口**　纯 GPU 训练中止仍存在。临界接触修正只通过局部复核，未形成整场训练结论。

**下一步**　锁定同一求解路径复查异常接触、原失败种子、局部冲量及全轨。

输入步骤 [02](#step-02)、[03](#step-03) · 必要时退回 [02](#step-02)、[03](#step-03)、[04](#step-04) · 证据 [E19](../../evidence/stone/workflow/native.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E18](../../evidence/stone/workflow/precision.json) [E22](../../evidence/stone/workflow/strict.json) [E14](../../evidence/stone/workflow/drives500.json)

<a id="step-05"></a>

### 05 参数与可辨识性 · 部分达成

主责 标定 · 协作 Solver、Ego · 交给 Solver、建模

**放行条件**　区分物性、几何、驱动和数值量，声明参数混淆、可行域与最小补测。

**可辨识量与混淆项**　六章记录列出 9 组标定问题和 12 个建议通道。视频约束相位、位移和倾角。仅看运动难以分开摩擦、夹力和质量。

**激励、读数与拒绝准则**　按单折痕往复、角部双侧加载、盒侧压缩和分载荷滑移设计试验。每组有拒绝条件。

**缺口**　尚缺逐参数可行范围、灵敏度与相关性。相似角度曲线可以对应不同折矩。

**下一步**　先分离角片几何与接缝刚度，再区分折痕储能、耗散和腕部加载。

输入步骤 [02](#step-02)、[03](#step-03)、[04](#step-04) · 必要时退回 [02](#step-02)、[03](#step-03)、[05](#step-05) · 证据 [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv) [E05](../../evidence/stone/protocol-4.1.json)

<a id="step-06"></a>

### 06 先验与不确定性 · 部分达成

主责 标定 · 协作 Ego、Solver、建模 · 交给 Solver、建模、Task/RL

**放行条件**　值、单位和来源可追溯，范围有依据，或已证明未知项不改变目标结论。

**联合变化与结论敏感性**　3.17.0 的 ±1% 与 ±8% 扰动合计 96 次，73 次机理相符、2 次有效但结果不同、21 次越界。扰动幅度仅用于压力测试。

**缺口**　关键物性的可信区间、批次变化和联合分布缺实测依据。

**下一步**　给每个主导参数标注来源、上下界和相关性。优先缩小会翻转失效结论的组合。

输入步骤 [05](#step-05) · 必要时退回 [02](#step-02)、[05](#step-05)、[06](#step-06) · 证据 [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E04](../../evidence/stone/validation.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E29](../../runners/stone/stone/paper.py)

<a id="step-07"></a>

### 07 物理原型 Template · 限定范围达成

主责 Solver · 协作 建模、标定、Task/RL · 交给 标定、建模、Task/RL

**放行条件**　关键机制能被激励、测量、独立复跑和反证，原型的必需参数均可配置。

**必要几何、配置与自由度**　自由顶托、四折轴、四角折翼、柔顺侧壁、双腕与可压盒已在可运行模型中联动。原型具有运行所需的有效参数，真实值仍待第 8 步。

**单机制试验、负对照与输出**　左腕长边蓝带降到基线 20% 时，短边余量为实拍 75%、旧模型 0%、斜折版 78.3%。时差为 0.90、0、1.76 s。早期光学对照的动作窗不同，不能单独归因。4.1 CPU 同初态动作对照 12/12。

输入步骤 [03](#step-03)、[04](#step-04)、[05](#step-05)、[06](#step-06) · 必要时退回 [02](#step-02)、[03](#step-03)、[04](#step-04)、[05](#step-05)、[06](#step-06) · 证据 [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E25](../../runners/stone/stone/scenes/gusset/models.json) [E05](../../evidence/stone/protocol-4.1.json) [E13](../../evidence/stone/workflow/controls.json) [E12](../../evidence/stone/workflow/cpu.json) [E01](../../evidence/stone/image-priors.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E29](../../runners/stone/stone/paper.py)

<a id="step-08"></a>

### 08 后验与实验辨识 · 缺关键证据

主责 标定 · 协作 Ego、Solver · 交给 Solver、建模、Task/RL

**放行条件**　同一组参数解释拟合及独立留出响应。豁免需证明先验不确定性不影响用途。

**样件、仪器、激励和划分**　拟测空托慢速与多速往复，按样件和速度划分拟合与留出。称盒、测盒厚和指垫滑移另做。

**拟合结果、区间与留出残差**　视频用于约束时序。未形成力学后验。

**补测或豁免的依据**　时差和末态仍有偏差，不能豁免。记录为空的观测表只定义采集格式。

**缺口**　可核验台架样本 0。无同步测力、独立拟合与留出残差或后验范围。

**下一步**　先拆托核刀模与胶线，再同步测开合折矩、双侧角度和卸载残余，留出另一只托和不同速度。

输入步骤 [05](#step-05)、[06](#step-06)、[07](#step-07) · 必要时退回 [02](#step-02)、[03](#step-03)、[05](#step-05)、[06](#step-06)、[07](#step-07) · 证据 [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv)

<a id="step-09"></a>

### 09 资产与场景精建 · 部分达成

主责 建模 · 协作 Ego、Solver、标定 · 交给 Solver、Task/RL

**放行条件**　渲染、碰撞和惯量几何分别有依据，换资产后关键响应和负对照仍达标。

**图纸、坐标、尺寸与材料**　有候选 2F-85 网格和 11 层折托。名义总厚 6 × 78.74 = 472.44 mm，直立内宽按 450 − 3 ≈ 447 mm 估算，相差 25.44 mm。尺寸均为假设。实测需分开记录盒侧压缩、倾斜与盘壁挠曲。

**代理几何和替换前后响应**　渲染外观、碰撞接缝与力学折轴可分别检查。缺实测资产替换前后的等效性试验。

**缺口**　刀模、胶线、装载与实机相机误差未核实。末态仿真盒顶与盘沿跨度比 1.025，低于 12 段留出影像的 1.119–1.276。

**下一步**　先量单盒厚度与直立内宽，复核相机与尺度。再替换实测刀模、惯量和侧壁，复测跨度、相位与插入力。

输入步骤 [01](#step-01)、[07](#step-07)、[08](#step-08) · 必要时退回 [02](#step-02)、[03](#step-03)、[07](#step-07)、[08](#step-08)、[09](#step-09) · 证据 [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py)

<a id="step-10"></a>

### 10 机器人与任务实例 · 部分达成

主责 Task/RL · 协作 Ego、建模、Solver · 交给 Rollout、标定

**放行条件**　本体能够执行允许的操作。成功、真实失败、超时和数值异常可独立判别。

**本体、可达性、驱动和传感**　双腕各 6 自由度和 1 个夹距。候选夹爪 2F-85，臂部用代理几何。

**独立判据、工况分布及防作弊**　25 Hz。对向受力至少 40 ms，空托脱手保持至少 160 ms。逐盒双垫承重、提离与转运，交接须托底分担至少 30% 重量并重叠至少 8 ms。末态六盒倾角小于 4°，撤手后连续 20 步满足全部判据。

**缺口**　代理本体可执行仿真任务，尚缺实际夹爪型号、整臂运动、驱动限制及现场工艺容差。

**下一步**　由任务团队会同 Ego 复核本体对应关系和工艺判据，验证整臂可达性与碰撞。

输入步骤 [01](#step-01)、[03](#step-03)、[09](#step-09) · 必要时退回 [01](#step-01)、[03](#step-03)、[09](#step-09)、[10](#step-10) · 证据 [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E25](../../runners/stone/stone/scenes/gusset/models.json) [E26](../../runners/stone/stone/audit.py) [E05](../../evidence/stone/protocol-4.1.json) [E06](../../evidence/stone/handoffs.json)

<a id="step-11"></a>

### 11 参考轨迹与失败对照 · 限定范围达成

主责 Task/RL · 协作 Ego、Solver · 交给 Rollout、标定

**放行条件**　从规定初态仅施加允许动作，完整复现成功及指定失败。单变量干预能检验原因。

**参考、对齐与完整复跑**　仅对 CPU 4.1 参考任务判达成。两条同源成功参考、三条失败，从初态在 0.5、0.25、0.125 ms 下共通过 15/15。成功参考各 3,977 步。

**失败触发、反事实与无效轨迹**　GPU 0.5 ms 常规 4/5、分组 5/5，0.25 ms 各 5/5。常规横搭后板内接缝 2.553 mm 超 2.5 mm。80 对干预通过 74 对。横搭的 20 对中常规 2 对、分组 4 对超限，均不计真实失败。

输入步骤 [07](#step-07)、[09](#step-09)、[10](#step-10) · 必要时退回 [01](#step-01)、[02](#step-02)、[07](#step-07)、[08](#step-08)、[09](#step-09)、[10](#step-10) · 证据 [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E14](../../evidence/stone/workflow/drives500.json) [E15](../../evidence/stone/workflow/drives250.json) [E16](../../evidence/stone/workflow/pairs.json) [E05](../../evidence/stone/protocol-4.1.json)

<a id="step-12"></a>

### 12 RL 环境封装 · 限定范围达成

主责 Task/RL · 协作 Solver、Rollout · 交给 Rollout

**放行条件**　接口、奖励、重置、故障隔离与特权信息边界经测试，目标等级有对应测试方案。

**观测、动作与奖励**　仅对封装与接口检查判达成。Gymnasium 和 GPU 张量路径，54 维本体量、14 维动作。全态用于审计，奖励按进度与独立终态判据计算。

**重置、故障隔离与训练路径**　CPU 核验 23 个起点。GPU 两种调度各测 24 个混合环境的 2,520 个转移。同一步重置保留末观测。严格训练遇错拒绝，另测混合重算。

输入步骤 [03](#step-03)、[10](#step-10)、[11](#step-11) · 必要时退回 [03](#step-03)、[10](#step-10)、[11](#step-11)、[12](#step-12) · 证据 [E10](../../runners/stone/stone/gpu/tensor.py) [E07](../../runners/stone/stone/paper_gym.py) [E08](../../runners/stone/stone/reports/gusset41/verified.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json)

<a id="step-13"></a>

### 13 Rollout 与策略验收 · 实测未过

主责 Rollout · 协作 Task/RL、Solver、标定 · 交给 Task/RL、Solver、建模

**放行条件**　同一交付配置满足声明等级。四项 RL 结论按任务范围独立报告。

**可训练性**　32 次纯 GPU 更新试验有 23 场完整，共 575 次更新、294,400 个环境步。仅统计完整场次。

**稳定性**　9 场因接触坐标系错误 0x400000 中止。混合训练 8/8，3 个环境控制窗由 CPU 重算。两种调度各 51,200 步。

**可扩展性**　已测 64 环境动作回放与 32 环境训练。单环境分离轴版及 64 环境调度版有各自基线。缺 L2/L3 训练规模证据。

**可学习性**　4.1 冻结开盘策略在配对留出起点成功 59/64，固定动作 40/64、随机 6/64。整盘仅有参考驱动。

**缺口**　目标分组纯 GPU 路径 16 场中止 5 场。缺同一配置的显存稳态趋势与训练数据无污染审计，未证明六盒全任务可学习性。

**下一步**　冻结配置，重测原失败种子并加新种子。保留全分母。另以未见布局和材料从复位评估整盘策略。

输入步骤 [10](#step-10)、[11](#step-11)、[12](#step-12) · 必要时退回 [03](#step-03)、[04](#step-04)、[08](#step-08)、[09](#step-09)、[10](#step-10)、[11](#step-11)、[12](#step-12) · 证据 [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json) [E24](../../evidence/stone/workflow/launches.json) [E09](../../runners/stone/stone/reports/gusset41/opening/metrics.json) [E20](../../evidence/stone/workflow/throughput.json)

<a id="step-14"></a>

### 14 场景优化与烘焙 · 部分达成

主责 Solver · 协作 建模、Task/RL、Rollout · 交给 Rollout、Task/RL

**放行条件**　冻结优化前后配置，在同一预算下复测物理、失败分布、策略和性能。达标可有据跳过。

**瓶颈、优化项和计时**　64 环境碰撞调度对照 199.96 → 411.89 环境步/秒。单环境分离轴对照 18.83 → 25.90 步/秒。末盒用时 46.90 s，预算 27.44 s。

**烘焙边界和失效条件**　装配对照含静态预计算。几何、拓扑、材料、接触规则或引擎变化需复查对应缓存和约束。禁止烘焙物体轨迹或目标接触。

**同条件回归与发布范围**　整盘测速、训练和固定姿态精度试验是独立对照，倍率不叠乘。局部修正尚未成为统一交付版本。

**缺口**　缺同一烘焙版本的性能、全轨、干预与训练共同验收。单环境定时 25 Hz 准时率仅 50.04% 与 51.14%。

**下一步**　先定位横搭超限和训练接触异常，再对冻结资产做成对回归。若应用有实时要求，单独复测末盒延迟。

输入步骤 [03](#step-03)、[09](#step-09)、[13](#step-13) · 必要时退回 [03](#step-03)、[04](#step-04)、[07](#step-07)、[09](#step-09)、[10](#step-10)、[11](#step-11)、[12](#step-12)、[13](#step-13) · 证据 [E20](../../evidence/stone/workflow/throughput.json) [E21](../../evidence/stone/workflow/sat.json) [E19](../../evidence/stone/workflow/native.json) [E22](../../evidence/stone/workflow/strict.json) [E16](../../evidence/stone/workflow/pairs.json)

## 证据索引

完整文件哈希和双语案例版本见验收记录。实验摘要只支持表内范围，复跑所需的原始输入和权重以各协议的可用性为准。

| 编号 | 来源 | 类别 | SHA-256 前 12 位 |
| --- | --- | --- | --- |
| E01 | [匿名视频统计与遮挡](../../evidence/stone/image-priors.json) | `optical_summary` | `f66345ef1512` |
| E02 | [候选夹爪网格来源](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) | `asset` | `f17f26ddf9b1` |
| E03 | [归档场景与折痕几何](../../runners/stone/stone/scenes/gusset/full.xml) | `asset` | `c848a94d41e3` |
| E04 | [早期步长、保持和参数扰动](../../evidence/stone/validation.json) | `simulation_result` | `331a1ef56b0d` |
| E05 | [仓库 4.1 驱动与计分协议](../../evidence/stone/protocol-4.1.json) | `protocol` | `d33e054e7f05` |
| E06 | [逐盒交接证据](../../evidence/stone/handoffs.json) | `simulation_result` | `42ea0e1bf962` |
| E07 | [动作回放与终止语义](../../runners/stone/stone/paper_gym.py) | `code` | `baae84d467d0` |
| E08 | [4.1 阶段起点复核](../../runners/stone/stone/reports/gusset41/verified.json) | `simulation_result` | `0de8c12999d7` |
| E09 | [4.1 冻结开盘策略留出集](../../runners/stone/stone/reports/gusset41/opening/metrics.json) | `rl_result` | `3fb2f522ff82` |
| E10 | [仓库 GPU 张量接口](../../runners/stone/stone/gpu/tensor.py) | `code` | `d68444ef0d94` |
| E11 | [空白观测模板，非样本](../../cases/C10/observations.csv) | `protocol` | `af9f216344ef` |
| E12 | [CPU 三步长五轨](../../evidence/stone/workflow/cpu.json) | `simulation_result` | `395eec1a7e00` |
| E13 | [CPU 配对干预](../../evidence/stone/workflow/controls.json) | `simulation_result` | `4b1639b1e699` |
| E14 | [交叉棱边版 0.5 ms](../../evidence/stone/workflow/drives500.json) | `simulation_result` | `90347554a897` |
| E15 | [交叉棱边版 0.25 ms](../../evidence/stone/workflow/drives250.json) | `simulation_result` | `b271517a47d5` |
| E16 | [GPU 80 对动作干预](../../evidence/stone/workflow/pairs.json) | `simulation_result` | `36e8193c6a1c` |
| E17 | [求解、混合重置与重复性](../../evidence/stone/workflow/diagnostics.json) | `simulation_result` | `f05145243b8f` |
| E18 | [临界接触局部复核](../../evidence/stone/workflow/precision.json) | `simulation_result` | `da02e2abe21e` |
| E19 | [原生碰撞配对测速](../../evidence/stone/workflow/native.json) | `benchmark` | `17044a3e79fa` |
| E20 | [固定碰撞的求解与调度对照](../../evidence/stone/workflow/throughput.json) | `benchmark` | `aa73c1cc6513` |
| E21 | [单环境分离轴与 25 Hz 截止时刻](../../evidence/stone/workflow/sat.json) | `benchmark` | `19b1d546517f` |
| E22 | [32 次纯 GPU 训练含中止](../../evidence/stone/workflow/strict.json) | `rl_result` | `4ec4d12c891b` |
| E23 | [8 次混合恢复训练](../../evidence/stone/workflow/hybrid.json) | `rl_result` | `ed8fd6da2381` |
| E24 | [逐场训练参数与原始摘要哈希](../../evidence/stone/workflow/launches.json) | `rl_result` | `a4248bd6050b` |
| E25 | [模型指纹与驱动边界](../../runners/stone/stone/scenes/gusset/models.json) | `asset` | `e5d6d257fac7` |
| E26 | [接触和承重计分逻辑](../../runners/stone/stone/audit.py) | `code` | `0621c1b6fc78` |
| E27 | [任务参数与场景预设](../../runners/stone/stone/config.py) | `code` | `604d920404bb` |
| E28 | [被动折轴和角片连接的生成规则](../../runners/stone/stone/gusset.py) | `code` | `c968a104a100` |
| E29 | [侧壁离散与弯曲能量](../../runners/stone/stone/paper.py) | `code` | `830560b89d6b` |
