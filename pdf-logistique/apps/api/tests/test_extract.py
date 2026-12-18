"""The bon à délivrer parser: real column layouts, traps included."""

import pytest
from api.extract import ExtractionError, conditionnement_code, parse_colis, parse_markdown
from api.soget import annonce_reference

SAMPLE = """
# BON A DELIVRER

NAVIRE : MSC ROMANE

| N° DOSSIER | EXPEDITEUR (NOM + VILLE) | MARQUES | COLIS | MARCHANDISE | POIDS | VOLUME | ART. | DATE | TRANSITAIRE |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 594/20/82/0036 | PARAMOUNT SURGIMED NHAVA SHEVA-INDE | PO2003111 / 1-183 / PARAMOUNT | 183 CAISSE(S) | MATERIEL MEDICAL | 1817.50 | 7.725 | 1 | | |
| 594/20/82/0037 | WELSPRING UNIVERSAL NHAVA SHEVA-INDE | MTF / 1-522 / WELSPRING / 5998133 | 11 PALETTE(S) | PIECES DETACHEE | 5938.65 | 14.037 | 2 | | |
| 594/20/82/0039 | DHL MUMBAI NHAVA SHEVA-INDE | 26220211 / 6200016858 | 12 COLIS | PIECES MOULEE | 2958.81 | 11.979 | 3 | | |
|---> TOTAL : 23810.57 | | | | | 55.282 | | | |
"""


def test_a_bon_a_delivrer_parses_to_one_row_per_dossier() -> None:
    rows = parse_markdown(SAMPLE)
    assert [row.dossier for row in rows] == ["594/20/82/0036", "594/20/82/0037", "594/20/82/0039"]
    first = rows[0]
    assert first.expediteur == "PARAMOUNT SURGIMED NHAVA SHEVA-INDE"
    assert first.marques == "PO2003111 / 1-183 / PARAMOUNT"
    assert first.marchandise == "MATERIEL MEDICAL"
    assert first.poids == 1817.50
    assert first.volume == 7.725


def test_conditionnement_is_translated_to_the_site_code() -> None:
    assert parse_colis("183 CAISSE(S)") == (183, "CS")
    assert parse_colis("11 PALETTE(S)") == (11, "PL")
    assert parse_colis("12 COLIS") == (12, "PK")
    assert parse_colis("171 CARTON(S)") == (171, "CT")


def test_a_bare_quantity_keeps_the_default_code() -> None:
    assert parse_colis("474") == (474, "")
    assert conditionnement_code("inconnu") == "PK"


def test_a_totals_line_and_the_header_are_not_rows() -> None:
    rows = parse_markdown(SAMPLE)
    assert all(not row.dossier.startswith("--->") for row in rows)
    assert len(rows) == 3


def test_a_markdown_without_dossier_rows_is_refused() -> None:
    with pytest.raises(ExtractionError):
        parse_markdown("| Colonne |\n| --- |\n| valeur |")


def test_the_annonce_reference_is_the_dossier_suffix() -> None:
    assert annonce_reference("594/20/82/0036") == "82/0036"
    assert annonce_reference("594/20/82/0036/") == "82/0036"
