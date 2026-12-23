# CATIG

CATIG（Context-Aware TSS Informed Guide RNA）用于人和小鼠的 Perturb-seq sgRNA 文库设计，支持 CRISPRi、CRISPRa 和 CRISPR-KO。用户可以批量提交基因，查看每个基因的候选、筛选依据与质量检查，并导出结果。

- 使用网站：在导航栏打开 **Help** 查看输入格式、示例和结果解读；**Methods** 说明方法及适用范围。
- 自行部署：见[生产部署](docs/deployment.md)，包括创建管理员、配置 HTTPS 和更新服务。
- 参与开发：从下面的本地启动开始，再看[代码结构](docs/architecture.md)和[算法规范](docs/algorithm.md)。

## 本地开发

从仓库根目录执行。需要 Python 3.11+（推荐 3.12）、Node.js 22+、pnpm 10+。本地构建和运行计算工具还需要支持 OpenMP 的 GCC；macOS 可用 `brew install gcc`，Debian/Ubuntu 可用 `sudo apt-get install g++`。

```bash
cp -n .env.example .env
./scripts/dev.sh setup --venv        # 创建或更新 backend/.venv
# 或：./scripts/dev.sh setup --conda   # 使用 backend/environment.yml
pnpm --dir frontend install --frozen-lockfile
```

首次运行计算服务前，按[参考数据](#参考数据)下载、构建并校验资源。已有完整参考目录可直接校验。然后分别在两个终端执行：

```bash
./scripts/dev.sh                     # 终端 1：执行数据库迁移，启动 API 和 Worker
pnpm --dir frontend dev              # 终端 2：启动网页
```

打开 `http://127.0.0.1:3320`；API 默认监听 `127.0.0.1:8000`。局域网调试前端使用 `pnpm --dir frontend dev --host 0.0.0.0`。

### dev.sh

```bash
./scripts/dev.sh all                                  # 同时运行 API 和 Worker（默认）
./scripts/dev.sh api --reload                         # 只运行 API，启用热重载
./scripts/dev.sh worker                               # 只运行 Worker
./scripts/dev.sh all --no-reload --no-migrate         # 关闭热重载；仅在已执行迁移时跳过迁移
./scripts/dev.sh api --host 0.0.0.0 --port 8010       # 指定 API 监听地址和端口
./scripts/dev.sh setup --venv --python /opt/venv/bin/python  # 指定用于创建 venv 的解释器
./scripts/dev.sh --help                               # 查看模式、参数和环境变量
```

创建本地管理员时使用项目的 Python 环境，而不是系统里的全局命令：

```bash
backend/.venv/bin/vivo-sgrna-admin create admin       # venv
# 或：conda run -n vivo-sgrna-v2 vivo-sgrna-admin create admin
```

## 参考数据

仓库提供[来源和版本清单](scripts/data/sources.json)以及准备脚本，不分发大型基因组。下载到 `raw-data/`，构建到 `reference-data/`。请为原始文件、解压结果和构建暂存预留数十 GB 磁盘空间。

```bash
source backend/.venv/bin/activate                     # Conda 用户执行 conda activate vivo-sgrna-v2
python scripts/download_reference_data.py --list       # 预览来源，不下载
python scripts/download_reference_data.py --raw-dir ./raw-data
python scripts/prepare_reference_data.py \
  --raw-dir ./raw-data --output-dir ./reference-data \
  --release-id catig-reference-2026.09
python scripts/verify_reference_data.py --deep --require-complete
```

首次构建时输出目录应尚不存在。重建已有目录时，显式指定本次发布标识并使用 `--replace`；完整校验后再启动服务：

```bash
python scripts/prepare_reference_data.py \
  --raw-dir /data/catig/raw --output-dir ./reference-data \
  --release-id catig-reference-2026.10 --replace
python scripts/verify_reference_data.py --deep --require-complete
```

默认复用已校验的下载。HGNC、MGI 等来源持续更新；需要复现同一版本时，应保留原始快照、`raw-data/download-inventory.json` 和构建后的 manifest。可按需下载或更新一组数据：

```bash
python scripts/download_reference_data.py --group identifiers --refresh   # 重新获取基因标识符来源
python scripts/prepare_reference_data.py --tss-only --tss-sources ./raw-data/sources.json \
  --output-dir ./reference-data --release-id catig-reference-local-tss
python scripts/prepare_reference_data.py --identifiers-only --raw-dir ./raw-data \
  --output-dir ./reference-data --release-id catig-reference-local-ids
python scripts/verify_reference_data.py --deep --require-complete
```

更新 TSS 数据库后应重建标识符索引。部署机只需要匹配版本的完整 `reference-data/`；生产镜像不包含这些数据。

## 构建镜像

### build.sh

仅构建镜像时无需下载整套参考数据。如果 `raw-data/` 和 `reference-data/` 均无完整工具源码，先执行 `python3 scripts/download_reference_data.py --group tools`。构建机和运行环境的 CRISPRitz 源码版本应一致。

```bash
./scripts/build.sh                                      # 构建前后端镜像；默认 linux/amd64、latest，不推送
./scripts/build.sh --tag release-1 --push               # 使用指定标签并推送；先登录目标 Registry
./scripts/build.sh --platform linux/arm64 --tag release-1-arm64  # 为 ARM64 构建，使用独立标签
./scripts/build.sh --no-cache                           # 不复用镜像构建缓存
./scripts/build.sh --registry registry.example.org \
  --backend-name team/catig-api --frontend-name team/catig-web   # 指定仓库和两个镜像名
./scripts/build.sh --registry '' --backend-name catig-api --frontend-name catig-web  # 本地无前缀镜像名
./scripts/build.sh --help
```

等价的 Make 入口是 `make build` 和 `make push`，额外参数通过 `BUILD_ARGS` 传入。构建脚本读取命令行和 Shell 环境，不自动加载部署用的 `.env`；部署时将构建输出的镜像名和标签填入 `.env`。

## 开发验证

后端路由或请求、响应模型变更后，从仓库根目录同步接口契约和前端类型：

```bash
(cd backend && .venv/bin/vivo-sgrna-api-contract)
pnpm --dir frontend generate:api-types
```

```bash
(cd backend && .venv/bin/ruff check app tests && .venv/bin/ruff format --check app tests && .venv/bin/mypy app && .venv/bin/pytest)
backend/.venv/bin/pytest -q tests                       # 根目录的数据准备脚本测试
(cd frontend && pnpm typecheck && pnpm lint && pnpm test && pnpm build)
```

## 许可证

见 [LICENSE](LICENSE)。第三方工具及参考数据适用各自的许可条件。
