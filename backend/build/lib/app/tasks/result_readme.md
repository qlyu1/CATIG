# Vivo-sgRNA 结果说明 / Results guide

任务 ID / Task ID: `{{TASK_ID}}`

## 1. 从哪里开始 / Start here

1. `gene_summary.csv`：检查每个基因的状态、入选数量和首选序列。
   Review each gene's status, selected count and top guide.
2. `guide_details.csv`：获取全部入选序列的详细信息，用于下游分析。
   Use the detailed selected-guide table for downstream analysis.
3. `qc_report.json`：核对质量检查与方法限制；配额不足或回退的基因需结合证据判断。
   Review quality checks and limitations, especially for below-quota genes or fallback evidence.
4. 需要追溯时再查看候选审计表、结构化结果和运行清单。
   Use candidate audit files, structured results and the run manifest for deeper review.

以下清单按本次下载实际包含的产物生成。整个压缩包对应一个提交任务，而非一个基因；导出不受网页筛选或分页影响。
The inventory below lists the actual packaged artifacts. One archive covers one submitted task, not one gene;
page filters and pagination do not restrict the export.

## 2. 本包文件 / File inventory

- `README.md` — 本说明，在下载时生成。 / This guide, generated at download time.
{{FILE_LIST}}

## 3. 表格范围与状态 / Table scope and statuses

`gene_summary.csv` 每个基因仅一行，`spacer_20nt`、`pam` 和评分对应排名第一的入选 Guide，不能当作完整文库。
`guide_details.csv` 和 `selected_library.csv` 都只包含入选 Guide，但不是可互换的列格式。
备用 Guide 可在 `all_candidates.csv` 中按 `decision=backup` 筛选，也可通过网页的“入选及备用序列”导出获得明细。
失败或跳过基因可能没有候选行，应以基因汇总而非 Guide 行数核对输入覆盖。

The gene summary is not the full library: its sequence and score belong only to the top selected guide per gene.
The packaged guide details and selected-library audit both contain selected guides, but have different schemas.
For backups, filter the candidate audit by `decision=backup`, or use the web export that includes selected and backup guides.
Failed/skipped genes may have no candidate rows; use the gene summary to check gene coverage.

- 基因状态 / Gene `status` or `gene_status`: `designed` 配额满足 / quota met;
  `partial` 入选不足 / below quota; `failed` 无可用 Guide / no usable guide; `skipped` 检查阶段跳过 / skipped before calculation.
- 候选 `decision`: `selected` 入选 / selected; `backup` 备用 / backup;
  `eligible` 满足筛选但未入选 / eligible, not selected; `rejected` 被过滤 / rejected;
  `not_assessed` 未完成脱靶评估 / not assessed for off-targets.
- `selection_rank`、`backup_rank` 为基因内排名，从 1 开始；不是整个任务的全局排名。
  Ranks are 1-based within each gene, not global across the task.
- `reason`、`reason_codes`、`fallback_reason`、`tss_fallback_reason` 保留机器可读类型 key。
  These columns retain machine-readable reason codes; multiple `reason_codes` are separated by semicolons.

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
- MIT 分数当前未计算；空值不代表 0。 / MIT scores are not currently calculated; a missing score is not zero.

### TSS/CDS 与邻近基因证据 / Target and neighboring-gene evidence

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

## 5. 读取与解释 / Reading notes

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
- 通用 TSS 回退不代表所选组织/细胞中具有活性，也不消除共享启动子和邻近基因风险。
  Generic TSS fallback does not establish context-specific activity or eliminate shared-promoter/neighboring-gene risk.
- 脱靶结果受参考组装、PAM 和错配上限约束；请结合 QC 和实验验证使用。
  Off-target findings are bounded by the assembly, PAM and mismatch scope; interpret with QC and experimental validation.

## 6. 包范围与可追溯性 / Archive scope and provenance

本包包含本任务已登记且通过完整性校验的产物，不包含任务访问凭据、参考基因组本体或所有临时运行文件。
原始 CRISPRitz 命中/日志只有已发布时才列入清单；“完整数据包”并不保证含每轮搜索的全部原始命中。
大型候选表和 SQLite/JSON 建议使用程序按需读取，优先从较小的汇总表开始。

The archive contains registered, integrity-verified artifacts. It does not include task access credentials,
reference genomes or every temporary run file. Raw CRISPRitz hits/logs appear only when published;
the archive does not guarantee all raw hits from every search round. Read large files selectively.

文件保留原始产物名称及内容，可与 `run_manifest.json` 中记录的大小和 SHA-256 对照。
`README.md` 在下载时附加，不属于计算时的产物清单，也不改变原清单中的校验值。
参考数据版本对应运行时使用的固定发布版本；该说明不替代运行版本和参数记录。

Original artifact names and bytes are preserved for comparison with the run manifest's sizes and SHA-256 values.
This README is added at download time, is not a scientific artifact listed in that manifest, and changes none of its checksums.
Consult the recorded settings and versions for the exact scientific run.
