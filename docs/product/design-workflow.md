# ContextTSS-CRISPR v2 设计任务流程

> 状态：Maintained（R1 方案）  
> 适用范围：普通研究用户的草稿、预检、提交、任务跟踪和结果回流  
> 关联文档：[总体架构](../architecture.md) · [前端架构](../frontend.md) · [后端架构](../backend.md)

## 1. 目标

用户应能从实验意图出发，经过目标解析和科学预检，创建可追溯、可恢复的 sgRNA 设计任务，并在长时间计算后理解结果或处理失败。

成功标准：

- 首次用户通过界面引导即可完成提交，内部工具链细节由系统封装。
- 歧义、阻断和风险在计算前暴露。
- 修改上游参数后，下游依赖立即标记失效并提示重新计算。
- 网络超时、刷新和重复点击通过幂等 key 收敛为同一任务。
- 长任务可以安全离开，返回后继续查看。
- 失败提供原因、诊断 ID 和明确恢复动作。
- Review 内容与实际提交规范一致。

本文负责产品流程与交互验收；Vue 工程结构和算法实现分别由对应专题文档维护。

## 2. 信息架构

一级入口：

```text
Home
New Design
Tasks
Admin（仅管理员）
```

用户路由：

```text
/
/design/:draftId?
/tasks
/tasks/:taskId
/admin/login
/admin/*
```

页面职责收敛：

| 工作区 | 归属能力 |
| --- | --- |
| Design Workspace | 手工输入、上传、目标解析、TSS/CDS 预检和 Review |
| Task Workspace | 进度、结果、报告、QC、基因详情和下载 |
| Tasks | 当前浏览器的任务列表和访问凭证管理 |
| Admin Workspace | 运行概览、任务运维、运行设置、资源、算法和审计 |

一级页面限定为稳定导航目的地；弹窗、抽屉、映射表和步骤内容归入对应工作区。

## 3. 端到端流程

```mermaid
flowchart TD
    A[创建或恢复草稿] --> B[Experiment]
    B --> C[Targets]
    C --> D[解析与歧义确认]
    D --> E[Strategy & Preflight]
    E --> F{存在Blocker?}
    F -->|是| E
    F -->|否| G[Review & Submit]
    G --> H[幂等创建任务]
    H --> I[Queued / Running]
    I --> J{终态}
    J -->|完成| K[Results / QC / Files]
    J -->|失败| L[查看诊断，重试或新建设计]
    J -->|取消| M[保留本地任务记录]
```

前端流程状态：

```text
EMPTY → EDITING_EXPERIMENT → RESOLVING_TARGETS
→ TARGETS_READY → PREFLIGHTING → PREFLIGHT_READY
→ SPECIFICATION_READY → SUBMITTING → ACCEPTED
```

后端任务状态是权威状态源，前端按接口契约直接映射展示。

## 4. 草稿生命周期

访问 `/design/new` 时创建唯一 `draftId`、写入带 schema version 的 IndexedDB 记录，再跳转 `/design/:draftId?step=experiment`。每个设计会话使用独立草稿记录。

规则：

- 有效变更后 300–800 ms 防抖保存。
- 顶部显示 Saving、Saved 或 Save failed。
- 保存失败时继续保留当前编辑状态，并在离开页面前显示明确警告。
- 草稿持久化范围限定为输入、ID、checksum 和摘要；大型预检正文按需读取。
- 多标签编辑采用最后写入胜出策略：同一草稿在多个标签页同时保存时，以最后一次成功写入 IndexedDB 的快照为准。协同编辑与冲突提示需要另行设计版本号和冲突解决策略。
- schema 变化运行显式迁移，失败时允许导出旧 JSON。
- “Edit & resubmit”始终创建新草稿，历史任务保持不可变。

## 5. Step 1：Experiment

首屏只要求决定后续流程的必要信息：

- Species。
- CRISPR mode：KO、CRISPRi 或 CRISPRa。

设计模式是用户可理解的实验目标；核酸酶、评分模型、脱靶引擎和选择策略由服务端返回的已批准能力组合确定。高级设置仅展示经过验证的科学参数和组件版本，算法组合遵循服务端批准清单。

项目名称自动生成，可选修改。`guides_per_gene`、算法 Profile 等放入 Advanced settings，并提供可靠默认值。

当前固定的 SpCas9/NGG 以只读能力展示。物种、核酸酶和评分模型选项完全来自 capabilities 已声明的可用组合。

继续条件：选择合法且对应参考资源当前可用。

### 示例配置

Step 1 在表单上方常驻展示示例选择区，通过浅色背景、图标和场景数量区分于手动填写区域。场景按“设计流程”和“边界检查”分组，支持搜索，展示物种、组装、设计模式及预期检查结果；小屏幕上选择器和加载按钮纵向排列。

- 设计流程：FANTOM 主导活性 TSS、跨版本基因名称、CRISPRa 全部活性 TSS、Human MANE Select、Mouse RefSeq Select、Human GENCODE canonical、Mouse Ensembl canonical、混合来源多基因、自定义 TSS BED、CRISPR-KO 编码区，共 10 个示例。
- 边界检查：FANTOM 活性不足（开启回退也不使用通用 TSS）、关闭回退后注释缺失，共 2 个示例，均预期跳过唯一目标并阻止提交。
- 加载时填入完整参数并进入基因识别步骤；替换已有草稿前确认，清空旧识别结果、预检查、风险确认和通知邮箱，更新提交幂等键。任务仍需用户识别、检查、确认后提交。

示例配置集中维护在 `frontend/src/constants/designExamples.ts`，中英文说明随界面语言切换。当前 12 个场景已对 `contexttss-crispr-reference-2026.09-tss3` 验证基因识别与预检查；运行结果以服务端当前参考数据为准。服务端未开放的物种、组装或模式对应示例显示为不可用。

## 6. Step 2：Targets

输入方式在同一工作区切换：

- 粘贴基因名称、别名，或 HGNC / MGI 本地映射支持的基因、转录本和蛋白 ID。
- 导入 UTF-8 TXT、CSV、TSV（最大 2 MB）；Excel 文件另存为 CSV 后导入。

文件选择后直接上传，由后端读取第一列；首格为 `gene`、`geneName` 或 `gene_name`（大小写不敏感）时跳过表头。输入去重后立即展示待识别表格，后端分批返回本地识别结果。手动输入点击识别后追加到结果表格。基因数量没有固定上限，文件大小、请求体大小和任务并发分别受资源配置约束。

每项解析状态：

```text
resolved | ambiguous | not_found | invalid | error
```

按所选物种查询本地 GENCODE 与 HGNC / MGI 映射索引。官方名称识别成功但当前注释未收录时单独提示；歧义项由用户改用唯一 Ensembl gene ID，未找到或识别异常项保留并显示原因。PubMed 文献编号不作为基因标识。

识别结果按输入顺序展示为分页表格，包含输入 ID、匹配基因、Ensembl ID 和识别状态；默认每页 20 项，可切换 10/20/50 项。至少有一个有效基因且新增输入已处理时可继续，异常项自动排除；提交时合并指向同一基因的输入。

## 7. Step 3：Strategy & Preflight

界面根据模式自适应：

| 模式 | 主要设置 | 真实预检 |
| --- | --- | --- |
| CRISPRi/a | context、TSS policy、窗口策略 | FANTOM context/TSS |
| CRISPR-KO | transcript/CDS policy、目标区域 | GENCODE transcript/CDS |

CRISPRi/a 的表达语境选择器加载当前参考版本中的完整 FANTOM5 context 目录，并在下拉菜单 header 中提供全部、组织/器官、原代细胞、细胞系/模型和其他分组筛选。分组是基于 context 名称的浏览辅助信息，不参与科学计算。

高级表达参数包括 `cell_type`、`data_source`、`matched_sample_ids`、`tss_policy`、`include_alternative_tss`、`minimum_cage_activity` 和 `custom_tss_bed`。样本子集必须来自所选 context；自定义 TSS 使用提交规范中的 BED 文本，坐标应与当前参考组装一致。所有参数都会写入不可变任务规范和结果快照。

预检在进入步骤或相关依赖变化后运行。用户可取消或重试，旧结果在新请求返回前标记 stale。

结果层级：

| 层级 | 行为 |
| --- | --- |
| Blocker | 必须解决；提交操作保持禁用 |
| Warning | 可以继续，但需要确认或明确说明 |
| Info | 提供证据和背景，允许直接继续 |

每个 finding 包含稳定 code、影响对象、解释、证据和建议动作，并同时使用文字、图标或结构表达状态。

靶点证据表保留全部已检查基因。经过所选回退策略仍缺少可用 TSS/CDS 等基因级证据的条目标记为“将跳过”，保留具体原因，并汇总为一项跳过警告。确认警告后，仅可执行基因进入任务；资源缺失、数据异常及无效配置等任务级问题仍需解决。全部基因均不可执行时保持在当前步骤。

继续条件：至少一个基因可执行，任务级 blocker 为零，必要选择已完成，warning 已确认，preflight 与当前输入一致。

固定的方法适用范围与候选输出说明以折叠信息展示，不要求重复确认。Warning 对应本次任务实际发生的情况，例如通用 TSS 或最长 CDS 回退。结果中的运行完成、候选配额和 QC 分别表达；未进入脱靶计算时显示“未执行”。CRISPRi/a 入选候选的详情提供其他基因 TSS 窗口重叠证据，重叠或注释不可用时提示复核，KO 不显示此检查。

## 8. Step 4：Review & Submit

Review 的顺序：

1. 项目和实验摘要。
2. 可执行目标名单与数量，以及可展开的跳过名单和原因。
3. TSS/CDS 策略和证据摘要。
4. 核酸酶、guide 数和算法 Profile。
5. 参考资源与能力状态。
6. blocker/warning 确认。
7. 预计工作量和限制。
8. 完整 `DesignSpecification` JSON（可展开）。

Review 与提交共享同一个不可变规范对象，包含可执行目标和跳过记录。结果页继续展示跳过记录，明确结果统计仅覆盖实际执行基因。

提交按钮可用条件：

- 草稿已保存。
- 必填输入有效。
- 解析和预检与当前输入一致。
- blocker 为零，warning 已确认。
- API、Worker、数据库和必要资源 ready。
- 队列容量位于安全上限内。

主按钮使用明确文案 `Submit design task`；Review 完成风险确认后直接提交。

## 9. 幂等提交

客户端：

1. 生成 `submissionId` / idempotency key。
2. 冻结规范快照并先持久化。
3. 请求期间禁用会改变规范的控件。
4. 成功后先保存 task ID、token，再跳转。
5. 失败或超时保持原 key。

服务端确保相同 key + 相同规范只产生一个任务；相同 key + 不同规范返回冲突。

网络状态不确定时，前端重复原创建请求并复用原幂等 key。仅在服务端确认原提交缺失后为新提交生成新 key。

## 10. Task Workspace

所有子页顶部固定显示任务名称/ID、状态、阶段、物种、模式、目标数量、时间、算法 Profile 和资源快照入口。

### 10.1 Overview

排队显示队列位置、当前并发、预计开始时间（标明估算）和取消操作。

运行状态展示真实阶段、批次数/guide 数、运行耗时、heartbeat、可用的剩余时间估计及可信度，并提示可以安全关闭页面。百分比必须由可解释的阶段工作量计算。

### 10.2 Results

- 完成任务默认进入 Results。
- 首屏展示检查基因、有结果基因、跳过基因和入选 Guide 数；覆盖率以实际执行基因为分母。
- 基因汇总表每个基因一行，服务端分页，支持每页 20/50/100 项，以及基因名称、Ensembl ID、输入 ID 搜索和结果状态筛选。
- 状态包括配额满足、配额不足、无可用候选和已跳过；跳过与失败项保留原因。
- 首选 spacer 来自最终入选排名第 1 的 Guide。点击基因按需查询候选详情，名称旁显示加载状态；有候选时打开详情抽屉，展示入选、备用及 QC 未通过候选、TSS/CDS 证据与脱靶详情。已跳过或没有可展示候选的基因使用原因弹框，已跳过项直接使用列表中的原因，不请求候选数据。详情请求失败保留错误提示和重试入口，与科学筛选结果区分。
- 摘要与可执行目标按任务规范顺序展示，跳过基因列于末尾。完整候选及原始命中保存在完整数据包中。

### 10.3 QC

按 Input、Identifier、TSS/CDS、Guide、Off-target、Library 和 Reproducibility 分层。每项包含状态、解释、证据和可执行建议。

### 10.4 导出

结果标题栏集中提供导出入口：基因汇总 CSV（每个基因一行，包含跳过和失败项）、Guide 明细 CSV（每条入选 Guide 一行，可选择包含备用序列）及完整数据包。导出覆盖整个任务，与当前筛选和页码无关；下载期间显示准备状态，失败可重试。面向普通用户的结果页由基因结果与质量检查两个标签页组成，文件产物由导出入口访问。CSV 字段与坐标规范见[算法文档](../algorithm.md#12-产物)。

## 11. 失败、取消和重试

失败页显示失败阶段、安全错误摘要、error code、diagnostic ID、已完成阶段、可用诊断文件和推荐动作：

```text
Retry same specification
Edit and submit as new design
Download diagnostic summary
Contact administrator
```

规则：

- Retry 通过原 task capability 将失败或中断任务重新置回队列；原始设计规范、Profile、资源版本和访问凭据保持不变，新的 Worker attempt 在领取时递增。
- Retry 复用原规范；参数修改通过 Design 入口创建新草稿和任务，已提交任务规范保持不可变。
- 资源或算法版本变化时必须展示差异。
- Cancel 先进入 `cancelling`，该状态下取消操作保持禁用。
- partial 结果进入诊断区域；正式结果仅发布完整性检查通过的产物。
- 失败诊断通过任务凭据读取，默认展示结构化摘要；技术内容采用脱敏、截断后的日志，无法读取日志时不影响错误代码和处理说明展示。
- 删除运行任务前必须先取消并到达终态。

## 12. 任务访问与历史

- 匿名任务使用高熵 capability token，任务主记录只保存 token hash；邮件通知的待发送队列使用应用密钥保护的加密信封保存投递所需凭据。
- token 通过 Authorization header 或短期事件会话传输；服务器日志和分析系统使用脱敏字段。
- 默认将任务 access token 保存到 IndexedDB，以便在同一浏览器继续访问。
- 用户可从 Task Workspace 复制单任务访问链接，在其他浏览器导入同一 capability；token 位于 URL Fragment，不进入 HTTP 请求和服务端访问日志。
- 新浏览器校验 token 与 task ID 的绑定关系后，将凭据和任务记录保存到本地，并立即清理地址栏中的 Fragment。
- 任务访问链接具备该 capability 当前允许的任务操作权限，界面明确提示仅发送给可信对象。
- 私密会话可只保存当前会话，并明确关闭页面后的访问边界。
- 清除站点数据后，可使用原浏览器重新生成的任务访问链接或后续邮件通知链接恢复访问。
- Tasks 列表由浏览器保存的 task ID/凭据构成；管理员全局列表由管理 API 提供。

## 13. 依赖失效

| 变更 | 解析 | 预检 | Review | 已提交任务 |
| --- | --- | --- | --- | --- |
| 项目名称 | 保留 | 保留 | 更新 | 已提交快照固定 |
| 物种 | 失效 | 失效 | 失效 | 已提交快照固定 |
| CRISPR mode | 重新检查 | 失效 | 失效 | 已提交快照固定 |
| 目标列表/映射 | 失效或更新 | 失效 | 失效 | 已提交快照固定 |
| context/TSS/CDS 策略 | 保留解析 | 失效 | 失效 | 已提交快照固定 |
| guides per gene | 保留 | 视内容局部失效 | 失效 | 已提交快照固定 |
| 算法 Profile | 保留 | 失效 | 失效 | 已提交快照固定 |

任何失效都必须显示原因和恢复动作，用户输入保持可见；历史任务始终不可变。

## 14. 范围、响应式与可访问性

建议首期范围：

- 目标上限由 capabilities 返回，默认设计以数百基因为上限。
- 桌面优先；移动端支持状态查看和基本操作，复杂大表可提示使用桌面。
- 大型表默认先显示问题项，提供搜索、筛选和稳定排序。

必须设计 loading、empty、partial、stale、offline、timeout、queue full、resource unavailable、token missing、轮询失败和 failed 等状态。

可访问性：

- 键盘完成四步流程。
- Stepper、错误摘要和 Dialog 焦点顺序正确。
- 焦点可见，图标按钮有名称。
- 状态同时使用文字、图标或形状表达。
- 动态进度使用克制的 live region。
- 尊重 `prefers-reduced-motion`。

## 15. 验收场景

E2E 至少覆盖：

1. 新建、自动保存、刷新恢复和多标签冲突。
2. 粘贴/上传、重复项、歧义和未找到。
3. KO 与 CRISPRi/a 对应预检。
4. 上游变化正确失效下游。
5. blocker 阻止、warning 确认后允许提交。
6. 超时后用原 idempotency key 恢复任务。
7. 双击 Submit 只产生一个任务。
8. 浏览器任务凭据丢失显示准确提示，并说明本地访问边界。
9. 排队、运行、页面隐藏暂停轮询和网络错误恢复。
10. 取消 CRISPRitz、失败重试和新建任务重提。
11. Results、Gene Detail、QC 和 Files。
12. 管理员查看、取消和重试。
13. 键盘完成核心流程。

## 16. 后续迭代项

以下事项不影响当前 R1 流程，进入后续产品迭代时再单独评审：

- 普通用户可以直接重试哪些错误。
- 从历史任务复制规范为新草稿。
- 大批量任务的具体上限和分批建议。
- 移动端只读与编辑能力边界。

进入后续迭代时，各项变更应同步更新流程、页面验收场景和接口约束。
