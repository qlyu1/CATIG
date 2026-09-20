"""Small download-time guide; independent of scientific outputs and their checksums."""
# ruff: noqa: RUF001
# Bilingual user-facing copy intentionally uses Chinese punctuation.

from collections.abc import Sequence
from importlib.resources import files

ARCHIVE_README_NAME = "README.md"

ARTIFACT_DESCRIPTIONS = {
    "gene_summary": (
        "基因汇总。每个基因一行，包含状态、入选数量和首选序列，保留失败及跳过项。 / "
        "Gene summary: one row per gene, including failed/skipped genes. "
        "Sequence and scores refer to the top selected guide."
    ),
    "guide_details": (
        "入选序列明细。每条入选 Guide 一行，含评分、坐标、证据及选择记录；用于下游分析。 / "
        "Selected-guide details for downstream analysis, with scores, coordinates, evidence and selection records; "
        "this packaged file excludes backups."
    ),
    "selected_library": (
        "入选文库审计。与 Guide 明细包含相同的入选集合，采用算法审计列格式。 / "
        "Selected-library audit: the same selected set as guide details, with an algorithm-audit column schema."
    ),
    "all_candidates": (
        "全部候选审计。包含已生成候选的准入、QC 与选择记录；脱靶评估范围以评分和 QC 字段为准。 / "
        "All generated candidates with pool-admission, QC and selection records; "
        "some candidates have no off-target assessment."
    ),
    "result": (
        "结构化结果。包含基因、选择审计、TSS/CDS 证据、脱靶摘要及保留的高风险位点。 / "
        "Structured results with per-gene selection audits, TSS/CDS evidence, "
        "off-target summaries and retained top sites."
    ),
    "qc_report": (
        "质量检查。记录配额满足情况、检查结果和方法限制。 / "
        "Quality checks, quota assessment and methodological limitations."
    ),
    "specification": "提交时的设计配置和目标列表快照。 / Submitted design settings and target snapshot.",
    "reference_snapshot": (
        "参考资源快照。记录本次运行使用的资源版本、路径及校验值。 / "
        "Reference snapshot: resource versions, paths and checksums used for this run."
    ),
    "run_manifest": (
        "运行清单。记录软件版本、产物大小及 SHA-256，用于追溯和完整性核验。 / "
        "Run manifest: software versions, artifact sizes and SHA-256 checksums for provenance and integrity checks."
    ),
    "result_index": (
        "只读 SQLite 结果索引，供页面查询与导出使用。新版索引包含基因摘要及 Stage A 候选池记录，"
        "包括入选、备用和 QC 未通过项；索引中的候选不等于最终文库。 / "
        "Read-only query/export index, not the application database. Current indexes contain gene summaries and "
        "Stage A pool records, including selected, backup and QC-failed candidates; "
        "indexed candidates are not the final library."
    ),
    "crispritz_log": (
        "已发布的 CRISPRitz 日志，可能仅保留部分轮次或日志尾部。 / "
        "Published CRISPRitz log; may cover only some rounds or the log tail."
    ),
    "crispritz_targets": (
        "已发布的 CRISPRitz 原始命中表（TSV），使用原始列名，可能仅覆盖部分轮次。 / "
        "Published raw CRISPRitz hits (TSV), with native column names; may cover only some rounds."
    ),
    "shortlist_guides": (
        "CRISPRitz 搜索输入。序列末尾的 NNN 是 PAM 占位符；合成序列以入选明细及实验要求为准。 / "
        "CRISPRitz search input. Trailing NNN is a PAM placeholder, not an observed PAM or a synthesis-ready sequence."
    ),
}

ARTIFACT_GROUPS = (
    ("常用结果 / Primary results", ("gene_summary", "guide_details", "qc_report")),
    (
        "候选与选择审计 / Candidate and selection audit",
        ("selected_library", "all_candidates", "result", "result_index"),
    ),
    ("配置与版本 / Settings and provenance", ("specification", "reference_snapshot", "run_manifest")),
)


def render_archive_readme(task_id: str, artifacts: Sequence[tuple[str, str]]) -> str:
    """Only consume already loaded identities; never read large result files."""
    sections = []
    grouped_keys = {key for _, keys in ARTIFACT_GROUPS for key in keys}
    extra_keys = tuple(key for key, _ in artifacts if key not in grouped_keys)
    for heading, keys in (*ARTIFACT_GROUPS, ("附加文件 / Additional files", extra_keys)):
        entries = []
        for key, filename in artifacts:
            if key not in keys:
                continue
            description = ARTIFACT_DESCRIPTIONS.get(key, "已发布的附加产物。 / Additional published artifact.")
            chinese, english = description.split(" / ", 1)
            entries.append(f"- `{filename}`\n\n  {chinese}\n\n  {english}")
        if entries:
            sections.append(f"### {heading}\n\n" + "\n\n".join(entries))
    inventory = "\n\n".join(sections)
    template = files("app.tasks").joinpath("result_readme.md").read_text(encoding="utf-8")
    return template.replace("{{TASK_ID}}", task_id).replace("{{FILE_LIST}}", inventory)
