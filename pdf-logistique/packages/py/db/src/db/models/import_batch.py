"""One uploaded PDF and where its processing stands."""

from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class ImportBatch(SQLModel, table=True):
    __tablename__ = "import_batch"

    id: int | None = Field(default=None, primary_key=True)
    filename: str
    # extracted | filling | filled | failed
    status: str = Field(default="extracted")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
