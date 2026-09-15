"""Bounded UTF-8 gene-list parsing; files are not persisted."""
from __future__ import annotations

import csv
import io
from pathlib import PurePath

from app.api.schemas import GeneResolveItem
from app.design.models import TargetInputSource
from app.tasks.service import TaskServiceError

MAX_FILE_BYTES = 2 * 1024 * 1024


def parse_target_file(content: bytes, filename: str) -> list[GeneResolveItem]:
    extension = PurePath(filename).suffix.lower()
    if extension not in {".csv", ".tsv", ".txt"}:
        raise TaskServiceError("TARGET_FILE_FORMAT", "Use CSV, TSV or TXT", status=422)
    if len(content) > MAX_FILE_BYTES:
        raise TaskServiceError("TARGET_FILE_SIZE", "File exceeds 2 MB", status=413)
    try:
        text = content.decode("utf-8-sig")
        if "\0" in text or "\ufffd" in text:
            raise UnicodeError()
    except UnicodeError as error:
        raise TaskServiceError("TARGET_FILE_ENCODING", "Use UTF-8 encoding", status=422) from error
    # Inspect separators outside quoted cells, preserving multiline CSV notes.
    quoted = False
    separators: set[str] = set()
    for char in text:
        if char == '"':
            quoted = not quoted
        if not quoted and char in "\r\n":
            break
        if not quoted and char in "\t,;":
            separators.add(char)
    delimiter = "\t" if extension == ".tsv" else next((c for c in "\t,;" if c in separators), ",")
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    items: list[GeneResolveItem] = []
    seen: set[str] = set()
    try:
        while True:
            line = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            value = row[0].strip() if row else ""
            key = value.lower()
            if not value or (line == 1 and key in {"gene", "genename", "gene_name"}) or key in seen:
                continue
            seen.add(key)
            items.append(GeneResolveItem(value=value, source=TargetInputSource.UPLOAD, source_row=line))
    except csv.Error as error:
        raise TaskServiceError("TARGET_FILE_INVALID", "Invalid table structure", status=422) from error
    if not items:
        raise TaskServiceError("TARGET_FILE_EMPTY", "The first column is empty", status=422)
    return items
