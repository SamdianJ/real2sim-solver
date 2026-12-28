# real2sim-solver 案例提交规范

[English](CONTRIBUTING.md) · [中文主页](README.zh.md) · [C10 完整样例](cases/C10/REPORT.zh.md) · [通用 Schema](schema/case.zh.schema.json)

## 提交公开证据

1. 下载[空白证据包](schema/evidence-template.json)或[模拟示例](schema/evidence-example.json)。案例信息只填一次。稳定 ID 由大写字母、数字和连字符组成，字母开头、数字结尾。记录受评版本、范围、项目地址、评估人和日期。作者自评选 `self`，外部评估选 `third_party`。
2. 在[证据提交页](https://samdianj.github.io/real2sim-solver/evaluate.html)导入证据包。可批量追加 JSON 文件，每个文件放一条或一组证据。也可离线准备整个 `evidence` 数组，没有证据时可留空。浏览器只保留一份本地草稿，替换前请先导出。
3. 查看自动判定和识别提示。导出 `<ID>.json`，放入 `evaluations/` 后提 PR。维护者核对原始材料、配置和判据再发布。评分离线读取提交的 JSON，预览和已发布的播放器会加载视频地址。

### 每周 AI 评审

提交证据后自动完成第一轮。`attribution` 只表示材料提交者的身份，外部提交也不会自动获得第二轮评分。Stone 保留原有的外部整理记录。作者无需填写问卷，提交包不接受评审结果或百分比。

本机 Codex 每周对 Gallery 全量评审，包括未更新的案例。其他维护者也可手动运行。以下以首轮日期为例，请按实际评审日期生成新草稿。

```sh
python tools/review.py --prepare work/review --date 2026-12-22
# 完成全部评审，将带日期的文件复制到 reviews/<ID>/
python tools/review.py --check --date 2026-12-22
python tools/build_site.py
python tools/check.py
python -m unittest discover -s tests
python tests/browser_checks.py
```

1. 基于最新 main，使用 `python tools/evaluation.py evaluations/<ID>.json` 查看 56 项自评结果。逐项对照[细则](schema/rubric.json)、原始协议、试验台账和往期记录，能复算的指标需复算。第 02 步尤其要查作者遗漏的机理与竞争性解释，说明怎样改变单个条件、观察什么信号可以区分它们。分清试验设计、仿真结果和实物验证。
2. 每个案例填写一份[复核记录](schema/review.schema.json)，写明 14 步的复核意见。逐项检查后，同意原判填 `"confirm"`，也可确认缺证。改判需引用已登记的证据 ID、精确定位和理由。未附测量的改判记为“无”。补计通过或判实测失败时，需按原规则提供 `measurement`，由程序核查证据类型、阈值和测量值。缺少测试不能记为实测失败。见 [C16 实例](reviews/C16/2026-12-22.json)。
3. 将当期记录加入 `reviews/<ID>/YYYY-MM-DD.json`，保留历史和原始自评。检查期间材料有变动需按最新证据重新复核。构建网站并通过上面的校验，再用 `gh pr create` 提交当周 PR。维护者核对证据原文、单位、阈值和对照条件后决定是否合并。AI 不能签核 01.3 或代替归档的训练记录，各项技术验收保持独立。

[Gallery 数据](gallery.json)中 `scores` 保留提交时的自评分，`ai_review.scores` 记录 AI 复核分，两者平级。最近一次评审需匹配案例版本、评分规则，以及规范化提交、细则和自评逐项结果的 SHA-256。未评或失配时 `ai_review` 为空，历史文件可由 `review_history` 追溯。摘要只能绑定记录，外部链接的内容和评审身份仍需维护者核对。

### Gallery 视频

提交 Schema 更新至 v2.2，评分规则保留 v2.1.0。公开初评和完整工程评估都需要对比视频。旧草稿提交前也需补齐该项。完整字段可参考 [Stone 清单](evaluations/C10.json)。

| JSON 字段 | 内容 |
| --- | --- |
| `comparison_video` **必填** | 同一动作的实拍与仿真合成一支对比视频，标清两侧来源，展示交互过程，注明剪辑、时间偏移或变速。 |
| `mechanism_video` 选填 | 单独讲解关键物理机理，建议用受控干预展示响应变化。两侧均为仿真或有其他变量变化时需明确说明。 |
| `comparison_caption`、`mechanism_caption` 选填 | 简述应观察的现象。机理说明文字需要配套的机理视频。 |
| `comparison_chapters` 选填 | 片段列表，每项形如 `{"start_s": 6, "label": "放入首盒"}`。按剪辑后的视频时间填写递增的非负整数秒。 |

可填公开的 HTTPS 视频直链，路径以 `.mp4` 或 `.webm` 结尾，可带查询参数。也可填写仓库路径，如 `evidence/video/packing.mp4`，并将视频文件随 PR 一并提交，文件名请避免空格。导出的 JSON 只保存引用。点击预览会请求对应地址，新加入的本地文件可在本地构建后预览。使用示例时，请替换占位链接。

构建会检查仓库内文件的路径和基本容器标识。维护者合并前核对发布权限、播放效果、片段起点、画面标注和案例对应关系。外链应能长期免登录访问。视频本身不计分，也不能直接得出实物验证结论。

可选取对比视频中的一帧，保存为 `assets/gallery/<ID>.webp`。构建时会将它用作首页案例预览和对比视频封面。没有预览图时，仍可按编号和任务名称选择案例。

### 单份证据格式

每条记录包含证据类型 `kind`、与案例一致的 `version`、配置 `configuration`、原始证据 HTTPS 地址 `url`、页码或文件位置 `locator` 及验收协议 HTTPS 地址 `protocol`。`measurements` 可同时提供多项指标。[细则](schema/rubric.json)定义每个指标接受的证据类型及规则，[提交 Schema](schema/evaluation.schema.json)定义字段。

仅 **01.3 专家复核**接受 `expert_review`，需引用签核原件。签核无法替代其他 55 项的工程证据。每个指标接受的材料类型见细则中的 `kinds`。[示例文件](schema/evidence-example.json)用一份 `protocol` 记录核对初态、目标、终态、允许的替代动作，01.1 通过，01.3 仍为“无”。总数和逐条检查依据都需能在原始材料中定位。

| 判定规则 | 提交内容 |
| --- | --- |
| 审计 audit | 提供协议规定的总数 `planned`、实际检查数 `tested` 和违规数 `violations`。已查出违规计实测失败，部分抽查且未发现违规仍列为无。`expert_review` 须引用签核材料并给出评审人 `reviewer` 和日期 `reviewed_on`。 |
| 区间 range | 提交样本数 `samples`、观测值 `value`、单位 `unit`、同单位的协议下限 `min` 和上限 `max`。上下限均包含边界。不可根据待验结果反推区间。 |
| 性能 speed | 提交同负载下的配对次数 `pairs`、基线和优化后的每秒吞吐量 `baseline_per_s`、`candidate_per_s`。 |
| 更新、稳定性、规模 | 仅计同一配置的完整训练数据。公开材料采用 L1 门槛。有实测中止即可判失败。判稳定还需恢复计数、无效入训计数和显存增长量。 |
| 策略 policy | 在相同整任务留出初态上提交 `full_task` 的回合数、策略与基线的成功数和无效数，以及预设成功率下限。无效回合保留在分母。发布回归还需 `physics_url` 指向同配置物理测试。 |

只给可验证通过项计分。实测失败仍计入覆盖率。未提交、识别失败、缺阈值、结论不充分都显示 **无**。个别材料或指标无法识别时给出提示，其他有效证据继续计算。重复提交同一指标不会加分，若结论冲突，保留实测失败。

案例身份、版本、JSON 语法和工程归档哈希仍严格校验。已有 v2.0 草稿请将 `rubric_version` 更新为 `2.1.0`，按新细则复查每条证据的类型。迁移 v1 时仅复制案例信息到新模板，移除 `answers`，将原始材料按测量格式提交。旧判定和自填分数均不接受。

本地检查时将示例 ID 换成自己的编号。

```sh
python -m pip install -r requirements.txt
python tools/evaluation.py evaluations/T01.json
python tools/build_site.py
python tools/check.py
python -m unittest discover -s tests
```

## 完整工程评估

保留 ID 和案例地址。将 `mode` 改为 `reproducible`，移除 `evidence`，将 `workflow_sha256` 设为 `cases/<ID>/workflow.json` 的 SHA-256 小写十六进制摘要。版本需一致，评估日期不得早于工作流。登记到工作流的结果 JSON 提供 `version`、`configuration`、`protocol_id` 和 `measurements`。证据类型、位置和哈希从登记表读取。发布回归用 `physics_id` 引用相同配置的仿真记录。

评分器会直接交叉核对已绑定的案例和工作流，按 ID 关联工艺判据、物理响应、阶段、实体、测量通道、标定组和先验。关联不完整时，对应检查保留缺口。01.3 可以读取覆盖各项关键规则的专家签核，存在待决工艺要求时不能判定通过。08 和 14 的豁免可用该步骤登记的协议记录接收团队的同意，豁免本身不得分。

构建时校验归档并从选定的训练配置重算 13.1–13.3。整任务策略需要与含基线的实测回合记录一致。实验辨识须有实物样本及相应估计。08 和 14 即使获批豁免也须提交替代证据。Stone 由专用读取模块从旧归档直接提取观测。

### 工程归档交付清单

**每份完整工程归档必须有中文和英文技术报告、中文和英文 JSON Schema，以及分别通过校验的两个实例。** 两个版本都要独立可读。只翻译标题、只有视频、只有引擎名称或缺少任一文件，都不满足要求。

| 每案路径 | 内容 | 维护方式 |
| --- | --- | --- |
| `cases/<ID>/case.zh.json` 和 `case.en.json` | 两份完整记录 | 作者编辑，逐条复核翻译 |
| `cases/<ID>/case.zh.schema.json` 和 `case.en.schema.json` | 本案 JSON Schema 2020-12 | 从记录生成并提交 |
| `cases/<ID>/REPORT.zh.md` 和 `REPORT.en.md` | 双语技术报告 | 从记录和证据生成并提交 |
| `signals.zh.csv`、`signals.en.csv`、`observations.csv` | 信号定义和空白观测表 | 自动生成，空白表不计入实测样本 |

共用规则见 [中文 Schema](schema/case.zh.schema.json) 和 [英文 Schema](schema/case.en.schema.json)。同一语义字段使用相同机器键名。逐案 Schema 还约束 ID、版本、实体类型、阶段顺序、时间窗、单位、采样率、引擎、协议和证据引用。使用 UTF-8 与仓库根目录相对路径。`schema/catalog.json` 提供逐案入口与 SHA-256。

## 六部分技术内容

| 部分 | 必填内容 |
| --- | --- |
| 1　任务 | 用户意图、初始状态、自由度、边界和驱动。区分输入指令和测得响应。 |
| 2　实体和状态 | 三列表。第一栏写实体名称与状态，第二栏选纯刚体、刚体铰链或关节、1D 可变形体、2D 壳、3D 四面体或流体。第三栏区分标准件、图纸或几何依据、材料假设和未知量。 |
| 3　物理过程与响应 | 动作与受力、主导响应、本构和接触、拟建模方式与排除项。配置修改、外部适配和求解器内核建议分别给出回归要求。 |
| 4　交互过程 | 按阶段记录起止时刻、动作、作用对象、力或力矩方向、预期响应及独立读数。源时钟允许有间断和重叠。无定时时填写 `null` 并描述触发事件。 |
| 5　标定 | 参数和单位、先验来源、待解释响应、视频可约束和不可辨识的部分、补充激励、拒绝条件。按信号给出仪器、建议最低采样率、符号和计算方式。 |
| 6　任务验收 | 任务可行性、物理、防作弊、标定依据、成功和失败机理、RL 有效性。物理必须分列验证、确认、不确定性量化与动力学。 |

验收要给出具体的失败路径及反事实测试，写清专家可复核的部分和替代的视频指标。仿真视频只能用于同条件的仿真对照。描述 RL 的观测、动作、奖励约束、基线、留出评估与实际状态。策略尚未训练时写明 `not_tested`。

## 引擎适配和证据

每个引擎或可独立验证的求解器路径各占一条 `engines` 记录。写明版本、可取得的完整提交号、组件、驱动范围、结果、本地改动及证据 ID。若只有发布版本，`revision` 可为 `null`。专用分支、原生求解器、外部液体组件和独立引擎要区分。空缺表示没有记录，不能推断不支持。

| `status` | 可以声称的范围 |
| --- | --- |
| `source_task` | 原示范流程及其原始判据 |
| `tested_task` | 存在覆盖所声明任务的运行归档，须说明简化、失败和控制组 |
| `tested_subtask` | 只测了明确的子过程或试片 |
| `diagnostic` | 本地试验性修改或诊断，不能当作原生能力 |
| `planned` | 有方案，尚无试验，允许没有运行证据 |

所有已测记录必须链接可追溯的结果。存档原始输入的标识、时钟、驱动、单位、版本、判据、成功与失败工况、原始哈希和复现入口。说明缺失的轨迹、访问限制、传感器或日志。`protocols[].sha256` 对应原始协议字节，`href` 可以指向带 `source_sha256` 的精简协议。使用视频时附来源、时长、帧率、关键帧和时钟映射。无视频时 `video` 填 `null`。

实测、旧仿真、合成夹具和规划样板分别保存。实物确认需要实测证据及非零样本数。RL 测试需要策略评估证据。分开记录方法参考与真正的专家签核。不得把局部通过率、负对照或同源渲染相似度写成硬件成功率。

## 新增案例

使用 Python 3.11 或更高版本。在仓库根目录运行以下命令。

```sh
python -m pip install -r requirements.txt
python tools/new_case.py C11 --scenario example-process --source-id EX-11
```

1. 将示例 ID 换成未使用的稳定编号。脚手架不会覆盖已有目录。补齐两份 JSON，替换所有占位文本、默认类型、零采样率和示例证据链接。可参考 [C10 中文记录](cases/C10/case.zh.json) 和 [英文记录](cases/C10/case.en.json)。
2. 使用一致的实体、阶段、标定和信号顺序，对齐版本、单位、数值、符号和结论。数值变化应同时更新案例版本及相应证据。涉及试验时，在证据中附运行和评分入口、工况及可重算读数。提供可公开的原始证据或精简数据及其局限。
3. 按下列命令生成并检查。提交完整的双语文件、必要证据、更新的目录和网页。人工核对两种语言中的数字、否定语义、条件和失败项。自动校验不能判定翻译是否准确。

```sh
python tools/build.py
python tools/workflow.py init C11
# Edit cases/C11/workflow.json before rendering
python tools/workflow.py render C11
# 复核归档，更新 evaluations/C11.json 的工作流绑定
python tools/build_site.py
python tools/check.py
python -m unittest discover -s tests
```

初始化只做一次。后续更新两个案例记录和证据，评估哪些结论及签核需要重开，再渲染同一案例。验收表、网页版和流程定义见[工作流说明](docs/WORKFLOW.zh.md)，[Stone 验收记录](cases/C10/workflow.json)提供完整字段示例。案例目录随构建更新，案例库依据独立评估记录生成。

## 合并前

- 测试中保留失败和未知。声明配置、用途、数据来源与版本。用新协议记录新的阈值，保留旧判据和失败原档。
- 检查双语语义、单位、链接、媒体来源、隐私和公开权限。移除本机路径、凭据、未授权素材与临时运行目录。
- 变更公共规则时，修改 `tools/schema_model.py` 或 `tools/workflow_model.py` 并补反向测试。流程定义通过 `python tools/workflow.py schema` 生成。校验通过只说明记录一致，物理结论仍须独立复核。
