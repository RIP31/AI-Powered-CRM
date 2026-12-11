"""Migrations must apply cleanly from scratch, roll back fully, and match the models."""

import asyncio

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.models import Base
from tests.conftest import TEST_DATABASE_URL, alembic_config, recreate_database

SCRATCH_URL = (
    make_url(TEST_DATABASE_URL)
    .set(database=f"{make_url(TEST_DATABASE_URL).database}_migrations")
    .render_as_string(hide_password=False)
)


async def _tables(url: str) -> set[str]:
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        names = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    await engine.dispose()
    return names - {"alembic_version"}


async def _diff(url: str) -> list[object]:
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        diff = await conn.run_sync(
            lambda c: compare_metadata(MigrationContext.configure(c), Base.metadata)
        )
    await engine.dispose()
    return list(diff)


async def test_upgrade_downgrade_upgrade_round_trip() -> None:
    await recreate_database(SCRATCH_URL)
    cfg = alembic_config(SCRATCH_URL)

    await asyncio.to_thread(command.upgrade, cfg, "head")
    assert await _tables(SCRATCH_URL) == set(Base.metadata.tables)
    assert await _diff(SCRATCH_URL) == [], "models and migrations have drifted"

    await asyncio.to_thread(command.downgrade, cfg, "base")
    assert await _tables(SCRATCH_URL) == set()

    await asyncio.to_thread(command.upgrade, cfg, "head")
    assert await _tables(SCRATCH_URL) == set(Base.metadata.tables)


async def test_existing_organizations_get_default_pipeline() -> None:
    """The core-CRM migration backfills a default pipeline for organizations created earlier."""
    from sqlalchemy import text

    await recreate_database(SCRATCH_URL)
    cfg = alembic_config(SCRATCH_URL)
    await asyncio.to_thread(command.upgrade, cfg, "c094eee076df")  # auth-only schema
    engine = create_async_engine(SCRATCH_URL)
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO organizations (id, name) VALUES (gen_random_uuid(), 'Early bird')")
        )
    await asyncio.to_thread(command.upgrade, cfg, "head")
    async with engine.connect() as conn:
        stages = (
            (
                await conn.execute(
                    text(
                        "SELECT s.name FROM stages s JOIN pipelines p ON p.id = s.pipeline_id "
                        "WHERE p.is_default ORDER BY s.position"
                    )
                )
            )
            .scalars()
            .all()
        )
    await engine.dispose()
    assert stages == [
        "Prospecting",
        "Qualification",
        "Proposal",
        "Negotiation",
        "Closed Won",
        "Closed Lost",
    ]
