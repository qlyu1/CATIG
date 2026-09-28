from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal, cast
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import defer

from app.api.downloads import TemporaryArchiveResponse
from app.api.routes import _result_query, _task_snapshot
from app.api.schemas import ApiModel, DesignTaskSnapshot
from app.db import Database, DesignTaskRecord, TaskArtifactRecord
from app.design.models import DesignSpecification
from app.design.result_index import read_gene_detail, read_gene_page, read_overview, write_result_csv
from app.design.results import GeneDesignResult, GeneResultPage, QcDocument, ResultOverview, load_design_result_json
from app.examples.service import get_example, read_example_qc
from app.settings import Settings
from app.tasks.artifacts import ArtifactError, resolve_artifact_path, task_workspace
from app.tasks.result_queries import get_result_index
from app.tasks.service import TaskServiceError

router = APIRouter(prefix="/api/v1/examples", tags=["Public Examples"])


class PublicExampleList(ApiModel):
    items: list[DesignTaskSnapshot]


class PublicExampleDetail(ApiModel):
    task: DesignTaskSnapshot
    result: ResultOverview
    qc: QcDocument


def public_snapshot(task: DesignTaskRecord) -> DesignTaskSnapshot:
    return _task_snapshot(task).model_copy(
        update={
            "progress_details": None,
            "diagnostic_id": None,
            "error_code": None,
            "error_message": None,
        }
    )


async def context(request: Request, task_id: str) -> tuple[DesignTaskRecord, tuple[TaskArtifactRecord, ...], Path]:
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        task, artifacts = await get_example(session, task_id)
    runtime = cast(Settings, request.app.state.settings).runtime_dir
    index = await run_in_threadpool(get_result_index, runtime, task, artifacts)
    return task, artifacts, index


@router.get("", response_model=PublicExampleList)
async def list_examples(request: Request, response: Response) -> PublicExampleList:
    response.headers["Cache-Control"] = "no-store"
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        tasks = (
            await session.scalars(
                select(DesignTaskRecord)
                .options(defer(DesignTaskRecord.specification))
                .where(
                    DesignTaskRecord.is_example.is_(True),
                    DesignTaskRecord.status == "completed",
                )
                .order_by(DesignTaskRecord.created_at_ms.desc(), DesignTaskRecord.id.desc())
            )
        ).all()
        return PublicExampleList(items=[public_snapshot(task) for task in tasks])


@router.get("/{task_id}", response_model=PublicExampleDetail)
async def read_example(task_id: str, request: Request, response: Response) -> PublicExampleDetail:
    response.headers["Cache-Control"] = "no-store"
    task, artifacts, index = await context(request, task_id)
    runtime = cast(Settings, request.app.state.settings).runtime_dir
    return PublicExampleDetail(
        task=public_snapshot(task),
        result=await _result_query(lambda: read_overview(index)),
        qc=await _result_query(lambda: read_example_qc(runtime, task, artifacts)),
    )


@router.get("/{task_id}/result/genes", response_model=GeneResultPage)
async def example_genes(
    task_id: str,
    request: Request,
    response: Response,
    q: Annotated[str, Query(max_length=128)] = "",
    status: Literal["all", "designed", "partial", "failed", "skipped"] = "all",
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> GeneResultPage:
    response.headers["Cache-Control"] = "no-store"
    _, _, index = await context(request, task_id)
    return await _result_query(lambda: read_gene_page(index, query=q, status=status, page=page, page_size=page_size))


@router.get("/{task_id}/result/genes/{gene_id}", response_model=GeneDesignResult)
async def example_gene(task_id: str, gene_id: str, request: Request, response: Response) -> GeneDesignResult:
    response.headers["Cache-Control"] = "no-store"
    _, _, index = await context(request, task_id)
    detail = await _result_query(lambda: read_gene_detail(index, gene_id))
    if detail is None:
        raise TaskServiceError("GENE_RESULT_NOT_FOUND", "Gene result is unavailable", status=404)
    return detail


@router.get("/{task_id}/result/export", response_class=FileResponse)
async def example_csv(
    task_id: str,
    request: Request,
    kind: Literal["genes", "guides"] = "genes",
    include_backups: bool = False,
) -> FileResponse:
    _, _, index = await context(request, task_id)
    runtime = cast(Settings, request.app.state.settings).runtime_dir
    temporary = TemporaryDirectory(prefix=".example-export-", dir=task_workspace(runtime, task_id))
    name = (
        "gene_summary.csv"
        if kind == "genes"
        else ("guide_details_with_backups.csv" if include_backups else "guide_details.csv")
    )
    path = Path(temporary.name) / name
    try:
        await _result_query(lambda: write_result_csv(index, path, kind=kind, include_backups=include_backups))
        return TemporaryArchiveResponse(path, temporary, filename=f"{task_id}-{name}", media_type="text/csv")
    except BaseException:
        temporary.cleanup()
        raise


def write_example_archive(
    root: Path,
    runtime: Path,
    task: DesignTaskRecord,
    artifacts: tuple[TaskArtifactRecord, ...],
    index: Path,
) -> Path:
    # Construct a public allowlist, never copy the private task archive or execution logs.
    spec = DesignSpecification.model_validate(task.specification).model_dump(
        mode="json",
        exclude={"notification_email", "preflight"},
    )
    artifact = next((item for item in artifacts if item.artifact_key == "result"), None)
    if artifact is None:
        raise ValueError("Result is missing")
    try:
        path = resolve_artifact_path(runtime, task, artifact)
    except ArtifactError as error:
        raise ValueError("Result failed verification") from error
    result = load_design_result_json(path.read_text(encoding="utf-8"))
    if result.task_id != task.public_id:
        raise ValueError("Result identity does not match example")
    files = {
        "configuration.json": json.dumps(spec, ensure_ascii=False, indent=2),
        "result.json": result.model_dump_json(indent=2),
        "qc_report.json": read_example_qc(runtime, task, artifacts).model_dump_json(indent=2),
        "README.txt": (
            "CATIG public example / Published computational results, not experimental validation.\n"
            "gene_summary.csv: one row per gene, including skipped genes.\n"
            "guide_details.csv: selected guides.\n"
            "guide_details_with_backups.csv: selected and backup guides.\n"
            "result.json: candidate results and scientific evidence.\n"
            "qc_report.json: quality checks and limitations.\n"
            "configuration.json: scientific parameters; notification email and preflight metadata omitted.\n"
            "Original algorithm and reference versions are preserved. No private access credentials or logs.\n"
        ),
    }
    archive = root / "example-results.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as output:
        for name, kind, backups in (
            ("gene_summary.csv", "genes", False),
            ("guide_details.csv", "guides", False),
            ("guide_details_with_backups.csv", "guides", True),
        ):
            path = root / name
            write_result_csv(index, path, kind=cast(Literal["genes", "guides"], kind), include_backups=backups)
            output.write(path, name)
        for name, body in files.items():
            output.writestr(name, body)
    return archive


@router.get("/{task_id}/archive", response_class=FileResponse)
async def example_archive(task_id: str, request: Request) -> FileResponse:
    task, artifacts, index = await context(request, task_id)
    runtime = cast(Settings, request.app.state.settings).runtime_dir
    temporary = TemporaryDirectory(prefix=".example-archive-", dir=task_workspace(runtime, task_id))
    try:
        path = await _result_query(lambda: write_example_archive(Path(temporary.name), runtime, task, artifacts, index))
        return TemporaryArchiveResponse(
            path,
            temporary,
            filename=f"{task_id}-example-results.zip",
            media_type="application/zip",
        )
    except BaseException:
        temporary.cleanup()
        raise
