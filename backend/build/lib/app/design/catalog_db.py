"""Read-only reference connections, optionally shared for one batch analysis."""
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def catalog_connection(path: Path, shared: sqlite3.Connection | None = None) -> Iterator[sqlite3.Connection]:
    if shared is not None:
        yield shared
        return
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        yield connection
