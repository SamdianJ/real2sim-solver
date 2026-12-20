# Stone C10　评审证据与版本边界 / Evidence and version scope

[验收报告](../../../cases/C10/ACCEPTANCE.zh.md) · [Scene review](../../../cases/C10/ACCEPTANCE.en.md) · [证据索引与完整哈希 / Ledger and digests](../../../cases/C10/workflow.json)

下表前 12 份文件是 2026-12-20 本地实测快照 `stone-gpu-results-20261220/evidence` 内的原样摘要。最后一份从同轮单场结果中摘出配置和错误。它们补充仓库[原协议](../protocol-4.1.json)，适用于各自指定的实现。此目录不发布原始现场录像、训练权重、每步二进制轨迹或整个实验分支。报告可据摘要复核计数，无法仅凭这些文件重跑所有实验。

The first 12 rows are byte-identical copies of summaries from the local 2026-12-20 snapshot. The last is an extract from individual launch logs. They supplement the [catalog protocol](../protocol-4.1.json) and describe their respective builds. This excerpt supports count verification. Full recordings, binary traces, weights and the complete experimental branch are outside its scope.

| 本案文件 / File | 快照内相对来源 / Snapshot source | 适用范围 / Scope |
| --- | --- | --- |
| [cpu.json](cpu.json) | `full59.json` | CPU 五轨、三档步长 / 5 drives × 3 resolutions |
| [controls.json](controls.json) | `mechanisms59.json` | CPU 局部分支对照 / 12 paired interventions |
| [drives500.json](drives500.json) | `ridge500/study.json` | GPU 0.5 ms |
| [drives250.json](drives250.json) | `ridge250/study.json` | GPU 0.25 ms 步长复核 / refinement |
| [pairs.json](pairs.json) | `ridge_pairs/study.json` | GPU 干预 / 80 pairs including invalid trials |
| [diagnostics.json](diagnostics.json) | `ridge_checks/study.json` | 求解及重置 / solve and reset checks |
| [precision.json](precision.json) | `precision79a/study.json` | 局部改进 / frozen poses and short restarts |
| [native.json](native.json) | `search8/decision/report.json` | 原生接触 / native-contact crossover |
| [throughput.json](throughput.json) | `ridge_speed/study.json` | 求解与调度 / solve and scheduling |
| [sat.json](sat.json) | `axis_ridge/study.json` | 分离轴并行 / single-world SAT and deadlines |
| [strict.json](strict.json) | `ridge_learning/study.json` | 纯 GPU 训练 / 32 launches, including 9 stops |
| [hybrid.json](hybrid.json) | `ridge_mixed/study.json` | CPU 重算 / 8 launches with recovery enabled |
| [launches.json](launches.json) | `ridge_learning/<id>/{result,rejected}.json` | 单场摘录 / launch dimensions and source hashes |

- [模型清单](../../../runners/stone/stone/scenes/gusset/models.json)的 XML 哈希与模型指纹是两个量。0.5 ms CPU 模型和混合训练记录对应 `full.fingerprint`，缩小步长后有独立指纹。纯 GPU 中止日志保留了预设、初态、种子、规模和报错，但没有完整超参数，`settings_ref` 留空。每场摘要的哈希对应 `strict.files`。中止不计入完整步数，始终计入启动次数。
- 3.17.0 的扰动、早期光学对照、4.1.0 CPU 验证、GPU 不同调度、局部精度修正和混合恢复都有独立适用范围。多档步长和同源动作不会增加独立真机样本。不同实验的速度倍率不叠乘。
- The [model ledger](../../../runners/stone/stone/scenes/gusset/models.json) distinguishes XML hashes from model fingerprints. The 0.5 ms CPU and hybrid records use the full fingerprint. Refined steps have separate fingerprints. Aborted GPU logs retain preset, starts, seed, dimensions and errors. Their full settings are missing, so `settings_ref` is null. Source hashes match `strict.files`. Stops remain in the denominator.
- Keep 3.17.0 perturbations, optical comparisons, 4.1.0 CPU checks, different GPU schedules, local precision fixes and hybrid recovery separate. Replaying related motions at several resolutions cannot add real samples. Speedups across experiments do not compose.

[核查代码 / Source checks](../../../tests/test_workflow.py)　`python -m unittest discover -s tests -p test_workflow.py`
