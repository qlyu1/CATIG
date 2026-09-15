# 部署规范

## 目录与进程

Compose 文件分工固定为：`deploy/compose.yml` 用于正式部署，`deploy/compose.build.yml` 用于本地开发和联调构建。两者不应交叉使用。

推荐将项目部署到 `/srv/vivo-sgrna`，目录职责如下：

```text
/srv/vivo-sgrna/
├── backend/                 # Python 包和 Alembic
├── frontend/dist/           # pnpm build 产物
├── reference-data/          # 只读正式资源，由 resources.json 管理
└── runtime/                 # SQLite、任务产物和 Worker 心跳
```

API 与 Design Worker 是两个独立进程。API 绑定 loopback，由 Nginx 对外提供 `/api`；Worker 不监听端口，仅访问 SQLite、runtime 和 reference-data。

Design Worker 使用与平台匹配的 CRISPRitz 种子索引加速程序。Docker 构建阶段从参考资源的
`tool/sourceCode/CRISPRofiler/` 编译 Linux 程序；运行镜像保留 `libgomp1`、`libstdc++6`、
原始源码和许可说明，编译器仅存在于构建阶段。源码摘要不匹配时 Worker 在领取任务前报错，
应使用当前参考源码重新构建后端镜像。大型基因组保持只读挂载，不进入镜像构建上下文。
生产部署时仅保留 Docker Worker 消费队列，本机开发 Worker 应在部署验证前停止。

## 发布步骤

1. 在新版本目录安装后端环境并运行 `scripts/ops/verify_install.sh`。
2. 按下方“准备参考数据”流程构建并校验正式 `reference-data/`。
3. 按根目录 [README.md](../README.md) 的“镜像构建”章节构建并发布后端、前端镜像。
4. 复制 `.env.example` 为部署环境配置，使用密钥管理系统注入 `VIVO_SGRNA_TASK_TOKEN_SECRET`，并将 `VIVO_SGRNA_IMAGE_TAG` 设置为镜像版本。
5. 使用 `deploy/compose.yml` 启动 API、Worker 和前端服务；API 容器会执行 Alembic migration。
6. 检查 `/api/v1/health/live`、`/api/v1/health/ready`；生产 readiness 要求 Worker 心跳有效。
7. 宿主机 Nginx 场景安装 `deploy/nginx/vivo-sgrna.conf`，配置域名和 TLS，并执行 `nginx -t` 后 reload。

Compose 暴露端口时可直接执行以下 smoke check（将端口替换为实际值）：

```bash
docker compose -f deploy/compose.yml ps
curl --fail http://127.0.0.1:8080/api/v1/health/live
curl --fail http://127.0.0.1:8080/api/v1/health/ready
```

通过宿主机 Nginx 或 HTTPS 入口访问时，将 `curl` 地址替换为正式域名；生产环境不应把管理 Cookie 配置为非 Secure。

### 邮件通知

邮件通知默认关闭。需要启用时，在部署 `.env` 中配置 SMTP：

```bash
VIVO_SGRNA_EMAIL_ENABLED=true
VIVO_SGRNA_SMTP_HOST=smtp.example.org
VIVO_SGRNA_SMTP_PORT=587
VIVO_SGRNA_SMTP_USERNAME=notify@example.org
VIVO_SGRNA_SMTP_PASSWORD=<secret>
VIVO_SGRNA_SMTP_SENDER=notify@example.org
VIVO_SGRNA_SMTP_USE_TLS=true
VIVO_SGRNA_SMTP_USE_SSL=false
VIVO_SGRNA_EMAIL_FRONTEND_BASE_URL=https://sgrna.example.org
```

SMTP 配置属于部署配置，不在管理后台修改。SMTP 密码应由密钥管理系统注入，应用不会将邮件凭据写入 SQLite。修改邮箱账号、密码或其他 SMTP 参数后，需要重启 API 和 Design Worker，使完整配置同时生效。任务邮件包含单任务访问链接，链接中的 capability token 仅用于该任务，用户应按凭据安全要求处理。

## 准备参考数据

参考数据构建是离线操作。先准备 `/data/sgrna/raw/` 输入目录，再按根目录
[README.md](../README.md) 的“参考数据准备”章节执行构建和深度校验。部署时固定
`--release-id`，并在确认替换旧资源后才使用 `--replace`；构建失败不会替换已有目录。

## 镜像与 Compose

镜像构建、标签、仓库和推送参数统一写在根目录 [README.md](../README.md) 的“镜像构建”章节。正式部署只使用 `deploy/compose.yml`，本地源码联调使用 `deploy/compose.build.yml`；两者不交叉使用。

正式 Compose 读取 `.env` 中的镜像名称和标签，参考数据以只读卷挂载，SQLite 与任务产物写入 `runtime/`。API 和前端包含轻量 liveness healthcheck，Worker 与前端会等待 API 健康后启动；发布验收仍需额外检查 `/api/v1/health/ready`，确认数据库、资源和 Worker heartbeat 均通过。脚本只负责构建和推送，不负责修改生产配置。

首次部署不自动创建管理员。API 容器完成 migration 后，使用交互式命令创建首个管理员：

```bash
docker compose -f deploy/compose.yml exec api \
  vivo-sgrna-admin create <username>
```

命令提示输入两次密码。管理员账户创建属于一次性初始化步骤，生产环境不应把用户名、密码或初始化命令写入镜像构建过程。

## Nginx 要求

`deploy/nginx/vivo-sgrna.conf` 用于宿主机 Nginx；Compose 镜像使用 `deploy/nginx/docker.conf`，上游地址为 Compose 服务名 `api:8000`。两者都提供 SPA history fallback、API 反向代理和基础安全响应头，API upstream 的读写超时统一为 120 秒。任务状态采用短周期 API 轮询；后续若启用事件流，再单独调整对应的 buffering 和 timeout 规则。TLS 终止、证书续期和访问日志由部署平台负责；宿主机部署时 API 上游保持 loopback，容器部署时 API 仅加入 Compose 内网。

## 升级与回退

当前 v2 首个发布版本使用单一 `20260904_0001_initial` migration 从空库创建完整 schema。后续 schema 变化在此基础上追加新的增量 migration，不修改初始版本。

升级前创建 runtime 备份；升级只允许向前执行 migration。验证失败时停止新 Worker，保留旧版本目录，恢复 runtime 备份后切回旧 API/Worker。SQLite migration 和应用版本必须成对回退，避免旧代码读取新 schema。

## 运行维护

`/api/v1/health/live` 只判断 API 是否响应；`/api/v1/health/ready` 检查 SQLite、参考资源 manifest 和 Worker heartbeat。资源变更或部署后运行根目录 README“运行维护脚本”中的 `verify_install.sh`。备份使用 SQLite online backup API；恢复先校验归档再切换目录，并保留旧副本。备份与恢复在 API、Worker、清理进程停止后的维护窗口执行；命令与参数统一见根目录 README。

终态任务默认保留 30 天，产物与数据库记录一起清理。保留期限由 `VIVO_SGRNA_TASK_RETENTION_DAYS` 配置，清理前应完成备份；排队或运行中的任务不参与清理。任务清理命令和参数见根目录 README 的“运行维护脚本”。磁盘不足时先暂停新任务，清理过期产物并保留诊断信息。

## 安全要求

- 普通任务使用一次性 capability token；日志和错误响应不记录明文 token。
- 管理员使用 Argon2id 密码哈希、HttpOnly/SameSite Cookie、opaque session 和 CSRF 校验。
- 生产环境启用 `VIVO_SGRNA_ADMIN_COOKIE_SECURE=true`，管理流量经 HTTPS。
- 任务产物只能通过 API 鉴权和路径完整性校验下载；参考数据以只读方式挂载。
- `VIVO_SGRNA_TASK_TOKEN_SECRET` 由部署环境注入，`.env`、SQLite、产物和备份使用受控权限。
- 外部 CRISPRitz 通过参数数组启动；输入、输出、文件大小、超时和 checksum 均执行边界校验。
