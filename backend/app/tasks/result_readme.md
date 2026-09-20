# ContextTSS-CRISPR 结果说明 / Results guide

任务 ID / Task ID: `{{TASK_ID}}`

## 1. 使用建议 / Quick start

1. **核对基因**：查看 `gene_summary.csv`，确认状态和入选数量。
2. **获取序列**：使用 `guide_details.csv`，每条入选 Guide 一行。
3. **复核质量**：查看 `qc_report.json`，重点检查配额不足和证据回退项。

Review gene coverage in the summary, use guide details for selected sequences, then check QC for quota shortfalls and fallback evidence.

> **导出范围**：一个压缩包对应一个任务，覆盖该任务的全部基因。网页筛选和分页不改变下载范围。
>
> **Export scope**: one archive per task, covering all its genes. Page filters and pagination do not restrict the export.

Profile 0.8.0 起仅支持核基因组靶点。线粒体基因组基因在候选生成前跳过，仍保留在基因汇总及 `skipped_targets` 中；核编码的线粒体功能相关基因仍可参与设计。

From profile 0.8.0, mitochondrial genome genes are skipped before candidate generation and retained in the gene summary and `skipped_targets`. Nuclear-encoded genes with mitochondrial functions remain eligible.

## 2. 本包文件 / File inventory

以下按用途列出本包实际包含的产物。`README.md` 为下载时生成的使用说明。

The inventory lists only packaged artifacts, grouped by purpose. This `README.md` is generated at download time.

{{FILE_LIST}}

## 3. 表格范围与状态 / Table scope and statuses

### 表格范围 / Table scope

- **基因汇总**：`spacer_20nt`、`pam` 和评分仅对应排名第一的入选 Guide。完整入选集合见 Guide 明细。
- **入选明细与审计**：`guide_details.csv` 和 `selected_library.csv` 覆盖相同的入选集合，列格式各有用途。
- **备用序列**：在 `all_candidates.csv` 中筛选 `decision=backup`，或使用网页“入选及备用序列”导出。
- **输入覆盖**：以基因汇总核对失败和跳过项；这些基因可能没有候选行。

The summary shows only each gene's top selected guide. Guide details and the selected-library audit cover the same selected set with different schemas.
For backups, filter the candidate audit by `decision=backup` or use the web export including backups.
Check gene coverage in the summary, including failed/skipped genes that have no candidate rows.

### 基因状态 / Gene status

`status`、`gene_status`：

- `designed` — 配额满足 / Quota met
- `partial` — 入选数量不足 / Below quota
- `failed` — 无可用 Guide / No usable guide
- `skipped` — 检查阶段跳过 / Skipped before calculation

### 候选决策 / Candidate decision

`decision`：

- `selected` — 入选 / Selected
- `backup` — 备用 / Backup
- `eligible` — 满足筛选但未入选 / Eligible, not selected
- `rejected` — 被过滤 / Rejected
- `not_assessed` — 未完成脱靶评估 / Not assessed for off-targets

### 排名与原因 / Ranks and reasons

- `selection_rank`、`backup_rank` 为基因内排名，从 1 开始；不是整个任务的全局排名。

  Ranks are 1-based within each gene, not global across the task.
- `reason`、`reason_codes`、`fallback_reason`、`tss_fallback_reason` 为机器可读原因代码；多个 `reason_codes` 以分号分隔。

  These columns retain machine-readable reason codes; multiple `reason_codes` are separated by semicolons.
- 基因汇总的 `reason_description` 为可选的可读原因补充；`MITOCHONDRIAL_TARGET_UNSUPPORTED` 对应“线粒体基因组靶点不在当前系统支持范围内”。其他原因未提供描述时留空，原始代码仍保留。

  `reason_description` optionally supplements the summary's reason code. `MITOCHONDRIAL_TARGET_UNSUPPORTED` means mitochondrial genome targets are outside the supported scope; its description is provided in Chinese. Other reasons without a description remain blank.

## 4. 主要字段 / Field guide

### 基因与序列 / Identity and sequence

- `library_id` 为任务 ID；`input_id` 为原始输入；`gene_symbol` 为标准基因名；`target_gene` 或审计表中的 `gene_id` 为 Ensembl gene ID。
  Task ID, original input, resolved gene symbol and Ensembl gene ID, respectively.
- `selected_guide_count` 为该基因的入选数量；`guide_id` 为候选标识。
  Number of selected guides for the gene and the individual guide identifier.
- `spacer_20nt` 或审计表中的 `sequence`：5′→3′ DNA spacer，不含 PAM；`pam` 单独记录。
  DNA spacer written 5′→3′, excluding the separately reported PAM.
  这些字段不是带克隆接头、载体骨架或转录起始附加碱基的合成寡核苷酸。
  These are not synthesis oligos with cloning adapters, scaffold or added transcription-initiation bases.
- `assembly`、`contig`、`strand` 指参考组装、染色体/序列名称和链方向。
  Reference assembly, chromosome/contig and strand.
- `protospacer_start_0based`、`protospacer_end_0based_exclusive` 定义 0-based 半开区间 `[start, end)`。
  Start is 0-based; end is exclusive. For a 1-based inclusive browser display, use `start + 1` and `end`.
- `gc_fraction` 为 0–1 的 GC 比例，不是百分数。 / GC fraction on a 0–1 scale, not a percentage.

### 评分与脱靶 / Scores and off-targets

**特异性越高越好，位点风险越低越好。空值表示缺失、未计算或不适用，不代表 0。**

Higher specificity and lower per-site risk are preferable. Missing scores are not zero.

- `sequence_activity_score`、`local_rank_score`、`final_rank_score` 分别是序列活性模型分数、局部排序分数和最终排序分数。
  Sequence-activity model, local-ranking and final-ranking scores; not experimentally measured editing efficiencies.
- `specificity_status`: `passed`、`review`、`not_assessed` 分别表示通过、需复核、未评估。
  Specificity passed, requires review, or was not assessed.
- `cfd_specificity_score` 为 0–100 的聚合特异性分数，越高越好；不是单个位点 CFD，也不是实验成功概率。
  Aggregated CFD specificity on a 0–100 scale (higher is better), not a per-site CFD score or experimental success probability.
- `cfd_risk_sum` 为脱靶 CFD 风险总和；`maximum_off_target_cfd` 为最大单个位点风险。两者越低越好。
  Summed off-target CFD risk and maximum per-site risk; lower is better.
- `exact_site_count` 包含搜索结果中的完全匹配位点；`exact_additional_loci` 是扣除预期靶点后的额外完全匹配位点。
  Exact matches in the search versus additional exact loci after excluding the intended target.
- `mismatch_site_counts` 采用 `错配数:位点数`，以分号分隔；`maximum_mismatches` 为本次搜索上限。
  Semicolon-separated `mismatch-count:site-count` pairs and the search mismatch limit.
- `mit_specificity_score` 为 0–100 的聚合 MIT 特异性，越高越好；`mit_risk_sum` 为归一化风险之和。
  Aggregated MIT specificity (higher is better), with summed normalized risk.
- `maximum_off_target_mit` 与 `mit_site_score` 是 0–100 的位点风险，越低越好；CFD 位点风险为 0–1。
  MIT per-site risk ranges from 0 to 100; CFD per-site risk ranges from 0 to 1. Lower is better.
> **Profile 0.7.0 入选条件**：CFD ≥50、MIT ≥50、恰好一个完全匹配位点、同基因切点间距 ≥20 bp、全库 spacer 唯一。
>
> **Profile 0.7.0 selection requirements**: both specificity scores ≥50, exactly one exact match,
> within-gene cut spacing ≥20 bp, and library-wide spacer uniqueness. Earlier results may lack MIT scores.

### 候选池与选择审计 / Pool and selection audit

#### Stage A · 候选准入 / Pool admission

- `shortlist_rank`（CSV 中为 `candidate_pool_rank`）为候选池内排名；`pool_exclusion_reason` 为未进入候选池的原因。CRISPRi/a 每个基因最多保留 40 条候选。
  Stage A pool rank and reason for exclusion from that pool. Regulatory pools contain at most 40 candidates per gene.
- `position_bin_id`、`position_bin_start_bp`、`position_bin_end_bp` 记录所属 TSS 和 20 bp 相对位置分箱（两端包含）。
  TSS-specific position-bin identity and inclusive relative boundaries; KO has no TSS bins.
- `position_bin_rank`、`position_selection_round` 为 bin 内排名与准入轮次；每个 bin 在常规及 rescue 窗口中合计最多保留 2 条。
  Within-bin rank and Stage A admission round; each bin admits at most two guides across regular/rescue tiers.

#### Stage B · 最终选择 / Final selection

- `qc_passed` 记录脱靶硬条件检查；通过检查不代表最终入选。
  Passing off-target QC does not imply final library selection.
- `stage_b_bin_id` 为最终选择使用的 bin；`final_selection_phase` 记录选择阶段：

  - `DIVERSE_BIN` — 优先覆盖不同 bin / Distinct-bin coverage
  - `BIN_BACKFILL` — 从已覆盖 bin 补足配额 / Backfill from covered bins
  - `CDS_STANDARD` — KO 的 CDS 选择 / KO/CDS selection
- `selection_audit` 在结构化结果中记录候选数、QC 数、bin 覆盖、各阶段入选数和未满足的配额。
  Structured per-gene audit records pool/QC counts, bin coverage, phase counts and unfilled quota.
- 备用仅作为替换候选；替换后需重新核对间距和全库唯一性。
  Backups are replacement candidates, not additions; recheck spacing and library uniqueness after substitution.

### TSS/CDS 与邻近基因证据 / Target and neighboring-gene evidence

Profile 0.9.0 起，通用 TSS 仅在开启回退且该基因缺少 FANTOM 注释时使用，`fallback_reason` 为 `FANTOM_ANNOTATION_MISSING`。活性/检出比例不足、关联歧义、坐标不可用及候选不足均不触发此回退；跳过的基因保留具体原因。

From profile 0.9.0, generic TSS fallback requires missing FANTOM annotation and an enabled fallback option. Low activity/detection, ambiguous associations, unavailable coordinates and guide shortfalls do not trigger fallback. Skipped genes retain their specific reason codes.

- `target_kind` 区分 `tss` 和 `cds`；`evidence_source` 为基因汇总中的证据来源。
  Target kind and the evidence source shown in the gene summary.
- `tss_source`、`tss_annotation_release`、`tss_context_specific`：TSS 来源、注释版本和是否有组织/细胞特异证据。
  TSS source, annotation release and whether the evidence is context-specific.
- `tss_transcript_id`、`tss_refseq_transcript_id`、`tss_mapping_method`：关联转录本与坐标映射方法。
  Associated transcript identifiers and coordinate-mapping method.
- `tss_position_0based` 为 0-based TSS 坐标；`relative_to_tss_bp` 按 TSS 转录方向计，负值在上游、正值在下游。
  0-based TSS coordinate and signed distance in the TSS transcription direction (negative upstream, positive downstream).
- `tss_median_tpm`、`tss_evidence_score`：语境中的表达证据及其分数；通用 TSS 缺少表达证据时保持空值。
  Context expression evidence and its score; absent expression evidence for generic TSS remains missing.
- `transcript_ids`、`transcript_coverage_fraction`：CDS 相关转录本及覆盖比例；多个 ID 以分号分隔。
  CDS transcript IDs (semicolon-separated) and transcript coverage fraction.
- `relative_cds_position`、`cds_region`、`last_exon_fraction`：CDS 相对位置、区段及末外显子比例。
  Relative CDS position, CDS region and last-exon fraction.
- `regulatory_context_status` 为邻近 TSS 证据检查状态；`overlapping_gene_ids` 为分号分隔的关联基因；
  `overlapping_tss_json` 在审计表中保存详细 JSON。缺失证据不等于不存在邻近基因风险。
  Neighboring-TSS assessment status, semicolon-separated overlapping gene IDs and detailed audit JSON;
  missing evidence does not establish absence of neighboring-gene risk.
- `mode`、`algorithm_profile_id`、`algorithm_profile_version`、`reference_release_id` 记录设计模式与版本来源。
  Design mode, algorithm profile and reference release provenance.

## 5. 文件读取 / Reading files

- 文件采用 UTF-8；面向用户的汇总/明细 CSV 带 BOM，审计 CSV 使用普通 UTF-8。
  Files use UTF-8; user-facing summary/detail CSVs include a BOM, while audit CSVs use plain UTF-8.
  推荐用 CSV 库或电子表格“导入文本”读取，按文本处理 ID 和序列列，避免自动转换。
  Use a CSV parser or spreadsheet text import, preserving identifiers and sequences as text.
- 使用标准 CSV 引号规则，尤其是含逗号的 JSON 字段；不要直接按逗号拆分整行。
  Honor CSV quoting, especially for embedded JSON; do not split rows with a plain comma operation.
- 汇总/明细 CSV 对可能被电子表格解释为公式的文本加前导单引号；原始值可在结构化 JSON 中核对。
  Summary/detail exports prefix formula-like text with an apostrophe; structured JSON preserves original values.
- 空单元格和 JSON `null` 表示缺失、未计算或不适用；真实数值 `0` 保留为 0。
  Empty cells and JSON null mean missing, uncomputed or not applicable; genuine zero remains zero.

## 6. 包范围与可追溯性 / Archive scope and provenance

本包包含本任务已登记且通过完整性校验的产物，不包含任务访问凭据、参考基因组本体或所有临时运行文件。
原始 CRISPRitz 命中/日志只有已发布时才列入清单；“完整数据包”并不保证含每轮搜索的全部原始命中。
大型候选表和 SQLite/JSON 建议使用程序按需读取，优先从较小的汇总表开始。

The archive contains registered, integrity-verified artifacts. It does not include task access credentials,
reference genomes or every temporary run file. Raw CRISPRitz hits/logs appear only when published;
the archive does not guarantee all raw hits from every search round. Read large files selectively.

文件保留原始产物名称及内容，可与 `run_manifest.json` 中记录的大小和 SHA-256 对照。
`README.md` 在下载时附加，不属于计算时的产物清单，也不改变原清单中的校验值。
解释结果时，以本任务记录的算法版本、参数和参考资源为准。更新说明文档不会重新计算旧任务。

Original artifact names and bytes are preserved for comparison with the run manifest's sizes and SHA-256 values.
This README is added at download time, is not a scientific artifact listed in that manifest, and changes none of its checksums.
Consult the recorded settings and versions for the exact scientific run.
Updating this guide does not recalculate earlier results.

### 方法限制 / Methodological limits

- 通用 TSS 提供回退定位依据，不代表所选组织/细胞中具有活性；共享启动子及邻近基因风险仍需复核。
- 脱靶结果受参考组装、PAM 和错配上限约束，应结合 QC 与实验验证解释。

Generic TSS fallback does not establish context-specific activity or eliminate shared-promoter/neighboring-gene risk.
Off-target findings are bounded by the assembly, PAM and mismatch scope; interpret with QC and experimental validation.
