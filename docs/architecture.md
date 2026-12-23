# 项目架构

CATIG 将网页交互、任务调度和科学计算分开。一次提交创建一个任务，可包含多个基因。浏览器不直接访问数据库或任务目录。

```text
浏览器 → 前端（Vue / Nginx）→ FastAPI → SQLite（任务、状态、权限）
                                      ↑
                              Design Worker → 计算子进程
                                                ├─ 读取 reference-data/
                                                └─ 写入 runtime/tasks/
```

API 负责校验提交、创建任务和授权读取结果。Worker 领取任务并更新心跳与进度，不在 HTTP 请求内运行长计算。SQLite 保存元数据；计算产物与诊断日志按任务写入文件系统。API 与 Worker 共享同一运行目录和只读参考数据。

## 按改动找代码

| 想修改什么 | 从这里开始 |
| --- | --- |
| 页面入口和布局 | [路由](../frontend/src/router/routes.ts)、[页面](../frontend/src/views)、[布局](../frontend/src/layouts) |
| 表单、组件和交互状态 | [组件](../frontend/src/components)、[composables](../frontend/src/composables)、[Pinia stores](../frontend/src/stores) |
| 中英文文案 | [界面翻译](../frontend/src/i18n)、[网站正文](site/)；网站帮助截图和示例文件位于 [public/help](../frontend/public/help) |
| HTTP 接口和跨端类型 | [FastAPI 路由与模型](../backend/app/api)、[接口契约](../contracts/api-contract.json)、[前端 API](../frontend/src/api) |
| 任务状态、结果导出和保留策略 | [任务服务](../backend/app/tasks)、[Worker](../backend/app/worker)、[数据库迁移](../backend/alembic) |
| 参考资源、规则和计算 | [来源清单](../scripts/data/sources.json)、[资源读取](../backend/app/resources)、[算法模块](../backend/app/design)；规则和验证边界见[算法规范](algorithm.md) |
| 后台、公开示例和通知 | [管理员模块](../backend/app/admin)、[示例模块](../backend/app/examples)、[邮件通知](../backend/app/notifications) |

## 维护边界

- **页面与业务逻辑**：页面组装组件，组件通过 props 和事件交互；跨页面状态放入 store。网站帮助、方法、联系、隐私和许可页面从 `docs/site/{en-US,zh-CN}/` 加载，两种语言应同步更新。
- **接口与类型**：后端模型是字段定义来源。修改接口后按[开发验证](../README.md#开发验证)重新生成契约和前端类型，避免三处手工维护。
- **任务与访问**：匿名任务通过访问凭据读取，浏览器保留本地任务记录；分享链接应视为凭据。公开示例由管理员显式发布。管理后台使用独立的会话 Cookie。详细诊断只向授权管理员开放。
- **计算与存储**：设计模式和算法组件由服务端注册；任务绑定规则版本与参考数据快照。业务代码在 `backend/app/`；参考数据、任务文件及凭据不属于源码仓库。
- **结果说明**：[结果包 README 模板](../backend/app/tasks/result_readme.md) 是下载产物的一部分。修改导出文件名或字段时，同时检查模板、下载测试和站内帮助。
