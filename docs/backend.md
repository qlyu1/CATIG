# CATIG v2 后端架构

> 状态：Maintained（R1 范围已实现）  
> 适用范围：FastAPI、SQLite、Design Worker、管理后台 API 与任务访问  
> 关联文档：[总体架构](architecture.md) · [产品流程](product/design-workflow.md) · [算法设计](algorithm.md)

## 1. 目标与边界

后端负责协议校验、访问控制、应用用例、任务持久化、Worker 调度、系统设置和管理后台。HTTP route 调用应用服务，科学计算统一通过独立算法接口执行。

核心约束：

- API 请求执行短操作，长计算交给 Design Worker。
- route 负责协议转换、授权和应用服务调用；SQL、参考资源、任务路径和外部命令由对应模块管理。
- 领域层依赖范围限定为领域模型、规则和稳定端口。
- SQLite 保存业务元数据，大型结果和日志写入任务目录。
- Pydantic 请求/响应模型是字段级 API 唯一源码，生成的接口契约用于跨端同步；本文维护稳定语义。

## 2. 技术栈与环境

| 类别 | 选择 |
| --- | --- |
| Web | FastAPI + Uvicorn |
| 模型/配置 | Pydantic v2 + Pydantic Settings |
| ORM/迁移 | SQLAlchemy 2.x + Alembic |
| 数据库 | SQLite；API 使用 aiosqlite |
| 密码 | Argon2id |
| CLI | Typer |
| 测试 | pytest、pytest-asyncio、httpx、Hypothesis |
| 依赖来源 | `pyproject.toml` |

venv/pip 与 Conda 共享同一份应用依赖定义：

```text
backend/pyproject.toml       Python版本、运行依赖和可选开发依赖
backend/environment.yml      Conda Python/native环境，并安装当前项目
```

数据库当前由 `alembic/versions/20260904_0001_initial.py` 提供完整初始 schema；正式发布后仅追加增量 migration。

CRISPRitz 源码、基因组和评分参数作为版本化参考资源提供。源码提交由 `scripts/data/sources.json` 固定；`2.6.6` 保留为历史资源标识，实际来源及准备步骤见根目录 README。`design/native/` 对候选遍历
增加无损种子索引，保留原生 PAM 搜索、错配核验及输出语义。开发启动按源码摘要编译到
`runtime/native/`；Docker 在构建阶段编译，运行镜像包含编译产物而不包含编译器。
Worker 在领取任务前校验编译产物与参考源码匹配。venv 与 Conda 使用相同源码及测试集。

### 2.1 环境与执行入口

后端支持 venv/pip 和 Conda，两者共享 `pyproject.toml` 中的应用依赖。开发启动、接口契约更新、质量检查和管理员初始化的可执行命令统一见根目录 [README.md](../README.md)；本文只描述后端模块边界和运行约束。

## 3. 目录与依赖方向

基因列表准备由 `genes/` 模块负责，独立于设计任务执行。`POST /api/v1/genes/identify` 接收一次 JSON 列表（最大 8 MB），或携带 `filename`、`species`、`assembly` 查询参数的原始文件字节（最大 2 MB）。文件支持 UTF-8 CSV、TSV、TXT，读取第一列，首格为 `gene`、`geneName`、`gene_name` 时跳过表头，按输入 ID 去重并保留首次出现的原始行号；文件只在内存中处理。基因总数由输入字节约束，不设固定条目上限。

识别响应使用 `application/x-ndjson`：先发送完整 `inputs`，再每 1000 项发送按输入索引定位的 `results`，最后发送 `complete`；流中异常使用 `error`。`genes/identifiers.py` 通过只读 SQLite 索引按物种批量查询，每次 SQL 最多包含 400 个输入键，阻塞查询在线程池中执行。运行期间完全本地识别；单项无效输入、歧义和未匹配结果不阻断其余输入。

索引由 `scripts/reference_identifiers.py` 在现有准备脚本中构建，来源固定为 HGNC complete set 和 MGI Sequence、List2、Gene Model Coord。来源地址、文件摘要、构建版本、统计和当前注释摘要保存在数据库 metadata 中；映射保存官方身份、官方名称、输入命名空间及当前 GENCODE gene ID。小鼠外部报告仅使用 ID 关联，不使用 GRCm39 坐标替换 mm10 坐标。详细操作见根目录 README。

官方标准名称优先于别名，稳定 ID 优先精确关联；大小写不影响识别，已知序列 ID 可去除数字版本号，UniProt 异构体后缀保留。多基因关联保留歧义，映射到官方名称但缺少当前注释的记录返回 `mapping_issue=not_in_reference`，PubMed 前缀返回 `unsupported_identifier`。`mapped_symbols` 和 `matched_by` 提供名称与匹配类型，科学计算继续使用本地注释中的名称和 gene ID。索引缺失或注释版本不匹配时返回 `GENE_IDENTIFIERS_UNAVAILABLE`，要求重建索引。

```text
backend/
├── app/
│   ├── api/                 # 路由、HTTP schema、认证和Problem Details
│   ├── design/              # 设计模式、算法组件和DesignSpecification
│   ├── genes/               # 列表文件解析、本地 ID 映射与流式识别
│   ├── tasks/               # 任务模型、访问控制、服务和产物
│   ├── db/                  # SQLAlchemy、SQLite和Repository
│   ├── resources/           # 参考资源registry与adapter
│   ├── worker/              # Dispatcher和任务进程入口
│   ├── admin/               # 管理员认证、管理 API 和初始化 CLI
│   ├── cli/                 # 契约、基准和维护命令
│   ├── settings.py
│   └── main.py
├── alembic/
├── tests/
├── pyproject.toml
└── environment.yml
```

```text
api → design / db / resources
worker / cli → design / db / resources
design 的依赖限定为领域模型与稳定端口
```

这是一个小型模块化单体，采用 `design/`、`tasks/`、`resources/`、`worker/`、`api/` 和 `admin/` 等实际业务模块。`design/registry.py` 集中登记设计模式及其组件组合；跨模块流程由少量 service 函数组织，科学组件在需要替换实现时通过稳定接口接入。

算法组件使用 `design/components.py` 中的显式 Protocol：

```text
registry → ResolvedDesignComponents
         → CandidateGenerator
         → ActivityModel
         → OffTargetEngine + SpecificityModel
         → SelectionPolicy
```

任务开始时先由 `algorithm_profile_for(id, version)` 解析批准 Profile，再生成
`ResolvedDesignComponents` 并在本次运行内保持不变。它只保存组件对象和版本化 ID，
不保存 import 路径，也不允许用户在请求中提交任意实现。低层函数仍保留
作为测试和迁移兼容入口；新增算法先实现端口和 adapter，再登记到模式和 Profile，
通过金标准与性能测试后才暴露到 capabilities。

`design/` 的依赖范围限定为领域模型、算法规则与显式资源输入。FastAPI、SQLAlchemy、环境变量和服务器路径在 API、Worker、数据库及资源模块中完成适配，使科学输入与规则独立于技术实现。

设计模式和算法组件的依赖方向：

```text
DesignMode → target/preflight → candidate generator → scorer → off-target → selection policy
                                  ↑                         ↑
                           NucleaseProfile            ReferenceSnapshot
```

模式定义使用稳定 ID 和版本；组件使用稳定 ID，不保存 Python import 路径。任务创建时解析并冻结模式、Profile、组件和参考数据版本，运行期间不读取可变的后台设置。

## 4. API 基线

### 4.1 通用约定

| 项目 | 规则 |
| --- | --- |
| 前缀 | `/api/v1` |
| JSON | `snake_case` |
| 时间 | UTC RFC 3339 |
| ID | 对外使用高熵 UUID；数据库自增 ID 仅限内部关联 |
| 错误 | `application/problem+json` |
| 追踪 | 所有响应返回 `X-Request-ID` |
| 列表 | 大结果使用 cursor；管理列表可用 page/page_size |

错误响应以稳定 `code` 和字段路径驱动前端，显示文本可国际化：

```json
{
  "type": "https://vivo-sgrna.local/problems/invalid-design-specification",
  "title": "Design specification is invalid",
  "status": 422,
  "code": "INVALID_DESIGN_SPECIFICATION",
  "request_id": "req_...",
  "diagnostic_id": null,
  "errors": [
    {"path": "targets[2]", "code": "AMBIGUOUS_GENE", "meta": {}}
  ]
}
```

普通响应按安全字段白名单序列化；traceback、SQL、服务器绝对路径、外部命令和秘密仅进入受保护诊断通道。

### 4.2 API 分组

```text
Health/Capabilities
├── /health/live
├── /health/ready
└── /capabilities

Design Preparation
├── /genes/resolve
├── /genes/identify
├── /preflights/tss
├── /preflights/cds
└── /design-specifications/validate

Design Tasks
├── /design-tasks
├── /design-tasks/{task_id}
├── /design-tasks/{task_id}/diagnostic
├── /design-tasks/{task_id}/cancel
├── /design-tasks/{task_id}/retry
├── /design-tasks/{task_id}/results/*
├── /design-tasks/{task_id}/qc
├── /design-tasks/{task_id}/archive
└── /design-tasks/{task_id}/artifacts/*

Admin
├── /admin/auth/*
├── /admin/dashboard
├── /admin/tasks/*
├── /admin/settings
├── /admin/resources
├── /admin/algorithms
├── /admin/audit-logs
└── /admin/administrators
```

`GET /api/v1/capabilities` 同时返回 `design_modes`。每个模式项包含模式 ID、目标证据类型、所需参数、支持的核酸酶以及已经解析的组件 ID。前端使用该字段决定模式展示和条件表单；`organisms[].modes` 只表示物种级可用性，Profile 和任务校验仍由后端负责。

字段、响应和示例由 FastAPI 从 Pydantic 模型导出到 `contracts/api-contract.json`，前端类型也从该文件生成。字段级定义统一维护在 Pydantic 模型与生成契约中。

## 5. DesignSpecification

`DesignSpecification` 是 Review、校验接口和任务持久化共同使用的不可变科学输入，包含：

```text
schema version
project metadata
species / assembly / mode
nuclease and algorithm profile
resolved targets
TSS or CDS strategy
preflight ID and input checksum
acknowledged warnings
```

后端校验顺序：

1. JSON 类型、必填项、长度和枚举。
2. species、assembly、mode、strategy 和 profile 的交叉兼容性。
3. resolved ID 与物种和参考数据的一致性。
4. preflight checksum、有效期和依赖一致性。
5. 必要资源、算法和 Worker 能力。
6. blocker 为零且所需 warning 已确认。

标准化范围限定为无歧义变换；歧义基因由用户确认。请求 schema 仅接受业务字段，资源由 registry ID 引用，文件和命令参数由服务端配置解析。

`POST /preflights` 在线程池执行参考证据计算，保持 API 事件循环可响应。单次检查复用只读数据库连接、表达语境、转录本来源元数据及自定义 BED 基因索引，结束或异常时关闭连接；缓存限定在本次检查内。有限值表达矩阵使用普通统计路径，存在缺失值时保留原有缺失值处理规则。FANTOM 优先及物种特异回退规则由预检与执行共用。

响应中的 `targets` 保留完整检查名单，`issue_code` 定位每个基因的具体原因。基因级靶点证据不可用时列入 `skipped_targets`，并汇总为需确认的 `TARGETS_SKIPPED` 警告；资源异常、无效配置等任务级问题继续阻断。`findings` 按严重级别与代码合并，`count` 保留原始出现次数，`blocker_count` 仅累计仍需阻止提交的问题；全部基因不可执行时返回 `NO_READY_TARGETS`。

检查可继续时，服务端将可执行目标及跳过名单、原因写入现有 `design_preflights.input_payload`，`input_checksum` 绑定该输入及配置。前端提交相同名单，服务端校验 checksum 与警告确认，防止重新加入受阻基因或改写跳过原因。初始检查请求中的跳过名单由服务端生成。任务规范与 `result.json` 保留 `skipped_targets`，Worker 仅处理规范中的可执行 `targets`；结果统计以实际执行基因为范围。

## 6. 安全提交与任务访问

### 6.1 幂等提交

`POST /api/v1/design-tasks` 强制携带高熵 `Idempotency-Key`：

- 首次请求在同一事务保存 key hash、规范 checksum 和 task ID。
- 相同 key + 相同 checksum 返回原任务。
- 相同 key + 不同 checksum 返回 `409 IDEMPOTENCY_KEY_REUSED`。
- 客户端在确认原提交缺失后才为新提交生成新 key。
- 响应丢失时重复原创建请求并复用原 key。
- key 通过请求 header 传输并按单次提交隔离；日志记录其脱敏摘要。

相同创建请求重试时，匿名 token 可由服务端密钥、task ID 和原 idempotency key 确定性重建；任务主记录只保存 token hash。启用邮件通知的任务会额外在投递记录中保存应用密钥保护的加密 token 信封，用于异步投递访问链接。密钥轮换必须覆盖幂等保留窗口和待发送通知。

### 6.2 匿名 capability token

匿名创建任务返回高熵单任务 token：

```http
Authorization: Task <task_access_token>
```

task ID 用于定位资源，访问权由单任务 token 授予。token 的授权范围限定为对应任务，日志对 Authorization 完整脱敏。前端默认将 token 保存到当前浏览器的 IndexedDB。

token 通过受控请求头传输，分析事件仅记录任务公共 ID 和脱敏诊断字段。用户主动生成的跨浏览器访问链接将 token 放入 URL Fragment；Fragment 不进入 HTTP 请求，前端读取后立即清理地址栏，并在服务端校验通过后保存到目标浏览器。邮件通知复用相同的单任务授权边界。

`DELETE /design-tasks/{task_id}` 使用相同 Task 授权，成功返回 204。仅允许删除完成、失败、取消或中断且无 Worker 租约的任务；活动任务或通知处于有效发送租约时返回 `TASK_NOT_DELETABLE`（409）。缺少或错误凭据统一返回 `TASK_NOT_FOUND`（404）。

`tasks/retention.py` 为用户删除、自动保留期清理及维护 CLI 提供共用服务。Worker 按北京时间（UTC+8）每日清理，默认 02:00；后台运行设置以 `task_cleanup_minute_of_day` 保存当天分钟数（0–1439，默认 120），每分钟读取配置并判断是否到点，只有到期才执行任务扫描。`system_settings` 中的内部日期标记通过原子写入保证同一天只领取一次清理，重启及多个 Worker 不重复执行。启动时已过当天时间且尚未执行则补执行，当天已领取后的配置变更从次日采用；清理异常或中断在次日再次尝试。

清理以 `task_retention_days` 和最后更新时间判断过期；每批查询 100 个 ID，逐任务短事务删除，不加载大规格 JSON。条件 DELETE 防止与重试、领取及邮件发送竞态；共享预检记录保留。数据库事务内先写入 `runtime/task-deletions/{task_id}` 空标记，提交后在线程中清理文件，失败下轮重试；重试只处理已无数据库记录且路径安全的标记，回滚后仍存在的任务不会被误删。后台循环独立于计算槽位，单轮错误不会停止任务执行。

### 6.3 公开示例

公开示例通过 `design_tasks.is_example` 标记，由管理员在任务列表发布或取消；发布要求任务已完成、无执行租约且结果及质量报告校验通过。`PATCH /admin/tasks/{id}/example` 使用管理员会话与 CSRF 校验并记录审计；`GET /examples` 及其结果子接口只读取已发布任务，无需任务访问 token，也不返回该凭据。普通任务接口的授权保持不变。

示例免于到期清理，删除及重试均受服务端保护。取消公开保留原完成时间，恢复普通保留规则。公开下载采用明确的文件白名单重新构建压缩包，排除通知邮箱、预检元数据、内部日志及凭据；结果、配置和原算法/资源版本保持可追溯。页面与接口不缓存示例响应，取消公开后的新请求返回不可用。

### 6.4 任务邮件通知

任务规范中的 `notification_email` 为可选字段。提交时若填写地址，服务端会创建邮件投递记录，并在任务进入完成、失败、取消或中断状态后，由 Design Worker 内独立通知循环领取发送。发送失败按指数退避重试，超过次数后标记为 `failed`。`sending` 以更新时间作为租约，过期后恢复或标记失败；任务重试轮换通知标识，旧发送结果无法覆盖新执行的通知状态。SMTP 为至少一次投递，极端故障可能产生重复邮件。

SMTP 主机、端口、账号、密码、发件地址和前端基地址统一从部署环境的 `.env` 读取，运行时配置保持只读。修改配置后重启 API 和 Design Worker，使账号和密码成对生效。为支持邮件中的跨浏览器访问链接，任务 capability token 以应用密钥保护的加密信封保存在投递记录中，明文不写入日志和公共 API。

通知以 `multipart/alternative` 同时提供纯文本和 HTML 正文。`app/notifications/templates.py` 维护状态文案，`task_notification.html` 维护内联样式与响应式表格布局；模板随后端镜像发布。正文包含项目名称、任务 ID、访问按钮、备用链接和凭据保护提示。动态文本经 HTML 转义，邮件展示不依赖外部图片、字体或跟踪资源。

### 6.5 管理员会话

- 采用服务端 opaque session。
- cookie 使用 `HttpOnly`、`SameSite=Strict`，生产设置 `Secure`。
- 写操作校验 CSRF token。
- 数据库保存 session hash、过期和撤销状态。
- 密码、停用和退出立即撤销相关会话。
- 首个管理员通过 CLI 创建。

## 7. 任务状态与 Worker

### 7.1 状态

```text
queued → running → completed
                ↘ failed
running → cancelling → cancelled
异常中断 → interrupted → queued 或 failed
failed → queued（显式重试）
```

运行阶段包括验证、资源解析、target region、候选、过滤/评分、脱靶、最终选择和产物。状态转换由后端集中定义，前端直接展示契约返回的状态。

### 7.2 Worker 模型

单次算法任务默认超时为 86,400 秒（24 小时），排队时间不计入。后台设置可覆盖环境默认值，Worker 重启后读取新设置。

- API 创建任务并返回 `202 Accepted`，算法执行由 Worker 接手。
- Dispatcher 使用短事务和原子条件更新领取 queued task。
- lease、heartbeat、worker ID 防止重复执行。
- 每个任务在独立子进程中运行。
- 算法 observer 产生阶段和进度；数据库写入限频。
- 取消设置标记并终止当前任务受控进程组。
- Worker 崩溃后根据 lease 把任务标记为 interrupted，再按策略处理。

当前已实现可配置并发的原子领取、lease/heartbeat、过期转 `interrupted`、任务级输入目录、真实算法子进程、进度持久化、timeout、用户取消、进程组终止、原子产物发布、同事务元数据登记，以及通过 `POST /design-tasks/{task_id}/retry` 显式重新排队失败/中断任务。领取任务的同一 SQLite UPDATE 检查所有 `running` 与 `cancelling` 任务数，使用相同容量配置的多个 Worker 共享并发上限。推荐每套部署运行一个 Worker 进程。重试保留原始规范和 task capability，新的 attempt 在 Worker 领取时递增。任务自动重试、事件流和运行时热加载设置属于后续版本。

运行阶段为 validation → resource_resolution → candidate_generation → off_target → final_selection → artifacts。阶段在实际工作开始前上报；靶区解析、候选过滤与初筛评分包含在候选生成步骤中。

一次提交对应一个任务，多个基因共享任务调度、取消及结果发布。`design/progress.py` 汇总固定大小的阶段计数，通过 Runner 事件与任务状态原子写入 `design_tasks.progress_details`，由 snapshot 返回。候选生成记录已处理基因及累计候选；脱靶评估记录实际轮次、本轮去重序列及累计已评分序列；结果整理记录已整理基因及入选向导。提交时跳过的基因单独计数。

基因开始处理时设置 `current_gene_id/current_gene_symbol`，完成后清空并记录最近处理的基因。算法 observer 对普通计数限频，Worker 将同阶段的普通事件合并为最新快照，每 5 秒至多写入一次；阶段、子阶段、轮次变化立即写入，完成事件和正常流结束前刷新待写快照。持续收到事件时仍按独立时限检查 heartbeat 与取消状态。动态脱靶轮次以实际工作量表示，整体百分比在阶段结束时推进。流程百分比表示阶段位置，100% 对应产物发布和任务完成事务成功。失败保留最近持久化的计数，重新排队和领取时清空。升级后 API 与 Worker 使用相同版本。

CRISPRitz 搜索开始时记录 `search_started_at_ms`，从受限日志流提取当前参考序列名称到 `search_reference`；未知日志保留在诊断日志中。该日志标记表示参考序列开始分析，原生输出的文件序号百分比不作为完成进度。每轮重置搜索信息，评分与筛选沿用阶段状态。

SQLite 开启 WAL 和 `busy_timeout`，运行阶段使用边界明确的短事务。

任务创建时同步保存固定大小的 `design_tasks.summary`（项目名称、物种、组装、设计模式及基因数）；状态轮询只加载摘要和运行字段，完整 `specification` 留给执行及配置读取。增量迁移为已有任务补齐摘要。任务元数据共用主库，任务结果使用独立的只读 SQLite 索引；部署保持单机本地磁盘，计算并发依据实测峰值内存和单任务线程数配置。

`genes_candidates_done` 与 `genes_finalized` 分别累计候选阶段处理和结果整理的基因数，跨阶段保持；`genes_with_scores / genes_for_assessment` 表示候选池已全部评分的基因数 / 有可评估候选的基因数，与最终入选配额区分。共享序列按各基因候选池计入。`round_genes` 统计本批外部搜索涉及的基因数，`round_sequences` 统计本批去重序列数；`total_sequences`、`total_rounds` 在候选池冻结后确定，`assessed_sequences` 累计已评分序列。全局选择只在全部批次完成后执行。`progress` 为内部单调阶段位置，界面使用阶段和真实计数表达进度。

`gene_step` 表示当前基因的内部工作：靶点证据解析、候选生成、结果整理或阶段已处理。调控模式和敲除模式在完成证据解析后，通过 `ModeBuildContext.on_evidence_resolved` 通知流水线进入候选生成，计算规则保持独立。已上报基因的内部步骤变化即时发送；快速连续处理其他基因时沿用汇总限频，前端展示最新快照。

### 7.3 并发设置

有效并发为环境安全上限、数据库设置和机器能力的最小值：

```text
max_concurrent_tasks × crispritz_threads_per_task ≤ CPU安全上限
```

首期至少控制并发任务、单任务线程、最大目标数、队列长度、任务超时、脱靶 batch size 和产物保留期。

## 8. 事件与结果

当前任务状态通过受 task token 保护的 snapshot 接口轮询，前端在页面可见且任务未终态时自动刷新。后续如部署规模需要，可增加 SSE；事件应只承载轻量 snapshot，不改变任务授权边界。

失败或意外中断任务的 snapshot 返回安全的 `error_code`、`error_message` 和 `diagnostic_id`。`/design-tasks/{task_id}/diagnostic` 使用同一 task token，只返回白名单错误摘要、已识别原因和联系管理员建议；历史日志同样在读取时按白名单过滤。详细诊断保存在 `runtime/tasks/<task-id>/diagnostics/<diagnostic-id>.private.log`，文件权限为 0600，最多 32 KB。Runner stderr 持续排空并仅保留 32 KB 尾部。

管理员任务详情接口返回 `diagnostic_log` 和 `diagnostic_log_truncated`，后台直接展示异常堆栈并支持复制。读取限定当前诊断 ID，对敏感行和服务器路径再次脱敏，超长内容保留开头与结尾；日志不可用时仍可查看任务详情。接口要求管理员会话并设置 `Cache-Control: no-store`；普通任务及公开示例接口不返回详细日志。更新 API、Worker 和前端后生效，无需修改参考数据或数据库结构。

当前实现使用 snapshot 轮询。后续增加 SSE 时，应单独定义事件会话、事件保留窗口、`Last-Event-ID` 恢复和多标签页行为，并保持与 snapshot 接口相同的任务授权边界。

结果查询复用 task token 授权，在线程池中读取任务级 `result_index.sqlite3`。`GET /design-tasks/{task_id}/result/overview` 返回轻量统计；`/result/genes` 支持 `q`、状态、页码和每页数量（1–100），按规范顺序稳定分页；`/result/genes/{gene_id}` 返回单基因固定候选池及选择审计，包含 QC 未通过项。跳过项在列表保留原因，无候选详情。完整 `result.json` 和池外候选审计通过受保护产物接口提供。CSV 标准导出仍仅包含入选项，备用导出明确筛选 selected/backup，不混入池内 QC 失败项。

索引与结果同时生成和发布。已有结果首次访问时从校验后的产物构建任务内查询缓存，按索引版本、结果 SHA-256 和规范 checksum 标识，通过临时目录原子发布；后续翻页复用索引。文件完整性检查采用有界缓存，文件身份或修改标记变化时重新校验。该投影独立于主数据库 schema。

`GET /design-tasks/{task_id}/result/export?kind=genes|guides&include_backups=false` 导出完整任务 CSV，筛选和页码不影响导出范围。标准导出复用已生成并校验的 CSV 产物；包含备用序列或已有结果缺少新格式产物时，在线程池中从索引逐行生成临时下载文件，传输完成或断开后清理。字段规范见[算法文档](algorithm.md#12-产物)。

产物下载流程：

1. 客户端请求 artifact ID。
2. FastAPI 校验 task token。
3. 从数据库解析受控相对路径，并通过任务目录边界校验。
4. 校验文件大小与 SHA-256，使用 `FileResponse` 传输文件。
5. 部署时由 Nginx 代理响应。

`GET /design-tasks/{task_id}/archive` 使用相同授权，将当前任务全部已登记产物打包为 `{task_id}-results.zip`。服务端在线程池中校验和压缩文件，临时 ZIP 写入任务目录，传输结束或中断后清理。压缩包保留产物原文件名，范围限定为结果、质控、已发布数据和溯源文件。尚无产物返回 `TASK_RESULT_NOT_READY`；任一文件缺失或校验失败返回 `ARTIFACT_UNAVAILABLE`，避免下载不完整的结果集。

ZIP 根目录附带下载时生成的中英文 `README.md`，文件清单来自本次实际登记产物，说明阅读顺序、表格范围、字段与评分口径。模板位于 `app/tasks/result_readme.md`，由包数据机制随安装与 Docker 镜像分发；`archive_readme.py` 只读取小型模板及已有产物标识。说明文件不写回任务目录、不登记为科学产物，也不改变 `run_manifest.json` 的校验记录，已有完成任务可直接下载带说明的压缩包。`README.md` 为包内保留名称，成员文件名按大小写不敏感规则检查冲突。

## 9. 数据模型与文件

### 9.1 核心表

| 表 | 责任 |
| --- | --- |
| `admin_users` / `admin_sessions` | 管理员身份和会话 |
| `design_tasks` | 不可变规范、状态、版本和摘要 |
| `design_preflights` | 提交前输入、资源版本和预检结果 |
| `task_artifacts` | 类型、相对路径、大小和 checksum |
| `idempotency_records` | key hash、请求 checksum 和 task 关联 |
| `system_settings` | 非秘密运行时设置 |
| `audit_logs` | 管理和敏感状态变化 |

每个任务记录 specification checksum、exact algorithm profile、reference snapshot、时间、lease/heartbeat、结果摘要、error code 和 diagnostic ID。

### 9.2 文件边界

```text
reference-data/                 # 部署管理、只读
runtime/
├── app.db
└── tasks/<task-public-id>/
    ├── specification.json
    ├── diagnostics/<diagnostic-id>.log
    ├── result.json
    ├── tabular artifacts
    ├── run_manifest.json
    ├── logs/
    └── bundles/
```

Git 跟踪下载清单、schema 和小型 fixture；运行资源及其 manifest 由构建脚本生成，资源与结果保存在受控文件系统。SQLite 保存业务元数据，任务开始时固定不可变 `ReferenceSnapshot`。

## 10. 管理后台

后台与用户端共用 API，但使用独立 `/admin/*` 权限边界：

| 模块 | 能力 |
| --- | --- |
| Dashboard | SQLite、参考资源、任务队列、近期失败和运行磁盘 |
| Tasks | 筛选、详情、取消、失败/中断任务重试、诊断、产物预览与下载 |
| Settings | 最大并发任务数、算法线程数和任务超时 |
| Resources | 参考版本与运行可用性 |
| Algorithms | Profile 版本、启用和默认状态 |
| Audit | 登录、任务、设置、资源和管理员操作 |
| Administrators | CLI 创建与只读账户状态列表 |

设置响应同时展示 configured、effective、source、safe limit 和 restart required。管理 API 按白名单返回公开设置字段，秘密、绝对路径和密码哈希保留在服务端安全边界。

管理会话 Cookie 名称由前后端代码固定，避免部署环境覆盖造成 CSRF 双提交名称漂移。会话 Cookie 的路径限定为 `/api/v1/admin`，CSRF Cookie 供同源管理页面读取；生产环境通过 `admin_cookie_secure` 启用 Secure 属性。Worker 在启动时读取数据库运行设置，以独立 slot 执行并发任务，每个 slot 拥有独立数据库会话、lease、heartbeat 和任务子进程。

首个管理员在 migration 完成后创建，具体命令和容器内执行方式见 [deployment.md](deployment.md)。管理员密码以 Argon2id 哈希持久化，创建过程不写入镜像或配置文件。

## 11. 配置、安全与可观测性

配置优先级：

```text
代码安全默认值 < 数据库运行时设置 < 环境变量强制值/安全上限
```

最低安全要求：

- JSON、上传字节、分页和任务并发有独立资源限制。
- 基因文件上传限定 CSV、TSV、TXT 和 UTF-8 编码，Excel 文件先另存为 CSV。
- 外部程序统一使用参数数组和 registry 解析的 executable 路径。
- 每个任务独立目录，参考资源只读。
- 日志字段采用白名单；目标仅记录数量或脱敏摘要，凭据和秘密字段统一脱敏。
- 外部 gene lookup 默认关闭，仅在部署允许且用户明确授权后使用。

结构化日志公共字段：

```text
timestamp, level, service, request_id, task_id,
stage, duration_ms, error_code, diagnostic_id
```

liveness 判断进程响应；readiness 检查数据库 migration、写目录、必要资源和 Worker heartbeat。深度资源校验由 CLI 或后台触发。

## 12. 测试与门禁

必须覆盖：

- Pydantic/领域校验和 Problem Details。
- 管理员 session、CSRF、停用和登录限速。
- capability token 的任务隔离和日志脱敏。
- 幂等并发、响应丢失、key/checksum 冲突和密钥轮换。
- SQLite migration、短事务、原子领取、lease 和重启恢复。
- 任务状态轮询、页面可见性切换和终态重试。
- Worker 取消、timeout、外部进程失败和 artifact 路径安全。
- API接口契约与前端生成类型无漂移。

合并准入条件：

- ORM 变化必须包含 Alembic migration。
- 后端接口模型、接口契约和前端类型必须同步更新。
- route 仅包含协议转换、授权和应用服务调用。
- 新设置必须定义默认值、安全上限、权限和审计行为。
- 算法输出变化必须包含 profile 版本和 golden 差异说明。

## 13. 后续评审项

以下事项属于后续版本或发布评审，不影响当前 R1 的开发和部署：

1. 自动重试、退避和最大 attempt 策略；当前使用显式手动重试。
2. SSE event-session cookie、事件保留窗口及多任务行为；当前使用状态轮询。
3. 大型结果的 gene/guide 分页、cursor 和服务端排序；当前读取受限完整 artifact。
4. 管理后台修改并发设置后的无重启生效策略；当前设置在 API/Worker 启动时读取。
5. 经过科学评审的 Activity Model、bulge/群体变异脱靶和新增核酸酶。
