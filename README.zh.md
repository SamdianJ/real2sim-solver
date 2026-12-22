# Real2Sim Solver · 物理机理对齐评估

**当交互方式改变，仿真还能否正确预测物理响应与任务成败？**

[English](README.md) · [交互工作流](https://samdianj.github.io/real2sim-solver/#workflow) · [案例库](https://samdianj.github.io/real2sim-solver/#gallery) · [提交证据](https://samdianj.github.io/real2sim-solver/evaluate.html) · [中文贡献指南](CONTRIBUTING.zh.md)

同一视角下的图像相似只能说明外观接近。重建轨迹后可以比较事件顺序和时差。检验物理机理还需要控制初态和其他条件，干预一个输入，再观察力、形变、回弹或成败边界能否按预测变化。

## 14 步，56 项核查

| 阶段 | 步骤 | 分母 |
| --- | --- | ---: |
| 任务理解 | 01 场景专家知识、02 物理辨识、03 物理建模 | 12 |
| 物理与仿真 | 04 求解器能力、05 参数可辨识性、06 先验与不确定性、07 物理原型、08 实验辨识、09 场景与资产、10 任务构建、11 参考轨迹 | 32 |
| 训练准备 | 12 RL 环境封装、13 Rollout 测试、14 场景优化 | 12 |

[评分细则](schema/rubric.json)为每步定义四项证据要求。只提交证据，不填判定。仅 **01.3 专家复核**需要专家签核，其他 55 项根据协议、设计记录、资产、代码或实验结果自动判定。每项经程序验证通过得 25%。实测失败计零分，仍计入证据覆盖率。未提交、识别失败、没有判据或结论不充分的项目统一显示“无”，计零分且不计覆盖。分母固定为 56，未做 RL 的任务保留训练缺口。分别报告阶段达标率，不做总排名。

任务可行性、物理与动力学、防作弊、标定、成功与失败机理、RL 准备度分别验收。实物确认、项目定义的 L1–L3 训练等级和整任务策略成功也分别展示。详见[工作流说明](docs/WORKFLOW.zh.md)和[流程图](assets/workflow.svg)。

## 两轮评分

**自评**在提交时由程序从证据计算。**AI 评审**由 Codex 每周重新审查 Gallery 全部案例，维护者通过 PR 决定是否发布。阶段、步骤、逐项结果和证据覆盖率并排展示，两轮地位相同。尚未评审或证据版本变化时，AI 栏显示待评。AI 评审不能替代 01.3 专家签核，也不改变实物确认和 RL 等级。

两轮共用 56 项标准。以双杯转移为例，关闭碰撞后杯子无法抬起，说明接触很重要。要进一步区分摩擦提起和杯沿承托，还需明确能区分两种解释的信号和测试方法。详见[评审流程](CONTRIBUTING.zh.md#每周-ai-评审)和[评审格式](schema/review.schema.json)。

## Gallery 视频

先看 [Stone 的 24 秒对比视频](evidence/video/packing.mp4)，左侧实拍、右侧仿真。可直接跳到撑开纸托（0 秒）、放入首盒（6 秒）和放入末盒（14 秒）。切换到 **Key mechanism** 查看[两种仿真折角模型的差异](evidence/stone/corner.mp4)，展开 **Scores and evidence** 查看 14 步评分。

两类案例都必须提交 `comparison_video`，可另附 `mechanism_video`。视频用于展示，上传本身不计分，也不改变证据覆盖率。详见[视频提交说明](CONTRIBUTING.zh.md#gallery-视频)。

## 如何接入

- 公开材料初评可从[空白模板](schema/evidence-template.json)或[示例](schema/evidence-example.json)开始，按[评估 Schema](schema/evaluation.schema.json)提交结构化观测、原始材料定位和判据来源。在浏览器批量追加 JSON 文件、预览、导出，再通过 PR 提交。维护者复核后收录。
- 完整工程评估继续使用相同 ID 和案例地址，增加双语[六章案例](schema/case.zh.schema.json)、[工作流记录](schema/workflow.schema.json)和带哈希的原始证据。步骤评分和独立验收分开计算。

## 首例 Stone · C10

[证据与达标率](https://samdianj.github.io/real2sim-solver/case-C10.html) · [影片与折角对照](https://samdianj.github.io/real2sim-solver/case-C10.html#comparison) · [中文技术报告](cases/C10/REPORT.zh.md) · [验收报告](cases/C10/ACCEPTANCE.zh.md) · [训练复现](runners/stone/README.zh.md)

按 v2.1 的第一轮提交记录计算，任务理解 9/12、物理与仿真 20/32、训练准备 9/12。证据覆盖 41/56（73.2%），其中 38 项通过、3 项实测失败，另有 15 项为“无”。第 01 步的任务边界、工艺记录和验收判据都有工程依据，独立专家复核仍缺签核。

三项实测失败分别为 GPU 干预中 6/80 无效、留出光学宽度比 1.025 低于 1.119–1.276、训练异常中止。双腕撑托和六盒装填的 CPU 参考轨迹通过 15/15 项检查，局部干预通过 12/12 项检查。可核验的实物台架样本为零，力学标定仍待完成。分组纯 GPU 配置 16 次启动中止 5 次，未通过 L1。冻结策略的 59/64 仅覆盖脚本接近后的撑托子任务，整盘自主策略尚未评估。各版本的证据边界见[归档说明](evidence/stone/workflow/README.md)。

本地安装与校验命令见[英文主页](README.md)。网页、评分和归档检查使用 Python 3.11 以上版本，无需 GPU。
