# CATIG v2 科学算法设计

> 状态：Maintained（候选设计与计算证据评估；合成导出为独立扩展）  
> 适用范围：`backend/app/design`、资源 adapter、Worker 与科学测试  
> 关联文档：[项目架构](architecture.md) · [参考数据准备](../README.md#参考数据)

## 1. 目标与范围

算法必须能够由 Worker、CLI 和测试通过同一入口调用，并满足：

- 相同规范、Profile、资源快照和运行版本产生确定性结果。
- 所有科学行为由独立、版本化的 v2 Profile 定义。
- 生成、过滤、评分、脱靶和最终选择全程可追溯。
- 设计模式通过模式注册表扩展；核酸酶、候选生成器、评分器、脱靶引擎和选择策略通过组件接口扩展。
- 未执行的模型统一输出 `not_run` 状态，分数字段保持缺失。

当前 capabilities 发布 human/mouse 的 CRISPR-KO、CRISPRi 和 CRISPRa，统一使用 SpCas9 NGG、CRISPRitz 2.6.6 与 CFD/MIT 风险模型。模式元数据和组件组合由 `app/design/registry.py` 提供。

文中 CRISPRitz `2.6.6` 为历史组件/资源标识。实际源码及评分文件锁定上游提交 `eb51077e678ca7960d8302e3d4ba0103a6512b2d`，与现有算法所用内容一致，来源及逐文件校验值见 `scripts/data/sources.json`。

科学阈值以批准后的版本化 Profile、证据说明和金标准为唯一规范；本文定义结构和验证流程。

当前 `approved` 表示工程实现与计算规则已冻结，不代表已通过湿实验或外部预测性能验证。活性分数是用于候选排序的透明代理分数；特异性 `passed` 表示搜索范围内恰有一个完全匹配位点，且 CFD/MIT 特异性均 ≥50。该阈值是固定计算准入规则；错配风险仍需结合命中数量及适用边界独立评估，结果不构成脱靶安全保证。

发布验收分为两层：小型固定数据覆盖 human/mouse × CRISPRi/CRISPRa/CRISPR-KO 的工程行为；正式参考数据上的代表性任务与外部实验或已发表结果用于科学验证。自动化工程测试通过不等同于后者完成。当前仍需完成正式数据与外部证据的科学验收。

## 2. 模块与依赖

```text
backend/app/
├── design/
│   ├── models.py            # DesignSpecification、候选和结果模型
│   ├── registry.py          # 设计模式、能力和组件组合注册表
│   ├── strategies.py        # 模式专属 target/preflight 和候选构建策略
│   ├── components.py        # 算法端口、组件解析和当前实现适配器
│   ├── activity.py          # 版本化 activity model
│   ├── nuclease.py          # 核酸酶/PAM/cut-site Profile
│   ├── validation.py        # 输入与跨字段规则
│   ├── pipeline.py          # Worker、CLI和测试共享的流水线入口
│   ├── library.py           # 固定候选池去重、分批完整评估
│   ├── selection.py         # 全局 bin-aware 两阶段选择与审计
│   ├── bed.py               # 共享 BED6 解析与参考基因组坐标校验
│   ├── regulatory_context.py # 基于固定转录本注释的其他基因 TSS 窗口重叠检查
│   ├── candidates.py        # target region、双链枚举、过滤和排序
│   ├── offtarget.py         # CRISPRitz、CFD/MIT和风险汇总
│   ├── results.py           # 最终选择、QC和结构化结果
│   ├── genome.py            # 受控FASTA随机访问
│   ├── gene_catalog.py      # GENCODE基因、转录本与CDS证据
│   ├── fantom.py            # FANTOM5表达语境与峰证据
│   ├── tss.py               # 预检查与执行共用的 TSS 来源决策
│   ├── transcript_catalog.py # 只读 MANE / RefSeq / canonical 注释查询
│   └── preflight.py         # 科学预检
└── resources/               # FASTA、GENCODE、FANTOM和CRISPRitz adapter
```

```text
Worker / CLI / tests → design.pipeline
design.pipeline      → design modules / resources
```

`design` 模块的依赖范围限定为领域模型、算法规则和显式资源输入。FastAPI、SQLAlchemy ORM、管理员、环境变量和 HTTP DTO 均在调用边界完成转换。当前保持小型扁平目录；当某一职责形成多个可替换实现时，再拆分子目录或稳定端口。

## 3. 流水线入口与协作对象

```python
def run_design_pipeline(
    specification: DesignSpecification,
    *,
    task_id: str,
    reference_release_id: str,
    resources: PipelineResources,
    output_directory: Path,
    threads: int,
    timeout_seconds: int,
    progress: ProgressCallback | None,
) -> PipelineRun: ...
```

入口参数全部显式传入。Worker 负责把任务记录和资源 registry 转换为 `DesignSpecification`、`PipelineResources` 与运行限制；流水线返回结构化结果、QC 和产物路径。

核心协作对象：

```text
DesignSpecification / PipelineResources / PipelineRun
IndexedFasta / FantomCatalog / GeneCatalog
RegulatoryCandidateSet / KnockoutCandidateSet / CandidateEvaluation
CrispritzResources / GuideSpecificity
DesignResultDocument / QcDocument
```

接口使用领域术语表达能力。模式注册表负责产品级模式边界；组件接口负责可替换的科学实现。测试主要调用 `run_design_pipeline`、模式定义或稳定规则函数。

首期组件边界：

```text
ModeRegistry          → CRISPRi / CRISPRa / CRISPR-KO
NucleaseProfile       → SpCas9 + NGG
CandidateGenerator    → SpCas9-NGG candidate generator
ActivityModel         → 模式专属 TSS/CDS 透明代理
OffTargetEngine       → CRISPRitz 2.6.6 + lossless candidate seed index
SpecificityModel      → CFD + MIT
SelectionPolicy       → balanced library selection
```

组件边界是小型、显式的 Python Protocol，而不是动态插件系统：

```text
CandidateGenerator.regulatory / knockout
ActivityModel.regulatory_score / knockout_score
OffTargetEngine.search
SpecificityModel.score
SelectionPolicy.select
```

流水线先通过 `algorithm_profile_for(id, version)` 解析批准的不可变 Profile，再由
`MODE_REGISTRY.resolve_components()` 根据模式声明的组件 ID 返回一次性解析的
`ResolvedDesignComponents`。组件 ID 与 `AlgorithmProfile` 一起写入结果 provenance；
组件内部可通过依赖注入替换外部命令 runner 或测试 scorer，但生产路径始终使用
资源 registry 提供的 CRISPRitz 和 CFD/MIT 实现。保留 `build_*_shortlist`、
`run_crispritz`、`score_crispritz_targets` 和 `finalize_selection` 作为稳定的低层
函数入口，便于 CLI、单元测试和渐进迁移。

## 4. 领域对象

使用不可变 dataclass 或等价模型：

```text
DesignSpecification
AlgorithmProfile
ReferenceSnapshot
ResolvedGene
TargetRegion
TssEvidence / TranscriptEvidence
GuideCandidate
FilterDecision / ActivityScore
OffTargetHit / OffTargetSummary
SelectionDecision / SelectedGuide
GeneDesignResult / DesignResult
QcFinding
```

候选不同阶段通过稳定 `candidate_id` 关联，并使用以下结构化对象承载阶段数据：

```text
CandidateCore
├── EnumerationEvidence
├── FilterDecision[]
├── ScoreRecord[]
├── OffTargetSummary
└── SelectionDecision
```

必须区分 `not_run`、`not_applicable`、无结果和执行失败。

## 5. 坐标与序列规范

- 内部区间统一 0-based、half-open `[start, end)`。
- strand 使用 `+` / `-` 稳定枚举。
- 1-based 导出只在 exporter 转换，并在列名/manifest 标明。
- `guide_sequence` 始终表示用于合成的 5'→3' spacer。
- genomic sequence、PAM、strand 和 cut site 分字段记录。
- cut site 以 nuclease Profile 为唯一计算来源，通用枚举器只消费 Profile 规则。
- 反向互补只使用一个经过性质测试的实现。
- 边界查询必须校验 contig 长度，并将负索引或越界请求转换为显式错误。

## 6. Algorithm Profile

Profile 是一组经过批准的组件组合，固定以下科学行为：

- ID、语义版本和支持能力。
- TSS/CDS、target region 和边界规则。
- PAM、枚举和序列过滤规则。
- activity scorer 及模型/参数 checksum。
- shortlist 规则和上限。
- off-target engine、参数和版本。
- CFD/风险模型 checksum。
- final selection policy、阈值和 tie-breaker。
- 输出 schema version。

Profile 与 Design Mode 的关系：

```text
AlgorithmProfile
└── mode_id
    ├── target / preflight policy
    ├── nuclease profile
    ├── candidate generator
    ├── activity model
    ├── off-target engine
    ├── specificity model
    └── selection policy
```

当前用户只选择 `mode_id`。执行时使用任务中固定的 Profile ID/version，通过 `component_map_for(mode)` 获取版本化组件组合，再由小型 ID → 工厂映射解析真实实现。未知 ID 或解析结果与 Profile 不符时立即失败；当前模式默认值的变化不改写历史 Profile 的组件选择。只有经过验证的第二个实现才会增加新的组件 ID 或 Profile 版本。

首期：

| Profile | 状态 | 责任 |
| --- | --- | --- |
| `contexttss-crispr-v2@0.9.0` | Approved（工程实现与当前计算规则冻结） | 仅缺失注释触发 TSS 回退、核基因组靶点限定、位置分箱候选池、CFD/MIT 双阈值、全局两阶段选择；实验安全性需独立验证 |

Profile 是服务端登记的不可变配置。`contexttss-crispr-v2@0.9.0` 固定 TSS 注释缺失回退规则、核基因组靶点范围、支持模式、SpCas9/NGG、CRISPRitz 2.6.6、CFD/MIT、最大 3 mismatch、结果 schema 1.4 及排序/过滤规则；搜索组件标识为 `crispritz-2.6.6-seed-v1`。管理后台提供已批准版本的查看、启用和默认版本切换；阈值编辑与插件安装属于后续独立评审范围。

版本规则：科学结果变化升级 minor/major；工程修复升级 patch；资源变化记录在 `ReferenceSnapshot`，算法版本保持独立。

### 核基因组靶点范围

Profile 0.8.0 在基因解析后、TSS/CDS 证据选择前，使用当前 GENCODE 查询库中所选物种的基因染色体排除线粒体基因组靶点，覆盖 CRISPRi、CRISPRa、CRISPR-KO 和自定义 TSS。识别 `chrM`、`chrMT`、`M`、`MT`（忽略大小写），以及 hg38 的 `NC_012920` / `NC_012920.1`、mm10 的 `NC_005089` / `NC_005089.1`。基因名称、蛋白功能和 TSS 回退结果不参与范围判定；核编码的线粒体功能相关基因仍可设计。

预检将这些基因记录为 `MITOCHONDRIAL_TARGET_UNSUPPORTED`，复用 `skipped_targets` 和 `TARGETS_SKIPPED` 确认流程；混合输入仅提交其余可执行基因，全部被排除时以 `NO_READY_TARGETS` 阻止提交。正式计算入口再次检查冻结规范中的可执行列表，拒绝绕过预检的线粒体靶点。被排除项保留在任务规范、结构化结果和基因汇总中；汇总 CSV 的 `reason` 保留代码，新增 `reason_description` 提供“线粒体基因组靶点不在当前系统支持范围内”的说明。

该规则复用现有注释数据，无需重建参考资源，也不改变 TSS 回退规则、核基因候选生成或评分方法。

## 7. ReferenceSnapshot

任务开始时固定资源快照：

```json
{
  "snapshot_id": "ref_...",
  "species": "human",
  "assembly": "GRCh38",
  "resources": [
    {"kind": "genome_fasta", "version": "...", "sha256": "..."},
    {"kind": "gencode", "version": "...", "sha256": "..."}
  ]
}
```

资源位于项目根目录的 `reference-data/`，通过 registry 和 manifest 精确查找。Git 跟踪下载清单、schema 和小型 fixture；运行数据及 manifest 由准备脚本生成，通过部署系统以只读方式挂载。Adapter 接收 registry 已解析的资源句柄。任务启动时固定资源版本，缺失或 checksum 不符时返回显式资源错误。

## 8. 流水线

```mermaid
flowchart TD
    A[验证规范] --> B[固定Profile和资源快照]
    B --> C[解析目标区域]
    C --> D[枚举候选]
    D --> E[序列硬过滤]
    E --> F[ActivityModel评分]
    F --> G[按标准窗口优先分批纳入候选]
    G --> H[OffTargetEngine搜索]
    H --> I[SpecificityModel风险汇总]
    I --> J[SelectionPolicy选择与文库级序列去重]
    J --> M{缺额且仍有未评估候选?}
    M -->|是| G
    M -->|否| K[gene/task级QC]
    K --> L[产物与manifest]
```

### 8.1 验证与 target region

- 后端对不可变规范执行独立校验，前端 preflight 作为用户反馈和提交依赖凭证。
- 固定 exact Profile、资源快照和 specification checksum。
- CRISPRi/a 根据 Profile 选择 context、TSS 和方向窗口。
- CRISPR-KO 根据 Profile 选择 coding transcript、CDS/exon 和区域。
- 用户选择可追溯到证据 ID 和 fallback 原因。

CRISPRi/a TSS 来源决策（Profile 0.9.0）：

当前结果中的 `tss_selection_policy` 为 `fantom-annotation-missing-fallback-v4`，标识仅缺失 FANTOM 注释时回退的规则。

1. 用户明确选择自定义 TSS 时，以提交的 BED 为唯一位点输入。
2. 常规路径先通过固定的 `fantom_gene_peaks` 表关联 HGNC、NCBI Gene、转录本 ID 和唯一名称，再优先使用 FANTOM5，在所选语境和样本范围内执行现有活性阈值与 TSS 策略。
3. 仅当该基因缺少 FANTOM 注释（`no_annotated_peak`），且 `allow_tss_fallback=true`（默认）时，按已确认的 Ensembl Gene ID 查询通用转录本注释。已有注释但活性/检出比例不足、关联歧义或坐标不可用时，分别保留 `NO_ACTIVE_TSS`、`FANTOM_IDENTITY_AMBIGUOUS`、`FANTOM_TSS_MAPPING_INVALID`，不查询通用 TSS；候选数量不足也不触发回退。
4. Human 顺序为 MANE Select → GENCODE 明确标记的 canonical；Mouse 顺序为 RefSeq Select → Ensembl 官方 canonical。每层只接受唯一、组装匹配且 ID 映射明确的记录。
5. 表达数据缺失/非有限值阻断为 `FANTOM_EXPRESSION_EVIDENCE_INVALID`；同时存在坐标失败时优先保留表达数据异常，避免错误回退。资源缺失、损坏和无效语境保持阻断。通用注释无唯一有效记录时返回 `NO_USABLE_TSS_ANNOTATION`；资源不可用时返回 `TSS_FALLBACK_DATA_UNAVAILABLE`，均保留原始回退触发原因。后续候选不足由候选生成与 QC 流程处理。

`resolve_tss()` 是预检查和任务执行的同一决策入口。FANTOM 关联按峰筛选：可靠峰进入语境活性检查，歧义峰被排除；可靠峰活性不足或仅剩歧义关联时保留各自原因并跳过该基因。关联表缺失或状态异常时返回 `FANTOM_IDENTITY_DATA_UNAVAILABLE`，属于资源错误而非基因缺失注释。FIRRM/C1orf112 等跨版本名称通过稳定 ID 找回已有 FANTOM 证据。

关联构建分别记录 HGNC、NCBI Gene、转录本和名称匹配。坐标核验使用唯一转换至 hg38/mm10 的 FANTOM TSS，与本地注释的染色体及链方向比较。冲突只有在一个候选与染色体、方向一致、关联的稳定转录本区间包含该 TSS、其他候选均与染色体或方向矛盾时才能自动解决。同位置冲突继续保留歧义；单一关联与染色体或方向矛盾时同样标记待核对。原始标识、各类匹配、目标坐标和解决结果保存于 `fantom_identity_audit`。

已明确属于其他基因的关联标记为 `rejected`，与尚未解决的 `ambiguous` 区分。排除错误归属后没有该基因的峰、且没有待核对关联时，可按缺少 FANTOM 注释回退；尚存歧义时保留冲突证据，不将其视为缺失注释。共享启动子和邻近基因风险继续由后续流程评估。任务结果的 `selection_attempts` 记录排除的峰数量和实际尝试过的来源。

预检查及任务结果的 `identity_conflicts` 为关联歧义基因提供按原因汇总的证据：多基因关联、染色体不一致、链方向不一致或详情不可用。每类保留总峰数，最多返回 2 个示例峰、每峰 4 个关联基因，并注明实际关联基因总数；界面以简短原因和 tooltip 展示，证据来源使用带名称的分类色标签。转换后 TSS 在接口中采用 0-based 坐标，界面转换为明确标注的 1-based 位置；FANTOM 原始峰 ID 保持原样。仅对没有可靠 FANTOM 峰的关联歧义基因读取审计详情，完整审计保留在参考数据库。

自定义 TSS 采用严格 BED6，方向显式为 `+` 或 `-`。正链取 start，负链取 end−1 作为 5′ TSS；预检查用所选组装 FAI 校验染色体和区间，执行前再次校验。切换物种清空 BED、样本限定和旧检查。

通用注释触发 `GENERIC_TSS_FALLBACK` 警告，提交前须确认；新任务的 `fallback_reason` 仅记录 `FANTOM_ANNOTATION_MISSING`，并记录各层尝试状态、来源、版本、转录本 ID 和映射方法。其他未回退的证据失败保持 `fallback_reason=null`。界面区分“已回退通用 TSS”和“尝试回退后仍受阻”；历史任务仍按其原算法版本解释。

批量任务在完成上述来源决策后，跳过明确的基因级证据失败：`NO_FANTOM_PEAK`、`NO_ACTIVE_TSS`、`FANTOM_IDENTITY_AMBIGUOUS`、`FANTOM_TSS_MAPPING_INVALID`、`NO_USABLE_TSS_ANNOTATION` 和 KO 的 `NO_CODING_CDS`。预检保留这些条目的原始原因，并要求确认 `TARGETS_SKIPPED` 警告；其余可执行基因继续。资源缺失、表达数据异常、无效语境或 BED 等错误保持任务级阻断；没有可执行基因时返回 `NO_READY_TARGETS`。不可变规范及 `result.json` 的 `skipped_targets` 记录被排除的基因与原因，执行和结果覆盖统计仅使用可执行目标。
通用转录本和自定义 BED 的 TPM、检出比例、启动子使用比例均保持缺失；通用注释不代表所选组织的活性证据。原排序公式保留既有缺失值数值贡献，导出的表达证据分数使用 `null`，CSV 使用空值。

参考注释由现有 `prepare_reference_data.py` 离线构建，辅助解析模块为 `scripts/reference_tss.py` 和 `scripts/reference_gene_identity.py`，均由已有准备脚本调用。Human 使用 MANE v1.5 / GRCh38；Mouse 使用 RefSeq 108.20200622 / GRCm38.p6，并以 NCBI Gene 映射快照连接本地 Ensembl Gene ID。小鼠 canonical 来自与 GENCODE M25 匹配的 Ensembl 100 `canonical_transcript_id`，通过同版转录本稳定 ID 和区间校验连接本地 GTF。
原始坐标按 1-based inclusive 读取；正链 TSS 为 `start - 1`，负链为 `end - 1`。Assembly report 显式连接 RefSeq accession 与本地染色体名，FAI 校验序列长度和边界；无本地序列、歧义映射及转录本不一致均写入导入审计。

`--tss-only` 在独立版本目录构建完整注释数据库副本和来源归档，通过校验后原子切换资源清单。原数据库、基因组和表达矩阵保持原状；新数据库 checksum、源文件 checksum 和版本元数据用于复现。该更新仅改变 CRISPRi/a 的 TSS 来源选择；KO 的转录本策略保持既有规则。

CRISPR-KO 规则（沿用 0.2.0）：

- `all_coding_transcripts` 选择固定 GENCODE 版本中具有 CDS 的全部 `protein_coding` 转录本。
- `canonical_preferred` 选择 CDS 总长度最长的蛋白编码转录本，并以 transcript ID 作为稳定 tie-breaker；结果以 `longest_cds_fallback` 明确记录当前精简目录的选择方式。
- CDS segment 按转录方向排序，累计位置以 0-based、half-open 坐标计算；负链从高坐标向低坐标累计。
- Guide 的完整 protospacer 位于至少一个所选 CDS segment 内时形成候选，并记录转录本覆盖率、相对 CDS 位置和 terminal coding exon 比例。
- `avoid_last_exon=true` 将仅覆盖 terminal coding exon 的候选排除出 shortlist；部分 terminal exon 覆盖作为可审计原因保留。

### 8.2 枚举与过滤

- 枚举器只根据 target region、genome 和 nuclease Profile 产生候选。
- 正负链遵守同一内部坐标规范。
- 候选 ID 和排序由显式稳定键决定，与文件系统及 dict/set 遍历顺序解耦。
- 每条过滤规则输出 accepted/rejected/not_applicable、rule ID/version 和 code。
- 实际过滤集合与执行顺序只由 Profile 决定。

### 8.3 评分与 shortlist

- 每个 scorer 输出 model ID/version、原始值和适用状态。
- 不同量纲分别记录 model ID、原始值和单位；综合分数必须声明公式和来源。
- 未执行项输出 `not_run`，数值 `0` 仅表示模型实际计算得到零值。
- Stage A 固定每基因最多 40 条候选；候选池在 Stage B 开始前确定，缺额记录 partial/failed。每条准入候选均完成评分。
- CRISPRi/a 使用 20 bp TSS 相对位置 bin，CRISPRi 锚点为 −50，CRISPRa 为 −400；bin ID 包含 TSS ID。相对位置以 spacer 中心及转录方向计算，与切点间距检查区分。
- 同基因先按 spacer 去重。每 bin 最多两条；每一窗口层级先收集各 bin 的第 1 条，再收集第 2 条，直到候选池满额。标准/理想窗口优先，剩余容量才容纳 rescue；bin 容量跨窗口层级共享。
- 池内排名、bin 范围/排名、准入轮次和未准入原因进入候选审计。`selection_rules` 保存固定阈值及容量，`position_windows` 保存每基因位置窗口。

KO 本地排序由序列质量、所选转录本覆盖率和相对 CDS 位置组成；候选优先级依次为 early、middle、late。KO 保留既有 CDS 定位与本地排序，仅统一进入固定候选池和全局选择；TSS bin 字段不适用。

窗口优先级作用于 Stage A 准入。Stage B 对已经确定的全部候选统一执行 QC 和排序，高分 rescue 候选可以入选；最终选择不额外施加一次标准窗口优先限制。

### 8.4 脱靶与 CFD/MIT

- CRISPRitz 源码、完整搜索基因组和 CFD 参数来自服务器 registry；编译产物与源码摘要匹配。
- 外部程序统一使用参数数组和受控 executable 路径调用。
- 所有搜索批次共享剩余时间预算；Worker 保持整任务超时和取消控制，批次保留独立审计目录。
- stdout/stderr 写入受保护日志；解析失败映射为 `OFF_TARGET_ENGINE_FAILED`。
- hit 坐标、strand、mismatch/bulge 和 PAM 在 adapter 正规化。
- CFD 位点风险为 0–1，MIT 位点风险为 0–100。分别归一化后，用 `100 / (1 + sum(off_target_risk))` 计算聚合特异性；扣除一个预期完全匹配位点，保留额外完全匹配风险。
- MIT 使用 Hsu 位置惩罚、错配间距与错配数量公式，同一次 CRISPRitz 搜索提供两种评分输入。IUPAC 字符按参考脚本的字面错配规则计算，不表示等位基因展开评估。
- 硬条件：恰好一个完全匹配位点、CFD ≥50、MIT ≥50。阈值比较使用未舍入分数，展示格式不影响准入。该阈值不是实验安全保证。
- Profile 0.7.0 修正了旧 CFD 聚合将 0–1 风险误按百分制归一化的问题；新旧 Profile 分数不能直接等同比较。
- `off_target.status` 区分 `completed` 与 `not_run`；没有候选进入计算时，QC 同样记录未执行。评分失败中止流水线并保留日志。

多基因搜索采用候选种子索引（`design/native/seed_index.hpp`）：

- 全任务候选池按 spacer 去重，每批最多 4,096 条序列；相同序列只搜索/评分一次。全部批次完成后才执行全局选择。该批量限制是运行时内存边界，既不截断候选池，也不改变命中范围。
- 将长度为 L 的候选划分为 k+1 个不重叠片段，k 为最大错配数。任何不超过 k 个错配的命中必有一个片段完全匹配，索引用于生成待核验候选并去重；原生 CRISPRitz 随后执行完整错配核验。
- 正反链分别建索引。候选或目标包含 IUPAC/N 时使用原始比较路径；小批量也使用原始遍历，以避免索引开销。
- 加速搜索保持基因组范围、PAM、错配阈值、坐标及全部命中，与原生搜索等价。运行时内存索引按候选规模增长，染色体之间复用；无需额外永久基因组索引。
- 仅生成评分所需的 targets 文件；省去 profile 报表及其内存结构。23 nt 反向互补转换按顺序执行，避免逐命中创建线程组；基因组搜索继续使用配置的 OpenMP 线程数。
- targets 文件逐行读取至末尾，所有命中计入 CFD/MIT 风险、完全匹配数与各错配等级计数。评分默认不设总行数或文件大小上限；每条 guide 只保留汇总状态和展示用的前 10 个风险位点，内存不随命中行数线性增长。显式指定的读取上限、格式错误或执行超时均使任务失败，不发布部分评分。
- CFD/MIT 使用浮点展开累加并在结束时以 `math.fsum` 汇总，保持小风险项与最终阈值判断的精度；证据排序包含完整位置与链方向键，保证线程返回顺序变化不影响摘要。

原生差分测试位于 `backend/tests/test_crispritz_native.py`，比较未修改源码与加速实现的完整命中多重集及 CFD 摘要，并核对随附的原始可执行文件，覆盖 0–6 个错配、两种 PAM 方向、模糊碱基、多参考序列、不同线程数和 180/3,000/30,000 条候选。受控短参考测试用于验证等价性和扩展趋势，完整人/鼠基因组的任务耗时及多人并发容量需在部署硬件上单独测量。

```bash
cd backend
./.venv/bin/python -m pytest tests/test_crispritz_native.py -s
```

此测试需要参考数据中的小型 CRISPRitz C++ 源码及 GCC，使用固定种子的短序列数据，不扫描完整参考基因组。

CRISPRitz 许可沿用工具包中的 `LICENSE`（学术研究 Affero License／商业双许可）。发布修改后的工具或部署服务时，应同时核对其源码提供和使用范围要求；镜像保留原始源码、许可说明及项目中的加速构建代码。

邻近 TSS 检查复用固定版本 GENCODE 的全部转录本及当前模式标准窗口，对入选和备用候选计算。候选中点按其他基因的链方向换算相对位置；落入该基因窗口时输出重叠证据。同一基因、位置、方向的转录本合并，排除候选自身基因。索引按任务、物种、染色体加载并复用，查询使用排序位置索引，无需新增资源构建脚本。

`regulatory_context` 记录状态、窗口和重叠基因、转录本、坐标、方向及注释版本。注释不可用与已检查但无重叠分别表示；KO 为不适用，其余未进入入选或备用集合的候选不执行该检查。入选候选存在重叠或注释不可用时，总体 QC 为 `review`。这一检查提供结构性证据，既不推断组织活性，也不将标准窗口解释为效应器影响范围；不据此自动淘汰候选。
- 任一必需批次执行失败时任务失败并保留诊断；全部批次成功后的配额不足属于科学结果 partial，不以不完整评分发布文库。

### 8.5 最终选择与 QC

v2 最终选择必须发生在脱靶完成之后：

- 输入 shortlist、评分、脱靶摘要和 gene quota。
- 输出 selected/rejected/backup 及原因。
- `final_rank_score` 若存在，必须真实参与决策。
- quota 不足产生 `GUIDE_QUOTA_NOT_MET` finding，并保留实际获得的唯一候选数量。
- `global_bin_aware_two_phase_v1`：第一阶段 `DIVERSE_BIN` 优先覆盖不同 bin，第二阶段 `BIN_BACKFILL` 补足配额；KO 使用逐序列 CDS 单元，入选阶段为 `CDS_STANDARD`。
- 每次全局比较 `(已入选数量, 当前可用候选数, 候选排序键, 稳定 gene ID)`，共享 spacer 优先分配给替代选择更少的基因。采用增量堆更新有依赖的基因，保持参考算法的逐次选择顺序，不宣称全局最优覆盖率。
- 候选排序键为综合分数、CFD、MIT 降序，bin 内排名、候选池排名、序列及候选 ID 升序；综合分数为 `0.75 × local_rank_score + 0.25 × CFD / 100`，按 6 位小数固化。
- 所有阶段保持同基因/同 contig 切点间距 ≥20 bp 和最终全库 spacer 唯一。共享序列冲突记录 `LIBRARY_DUPLICATE_SEQUENCE`；间距冲突记录 `MINIMUM_SPACING_CONFLICT`。
- `qc_passed` 与 `decision` 分开记录。QC 通过但未入选仍属 eligible/backup；备用仅作为替换候选，替换后需重新核对全库唯一性与间距。
- `selection_audit` 记录候选池规模、QC 通过数、bin 覆盖、两阶段入选数和缺额。QC 对最终结果实际核对双阈值、完全匹配、间距、唯一性及 bin 容量；KO 的位置 bin 检查为 `not_run`。
- tie-breaker 固定且可测试。

当前输出为候选 spacer 集合。对照、载体接头与 U6 合成处理属于需要实际实验配置的独立扩展，不作为候选任务的缺失配置或 QC 警告。任务前后的计算范围说明均保留这一输出边界。

QC 按 Input、Identifier、TSS/CDS、Guide、Off-target、Library 和 Reproducibility 分层。Exporter 仅序列化已经形成的科学决策。

### 8.6 参考规则与验证边界

本次规则依据 ContextTSS-CRISPR Stage A v1.2.0、Stage B v1.3.0（Qing Lyu）；v1.4.0 的 Stage C 只作为展示参考。实现继续使用 v2 的模式注册表、TSS 来源决策、原生加速引擎和结果索引，运行时独立于脚本包。

迁移时明确修正三类边界：标准/rescue 跨层共享 bin 上限；零完全匹配候选不通过 QC；可视化读取最终候选状态，避免 selected 列表与全候选副本矛盾。Stage C 的 JSON 校验/外部解析器不引入网页运行路径。GENCODE、FANTOM、MANE/RefSeq 回退和 KO CDS 生物学规则维持现有实现。

`tests/test_bin_selection.py` 覆盖分箱边界、双阈值、共享序列、间距、多 TSS、全局选择独立参考实现和千基因规模。迁移核验另直接对照原脚本函数：Stage A 200 组、Stage B 100 组、MIT 1,000 组受控输入；Stage A 跨窗口 bin 上限修正以独立边界测试验证。选择器性能与完整基因组搜索耗时分别评估。

## 9. 进度与取消

算法通过 observer 报告阶段、工作量和 finding；数据库持久化由 Worker 负责：

```python
observer.stage_changed(stage)
observer.progress(completed, total, unit)
observer.finding(finding)
```

Worker 负责限频和持久化。取消检查至少发生在每个 gene、候选大循环有界间隔、每个 off-target batch 和大型产物写入前。取消统一转换为 `TASK_CANCELLED`，并进入明确的取消终态。

## 10. 确定性与可复现性

run manifest 记录：

```text
specification checksum
Profile exact version
ReferenceSnapshot checksums
application build/commit
Python and numeric library versions
CRISPRitz version
random seed（如确需随机）
```

约束：

- 输出显式稳定排序。
- 并发批次结果在合并前按稳定键排序，完成顺序对科学结果无影响。
- 浮点比较/舍入在 scorer 或 Profile 中固定。
- 科学排序输入限定为规范、Profile、资源证据和模型结果。
- 随机算法显式传入并记录 seed。
- 科学对象使用资源 ID 和受控相对路径表达来源。

## 11. 错误与 Finding

稳定错误码：

```text
REFERENCE_UNAVAILABLE
GENE_NOT_RESOLVED
NO_FANTOM_PEAK
NO_ACTIVE_TSS
TSS_FALLBACK_DATA_UNAVAILABLE
NO_USABLE_TSS_ANNOTATION
GENERIC_TSS_FALLBACK
NO_CODING_CDS
NO_CANDIDATE_IN_WINDOW
GUIDE_QUOTA_NOT_MET
OFF_TARGET_ENGINE_FAILED
TASK_CANCELLED
ARTIFACT_WRITE_FAILED
ALGORITHM_INVARIANT_VIOLATION
```

严重度：`info | warning | blocker | error`。code 是契约，文本可国际化。内部异常保留 cause 到受保护日志，普通结果只返回安全摘要和 diagnostic ID。

## 12. 产物

产物采用有语义的英文文件名，CSV/JSON 使用下划线分词。压缩包保留计算时的原始文件名和内容，根目录另附中英文 `README.md`。`gene_summary.csv` 与 `guide_details.csv` 是优先面向用户的分析表；`selected_library.csv` 与 `all_candidates.csv` 是候选选择的算法审计表，前者仅含入选集合，后者包含全部生成候选。两类入选表覆盖相同集合、提供不同字段，文件名与用途在随包说明中对应解释。

```text
specification.json
result.json
selected_library.csv
all_candidates.csv
gene_summary.csv
guide_details.csv
result_index.sqlite3
qc_report.json
reference_snapshot.json
run_manifest.json
```

`result.json` 1.4 在 TSS 证据中记录来源、注释版本、是否具有语境特异证据、转录本和映射信息；顶层记录 TSS 决策策略版本。CSV 的 `tss_*` 列提供相同的来源关联和回退原因。Guide 的 `regulatory_context` 与 CSV 的 `regulatory_context_status`、`overlapping_tss_json` 提供一致的邻近注释证据；CFD 风险总和、最大位点分数及完全匹配数量同步导出。

`result.json` 1.4 使用 `target_evidence.kind` 和 `targeting_context.kind` 区分 TSS 与 CDS 证据，并在顶层 `components` 记录本次模式实际解析出的组件 ID。Guide 的 selected、backup、eligible、rejected 和 not_assessed 决策进入结构化结果与 `all_candidates.csv`；脱靶摘要和 top sites 由 `result.json` 承载。`qc_report.json` 1.1 支持 `not_run`，靶点证据是否齐备、过滤是否执行和配额是否满足分别判定。

`gene_summary.csv` 每个基因一行，包含 `library_id`（任务 ID）、`input_id`、标准基因名、`target_gene`（Ensembl ID）、状态、入选数量、首选 Guide ID、`spacer_20nt`、PAM、CFD/MIT 特异性、来源与原因。首选 Guide 严格沿用最终入选排名。失败与跳过项保留，序列为空；跳过快照未保留的原始输入 ID 留空。

`guide_details.csv` 每条入选 Guide 一行；导出时可包含备用 Guide，使用 `decision`、`selection_rank` 和 `backup_rank` 区分。明细包含序列、位置、链方向、GC、各阶段评分、CFD 风险与错配计数、TSS/CDS 证据、回退原因、邻近 TSS 基因和算法/参考版本。位置采用显式命名的 0-based 半开区间，序列均以 5′→3′ DNA 字母表示；PAM 独立于 spacer。CFD/MIT 均导出真实计算分数，同时包含候选池排名、bin、QC 和入选阶段。旧结果的 MIT 缺失保持空值。未计算分数及不适用字段留空，真实数值 0 保留。CSV 使用 UTF-8 BOM、标准字段转义和文本单元格公式注入防护。

`result_index.sqlite3` 是不可变结果的只读查询投影，保存统计、每基因摘要及入选/备用详情；查询与导出共享该投影，候选选择和评分始终来自算法结果。

写出使用临时文件和原子 rename，完成 checksum 后登记 artifact。Manifest 包含 schema、任务、规范、Profile、资源、运行版本、阶段计数、产物 checksum 和完整性状态。partial 任务文件进入诊断产物区，主要结果区仅展示通过完整性要求的产物。

完整任务的 `run_manifest.json` 还包含 `run_identity`。其 SHA-256 输入固定为规范 checksum、Profile、参考发布版本、ReferenceSnapshot ID 和流水线 ID；该值用于跨任务比较科学运行身份。`runtime` 记录应用、Python、NumPy 和 CRISPRitz 版本，便于复现差异定位。

## 13. 测试

### 13.1 单元与性质测试

- 正反向互补、PAM 和 cut site。
- 0-based/1-based、contig 边界和 strand 窗口。
- 候选稳定顺序和每条过滤规则。
- scorer/CFD 固定向量。
- quota、backup 和 tie-breaker。

### 13.2 Adapter 与故障测试

- FASTA、GENCODE、FANTOM fixture 转换。
- CRISPRitz 命令使用参数数组和受控 executable 路径。
- 正常、空、损坏、截断、timeout 和取消输出。
- artifact schema、列顺序和 checksum。

### 13.3 金标准

至少覆盖 human MYH7 CRISPRi、human TP53 CRISPR-KO、mouse Myh7 CRISPRa、正负链、多 TSS、无 FANTOM/active TSS、无 coding CDS、quota 不足、额外完全匹配、外部工具失败和取消。

当前小型 golden 场景清单位于 `backend/tests/fixtures/golden_profiles.json`，由 `backend/tests/test_m5_golden.py` 执行，覆盖 human/mouse、CRISPRi/a/KO、正负链和多 TSS 合并。边界与外部工具故障用例分别位于 `test_fantom.py`、`test_gene_catalog.py`、`test_offtarget.py` 和 Worker 集成测试中。

`backend/tests/test_performance_baseline.py` 对小型候选生成 fixture 提供耗时和输出体积保护；该门禁用于捕获明显回归，生产 SLA 仍需使用正式参考数据单独评审。小 fixture 在基础 CI 运行；全量资源回归是显式慢速测试。新增或修改 Profile 时，应先更新场景输入和期望，再附带结果差异说明。

正式资源评审使用 `vivo-sgrna-benchmark`，由部署机显式提供一份已审核的 `DesignSpecification`：

```bash
vivo-sgrna-benchmark \
  --input /path/to/specification.json \
  --reference-root /path/to/reference-data \
  --reference-release contexttss-crispr-reference-2026.09 \
  --output-root /path/to/benchmark-2026-09-04 \
  --runs 3 --threads 1 \
  --json-output /path/to/benchmark-2026-09-04/report.json
```

命令通过真实 Worker pipeline 子进程记录每次 wall time、产物体积、退出状态和子进程峰值 RSS，并保存 stdout/stderr。评审记录应同时注明机器规格、Python/NumPy/CRISPRitz 版本、输入任务和资源 snapshot ID。

Profile 回归必须分阶段比较解析、target region、候选、过滤、评分、shortlist、off-target、最终选择和 QC。每项未知差异需要完成原因定位、科学评审和差异说明后再更新 golden。

## 14. 扩展与发布门禁

### 14.1 新增设计模式

新增模式时，先在 `app/design/registry.py` 登记模式边界，再实现模式专属逻辑：

1. 定义稳定的 mode ID、版本、参数 schema、目标证据类型和所需参考资源。
2. 实现 target/preflight、候选生成或模式专属 enrich、选择策略和结果证据。
3. 复用已验证的核酸酶、评分器和脱靶组件，或为新增组件实现稳定接口。
4. 增加最小 fixture、单元测试、性质测试和至少一个 golden 场景。
5. 完成科学、安全、性能和结果 schema 评审，并升级 Profile（如科学结果发生变化）。
6. 通过 registry 的资源可用性检查后，才由 capabilities 暴露给前端。

### 14.2 新增算法组件

新增核酸酶、候选生成器、评分器、脱靶引擎或选择策略时：

1. 使用稳定组件 ID/version 和明确输入输出，不保存 Python import 路径。
2. 在 `design/components.py` 中实现对应 Protocol；模型公式和版本信息放在
   `activity.py`、`nuclease.py` 或专用 adapter 中，避免把科学规则写入 pipeline。
3. 对输出提供 `model_id`、`model_version`、适用状态、原始值和单位。
4. 将组件组合写入新的或升级后的 Algorithm Profile，并记录兼容模式。
5. 对正常、空、损坏、截断、timeout、取消和资源缺失分别测试。
6. 通过 golden、基准性能、差异报告和科学评审后，才加入 registry 和 capabilities。

首个正式版本必须满足：

- 坐标、PAM、cut site 和链方向规则已经核验。
- v2 Profile 通过批准的 golden 和差异报告。
- 最终选择真实使用 off-target/CFD/MIT。
- API、CLI、Worker 和测试调用同一 `design.pipeline` 入口。
- 领域层依赖范围限定为规范、Profile、资源抽象和算法端口。
- 每个正式任务具有规范、Profile、资源和产物 checksum。

## 15. R1 规则冻结

以下规则已经在当前 Profile、golden 和结果 schema 中冻结。后续调整必须升级 Profile 版本，并补充差异说明和回归证据。

1. 首期支持的 species、assembly、nuclease 和 mode。
2. TSS 活性阈值、context 合并和 strand 窗口。
3. KO transcript/CDS 优先级和边界。
4. 过滤规则集合、顺序和阈值。
5. Activity 模型、输入和版本。
6. CRISPRitz 参数、索引、hit 解析和 CFD。
7. shortlist/final selection 的顺序、阈值和稳定 tie-breaker。
8. CSV/JSON 的缺失值、状态语义和 schema version。
