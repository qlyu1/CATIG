# 算法与设计依据

从靶点证据、候选生成到全库筛选，了解设计规则与适用边界。

## 支持范围

ContextTSS-CRISPR 面向**人类 hg38** 和**小鼠 mm10** 的 CRISPR 文库设计。当前使用 **SpCas9**，PAM 为 **NGG**。

- **CRISPRi/a**：基于细胞或组织背景活跃 TSS 进行设计。
- **CRISPR-KO**：基于编码序列（CDS）进行设计。

仅支持**核基因组靶点**。系统按所选物种、参考组装及注释中的染色体归属排除线粒体基因组基因；核编码的线粒体功能相关基因仍可参与设计。被排除基因及原因保留在任务与结果汇总中。

## 背景相关 TSS 与注释回退

CRISPRi/a 使用 **FANTOM5 Phase 1/2 CAGE** 数据选择背景相关 TSS。

- **最低 CAGE 活性（TPM）**：设置表达信号阈值。
- **最低检出比例**：要求至少设定比例的匹配样本达到该阈值。

提高任一阈值会使筛选更严格。

### 注释缺失时的回退顺序

**启用注释回退且缺少 FANTOM 注释时**，按物种使用以下来源：

| 物种 | 优先来源 | 优先来源不可用时 |
| --- | --- | --- |
| 人类 | MANE Select | 固定版本的 GENCODE canonical 转录本 |
| 小鼠 | RefSeq Select | 固定版本的 Ensembl canonical 转录本 |

所有回退均取所选转录本的 **5′ TSS**，且坐标须与任务参考组装一致。

> **回退边界**：低活性、候选不足、关联歧义或坐标不可用均不触发缺失注释回退。

仍无法确定有效 TSS 的基因会保留原因并跳过，不强行设计。自定义 TSS 不使用注释回退；CRISPR-KO 独立按 CDS 设计，不依赖 FANTOM。

## 候选生成、脱靶评估与最终选择

### 1. 候选生成

系统结合序列质量、靶点位置和设计窗口生成候选。CRISPRi/a 候选按相对所选 TSS 的 **20 bp 区间（position bin）**分组，每个区间最多保留两条；优先覆盖不同位置区间，候选不足时才使用 rescue window。CRISPR-KO 保持独立的 CDS 候选规则。

### 2. 脱靶评估与全局选择

候选经 **CRISPRitz** 搜索和 **CFD / MIT 特异性评分**后，执行全局选择：先覆盖不同 TSS-relative bin，再在配额不足时补充已覆盖区间；跨基因共享 spacer 的分配考虑各基因可用替代候选数量。

### 3. 最终入选要求

- **特异性**：CFD 与 MIT 均不低于 50。
- **完全匹配**：无额外完全匹配位点。
- **切点间距**：同一基因入选 guide 的切点间距至少 20 bp。
- **全库唯一**：最终文库中的 spacer 唯一。

候选池、选择阶段和决策原因随结果保留，便于复核。

## 适用边界

FANTOM 样本未必代表用户的实验模型。**注释回退不证明该 TSS 在目标细胞中活跃**，活跃 TSS 也不直接保证更低脱靶率。

评分与质量检查反映计算规则及搜索范围内的证据，**不是实验成功概率或脱靶安全保证**。结果为计算候选，关键靶点仍需实验验证；未计算或不适用的评分不应视为零分。

## 版本与资源来源

操作步骤、参数调整和结果解读见 [Help](/help)。

基因识别使用本地物种注释与 HGNC / MGI 标识符映射。通用 TSS 来自 MANE、RefSeq Select 和固定版本的 GENCODE / Ensembl 注释；脱靶引擎采用 CRISPRitz 2.6.6。

- [FANTOM5 · CAGE](https://fantom.gsc.riken.jp/5/)
- [GENCODE](https://www.gencodegenes.org/)
- [Ensembl](https://www.ensembl.org/)
- [MANE Select](https://www.ncbi.nlm.nih.gov/refseq/MANE/)
- [RefSeq Select](https://www.ncbi.nlm.nih.gov/refseq/refseq_select/)
- [HGNC](https://www.genenames.org/)
- [MGI](https://www.informatics.jax.org/)
- [CRISPRitz · code & license](https://github.com/pinellolab/CRISPRitz)
