"""Pruebas unitarias para el lector binario de archivos memo FPT/DCT."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from vfp_migrator.analyzer.fpt import FptFormatError, FptReader, find_companion_memo_file

REPO_ROOT = Path(__file__).resolve().parents[3]
MEMO_FPT = REPO_ROOT / "fixtures" / "memo_nulls" / "memo_nulls.fpt"
MEMO_DBF = REPO_ROOT / "fixtures" / "memo_nulls" / "memo_nulls.dbf"


def test_read_fixture_fpt_blocks() -> None:
    """Lee correctamente los bloques de texto de 1 y 2 bloques en memo_nulls.fpt."""
    reader = FptReader(MEMO_FPT)
    assert reader.block_size == 64

    memo_1 = reader.read_block(8)
    assert memo_1.is_binary is False
    assert memo_1.truncated is False
    assert memo_1.data.decode("cp1252") == "Primera nota en memo VFP.\r\nRegistro completo."

    memo_2 = reader.read_block(9)
    assert memo_2.is_binary is False
    assert memo_2.truncated is False
    assert memo_2.data.decode("cp1252") == (
        "Segunda nota multilinea que supera un bloque de 64 bytes para "
        "verificar lectura de multiples bloques consecutivos en FPT."
    )


def test_fpt_detects_binary_block_type(tmp_path: Path) -> None:
    """Un bloque con tipo != 1 (ej. 0 = imagen/binario) se marca is_binary=True."""
    header = bytearray(512)
    struct.pack_into(">I", header, 0, 9)
    struct.pack_into(">H", header, 6, 64)

    payload = b"\x89PNG\r\n\x1a\n"
    block = struct.pack(">II", 0, len(payload)) + payload
    block += b"\x00" * (64 - len(block))

    fpt_path = tmp_path / "binary.fpt"
    fpt_path.write_bytes(bytes(header) + block)

    reader = FptReader(fpt_path)
    memo = reader.read_block(8)
    assert memo.block_type == 0
    assert memo.is_binary is True
    assert memo.data == payload
    assert memo.truncated is False


def test_fpt_truncated_header_raises(tmp_path: Path) -> None:
    """EC-A-01: un FPT con menos de 512 bytes falla con FptFormatError accionable."""
    fpt_path = tmp_path / "broken.fpt"
    fpt_path.write_bytes(b"\x00" * 100)

    with pytest.raises(FptFormatError, match="truncado"):
        FptReader(fpt_path)


def test_fpt_truncated_block_marks_truncated(tmp_path: Path) -> None:
    """EC-A-01: un bloque cuya longitud declarada supera el archivo se marca truncated=True."""
    header = bytearray(512)
    struct.pack_into(">I", header, 0, 9)
    struct.pack_into(">H", header, 6, 64)

    # Declara 200 bytes pero el archivo solo contiene 10 bytes de datos.
    block = struct.pack(">II", 1, 200) + b"0123456789"
    fpt_path = tmp_path / "short_block.fpt"
    fpt_path.write_bytes(bytes(header) + block)

    reader = FptReader(fpt_path)
    memo = reader.read_block(8)
    assert memo.truncated is True
    assert memo.declared_length == 200
    assert memo.data == b"0123456789"


def test_fpt_out_of_range_block_raises(tmp_path: Path) -> None:
    """Solicitar un bloque fuera del tamaño del archivo lanza FptFormatError."""
    reader = FptReader(MEMO_FPT)
    with pytest.raises(FptFormatError, match="fuera de rango"):
        reader.read_block(999)


def test_find_companion_memo_file_case_insensitive(tmp_path: Path) -> None:
    """EC-A-07: encuentra .FPT / .DCT sin distinguir mayúsculas/minúsculas."""
    assert find_companion_memo_file(MEMO_DBF) == MEMO_FPT

    dbf_path = tmp_path / "Clientes.DBF"
    fpt_path = tmp_path / "clientes.fpt"
    dbf_path.write_bytes(b"")
    fpt_path.write_bytes(b"")
    assert find_companion_memo_file(dbf_path) == fpt_path

    dbc_path = tmp_path / "Sistema.DBC"
    dct_path = tmp_path / "SISTEMA.DCT"
    dbc_path.write_bytes(b"")
    dct_path.write_bytes(b"")
    assert find_companion_memo_file(dbc_path) == dct_path
