"""Resolución de codepages VFP y decodificación trazada de bytes."""

from __future__ import annotations

from dataclasses import dataclass

# Mapeo oficial de bytes de Language Driver ID (LDID) en cabecera DBF de Visual FoxPro.
VFP_CODEPAGE_MAP: dict[int, str] = {
    0x01: "cp437",
    0x02: "cp850",
    0x03: "cp1252",
    0x04: "mac_roman",
    0x64: "cp852",
    0x65: "cp866",
    0x66: "cp865",
    0x67: "cp861",
    0x68: "cp895",
    0x69: "cp620",
    0x6A: "cp737",
    0x6B: "cp857",
    0x78: "cp950",
    0x79: "cp949",
    0x7A: "cp936",
    0x7B: "cp932",
    0x7C: "cp874",
    0x7D: "cp1255",
    0x7E: "cp1256",
    0xC8: "cp1250",
    0xC9: "cp1251",
    0xCA: "cp1254",
    0xCB: "cp1253",
}

DEFAULT_ASSUMED_ENCODING = "cp850"


@dataclass(frozen=True)
class CodepageInfo:
    """Información resuelta del codepage de una tabla DBF."""

    byte_value: int
    byte_hex: str
    encoding: str
    assumed: bool
    override: bool = False


@dataclass(frozen=True)
class DecodeResult:
    """Resultado determinista de decodificar bytes VFP a texto UTF-8."""

    text: str
    replacements: int
    trailing_spaces: int


def format_codepage_byte(codepage_byte: int) -> str:
    """Formatea un byte de codepage en hexadecimal con prefijo 0x y dos dígitos."""
    return f"0x{codepage_byte & 0xFF:02x}"


def resolve_codepage(
    codepage_byte: int,
    *,
    default_encoding: str = DEFAULT_ASSUMED_ENCODING,
    override_encoding: str | None = None,
) -> CodepageInfo:
    """Resuelve el encoding Python a partir del byte LDID del header DBF.

    Si el usuario provee ``override_encoding``, se usa ese valor y se marca ``override=True``.
    Si el byte es ``0x00`` o no está en la tabla conocida, se asume ``default_encoding``
    y se marca ``assumed=True`` (EC-A-04).
    """
    normalized_byte = codepage_byte & 0xFF
    byte_hex = format_codepage_byte(normalized_byte)

    if override_encoding is not None:
        return CodepageInfo(
            byte_value=normalized_byte,
            byte_hex=byte_hex,
            encoding=override_encoding.lower(),
            assumed=False,
            override=True,
        )

    known = VFP_CODEPAGE_MAP.get(normalized_byte)
    if known is not None:
        return CodepageInfo(
            byte_value=normalized_byte,
            byte_hex=byte_hex,
            encoding=known,
            assumed=False,
            override=False,
        )

    return CodepageInfo(
        byte_value=normalized_byte,
        byte_hex=byte_hex,
        encoding=default_encoding.lower(),
        assumed=True,
        override=False,
    )


def _decode_with_replacement_count(raw: bytes, encoding: str) -> tuple[str, int]:
    """Decodifica ``raw`` contando exactamente cuántos reemplazos se produjeron."""
    try:
        return raw.decode(encoding, errors="strict"), 0
    except UnicodeDecodeError:
        pass

    chunks: list[str] = []
    replacements = 0
    pos = 0
    total = len(raw)

    while pos < total:
        try:
            chunks.append(raw[pos:].decode(encoding, errors="strict"))
            break
        except UnicodeDecodeError as exc:
            if exc.start > 0:
                chunks.append(raw[pos : pos + exc.start].decode(encoding, errors="strict"))
            bad_len = max(1, exc.end - exc.start)
            chunks.append("\ufffd")
            replacements += bad_len
            pos += exc.start + bad_len

    return "".join(chunks), replacements


def decode_vfp_bytes(raw: bytes, encoding: str) -> DecodeResult:
    """Decodifica bytes VFP preservando espacios exactos y contando reemplazos.

    No aplica ``strip()`` silencioso; en su lugar devuelve ``trailing_spaces`` como
    métrica de diagnóstico (regla de preservación de texto).
    """
    text, replacements = _decode_with_replacement_count(raw, encoding)
    trailing_spaces = len(text) - len(text.rstrip(" "))
    return DecodeResult(
        text=text,
        replacements=replacements,
        trailing_spaces=trailing_spaces,
    )
