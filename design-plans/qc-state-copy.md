# QC 检查说明与状态一致

Written against: `644bc483a9632ee40b3a99bc5e374206355a44aa`。

## Evidence chain

- Surface: TaskWorkspaceView → TaskResultsPanel 的 qc tab → TaskQcPanel。
- Problem: `GUIDE_FILTERS_APPLIED` 未执行时仍显示“已应用”；`FINAL_SELECTION_COMPLETE` 配额不足或零入选时显示完成步骤而非警告原因；target fail 标题也没有说明缺少证据。
- Design evidence: `backend/app/design/pipeline.py:_qc_document` 的状态分支与 `frontend/src/i18n/locales/zh-CN.ts:task.results.qc.codes` 的固定标题形成矛盾。用户已批准修正状态文案，不改算法。
- Owner: `frontend/src/components/tasks/TaskQcPanel.vue`、中英文 locales。
- Scope: QC 展示；未知 code 保留后端标题与 code。
- Uncertainty: 不从缺失统计推断数量，不将计算完成表达为实验安全。

## Design decision

保持简洁列表，以“检查项 / 状态 / 本次结果说明”呈现；针对已知 code 按实际 status 区分文案，保留 code 作为次要文本。QC 通过只表达计算检查，不作为已验证的安全或有效性结论。

## Reuse

- Naive UI NTag/NButton 和 `styles/tokens.css` 现有 surface/text/accent/radius；TaskQcPanel 列表结构。
- Exemplar: TaskQcPanel 的 not_run 中性状态；TaskResultOverview 的紧凑数字与可换行布局。
- 不新增依赖、公共组件或评分体系。

## Changes

1. `frontend/src/components/tasks/TaskQcPanel.vue`：检查名称简短稳定，结果解释按状态分支。过滤 not_run 明确没有候选进入过滤，target fail 明确部分基因缺少可用靶点证据；文库 pass/警告/失败分别说明配额满足/部分配额不足或无候选/没有入选序列。脱靶完成只指实际评估序列已完成 CRISPRitz 与 CFD；保留未执行中性状态、邻近 TSS 限定与科学适用边界。
2. `frontend/src/i18n/locales/{zh-CN,en-US}.ts`：同步专业简洁文案；不错误声称所有短名单都被计算，不写安全阈值或实验保证。保持未知 code 后端标题兜底。更新总体介绍为检查范围而非宣传文案。
3. `frontend/src/components/tasks/TaskQcPanel.test.ts`：覆盖两语言、已知状态组合、not_run 不含“已执行”、配额不足/零入选说明、未知 code 与原始标题、既有适用边界翻译。

## Scope

- Inherit: 结果页 QC 中英文、浅深色。
- Verify: 原 QC 总体状态和检查状态不变，code 和科学限定不丢失。
- Exclude: 后端判定、结果 JSON/API schema、原始文件重写、数据库、其他页面。

## Validation

- Product: 警告能说明实际问题，完成计算不等于序列风险合格。
- Interface: pass/review/fail/not_run、未知 code、长文案、小屏换行。
- System: 保持 6～7 项列表，不加分页搜索、图表或额外评分。
- Repository (frontend): `pnpm test src/components/tasks/TaskQcPanel.test.ts src/components/tasks/TaskResultsPanel.test.ts src/composables/useResultBrowser.test.ts`、`pnpm typecheck`、变更文件 ESLint、`pnpm build` 应通过。

## Stop conditions

- 若需要改变算法判定才能成立，停止扩大范围并报告；仅允许本轮批准的展示调整。

## Design documentation

- 无需新增产品说明文档。
