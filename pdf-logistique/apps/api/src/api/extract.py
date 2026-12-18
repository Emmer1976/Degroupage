"""Turn a bon à délivrer PDF into the rows it lists, without any paid API.

The PDF is computer-generated and carries its text, so pdfplumber reads the table directly and
locally. Only a scanned PDF (no text layer) falls back to Mistral OCR, and only when an API
credential exists; without one the error asks for a text PDF instead.
"""

import io
import logging
import re
from dataclasses import dataclass

from utils.mistral import mistral_credential_configured

logger = logging.getLogger(__name__)

OCR_MODEL = "mistral-ocr-latest"

# The printed columns of the bon à délivrer table, matched on their header keywords.
_HEADER_KEYWORDS = {
    "dossier": "DOSSIER",
    "expediteur": "EXPEDITEUR",
    "marques": "MARQUES",
    "colis": "COLIS",
    "marchandise": "MARCHANDISE",
    "poids": "POIDS",
    "volume": "VOLUME",
}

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


def _as_number(text: str | None) -> float | None:
    text = (text or "").strip().replace(" ", "")
    if not _NUMBER.fullmatch(text):
        return None
    return float(text.replace(",", "."))


def _as_int(text: str | None) -> int | None:
    number = _as_number(text)
    return None if number is None else round(number)


def parse_colis(raw: str | None) -> tuple[int | None, str]:
    """Split "183 CAISSE(S)" into (183, "CS"); a bare number keeps the default code."""
    match = _CONDITIONNEMENT.match(raw or "")
    if match is None:
        return _as_int(raw), ""
    return _as_int(match.group(1)), conditionnement_code(match.group(2))


def _column_indexes(header: list[str]) -> dict[str, int]:
    """Where each column sits, matched on its header's first keyword."""
    indexes: dict[str, int] = {}
    for position, cell in enumerate(header):
        for name, keyword in _HEADER_KEYWORDS.items():
            if name not in indexes and keyword in (cell or "").upper():
                indexes[name] = position
                break
    return indexes


def parse_table(table: list[list[str | None]]) -> list[ExtractedRow]:
    """The dossier rows of one extracted table, header row included."""
    rows: list[ExtractedRow] = []
    columns: dict[str, int] | None = None
    for cells in table:
        values = [(cell or "").strip() for cell in cells]
        if columns is None:
            columns = _column_indexes(values)
            continue
        missing = set(_HEADER_KEYWORDS) - set(columns)
        if missing:
            raise ExtractionError(f"colonnes du bon à délivrer non reconnues : {', '.join(sorted(missing))}")
        row = {name: values[position] if position < len(values) else "" for name, position in columns.items()}
        if not row["dossier"] or "TOTAL" in row["dossier"].upper():
            continue
        quantite, conditionnement = parse_colis(row["colis"])
        rows.append(
            ExtractedRow(
                dossier=row["dossier"],
                expediteur=" ".join(row["expediteur"].split()),
                marques=" ".join(row["marques"].split()),
                colis=row["colis"],
                quantite=quantite,
                conditionnement=conditionnement,
                marchandise=" ".join(row["marchandise"].split()),
                poids=_as_number(row["poids"]),
                volume=_as_number(row["volume"]),
            )
        )
    return rows


def extract_text_rows(pdf_bytes: bytes) -> list[ExtractedRow]:
    """Every dossier row of every table the PDF's text layer carries."""
    import pdfplumber

    rows: list[ExtractedRow] = []
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables():
                    rows.extend(parse_table(table))
    except Exception as error:
        if isinstance(error, ExtractionError):
            raise
        raise ExtractionError("fichier illisible : ce n'est pas un PDF valide") from error
    return rows


async def extract_rows(pdf_bytes: bytes, filename: str) -> list[ExtractedRow]:
    """The PDF's dossier rows: the text layer first, Mistral OCR only for a scanned PDF."""
    rows = extract_text_rows(pdf_bytes)
    if rows:
        logger.info("text_extraction", filename=filename, rows=len(rows))
        return rows

    if not mistral_credential_configured():
        raise ExtractionError(
            "aucun texte lisible dans ce PDF (probablement un scan) : fournissez le PDF d'origine, "
            "généré par votre système, ou configurez MISTRAL_API_KEY pour l'OCR"
        )
    return await _ocr_rows(pdf_bytes, filename)


async def _ocr_rows(pdf_bytes: bytes, filename: str) -> list[ExtractedRow]:
    """The OCR fallback: page markdown, then the same fixed-column parse."""
    from utils.mistral import mistral_client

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
    logger.info("ocr_fallback", filename=filename, pages=len(ocr.pages))
    rows: list[ExtractedRow] = []
    for page in ocr.pages:
        rows.extend(_parse_ocr_markdown(page.markdown))
    if not rows:
        raise ExtractionError("aucune ligne de dossier trouvée dans le PDF : vérifiez qu'il s'agit d'un bon à délivrer")
    return rows


_ROW = re.compile(r"^\|\s*(.+?)\s*(?:\|\s*.+?)?\s*\|\s*$")
_SPLIT = re.compile(r"\s*\|\s*")
_OCR_COLUMNS = ("dossier", "expediteur", "marques", "colis", "marchandise", "poids", "volume")


def _parse_ocr_markdown(markdown: str) -> list[ExtractedRow]:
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
        values = dict(zip(_OCR_COLUMNS, cells))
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
    return rows
