# 部署规范

## 目录与进程

`deploy/compose.yml` 用于正式部署，项目名为 `vivo-sgrna`；`deploy/compose.build.yml` 用于本地开发和联调构建，项目名为 `vivo-sgrna-dev`。正式数据写入 `runtime/`，开发数据写入 `runtime-dev/`，参考数据以只读方式共享。两份配置独立运行，不作叠加。

Docker 部署目录可放在 `/srv/vivo-sgrna`，最小运行结构如下：

```text
/srv/vivo-sgrna/
├── .env                     # 部署配置
├── Makefile                 # 部署操作入口
├── deploy/compose.yml       # 正式服务定义
├── reference-data/          # 只读正式资源，由 resources.json 管理
└── runtime/                 # SQLite、任务产物和 Worker 心跳
```

API 与 Design Worker 是两个独立进程，共用后端镜像。API 在容器内监听 `8000`，默认映射宿主机 `3081`；前端 Nginx 默认映射宿主机 `3080`。Worker 不监听端口，仅访问 SQLite、runtime 和 reference-data。Docker 部署机无需保存后端源码和前端构建目录；源码构建与参考数据准备在构建环境完成。

Design Worker 使用与平台匹配的 CRISPRitz 种子索引加速程序。构建脚本优先使用下载工具组生成的
`raw-data/crispritz/2.6.6/tool/`，缺失时复用 `reference-data/offtarget/crispritz/2.6.6/tool/` 中的完整源码。Docker 只复制小型 C++ 源码和许可证，在构建阶段编译 Linux 程序；运行镜像保留 `libgomp1`、`libstdc++6`、
原始源码和许可说明，编译器仅存在于构建阶段。源码摘要不匹配时 Worker 在领取任务前报错，
应使用当前参考源码重新构建后端镜像。大型基因组保持只读挂载，不进入镜像构建上下文。
生产部署时仅保留 Docker Worker 消费队列，本机开发 Worker 应在部署验证前停止。

## 发布步骤

1. 在部署机准备 Docker Engine、Compose 和项目部署目录；镜像内已包含后端环境。直接部署 Python 服务时，先安装后端环境并运行 `scripts/ops/verify_install.sh`。
2. 按下方“准备参考数据”流程构建并校验正式 `reference-data/`。
3. 在构建机按根目录 [README.md](../README.md#buildsh) 构建并发布后端、前端镜像，部署机登录 Registry。
4. 复制 `.env.example` 为部署环境配置，使用密钥管理系统注入 `VIVO_SGRNA_TASK_TOKEN_SECRET`，设置完整镜像地址，并将 `VIVO_SGRNA_IMAGE_TAG` 设置为已发布的版本。
5. 按根目录 [README.md](../README.md#docker-运行) 执行 `make deploy`，校验配置、拉取镜像并启动服务；Makefile 复用 `deploy/compose.yml`，API 容器会执行 Alembic migration。部署机需安装 Make。
6. 检查 `/api/v1/health/live`、`/api/v1/health/ready`；生产 readiness 要求 Worker 心跳有效。
7. 宿主机 Nginx 场景安装 `deploy/nginx/vivo-sgrna.conf`，配置域名和 TLS，并执行 `nginx -t` 后 reload。

Compose 暴露端口时可直接执行以下 smoke check（将端口替换为实际值）：

```bash
docker compose --env-file .env -f deploy/compose.yml ps
curl --fail http://127.0.0.1:3080/api/v1/health/live
curl --fail http://127.0.0.1:3080/api/v1/health/ready
```

通过宿主机 Nginx 或 HTTPS 入口访问时，将 `curl` 地址替换为正式域名；生产环境不应把管理 Cookie 配置为非 Secure。

### 邮件通知

SMTP 配置和操作命令统一见 [README 邮件通知](../README.md#邮件通知)。凭据仅由环境注入，不写入数据库；邮件中的任务访问链接按凭据保护。Docker 开发环境默认关闭通知。

## 准备参考数据

参考数据采用在线下载、离线构建流程。按根目录
[README.md](../README.md#参考数据) 执行下载、构建和完整校验。部署时固定
`--release-id`，并在确认替换旧资源后才使用 `--replace`；构建失败不会替换已有目录。

## 镜像与 Compose

镜像构建、标签、仓库和推送参数统一见根目录 [README.md](../README.md#buildsh)，登录、拉取和更新命令见 [Docker 运行](../README.md#docker-运行)。正式部署使用 `deploy/compose.yml`，本地源码联调使用 `deploy/compose.build.yml`。

正式 Compose 读取 `.env` 中的镜像名称和标签，参考数据以只读卷挂载，SQLite 与任务产物写入 `runtime/`。API 和前端包含轻量 liveness healthcheck，Worker 与前端会等待 API 健康后启动；发布验收仍需额外检查 `/api/v1/health/ready`，确认数据库、资源和 Worker heartbeat 均通过。脚本只负责构建和推送，不负责修改生产配置。

正式镜像默认来自 `crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com/leeoluo/`。`VIVO_SGRNA_BACKEND_IMAGE` 和 `VIVO_SGRNA_FRONTEND_IMAGE` 保存完整仓库路径，标签由 `VIVO_SGRNA_IMAGE_TAG` 统一追加；API 与 Worker 使用同一后端镜像。`VIVO_SGRNA_REGISTRY` 是构建脚本的配置项，不会自动为 Compose 镜像添加前缀。正式命令在项目根目录通过 `--env-file .env` 提供插值变量，`config --images` 可用于检查最终镜像名。

首次部署不自动创建管理员。API 容器完成 migration 后，使用交互式命令创建首个管理员：

```bash
docker compose --env-file .env -f deploy/compose.yml exec api \
  vivo-sgrna-admin create <username>
```

命令提示输入两次密码。管理员账户创建属于一次性初始化步骤，生产环境不应把用户名、密码或初始化命令写入镜像构建过程。

## Nginx 要求

`deploy/nginx/vivo-sgrna.conf` 用于宿主机 Nginx。前端镜像将 `deploy/nginx/docker.conf` 安装为官方 Nginx 入口支持的模板，在容器启动时注入 `API_URL`，默认连接 `http://api:8000`。该变量为不带路径及末尾斜杠的 HTTP(S) 地址。内置入口从容器 DNS 配置生成 `NGINX_LOCAL_RESOLVERS`，模板仅替换这两个变量，保留 Nginx 自身变量。域名动态解析并缓存 10 秒，支持 API 容器更换 IP 后重新连接；HTTPS 上游启用 SNI 和证书验证。

两种配置均提供 SPA history fallback、API 反向代理和基础安全响应头，API upstream 的读写超时统一为 120 秒，关闭代理缓冲以支持基因识别流。浏览器通过前端同域 `/api` 访问后端；前端与后端可以分机部署，无需改变现有 Cookie、CSRF 和 CSP 策略。独立部署的配置与命令统一见 [前端独立部署](../README.md#前端独立部署)。

`index.html` 要求缓存重新验证，带哈希的 `/assets/` 资源缓存一年，缺失资源返回 404。网关请求上限统一为 8 MiB；应用进一步限制基因列表文件为 2 MiB、JSON 识别请求为 8 MiB，文件大小上限与基因数量分别处理。

前端入口的 TLS 终止、证书续期和访问日志由部署平台负责。正式 Compose 将后端宿主机端口 `3081` 映射到容器端口 `8000`，宿主机端口通过 `VIVO_SGRNA_API_PUBLISHED_PORT` 配置。完整 Compose 的前端代理使用内网地址 `http://api:8000`；分机部署使用后端服务器的映射端口或 HTTPS 网关。映射端口应由防火墙限制为前端服务器及受信任的运维来源访问，数据库与参考数据仍只挂载到后端。

## 升级与回退

项目名首次切换与停止命令见 [README](../README.md#部署项目名与停止行为)。API 使用 `exec` 接收停止信号，Worker 在宽限期内清理子进程和租约；中断任务需显式重试，不自动重算。正式服务日志统一轮转，每个服务最多保留 3 个 10 MB 文件。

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
