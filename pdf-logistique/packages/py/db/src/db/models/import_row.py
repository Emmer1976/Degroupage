"""One dossier line extracted from a bon à délivrer, and what the site did with it."""

from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class ImportRow(SQLModel, table=True):
    __tablename__ = "import_row"

    id: int | None = Field(default=None, primary_key=True)
    batch_id: int = Field(foreign_key="import_batch.id", index=True)
    position: int
    # Extracted from the PDF.
    dossier: str
    expediteur: str = ""
    marques: str = ""
    # "183 CAISSE(S)" as printed, plus what it means on the site.
    colis: str = ""
    quantite: int | None = None
    conditionnement: str = ""
    marchandise: str = ""
    poids: float | None = None
    volume: float | None = None
    # The marchandise reference the site asks for; editable before filling.
    reference: str = ""
    # pending | running | done | failed
    status: str = Field(default="pending")
    message: str = ""
    # Base64 PNG of the page when a row failed, for the review screen.
    screenshot_b64: str | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
