# 生产部署与维护

生产环境使用 [deploy/compose.yml](../deploy/compose.yml) 拉取已发布的镜像。部署机需要 Docker Engine、Compose v2 和 Make，不需要本地 Python 或 Node.js 环境。

## 首次上线

1. 从同一版本的仓库取得 `Makefile`、`deploy/compose.yml` 和 [.env.example](../.env.example)。在部署目录执行 `cp -n .env.example .env`。
2. 按[参考数据](../README.md#参考数据)在构建机生成并校验整套数据，将 `reference-data/` 放到部署根目录。为 `runtime/` 准备可写的持久磁盘；这里保存 SQLite 和任务产物。
3. 在 `.env` 中将 `VIVO_SGRNA_TASK_TOKEN_SECRET` 替换为独立生成的随机密钥，至少 32 字节，并在升级时保持不变。检查前后端镜像名和 `VIVO_SGRNA_IMAGE_TAG`；生产建议固定已发布的标签。私有镜像需先登录相应 Registry。
4. 配置 HTTPS 并设置 `VIVO_SGRNA_ADMIN_COOKIE_SECURE=true`。只有受信任内网临时使用 HTTP + IP 时设为 `false`，否则浏览器无法保持登录。
5. 从部署根目录启动，并在 API 完成数据库迁移后创建管理员：

```bash
make check                         # 校验 Compose 配置并显示将使用的镜像名
make deploy                        # 拉取镜像、启动服务、显示状态
make admin ADMIN_USER=admin        # 按提示输入两次密码
curl --fail http://127.0.0.1:3080/api/v1/health/ready
```

默认网页端口为 `3080`，后端映射为 `3081:8000`。可通过 `VIVO_SGRNA_WEB_PORT` 与 `VIVO_SGRNA_API_PUBLISHED_PORT` 修改。对外公开网页时，将后端端口限制为受信任来源。`/health/live` 仅表示 API 可响应；上述 readiness 检查还会检查数据库、参考资源和 Worker 心跳。

**首次配置示例任务**：选择适合公开的输入，在网站完成一次真实任务，再由管理员在「任务管理」中将其设为示例。Help 页面自动展示已公开的结果；示例不按普通任务到期清理。

## 日常操作

```bash
make ps                            # 查看服务状态
make logs SERVICES=worker          # 跟踪 Worker 日志
make up SERVICES=api               # 将新配置应用到 API 容器
make deploy SERVICES="api worker"  # 只更新后端；更新前等待运行中的任务结束
make stop                          # 停止服务，保留容器
make down                          # 移除项目容器和网络，保留宿主机数据
make help                          # 查看所有命令
```

升级前备份运行数据并记录镜像标签、密钥版本和参考数据版本。变更环境变量后使用 `make up` 重新创建受影响的容器；仅执行 `docker compose restart` 不会加载新配置。避免不同部署的 Worker 同时消费同一运行目录。

**任务邮件**：在 `.env` 中启用 `VIVO_SGRNA_EMAIL_ENABLED`，填写 SMTP 主机、端口、账号、密码、发件人和 TLS/SSL 设置，并将 `VIVO_SGRNA_EMAIL_FRONTEND_BASE_URL` 设为用户实际访问的网址。执行 `make up SERVICES="api worker"` 应用配置。凭据不提交到仓库。

**到期清理**：Worker 每天清理过期的终态任务，默认北京时间 02:00，可在后台运行设置中调整。`VIVO_SGRNA_TASK_RETENTION_DAYS` 设置保留天数，默认 30 天。

## 前端独立部署

完整 Compose 默认通过 `http://api:8000` 访问后端。分机部署时，在后端执行 `make deploy SERVICES="api worker"`；在前端服务器运行：

```bash
docker run -d --name catig-frontend --restart unless-stopped \
  -p 3080:80 -e API_URL=https://api.example.org \
  registry.example.org/team/catig-web:release-1
```

将示例中的镜像和标签替换为实际发布值。`API_URL` 是前端容器能访问的 HTTP(S) 地址，不带路径或尾部斜杠；浏览器仍通过前端同域的 `/api` 访问，无需配置浏览器跨域。宿主机反向代理可参考 [Nginx 配置](../deploy/nginx/vivo-sgrna.conf)。本地 Vite 开发代理使用 `VITE_API_PROXY_TARGET`，与生产容器的 `API_URL` 分开。

## 备份与恢复

在维护窗口等待运行任务结束并停止 API、Worker，再备份数据库与任务文件。以下命令在有项目源码和 Python 环境、可访问部署数据的机器上执行；将路径换成实际部署目录。备份文件应放在运行目录之外。

```bash
make stop SERVICES="api worker"
backend/.venv/bin/python scripts/ops/backup_runtime.py \
  --runtime-dir runtime --reference-data-dir reference-data --output /backup/catig-runtime.tar.gz
make up SERVICES="api worker"
```

先恢复到独立目录并核对，避免覆盖现有数据：

```bash
backend/.venv/bin/python scripts/ops/restore_runtime.py /backup/catig-runtime.tar.gz \
  --runtime-dir runtime-restore
```

备份不含大型参考数据、任务密钥或 `.env`，这些需单独保管。回退时应配套恢复数据库、任务目录、匹配的参考数据和应用版本，再启动服务。

## 本地 Docker 联调

[deploy/compose.build.yml](../deploy/compose.build.yml) 是独立的开发配置，构建源码并使用单独的 `runtime-dev/`，不与生产 Compose 叠加。准备参考数据和构建所需的工具源码后，从仓库根目录执行：

```bash
docker compose -f deploy/compose.build.yml up --build
docker compose -f deploy/compose.build.yml exec api vivo-sgrna-admin create admin
```

开发账号与生产账号相互独立。镜像构建及发布参数见 [build.sh](../README.md#buildsh)。
