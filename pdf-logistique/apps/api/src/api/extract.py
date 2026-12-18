"""Turn a bon à délivrer PDF into the rows it lists, with Mistral OCR and a fixed-column parse."""

import logging
import re
from dataclasses import dataclass

from utils.mistral import mistral_client

logger = logging.getLogger(__name__)

OCR_MODEL = "mistral-ocr-latest"

# The printed columns of the bon à délivrer table, in order.
_COLUMNS = ("dossier", "expediteur", "marques", "colis", "marchandise", "poids", "volume")

_ROW = re.compile(r"^\|\s*(.+?)\s*(?:\|\s*.+?)?\s*\|\s*$")
_SPLIT = re.compile(r"\s*\|\s*")
_NUMBER = re.compile(r"^-?\d+(?:[.,]\d+)?$")
_CONDITIONNEMENT = re.compile(r"^\s*(\d+)\s+([A-Za-zÀ-ÿ() .'-]+?)\s*$")

# What the PDF prints after the quantity, and the site's conditioning code.
CONDITIONNEMENT_CODES = {
    "caisse": "CS",
    "caisses": "CS",
    "colis": "PK",
    "carton": "CT",
    "cartons": "CT",
    "palette": "PL",
    "palettes": "PL",
    "fut": "DR",
    "futs": "DR",
    "bobine": "RL",
    "bobines": "RL",
    "rouleau": "RL",
    "rouleaux": "RL",
    "sac": "BG",
    "sacs": "BG",
    "cerclage": "PK",
}


class ExtractionError(RuntimeError):
    """The PDF could not be read as a bon à délivrer."""


@dataclass
class ExtractedRow:
    dossier: str
    expediteur: str
    marques: str
    colis: str
    quantite: int | None
    conditionnement: str
    marchandise: str
    poids: float | None
    volume: float | None


def conditionnement_code(label: str) -> str:
    """The site's code for a printed conditioning word; unknown words fall back to PK."""
    word = label.strip().lower().replace("(s)", "s")
    return CONDITIONNEMENT_CODES.get(word, "PK")


def _as_number(text: str) -> float | None:
    text = text.strip().replace(" ", "")
    if not _NUMBER.fullmatch(text):
        return None
    return float(text.replace(",", "."))


def _as_int(text: str) -> int | None:
    number = _as_number(text)
    return None if number is None else round(number)


def parse_colis(raw: str) -> tuple[int | None, str]:
    """Split "183 CAISSE(S)" into (183, "CS"); a bare number keeps the default code."""
    match = _CONDITIONNEMENT.match(raw)
    if match is None:
        return _as_int(raw), ""
    return _as_int(match.group(1)), conditionnement_code(match.group(2))


def parse_markdown(markdown: str) -> list[ExtractedRow]:
    """The table rows of a bon à délivrer, out of the OCR markdown."""
    rows: list[ExtractedRow] = []
    for line in markdown.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in _SPLIT.split(line.strip("|"))]
        if len(cells) < 6 or cells[0] in ("", "N° DOSSIER") or set(cells[0]) <= {"-", ":", " "}:
            continue
        if "TOTAL" in cells[0].upper():
            continue
        values = dict(zip(_COLUMNS, cells))
        quantite, conditionnement = parse_colis(values["colis"])
        rows.append(
            ExtractedRow(
                dossier=values["dossier"],
                expediteur=values["expediteur"],
                marques=values["marques"],
                colis=values["colis"],
                quantite=quantite,
                conditionnement=conditionnement,
                marchandise=values["marchandise"],
                poids=_as_number(values["poids"]),
                volume=_as_number(values["volume"]),
            )
        )
    if not rows:
        raise ExtractionError("aucune ligne de dossier trouvée dans le PDF : vérifiez qu'il s'agit d'un bon à délivrer")
    return rows


async def extract_rows(pdf_bytes: bytes, filename: str) -> list[ExtractedRow]:
    """OCR the PDF and return its dossier rows."""
    client = mistral_client()
    uploaded = await client.files.upload_async(
        file={"file_name": filename, "content": pdf_bytes},
        purpose="ocr",
    )
    ocr = await client.ocr.process_async(
        model=OCR_MODEL,
        document={"type": "file", "file_id": uploaded.id},
        table_format="markdown",
    )
    markdown = "\n\n".join(page.markdown or "" for page in ocr.pages)
    logger.info("ocr_pages", filename=filename, pages=len(ocr.pages))
    return parse_markdown(markdown)
