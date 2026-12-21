# real2sim-solver 案例提交规范

[English](CONTRIBUTING.md) · [中文主页](README.zh.md) · [C10 完整样例](cases/C10/REPORT.zh.md) · [通用 Schema](schema/case.zh.schema.json)

## 公开材料初评

进入[在线初评表](https://samdianj.github.io/real2sim-solver/evaluate.html)。支持单语和导入已导出的公开评估 JSON。浏览器只保留一份本地草稿，替换前请先导出。填写无需登录，提交 PR 时使用 GitHub。

1. 选用稳定 ID，由大写字母、数字和连字符组成，字母开头、数字结尾。记录任务范围、版本、项目地址、物理机理、求解器、评估人和日期。作者自评选择 `self`，外部评估选择 `third_party`。维护者在合并前另行复核。
2. 为来源分配唯一 ID，使用 HTTPS 地址，定位到论文页码、表格、视频时间戳或具体提交和代码行。按内容选择证据类型，方法说明用 `method`，实物读数用 `measurement`，训练结果用 `rl_result`。未公开的求解器可填 `Unknown`。
3. 按[评分细则](schema/rubric.json)填写 56 个唯一问题。通过 `pass` 和已验证未通过 `fail` 都需要理由及相应类型的证据。未披露标为 `missing`，尚未评估标为 `pending`。失败和缺证都要填写差距及具体改进建议。[评估 Schema](schema/evaluation.schema.json)禁止写入自定百分比和验收结论。
4. 导出 `<ID>.json`，在独立分支放入 `evaluations/`，通过 PR 说明评估版本及范围。仅在浏览器填写的作者可由维护者代为生成页面。合并前复核证据，提交更新的首页、Gallery 索引和详情页。构建器会自动发现案例。

本地检查时将示例 ID 换成自己的编号。

```sh
python -m pip install -r requirements.txt
python tools/evaluation.py evaluations/T01.json
python tools/build_site.py
python tools/check.py
python -m unittest discover -s tests
```

## 完整工程评估

升级时保留 `evaluations/<ID>.json` 和 `case-<ID>.html` 地址。将 `mode` 改为 `reproducible`，用 `workflow_sha256` 替代 `sources`，值为最终 `cases/<ID>/workflow.json` 文件的 SHA-256 小写十六进制摘要。版本与案例一致，评估日期不能早于工作流。逐题证据 ID 改指工作流中的归档证据。工作流绑定双语记录及证据哈希。明确可复现的范围。

13.1–13.3 必须与选定训练配置的重算结果一致。子任务策略不能用于通过 13.4。只有工作流第 08、14 步可在接收方签核后使用替代证据。08 逐项说明研究设计、先验区间内的响应界限、逐参数敏感性和独立工况复核。14 逐项说明瓶颈、保持不变的配置、预算复测以及同条件物理和策略回归。豁免仍需逐题判定，分母保持不变。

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
