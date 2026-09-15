from __future__ import annotations

import ast
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1] / "app"
FORBIDDEN_DESIGN_IMPORTS = (
    "fastapi",
    "sqlalchemy",
    "app.api",
    "app.db",
    "app.resources",
    "app.settings",
)


def test_design_rules_do_not_depend_on_transport_or_storage() -> None:
    violations: list[str] = []
    for source_path in sorted((APP_ROOT / "design").rglob("*.py")):
        tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
        for node in ast.walk(tree):
            imported_names: list[str] = []
            if isinstance(node, ast.Import):
                imported_names.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_names.append(node.module)

            for imported_name in imported_names:
                if imported_name.startswith(FORBIDDEN_DESIGN_IMPORTS):
                    violations.append(f"{source_path.relative_to(APP_ROOT)} imports {imported_name}")

    assert violations == []
