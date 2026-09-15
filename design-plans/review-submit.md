# 确认并提交：聚焦最终核对

Written against: `26cdde3b5f109c6d5f760e57fdff30cfb1ea956c`，保留现有工作区修改。

## Evidence chain

- Surface: `frontend/src/views/design/DesignWorkspaceView.vue` 的 review 步骤，直接渲染 `components/design/ReviewStep.vue`。
- Problem: 顶部任务卡和三个指标卡割裂；语境名称和细胞标签重复；版本快照与邮箱说明占据主要空间。
- Design evidence: 用户确认整体精简截图中的确认页，明确邮箱只需“任务完成通知邮箱（选填）”；截图 `/Users/leeo/Downloads/b3df6904-09bc-4d53-94f8-711bf210ed62.png`；现有 ReviewStep 的 review-metrics、reproducibility-snapshot、notification-section。
- Owner: `ReviewStep.vue`、同目录 `step-panel.css`、`i18n/locales/{zh-CN,en-US}.ts`。
- Scope: 仅确认提交页面展示和对应测试。
- Uncertainty: 响应式效果需要验证，实际任务和算法行为不在变更范围。

## Design decision

一个紧凑摘要呈现任务名、参与基因数与计划 guide 总数；保留全宽上下排列的实验、策略卡片。版本和原始 JSON 降为默认折叠的配置详情。相同的语境和细胞标签只呈现一次。邮箱只保留清晰的选填输入项，贴近提交区。科学提示和检查有效期保持可见。

## Reuse

- 沿用 Naive UI 的 NAlert、NFormItem、NInput、NButton、NTag，原生 details 折叠。
- 沿用 `styles/tokens.css` 的 surface、text、accent、border、radius 变量和暗色主题。
- Exemplar: `ReviewStep.vue` 的 review-definition-list，桌面四列、平板两列、小屏一列；语境可占两列。
- 不新增公共组件、依赖或主题体系。

## Changes

1. `frontend/src/components/design/ReviewStep.vue`
   - 顶部合并任务名称和计算规模为一块，取消证据独立指标卡（证据数可纳入配置详情）；成功状态写“配置检查已通过”，不承诺一定可提交。移除重复解释文案。
   - 实验与策略各占一整行。隐藏与语境名称 trim 后相同或空的细胞标签，保留不同的自定义标签。内部 context_id 仅放配置详情（语境名称缺失时可继续用 ID 兜底）。
   - 确认页回退标签简写“通用 TSS 回退”，回退与替代 TSS 用“启用/关闭”；KO 末端外显子的“避开/允许”语义保留。
   - 默认折叠“配置详情”，包含规范版本、算法配置版本、参考资源版本、内部语境 ID 和原始配置。检查有效期保留在折叠外。JSON 可仅展开时渲染，保持完整原始内容。
   - 基因清单继续最多渲染 12 项和剩余数量；SkippedTargetsNotice 与确认过的警告保持可见。
   - 邮箱去掉独立标题和介绍段落，只留“任务完成通知邮箱（选填）”和 email 输入框，保留清除、原有 emit 与值绑定。提交中禁用输入。
   - 保留 canSubmit、saveStatus、busyAction、errorCode 的控制；不得修改 specification 或提交算法、邮件后端行为。
2. `frontend/src/components/design/step-panel.css`
   - 替换本页旧指标样式，摘要连贯、标题适度、长名称可换行；邮箱和底部按钮间距紧凑。修改作用域限制在 review，避免影响前三步。
   - 保留四/二/一列响应式和上下堆叠卡片，复用现有 tokens。
3. `frontend/src/i18n/locales/{zh-CN,en-US}.ts`
   - 同步精简文案、新详情标签和可选邮箱标签；占位邮箱继续使用 `name{'@'}example.org` 避免 i18n linked format 错误。
4. `frontend/src/components/design/DesignSteps.test.ts`
   - 更新原确认页期待值；增加默认折叠、外部有效期、语境去重与保留不同标签、邮箱更新和提交中禁用、canSubmit=false、目标列表有界、knockout 和 custom TSS 保留行为验证。

## Scope

- Inherit: 设计流程确认页中英文与浅/深色模式。
- Verify: 共享样式不影响前三步；提交权限、警告与跳过目标不变。
- Exclude: 后端、邮件触发条件、数据库、API、前几步已完成修改及其他产品文档。

## Validation

- Product: 确认关键参数和科学提示，更新可选邮箱，提交事件仍由原控制逻辑约束；不提交真实任务。
- Interface: 人/鼠、regulatory/knockout、custom TSS、空/同名/不同名标签、长名称、多基因、保存失败/提交中；375/768/1440px 不横向溢出。
- System: 现有主题与 Naive UI，不引入新配置或通用抽象。
- Repository (frontend): `pnpm test src/components/design/DesignSteps.test.ts src/composables/useDesignWorkspace.test.ts`、`pnpm typecheck`、`pnpm exec eslint src/components/design/ReviewStep.vue src/components/design/DesignSteps.test.ts src/i18n/locales/zh-CN.ts src/i18n/locales/en-US.ts --max-warnings=0`、`pnpm build` 均应通过。

## Stop conditions

- 如需要调整算法、请求结构或邮件后端，停止扩大范围并报告；现有工作区修改必须保留。

## Design documentation

- 无需更新产品文档；本计划作为实现交接，不另增说明文档。
