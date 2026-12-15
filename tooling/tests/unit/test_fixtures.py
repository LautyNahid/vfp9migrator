"""Pruebas de integridad del manifiesto y lectura oráculo con dbfread para fixtures."""

from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path

from dbfread import DBF

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = REPO_ROOT / "fixtures"
MANIFEST_PATH = FIXTURES_DIR / "MANIFEST.json"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_manifest_integrity_and_hashes() -> None:
    """MANIFEST.json debe existir y coincidir en tamaño y SHA-256 con cada fixture."""
    assert MANIFEST_PATH.is_file()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    assert manifest["schema_version"] == 1
    entries = manifest["fixtures"]
    assert isinstance(entries, list)
    assert len(entries) > 0

    for entry in entries:
        fixture_path = REPO_ROOT / entry["path"]
        assert fixture_path.is_file(), f"Falta el archivo fixture: {entry['path']}"
        actual_size = fixture_path.stat().st_size
        actual_hash = _sha256_file(fixture_path)
        assert actual_size == entry["size_bytes"]
        assert actual_hash == entry["sha256"]


def test_simple_dbf_oracle() -> None:
    """Valida fixtures/simple/simple.dbf mediante dbfread."""
    dbf = DBF(str(FIXTURES_DIR / "simple" / "simple.dbf"))
    records = list(dbf)
    deleted = list(dbf.deleted)

    assert len(dbf) == 3
    assert len(records) == 3
    assert len(deleted) == 0

    assert records[0]["ID"] == 1
    assert records[0]["NAME"] == "Alice"
    assert records[0]["CREATED"] == datetime.date(2026, 1, 15)
    assert records[0]["ACTIVE"] is True

    assert records[1]["ID"] == 2
    assert records[1]["NAME"] == "Bob"
    assert records[1]["CREATED"] is None
    assert records[1]["ACTIVE"] is False

    assert records[2]["ID"] == 3
    assert records[2]["NAME"] == "Charlie"
    assert records[2]["CREATED"] == datetime.date(2026, 12, 1)
    assert records[2]["ACTIVE"] is True


def test_memo_nulls_dbf_oracle() -> None:
    """Valida fixtures/memo_nulls/memo_nulls.dbf y su FPT asociado con dbfread."""
    dbf = DBF(str(FIXTURES_DIR / "memo_nulls" / "memo_nulls.dbf"), encoding="cp1252")
    records = list(dbf)
    deleted = list(dbf.deleted)

    assert len(dbf) == 3
    assert len(records) == 3
    assert len(deleted) == 0
    assert dbf.field_names == ["ID", "TITLE", "NOTES", "_NullFlags"]

    # Fila 1: ambos campos presentes, _NullFlags == 0x00
    assert records[0]["ID"] == 1
    assert records[0]["TITLE"] == "Primer titulo"
    assert records[0]["NOTES"] == "Primera nota en memo VFP.\r\nRegistro completo."
    assert records[0]["_NullFlags"] == b"\x00"

    # Fila 2: _NullFlags bit 0 (0x01) indica TITLE nulo en VFP; dbfread devuelve '' en campo C
    assert records[1]["ID"] == 2
    assert records[1]["TITLE"] == ""
    assert records[1]["NOTES"] == (
        "Segunda nota multilinea que supera un bloque de 64 bytes para "
        "verificar lectura de multiples bloques consecutivos en FPT."
    )
    assert records[1]["_NullFlags"] == b"\x01"

    # Fila 3: _NullFlags bit 1 (0x02) indica NOTES nulo y bloque memo 0 -> dbfread devuelve None
    assert records[2]["ID"] == 3
    assert records[2]["TITLE"] == "Tercer titulo"
    assert records[2]["NOTES"] is None
    assert records[2]["_NullFlags"] == b"\x02"


def test_deleted_cp850_dbf_oracle() -> None:
    """Valida registros activos, borrados lógicos y caracteres CP850 en deleted_cp850.dbf."""
    dbf = DBF(str(FIXTURES_DIR / "deleted_cp850" / "deleted_cp850.dbf"), encoding="cp850")
    active = list(dbf)
    deleted = list(dbf.deleted)

    assert len(dbf) == 2
    assert len(active) == 2
    assert len(deleted) == 2

    assert [r["CODE"] for r in active] == ["ART-001", "ART-003"]
    assert [r["CODE"] for r in deleted] == ["ART-002", "ART-004"]

    all_descriptions = [r["DESCRIP"] for r in active + deleted]
    for descrip in all_descriptions:
        assert "\ufffd" not in descrip

    joined = " ".join(all_descriptions)
    for expected_char in ("ñ", "á", "é", "í", "ó", "ú", "ü", "Ñ"):
        assert expected_char in joined
