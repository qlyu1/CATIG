# ADR-004：版本化算法与项目内受控参考数据

- 状态：Accepted
- 日期：2026-09-02
- 关联：[算法设计](../../algorithm.md) · [总体架构](../../architecture.md)

## 背景

TSS/CDS、过滤、评分、脱靶和最终选择共同决定科学结果；基因组、GENCODE、FANTOM5 和 CRISPRitz 索引体积大且更新节奏不同。如果规则散落在代码/前端设置中，或资源复制进源码，历史任务无法可靠复现。

## 决策

所有科学行为绑定服务端登记的不可变 `AlgorithmProfile`：

- `vivo-sgrna-v2` 用于经科学审核的正式策略。
- 后续科学行为改变通过新的语义版本发布。
- 科学结果变化必须升级 Profile；历史版本保持不可变。

参考数据位于 `sgRNA-v2/reference-data/`，大型文件由该目录内的 `.gitignore` 排除并通过 manifest 管理。每项资源记录 kind、species、assembly、version、格式和 checksum。部署时目录只读挂载，任务开始时固定 `ReferenceSnapshot`；资源升级通过新版本发布。

每个任务记录规范 checksum、exact Profile、资源快照、应用/外部工具版本和产物 checksum。

## 影响

- 算法版本和资源版本解耦，历史结果可追溯。
- Profile 版本之间可以并行比较和回退。
- 部署必须提供资源安装、校验和 manifest 流程。
- 管理后台首期提供已批准 Profile 的查看、启用和默认版本切换；科学阈值编辑与插件安装进入后续独立评审。

## 备选方案评估

- 单一“当前算法”配置：历史行为无法复现。
- 所有科学参数开放给用户：验证空间过大。
- 大型资源提交进 Git 或写入 SQLite：版本、性能和仓库体积不可控。
- 运行时从任意 URL 自动下载：与受控、可复现和离线部署目标冲突。

## 验证

- 算法结果变化附 Profile 版本和 golden 差异报告。
- 任务 manifest 包含 exact Profile 和资源 checksum。
- readiness 校验必要 manifest，深度 checksum 由 CLI/后台执行。
- 参考资源只读，任务产物使用独立可写目录。
