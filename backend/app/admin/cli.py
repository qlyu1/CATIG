from __future__ import annotations

import asyncio

import typer
from sqlalchemy import func, select

from app.admin.service import AdminServiceError, create_admin_user
from app.db import AdminUserRecord, Database
from app.settings import Settings

cli = typer.Typer(
    name="vivo-sgrna-admin",
    help="Administrator bootstrap and maintenance commands.",
    no_args_is_help=True,
)


async def _create(username: str, password: str, settings: Settings) -> str:
    database = Database(settings.database_url, busy_timeout_ms=settings.sqlite_busy_timeout_ms)
    try:
        async with database.sessions() as session:
            user = await create_admin_user(session, username=username, password=password)
            return user.public_id
    finally:
        await database.close()


async def _count(settings: Settings) -> int:
    database = Database(settings.database_url, busy_timeout_ms=settings.sqlite_busy_timeout_ms)
    try:
        async with database.sessions() as session:
            return int((await session.scalar(select(func.count()).select_from(AdminUserRecord))) or 0)
    finally:
        await database.close()


@cli.command("create")
def create(username: str = typer.Argument(help="Unique administrator username.")) -> None:
    """Create an administrator after database migrations have been applied."""

    password = typer.prompt("Password", hide_input=True, confirmation_prompt=True)
    try:
        public_id = asyncio.run(_create(username, password, Settings()))
    except (AdminServiceError, ValueError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"created: {username.strip().lower()} ({public_id})")


@cli.command("status")
def status() -> None:
    """Show the number of administrator accounts in the configured database."""

    typer.echo(f"administrators: {asyncio.run(_count(Settings()))}")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
