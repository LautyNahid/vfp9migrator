"""Pruebas unitarias para resolución de codepages VFP y decodificación trazada."""

from __future__ import annotations

from vfp_migrator.analyzer.codepages import (
    DEFAULT_ASSUMED_ENCODING,
    decode_vfp_bytes,
    resolve_codepage,
)


def test_resolve_known_codepages() -> None:
    """Los bytes conocidos (0x02 CP850, 0x03 CP1252) se resuelven sin marcar assumed."""
    cp850 = resolve_codepage(0x02)
    assert cp850.byte_hex == "0x02"
    assert cp850.encoding == "cp850"
    assert cp850.assumed is False
    assert cp850.override is False

    cp1252 = resolve_codepage(0x03)
    assert cp1252.byte_hex == "0x03"
    assert cp1252.encoding == "cp1252"
    assert cp1252.assumed is False


def test_resolve_zero_or_unknown_codepage_assumes_cp850() -> None:
    """EC-A-04: codepage 0x00 o desconocido asume cp850 y marca assumed=True."""
    zero = resolve_codepage(0x00)
    assert zero.byte_hex == "0x00"
    assert zero.encoding == DEFAULT_ASSUMED_ENCODING
    assert zero.assumed is True
    assert zero.override is False

    unknown = resolve_codepage(0xFE)
    assert unknown.byte_hex == "0xfe"
    assert unknown.encoding == DEFAULT_ASSUMED_ENCODING
    assert unknown.assumed is True


def test_resolve_codepage_override() -> None:
    """Un override explícito reemplaza el byte del header y marca override=True."""
    overridden = resolve_codepage(0x00, override_encoding="CP1252")
    assert overridden.byte_hex == "0x00"
    assert overridden.encoding == "cp1252"
    assert overridden.assumed is False
    assert overridden.override is True


def test_decode_vfp_bytes_preserves_trailing_spaces() -> None:
    """El texto se preserva sin trim silencioso y se cuentan espacios finales."""
    raw = "Caño ñandú   ".encode("cp850")
    result = decode_vfp_bytes(raw, "cp850")

    assert result.text == "Caño ñandú   "
    assert result.replacements == 0
    assert result.trailing_spaces == 3


def test_decode_vfp_bytes_counts_invalid_bytes_ec_a_05() -> None:
    """EC-A-05: bytes inválidos para el codepage se reemplazan y se contabilizan."""
    # En cp1252 los bytes 0x81 y 0x8D no están definidos.
    raw = b"OK" + bytes([0x81]) + b"MID" + bytes([0x8D]) + b"END"
    result = decode_vfp_bytes(raw, "cp1252")

    assert result.text == "OK\ufffdMID\ufffdEND"
    assert result.replacements == 2
    assert result.trailing_spaces == 0
