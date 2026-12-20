"""Lector de contenedores de base de datos Visual FoxPro (.DBC + .DCT)."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from vfp_migrator.analyzer.dbf import DbfReader

# Identificadores de propiedades binarias (TLV) en el campo PROPERTY de un .DBC VFP.
PROP_TABLE_PATH = 0x01
PROP_COMMENT = 0x07
PROP_RELATION_CHILD_TAG = 0x0D
PROP_INDEX_TYPE = 0x11
PROP_RELATION_PARENT_TABLE = 0x12
PROP_RELATION_PARENT_TAG = 0x13
PROP_VIEW_SQL = 0x2A

INDEX_TYPE_MAP: dict[int, str] = {
    0x00: "regular",
    0x01: "primary",
    0x02: "candidate",
    0x03: "unique",
}

_SP_DECL_RE = re.compile(
    r"^\s*(?:PROCEDURE|FUNCTION)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
_SP_END_RE = re.compile(r"^\s*(?:ENDPROC|ENDFUNC)\b", re.IGNORECASE)
_SQL_TABLE_RE = re.compile(
    r"\b(?:FROM|JOIN)\s+([A-Za-z0-9_!.]+(?:\s*,\s*[A-Za-z0-9_!.]+)*)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DbcTable:
    """Tabla registrada dentro de un contenedor .DBC."""

    object_id: int
    name: str
    dbf_path: str
    comment: str = ""
    fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class DbcIndex:
    """Índice declarado dentro de un contenedor .DBC."""

    name: str
    table_name: str
    index_type: str
    expression: str


@dataclass(frozen=True)
class DbcRelation:
    """Relación persistente declarada dentro de un contenedor .DBC."""

    name: str
    parent_table: str
    child_table: str
    parent_tag: str
    child_tag: str
    ri_info: str = ""


@dataclass(frozen=True)
class DbcView:
    """Vista declarada dentro de un contenedor .DBC."""

    name: str
    sql: str
    source_tables: tuple[str, ...] = ()


@dataclass(frozen=True)
class DbcStoredProcedure:
    """Referencia a un stored procedure o función en el contenedor .DBC."""

    name: str
    loc: int


@dataclass
class DbcMetadata:
    """Metadatos completos extraídos de un archivo .DBC."""

    name: str
    path: Path
    tables: list[DbcTable] = field(default_factory=list)
    indexes: list[DbcIndex] = field(default_factory=list)
    relations: list[DbcRelation] = field(default_factory=list)
    views: list[DbcView] = field(default_factory=list)
    stored_procedures: list[DbcStoredProcedure] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse_dbc_properties(raw: bytes | str) -> dict[int, bytes]:
    """Parsea el blob binario TLV del campo PROPERTY de un registro .DBC.

    Cada entrada tiene formato:
      - bytes 0..3: longitud total de la entrada (<I)
      - bytes 4..5: versión/reservado (habitualmente 0x01 0x00)
      - byte 6: identificador de propiedad (prop_id)
      - bytes 7..len-1: valor de la propiedad
    """
    if isinstance(raw, str):
        data = raw.encode("latin1", errors="ignore")
    else:
        data = raw

    props: dict[int, bytes] = {}
    pos = 0
    total = len(data)

    while pos + 7 <= total:
        entry_len = struct.unpack_from("<I", data, pos)[0]
        if entry_len < 7 or pos + entry_len > total:
            break
        prop_id = data[pos + 6]
        value = data[pos + 7 : pos + entry_len]
        props[prop_id] = value
        pos += entry_len

    return props


def _decode_cstr(raw: bytes | None, encoding: str) -> str:
    if not raw:
        return ""
    trimmed = raw.split(b"\x00", 1)[0]
    return trimmed.decode(encoding, errors="replace").strip()


def _extract_tables_from_sql(sql: str) -> tuple[str, ...]:
    """Extrae nombres de tablas referenciadas en cláusulas FROM/JOIN de una vista VFP."""
    found: set[str] = set()
    for match in _SQL_TABLE_RE.finditer(sql):
        segment = match.group(1)
        for token in segment.split(","):
            cleaned = token.strip()
            if not cleaned:
                continue
            # Quitar prefijo de contenedor "tastrade!Orders" -> "orders"
            if "!" in cleaned:
                cleaned = cleaned.split("!", 1)[1]
            # Quitar posible alias o punto final
            table_name = cleaned.split()[0].strip().lower()
            if table_name and table_name not in {"select", "where", "inner", "left", "right"}:
                found.add(table_name)
    return tuple(sorted(found))


def _parse_stored_procedures(code_raw: bytes | str, encoding: str) -> list[DbcStoredProcedure]:
    """Extrae nombres y conteo de LOC de procedimientos/funciones en StoredProceduresSource."""
    if not code_raw:
        return []
    text = code_raw.decode(encoding, errors="replace") if isinstance(code_raw, bytes) else code_raw
    lines = text.splitlines()

    procs: list[DbcStoredProcedure] = []
    current_name: str | None = None
    current_loc = 0

    for line in lines:
        stripped = line.strip()
        decl_match = _SP_DECL_RE.match(line)
        if decl_match:
            if current_name is not None:
                procs.append(DbcStoredProcedure(name=current_name, loc=current_loc))
            current_name = decl_match.group(1)
            current_loc = 1
            continue

        if current_name is not None:
            if stripped and not stripped.startswith("*") and not stripped.startswith("&&"):
                current_loc += 1
            if _SP_END_RE.match(line):
                procs.append(DbcStoredProcedure(name=current_name, loc=current_loc))
                current_name = None
                current_loc = 0

    if current_name is not None:
        procs.append(DbcStoredProcedure(name=current_name, loc=current_loc))

    return procs


def read_dbc(
    path: Path,
    *,
    default_encoding: str = "cp850",
    override_encoding: str | None = None,
) -> DbcMetadata:
    """Lee un contenedor .DBC (+ .DCT) en modo solo lectura y retorna sus metadatos."""
    reader = DbfReader(
        path,
        default_encoding=default_encoding,
        override_encoding=override_encoding,
    )
    encoding = reader.header.codepage.encoding
    records, stats = reader.read_all()

    metadata = DbcMetadata(
        name=path.stem.lower(),
        path=path,
        warnings=list(stats.warnings),
    )

    # Indexar nombres de tablas por OBJECTID para resolver PARENTID de campos, índices y relaciones.
    table_names_by_id: dict[int, str] = {}
    table_fields: dict[int, list[str]] = {}
    table_rows: list[tuple[int, str, dict[int, bytes]]] = []
    index_rows: list[tuple[int, str, dict[int, bytes]]] = []
    relation_rows: list[tuple[int, str, str, dict[int, bytes]]] = []
    view_rows: list[tuple[str, dict[int, bytes]]] = []

    for rec in records:
        if rec.deleted:
            continue

        vals = {k.upper(): v for k, v in rec.values.items()}
        obj_id = int(vals.get("OBJECTID") or 0)
        parent_id = int(vals.get("PARENTID") or 0)
        obj_type = str(vals.get("OBJECTTYPE") or "").strip()
        obj_name = str(vals.get("OBJECTNAME") or "").strip()
        ri_info = str(vals.get("RIINFO") or "").strip()
        props = parse_dbc_properties(vals.get("PROPERTY") or b"")

        if obj_type == "Table":
            normalized_name = obj_name.lower()
            table_names_by_id[obj_id] = normalized_name
            table_rows.append((obj_id, normalized_name, props))
        elif obj_type == "Field":
            table_fields.setdefault(parent_id, []).append(obj_name.lower())
        elif obj_type == "Index":
            index_rows.append((parent_id, obj_name.lower(), props))
        elif obj_type == "Relation":
            relation_rows.append((parent_id, obj_name, ri_info, props))
        elif obj_type == "View":
            view_rows.append((obj_name.lower(), props))
        elif obj_type == "Database" and obj_name.lower() == "storedproceduressource":
            code_raw = vals.get("CODE") or b""
            metadata.stored_procedures.extend(_parse_stored_procedures(code_raw, encoding))

    for obj_id, name, props in sorted(table_rows, key=lambda item: item[1]):
        dbf_path = _decode_cstr(props.get(PROP_TABLE_PATH), encoding) or f"{name}.dbf"
        comment = _decode_cstr(props.get(PROP_COMMENT), encoding)
        metadata.tables.append(
            DbcTable(
                object_id=obj_id,
                name=name,
                dbf_path=dbf_path,
                comment=comment,
                fields=tuple(table_fields.get(obj_id, [])),
            )
        )

    for parent_id, idx_name, props in sorted(
        index_rows,
        key=lambda item: (table_names_by_id.get(item[0], ""), item[1]),
    ):
        table_name = table_names_by_id.get(parent_id, "desconocido")
        raw_type = props.get(PROP_INDEX_TYPE)
        if raw_type and len(raw_type) >= 1:
            index_type = INDEX_TYPE_MAP.get(raw_type[0], "desconocido")
        else:
            index_type = "desconocido"
        metadata.indexes.append(
            DbcIndex(
                name=idx_name,
                table_name=table_name,
                index_type=index_type,
                expression=idx_name,
            )
        )

    for parent_id, rel_name, ri_info, props in sorted(
        relation_rows,
        key=lambda item: (table_names_by_id.get(item[0], ""), item[1].lower()),
    ):
        child_table = table_names_by_id.get(parent_id, "desconocido")
        parent_table = (
            _decode_cstr(props.get(PROP_RELATION_PARENT_TABLE), encoding).lower()
            or "desconocido"
        )
        parent_tag = _decode_cstr(props.get(PROP_RELATION_PARENT_TAG), encoding).lower()
        child_tag = _decode_cstr(props.get(PROP_RELATION_CHILD_TAG), encoding).lower()
        metadata.relations.append(
            DbcRelation(
                name=rel_name or f"{parent_table}_{child_table}",
                parent_table=parent_table,
                child_table=child_table,
                parent_tag=parent_tag,
                child_tag=child_tag,
                ri_info=ri_info,
            )
        )

    for view_name, props in sorted(view_rows, key=lambda item: item[0]):
        sql = _decode_cstr(props.get(PROP_VIEW_SQL), encoding)
        metadata.views.append(
            DbcView(
                name=view_name,
                sql=sql,
                source_tables=_extract_tables_from_sql(sql),
            )
        )

    metadata.stored_procedures.sort(key=lambda sp: sp.name.lower())
    return metadata
