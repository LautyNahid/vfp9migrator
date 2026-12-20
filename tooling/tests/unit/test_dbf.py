"""Pruebas unitarias y contra oráculo dbfread para el lector binario DBF."""

from __future__ import annotations

import datetime
import struct
from decimal import Decimal
from pathlib import Path

import pytest
from dbfread import DBF

from vfp_migrator.analyzer.dbf import DbfFormatError, DbfReader

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = REPO_ROOT / "fixtures"


def _make_minimal_dbf(
    *,
    version: int = 0x03,
    codepage_byte: int = 0x03,
    table_flags: int = 0x00,
    fields: list[tuple[str, str, int, int, int]],
    records: list[bytes],
    declared_count: int | None = None,
) -> bytes:
    header_length = 32 + 32 * len(fields) + 1
    record_length = 1 + sum(f[2] for f in fields)
    header = bytearray(32)
    header[0] = version
    header[1], header[2], header[3] = 126, 12, 19
    struct.pack_into(
        "<I",
        header,
        4,
        len(records) if declared_count is None else declared_count,
    )
    struct.pack_into("<H", header, 8, header_length)
    struct.pack_into("<H", header, 10, record_length)
    header[28] = table_flags
    header[29] = codepage_byte

    descs = bytearray()
    offset = 1
    for name, ftype, length, decimals, flags in fields:
        desc = bytearray(32)
        name_b = name.encode("ascii")
        desc[0 : len(name_b)] = name_b
        desc[11] = ord(ftype)
        struct.pack_into("<I", desc, 12, offset)
        desc[16] = length
        desc[17] = decimals
        desc[18] = flags
        descs.extend(desc)
        offset += length

    out = bytearray(header)
    out.extend(descs)
    out.append(0x0D)
    for rec in records:
        out.extend(rec)
    out.append(0x1A)
    return bytes(out)


def test_simple_dbf_matches_dbfread_oracle() -> None:
    """Valida lectura de simple.dbf y la contrasta campo a campo contra dbfread."""
    dbf_path = FIXTURES_DIR / "simple" / "simple.dbf"
    reader = DbfReader(dbf_path)
    records, stats = reader.read_all()

    oracle = list(DBF(str(dbf_path)))

    assert stats.records_total == 3
    assert stats.records_active == 3
    assert stats.records_deleted == 0
    assert stats.warnings == []
    assert reader.header.codepage.encoding == "cp1252"

    for rec, exp in zip(records, oracle, strict=True):
        assert rec.deleted is False
        assert rec.values["ID"] == exp["ID"]
        # Nuestro lector preserva espacios finales; al quitarlos coincide con dbfread.
        assert rec.values["NAME"].rstrip(" ") == exp["NAME"]
        assert len(rec.values["NAME"]) == 30
        assert rec.values["CREATED"] == exp["CREATED"]
        assert rec.values["ACTIVE"] == exp["ACTIVE"]


def test_memo_nulls_dbf_handles_null_flags_and_memos() -> None:
    """EC-A-06: _NullFlags marca NULL correctamente y lee memos FPT multipágina."""
    dbf_path = FIXTURES_DIR / "memo_nulls" / "memo_nulls.dbf"
    reader = DbfReader(dbf_path)
    records, stats = reader.read_all()

    assert reader.header.has_null_flags is True
    assert reader.header.has_memo_flag is True
    assert stats.records_total == 3
    assert stats.warnings == []

    fields_by_name = {f.name: f for f in reader.header.fields}
    assert fields_by_name["TITLE"].is_nullable is True
    assert fields_by_name["NOTES"].is_nullable is True
    assert fields_by_name["_NullFlags"].is_system is True

    # Fila 1: ambos presentes
    assert records[0].values["ID"] == 1
    assert records[0].values["TITLE"].rstrip(" ") == "Primer titulo"
    assert records[0].values["NOTES"] == "Primera nota en memo VFP.\r\nRegistro completo."

    # Fila 2: TITLE es NULL por bit 0 de _NullFlags
    assert records[1].values["ID"] == 2
    assert records[1].values["TITLE"] is None
    assert "multiples bloques consecutivos" in records[1].values["NOTES"]

    # Fila 3: NOTES es NULL por bit 1 de _NullFlags
    assert records[2].values["ID"] == 3
    assert records[2].values["TITLE"].rstrip(" ") == "Tercer titulo"
    assert records[2].values["NOTES"] is None


def test_deleted_cp850_matches_oracle_and_uses_decimal() -> None:
    """Valida borrados 0x2A, CP850 y que los decimales monetarios nunca usen float."""
    dbf_path = FIXTURES_DIR / "deleted_cp850" / "deleted_cp850.dbf"
    reader = DbfReader(dbf_path)
    records, stats = reader.read_all()

    oracle_dbf = DBF(str(dbf_path), encoding="cp850")
    oracle_active = list(oracle_dbf)
    oracle_deleted = list(oracle_dbf.deleted)

    assert reader.header.codepage.encoding == "cp850"
    assert stats.records_total == 4
    assert stats.records_active == 2
    assert stats.records_deleted == 2
    assert stats.encoding_replacements == 0

    active = [r for r in records if not r.deleted]
    deleted = [r for r in records if r.deleted]

    assert [r.values["CODE"].rstrip(" ") for r in active] == [r["CODE"] for r in oracle_active]
    assert [r.values["CODE"].rstrip(" ") for r in deleted] == [r["CODE"] for r in oracle_deleted]

    for rec in records:
        amount = rec.values["AMOUNT"]
        assert isinstance(amount, Decimal)
        assert not isinstance(amount, float)


def test_empty_dbf_ec_a_02(tmp_path: Path) -> None:
    """EC-A-02: una tabla DBF válida sin registros devuelve 0 filas sin error."""
    raw = _make_minimal_dbf(
        fields=[("ID", "N", 4, 0, 0)],
        records=[],
    )
    path = tmp_path / "empty.dbf"
    path.write_bytes(raw)

    records, stats = DbfReader(path).read_all()
    assert records == []
    assert stats.records_total == 0
    assert stats.warnings == []


def test_record_count_mismatch_ec_a_03(tmp_path: Path) -> None:
    """EC-A-03: discrepancia entre record_count del header y registros reales se advierte."""
    raw = _make_minimal_dbf(
        fields=[("ID", "N", 4, 0, 0)],
        records=[b"    1", b"    2"],
        declared_count=5,
    )
    path = tmp_path / "mismatch.dbf"
    path.write_bytes(raw)

    records, stats = DbfReader(path).read_all()
    assert len(records) == 2
    assert stats.records_total == 2
    assert any("Discrepancia de registros" in w for w in stats.warnings)


def test_missing_fpt_emits_warning_and_continues_ec_a_01(tmp_path: Path) -> None:
    """EC-A-01: si falta el .FPT, se reporta memo_ilegible y la lectura continúa."""
    raw = _make_minimal_dbf(
        version=0x30,
        table_flags=0x02,
        fields=[("ID", "I", 4, 0, 0), ("NOTE", "M", 4, 0, 0)],
        records=[b" " + struct.pack("<iI", 1, 8)],
    )
    path = tmp_path / "orphan_memo.dbf"
    path.write_bytes(raw)

    records, stats = DbfReader(path).read_all()
    assert len(records) == 1
    assert records[0].values["ID"] == 1
    assert records[0].values["NOTE"] == ""
    assert any("memo_ilegible" in w for w in stats.warnings)


def test_currency_and_datetime_types(tmp_path: Path) -> None:
    """Los tipos Y (Currency) devuelven Decimal exacto y T (DateTime) devuelve datetime naive."""
    # Julian day para 2026-01-15 es 2461056; 12:30:00.000 = 45_000_000 ms.
    rec_1 = b" " + struct.pack("<qII", 1234567, 2461056, 45_000_000)
    rec_2 = b" " + struct.pack("<qII", -5000, 0, 0)
    raw = _make_minimal_dbf(
        version=0x30,
        codepage_byte=0x00,  # EC-A-04: asumido cp850
        fields=[("PRICE", "Y", 8, 4, 0), ("STAMP", "T", 8, 0, 0)],
        records=[rec_1, rec_2],
    )
    path = tmp_path / "types.dbf"
    path.write_bytes(raw)

    records, stats = DbfReader(path).read_all()
    assert records[0].values["PRICE"] == Decimal("123.4567")
    assert records[0].values["STAMP"] == datetime.datetime(2026, 1, 15, 12, 30, 0)
    assert records[0].values["STAMP"].tzinfo is None
    assert records[1].values["PRICE"] == Decimal("-0.5000")
    assert records[1].values["STAMP"] is None
    assert any("encoding_asumido" in w for w in stats.warnings)


def test_truncated_dbf_header_raises(tmp_path: Path) -> None:
    """Un DBF truncado en cabecera lanza DbfFormatError accionable."""
    path = tmp_path / "corrupt.dbf"
    path.write_bytes(b"\x03\x7e\x0c")

    with pytest.raises(DbfFormatError, match="truncado"):
        DbfReader(path)
