"""Read and write import rows; the only place the table is queried."""

from collections.abc import Sequence
from datetime import datetime, timezone

import sqlalchemy as sqla
from db import get_session_maker
from db.models.import_row import ImportRow


async def create_all(rows: list[ImportRow]) -> list[ImportRow]:
    async with get_session_maker()() as session:
        for row in rows:
            session.add(row)
        await session.commit()
        for row in rows:
            await session.refresh(row)
        return rows


async def list_for_batch(batch_id: int) -> Sequence[ImportRow]:
    async with get_session_maker()() as session:
        result = await session.execute(
            sqla.select(ImportRow).where(ImportRow.batch_id == batch_id).order_by(ImportRow.position)
        )
        return result.scalars().all()


async def get(row_id: int) -> ImportRow | None:
    async with get_session_maker()() as session:
        return await session.get(ImportRow, row_id)


async def update_fields(row_id: int, fields: dict[str, object]) -> ImportRow | None:
    async with get_session_maker()() as session:
        row = await session.get(ImportRow, row_id)
        if row is None:
            return None
        for name, value in fields.items():
            setattr(row, name, value)
        row.updated_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(row)
        return row


async def count_for_batch_in_status(batch_id: int, status: str) -> int:
    async with get_session_maker()() as session:
        result = await session.execute(
            sqla.select(sqla.func.count()).where(ImportRow.batch_id == batch_id, ImportRow.status == status)
        )
        return int(result.scalar_one())
