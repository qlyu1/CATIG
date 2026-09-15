from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.admin import AdminServiceError
from app.design.validation import SpecificationDependencyError
from app.tasks.service import TaskServiceError


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "req_unknown")


def _validation_path(location: tuple[Any, ...]) -> str:
    parts: list[str] = []
    for value in location:
        if value in {"body", "query", "path", "header"} and not parts:
            continue
        if isinstance(value, int):
            if parts:
                parts[-1] = f"{parts[-1]}[{value}]"
            else:
                parts.append(f"[{value}]")
        else:
            parts.append(str(value))
    return ".".join(parts) or "$"


def _validation_code(error_type: str) -> str:
    if error_type == "missing":
        return "FIELD_REQUIRED"
    if error_type.endswith("_type") or error_type.endswith("_parsing"):
        return "INVALID_TYPE"
    return "INVALID_VALUE"


def problem_response(
    request: Request,
    *,
    status: int,
    code: str,
    title: str,
    errors: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    payload = {
        "type": f"https://vivo-sgrna.local/problems/{code.lower().replace('_', '-')}",
        "title": title,
        "status": status,
        "code": code,
        "request_id": _request_id(request),
        "diagnostic_id": None,
        "errors": errors or [],
    }
    return JSONResponse(payload, status_code=status, media_type="application/problem+json")


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(request: Request, error: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "path": _validation_path(tuple(item.get("loc", ()))),
                "code": _validation_code(str(item.get("type", "value_error"))),
                "meta": {},
            }
            for item in error.errors()
        ]
        return problem_response(
            request,
            status=422,
            code="INVALID_DESIGN_SPECIFICATION",
            title="Design specification is invalid",
            errors=errors,
        )

    @app.exception_handler(SpecificationDependencyError)
    async def specification_dependency_handler(
        request: Request,
        error: SpecificationDependencyError,
    ) -> JSONResponse:
        return problem_response(
            request,
            status=error.status,
            code=error.code,
            title=str(error),
        )

    @app.exception_handler(TaskServiceError)
    async def task_service_handler(request: Request, error: TaskServiceError) -> JSONResponse:
        return problem_response(
            request,
            status=error.status,
            code=error.code,
            title=str(error),
        )

    @app.exception_handler(AdminServiceError)
    async def admin_service_handler(request: Request, error: AdminServiceError) -> JSONResponse:
        return problem_response(
            request,
            status=error.status,
            code=error.code,
            title=str(error),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, error: StarletteHTTPException) -> JSONResponse:
        return problem_response(
            request,
            status=error.status_code,
            code="HTTP_ERROR",
            title=str(error.detail),
        )
