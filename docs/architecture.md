# CATIG v2 总体架构

> 状态：Maintained（R1 方案）  
> 架构版本：1.0  
> 关联文档：[文档中心](README.md) · [产品流程](product/design-workflow.md) · [前端架构](frontend.md) · [后端架构](backend.md) · [算法设计](algorithm.md)

## 1. 文档职责

本文定义稳定的系统边界、进程、代码依赖、部署形态、质量目标和演进路径。实现细节由专题文档维护：

| 内容 | 文档 |
| --- | --- |
| 用户流程、页面状态和 UX 验收 | [product/design-workflow.md](product/design-workflow.md) |
| Vue 目录、模块、状态和 UI 工程 | [frontend.md](frontend.md) |
| FastAPI、API、SQLite、Worker、认证和后台 | [backend.md](backend.md) |
| 科学流水线、Profile、复现和金标准 | [algorithm.md](algorithm.md) |
| 难以撤销的关键决策 | [ADR](archive/adr/) |

字段级 API 以后端 Pydantic 模型为源码，并生成机器可读接口契约；Markdown 维护稳定语义和使用约定。

## 2. 核心决策

### 2.1 新建 v2

采用完全独立的 v2：

1. 前端、后端、算法、任务和管理能力全部在 `sgRNA-v2/` 内实现。
2. 运行时依赖范围限定为 `sgRNA-v2/` 内的应用代码、配置和受控资源。
3. 科学规则统一进入版本化 `contexttss-crispr-v2` Profile。
4. 参考资源放在 `sgRNA-v2/reference-data/`，通过 manifest 和 checksum 管理。
5. Git 跟踪 `scripts/data/` 中的下载清单、schema 和小型 fixture；运行资源及其 manifest 由构建脚本生成，以只读方式挂载到项目目录。

### 2.2 模块化单体、进程分离

v2 使用同一个代码库，但运行时分为：

- Nginx。
- Vue SPA。
- FastAPI API。
- Design Worker。
- SQLite。
- 参考资源和任务产物文件系统。

首期部署范围为单机和 Docker Compose，任务调度采用 SQLite 与专用 Worker。

### 2.3 SQLite + 专用 Worker

SQLite 保存任务和业务元数据，长时间科学任务由独立 Worker 执行；API 请求线程负责短操作和任务编排。

大型参考资源、结果、候选表和日志保存在受控文件系统，SQLite 记录其元数据和相对路径。

## 3. 质量目标

优先级：

```text
科学正确性与可复现性
> 数据与访问安全
> 失败可诊断和可恢复
> 可维护性与可测试性
> 用户体验与性能
> 假设性扩展能力
```

必须做到：

- 前后端通过版本化 API 契约通信。
- 展示组件通过 props/emits 与工作区接口交互，HTTP 和业务状态由 Composable、Service 与 Store 管理。
- route 负责协议转换、授权和应用服务调用；SQL、算法和文件路径由对应业务模块管理。
- 算法可由 Worker、CLI 和测试通过同一入口调用。
- 任务可持久化、取消、重试、诊断和崩溃恢复。
- 结果记录规范、算法、资源和产物 checksum。
- 后端同时支持 venv/pip 与 Conda，并共享同一依赖来源。

## 4. 系统上下文

```mermaid
flowchart LR
    User[研究用户] --> Nginx[Nginx]
    Admin[管理员] --> Nginx
    Nginx --> SPA[Vue 3 SPA]
    Nginx --> API[FastAPI]
    API --> DB[(SQLite)]
    API --> Jobs[任务产物]
    Worker[Design Worker] --> DB
    Worker --> Refs[只读参考资源]
    Worker --> Tools[CRISPRitz]
    Worker --> Jobs
```

### 4.1 进程职责

| 进程 | 主要职责 | 职责边界 |
| --- | --- | --- |
| Nginx | SPA、API 代理、安全头、内部文件传输 | 业务授权和科学算法由后端进程负责 |
| Vue SPA | 输入、草稿、交互、展示和 API 适配 | 科学算法与服务端授权由 FastAPI/Worker 负责 |
| FastAPI | 契约、鉴权、用例、任务管理和设置 | 长计算由 Worker 执行，外部命令由受控 adapter 调用 |
| Worker | 领取任务、运行算法、进度、取消和产物 | 公网 HTTP 与管理员会话由 FastAPI 管理 |
| SQLite | 用户、任务、状态、设置、资源和审计元数据 | 大型科学数据和日志正文由文件系统保存 |

### 4.2 主流程

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as FastAPI
    participant D as SQLite
    participant W as Worker

    U->>A: 解析目标、预检和规范校验
    U->>A: 幂等创建任务
    A->>D: 事务保存任务
    A-->>U: 202 + task capability
    W->>D: 原子领取任务
    W->>W: 算法与外部工具
    W->>D: 限频写状态
    U->>A: 状态轮询、结果和文件
```

## 5. 仓库结构

```text
sgRNA-v2/
├── frontend/                  # Vue 3 SPA
├── backend/                   # FastAPI、Worker、算法和CLI
├── contracts/                 # 生成的API接口契约和示例
├── deploy/                    # Nginx、Docker和Compose
│   ├── compose.yml             # 正式部署，引用固定镜像
│   └── compose.build.yml       # 本地开发/联调，源码挂载并构建
├── reference-data/            # 构建生成的参考资源和 manifest，Git 忽略
├── docs/
│   ├── README.md
│   ├── architecture.md
│   ├── product/design-workflow.md
│   ├── frontend.md
│   ├── backend.md
│   ├── algorithm.md
│   └── adr/
├── scripts/
├── .env.example
└── README.md
```

代码级目录：

```text
frontend/src/
├── api/ components/ composables/ i18n/ layouts/
├── router/ services/ stores/ styles/ types/ utils/ views/
└── App.vue / main.ts

backend/app/
├── api/ design/ db/ resources/
├── worker/ cli/ admin/
└── settings.py / main.py
```

`design/` 内部保持轻量的领域模块：`registry.py` 登记产品级模式，
`strategies.py` 实现模式专属目标证据，`components.py` 解析经过批准的算法
组件端口，`activity.py`、`nuclease.py`、`candidates.py` 和 `offtarget.py`
提供当前实现。组件解析是显式的进程内注册，不加载用户提交的 Python 插件。

约束：

- 前端顶层采用标准技术职责目录，并在各职责目录下按业务建立二级目录。
- `views` 负责路由编排，展示组件通过 props/emits 与工作区接口交互。
- `api/generated` 由接口契约生成，通过同步命令更新。
- 后端采用轻量业务模块，当前按 `design`、`tasks`、`resources`、`worker` 和 `api` 组织，管理能力实现时新增 `admin`。
- `design` 的依赖范围限定为领域模型、算法规则与显式资源输入。
- 新业务目录随实际代码和清晰职责边界建立。
- `reference-data/` 保存正式参考数据及生成的 manifest；Git 跟踪下载清单、schema 和小型 fixture，原始与运行数据目录由部署环境管理。
- 任务产物保存在 `runtime/tasks/<task-public-id>/`，由备份与保留策略管理。

## 6. 前端边界

技术栈：Vue 3、TypeScript、Vite、Pinia、VueUse、Vue Router、Vue I18n、Naive UI、Vitest 和 Playwright。

用户端围绕两个工作空间：

- Design Workspace：Experiment、Targets、Strategy & Preflight、Review & Submit。
- Task Workspace：Overview、Results、Gene Detail、QC、Files。

一级入口控制为 Design、Tasks、Admin。草稿使用 `/design/:draftId?step=...`，任务工作区使用 `/tasks/:taskId`。

工作区通过小接口隐藏自动保存、依赖失效、请求组合、幂等、受保护轮询和 DTO 转换。页面流程见产品文档，工程规则见前端文档。

## 7. 后端边界

技术栈：FastAPI、Pydantic、SQLAlchemy、Alembic、SQLite、Typer 和 pytest。

```text
API / CLI / Worker
        ↓
design / tasks / resources / admin
        ↓
db / resources / artifacts
```

模块可以直接协作；`design` 与算法规则通过稳定端口接收 API、数据库和服务器配置所需的数据。接口抽象在存在替换实现或明确测试替身需求时增加。

`pyproject.toml` 是 Python 应用依赖唯一人工维护来源；`environment.yml` 定义 Conda/native 环境，lock 文件通过依赖锁定流程生成。

后端拥有：

- `DesignSpecification` 最终校验。
- 幂等任务创建和匿名 capability token。
- 管理员服务端会话和 CSRF。
- Design Worker 状态机、并发和恢复。
- SQLite、产物和参考资源 registry。
- 管理后台 API、设置和审计。

详细契约集中在 [backend.md](backend.md)，字段级定义由后端模型生成接口契约。

## 8. 算法边界

### 8.1 设计模式优先

设计模式是产品和领域的一级概念，表示用户要完成的实验设计；算法组件是模式内部的可组合实现。用户选择模式，服务端根据已批准的 Profile 解析兼容组件，不直接暴露未经验证的算法组合。

```text
DesignMode
├── target locator / preflight
├── nuclease profile
├── candidate generator
├── activity model
├── off-target engine + specificity model
└── selection policy
```

当前模式：

| 模式 | 目标证据 | 主要策略 |
| --- | --- | --- |
| `CRISPRi` | FANTOM5 TSS | 启动子/TSS 抑制窗口 |
| `CRISPRa` | FANTOM5 TSS | 启动子/TSS 激活窗口 |
| `CRISPR-KO` | GENCODE CDS | 编码区覆盖与外显子风险 |

`app/design/registry.py` 是模式和组件组合的唯一注册入口。每个定义声明参数、证据类型、支持物种、组件 ID 和兼容性；前端 capabilities 只消费这些只读元数据。

流水线启动时先解析批准的 Algorithm Profile，再由 registry 解析出不可变的
`ResolvedDesignComponents`，其中包含
`CandidateGenerator`、`ActivityModel`、`OffTargetEngine`、`SpecificityModel` 和
`SelectionPolicy`。Worker、CLI 和测试都通过同一个 `run_design_pipeline` 入口，
模式策略只依赖这些端口，不直接选择外部工具或模型。这样新增算法只需增加版本化
组件、适配器、测试和 Profile，不需要把条件分支散落到 API、Worker 或前端。

`design.pipeline` 接收不可变规范、解析后的组件和资源句柄，返回结构化结果；
`pipeline_runner` 在同一运行中生成并写出 `ReferenceSnapshot`。HTTP、管理员、
数据库会话和全局配置由调用层转换为显式参数。

首期 Profile：

| Profile | 用途 |
| --- | --- |
| `contexttss-crispr-v2` | 经脱靶和风险汇总后执行最终选择 |

核心不变量：

- v2 最终选择真实使用脱靶结果。
- CRISPRitz 失败映射为明确的工具错误和未知风险状态。
- 相同规范、Profile、资源快照和运行版本可复现。
- 每个候选的生成、过滤、评分、脱靶和选择可追溯。
- 任务结果记录模式和实际解析出的组件 ID；组件实现可以升级，但历史任务仍绑定原始版本。
- 新增模式先实现模式定义和最小金标准，再接入 capabilities；新增算法实现通过对应组件端口接入现有流水线。

## 9. 数据与任务

核心表：

```text
admin_users / admin_sessions
design_preflights / design_tasks / task_artifacts
idempotency_records
system_settings
audit_logs
```

参考资源由 `reference-data/manifests/resources.json` 和 `ReferenceRegistry` 管理，算法模式由代码中的 `MODE_REGISTRY` 管理；两者都不是运行时可编辑的业务表。

文件边界：

```text
reference-data/                 只读、manifest管理
runtime/
├── app.db
└── tasks/<task-public-id>/     每任务隔离
```

任务对外状态：

```text
queued → running → completed
                ↘ failed
running → cancelling → cancelled
异常中断 → interrupted → queued 或 failed
```

Worker 使用短事务、原子领取、lease 和 heartbeat。SQLite 开启 WAL 和 busy timeout；任务运行阶段仅在状态变更与心跳时开启短事务。

## 10. 管理后台与配置

后台使用独立路由和布局，权限全部由 FastAPI 强制。首期包括：

- Dashboard。
- 任务查看、取消、失败/中断任务重试和诊断。
- 并发、线程、队列、超时和保留期设置。
- 参考资源和算法 Profile 状态。
- 审计日志和管理员管理。

配置优先级：

```text
代码安全默认值 < 数据库运行时设置 < 环境变量强制值/安全上限
```

秘密、服务器路径和硬性上限由环境变量或部署配置提供；普通系统设置仅保存允许运行时调整的公开值。

## 11. 部署、安全与运维

### 11.1 Nginx

- hash 静态资源使用长缓存，`index.html` 使用重新验证或短 TTL。
- `/api/` 代理 FastAPI。
- 任务状态当前通过短周期 API 轮询；未来若增加 SSE，再为事件路由关闭 buffering/cache 并设置长连接超时。
- 受保护产物统一通过后端授权后的 `X-Accel-Redirect` 传输。
- SPA 的未匹配前端路由统一回退到 `index.html`。

### 11.2 Compose

```text
nginx: frontend dist + reverse proxy
api: FastAPI + app.db/jobs volume
worker: same backend image + references/jobs volume + CRISPRitz
```

SQLite 和任务目录需要可靠的本地锁和原子 rename 语义。

### 11.3 最低安全线

- 所有输入、上传、分页、队列和外部进程有上限。
- 任务目录隔离，参考资源只读，下载验证 resolved path。
- 外部命令统一使用参数数组和 registry 解析的 executable 路径。
- 日志隐藏密码、token、cookie、Authorization 和完整目标列表。
- 外部 gene lookup 默认关闭并需要用户显式授权。
- 管理操作写审计日志。

### 11.4 可观测性

结构化日志统一 request ID、task ID、stage、duration、error code 和 diagnostic ID。readiness 检查数据库、目录、必要资源和 Worker heartbeat；深度资源校验由 CLI/后台触发。

## 12. 测试门禁

| 层级 | 重点 |
| --- | --- |
| 前端 | 工作区接口、组件状态、可访问性和 E2E |
| API | 契约、权限、幂等、状态轮询、分页和上传限制 |
| Repository | migration、事务、原子领取和 lease |
| Worker | 进度、取消、超时、崩溃和恢复 |
| 算法 | 坐标/序列性质、adapter、golden 和慢速全量回归 |
| 部署 | Nginx、下载、备份和升级冒烟 |

合并准入条件：

- 后端接口模型、接口契约和前端类型同步更新。
- ORM 变化包含对应 migration。
- 算法结果变化包含 Profile 版本和 golden 差异说明。
- 新设置定义默认值、安全上限、权限和审计行为。
- 新能力在后端 registry 通过可用性校验后由 capabilities 暴露。

## 13. 实施路径

```text
A. 建立独立资源目录、manifest、契约和安全边界
B. 建立前后端骨架、CI、API契约和两种Python环境
C. 打通真实任务、结果和产物鉴权闭环
D. 实现模块化算法adapter和v2 Profile
E. 完成科学、故障、性能和可复现性验证
F. 完成部署演练后发布
```

## 14. 完成定义

- 前后端只有一份机器可读 `DesignSpecification`。
- v2 Profile 通过批准的 golden、故障和可复现性测试。
- Worker 支持并发、取消、超时和恢复。
- 幂等、capability、管理员会话和任务轮询失败场景通过测试。
- 任务记录 exact Profile、ReferenceSnapshot 和 artifact checksum。
- 完整结果仅在 CRISPRitz 与必需科学阶段成功后发布。
- 前端通过 typecheck、单测、E2E、构建和可访问性检查。
- 后端在 venv/pip 与 Conda 中运行同一关键测试集。
- Nginx 支持 SPA、API、安全头和鉴权下载。
- API契约、migration、算法版本和文档检查进入 CI。
