# ContextTSS-CRISPR v2

ContextTSS-CRISPR v2 是面向研究人员的 sgRNA 设计与评估平台，提供 human/mouse 基因组支持以及 CRISPRi、CRISPRa 和 CRISPR-KO 多种设计模式。用户选择实验设计目标，服务端根据已批准的算法 Profile 组合候选生成、活性评分、脱靶评估和文库筛选组件。算法组件通过明确的端口解析，模式策略与具体工具解耦，便于在完成验证后增加新的核酸酶、评分模型或设计模式。系统采用前后端分离架构：Vue 3 用户端负责交互，FastAPI 提供 API，Design Worker 执行长时算法任务，SQLite 保存任务元数据，版本化参考数据保证结果可追溯。

## 项目结构

```text
sgRNA-v2/
├── frontend/          Vue 3 + Vite 用户端
├── backend/           FastAPI、Worker、算法和数据库
├── reference-data/    运行时参考数据（大型文件由部署环境管理）
├── runtime/           SQLite、任务产物和 Worker 运行状态
├── deploy/             Dockerfile、Compose 和 Nginx 配置
├── scripts/            开发、构建、数据准备和校验脚本
├── contracts/          API 接口契约
└── docs/               架构、产品、算法和部署规范
```

## 快速开始

### 运行环境

开发环境要求：

- Python 3.11 及以上（推荐 3.12）
- Node.js 22 及以上、pnpm 10 及以上
- CRISPRitz 工具及与之匹配的参考数据
- 支持 OpenMP 的 GCC（本地算法编译使用；macOS：`brew install gcc`，Debian/Ubuntu：`sudo apt-get install g++`）

后端支持 venv/pip 和 Conda，二者使用同一份项目依赖定义。推荐通过统一入口初始化环境：

```bash
cp -n .env.example .env
./scripts/dev.sh setup --venv
# 或
./scripts/dev.sh setup --conda
```

`--venv` 创建或更新 `backend/.venv`；`--conda` 使用 `backend/environment.yml`，环境名可通过 `VIVO_SGRNA_CONDA_ENV` 指定。环境初始化由 `dev.sh` 统一管理，`scripts/ops/setup_venv.sh` 和 `setup_conda.sh` 作为兼容性包装保留。

已有 `.env` 时保留现有配置。API、Worker、管理员命令和数据库迁移统一读取项目根目录 `.env`，系统环境变量优先。原生开发默认使用根目录的 `runtime/`、`reference-data/` 和 `runtime/app.db`；Compose 显式覆盖容器路径，正式部署的 Cookie 策略读取 `.env`，开发 Compose 使用 HTTP Cookie。SMTP 与任务密钥由两个 Compose 共同读取。

从旧配置升级时，原生开发环境应移除 `.env` 中指向 `/srv/vivo-sgrna/` 的三个路径设置，或改为本机绝对路径，并设置 `VIVO_SGRNA_ENVIRONMENT=development`、`VIVO_SGRNA_ADMIN_COOKIE_SECURE=false`。正式 Compose 会覆盖运行环境及容器路径。自定义数据库时，API、迁移和管理命令使用同一 `VIVO_SGRNA_DATABASE_URL`。

前端依赖安装：

```bash
cd frontend
pnpm install --frozen-lockfile
```

### 启动开发服务

在项目根目录启动 API 和 Design Worker：

```bash
./scripts/dev.sh
```

在另一个终端窗口启动前端：

```bash
cd frontend
pnpm dev
```

用户端默认地址为 `http://127.0.0.1:3320`，API 默认监听 `127.0.0.1:8000`。从其他机器访问开发页面时，将前端绑定到所有网卡：

```bash
cd frontend
pnpm dev --host 0.0.0.0 --port 3320
```

如需将 API 暴露给局域网客户端，使用 `./scripts/dev.sh all --host 0.0.0.0`。生产环境不使用 `dev.sh`，应采用 [部署规范](docs/deployment.md) 中定义的 Compose 流程。

## 接口契约同步

后端 Pydantic 模型和路由是接口契约的来源。后端接口发生变化时，先生成契约，再更新前端类型：

```bash
cd backend
./.venv/bin/vivo-sgrna-api-contract
cd ../frontend
pnpm generate:api-types
```

Conda 环境使用 `conda run -n <环境名> vivo-sgrna-api-contract` 执行契约生成。`--output PATH` 可指定契约输出位置，默认是 `contracts/api-contract.json`。提交前确认 `contracts/api-contract.json` 与 `frontend/src/api/generated/contract.ts` 保持同步。

## 参考数据

生产运行所需的 FASTA、GENCODE GTF、FANTOM5 annotation/coordinate/TPM、liftover 和 CRISPRitz 资源由部署环境提供，Git 仓库仅保存资源清单和小型测试数据。参考数据构建器采用离线模式，输入范围限定为显式路径，运行时资源统一来自 V2 的 `reference-data/`。

脱靶搜索使用 CRISPRitz 2.6.6 的无损种子索引加速实现。参考数据保留原始工具、
`tool/sourceCode/CRISPRofiler/` C++ 源码、完整搜索基因组和 CFD 参数；构建过程保持参考数据只读。
`./scripts/dev.sh all` 或 `./scripts/dev.sh worker` 自动编译并复用 `runtime/native/` 中的本机程序，
源码变化后自动重新编译。Docker 镜像构建时完成 Linux 编译，最终镜像保留运行库、编译产物和源码许可信息，不安装编译器。
编译缓存由源码及平台摘要标识；镜像与挂载参考源码不匹配时，Worker 在领取任务前报错，重新构建镜像即可。

### 基因 ID 映射

输入识别使用本地 HGNC / MGI 映射，并关联当前 GENCODE 注释。API 运行期间无需访问 UniProt。
官方原始文件按以下路径保存，保持 TSV 内容及原有压缩格式：

```text
raw-data/identifiers/
├── human/hgnc_complete_set.txt
├── mouse/MRK_Sequence.rpt
├── mouse/MRK_List2.rpt.gz
└── mouse/MGI_Gene_Model_Coord.rpt
```

来源：[HGNC complete set](https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt)、
[MGI Sequence](https://www.informatics.jax.org/downloads/reports/MRK_Sequence.rpt)、
[MGI 名称与别名](https://www.informatics.jax.org/downloads/reports/MRK_List2.rpt.gz)、
[MGI 基因关联](https://www.informatics.jax.org/downloads/reports/MGI_Gene_Model_Coord.rpt)。
小鼠报告通过 MGI ID 关联，仅导入 Gene / Pseudogene 记录；GRCm39 报告仅用于 ID 映射，设计坐标继续来自项目的 mm10 注释。

已有运行时参考数据时，在项目根目录执行：

```bash
source backend/.venv/bin/activate
python scripts/prepare_reference_data.py --identifiers-only --raw-dir ./raw-data --output-dir ./reference-data --release-id identifiers-2026.09.18
# --identifiers-only 仅更新基因映射；--raw-dir 为包含 identifiers/ 的原始数据目录；
# --output-dir 为已有参考数据目录；--release-id 标记本次映射版本。

python scripts/verify_reference_data.py --require-complete
# 校验文件及映射索引与当前注释的一致性；--deep 可额外核验全部文件内容。
```

Conda 环境先执行 `conda activate <后端环境名>`，再运行相同 Python 命令。
更新时替换以上官方文件、重新执行命令并重启 API；GENCODE/TSS 注释数据库更新后也应重建映射。
构建器先在临时文件中解析和校验，成功后替换 `reference-data/identifiers/identifiers.sqlite3` 并更新资源清单。
来源地址、原始文件 SHA-256、构建时间、映射版本和注释 SHA-256 保存在索引内部；构建失败保留现有索引。
控制台输出关联数量、歧义及未关联数量。多义 ID 保留为歧义，未被当前注释收录的基因不进入设计；纯数字按 NCBI Gene ID 查询，PubMed 文献编号不作为基因标识。

完整构建时，原始数据根目录包含 `identifiers/` 即同步生成映射索引；也可在完整参考数据构建完成后使用上述命令单独准备。

### 构建与校验

TSS 补充注释原始文件保存在 `raw-data/annotations/`，按物种、来源和版本组织：

- `human/mane/v1.5/`：MANE v1.5 summary、版本说明和 GRCh38.p14 染色体名称映射。
- `mouse/refseq/108.20200622/`：GRCm38.p6 RefSeq GFF（包含 Select 标记）、染色体名称映射、发布说明及官方校验清单。
- `mouse/ncbi-gene/2026-09-10/`：NCBI Gene ID 与 Ensembl Gene ID 的映射快照；导入时筛选 taxon `10090` 并检查映射唯一性。
- `mouse/ensembl/100/`：与 GENCODE M25 对应的 Ensembl 100 基因、转录本和表结构元数据，用于读取官方 canonical 转录本标识。

下载地址、文件大小、SHA-256 及校验结果记录在本地 [数据来源清单](raw-data/sources.json)。
`raw-data/` 用于保存原始输入，排除在 Git 和 Docker 构建上下文之外；`reference-data/` 用于保存构建后的运行时资源。
上述目录仅包含新增 TSS 注释。已有完整运行时参考数据时，可仅发布注释更新。在项目根目录激活后端环境后执行：

```bash
source backend/.venv/bin/activate

python scripts/prepare_reference_data.py \
  --tss-only \
  --tss-sources ./raw-data/sources.json \
  --output-dir ./reference-data \
  --release-id contexttss-crispr-reference-2026.09-tss5

python scripts/prepare_reference_data.py --identifiers-only --raw-dir ./raw-data --output-dir ./reference-data --release-id identifiers-2026.09.18

python scripts/verify_reference_data.py --require-complete
```

Conda 环境使用 `conda activate <后端环境名>` 替代上面的 venv 激活命令。
当前运行时注释为 `contexttss-crispr-reference-2026.09-tss4`，包含逐峰身份核验和关联冲突审计。上面的 `tss5` 是下一次重建的示例发布标识。算法优先检查可靠 FANTOM 峰；启用回退后，仅在缺少该基因的 FANTOM 注释时使用通用 TSS。活性或检出比例不足、关联歧义、坐标不可用及候选不足均不触发缺失注释回退。完整规则见 [算法说明](docs/algorithm.md)。更新后重启 API 和 Worker，刷新前端并重新检查任务配置。

本次名称统一只更新算法标识和参考发布清单，数据内容及校验值保持不变。部署时同步 `reference-data/manifests/resources.json` 并更新 API、Worker 和前端，无需重建大数据文件。已有数据的构建目录及来源版本保留原始名称；历史任务快照不改写。发布前等待运行中的任务结束，尚未执行的旧规则任务需取消后重新提交，未提交的草稿需重新检查配置。

`--tss-only` 更新既有参考目录中的注释和 FANTOM 基因身份关联；`--tss-sources` 指定含版本和校验值的原始文件清单；`--release-id` 每次使用新的发布标识。
新数据库、来源归档和 `import-report.json` 保存在 `annotations/tss/<release-id>/`，校验完成后原子切换资源清单。构建失败时现有资源清单保持原状；原数据库保留以供人工回退。

从完整原始数据构建全部运行资源时执行：

```bash
./scripts/prepare_reference_data.py \
  --raw-dir /data/sgrna/raw \
  --tss-sources ./raw-data/sources.json \
  --output-dir ./reference-data \
  --release-id contexttss-crispr-reference-2026.09 \
  --replace

./scripts/verify_reference_data.py --deep --require-complete
```

`--replace` 用于确认替换已有 `reference-data/` 的场景。构建过程先写入临时目录，资源、manifest 和 checksum 全部通过后执行原子替换；校验失败时保留现有目录。

原始输入目录至少包含：

```text
/data/sgrna/raw/
├── annotations/gencode.v48.annotation.gtf.gz
├── annotations/gencode.vM25.annotation.gtf.gz
├── genomes/hg38.fa.gz
├── genomes/mm10.fa.gz
├── liftover/liftOver
├── liftover/hg19ToHg38.over.chain.gz
├── liftover/mm9ToMm10.over.chain.gz
├── fantom5/human/*ann*.txt.gz
├── fantom5/human/*coord*.bed.gz
├── fantom5/human/*tpm*.txt.gz
├── fantom5/mouse/*ann*.txt.gz
├── fantom5/mouse/*coord*.bed.gz
├── fantom5/mouse/*tpm*.txt.gz
└── crispritz/2.6.6/{tool,genomes/{hg38,mm10},pam}/
```

GTF、FASTA 和 FANTOM5 表格支持压缩或未压缩格式。FANTOM5 和 CRISPRitz 目录可分别通过 `--human-fantom-dir`、`--mouse-fantom-dir` 和 `--crispritz-dir` 显式指定。完整参数可通过以下命令查看：

```bash
./scripts/prepare_reference_data.py --help
./scripts/verify_reference_data.py --help
```

`prepare_reference_data.py` 的 `--raw-dir`、`--output-dir`、`--release-id`、`--schema` 用于指定输入、输出和 manifest 版本；`verify_reference_data.py` 的 `--reference-root`、`--manifest` 用于校验非默认目录，`--deep` 计算完整 checksum，`--require-complete` 将 pending checksum 视为失败。

## 开发脚本

以下命令均从项目根目录执行。

### `dev.sh`

```bash
./scripts/dev.sh all
./scripts/dev.sh api
./scripts/dev.sh worker
```

`all` 同时启动 API 和 Worker；`api` 仅启动 FastAPI；`worker` 仅启动 Design Worker；省略模式时默认为 `all`。

```bash
./scripts/dev.sh api --reload
./scripts/dev.sh all --no-reload
```

`--reload` 和 `--no-reload` 控制 API 热重载，生产环境默认关闭。

```bash
./scripts/dev.sh all --no-migrate
```

`--no-migrate` 跳过启动前的 Alembic migration，适用于 migration 已由外部流程完成的环境。

```bash
./scripts/dev.sh api --python /opt/venvs/sgrna/bin/python
```

`--python PATH` 指定 Python 可执行文件；在 `setup --venv` 模式下，它作为创建 venv 的基础 Python。

```bash
./scripts/dev.sh api --host 0.0.0.0 --port 8010
```

`--host HOST` 和 `--port PORT` 覆盖 API 监听地址和端口，端口范围为 `1`–`65535`。`--venv` 和 `--conda` 仅用于 `setup` 模式。

```bash
./scripts/dev.sh --help
```

`-h`/`--help` 显示完整帮助。`VIVO_SGRNA_PYTHON`、`VIVO_SGRNA_API_HOST`、`VIVO_SGRNA_API_PORT` 和 `VIVO_SGRNA_ENVIRONMENT` 可作为运行默认配置；`setup` 模式还支持 `VIVO_SGRNA_BOOTSTRAP_PYTHON`、`VIVO_SGRNA_CONDA` 和 `VIVO_SGRNA_CONDA_ENV`。

首次使用管理后台时，在已配置的后端环境中创建管理员：

```bash
cd backend
./.venv/bin/vivo-sgrna-admin create admin
```

Conda 环境使用 `conda run -n <环境名> vivo-sgrna-admin create admin`。命令会交互式要求输入并确认密码。

查看管理员账户数量：

```bash
./.venv/bin/vivo-sgrna-admin status
```

### `build.sh`

`build.sh` 构建后端和前端生产镜像，默认仅在本地构建；增加 `--push` 后推送。默认 Registry 为 `crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com`，命名空间为 `leeoluo`，目标平台为 `linux/amd64`。

```bash
./scripts/build.sh
```

默认生成以下两个镜像：

```text
crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com/leeoluo/vivo-sgrna-backend:latest
crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com/leeoluo/vivo-sgrna-frontend:latest
```

```bash
docker login crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com
./scripts/build.sh --push
```

`--push` 在两个镜像均构建成功后推送到仓库，执行前完成 Registry 登录。

```bash
./scripts/build.sh --tag 2026.09.04
```

`--tag TAG` 设置镜像标签，默认值为 `latest`。

```bash
./scripts/build.sh --platform linux/amd64 --tag 2026.09.15 --push
```

`--platform linux/amd64` 构建 x86-64 Linux 服务器镜像。在 Apple Silicon 上构建时，Docker 需要支持目标平台仿真，原生算法编译可能较慢。

```bash
./scripts/build.sh --platform linux/arm64 --tag 2026.09.15-arm64 --push
```

`--platform linux/arm64` 构建 ARM64 Linux 镜像。每次构建一个平台，前后端使用同一平台；不同平台使用不同标签，避免互相覆盖。`VIVO_SGRNA_BUILD_PLATFORM` 可设置默认目标平台。

```bash
./scripts/build.sh --registry registry.example.com --tag 2026.09.04 --push
```

`--registry REGISTRY` 覆盖 Registry 前缀，默认镜像仓库名仍为 `leeoluo/vivo-sgrna-backend` 和 `leeoluo/vivo-sgrna-frontend`。推送到其他 Registry 前也需先登录对应地址。

```bash
./scripts/build.sh --registry '' --backend-name vivo-sgrna-backend --frontend-name vivo-sgrna-frontend
```

空的 `--registry ''` 移除 Registry 前缀；此示例生成无命名空间的本地镜像 `vivo-sgrna-backend:latest` 和 `vivo-sgrna-frontend:latest`。

```bash
./scripts/build.sh --backend-name team/sgrna-api --frontend-name team/sgrna-web --tag candidate
```

`--backend-name NAME` 和 `--frontend-name NAME` 覆盖默认镜像名称。

```bash
./scripts/build.sh --no-cache --tag candidate
```

`--no-cache` 禁用 Docker 构建缓存。`-h`/`--help` 显示完整帮助；`VIVO_SGRNA_IMAGE_TAG`、`VIVO_SGRNA_REGISTRY`、`VIVO_SGRNA_BACKEND_IMAGE_NAME` 和 `VIVO_SGRNA_FRONTEND_IMAGE_NAME` 可作为默认配置。

构建脚本从命令行参数和 Shell 环境读取配置，不自动加载 `.env`。脚本结束时输出正式 Compose 所需的完整镜像变量；使用自定义仓库或标签时，将输出同步到部署 `.env`。

后端生产依赖固定在 `backend/requirements-docker.lock`，Docker 构建使用该清单并执行 `pip check`。升级依赖时同步检查 `pyproject.toml` 和锁定清单，再运行后端测试与镜像验证。原生开发仍按 `pyproject.toml` 安装依赖。

## Docker 运行

以下命令均在 `sgRNA-v2` 根目录执行。正式部署使用 `deploy/compose.yml` 拉取已发布镜像，部署机无需运行构建脚本。

已有默认 `deploy` 项目的环境，首次升级前先按[部署项目名与停止行为](#部署项目名与停止行为)完成项目切换。

```bash
cp -n .env.example .env
```

部署前配置任务访问令牌密钥、并发参数、通知地址等环境变量，并准备好 `reference-data/` 与 `runtime/`。已有 `.env` 会被保留；其镜像配置应为：

```dotenv
VIVO_SGRNA_BACKEND_IMAGE=crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com/leeoluo/vivo-sgrna-backend
VIVO_SGRNA_FRONTEND_IMAGE=crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com/leeoluo/vivo-sgrna-frontend
VIVO_SGRNA_IMAGE_TAG=latest
```

镜像地址不含标签，标签由 `VIVO_SGRNA_IMAGE_TAG` 单独设置。生产发布建议使用已经推送的固定版本标签，例如 `2026.09.15`。

正式部署默认映射前端 `3080:80`、后端 `3081:8000`。后端宿主机端口可通过 `.env` 中的 `VIVO_SGRNA_API_PUBLISHED_PORT=3081` 调整；容器内仍监听 `8000`，完整 Compose 的前端代理继续使用 `http://api:8000`。`VIVO_SGRNA_API_PORT` 用于原生开发服务，与 Docker 端口映射分别配置。生产环境应通过防火墙限制后端映射端口，仅允许前端服务器及受信任的运维来源访问。

```bash
docker login crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com
make deploy
```

`--env-file .env` 显式提供 Compose 镜像、标签和端口变量；服务内的 `env_file` 用于容器环境注入，两者用途不同。已导出的同名 Shell 变量优先于 `.env`，因此启动前使用 `config --images` 核对解析后的镜像地址。

更新在维护窗口进行，先等待运行中的任务结束，再修改 `.env` 中的版本标签并执行 `make deploy`。该命令先校验配置、拉取镜像，成功后才启动服务并显示状态。继续使用 `latest` 时同样会先拉取镜像。本机构建后可执行 `make up`，镜像地址和标签须与构建输出一致。

### 管理员登录与 HTTP / HTTPS

根目录 `.env` 中的 `VIVO_SGRNA_ADMIN_COOKIE_SECURE` 应与浏览器实际访问协议一致：

```dotenv
# 通过 HTTP + IP 在受信任内网访问
VIVO_SGRNA_ADMIN_COOKIE_SECURE=false
# 启用 HTTPS 后改为 true
```

HTTPS 部署设置为 `true`；正式 Compose 在该变量未设置时默认使用 `true`。`true` 时浏览器仅通过 HTTPS 发送登录 Cookie，使用普通 HTTP + IP 访问会导致登录状态无法保持。HTTP 不加密密码和会话，仅用于受信任网络；公网部署应配置 HTTPS。

更新服务器上的 `deploy/compose.yml` 和 `.env` 后应用配置：

```bash
make up SERVICES=api
```

该操作会按需重建 API 容器，短暂中断 API 请求，不重启 Worker；无需重新构建镜像或创建管理员。刷新页面后重新登录。普通 `docker compose restart` 不会应用新的容器环境变量。

### Make 部署命令

需要安装 Make、Docker Engine 和 Docker Compose v2。根目录 `Makefile` 复用 `scripts/build.sh` 构建镜像，复用正式 `deploy/compose.yml` 部署服务；不运行开发服务。部署命令读取根目录 `.env`，构建命令沿用脚本参数和 Shell 环境配置，不自动读取 `.env`。直接执行 `make` 或 `make help` 查看帮助。

```bash
make build
```

构建前后端生产镜像，默认标签 `latest`、平台 `linux/amd64`，不推送、不启动服务。构建机需要项目源码及原生算法编译所需的参考源码。

```bash
make build BUILD_ARGS="--tag 2026.09.15 --platform linux/amd64 --no-cache"
```

`BUILD_ARGS` 原样传给 `build.sh`；此例指定标签、目标平台并禁用构建缓存。完整参数见 [`build.sh`](#buildsh)。

```bash
make push BUILD_ARGS="--tag 2026.09.15 --platform linux/amd64"
```

重新执行镜像构建，两份镜像均构建成功后推送；构建缓存仍会复用。执行前登录镜像仓库，完成后将输出的镜像地址和标签同步到部署 `.env`。`make deploy` 仍只拉取并启动已发布镜像，不触发构建。

```bash
make check
```

校验 Compose 配置并显示最终镜像地址，不输出环境变量和密码，不启动容器。

```bash
make pull
```

拉取已发布镜像，不重启服务。

```bash
make up
```

启动服务或应用配置变更，不构建镜像；镜像在本机不存在时，Compose 可能自动拉取。配置变更可能重新创建容器。

```bash
make deploy SERVICES="api worker"
```

仅部署后端 API 和 Worker。省略 `SERVICES` 时部署全部服务；`SERVICES` 接受 `api`、`worker`、`frontend`，Compose 保留服务间的依赖关系。

```bash
make ps
make logs SERVICES=worker
```

查看服务状态，或持续查看 Worker 最近 100 行日志。省略 `SERVICES` 时查看全部服务，`Ctrl+C` 退出日志查看。

```bash
make admin ADMIN_USER=moryu
```

在 API 启动并完成数据库迁移后创建管理员，交互式输入密码；`ADMIN_USER` 默认为 `admin`。

```bash
make stop SERVICES="api worker"
```

停止指定服务并保留容器，省略 `SERVICES` 时停止全部服务。运行中的计算会被中断，恢复服务使用 `make up`。

```bash
make down
```

停止并移除整个正式项目的容器和网络，保留宿主机 `runtime/` 和参考数据。此命令作用于整个项目，不使用 `SERVICES` 筛选，也不删除镜像或数据卷。

### Docker 开发联调

本地 Docker 联调使用包含源码挂载和热更新的 `deploy/compose.build.yml`：

```bash
docker compose -f deploy/compose.build.yml up --build
```

Docker 开发环境使用独立的 `runtime-dev/` 保存数据库、任务和心跳，与正式 `runtime/` 隔离；参考数据只读共享。首次启动开发环境会创建空数据库，管理员需单独创建。开发 Compose 默认关闭邮件发送，防止调试任务发出真实通知。

```bash
docker compose -f deploy/compose.build.yml exec api vivo-sgrna-admin create admin
```

此命令在开发数据库中创建管理员，不影响正式账号。

正式 Compose 将 `reference-data/` 以只读卷挂载，将 SQLite 和任务产物写入 `runtime/`。每个服务的容器日志按单文件 10 MB、保留 3 个文件轮转。Nginx、升级回退、备份恢复和安全要求见 [部署规范](docs/deployment.md)。

### 部署项目名与停止行为

正式项目名为 `vivo-sgrna`，开发项目名为 `vivo-sgrna-dev`。若此前使用默认项目名 `deploy`，首次升级先在维护窗口确认并停止旧项目，再启动新项目：

```bash
docker compose --env-file .env -p deploy -f deploy/compose.yml ps
docker compose --env-file .env -p deploy -f deploy/compose.yml down
docker compose --env-file .env -f deploy/compose.yml up -d
```

确认旧项目属于本应用且运行任务已经结束后再执行 `down`；此命令不删除宿主机 `runtime/`。避免旧、新 Worker 同时访问生产队列。已导出的 `COMPOSE_PROJECT_NAME` 或命令行 `-p` 会覆盖文件中的项目名。

API 与 Worker 的停止宽限期为 30 秒。Worker 收到停止信号后停止领取任务并终止算法子进程，未完成任务标记为“已中断”，由用户显式重试。这不代表支持计算断点续跑；常规更新仍应等待任务结束。进程被强制终止时，由现有租约过期机制恢复任务状态。

### 前端独立部署

前端镜像支持启动时通过 `API_URL` 指定后端地址。同一镜像可用于不同环境，修改地址后重新创建前端容器即可，无需重新编译。默认值 `http://api:8000` 用于完整 Compose 部署。

在前端服务器单独运行镜像：

```bash
docker run -d --name vivo-sgrna-frontend --restart unless-stopped \
  -p 3080:80 \
  -e API_URL=https://api.example.org \
  crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com/leeoluo/vivo-sgrna-frontend:latest
```

`-p 3080:80` 设置前端访问端口；`API_URL` 填写前端容器可访问的后端地址，如 `http://10.0.0.20:3081` 或 `https://api.example.org`，不带 `/api`、其他路径或末尾斜杠。容器中的 `127.0.0.1` 指向容器自身，不代表后端服务器。HTTPS 上游需要有效证书，Nginx 会验证证书并发送 SNI。

浏览器仍请求前端同域的 `/api/v1/...`，由前端 Nginx 转发到后端，因此管理员 Cookie、CSRF 校验、下载及基因识别流沿用现有逻辑，无需开放浏览器跨域访问。生产前端入口仍须由部署平台提供 HTTPS。

后端服务器执行以下命令，只启动 `api` 和 `worker`，默认通过宿主机 `3081` 端口提供 API 访问：

```bash
docker compose --env-file .env -f deploy/compose.yml up -d api worker
```

前端服务器不需要部署数据库或参考数据。邮件启用时，将后端 `VIVO_SGRNA_EMAIL_FRONTEND_BASE_URL` 设置为用户访问的前端网址。

完整 Compose 部署可在根目录 `.env` 中设置 `API_URL`；配置变更后执行：

```bash
docker compose --env-file .env -f deploy/compose.yml up -d --no-deps frontend
```

独立前端使用上面的 `docker run` 方式；完整 Compose 仍保留前端等待本地 API 健康的启动依赖。新配置能力需要先构建并发布本次更新后的前端镜像。

本地前端开发连接远程后端时，在 `frontend/` 目录执行：

```bash
VITE_API_PROXY_TARGET=http://10.0.0.20:3081 pnpm dev
```

该变量设置 Vite 开发代理，修改后重启开发服务。生产容器使用 `API_URL`，不读取 Vite 开发代理变量。现有 `VITE_API_BASE_URL` 属于编译时的浏览器请求前缀；独立部署保持其为空，使用代理即可完整支持用户端和管理端。

直接部署静态文件时，使用 `deploy/nginx/vivo-sgrna.conf`，将其中 `proxy_pass` 改为后端地址；使用 HTTPS 上游时同步配置 SNI 和证书验证。

## 邮件通知

任务审阅页可以填写可选通知邮箱。任务完成、失败或取消后，Design Worker 会发送包含状态和任务访问链接的邮件；未填写邮箱的任务不发送邮件。

SMTP 默认配置放在 `.env`，复制 `.env.example` 后按实际邮件服务修改：

```bash
VIVO_SGRNA_EMAIL_ENABLED=true
VIVO_SGRNA_SMTP_HOST=smtp.example.org
VIVO_SGRNA_SMTP_PORT=587
VIVO_SGRNA_SMTP_USERNAME=notify@example.org
VIVO_SGRNA_SMTP_PASSWORD=从密钥管理系统注入
VIVO_SGRNA_SMTP_SENDER=notify@example.org
VIVO_SGRNA_SMTP_USE_TLS=true
VIVO_SGRNA_SMTP_USE_SSL=false
VIVO_SGRNA_EMAIL_FRONTEND_BASE_URL=https://sgrna.example.org
```

邮箱配置属于部署配置，不在管理后台修改。修改 SMTP 账号、密码或其他参数后，需要重启 API 和 Design Worker 使配置同时生效。SMTP 密码只从项目根目录 `.env` 或部署环境的密钥管理系统读取，不会保存到 SQLite。通知由 Worker 内独立循环发送，失败自动退避重试；发送进程中断后回收过期发送租约。SMTP 为至少一次投递，极端断连情况下可能收到重复邮件。

## 运行维护

部署后检查 Python 依赖、数据库 migration 和参考资源：

```bash
./scripts/ops/verify_install.sh
```

备份 SQLite、任务产物和资源 manifest：

备份与恢复均在维护窗口执行：先停止 API、Worker 和任务清理进程，保证数据库与任务文件处于同一静止状态。Docker 环境执行 `docker compose --env-file .env -f deploy/compose.yml stop api worker`；恢复完成后再启动服务。

```bash
./backend/.venv/bin/python scripts/ops/backup_runtime.py \
  --runtime-dir runtime \
  --reference-data-dir reference-data \
  --output /backup/vivo-2026-09-04.tar.gz
```

从归档恢复到指定目录：

```bash
./backend/.venv/bin/python scripts/ops/restore_runtime.py /backup/vivo-2026-09-04.tar.gz \
  --runtime-dir runtime-restore
```

`backup_runtime.py` 的 `--runtime-dir`、`--reference-data-dir` 和 `--output` 指定备份范围与文件；归档包含 `app.db`、`tasks/`、资源 manifest 和逐文件校验清单。输出文件放在 runtime 之外，每次使用新文件名。自定义数据库应位于所选 runtime 的 `app.db`，其他数据库布局需单独备份。

`restore_runtime.py` 的第一个参数为归档文件，`--runtime-dir` 指定独立恢复目录。脚本先在同级临时目录校验文件清单、SHA-256 和 SQLite 完整性，再切换目录。

```bash
./backend/.venv/bin/python scripts/ops/restore_runtime.py /backup/vivo-2026-09-04.tar.gz \
  --runtime-dir runtime --replace
```

`--replace` 替换已有 runtime，同时将旧目录保留为 `runtime.previous-<唯一编号>`，脚本输出其位置；确认恢复结果后由管理员处理旧副本。缺少校验清单的历史归档需要重新生成完整备份。备份不包含大型参考数据、`.env` 或任务密钥；恢复时应另外提供匹配的参考数据版本和原任务密钥。

任务到期由 Design Worker 每天自动清理，默认北京时间（UTC+8）02:00，可在「后台管理 → 运行设置 → 每日清理时间」调整，保存后 1 分钟内生效，无需重启 Worker。当天已执行时，新时间从次日采用；服务恢复时若已过当天设定时间且尚未执行，会补执行一次。`.env` 中 `VIVO_SGRNA_TASK_RETENTION_DAYS=30` 表示已结束任务的最后更新时间超过 30 天后进入清理范围；运行中的任务保留。无需另配定时脚本。

用户可在任务列表中删除已结束的任务，需持有原任务访问凭据并确认删除；排队或运行中的任务应先取消。删除会使所有任务访问链接失效，并移除当前浏览器的任务记录和凭据。已过期或凭据失效的记录可单独从本地移除。

需要人工检查或提前执行维护时，可使用原有后端 CLI：

```bash
cd backend
./.venv/bin/vivo-sgrna-maintenance status
./.venv/bin/vivo-sgrna-maintenance prune --dry-run
```

`status` 检查运行时数据库；`prune` 清理保留期外的终态任务，建议先使用 `--dry-run` 预览，再执行实际清理；`--retention-days DAYS` 可临时覆盖保留天数。Conda 环境使用 `conda run -n <环境名> vivo-sgrna-maintenance ...`。

自动清理、用户删除及 CLI 共用删除服务，重新核对状态并避开发送中的通知。数据库提交成功后才清理任务文件；文件失败或进程中断后，通过 `runtime/task-deletions/` 中的待清理标记自动重试。仅处理带有效标记且数据库中已不存在的任务目录，不扫描删除其他目录。其他任务仍引用的预检记录保留，独立备份不随任务删除。

## 质量检查

后端：

```bash
cd backend
./.venv/bin/ruff check app tests
./.venv/bin/ruff format --check app tests
./.venv/bin/mypy app
./.venv/bin/pytest
```

前端：

```bash
cd frontend
pnpm typecheck && pnpm lint && pnpm test && pnpm build
```

根目录数据脚本测试：

```bash
backend/.venv/bin/pytest -q tests
```

## 文档

- [总体架构](docs/architecture.md)：系统边界、目录结构和进程职责。
- [前端架构](docs/frontend.md)：Vue 模块、路由、状态、组件和测试约定。
- [后端架构](docs/backend.md)：FastAPI、SQLite、Worker、认证和管理后台。
- [任务流程](docs/product/design-workflow.md)：任务提交、状态、结果和用户流程。
- [算法规范](docs/algorithm.md)：算法 Profile、参考资源、流水线、产物和复现要求。
- [部署规范](docs/deployment.md)：生产 Compose、Nginx、备份、升级、安全和故障演练。
- [文档中心](docs/README.md)：规范文档和历史资料索引。
