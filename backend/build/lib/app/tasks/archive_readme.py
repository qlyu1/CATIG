"""Small download-time guide; independent of scientific outputs and their checksums."""
# ruff: noqa: RUF001
# Bilingual user-facing copy intentionally uses Chinese punctuation.

from collections.abc import Sequence
from importlib.resources import files

ARCHIVE_README_NAME = "README.md"

ARTIFACT_DESCRIPTIONS = {
    "gene_summary": (
        "基因汇总，每个基因一行；序列列仅代表排名第一的入选 Guide，保留失败和跳过项。 / "
        "One row per gene, including failed/skipped genes; sequence columns show only the top selected guide."
    ),
    "guide_details": (
        "推荐使用的入选 Guide 明细，每条入选序列一行，含评分、证据、坐标和版本。包内此文件不含备用序列。 / "
        "Recommended selected-guide details, one row per selected guide with scores, evidence and versions; "
        "this packaged file excludes backups."
    ),
    "selected_library": (
        "入选文库的算法审计表；与 Guide 明细覆盖相同的入选集合，但列结构不同，含原始选择和过滤记录。 / "
        "Algorithm audit view of the selected library; same selected set as guide details, "
        "with a different column schema."
    ),
    "all_candidates": (
        "全部已生成候选的审计表，含入选、备用、未入选及被过滤的候选；并非每条候选都进行过脱靶评估。 / "
        "Audit of all generated candidates, including selected, backup and filtered candidates; "
        "not every candidate was assessed for off-targets."
    ),
    "result": (
        "结构化科学结果：基因、候选决策、TSS/CDS 证据、脱靶摘要和保留的高风险位点；不是完整原始命中清单。 / "
        "Structured scientific results, decisions, TSS/CDS evidence, off-target summaries and retained top sites; "
        "not the complete raw hit list."
    ),
    "qc_report": (
        "质量检查、配额满足情况和方法限制；完成计算不等于所有基因均满足配额。 / "
        "Quality checks, quota assessment and limitations; a completed task need not meet every gene's quota."
    ),
    "specification": "提交时的设计配置和目标列表快照。 / Submitted design settings and target snapshot.",
    "reference_snapshot": (
        "参考资源的版本、定位信息与校验值；不包含基因组或表达矩阵本体。 / "
        "Reference resource versions, locations and checksums, not the genome or expression matrices themselves."
    ),
    "run_manifest": (
        "运行身份、软件版本和已发布产物的大小及 SHA-256，用于追溯与完整性检查。 / "
        "Run identity, software versions, published artifact sizes and SHA-256 checksums for provenance."
    ),
    "result_index": (
        "供查询与导出使用的只读 SQLite 结果索引，不是项目业务数据库；包含基因摘要及入选/备用明细。 / "
        "Read-only SQLite result index for queries/exports, not the application database; "
        "contains gene summaries and selected/backup details."
    ),
    "crispritz_log": (
        "可选的已发布 CRISPRitz 日志，可能仅保留日志尾部，不代表全部轮次。 / "
        "Optional published CRISPRitz log; may be a bounded tail and does not imply coverage of all rounds."
    ),
    "crispritz_targets": (
        "可选的已发布 CRISPRitz 原始命中表（制表符分隔），按文件原始表头解释；不保证覆盖全部轮次。 / "
        "Optional published raw CRISPRitz hits (tab-separated); use its native header, "
        "without assuming coverage of every round."
    ),
    "shortlist_guides": (
        "可选的 CRISPRitz 搜索输入；序列后的 NNN 是 PAM 占位符，不是实际 PAM 或最终合成序列。 / "
        "Optional CRISPRitz search input; trailing NNN is a PAM placeholder, not an observed PAM or synthesis sequence."
    ),
}


def render_archive_readme(task_id: str, artifacts: Sequence[tuple[str, str]]) -> str:
    """Only consume already loaded identities; never read large result files."""
    inventory = "\n".join(
        f"- `{filename}` — {ARTIFACT_DESCRIPTIONS.get(key, '已发布的附加产物。 / Additional published artifact.')}"
        for key, filename in artifacts
    )
    template = files("app.tasks").joinpath("result_readme.md").read_text(encoding="utf-8")
    return template.replace("{{TASK_ID}}", task_id).replace("{{FILE_LIST}}", inventory)
