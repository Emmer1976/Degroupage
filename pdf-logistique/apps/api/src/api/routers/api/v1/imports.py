"""Imports: a PDF in, verified rows out, the site filled one dossier line at a time."""

import asyncio
import logging
import uuid

from db.accessors import import_batches as batch_accessor
from db.accessors import import_rows as row_accessor
from db.models.import_batch import ImportBatch
from db.models.import_row import ImportRow
from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel

from api.extract import ExtractionError, extract_rows
from api.soget import annonce_reference

logger = logging.getLogger(__name__)

router = APIRouter()

# Kept so a running fill is never garbage-collected mid-flight.
_fill_tasks: dict[int, asyncio.Task[None]] = {}

EDITABLE_FIELDS = {"reference", "quantite", "conditionnement", "marchandise", "marques", "poids"}


class RowOut(BaseModel):
    id: int
    position: int
    dossier: str
    expediteur: str
    marques: str
    colis: str
    quantite: int | None
    conditionnement: str
    marchandise: str
    poids: float | None
    volume: float | None
    reference: str
    status: str
    message: str
    screenshot_b64: str | None


class BatchOut(BaseModel):
    id: int
    filename: str
    status: str
    rows: list[RowOut]


class BatchSummary(BaseModel):
    id: int
    filename: str
    status: str
    created_at: str


def _row_out(row: ImportRow) -> RowOut:
    return RowOut(
        id=row.id or 0,
        position=row.position,
        dossier=row.dossier,
        expediteur=row.expediteur,
        marques=row.marques,
        colis=row.colis,
        quantite=row.quantite,
        conditionnement=row.conditionnement,
        marchandise=row.marchandise,
        poids=row.poids,
        volume=row.volume,
        reference=row.reference,
        status=row.status,
        message=row.message,
        screenshot_b64=row.screenshot_b64,
    )


async def _batch_out(batch_id: int) -> BatchOut:
    batch = await batch_accessor.get(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="import introuvable")
    rows = await row_accessor.list_for_batch(batch_id)
    return BatchOut(
        id=batch.id or 0,
        filename=batch.filename,
        status=batch.status,
        rows=[_row_out(row) for row in rows],
    )


@router.post("")
async def create_import(file: UploadFile) -> BatchOut:
    if file.filename and not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=422, detail="le fichier doit être un PDF")
    pdf = await file.read()
    if not pdf:
        raise HTTPException(status_code=422, detail="fichier vide")
    try:
        rows = await extract_rows(pdf, file.filename or "bon-a-delivrer.pdf")
    except ExtractionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    batch = await batch_accessor.create(ImportBatch(filename=file.filename or "bon-a-delivrer.pdf"))
    stored = await row_accessor.create_all(
        [
            ImportRow(
                batch_id=batch.id or 0,
                position=position,
                dossier=row.dossier,
                expediteur=row.expediteur,
                marques=row.marques,
                colis=row.colis,
                quantite=row.quantite,
                conditionnement=row.conditionnement,
                marchandise=row.marchandise,
                poids=row.poids,
                volume=row.volume,
                # The site asks for a marchandise reference the PDF does not carry; the review
                # screen prefills it with the dossier's suffix and the operator corrects it.
                reference=annonce_reference(row.dossier),
            )
            for position, row in enumerate(rows, start=1)
        ]
    )
    logger.info("import_created", extra={"batch": batch.id, "rows": len(stored)})
    return await _batch_out(batch.id or 0)


@router.get("")
async def list_imports() -> list[BatchSummary]:
    batches = await batch_accessor.list_all()
    return [
        BatchSummary(id=batch.id or 0, filename=batch.filename, status=batch.status, created_at=batch.created_at.isoformat())
        for batch in batches
    ]


@router.get("/{batch_id}")
async def get_import(batch_id: int) -> BatchOut:
    return await _batch_out(batch_id)


@router.patch("/{batch_id}/rows/{row_id}")
async def update_row(batch_id: int, row_id: int, fields: dict[str, object]) -> RowOut:
    unknown = set(fields) - EDITABLE_FIELDS
    if unknown:
        raise HTTPException(status_code=422, detail=f"champs non modifiables : {', '.join(sorted(unknown))}")
    if await batch_accessor.get(batch_id) is None:
        raise HTTPException(status_code=404, detail="import introuvable")
    row = await row_accessor.get(row_id)
    if row is None or row.batch_id != batch_id:
        raise HTTPException(status_code=404, detail="ligne introuvable")
    if row.status == "running":
        raise HTTPException(status_code=409, detail="cette ligne est en cours de saisie sur le site")
    updated = await row_accessor.update_fields(row_id, fields)
    if updated is None:
        raise HTTPException(status_code=404, detail="ligne introuvable")
    return _row_out(updated)


async def _fill_batch(batch_id: int) -> None:
    from api.soget import SiteError, SogetBot, fill_row

    rows = [row for row in await row_accessor.list_for_batch(batch_id) if row.status != "done"]
    await batch_accessor.set_status(batch_id, "filling")
    bot = SogetBot()
    try:
        await bot.start()
    except SiteError as error:
        for row in rows:
            await row_accessor.update_fields(row.id or 0, {"status": "failed", "message": str(error)})
        await batch_accessor.set_status(batch_id, "failed")
        return
    try:
        for row in rows:
            await row_accessor.update_fields(row.id or 0, {"status": "running", "message": ""})
            outcome = await fill_row(bot, row)
            await row_accessor.update_fields(
                row.id or 0,
                {
                    "status": "done" if outcome.ok else "failed",
                    "message": outcome.message,
                    "screenshot_b64": outcome.screenshot_b64,
                },
            )
    finally:
        await bot.stop()
        done = await row_accessor.count_for_batch_in_status(batch_id, "done")
        failed = await row_accessor.count_for_batch_in_status(batch_id, "failed")
        await batch_accessor.set_status(batch_id, "filled" if failed == 0 else "failed")
        logger.info("fill_finished", extra={"batch": batch_id, "done": done, "failed": failed})


@router.post("/{batch_id}/fill")
async def fill_import(batch_id: int) -> BatchOut:
    batch = await batch_accessor.get(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="import introuvable")
    if batch.status == "filling":
        raise HTTPException(status_code=409, detail="cet import est déjà en cours de saisie")
    existing = _fill_tasks.get(batch_id)
    if existing is not None and not existing.done():
        raise HTTPException(status_code=409, detail="cet import est déjà en cours de saisie")
    rows = await row_accessor.list_for_batch(batch_id)
    if not rows:
        raise HTTPException(status_code=422, detail="cet import n'a aucune ligne")
    for row in rows:
        if not row.reference:
            raise HTTPException(
                status_code=422,
                detail=f"la ligne {row.position} ({row.dossier}) n'a pas de référence de marchandise",
            )
    _fill_tasks[batch_id] = asyncio.create_task(_fill_batch(batch_id), name=f"fill-{batch_id}-{uuid.uuid4().hex[:8]}")
    return await _batch_out(batch_id)
