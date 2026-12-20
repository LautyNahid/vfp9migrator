"""Pruebas unitarias para el lector de contenedores .DBC (+ .DCT)."""

from __future__ import annotations

import struct
from pathlib import Path

from vfp_migrator.analyzer.dbc import (
    PROP_INDEX_TYPE,
    PROP_RELATION_CHILD_TAG,
    PROP_RELATION_PARENT_TABLE,
    PROP_RELATION_PARENT_TAG,
    PROP_TABLE_PATH,
    PROP_VIEW_SQL,
    parse_dbc_properties,
    read_dbc,
)


def _tlv(prop_id: int, value: bytes) -> bytes:
    total_len = 7 + len(value)
    return struct.pack("<IHB", total_len, 1, prop_id) + value


def _build_synthetic_dbc(target_dir: Path, *, include_sp: bool = True) -> Path:
    """Construye un .DBC + .DCT sintético válido en formato VFP 9."""
    # Construimos un FPT (.DCT) con los memos usados por los registros del DBC.
    memos: list[tuple[int, bytes]] = [
        (0, _tlv(PROP_TABLE_PATH, b"clientes.dbf\x00")),
        (0, _tlv(PROP_INDEX_TYPE, b"\x01")),
        (0, _tlv(PROP_TABLE_PATH, b"pedidos.dbf\x00")),
        (0, _tlv(PROP_INDEX_TYPE, b"\x01")),
        (
            0,
            _tlv(PROP_RELATION_CHILD_TAG, b"cliente_id\x00")
            + _tlv(PROP_RELATION_PARENT_TABLE, b"clientes\x00")
            + _tlv(PROP_RELATION_PARENT_TAG, b"cliente_id\x00"),
        ),
        (
            0,
            _tlv(
                PROP_VIEW_SQL,
                b"SELECT Clientes.nombre, Pedidos.total FROM demo!Clientes, demo!Pedidos\x00",
            ),
        ),
    ]
    sp_code = (
        b"FUNCTION NextId(tcAlias)\r\n"
        b"  LOCAL lnId\r\n"
        b"  RETURN 1\r\n"
        b"ENDFUNC\r\n\r\n"
        b"PROCEDURE AuditLog\r\n"
        b"  * comentario\r\n"
        b"  WAIT WINDOW 'ok'\r\n"
        b"ENDPROC\r\n"
    )
    if include_sp:
        memos.append((1, sp_code))

    block_size = 64
    next_block = 512 // block_size
    block_nums: list[int] = []
    fpt_body = bytearray()
    for block_type, payload in memos:
        block_nums.append(next_block)
        raw = struct.pack(">II", block_type, len(payload)) + payload
        blocks_needed = (len(raw) + block_size - 1) // block_size
        fpt_body.extend(raw + b"\x00" * (blocks_needed * block_size - len(raw)))
        next_block += blocks_needed

    fpt_header = bytearray(512)
    struct.pack_into(">I", fpt_header, 0, next_block)
    struct.pack_into(">H", fpt_header, 6, block_size)
    (target_dir / "demo.dct").write_bytes(bytes(fpt_header) + bytes(fpt_body))

    fields = [
        ("OBJECTID", "I", 4, 0, 0x00),
        ("PARENTID", "I", 4, 0, 0x00),
        ("OBJECTTYPE", "C", 10, 0, 0x00),
        ("OBJECTNAME", "C", 30, 0, 0x00),
        ("PROPERTY", "M", 4, 0, 0x04),
        ("CODE", "M", 4, 0, 0x00),
        ("RIINFO", "C", 6, 0, 0x00),
    ]

    def _row(
        obj_id: int,
        parent_id: int,
        obj_type: str,
        obj_name: str,
        prop_blk: int = 0,
        code_blk: int = 0,
        ri: str = "",
        deleted: bool = False,
    ) -> bytes:
        flag = b"*" if deleted else b" "
        return (
            flag
            + struct.pack("<ii", obj_id, parent_id)
            + obj_type.encode("ascii").ljust(10, b" ")
            + obj_name.encode("ascii").ljust(30, b" ")
            + struct.pack("<II", prop_blk, code_blk)
            + ri.encode("ascii").ljust(6, b" ")
        )

    rows = [
        _row(1, 1, "Database", "Database"),
        _row(
            2,
            1,
            "Database",
            "StoredProceduresSource",
            code_blk=block_nums[6] if include_sp else 0,
        ),
        _row(10, 1, "Table", "clientes", prop_blk=block_nums[0]),
        _row(11, 10, "Field", "cliente_id"),
        _row(12, 10, "Index", "cliente_id", prop_blk=block_nums[1]),
        _row(20, 1, "Table", "pedidos", prop_blk=block_nums[2]),
        _row(21, 20, "Index", "pedido_id", prop_blk=block_nums[3]),
        _row(22, 20, "Relation", "Rel 1", prop_blk=block_nums[4], ri="CRR"),
        _row(30, 1, "View", "resumen_pedidos", prop_blk=block_nums[5]),
        _row(99, 1, "Table", "borrada", deleted=True),
    ]

    header_len = 32 + 32 * len(fields) + 1 + 263
    rec_len = 1 + sum(f[2] for f in fields)
    header = bytearray(32)
    header[0] = 0x30
    header[1], header[2], header[3] = 126, 12, 19
    struct.pack_into("<I", header, 4, len(rows))
    struct.pack_into("<H", header, 8, header_len)
    struct.pack_into("<H", header, 10, rec_len)
    header[28] = 0x06  # memo + dbc
    header[29] = 0x03  # cp1252

    descs = bytearray()
    offset = 1
    for name, ftype, length, decimals, flags in fields:
        desc = bytearray(32)
        nb = name.encode("ascii")
        desc[0 : len(nb)] = nb
        desc[11] = ord(ftype)
        struct.pack_into("<I", desc, 12, offset)
        desc[16] = length
        desc[17] = decimals
        desc[18] = flags
        descs.extend(desc)
        offset += length

    dbc_bytes = (
        bytes(header)
        + bytes(descs)
        + b"\x0d"
        + (b"\x00" * 263)
        + b"".join(rows)
        + b"\x1a"
    )
    dbc_path = target_dir / "demo.dbc"
    dbc_path.write_bytes(dbc_bytes)
    return dbc_path


def test_parse_dbc_properties_tolerates_truncation() -> None:
    """El parser TLV extrae entradas válidas y detiene sin crash ante truncamiento."""
    blob = _tlv(PROP_TABLE_PATH, b"clientes.dbf\x00") + b"\x99\x00"
    props = parse_dbc_properties(blob)
    assert props[PROP_TABLE_PATH] == b"clientes.dbf\x00"


def test_read_synthetic_dbc_extracts_all_metadata(tmp_path: Path) -> None:
    """Extrae tablas, índices, relaciones, vistas y stored procedures ignorando borrados."""
    dbc_path = _build_synthetic_dbc(tmp_path, include_sp=True)
    meta = read_dbc(dbc_path)

    assert meta.name == "demo"
    assert [t.name for t in meta.tables] == ["clientes", "pedidos"]
    assert meta.tables[0].dbf_path == "clientes.dbf"
    assert meta.tables[0].fields == ("cliente_id",)

    assert len(meta.indexes) == 2
    assert meta.indexes[0].table_name == "clientes"
    assert meta.indexes[0].index_type == "primary"

    assert len(meta.relations) == 1
    rel = meta.relations[0]
    assert rel.parent_table == "clientes"
    assert rel.child_table == "pedidos"
    assert rel.parent_tag == "cliente_id"
    assert rel.child_tag == "cliente_id"
    assert rel.ri_info == "CRR"

    assert len(meta.views) == 1
    assert meta.views[0].name == "resumen_pedidos"
    assert meta.views[0].source_tables == ("clientes", "pedidos")

    assert [(sp.name, sp.loc) for sp in meta.stored_procedures] == [
        ("AuditLog", 3),
        ("NextId", 4),
    ]


def test_read_dbc_without_stored_procedures_ec_a_17(tmp_path: Path) -> None:
    """EC-A-17: un .DBC sin stored procedures retorna lista vacía sin error."""
    dbc_path = _build_synthetic_dbc(tmp_path, include_sp=False)
    meta = read_dbc(dbc_path)
    assert meta.stored_procedures == []
    assert meta.warnings == []
