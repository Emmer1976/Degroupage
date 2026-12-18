"""The bon à délivrer parser: the real table of the sample PDF, traps included."""

import pytest
from api.extract import ExtractionError, conditionnement_code, parse_colis, parse_table
from api.soget import annonce_reference

# The table pdfplumber extracts from the sample bon à délivrer (Cargo Lines, MSC ROMANE).
SAMPLE = [
    ["N° DOSSIER", "EXPEDITEUR (NOM + VILLE)", "MARQUES", "COLIS", "MARCHANDISE", "POIDS", "VOLUME", "ART.", "DATE", "TRANSITAIRE"],
    ["594/20/82/0036", "PARAMOUNT SURGIMED\nNHAVA SHEVA-INDE", "PO2003111 / 1-183 / \nPARAMOUNT", "183 CAISSE(S)", "MATERIEL MEDICAL", " 1817.50", " 7.725", "1", None, None],
    ["594/20/82/0037", "WELSPRING UNIVERSAL\nNHAVA SHEVA-INDE", "MTF / 1-522 / \nWELSPRING / 5998133", "11 PALETTE(S)", "PIECES DETACHEE", " 5938.65", " 14.037", "2", None, None],
    ["594/20/82/0039", "DHL MUMBAI\nNHAVA SHEVA-INDE", "26220211 / 6200016858", "12 COLIS", "PIECES MOULEE", " 2958.81", " 11.979", "4", None, None],
    [None, None, None, None, None, "------> TOTAL :  23810.57", "55.282", None, None, None],
]


def test_a_bon_a_delivrer_parses_to_one_row_per_dossier() -> None:
    rows = parse_table(SAMPLE)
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


def test_the_totals_line_is_not_a_row() -> None:
    rows = parse_table(SAMPLE)
    assert len(rows) == 3
    assert all("TOTAL" not in row.dossier.upper() for row in rows)


def test_an_unrecognised_table_is_refused() -> None:
    with pytest.raises(ExtractionError):
        parse_table([["Colonne", "Autre"], ["valeur", "x"]])


def test_the_annonce_reference_is_the_dossier_suffix() -> None:
    assert annonce_reference("594/20/82/0036") == "82/0036"
    assert annonce_reference("594/20/82/0036/") == "82/0036"
