# QC 复用结果证据并连接基因列表

Written against: `644bc483a9632ee40b3a99bc5e374206355a44aa`。

## Evidence chain

- Surface: TaskResultsPanel → TaskQcPanel，QC API 返回 category/status/code/title；ResultOverview 已由父组件加载。
- Problem: QC 没有数量证据或后续查看入口，警告只有泛化解释。
- Design evidence: `docs/product/design-workflow.md:10.3` 要求每项包含解释、证据与可执行建议；`backend/app/design/results.py:ResultOverview` 已有配额统计和 off_target.searched_guide_count。
- Owner: `frontend/src/components/tasks/{TaskQcPanel,TaskResultsPanel}.vue`、`frontend/src/composables/useResultBrowser.ts`。
- Scope: 用户批准复用现有统计和对应基因结果入口。
- Uncertainty: 邻近 TSS 重叠/注释缺失没有摘要数量与专用筛选，不能假装精准定位或新增全量请求。

## Design decision

把已有 ResultOverview 传入 QC：用真实数量解释检查，异常项通过既有服务端状态筛选查看基因；保持浏览器只请求一页，不获取完整基因/Guide 数据。

## Reuse

- ResultOverview.summary 的 target_count / designed_target_count / partial_target_count / failed_target_count / candidate_count / selected_guide_count。
- ResultOverview.off_target.searched_guide_count 表示实际去重评估序列数，不能用 shortlist_count 替代；maximum_mismatches 表示本任务实际范围。
- 现有 NTabs、NButton 与 useResultBrowser 的状态筛选/分页/取消请求/防抖。
- Exemplar: TaskResultsPanel 中基因结果表与现有筛选。

## Changes

1. `frontend/src/components/tasks/TaskQcPanel.vue`：添加 ResultOverview prop，在相关检查行显示数量，不再增加一排大卡片。文库展示配额满足/不足/无候选基因数、入选序列数；脱靶展示实际评估序列数和本任务最大错配范围；过滤候选总数只叫候选总数，不能称全部通过过滤。输入数区分 checked_target_count 与实际执行 target_count，跳过数不计为失败。算法/资源版本可复用现有 overview 字段作为该检查证据。
2. QC emit 语义化查看基因事件，至少提供配额不足→partial、无候选→failed 两个精准入口，仅数量非零时展示。邻近 TSS 警告提供查看基因结果的通用入口/指引，明确仍需打开基因详情核对，不声称已筛出受影响基因，不新增筛选字段。
3. `frontend/src/components/tasks/TaskResultsPanel.vue`：控制当前 tab，响应上述事件切到 results，清除旧搜索、设置现有目标 status、重置 page=1。普通 tab 切换保持原分页和筛选。视需要由 `useResultBrowser.ts` 提供一个小的显式筛选方法，但不重写请求体系。注意 query 的250ms防抖，不能因旧搜索使精准入口显示空结果；最终请求必须 q='' 且正确 status/page。避免无必要重复请求。
4. 中英文 locales 和相关测试同步；不做与 QC 无关的清理。

## Scope

- Inherit: QC 和它跳转的基因结果页。
- Verify: 既有搜索分页、普通 tab 保持、导出和基因抽屉；大任务不新增全量遍历或请求。
- Exclude: 后端/API schema、算法状态、额外全量结果下载、图表/质量评分。

## Validation

- Product: 配额不足/无候选按钮进入正确筛选且第一页，清除之前搜索；正常 tab 切换不重置。
- Interface: 中英文、零候选/零评估、部分成功、全部成功、跳过目标、未知 code；code 可换行，小屏按钮不溢出。
- System: 数字直接取摘要，不推导缺失统计、不把运行完成等同安全性。
- Repository (frontend): `pnpm test src/components/tasks/TaskQcPanel.test.ts src/components/tasks/TaskResultsPanel.test.ts src/composables/useResultBrowser.test.ts`、`pnpm typecheck`、变更文件 ESLint、`pnpm build`；`git diff --check`。

## Stop conditions

- 若无法用现有摘要正确说明具体检查，保留明确说明和已有入口，报告缺失字段，不扩大后端范围。

## Design documentation

- 现行产品规范已包含此要求，无需新增文档。
