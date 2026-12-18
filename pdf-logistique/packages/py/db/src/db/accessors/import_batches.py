"""Read and write import batches; the only place the table is queried."""

from collections.abc import Sequence
from datetime import datetime, timezone

import sqlalchemy as sqla
from db import get_session_maker
from db.models.import_batch import ImportBatch


async def create(batch: ImportBatch) -> ImportBatch:
    async with get_session_maker()() as session:
        session.add(batch)
        await session.commit()
        await session.refresh(batch)
        return batch


async def get(batch_id: int) -> ImportBatch | None:
    async with get_session_maker()() as session:
        return await session.get(ImportBatch, batch_id)


async def list_all(limit: int = 50) -> Sequence[ImportBatch]:
    async with get_session_maker()() as session:
        result = await session.execute(
            sqla.select(ImportBatch).order_by(ImportBatch.created_at.desc()).limit(limit)
        )
        return result.scalars().all()


async def set_status(batch_id: int, status: str) -> None:
    async with get_session_maker()() as session:
        batch = await session.get(ImportBatch, batch_id)
        if batch is None:
            return
        batch.status = status
        await session.commit()
