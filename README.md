# Real2Sim Solver

[![Real2Sim Solver](assets/cover.png)](https://samdianj.github.io/real2sim-solver/)

**[进入交互主页](https://samdianj.github.io/real2sim-solver/)**　[流程图](https://samdianj.github.io/real2sim-solver/#workflow) · [Schema](https://samdianj.github.io/real2sim-solver/#schema) · [折角对照](https://samdianj.github.io/real2sim-solver/#comparison) · [视频与反例](https://samdianj.github.io/real2sim-solver/#trajectories) · [Stone 团队评审](https://samdianj.github.io/real2sim-solver/cases/C10/REVIEW.zh.html)

从第一视角示范中找出影响成败的物理响应，为每条建模假设安排可推翻它的试验，再用同一配置评估训练。这里收录 14 步工作流、双语 Schema、校验工具和 Stone 双腕装盒案例。

[工作流说明](docs/WORKFLOW.zh.md) · [English guide](docs/WORKFLOW.en.md) · [提交规范](CONTRIBUTING.zh.md) · [Stone 验收报告](cases/C10/ACCEPTANCE.zh.md) · [Assessment](cases/C10/ACCEPTANCE.en.md)

## 先决定要验证什么

[![从真机示范到训练环境的十四步流程图](assets/workflow.svg)](https://samdianj.github.io/real2sim-solver/#workflow)

| 决策 | 关键问题 | 归档 |
| --- | --- | --- |
| 01–03 识别任务 | 操作者为什么这样做？哪些动作可以替代？哪些响应必须保留？ | [六章定义](schema/case.zh.schema.json) · [Stone 记录](cases/C10/case.zh.json) |
| 04–11 构建仿真 | 怎样传力？哪些参数能辨识？模型能否解释成功、失败与反事实？ | [14 步交接](schema/workflow.schema.json) · [实例](cases/C10/workflow.json) · [技术报告](cases/C10/REPORT.zh.md) |
| 12–14 评估训练 | 故障能否隔离？策略能否在留出条件下工作？加速后原结论是否成立？ | [训练与复现](runners/stone/README.zh.md) · [配置与证据边界](evidence/stone/workflow/README.md) |

## Stone · C10

[![双腕参考控制器装入末盒的仿真画面](evidence/video/C10.jpg)](evidence/video/C10.mp4)

折平纸托如何撑开，撤手后能否保持，最后一盒为什么可能横搭？从[折角对照](evidence/stone/corner.mp4)和三种失败入手，分别检查[倾倒](evidence/stone/tip.mp4)、[横搭](evidence/stone/bridge.mp4)、[跌落](evidence/stone/drop.mp4)的首因。公开材料只含仿真影像与汇总的实拍约束。

**截至 2026-12-20**，4.1 CPU 五组参考动作在三档步长下完成 15 次检查，折托子任务的冻结策略通过 59/64 次留出测试。六盒参考由控制器完成，整盘自主策略未评估。折痕与接缝缺实物标定。补充实验中的分组纯 GPU 配置在 16 次启动中中止 5 次，未通过项目 L1。

归档影片使用 MuJoCo 3.17.0。[4.1 运行包](runners/stone/GPU.zh.md)默认 `sat_bidir`。后续 `sat_edges_ridge_grouped` 等结果可从[摘要](evidence/stone/workflow/README.md)复核计数，该实验分支及其权重未随包发布。

## 在本地检查

文档工具使用 Python 3.11+，无需 GPU。仿真依赖另见[运行说明](runners/stone/README.md)。仓库含校验所需的二进制轨迹。

```sh
python -m pip install -r requirements.txt
python tools/check.py
python -m unittest discover -s tests
```

运行 `python tools/build_site.py` 生成主页与流程图，使用 `python -m http.server 8000` 本地预览。修改案例后先运行 `python tools/build.py` 与 `python tools/workflow.py render C10`。新增案例参考[中英文提交规范](CONTRIBUTING.zh.md)。流程工具从同一份记录生成双语验收报告与按团队筛选的离线评审页。

本案例沿用 [real2sim](https://github.com/SamdianJ/real2sim) 的六章案例结构，保留原始协议与文件校验值。夹爪资产见[来源清单](runners/stone/stone/assets/robotiq_2f85/provenance.json)及[原许可](runners/stone/stone/assets/robotiq_2f85/LICENSE)。
