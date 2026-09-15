# ADR-003：管理员认证与匿名任务访问

- 状态：Accepted
- 日期：2026-09-02
- 关联：[后端架构](../../backend.md) · [产品流程](../../product/design-workflow.md)

## 背景

首期包含少量管理员账号；普通研究用户通过匿名单任务凭据访问。任务规范、结果和文件必须由独立访问凭据保护，并支持在同一浏览器持续访问长任务，以及由用户主动将单个任务导入其他浏览器。邮件通知作为后续凭据送达渠道接入。

## 决策

管理员采用服务端 opaque session：

- 高熵 token 通过 `HttpOnly`、`SameSite=Strict` cookie 传输。
- 数据库只保存 token hash、过期和撤销状态。
- 生产环境设置 `Secure`，写操作校验 CSRF。
- 首个管理员只通过 CLI 创建。

匿名任务采用单任务 capability token：

- task ID 只定位资源，token 才授予访问。
- 客户端通过 `Authorization: Task ...` 发送。
- 服务端只保存 token hash，日志隐藏凭据。
- 任务 access token 由前端保存在当前浏览器的 IndexedDB 中。
- Task Workspace 可生成单任务访问链接，token 仅位于 URL Fragment。
- 目标浏览器读取 Fragment 后立即清理地址栏，通过任务接口验证 task ID/token 绑定关系，成功后写入 IndexedDB。
- 链接继承当前 capability 的查看、下载和任务操作权限，产品界面明确其可信传递边界。

管理员可按权限访问全部任务，但敏感操作写审计日志。

## 影响

- 匿名单任务凭据可以在公众账号体系之外保护任务访问。
- 管理员会话可以即时撤销。
- capability 丢失后，当前版本显示本地记录不可用；仍持有该任务 capability 的浏览器可以重新生成访问链接。
- 未来机器 API token 或公众账号需要独立决策。

## 备选方案评估

- 浏览器长期 JWT：撤销困难，扩大 XSS 后果。
- 公开不可预测 task ID：ID 泄露即失去保护。
- 首期公众注册/OAuth：超出当前需求。
- task token 放入 query string：容易进入日志和历史。

## 验证

- 会话撤销、CSRF、登录限速和 cookie 属性有安全测试。
- task token 的授权范围严格限定为对应任务。
- 日志脱敏和任务 token 隔离有测试。
- URL Fragment 导入、地址栏清理和本地凭据保护有前端测试。
