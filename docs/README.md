# ContextTSS-CRISPR v2 文档

日常使用、开发启动、镜像构建、参考数据准备和脚本参数统一见根目录
[README.md](../README.md)。本目录只维护需要长期对照的设计规范。

## 当前规范

- [architecture.md](architecture.md)：系统边界、目录结构、进程职责和部署形态。
- [frontend.md](frontend.md)：Vue 模块、路由、状态、组件和测试约定。
- [backend.md](backend.md)：FastAPI、SQLite、Worker、认证和管理后台。
- [product/design-workflow.md](product/design-workflow.md)：任务提交、状态、结果和用户流程。
- [algorithm.md](algorithm.md)：算法 Profile、参考资源、流水线、产物和复现要求。
- [deployment.md](deployment.md)：正式 Compose、Nginx、备份、升级、安全和故障演练。

## 历史资料

`archive/` 保存已经接受的架构决策、早期实施记录和 V1/V2 资源审计，例如
[reference-data-audit.md](archive/reference-data-audit.md) 和
[release-checklist.md](archive/release-checklist.md)。历史资料用于追溯，不作为日常操作入口；当前代码和上述规范优先。

## 维护规则

- 一个操作只在根 README 维护一份命令和参数说明，专题文档只描述约束与原因。
- 架构、产品、算法和部署分别维护各自边界，跨文档只建立链接，不复制章节。
- API 契约、参考数据 manifest、配置项或数据库 schema 变化时，同步更新对应规范和测试。
