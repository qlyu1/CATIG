# CATIG v2 前端架构

> 状态：Maintained（R1 范围已实现）  
> 技术栈：Vue 3、TypeScript、Vite、Vue Router、Pinia、VueUse、Vue I18n、Naive UI  
> 关联文档：[总体架构](architecture.md) · [产品流程](product/design-workflow.md) · [后端架构](backend.md)

## 1. 目标

前端围绕两个稳定工作空间组织：

- `DesignWorkspace`：草稿、目标解析、预检、评审和提交。
- `TaskWorkspace`：任务跟踪、基因结果、QC、按需加载的基因详情和导出。
- `AdminWorkspace`：管理员会话、运行概览、任务运维、Worker 设置、资源、算法和审计。
- 结果页采用基因汇总表，服务端分页和筛选；基因详情抽屉按需加载该基因的 Stage A 候选池（当前最多 40 条），包括 QC 未通过项，复用 TSS/CDS 和脱靶证据组件。
- `TaskGeneDetail` 管理 TSS、候选状态筛选、20 条分页与焦点；`TaskGuidePositionPlot` 用 Vue 管理 SVG，展示相对 TSS 的 spacer 中心、窗口和候选状态；`guideEvidence` 提供共同的状态判定与位置布局。图和表共用同一结果，单次只渲染打开基因的图。
- 图表支持点击/键盘定位并同步表格分页。多个 TSS 分开切换；纵向错开仅解决标记重叠，不表示评分。KO 保留 CDS 表格，不绘制 TSS 图。手机宽度重新计算刻度和排布，表格局部横向滚动；不增加动画、缩放工具或图形库依赖。
- QC 通过与最终入选分开显示，CFD/MIT 使用各自真实评分；旧结果中缺少的分数显示空值。导出和质量检查复用服务端决策，不在前端重新选择 Guide。
- 单基因详情按 TSS 证据、统一筛选条、位置图、候选表排列。筛选条兼作状态图例，同时控制图与表；图仍使用当前 TSS 的完整候选池计算坐标、避让布局和高度，筛选仅改变可见点，分页仅作用于表格。调控模式主表展示选择/QC、Spacer、相对 TSS 位置、窗口、CFD、MIT、额外完全匹配位点、位置 bin 和决策原因；KO 使用 CDS 位置并省略 TSS 窗口与 bin 列。行内按钮按需展开候选元数据和脱靶证据，同一时间仅渲染一条详情；切换基因或移出当前页时收起。坐标、GC、综合分数及完整审计代码归入详情，展开复用已加载结果。
- `useResultBrowser` 管理搜索防抖、请求取消、过期响应隔离和 CSV 下载；首次加载仅请求统计、QC 和当前页摘要。任务或访问凭据变化、关闭详情及离开页面时使对应请求失效。
- 标题栏集中导出基因汇总 CSV、Guide 明细 CSV（可包含备用序列）与完整 ZIP。导出独立于当前表格筛选，并具有独立加载和错误状态。ZIP 包含全部已登记结果产物及中英文 `README.md`；候选审计表随结果发布，CRISPRitz 原始命中和日志仅在登记发布时纳入，具体范围以包内清单为准。

产品文档定义页面行为；本文规定 Vue 实现方式和工程边界。

## 2. 技术选型

| 类别 | 选择 | 用途 |
| --- | --- | --- |
| 框架 | Vue 3 + TypeScript | `<script setup lang="ts">` |
| 构建 | Vite | 开发和生产构建 |
| 路由 | Vue Router | 嵌套路由、守卫和懒加载 |
| 状态 | Pinia | 真正跨视图的状态 |
| 工具 | VueUse | 网络、媒体查询、存储和生命周期 |
| 国际化 | Vue I18n | `zh-CN`、`en-US` |
| UI | Naive UI | 基础交互和主题能力 |
| API | 生成的接口类型 + 手写类型安全 service | 传输契约 |
| 测试 | Vitest、Vue Test Utils、Playwright | 单元、组件和 E2E |

首期采用显式 import，组件和依赖来源在文件内可直接追踪。

## 3. 标准目录

```text
frontend/src/
├── api/
│   ├── generated/              # 接口契约生成物，通过命令同步
│   └── http.ts                 # HTTP、请求头和错误解码
├── components/
│   ├── common/
│   ├── admin/
│   ├── design/
│   ├── home/
│   ├── layout/
│   └── tasks/
├── composables/                # 少量流程先保持扁平
├── i18n/
│   └── locales/
├── layouts/
├── router/
├── services/                   # 按后端用例命名的类型化服务
├── stores/
├── styles/
├── types/
├── views/
│   ├── admin/
│   ├── design/
│   ├── home/
│   └── tasks/
├── App.vue
└── main.ts
```

顶层采用标准技术职责目录。二级目录在同类文件形成多个明确业务模块后建立；当前 `composables/` 和 `services/` 保持扁平结构。

## 4. 依赖方向

```text
views → layouts / components / composables / stores
composables → services / stores / utils
services → api / types / utils
components → types / base / common components
```

规则：

- View 对应 URL，负责页面编排。
- Component 仅通过 typed props/emits 交互；路由、状态、HTTP 和环境配置由 View、Composable 与 Service 负责。
- Composable 拥有流程、生命周期、取消、重试和局部业务状态。
- Service 封装后端用例、DTO 转换和传输错误，依赖范围限定为 `api`、`types` 和工具模块。
- Store 保存跨路由或需要恢复的状态；endpoint 调用由 Service 集中管理。
- `api/generated` 位于依赖图底层，由接口契约单向生成。
- component、composable、store 和 service 仅在形成独立职责或复用边界时新增；一次性转发逻辑直接合并到调用层。

当前 Design Workspace 将草稿按 `draftId` 保存到 IndexedDB，500 ms 防抖写入并显示保存状态；任务 access token 与 task ID 保存到独立 object store。Review 和提交读取同一个 computed `DesignSpecification`。Task Workspace 从 IndexedDB 取得 token，通过 Authorization header 查询 snapshot，并在页面可见且任务未终止时使用 10 秒轮询。Admin Workspace 使用独立 Pinia 会话状态、路由守卫和携带凭据的管理 Service；CSRF token 仅用于管理写请求。

## 5. 深模块接口

页面通过稳定工作区接口访问流程能力，endpoint、缓存和恢复细节由接口内部封装：

```ts
interface DesignWorkspace {
  readonly snapshot: Readonly<DesignWorkspaceSnapshot>
  updateExperiment(input: ExperimentInput): void
  updateTargets(input: TargetInput): void
  resolveTargets(): Promise<void>
  runPreflight(): Promise<void>
  submit(): Promise<AcceptedTask>
}

interface TaskWorkspace {
  readonly summary: Readonly<TaskSummary>
  refresh(): Promise<void>
  cancel(): Promise<void>
  retry(): Promise<void>
  loadResults(): Promise<void>
}
```

接口内部封装自动保存、版本冲突、依赖失效、checksum、预检缓存、幂等 key、task token、受保护轮询和 DTO 转换。

Wrapper 的创建条件是能够集中多个调用者共享的复杂度；一次性浅层包装合并到调用层。

## 6. 路由与布局

```text
/
/design/new
/design/:draftId?step=experiment|targets|strategy|review
/tasks
/tasks/:taskId
/admin/login
/admin/*
```

布局：

- `PublicLayout`：公共导航和页脚。
- `DesignWorkspaceView`：保存状态、stepper、问题摘要和动作栏由设计工作区视图及其组件组合提供。
- `TaskWorkspaceView`：任务摘要、状态轮询和结果二级导航由任务工作区视图及其组件组合提供。
- `AdminLayout`：后台导航和高密度信息。
- 登录、404 和严重错误使用路由级视图处理，不单独引入空布局组件。

设计步骤用 query 保留刷新/历史能力，但合法步骤由工作区状态决定。管理路由守卫只改善体验，后端权限是权威。

## 7. View、Component 与状态

### 7.1 View

View 可以：

- 读取路由参数。
- 初始化工作区 composable。
- 组装页面和处理导航。
- 将状态映射为展示组件 props。

以下职责由 Composable、Service 或 Worker 承担：

- 拼装复杂 API payload。
- 解析上传格式。
- 手写重连/轮询状态机。
- 直接处理大型结果数据。

基因输入支持标准名称、别名及本地 HGNC / MGI 索引收录的 Ensembl、UniProt、RefSeq、NCBI Gene、HGNC、MGI 和人类 UCSC ID。手动输入点击“识别”后一次提交 JSON；CSV、TSV、TXT 文件（最大 2 MB）选择后立即以原始字节上传。两者由 `services/genes.ts` 调用 `POST /api/v1/genes/identify`，接收 NDJSON 事件；文件解析、本地匹配与分批处理统一由后端执行。基因总数没有固定上限，capabilities 的 `max_targets=null`，请求体仍有独立字节上限。

后端解析成功后先返回 `inputs`，前端立即展示待识别表格；随后按索引应用 `results` 并更新本地识别进度，`complete` 确认本次请求完整结束。45 秒无数据中断连接。文件内容保留在结果列表，不填入文本框；手动输入与追加上传按输入 ID 去重，来源及原始行号随条目保存。结果更新按 100 ms 合并，进行中的结果保存在浅响应状态，结束或取消时再写入草稿。

`TargetResolutionTable` 默认每页 20 项，可选 10/20/50，流式更新保持输入顺序及当前页。支持“全部 / 已识别 / 未识别 / 识别异常”筛选；重试仅处理异常项，未找到、歧义和注释未收录项由用户核对输入。清空列表需确认。匹配基因列展示官方名称；当前注释未收录时保留名称并标记“注释未收录”，候选为空。纠正建议、失败原因与错误码通过支持悬停及键盘聚焦的 tooltip 展示。

完成识别后，下一步使用唯一匹配的基因，并按 gene ID 去重；歧义、未找到、无效及异常条目保留在草稿中，自动排除出设计输入。至少一个基因可用且新增手动输入已处理时可继续；识别运行期间暂停前进。取消或断线保留已有结果，未完成条目通过“继续识别”单独处理，也可显式选择“使用已识别结果继续”。修改物种会使所有已有匹配失效。设计可行性检查及提交规则仍独立生效。浏览器只访问本项目 API，识别服务使用本地数据。

### 7.2 Component

配置检查的结果按“结论与数量 → 问题与提示 → 靶点证据表格”展示。同类提示按严重级别及代码合并，并标注出现次数，确认项按提示种类计数。`PreflightTargetTable` 默认每页 20 个基因，支持 20/50/100 分页、名称与 Ensembl ID 搜索，以及受阻、通用注释回退、已就绪筛选。表格展示基因、证据来源、已选与检测数量、状态、受阻或回退原因，小屏幕可横向滚动；分页只影响展示，全部基因仍参与检查。检查期间显示目标数量及加载状态，暂时隐藏旧结论；结果以不可变数据保存，避免大列表的深层响应式遍历。

展示组件必须覆盖 loading、empty、partial、warning、error、disabled 和 success 等真实状态。业务动作通过 `resolve`、`retry`、`cancel`、`confirm-mapping` 等事件表达，网络请求由上层 Composable 调度。

### 7.3 Pinia 与局部状态

适合 Pinia：

- 当前活动草稿工作副本。
- 管理员轻量会话状态。
- task ID 与本地凭据索引。
- 语言与主题偏好。

以下状态使用组件或 Composable 局部状态：

- 对话框开关、单页分页和表格临时排序。
- 大型候选结果。
- 单个输入控件的中间值。
- 所有 API 响应的全局镜像。

## 8. 草稿与浏览器存储

- IndexedDB 保存带 schema version 的草稿、任务 ID 和允许持久化的 task token。
- Task Workspace 可生成单任务访问链接；token 仅放入 URL Fragment，新浏览器读取后通过 API 校验，校验通过即写入 IndexedDB，并从地址栏移除 Fragment。
- 任务访问链接复制兼容安全上下文 Clipboard API 与局域网 HTTP 降级路径；浏览器仍限制复制时展示可选择的完整链接。
- Pinia 保存活动工作副本。
- 多标签编辑采用最后写入胜出策略：同一草稿在多个标签页同时保存时，以最后一次成功写入 IndexedDB 的快照为准。协同编辑需要版本号和显式冲突处理方案。
- 自动保存防抖，UI 显示 Saving、Saved、Save failed。
- 浏览器持久存储范围限定为 ID、checksum 和摘要；大型预检与结果按需从服务端读取。
- 私密会话可关闭 token 持久化，并明确关闭页面后的后果。
- 草稿 schema 变化使用显式迁移，无法迁移时允许导出旧 JSON。

## 9. API、提交与实时状态

### 9.1 Client

底层 client 统一：

- base URL、JSON 和 request ID。
- 管理员 CSRF。
- `Authorization: Task`。
- Problem Details 解码。
- AbortSignal 和超时。

搜索取消旧请求，大列表服务端分页/排序。`DesignSpecification` 由单一 builder 生成，Review 和提交使用同一对象。

### 9.2 幂等提交

- 提交前生成并持久化 idempotency key。
- 提交时冻结规范，禁用会改变规范的控件。
- 成功后先保存 task ID/token，再导航。
- Review 步骤支持填写可选通知邮箱；邮箱随不可变任务规范提交，不进入浏览器任务凭据存储。
- 超时或响应丢失时复用原幂等 key 重试；确认提交不存在后才生成新 key。

### 9.3 任务状态更新

- Task Workspace 使用 task token 保护的 snapshot 接口获取状态。
- 页面可见且任务未进入终态时，以 10 秒间隔轮询；页面隐藏或任务终止后暂停轮询。
- 手动刷新和网络错误会显示可恢复提示，不覆盖本地任务凭据。
- 进度区域分为任务总览与当前处理两个区域：总览显示当前阶段，以及跨阶段保留的候选阶段已处理基因、已有脱靶评分基因、结果已整理基因数量；当前处理突出基因名称及本阶段序号，并以步骤状态显示真实执行情况。小屏上下排列。任务列表和管理页使用阶段名称表达任务进度。
- 脱靶阶段的当前处理区切换为批次视图，展示实际轮次、序列数量及搜索、评分、筛选步骤。步骤由服务端 `gene_step` 或批次 `phase` 驱动，任务失败、中断、取消时停止显示“处理中”。已处理基因与当前处理基因使用不同标签。
- 搜索步骤下显示工具实际报告的参考序列与本轮搜索耗时。耗时使用服务端搜索开始时间和 snapshot 更新时间计算，随 10 秒轮询更新，停止后固定在最后状态；缺失搜索信息时保留普通步骤展示。该信息不推算完成百分比或剩余时间。
- 运行动效限于当前步骤图标；步骤切换及基因、参考序列变化使用短暂过渡，计数和时间直接更新。任务停止、刷新失败、进度区不可见或系统启用减少动态效果时，界面保留静态状态标识。
- `useTaskProgress` 派生指标和步骤状态，`TaskProgressDetails` 负责当前处理展示；两者仅使用固定大小 snapshot，与基因列表长度无关。脱靶计数表示候选池已全部评分的基因数 / 有可评估候选的基因数；批次显示当前/总批次、累计评分/去重序列总数。全局选择单独表示，不混入每批搜索步骤。指标定义通过 tooltip 提供，缺少计数时显示阶段状态。运行页面使用真实计数而非阶段权重百分比。
- 总览以“候选生成、脱靶评估、结果整理”标识阶段，计数分别注明“已处理、已有评分、已整理”及基因单位；高亮由实际执行阶段驱动。进度区域展示服务端状态更新时间（精确到秒），该时间表示任务状态记录更新，不表示新的计算结果。失败、中断或取消后，保留的当前处理信息使用停止时的基因、评估轮次或步骤标题；已处理基因仍使用“最近处理”。
- 任务状态采用受保护的短周期轮询；后续若部署规模和实时性有明确需求，可增加 SSE，并单独定义事件会话、重连、保留窗口和授权边界。

## 10. 类型、错误和国际化

- 接口契约生成 DTO；前端领域类型和 ViewModel 独立存在。
- DTO、领域类型和 ViewModel 必须覆盖全部业务字段；类型逃逸需要在代码评审中说明边界。
- enum 保存后端稳定值，由 i18n 提供显示文本。
- 科学数值保持原值，格式化集中在展示层。
- 错误交互由 stable code/path/meta 驱动；后端自由文本仅用于受保护诊断。
- field error 靠近控件，workspace error 放问题摘要，未知错误显示 request/diagnostic ID。

这里的“生成”指确定性的代码生成流程：

```text
人工审核的Pydantic模型和FastAPI路由
  → FastAPI导出 contracts/api-contract.json
  → 类型转换工具生成 api/generated/contract.ts
```

`contract.ts` 为 TypeScript 提供字段名称和类型，例如 `mode` 的枚举范围以及 `guides_per_gene` 的数字类型。任务值来自用户输入，科学默认值来自后端 Profile，页面结构由前端源码维护。

运行时参数来源分为三类：

| 内容 | 来源 | 前端职责 |
| --- | --- | --- |
| 可选物种、组装、模式、Profile、数量上限 | `GET /api/v1/capabilities` | 根据响应启用或隐藏选项；`design_modes` 提供模式说明、参数键和组件 provenance |
| Profile 科学默认值和算法阈值 | 后端版本化 Profile | 以只读方式展示必要说明 |
| 本次任务的目标和用户可选参数 | 用户在设计流程中的选择 | 构建并提交 `DesignSpecification` |

表单布局、交互、中文说明和条件提示由前端源码明确实现。后端对所有提交执行独立、完整校验，前端选项限制仅用于改善交互。

语言文件按领域组织：

```text
locales/zh-CN/{common,design,task,results,admin}.ts
locales/en-US/...
```

gene symbol、transcript ID、accession、文件格式和 API enum 保持原始技术标识。

## 11. UI 与可访问性

设计令牌统一颜色、字体、间距、圆角、阴影、z-index 和 motion。Naive UI 组件仅在需要统一业务行为时建立轻量封装。

视觉原则：

- 科研工具以信息层级、证据和可读性优先。
- 主操作明确，危险操作克制，warning 与 success 使用可辨识的语义和视觉样式。
- 大表格提供筛选、稳定排序、分页和必要的虚拟滚动。
- 动效服务于状态变化说明，并尊重 `prefers-reduced-motion`。

可访问性：

- 键盘完成设计、提交和结果查看。
- 焦点可见，Dialog/Drawer 管理焦点并可 Esc 关闭。
- 图标按钮具有可访问名称；状态同时使用文字、图标或形状表达。
- 表格 header、caption、排序状态和错误关联正确。
- 动态任务状态通过合适的 live region 宣告，并对更新频率进行限制。

## 12. 公开说明页面

Methods、Help、License、Privacy、Contact 的中英文正文分别维护在 `docs/site/zh-CN/` 与 `docs/site/en-US/`。前四类页面由 `InformationView.vue` 共用阅读布局；Contact 使用独立的 `ContactView.vue`，将实验室联系方式与支持说明分区展示，不显示文档目录。Markdown 首行一级标题作为页面标题，随后首段作为简介；阅读页根据二级标题生成目录，联系页根据二级标题划分内容区。正文使用标准 Markdown 链接，导航与按钮等短文案保留在 i18n。

Privacy 使用 `privacy.md`，入口位于页脚及任务通知邮箱旁，正文围绕数据用途与访问、保存与清理、第三方服务与浏览器存储、自助删除四部分维护。当前内容依据项目配置及 Worker 自动清理行为填写。部署时核对保留期限、日志轮转和邮件服务商，并确认托管单位及服务器地区；中英文同步更新，正文不写入密码、账号或访问凭据。

任务列表提供删除确认框，使用现有 Task 授权删除服务端任务，再通过一个 IndexedDB 事务移除本地记录与凭据。服务端拒绝删除时保留本地记录；任务已不存在或凭据缺失时，明确提示并再次确认「仅移除本地记录」。本地清理失败可重试，避免重复删除服务端任务。

后台运行设置使用时间选择器配置每日清理时间，显示为 `HH:mm`，统一采用北京时间（UTC+8），默认 `02:00`；接口以当天分钟数保存。清理时间在保存后 1 分钟内生效，并发数、线程数与超时时间仍需重启 Worker。

Methods 的当前版本信息通过 capabilities 接口加载，Help 的基因模板复用现有物种示例；两者由组件提供。Markdown 禁用原始 HTML，仅加载随应用打包的文档。前端镜像构建复制 `docs/site`，正文修改后重新构建前端即可发布。

算法与参考资源的产品名称由 `utils/versionLabels.ts` 统一展示为 `CATIG v2` 和 `CATIG Reference`，版本号保持服务端原值。API、任务快照及导出文件保留原始标识，用于精确校验和结果溯源；未知配置标识按原值显示。

## 13. 性能

- 路由动态 import，管理后台和结果重模块懒加载。
- 大结果按页加载，过滤/排序尽量服务端完成。
- 搜索防抖并取消过期请求。
- 长列表使用虚拟化，大 JSON 使用浅层引用或按页数据模型。
- capability、资源和 Profile 使用短 TTL；运行任务使用实时状态或短周期缓存。
- 优化决策以真实 bundle report 和浏览器 profiling 为依据。

## 14. 测试与门禁

测试主要覆盖调用方使用的模块接口：

- Design Workspace：恢复、依赖失效、预检、warning 和幂等提交。
- Task Workspace：轮询、可见性暂停、取消、显式重试和终态。
- Component：props/emits、空态、错误态、键盘和 ARIA。
- E2E：新建设计、解析、预检、提交、任务、结果、文件和管理设置。

合并门禁：

```text
typecheck
lint
unit/component tests
Playwright核心流程
production build
API contract generated diff check
```

完成标准：

- 顶层目录采用本文定义的标准技术职责结构。
- 底层 HTTP 调用统一集中在 Service，View/Component 通过工作区接口访问。
- Review 与提交使用同一 `DesignSpecification` builder。
- 草稿刷新和多标签冲突有明确行为。
- 任务 token 通过受控请求头传输，幂等重试、轮询暂停和失败重试通过 E2E。
- 中英文、键盘、减少动态效果和核心响应式布局可用。
