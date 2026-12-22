"""Generador determinista de fixtures DBF/FPT sintéticos para pruebas."""

from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent
FIXED_DATE_YMD = (126, 12, 13)  # 2026-12-13 -> year - 1900 = 126


@dataclass(frozen=True)
class FieldSpec:
    """Definición de un campo en la cabecera DBF."""

    name: str
    field_type: str
    length: int
    decimals: int = 0
    flags: int = 0x00


def _build_dbf(
    *,
    version: int,
    codepage_byte: int,
    table_flags: int,
    fields: list[FieldSpec],
    records: list[bytes],
    has_backlink: bool = False,
) -> bytes:
    """Construye los bytes completos de un archivo DBF válido."""
    num_fields = len(fields)
    backlink_size = 263 if has_backlink else 0
    header_length = 32 + 32 * num_fields + 1 + backlink_size
    record_length = 1 + sum(f.length for f in fields)

    for idx, rec in enumerate(records):
        if len(rec) != record_length:
            raise ValueError(
                f"Registro {idx} tiene longitud {len(rec)}, esperada {record_length}"
            )

    header = bytearray(32)
    header[0] = version
    header[1], header[2], header[3] = FIXED_DATE_YMD
    struct.pack_into("<I", header, 4, len(records))
    struct.pack_into("<H", header, 8, header_length)
    struct.pack_into("<H", header, 10, record_length)
    header[28] = table_flags
    header[29] = codepage_byte

    field_descriptors = bytearray()
    offset = 1
    for field in fields:
        desc = bytearray(32)
        name_bytes = field.name.encode("ascii")
        if len(name_bytes) > 10:
            raise ValueError(f"Nombre de campo demasiado largo: {field.name}")
        desc[0 : len(name_bytes)] = name_bytes
        desc[11] = ord(field.field_type)
        struct.pack_into("<I", desc, 12, offset)
        desc[16] = field.length
        desc[17] = field.decimals
        desc[18] = field.flags
        field_descriptors.extend(desc)
        offset += field.length

    buf = bytearray()
    buf.extend(header)
    buf.extend(field_descriptors)
    buf.append(0x0D)  # Field terminator
    if has_backlink:
        buf.extend(b"\x00" * 263)
    for rec in records:
        buf.extend(rec)
    buf.append(0x1A)  # EOF marker
    return bytes(buf)


def _pad_char(text: str, length: int, encoding: str) -> bytes:
    encoded = text.encode(encoding)
    if len(encoded) > length:
        raise ValueError(
            f"Texto {text!r} excede longitud {length} en {encoding}: {len(encoded)}"
        )
    return encoded + b" " * (length - len(encoded))


def _pad_num(value: str, length: int) -> bytes:
    encoded = value.encode("ascii")
    if len(encoded) > length:
        raise ValueError(f"Número {value!r} excede longitud {length}")
    return b" " * (length - len(encoded)) + encoded


def _generate_simple() -> bytes:
    fields = [
        FieldSpec("ID", "N", 6, 0),
        FieldSpec("NAME", "C", 30, 0),
        FieldSpec("CREATED", "D", 8, 0),
        FieldSpec("ACTIVE", "L", 1, 0),
    ]
    records = [
        b" "
        + _pad_num("1", 6)
        + _pad_char("Alice", 30, "cp1252")
        + b"20260115"
        + b"T",
        b" "
        + _pad_num("2", 6)
        + _pad_char("Bob", 30, "cp1252")
        + b"        "
        + b"F",
        b" "
        + _pad_num("3", 6)
        + _pad_char("Charlie", 30, "cp1252")
        + b"20261201"
        + b"T",
    ]
    return _build_dbf(
        version=0x03,
        codepage_byte=0x03,
        table_flags=0x00,
        fields=fields,
        records=records,
        has_backlink=False,
    )


def _build_fpt(memos: list[bytes], block_size: int = 64) -> tuple[bytes, list[int]]:
    """Construye un archivo FPT de VFP y retorna (bytes_fpt, block_numbers)."""
    if 512 % block_size != 0:
        raise ValueError("block_size debe dividir exactamente a 512")

    next_block = 512 // block_size  # 8 para block_size=64
    block_numbers: list[int] = []
    body = bytearray()

    for text_bytes in memos:
        block_numbers.append(next_block)
        block_header = struct.pack(">II", 1, len(text_bytes))  # block_type=1 (text)
        raw_entry = block_header + text_bytes
        blocks_needed = (len(raw_entry) + block_size - 1) // block_size
        padded_len = blocks_needed * block_size
        body.extend(raw_entry)
        body.extend(b"\x00" * (padded_len - len(raw_entry)))
        next_block += blocks_needed

    fpt_header = bytearray(512)
    struct.pack_into(">I", fpt_header, 0, next_block)
    struct.pack_into(">H", fpt_header, 6, block_size)

    return bytes(fpt_header) + bytes(body), block_numbers


def _generate_memo_nulls() -> tuple[bytes, bytes]:
    memo_1 = "Primera nota en memo VFP.\r\nRegistro completo.".encode("cp1252")
    memo_2 = (
        "Segunda nota multilinea que supera un bloque de 64 bytes para "
        "verificar lectura de multiples bloques consecutivos en FPT."
    ).encode("cp1252")
    fpt_bytes, [blk_1, blk_2] = _build_fpt([memo_1, memo_2], block_size=64)

    fields = [
        FieldSpec("ID", "I", 4, 0, flags=0x00),
        FieldSpec("TITLE", "C", 20, 0, flags=0x02),  # nullable bit 0
        FieldSpec("NOTES", "M", 4, 0, flags=0x02),  # nullable bit 1
        FieldSpec("_NullFlags", "0", 1, 0, flags=0x01),  # system column
    ]

    records = [
        # Row 1: valid TITLE, valid NOTES (blk_1), _NullFlags = 0x00
        b" "
        + struct.pack("<i", 1)
        + _pad_char("Primer titulo", 20, "cp1252")
        + struct.pack("<I", blk_1)
        + bytes([0x00]),
        # Row 2: NULL TITLE (bit 0 = 0x01), valid NOTES (blk_2)
        b" "
        + struct.pack("<i", 2)
        + (b" " * 20)
        + struct.pack("<I", blk_2)
        + bytes([0x01]),
        # Row 3: valid TITLE, NULL NOTES (bit 1 = 0x02, memo block = 0)
        b" "
        + struct.pack("<i", 3)
        + _pad_char("Tercer titulo", 20, "cp1252")
        + struct.pack("<I", 0)
        + bytes([0x02]),
    ]

    dbf_bytes = _build_dbf(
        version=0x30,
        codepage_byte=0x03,
        table_flags=0x02,  # has memo
        fields=fields,
        records=records,
        has_backlink=True,
    )
    return dbf_bytes, fpt_bytes


def _generate_deleted_cp850() -> bytes:
    fields = [
        FieldSpec("CODE", "C", 10, 0),
        FieldSpec("DESCRIP", "C", 40, 0),
        FieldSpec("AMOUNT", "N", 10, 2),
    ]
    records = [
        b" "
        + _pad_char("ART-001", 10, "cp850")
        + _pad_char("Caño estándar 1/2 pulg.", 40, "cp850")
        + _pad_num("1250.50", 10),
        b"*"
        + _pad_char("ART-002", 10, "cp850")
        + _pad_char("Válvula de presión rápida", 40, "cp850")
        + _pad_num("890.00", 10),
        b" "
        + _pad_char("ART-003", 10, "cp850")
        + _pad_char("Cigüeñal único Ñandú", 40, "cp850")
        + _pad_num("15420.75", 10),
        b"*"
        + _pad_char("ART-004", 10, "cp850")
        + _pad_char("Bujía térmica índice A", 40, "cp850")
        + _pad_num("310.25", 10),
    ]
    return _build_dbf(
        version=0x03,
        codepage_byte=0x02,  # CP850
        table_flags=0x00,
        fields=fields,
        records=records,
        has_backlink=False,
    )


def _generate_code_sample() -> list[tuple[str, bytes, str]]:
    """Genera un proyecto VFP sintético con .PJX/.PJT, .PRG y .H para Sprint 3."""
    # Memos para sample.pjt
    memos: list[bytes] = [
        b"sample.pjx\x00",  # 0: header NAME
        b".\x00",  # 1: header HOMEDIR
        b"sample.exe\x00",  # 2: header OUTFILE
        b"Proyecto sintetico de prueba Sprint 3\x00",  # 3: header COMMENTS
        b"progs\\main.prg\x00",  # 4
        b"progs\\calc_totals.prg\x00",  # 5
        b"progs\\legacy_io.prg\x00",  # 6
        b"include\\app_const.h\x00",  # 7
        b"progs\\missing_module.prg\x00",  # 8 (EC-A-09: ausente en disco)
    ]
    pjt_bytes, blks = _build_fpt(memos, block_size=64)

    pjx_fields = [
        FieldSpec("NAME", "M", 4, 0),
        FieldSpec("TYPE", "C", 1, 0),
        FieldSpec("EXCLUDE", "L", 1, 0),
        FieldSpec("MAINPROG", "L", 1, 0),
        FieldSpec("HOMEDIR", "M", 4, 0),
        FieldSpec("OUTFILE", "M", 4, 0),
        FieldSpec("DEBUG", "L", 1, 0),
        FieldSpec("ENCRYPT", "L", 1, 0),
        FieldSpec("SAVECODE", "L", 1, 0),
        FieldSpec("COMMENTS", "M", 4, 0),
    ]

    def _pjx_row(
        *,
        name_blk: int,
        type_code: str,
        exclude: bool = False,
        mainprog: bool = False,
        homedir_blk: int = 0,
        outfile_blk: int = 0,
        debug: bool = False,
        encrypt: bool = False,
        savecode: bool = False,
        comments_blk: int = 0,
    ) -> bytes:
        return (
            b" "
            + struct.pack("<I", name_blk)
            + type_code.encode("ascii")
            + (b"T" if exclude else b"F")
            + (b"T" if mainprog else b"F")
            + struct.pack("<I", homedir_blk)
            + struct.pack("<I", outfile_blk)
            + (b"T" if debug else b"F")
            + (b"T" if encrypt else b"F")
            + (b"T" if savecode else b"F")
            + struct.pack("<I", comments_blk)
        )

    pjx_records = [
        _pjx_row(
            name_blk=blks[0],
            type_code="H",
            homedir_blk=blks[1],
            outfile_blk=blks[2],
            debug=True,
            savecode=True,
            comments_blk=blks[3],
        ),
        _pjx_row(name_blk=blks[4], type_code="P", mainprog=True),
        _pjx_row(name_blk=blks[5], type_code="P"),
        _pjx_row(name_blk=blks[6], type_code="P", exclude=True),
        _pjx_row(name_blk=blks[7], type_code="T"),
        _pjx_row(name_blk=blks[8], type_code="P"),
    ]
    pjx_bytes = _build_dbf(
        version=0x30,
        codepage_byte=0x03,
        table_flags=0x02,
        fields=pjx_fields,
        records=pjx_records,
        has_backlink=True,
    )

    app_const_h = "#DEFINE TAX_RATE 0.21\n#DEFINE APP_TITLE \"Tastrade Sample\"\n".encode("utf-8")

    main_prg = (
        "* Programa principal del fixture sintetico\n"
        "#INCLUDE ../include/app_const.h\n"
        "SET PROCEDURE TO calc_totals ADDITIVE\n"
        "DO init_app\n"
        "USE orders IN 0 SHARED\n"
        "lnTotal = calc_tax(100.00)\n"
        "DO FORM frm_orders\n"
        "REPORT FORM rpt_invoice PREVIEW\n"
        "\n"
        "PROCEDURE init_app\n"
        "    LOCAL lcStatus\n"
        "    lcStatus = \"OK\" && comentario inline que no es macro\n"
        "    IF NOT EMPTY(lcStatus)\n"
        "        DO legacy_io\n"
        "    ENDIF\n"
        "ENDPROC\n"
    ).encode("utf-8")

    calc_totals_prg = (
        "NOTE Modulo de calculos financieros\n"
        "#INCLUDE missing_defs.h\n"
        "\n"
        "FUNCTION calc_tax(tnAmount)\n"
        "    LOCAL lnTax\n"
        "    IF tnAmount > 0 AND tnAmount < 100000\n"
        "        lnTax = tnAmount * ;\n"
        "            0.21\n"
        "    ELSE\n"
        "        lnTax = 0\n"
        "    ENDIF\n"
        "    RETURN apply_discount(lnTax, 0.05)\n"
        "ENDFUNC\n"
        "\n"
        "FUNCTION apply_discount(tnValue, tnRate)\n"
        "    RETURN ROUND(tnValue * (1 - tnRate), 2)\n"
        "ENDFUNC\n"
        "\n"
        "DEFINE CLASS OrderCalculator AS Custom\n"
        "    PROCEDURE Compute(tnSubtotal)\n"
        "        LOCAL lnIdx\n"
        "        FOR lnIdx = 1 TO 3\n"
        "            tnSubtotal = tnSubtotal + 1\n"
        "        ENDFOR\n"
        "        RETURN tnSubtotal\n"
        "    ENDPROC\n"
        "    HIDDEN FUNCTION ValidateAmount(tnAmount)\n"
        "        RETURN tnAmount >= 0\n"
        "    ENDFUNC\n"
        "ENDDEFINE\n"
    ).encode("utf-8")

    legacy_io_prg = (
        "* Modulo con features riesgosas de VFP 9\n"
        "PROCEDURE sync_external\n"
        "    DECLARE INTEGER GetTickCount IN kernel32.dll\n"
        "    lnConn = SQLSTRINGCONNECT(\"Driver=SQL Server\")\n"
        "    SQLEXEC(lnConn, \"SELECT * FROM orders\", \"crsOrders\")\n"
        "    loExcel = CREATEOBJECT(\"Excel.Application\")\n"
        "    lcField = \"total_amount\"\n"
        "    lnVal = &lcField.\n"
        "    lnEval = EVALUATE(\"1 + 2\")\n"
        "    EXECSCRIPT(\"RETURN 42\")\n"
        "ENDPROC\n"
    ).encode("utf-8")

    return [
        (
            "code_sample/sample.pjx",
            pjx_bytes,
            "Proyecto VFP 9 sintético (.PJX) con cabecera, 4 archivos reales y 1 referencia faltante (EC-A-09).",
        ),
        (
            "code_sample/sample.pjt",
            pjt_bytes,
            "Archivo memo .PJT asociado a sample.pjx.",
        ),
        (
            "code_sample/include/app_const.h",
            app_const_h,
            "Archivo de cabecera #INCLUDE resuelto en code_sample.",
        ),
        (
            "code_sample/progs/main.prg",
            main_prg,
            "Programa principal .PRG con #INCLUDE resuelto, SET PROCEDURE, DO, DO FORM, REPORT FORM y USE.",
        ),
        (
            "code_sample/progs/calc_totals.prg",
            calc_totals_prg,
            "Programa .PRG con funciones, DEFINE CLASS + métodos, continuación ';', #INCLUDE ausente (EC-A-10).",
        ),
        (
            "code_sample/progs/legacy_io.prg",
            legacy_io_prg,
            "Programa .PRG con SQLEXEC, DECLARE DLL, CREATEOBJECT COM, macro '&' (EC-A-11), EVALUATE y EXECSCRIPT.",
        ),
    ]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    """Genera todos los fixtures binarios y actualiza MANIFEST.json."""
    simple_dbf = _generate_simple()
    memo_dbf, memo_fpt = _generate_memo_nulls()
    deleted_dbf = _generate_deleted_cp850()

    outputs: list[tuple[str, bytes, str]] = [
        *_generate_code_sample(),
        (
            "deleted_cp850/deleted_cp850.dbf",
            deleted_dbf,
            "Tabla DBF con codepage CP850 (0x02), caracteres españoles y 4 registros (2 activos, 2 borrados lógicos 0x2A).",
        ),
        (
            "memo_nulls/memo_nulls.dbf",
            memo_dbf,
            "Tabla VFP 9 (0x30) con backlink de 263 bytes, campo entero I, campos nullables C/M, _NullFlags y 3 registros activos.",
        ),
        (
            "memo_nulls/memo_nulls.fpt",
            memo_fpt,
            "Archivo memo FPT (bloques de 64 bytes) asociado a memo_nulls.dbf con memos de 1 y 2 bloques.",
        ),
        (
            "simple/simple.dbf",
            simple_dbf,
            "Tabla DBF simple con campos ID (N(6,0)), NAME (C(30)), CREATED (D, incluye fecha vacía) y ACTIVE (L), 3 registros activos.",
        ),
    ]

    manifest_entries = []
    for rel_path, content, description in outputs:
        target = FIXTURES_DIR / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        manifest_entries.append(
            {
                "path": f"fixtures/{rel_path}",
                "size_bytes": len(content),
                "sha256": _sha256_bytes(content),
                "description": description,
            }
        )

    manifest = {
        "schema_version": 1,
        "generator": "fixtures/generate_fixtures.py",
        "fixtures": manifest_entries,
    }
    manifest_path = FIXTURES_DIR / "MANIFEST.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"Generados {len(outputs)} archivos binarios y {manifest_path.name}.")


if __name__ == "__main__":
    main()
