# Vivo-sgRNA v2 历史实施计划

> 状态：Archived（历史记录，不作为当前实施状态）  
> 最后更新：2026-09-04
> 当前里程碑：M6 部署与运维
> 当前发布目标：R1 v2 可用版

## 1. 文档职责

本文档是开发顺序和进度的唯一入口，维护里程碑、依赖、任务状态、交付物和验收门槛。具体技术规则由专题文档维护：

| 内容 | 唯一事实来源 |
| --- | --- |
| 系统、进程和部署边界 | [architecture.md](../architecture.md) |
| 页面和任务提交流程 | [product/design-workflow.md](../product/design-workflow.md) |
| Vue 工程与交互实现 | [frontend.md](../frontend.md) |
| API、SQLite、Worker、认证和管理后台 | [backend.md](../backend.md) |
| 算法、Profile、资源快照和产物 | [algorithm.md](../algorithm.md) |
| 字段级请求和响应 | 后端 Pydantic 模型和生成的 `contracts/api-contract.json` |

如果实施任务与专题规范冲突，先统一规范再继续编码。

## 2. 实施原则

- `sgRNA-v2/` 必须能够独立开发、测试、部署和备份。
- 运行时代码的依赖范围限定为 `sgRNA-v2/` 内的源码、配置和受控资源。
- 所有正式资源位于 `reference-data/`；Git 跟踪 manifest、schema 和小型 fixture，大型文件由部署系统管理。
- API 与 Worker 分进程；HTTP 请求线程执行短操作，长任务由 Worker 执行。
- 每个可提交能力必须接入真实资源和真实科学流水线；capabilities 仅声明已通过可用性校验的模式。
- 科学行为由不可变、版本化 `vivo-sgrna-v2` Profile 固定。
- 任务在实现、测试、生成物和必要文档均通过后勾选。

每次开发循环：

```text
选择当前里程碑中的一个任务
→ 阅读对应专题规范
→ 实现最小闭环
→ 运行静态检查和测试
→ 核对API契约/Profile/migration变化
→ 满足验收后勾选
```

## 3. 发布路线

| 发布 | 里程碑 | 对外能力 |
| --- | --- | --- |
| R0 工程闭环 | M0–M2 | 任务可提交、执行、恢复、查看和鉴权下载 |
| R1 v2 可用版 | M3–M4 | 真实算法、完整用户端、管理员与任务设置 |
| R2 科学批准版 | M5 | Golden、故障、可复现性和性能门禁通过 |
| R3 可部署版 | M6–M7 | 安装、Nginx、备份、恢复、安全和上线验收 |

依赖顺序：

```text
M0 资源与契约
  → M1 工程骨架
  → M2 任务纵向切片
  → M3 真实算法流水线
  → M4 用户端与管理后台
  → M5 科学与质量验证
  → M6 部署运维
  → M7 发布验收
```

## 4. M0：独立资源与核心契约

目标：固定 v2 的项目边界、资源入口和跨端科学输入。

### 4.1 独立项目与资源

- [x] 接受“完全独立 v2”架构决策。
- [x] 建立 `reference-data/` 标准目录。
- [x] 将 human/mouse 基因组、GENCODE、FANTOM5、liftover 和 CRISPRitz 复制到 v2。
- [x] 排除缓存、SQLite WAL/SHM、空数据库和系统文件。
- [x] 建立资源 manifest schema 和第一版 `resources.json`。
- [x] 大型资源通过目录内 `.gitignore` 排除，manifest 保持可跟踪。
- [x] 完成 manifest 中 pending 文件和目录的完整 checksum。
- [x] 实现资源 manifest 校验 CLI 和最小 fixture 测试。

资源 registry 仅接受相对 `reference-data/` 的受控路径，并通过 manifest 显式解析版本。

### 4.2 DesignSpecification 与 API 基线

- [x] 冻结 `DesignSpecification` 的 Pydantic 模型。
- [x] 冻结 species、assembly、mode、nuclease、Profile 的组合约束。
- [x] 冻结 target resolution、TSS/CDS strategy 和 warning acknowledgement。
- [x] 冻结 preflight ID、input checksum、依赖和过期规则。
- [x] 冻结任务状态基础契约和 Problem Details envelope。
- [x] 冻结幂等提交与匿名 task capability token 契约。
- [x] 冻结匿名任务取消权限、状态转换和错误码。
- [ ] 冻结重试、删除权限与完整错误码集合。
- [ ] 冻结 SSE event-session、多任务和轮询降级规则。
- [x] 生成第一版 `contracts/api-contract.json` 并生成前端类型。
- [ ] 完成接口契约跨端评审和 drift 自动检查。

完成条件：资源入口与跨端输入唯一、机器可读，并可在 `sgRNA-v2/` 内独立解析。

## 5. M1：前后端工程骨架

目标：建立可运行、可测试的 Vue、FastAPI 和 Worker 工程。

### 5.1 后端

- [x] 建立 `backend/pyproject.toml`，作为唯一人工维护 Python 依赖源。
- [x] 建立 `app/api/design/db/resources/worker/cli` 轻量业务目录。
- [x] 实现 FastAPI application factory、settings 和 Problem Details。
- [x] 配置 SQLAlchemy 2.x、SQLite WAL、`busy_timeout` 和 Alembic。
- [x] 建立 API 与 Design Worker 独立启动入口。
- [x] 提供 venv/pip 与 Conda 环境创建和关键测试命令。
- [x] 建立 design 依赖范围限定为领域模型与稳定端口的边界测试。

### 5.2 前端

- [x] 建立 Vue 3 + TypeScript + Vite 应用。
- [x] 接入 Pinia、Vue Router、VueUse、Vue I18n 和 Naive UI。
- [x] 按 `views/components/composables/services/stores/api` 建立标准目录。
- [x] 建立 Design Token、主题、布局、错误边界和中英文资源。
- [x] 从 API 接口契约生成前端类型，并通过生成命令更新 `api/generated`。

### 5.3 工程门禁

- [x] 前端 typecheck、lint、unit test 和 production build 通过。
- [x] 后端 Ruff、mypy、pytest 和 migration smoke test 通过。
- [x] API contract drift 和前端生成类型 drift 检查通过。
- [ ] Markdown 链接自动检查通过。
- [x] 基础测试使用小型 fixture，全量资源验证作为显式慢速测试运行。

完成条件：全新开发环境能启动前端、API 和 Worker，基础检查一次通过。

## 6. M2：任务纵向切片

目标：固定任务、权限、Worker 和前端恢复链路，为真实算法提供稳定执行边界。

### 6.1 后端闭环

- [x] 实现 preflight、任务和幂等记录表。
- [ ] 实现管理员、会话、事件、设置、资源和审计表。
- [x] 实现任务产物表和 migration。
- [x] 实现 migration 升级、回退和空库启动测试。
- [x] 实现 capabilities、真实 preflight 和任务校验接口。
- [x] 实现本地 GENCODE 精确 gene resolve。
- [x] 实现真实 TSS/CDS preflight。
- [x] 实现任务创建的事务性幂等语义。
- [x] 实现匿名 task token hash、权限隔离和日志脱敏边界。
- [x] 实现 Dispatcher 原子领取、lease、heartbeat 和过期任务转 interrupted。
- [ ] 实现 interrupted 的自动重试上限与重新排队策略。
- [x] 每个任务使用独立受控子进程执行版本化 Runner。
- [x] 实现单任务 timeout 与进程组终止。
- [x] 实现运行时并发上限。
- [x] 实现排队任务立即取消、运行任务安全终止和取消状态持久化。
- [x] 实现鉴权 task snapshot 与进度持久化。
- [ ] 实现 event-session 与 SSE；保留已完成的轮询降级。
- [x] 实现原子产物写入、checksum 和鉴权下载。

### 6.2 前端闭环

- [x] 实现按 `draftId` 隔离的 IndexedDB 草稿与防抖保存状态。
- [x] 实现接口契约类型化的 preflight、提交和 task snapshot 服务。
- [x] 实现 Experiment、Targets、Strategy & Preflight、Review & Submit 的真实闭环。
- [x] Review 与提交使用同一 `DesignSpecification` builder。
- [x] 实现 task capability token 与任务历史的 IndexedDB 存储。
- [x] 实现跨浏览器任务访问链接、Fragment 凭据导入与地址栏清理。
- [x] 实现 Task Workspace 的进度、刷新恢复、可见性降级轮询和终态。
- [x] 实现取消确认、请求状态、失败反馈和安全终止等待状态。
- [x] 实现真实 Results、QC、Files 和鉴权下载。
- [ ] 覆盖刷新恢复、多标签冲突、依赖失效和错误态。

### 6.3 验收

- [x] E2E 完成“preflight → 提交 → Worker → 完成 → 结果 → 鉴权下载”；浏览器草稿与 review 已通过独立链路测试。
- [x] 响应丢失场景通过原幂等 key 恢复到同一任务。
- [x] 任务读取必须通过对应 task token 授权。
- [x] 任务文件读取必须通过对应 task token 授权。
- [ ] API 或 Worker 重启后任务可恢复，并保持单次执行语义。
- [x] 运行中取消和 timeout 场景通过 Worker 集成测试。
- [ ] SSE 过期场景通过集成测试。

完成条件：R0 可演示，任务执行和产物边界可由真实算法直接使用。

## 7. M3：真实 v2 算法流水线

目标：实现模块化、可扩展、可取消和可复现的科学计算。

### 7.1 资源 Adapter

- [x] 实现 Resource Registry、readiness 和不可变 `ReferenceSnapshot`。
- [x] 实现 FASTA、GENCODE、FANTOM5 和 context Adapter。
- [x] 实现 CRISPRitz Adapter：参数数组、batch、timeout、取消和输出上限。
- [x] 固定 CFD 参数 checksum 和评分向量测试。

### 7.2 流水线

- [x] 实现输入校验、target resolution 和坐标规范。
- [x] 实现 CRISPRi/a context、TSS 和窗口策略。
- [x] 实现 KO transcript/CDS 和 target region 策略。
- [x] 实现双链 PAM 枚举、稳定 candidate ID 和 cut site。
- [x] 实现版本化过滤、activity scorer 和有界 shortlist。
- [x] 对 shortlist 完成脱靶和 CFD 后再执行最终选择。
- [x] 输出 selected/rejected/backup 及稳定原因。
- [x] 实现 observer、阶段进度、取消检查和安全 finding。
- [x] 实现 JSON、CSV、QC、manifest 和 artifact checksum。

完成条件：API、Worker、CLI 和测试调用同一 `design.pipeline` 入口；完整结果仅在 CRISPRitz 与必需科学阶段成功后产生。

## 8. M4：完整用户端与管理后台

### 8.1 用户端

- [x] 完成首页、设计向导、本地任务历史、Task Workspace 和结果详情。
- [x] 以浏览器本地任务记录作为默认恢复入口，并提供单任务安全访问链接用于用户主动跨浏览器迁移。
- [x] 完成 overview、gene、guide、off-target、QC 和 files 信息层级。
- [x] 对 blocker、warning、partial、failed 和 limitation 提供可操作反馈。
- [x] 完成中英文、键盘焦点、语义状态、减少动态效果和响应式布局。
- [x] 结果按靶点分页；页面仅呈现最终 Guide 和高风险脱靶摘要，完整候选与原始命中通过鉴权文件下载。

### 8.2 管理端

- [x] 实现管理员 CLI 创建、Argon2id 密码哈希、opaque session、CSRF 和失败锁定保护。
- [x] 实现 Dashboard、Tasks、Settings、Resources、Algorithms、Audit、Administrators。
- [x] 实现任务筛选、诊断、取消，以及小型文本产物预览和完整产物下载。
- [x] 设置页展示 configured、effective、source、safe limit 和 restart required。
- [x] 最大并发任务数、算法线程数和任务超时变更进入审计，并在 Worker 重启时生效。

完成条件：R1 可独立使用，用户和管理员通过产品界面与管理命令完成日常操作。

## 9. M5：科学与质量验证

当前按“可复现性基线 → 科学边界 → 外部工具故障 → 性能门禁”的顺序推进。首个纵向切片已落地在 `backend/tests/test_reproducibility.py`，使用现有小型 human fixture 验证相同输入下结果对象、QC、产物顺序和文件 checksum 一致。

- [x] 完成首个可执行纵向切片：固定 Specification、Profile、ReferenceRelease 的结果可复现性基线。
- [x] 建立覆盖 human/mouse、CRISPRi/a/KO、正负链和多 TSS 的 golden。
- [x] 覆盖无 active TSS/CDS、quota 不足、额外完全匹配和高 CFD 风险。
- [x] 覆盖 CRISPRitz 空输出、损坏、截断、timeout、失败和取消。
- [x] 验证候选顺序、tie-breaker、产物列和 checksum 的确定性。
- [x] 在 run manifest 中绑定 Specification、Profile 和 ReferenceSnapshot，并验证运行身份 checksum 可审计。
- [x] 建立小型 fixture 的候选生成性能基线和输出体积保护。
- [ ] 完成算法正确性、限制说明、内存、CPU、磁盘和耗时评审。
- [x] 冻结 Profile 的 ID、语义版本、支持模式、核心参数和输出 schema；生产资源性能结果作为部署验收证据归档。

完成条件：R2 通过科学、工程、安全和性能评审。

## 10. M6：部署与运维

- [x] 提供 venv/pip 与 Conda 安装、升级和验证脚本。
- [x] 实现 Nginx SPA、API、SSE、安全头和鉴权下载配置。
- [x] 完成 FastAPI、Worker、SQLite、runtime 和 reference-data 部署边界。
- [x] 提供 `.env.example`，秘密统一从部署环境注入。
- [x] 实现 liveness、readiness、Worker heartbeat 和磁盘健康状态。
- [x] 提供 SQLite、artifact、resource manifest 的备份和恢复脚本。
- [x] 实现任务/产物保留与安全清理。
- [ ] 完成负载、磁盘不足和外部工具故障测试。
- [x] 补充 development、deployment 和 operations 文档。
- [x] 补充 security 文档。

完成条件：空机器安装、升级、回退、备份和恢复均有可重复步骤。

## 11. M7：发布验收

- [ ] 运行完整单元、集成、E2E、算法、故障和部署测试。
- [ ] 审核 API 契约、migration、Profile、资源和产物 schema。
- [ ] 检查 Git 跟踪范围仅包含源码、配置模板、manifest、schema 和小型 fixture。
- [ ] 审核资源 checksum、磁盘容量、Worker 并发和超时配置。
- [ ] 发布说明列出算法版本、资源版本、限制和升级步骤。
- [ ] 完成生产部署和回退演练。

完成条件：R3 所有门禁通过，产品、工程和科学负责人共同批准上线。

## 12. 当前状态与阻塞

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| 架构与专题设计 | 已完成草案 | 核心专题和四个 ADR 已建立 |
| 独立资源目录 | 已完成 | 资源已通过写时复制放入 v2，源文件未修改 |
| 资源 manifest | 已完成 | 6 项正式资源均已固定完整 checksum，并通过 deep complete 校验 |
| DesignSpecification/API契约 | 进行中 | Specification、任务状态、幂等提交、匿名任务访问、取消、结果、QC 与产物契约已生成；重试、删除和 SSE 待冻结 |
| M1 工程骨架 | 已完成 | API 与 Worker 可独立启动，前后端基础门禁已通过 |
| M2 任务纵向切片 | 进行中 | 浏览器已贯通草稿、解析、预检、提交、Worker、轮询、刷新恢复、跨浏览器任务导入与用户取消；SSE、重启恢复、多标签冲突待完成 |
| M3 真实算法流水线 | 已完成 | human/mouse 的 CRISPRi/a/KO、ReferenceSnapshot、CRISPRitz/CFD、selected/backup、QC 与完整产物已贯通；科学 golden 在 M5 完成 |
| M4 完整用户端与管理后台 | 已完成 | 用户端结果、文件预览、任务历史，以及管理员登录、任务管理、设置、资源、算法、审计和大屏布局已通过现有门禁 |
| M5 科学与质量验证 | 进行中 | golden、边界、外部工具故障、小型性能基线和 run manifest 运行身份已建立；全量资源性能评审仍需在部署机完成 |
| M6–M7 部署与发布验收 | 进行中 | M6 安装、Nginx、健康检查、备份恢复、保留策略和运维文档已落地；负载/故障演练与 M7 发布门禁待完成 |
| 当前硬阻塞 | 无 | 在部署机执行全量资源性能评审，并完成负载、磁盘不足和外部工具故障演练 |

普通待办留在对应里程碑；本节记录真正阻止当前里程碑继续的问题。
