# V1/V2 参考数据审计

## 1. 结论

V2 已完整迁移 V1 运行时实际需要的处理后参考数据，目录名称和 manifest 结构经过重新组织，但核心数据内容保持一致。V2 不是 V1 目录的逐文件复制：V1 的原始 FANTOM5 输入文件位于项目外部路径，V2 当前保留的是已经构建完成的 SQLite、NumPy 矩阵和 liftover 审计结果。

因此当前结论分为两层：

| 范围 | 结论 |
| --- | --- |
| V2 运行任务 | 完整，human/mouse、CRISPRi/a/KO、候选生成、FANTOM5、GENCODE、CRISPRitz 和 CFD 所需数据均已登记 |
| 从原始文件重建 V2 数据 | 条件完整，GENCODE、基因组 archive、chain 和 liftover 工具已在 V2；V1 原始 FANTOM5 annotation/coordinate/TPM 文件不在 V1 项目目录中，需另外归档才能重建 |
| V1 UI 示例结果 | 不属于运行时参考数据；V2 使用真实 FANTOM5 context 配置，不依赖 V1 预计算结果 |

审计只比较目录、manifest、文件大小、数量、数据库元数据和已有 checksum，没有读取大型 FASTA、GTF、TPM 矩阵的完整内容。

## 2. V1 运行时数据与 V2 映射

| V1 数据 | V1 代码用途 | V2 位置 | 状态 |
| --- | --- | --- | --- |
| `local_data/processed/hg38.fa` + `.fai` | 人基因组随机访问、候选枚举 | `reference-data/genomes/human/hg38/genome.fa` + `.fai` | 已迁移 |
| `local_data/processed/mm10.fa` + `.fai` | 小鼠基因组随机访问、候选枚举 | `reference-data/genomes/mouse/mm10/genome.fa` + `.fai` | 已迁移 |
| `local_data/processed/gene_models.sqlite3` | 基因解析、转录本/CDS 选择 | `reference-data/annotations/gene-models.sqlite3` | 已迁移 |
| `local_data/processed/fantom5.sqlite3` | context、peak、TPM 证据查询 | `reference-data/expression/fantom5/fantom5.sqlite3` | 已迁移 |
| `fantom5_human_tpm.float32.npy` | 人 FANTOM5 表达矩阵 | `expression/fantom5/matrices/human.float32.npy` | 已迁移 |
| `fantom5_mouse_tpm.float32.npy` | 小鼠 FANTOM5 表达矩阵 | `expression/fantom5/matrices/mouse.float32.npy` | 已迁移 |
| `fantom5_*_samples.json` | 样本/背景展示 | `expression/fantom5/catalogs/*.samples.json` | 已迁移 |
| `fantom5_*_summits.bed`、`*_unmapped.bed` | liftover 结果和审计 | `expression/fantom5/liftover-evidence/` | 已迁移 |
| `crispritz_*_chroms/` | CRISPRitz 搜索基因组 | `offtarget/crispritz/2.6.6/genomes/{hg38,mm10}/` | 已迁移 |
| `crispritz_pam_ngg.txt` | SpCas9 NGG PAM | `offtarget/crispritz/2.6.6/pam/ngg.txt` | 已迁移 |
| CRISPRitz `searchBruteForce`、CFD pkl | 脱靶搜索和 CFD | `offtarget/crispritz/2.6.6/tool/` 及 manifest 指定参数文件 | 已迁移 |

## 3. 一致性证据

V1 `portable_manifest.json` 中列出的关键 SHA-256 与 V2 manifest 完全一致：

- FANTOM5 SQLite：`7698c86d...2d43255a8`
- GENCODE gene models SQLite：`960802d...ecaa4576e`
- human/mouse TPM 矩阵：分别为 `00acd7a4...`、`83ca81b3...`
- hg38/mm10 FASTA：分别为 `5be01555...`、`db16cb46...`

另外通过文件元数据核对：

- human CRISPRitz genome：455 个文件，3,273,481,150 bytes，V1/V2 一致；
- mouse CRISPRitz genome：66 个文件，2,785,490,220 bytes，V1/V2 一致；
- CRISPRitz tool distribution：当前发布包含跨平台启动器、Linux 与 macOS 原生二进制；V2 manifest 已记录新的文件数量、大小和校验值，不再声称与 V1 目录逐文件一致；
- FANTOM5 数据库、矩阵、样本目录、summit/unmapped BED 和 genome index 文件大小一致。

## 4. V1 中不需要迁移到 V2 的数据

### 4.1 构建期原始 FANTOM5 文件

V1 `backend/config.py` 引用的 FANTOM5 annotation、coordinate 和 TPM 压缩文件位于外部目录：

```text
FANTOM5_human/hg19.cage_peak_phase1and2combined_*.gz
FANTOM5_mouse/mm9.cage_peak_phase1and2combined_*.gz
```

这些文件由 `scripts/build_local_data.py` 转换为 V1 的 `fantom5.sqlite3`、TPM NumPy 矩阵和 liftover BED。V2 运行时读取转换后的数据，不需要再次读取原始表格。

### 4.2 空文件和旧兼容文件

V1 `local_data/processed/fantom.sqlite` 与 `fantom.sqlite3` 是 0 bytes 空文件，V1 配置实际使用的是 `fantom5.sqlite3`。V2 没有迁移这两个空文件，属于正确的清理。

### 4.3 V1 预计算示例

`V1/assets/precomputed/myh7_crispri_heart_tss.json` 是前端展示用的预计算结果，不是参考数据。V2 的 `designExample.ts` 只保存可提交的示例配置，任务仍通过真实 API、FANTOM5、GENCODE、FASTA 和 CRISPRitz 流程执行。

### 4.4 V1 构建脚本

V1 的 `build_local_data.py`、`split_reference_fasta.py` 和 portable bundle 脚本服务于 V1 数据加工与打包，不属于 V2 运行时数据。V2 使用 manifest、registry 和部署脚本管理已构建资源。

## 5. 仍需补充的可重建性资产

V2 的 `scripts/prepare_reference_data.py` 已提供离线重建入口。它只接受
`--raw-dir` 和显式的 FANTOM5/CRISPRitz 输入，不会读取 V1 路径或联网下载；
构建结果写入临时目录，生成 manifest 和校验值后再替换目标目录。原始输入仍
需要由数据维护方单独归档。

如果目标是让 V2 在另一台机器上从原始 FANTOM5 表格重新构建数据库，需要单独归档 human/mouse 的三类 FANTOM5 原始文件，并为它们增加来源、版本、大小和 SHA-256。当前这些文件不应从 V1 配置中的绝对路径推断，也不应在运行时自动下载。

在只要求运行 V2 任务的部署中，现有 V2 reference-data 已满足需求。SQLite 的 `-wal`/`-shm` 文件属于运行时 sidecar，不是 manifest 资源；备份时应在数据库 checkpoint 后按运维文档处理。
