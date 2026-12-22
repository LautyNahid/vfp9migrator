"""Orquestador unificado del analizador VFP (datos .DBF/.DBC y código .PJX/.PRG)."""

from __future__ import annotations

import datetime
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from typing import Literal

from vfp_migrator import __version__
from vfp_migrator.analyzer.dbc import DbcMetadata, read_dbc
from vfp_migrator.analyzer.dbf import BINARY_FIELD_TYPES, DbfFormatError, DbfReader
from vfp_migrator.analyzer.graph import DependencyGraph, build_dependency_graph
from vfp_migrator.analyzer.pjx import PjxMetadata, read_pjx
from vfp_migrator.analyzer.prg import PrgParseResult, PrgRiskHit, parse_prg
from vfp_migrator.common.models import (
    ArchivoNoSoportado,
    ArchivoProyecto,
    Arista,
    CampoTabla,
    ClaseLogica,
    Cobertura,
    CodepageOverride,
    CodepageResumen,
    Datos,
    Dependencias,
    Estimacion,
    Funcion,
    Hallazgo,
    Herramienta,
    IncludeRef,
    Indice,
    InformeAnalisis,
    Llamada,
    Logica,
    MemoBinario,
    MotivoNoSoportado,
    NoSoportado,
    Prg,
    Procedimiento,
    Proyecto,
    Relacion,
    Riesgos,
    StoredProcedure,
    Tabla,
    TotalEstimacion,
    Transformaciones,
    Vista,
    stable_id,
)

# Extensiones conocidas para clasificación de inventario (FR-A-01).
KNOWN_EXTENSIONS: dict[str, str] = {
    ".dbf": "dbf",
    ".fpt": "fpt",
    ".dbc": "dbc",
    ".dct": "dct",
    ".dcx": "dcx",
    ".cdx": "cdx",
    ".pjx": "pjx",
    ".pjt": "pjt",
    ".prg": "prg",
    ".scx": "scx",
    ".sct": "sct",
    ".vcx": "vcx",
    ".vct": "vct",
    ".frx": "frx",
    ".frt": "frt",
    ".mnx": "mnx",
    ".mnt": "mnt",
    ".lbx": "lbx",
    ".lbt": "lbt",
    ".h": "include",
    ".app": "binario_vfp",
    ".exe": "binario_vfp",
    ".fll": "binario_vfp",
    ".ocx": "binario_vfp",
}

DATA_SUPPORTED_TYPES = frozenset({"dbf", "fpt", "dbc", "dct"})
CODE_SUPPORTED_TYPES = frozenset({"pjx", "pjt", "prg", "include"})
UI_REPORT_TYPES = frozenset({"scx", "sct", "vcx", "vct", "frx", "frt", "mnx", "mnt", "lbx", "lbt"})
BINARY_NON_MIGRABLE_TYPES = frozenset({"binario_vfp"})

# Palabras reservadas SQL relevantes para PostgreSQL (EC-A-19).
SQL_RESERVED_WORDS = frozenset(
    {
        "all",
        "and",
        "as",
        "between",
        "case",
        "check",
        "column",
        "constraint",
        "create",
        "default",
        "distinct",
        "do",
        "else",
        "end",
        "foreign",
        "from",
        "grant",
        "group",
        "having",
        "in",
        "index",
        "inner",
        "into",
        "is",
        "join",
        "left",
        "like",
        "limit",
        "not",
        "null",
        "offset",
        "on",
        "or",
        "order",
        "outer",
        "primary",
        "references",
        "right",
        "select",
        "table",
        "then",
        "to",
        "union",
        "unique",
        "user",
        "using",
        "when",
        "where",
        "window",
    }
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _classify_extension(path: Path) -> str:
    return KNOWN_EXTENSIONS.get(path.suffix.lower(), "otro")


def _discover_files(root: Path) -> list[Path]:
    """Descubre archivos en modo solo lectura con orden determinista case-insensitive."""
    if not root.exists():
        raise FileNotFoundError(
            f"La ruta de entrada '{root}' no existe. Verifique el directorio del proyecto VFP."
        )
    if root.is_file():
        return [root]

    files = [p for p in root.rglob("*") if p.is_file()]
    files.sort(key=lambda p: p.relative_to(root).as_posix().lower())
    return files


def _pick_pk_candidate(table_indexes: list[Indice]) -> str | None:
    """Selecciona la PK candidata priorizando índice primary y luego candidate."""
    for target_type in ("primary", "candidate"):
        matches = [idx.nombre for idx in table_indexes if idx.tipo == target_type]
        if matches:
            return sorted(matches)[0]
    return None


def _unsupported_reason(
    file_type: str,
    *,
    include_data: bool,
    include_code: bool,
) -> str:
    if file_type in BINARY_NON_MIGRABLE_TYPES:
        return "no_migrable_binario_sin_fuentes"
    if include_data and not include_code:
        return "fuera_de_modo_data_only"
    if include_code and not include_data:
        return "fuera_de_modo_code_only"
    if file_type in UI_REPORT_TYPES:
        return "pendiente_sprint_4_ui_reportes"
    return "extension_no_soportada"


def _resolve_relative_ref(
    raw_ref: str,
    *,
    origin_rel: str,
    discovered_lower: dict[str, str],
    extra_dirs: list[str] | None = None,
) -> str | None:
    """Resuelve una ruta relativa de .PJX o #INCLUDE contra el índice de archivos en disco."""
    norm = raw_ref.replace("\\", "/").strip()
    while norm.startswith("./"):
        norm = norm[2:]
    if not norm:
        return None

    candidates: list[str] = []
    origin_parent = Path(origin_rel).parent.as_posix()
    if origin_parent and origin_parent != ".":
        candidates.append((Path(origin_parent) / norm).as_posix())
    candidates.append(norm)
    for extra in extra_dirs or []:
        if extra:
            candidates.append((Path(extra) / norm).as_posix())

    for cand in candidates:
        # Normalizar segmentos '..' de forma segura sin salir del proyecto
        parts: list[str] = []
        for part in cand.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(part)
        collapsed = "/".join(parts).lower()
        if collapsed in discovered_lower:
            return discovered_lower[collapsed]

    # Fallback: buscar coincidencia única por basename
    target_name = Path(norm).name.lower()
    basename_matches = [
        rel for rel_lower, rel in discovered_lower.items() if Path(rel_lower).name == target_name
    ]
    if len(basename_matches) == 1:
        return basename_matches[0]
    return None


def _consolidate_prg_risks(
    rel_path: str,
    risk_hits: list[PrgRiskHit],
) -> list[Hallazgo]:
    """Agrupa ocurrencias de riesgo de un mismo PRG por categoría con evidencia de líneas."""
    grouped: dict[str, list[PrgRiskHit]] = defaultdict(list)
    for hit in risk_hits:
        grouped[hit.category].append(hit)

    result: list[Hallazgo] = []
    for category, hits in sorted(grouped.items()):
        first = hits[0]
        lines = sorted({h.line for h in hits})
        lines_preview = ", ".join(str(ln) for ln in lines[:10])
        if len(lines) > 10:
            lines_preview += f" (+{len(lines) - 10} más)"
        examples = sorted({h.detail for h in hits})[:3]
        sev: Literal["alta", "media", "baja"] = (
            first.severity if first.severity in ("alta", "media", "baja") else "media"  # type: ignore[assignment]
        )
        result.append(
            Hallazgo(
                id=stable_id("risk", rel_path, category),
                severidad=sev,
                categoria=category,
                archivo=rel_path,
                descripcion=(
                    f"Detectado {', '.join(examples)} en {len(hits)} ocurrencia(s) "
                    f"(líneas: {lines_preview})."
                ),
                recomendacion=first.recommendation,
            )
        )
    return result


def analyze_project(
    source_path: Path,
    *,
    include_data: bool = True,
    include_code: bool = True,
    default_encoding: str = "cp850",
    override_encoding: str | None = None,
    run_id: str | None = None,
    generated_at: str | None = None,
    git_commit: str = "unknown",
) -> tuple[InformeAnalisis, DependencyGraph]:
    """Analiza un proyecto VFP en solo lectura (datos, código o ambos) y construye el grafo."""
    if not include_data and not include_code:
        raise ValueError("Debe habilitar al menos un modo de análisis (datos o código).")

    resolved_root = source_path.resolve()
    files = _discover_files(resolved_root)
    if not files:
        raise ValueError(
            f"El directorio '{resolved_root}' está vacío; no se encontraron archivos para analizar."
        )

    base_dir = resolved_root.parent if resolved_root.is_file() else resolved_root
    project_name = resolved_root.stem if resolved_root.is_file() else resolved_root.name

    now_utc = datetime.datetime.now(datetime.UTC)
    effective_run_id = run_id or f"run-{now_utc.strftime('%Y%m%dT%H%M%SZ')}"
    effective_generated_at = generated_at or now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    supported_types: set[str] = set()
    if include_data:
        supported_types.update(DATA_SUPPORTED_TYPES)
    if include_code:
        supported_types.update(CODE_SUPPORTED_TYPES)

    conteos_por_tipo: Counter[str] = Counter()
    archivos_proyecto: list[ArchivoProyecto] = []
    no_soportados: list[ArchivoNoSoportado] = []
    motivos_no_soportado: Counter[str] = Counter()
    hallazgos: list[Hallazgo] = []
    aristas: list[Arista] = []

    dbc_metadatas: list[tuple[str, DbcMetadata]] = []
    dbf_files: list[tuple[str, Path]] = []
    pjx_metadatas: list[tuple[str, PjxMetadata]] = []
    prg_files: list[tuple[str, Path]] = []
    file_entries_by_rel: dict[str, ArchivoProyecto] = {}
    discovered_lower: dict[str, str] = {}

    for path in files:
        rel_path = path.relative_to(base_dir).as_posix()
        discovered_lower[rel_path.lower()] = rel_path
        file_type = _classify_extension(path)
        conteos_por_tipo[file_type] += 1
        size_bytes = path.stat().st_size

        try:
            file_hash = _sha256_file(path)
        except OSError as exc:
            entry = ArchivoProyecto(
                id=stable_id("file", rel_path),
                ruta_relativa=rel_path,
                tipo=file_type,
                estado="ilegible",
                tamano_bytes=size_bytes,
                observaciones=f"No se pudo leer el archivo: {exc}",
            )
            archivos_proyecto.append(entry)
            file_entries_by_rel[rel_path] = entry
            motivo = "archivo_ilegible"
            no_soportados.append(
                ArchivoNoSoportado(ruta_relativa=rel_path, tipo=file_type, motivo=motivo)
            )
            motivos_no_soportado[motivo] += 1
            continue

        if file_type in supported_types:
            entry = ArchivoProyecto(
                id=stable_id("file", rel_path),
                ruta_relativa=rel_path,
                tipo=file_type,
                estado="soportado",
                tamano_bytes=size_bytes,
                sha256=file_hash,
            )
            archivos_proyecto.append(entry)
            file_entries_by_rel[rel_path] = entry

            if include_data and file_type == "dbc":
                try:
                    meta = read_dbc(
                        path,
                        default_encoding=default_encoding,
                        override_encoding=override_encoding,
                    )
                    dbc_metadatas.append((rel_path, meta))
                except (DbfFormatError, OSError) as exc:
                    entry.estado = "ilegible"
                    entry.observaciones = str(exc)
                    motivo = "dbc_corrupto"
                    no_soportados.append(
                        ArchivoNoSoportado(ruta_relativa=rel_path, tipo=file_type, motivo=motivo)
                    )
                    motivos_no_soportado[motivo] += 1
            elif include_data and file_type == "dbf":
                dbf_files.append((rel_path, path))
            elif include_code and file_type == "pjx":
                try:
                    pjx_meta = read_pjx(
                        path,
                        default_encoding="cp1252",
                        override_encoding=override_encoding,
                    )
                    pjx_metadatas.append((rel_path, pjx_meta))
                except (DbfFormatError, OSError) as exc:
                    entry.estado = "ilegible"
                    entry.observaciones = str(exc)
                    motivo = "pjx_corrupto"
                    no_soportados.append(
                        ArchivoNoSoportado(ruta_relativa=rel_path, tipo=file_type, motivo=motivo)
                    )
                    motivos_no_soportado[motivo] += 1
            elif include_code and file_type == "prg":
                prg_files.append((rel_path, path))
        else:
            motivo = _unsupported_reason(
                file_type,
                include_data=include_data,
                include_code=include_code,
            )
            entry = ArchivoProyecto(
                id=stable_id("file", rel_path),
                ruta_relativa=rel_path,
                tipo=file_type,
                estado="no_soportado",
                tamano_bytes=size_bytes,
                sha256=file_hash,
                observaciones=motivo,
            )
            archivos_proyecto.append(entry)
            file_entries_by_rel[rel_path] = entry
            no_soportados.append(
                ArchivoNoSoportado(ruta_relativa=rel_path, tipo=file_type, motivo=motivo)
            )
            motivos_no_soportado[motivo] += 1

            if file_type in BINARY_NON_MIGRABLE_TYPES:
                hallazgos.append(
                    Hallazgo(
                        id=stable_id("risk", rel_path, "binario"),
                        severidad="alta",
                        categoria="binario_sin_fuentes",
                        archivo=rel_path,
                        descripcion=f"Archivo binario '{rel_path}' sin código fuente.",
                        recomendacion="Sin fuentes: no migrable",
                    )
                )

    # ---------------- SECCIÓN DATOS ----------------
    all_indices: list[Indice] = []
    all_relaciones: list[Relacion] = []
    all_vistas: list[Vista] = []
    all_sps: list[StoredProcedure] = []
    tablas: list[Tabla] = []
    codepage_counter: Counter[tuple[str, str, bool]] = Counter()
    codepage_overrides: list[CodepageOverride] = []
    memos_binarios: list[MemoBinario] = []

    if include_data:
        dbc_table_by_dbf_name: dict[str, tuple[str, str]] = {}
        indexes_by_table: dict[str, list[Indice]] = {}

        for dbc_rel, meta in dbc_metadatas:
            for dbc_tbl in meta.tables:
                dbf_basename = Path(dbc_tbl.dbf_path.replace("\\", "/")).name.lower()
                dbc_table_by_dbf_name[dbf_basename] = (meta.name, dbc_tbl.name)

            for idx in meta.indexes:
                idx_type: Literal["primary", "candidate", "unique", "regular", "desconocido"] = (
                    idx.index_type
                    if idx.index_type in {"primary", "candidate", "unique", "regular"}
                    else "desconocido"
                )
                model_idx = Indice(
                    id=stable_id("idx", dbc_rel, idx.table_name, idx.name),
                    nombre=idx.name,
                    tabla=idx.table_name,
                    archivo=dbc_rel,
                    expresion=idx.expression,
                    tipo=idx_type,
                )
                all_indices.append(model_idx)
                indexes_by_table.setdefault(idx.table_name.lower(), []).append(model_idx)

            for rel in meta.relations:
                all_relaciones.append(
                    Relacion(
                        id=stable_id(
                            "rel",
                            dbc_rel,
                            rel.parent_table,
                            rel.child_table,
                            rel.name,
                        ),
                        dbc=meta.name,
                        tabla_padre=rel.parent_table,
                        tabla_hija=rel.child_table,
                        expresion_padre=rel.parent_tag or "desconocido",
                        expresion_hija=rel.child_tag or "desconocido",
                        indice_padre=rel.parent_tag or None,
                        indice_hija=rel.child_tag or None,
                        integridad_referencial=rel.ri_info or None,
                    )
                )
                aristas.append(
                    Arista(
                        origen=rel.child_table,
                        destino=rel.parent_table,
                        tipo="relacion_dbc",
                    )
                )

            for view in meta.views:
                all_vistas.append(
                    Vista(
                        id=stable_id("view", dbc_rel, view.name),
                        nombre=view.name,
                        dbc=meta.name,
                        tablas_origen=list(view.source_tables),
                        sql=view.sql,
                    )
                )
                for src_tbl in view.source_tables:
                    aristas.append(
                        Arista(
                            origen=f"vista:{view.name}",
                            destino=src_tbl,
                            tipo="vista_tabla",
                        )
                    )

            for sp in meta.stored_procedures:
                all_sps.append(
                    StoredProcedure(
                        id=stable_id("sp", dbc_rel, sp.name),
                        nombre=sp.name,
                        dbc=meta.name,
                        loc=sp.loc,
                    )
                )

        for rel_path, dbf_path in dbf_files:
            try:
                reader = DbfReader(
                    dbf_path,
                    default_encoding=default_encoding,
                    override_encoding=override_encoding,
                )
                _, stats = reader.read_all()
            except (DbfFormatError, OSError) as exc:
                entry = file_entries_by_rel[rel_path]
                entry.estado = "ilegible"
                entry.observaciones = str(exc)
                motivo = "dbf_corrupto"
                no_soportados.append(
                    ArchivoNoSoportado(ruta_relativa=rel_path, tipo="dbf", motivo=motivo)
                )
                motivos_no_soportado[motivo] += 1
                continue

            hdr = reader.header
            dbf_basename = dbf_path.name.lower()
            dbc_info = dbc_table_by_dbf_name.get(dbf_basename)
            if dbc_info is not None:
                dbc_name, logical_name = dbc_info
            else:
                dbc_name = Path(hdr.backlink_dbc).stem.lower() if hdr.backlink_dbc else None
                logical_name = dbf_path.stem.lower()

            table_indexes = indexes_by_table.get(logical_name, []) or indexes_by_table.get(
                dbf_path.stem.lower(), []
            )
            pk_candidate = _pick_pk_candidate(table_indexes)

            campos = [
                CampoTabla(
                    nombre=f.name,
                    tipo=f.field_type,
                    longitud=f.length,
                    decimales=f.decimals,
                    nullable=f.is_nullable,
                    sistema=f.is_system,
                )
                for f in hdr.fields
            ]

            tablas.append(
                Tabla(
                    id=stable_id("tbl", rel_path, logical_name),
                    nombre=logical_name,
                    ruta_relativa=rel_path,
                    dbc=dbc_name,
                    registros_total=stats.records_total,
                    registros_legibles=stats.records_readable,
                    registros_activos=stats.records_active,
                    registros_borrados=stats.records_deleted,
                    codepage_byte=hdr.codepage.byte_hex,
                    codepage_nombre=hdr.codepage.encoding,
                    tiene_memo=hdr.has_memo_flag,
                    tiene_null_flags=hdr.has_null_flags,
                    pk_candidata=pk_candidate,
                    campos=campos,
                    advertencias=list(stats.warnings),
                )
            )

            codepage_counter[
                (hdr.codepage.byte_hex, hdr.codepage.encoding, hdr.codepage.assumed)
            ] += 1

            if hdr.codepage.assumed or hdr.codepage.override or stats.encoding_replacements > 0:
                codepage_overrides.append(
                    CodepageOverride(
                        archivo=rel_path,
                        codepage_declarado=hdr.codepage.byte_hex,
                        codepage_aplicado=hdr.codepage.encoding,
                        registros_afectados=stats.records_total,
                        reemplazos_decodificacion=stats.encoding_replacements,
                    )
                )

            if hdr.codepage.assumed:
                hallazgos.append(
                    Hallazgo(
                        id=stable_id("risk", rel_path, "codepage"),
                        severidad="media",
                        categoria="codepage_no_declarado",
                        archivo=rel_path,
                        descripcion=(
                            f"La tabla '{logical_name}' declara codepage {hdr.codepage.byte_hex}; "
                            f"se asumió {hdr.codepage.encoding}."
                        ),
                        recomendacion="Encoding asumido: validar con el cliente",
                    )
                )

            if dbc_name is None:
                hallazgos.append(
                    Hallazgo(
                        id=stable_id("risk", rel_path, "tabla_libre"),
                        severidad="baja",
                        categoria="tabla_libre_sin_dbc",
                        archivo=rel_path,
                        descripcion=f"La tabla '{logical_name}' es libre (no pertenece a un .DBC).",
                        recomendacion="Sin integridad declarada: revisar relaciones por código",
                    )
                )

            if len(hdr.fields) > 255 or len(logical_name) > 63:
                hallazgos.append(
                    Hallazgo(
                        id=stable_id("risk", rel_path, "limites_pg"),
                        severidad="media",
                        categoria="limites_postgresql",
                        archivo=rel_path,
                        descripcion=(
                            f"La tabla '{logical_name}' supera límites recomendados "
                            f"({len(hdr.fields)} campos, longitud de nombre {len(logical_name)})."
                        ),
                        recomendacion=(
                            "Revisar truncamiento de identificadores o división de columnas"
                        ),
                    )
                )

            if logical_name.lower() in SQL_RESERVED_WORDS:
                hallazgos.append(
                    Hallazgo(
                        id=stable_id("risk", rel_path, "sql_reservada"),
                        severidad="media",
                        categoria="nombre_reservado_sql",
                        archivo=rel_path,
                        descripcion=(
                            f"El nombre de tabla '{logical_name}' es palabra reservada en SQL."
                        ),
                        recomendacion=(
                            "Definir override de renombre en mapping YAML antes de migrar"
                        ),
                    )
                )

            binary_fields = [f for f in hdr.fields if f.field_type in BINARY_FIELD_TYPES]
            for bf in binary_fields:
                affected = stats.binary_memos_by_field.get(bf.name, 0)
                memos_binarios.append(
                    MemoBinario(
                        tabla=logical_name,
                        campo=bf.name,
                        registros_afectados=affected,
                        motivo=f"Campo binario VFP tipo '{bf.field_type}'",
                    )
                )
                hallazgos.append(
                    Hallazgo(
                        id=stable_id("risk", rel_path, "binario_campo", bf.name),
                        severidad="media",
                        categoria="campo_binario",
                        archivo=rel_path,
                        descripcion=(
                            f"Campo '{bf.name}' de tipo '{bf.field_type}' "
                            f"en tabla '{logical_name}'."
                        ),
                        recomendacion="Contenido binario: se preserva en cuarentena",
                    )
                )

            for field_name, affected in sorted(stats.binary_memos_by_field.items()):
                if any(bf.name == field_name for bf in binary_fields):
                    continue
                memos_binarios.append(
                    MemoBinario(
                        tabla=logical_name,
                        campo=field_name,
                        registros_afectados=affected,
                        motivo="Bloques binarios detectados en campo memo FPT",
                    )
                )

    # ---------------- SECCIÓN CÓDIGO (.PJX / .PRG) ----------------
    prgs: list[Prg] = []
    procedimientos: list[Procedimiento] = []
    funciones: list[Funcion] = []
    clases: list[ClaseLogica] = []
    includes: list[IncludeRef] = []
    llamadas: list[Llamada] = []
    loc_total = 0
    cyclomatic_by_prg_rel: dict[str, int] = {}

    if include_code:
        # 1. Cruce de archivos .PJX contra inventario en disco (EC-A-09)
        pjx_home_dirs: list[str] = []
        if pjx_metadatas:
            for entry in archivos_proyecto:
                if entry.incluido_en_pjx is None:
                    entry.incluido_en_pjx = False

        missing_seen: set[str] = set()
        for pjx_rel, pjx_meta in pjx_metadatas:
            if pjx_meta.build_info.home_dir:
                pjx_home_dirs.append(pjx_meta.build_info.home_dir)

            for pjx_entry in pjx_meta.entries:
                resolved_rel = _resolve_relative_ref(
                    pjx_entry.normalized_path,
                    origin_rel=pjx_rel,
                    discovered_lower=discovered_lower,
                    extra_dirs=pjx_home_dirs,
                )
                if resolved_rel is not None:
                    arch_entry = file_entries_by_rel[resolved_rel]
                    arch_entry.incluido_en_pjx = True
                    if pjx_entry.excluded:
                        note = "excluido_en_pjx"
                        arch_entry.observaciones = (
                            f"{arch_entry.observaciones}; {note}"
                            if arch_entry.observaciones
                            else note
                        )
                    target_node = (
                        f"prg:{resolved_rel}"
                        if arch_entry.tipo == "prg"
                        else f"include:{resolved_rel}"
                        if arch_entry.tipo == "include"
                        else resolved_rel
                    )
                    aristas.append(
                        Arista(
                            origen=f"pjx:{pjx_rel}",
                            destino=target_node,
                            tipo="pjx_incluye",
                        )
                    )
                else:
                    missing_rel = pjx_entry.normalized_path
                    if missing_rel.lower() not in missing_seen:
                        missing_seen.add(missing_rel.lower())
                        archivos_proyecto.append(
                            ArchivoProyecto(
                                id=stable_id("file", missing_rel, "faltante"),
                                ruta_relativa=missing_rel,
                                tipo=pjx_entry.file_type,
                                estado="faltante",
                                tamano_bytes=0,
                                incluido_en_pjx=True,
                                observaciones=f"Referenciado en {pjx_rel} pero ausente en disco",
                            )
                        )
                    hallazgos.append(
                        Hallazgo(
                            id=stable_id("risk", pjx_rel, "faltante", missing_rel),
                            severidad="alta",
                            categoria="archivo_faltante_pjx",
                            archivo=pjx_rel,
                            descripcion=(
                                f"El proyecto '{pjx_rel}' referencia el archivo ausente "
                                f"'{missing_rel}'."
                            ),
                            recomendacion=(
                                "Ubicar el archivo faltante o remover la referencia del .PJX"
                            ),
                        )
                    )

        # 2. Parseo de archivos .PRG
        parsed_prgs: list[PrgParseResult] = []
        prg_rel_by_stem: dict[str, list[str]] = defaultdict(list)
        routine_owner_by_name: dict[str, str] = {}

        for rel_path, prg_path in prg_files:
            try:
                parsed = parse_prg(
                    prg_path,
                    rel_path,
                    override_encoding=override_encoding,
                )
            except OSError as exc:
                entry = file_entries_by_rel[rel_path]
                entry.estado = "ilegible"
                entry.observaciones = str(exc)
                motivo = "prg_ilegible"
                no_soportados.append(
                    ArchivoNoSoportado(ruta_relativa=rel_path, tipo="prg", motivo=motivo)
                )
                motivos_no_soportado[motivo] += 1
                continue

            parsed_prgs.append(parsed)
            prg_rel_by_stem[parsed.name].append(rel_path)
            cyclomatic_by_prg_rel[rel_path] = parsed.cyclomatic_complexity

            for proc in parsed.procedures:
                routine_owner_by_name.setdefault(proc.name.lower(), rel_path)
            for func in parsed.functions:
                routine_owner_by_name.setdefault(func.name.lower(), rel_path)

            if parsed.encoding_replacements > 0 or override_encoding is not None:
                codepage_overrides.append(
                    CodepageOverride(
                        archivo=rel_path,
                        codepage_declarado="texto_prg",
                        codepage_aplicado=parsed.encoding_used,
                        registros_afectados=parsed.loc,
                        reemplazos_decodificacion=parsed.encoding_replacements,
                    )
                )

        # Advertencia por nombres lógicos duplicados (EC-A-16)
        for stem, rels in sorted(prg_rel_by_stem.items()):
            if len(rels) > 1:
                for dup_rel in rels:
                    hallazgos.append(
                        Hallazgo(
                            id=stable_id("risk", dup_rel, "nombre_duplicado"),
                            severidad="baja",
                            categoria="nombre_logico_duplicado",
                            archivo=dup_rel,
                            descripcion=(
                                f"Existen {len(rels)} archivos .PRG con nombre lógico '{stem}': "
                                f"{', '.join(rels)}."
                            ),
                            recomendacion="Desambiguar por ruta relativa al migrar llamadas",
                        )
                    )

        # 3. Emitir modelos de Logica, dependencias y hallazgos por PRG
        known_tables_lower = {t.nombre.lower(): t.nombre for t in tablas}

        for parsed in parsed_prgs:
            rel_path = parsed.rel_path
            prg_node = f"prg:{rel_path}"
            loc_total += parsed.loc

            prgs.append(
                Prg(
                    id=stable_id("prg", rel_path),
                    nombre=parsed.name,
                    ruta_relativa=rel_path,
                    loc=parsed.loc,
                    procedimientos_count=len(parsed.procedures),
                    funciones_count=len(parsed.functions),
                    clases_count=len(parsed.classes),
                )
            )

            for proc in parsed.procedures:
                procedimientos.append(
                    Procedimiento(
                        id=stable_id("proc", rel_path, proc.name, str(proc.start_line)),
                        nombre=proc.name,
                        archivo=rel_path,
                        linea_inicio=proc.start_line,
                        loc=proc.loc,
                    )
                )

            for func in parsed.functions:
                funciones.append(
                    Funcion(
                        id=stable_id("func", rel_path, func.name, str(func.start_line)),
                        nombre=func.name,
                        archivo=rel_path,
                        linea_inicio=func.start_line,
                        loc=func.loc,
                    )
                )

            for cls in parsed.classes:
                clases.append(
                    ClaseLogica(
                        id=stable_id("cls", rel_path, cls.name, str(cls.start_line)),
                        nombre=cls.name,
                        clase_padre=cls.parent_class,
                        archivo=rel_path,
                        metodos_count=cls.methods_count,
                        loc=cls.loc,
                    )
                )
                if cls.classlib:
                    aristas.append(
                        Arista(
                            origen=prg_node,
                            destino=f"clase:{cls.classlib}",
                            tipo="hereda_clase",
                        )
                    )

            for inc in parsed.includes:
                resolved_inc = _resolve_relative_ref(
                    inc.include_path,
                    origin_rel=rel_path,
                    discovered_lower=discovered_lower,
                    extra_dirs=pjx_home_dirs,
                )
                is_resolved = resolved_inc is not None
                includes.append(
                    IncludeRef(
                        archivo_origen=rel_path,
                        ruta_include=inc.include_path,
                        resuelto=is_resolved,
                    )
                )
                target_inc = (
                    f"include:{resolved_inc}"
                    if resolved_inc
                    else f"include:{inc.include_path}"
                )
                aristas.append(Arista(origen=prg_node, destino=target_inc, tipo="prg_incluye"))
                if not is_resolved:
                    hallazgos.append(
                        Hallazgo(
                            id=stable_id("risk", rel_path, "include_no_resuelto", inc.include_path),
                            severidad="baja",
                            categoria="include_no_resuelto",
                            archivo=rel_path,
                            descripcion=(
                                f"Directiva #INCLUDE '{inc.include_path}' (línea {inc.line}) "
                                "no encontrada en el proyecto."
                            ),
                            recomendacion=(
                                "Verificar ruta de archivos .H o incluir cabecera faltante"
                            ),
                        )
                    )

            for call in parsed.calls:
                llamadas.append(
                    Llamada(
                        origen=call.origin,
                        destino=call.target,
                        archivo=rel_path,
                        linea=call.line,
                        tipo=call.call_type,
                    )
                )
                target_lower = Path(call.target.split("#", 1)[0]).stem.lower()
                if call.call_type in {"do_prg", "do_proc", "set_procedure"}:
                    if target_lower in prg_rel_by_stem:
                        for dst_rel in prg_rel_by_stem[target_lower]:
                            if dst_rel != rel_path:
                                aristas.append(
                                    Arista(
                                        origen=prg_node,
                                        destino=f"prg:{dst_rel}",
                                        tipo="prg_llama_prg",
                                    )
                                )
                    elif target_lower in routine_owner_by_name:
                        dst_rel = routine_owner_by_name[target_lower]
                        if dst_rel != rel_path:
                            aristas.append(
                                Arista(
                                    origen=prg_node,
                                    destino=f"prg:{dst_rel}",
                                    tipo="prg_llama_prg",
                                )
                            )
                elif call.call_type == "funcion":
                    dst_rel = routine_owner_by_name.get(call.target.lower())
                    if dst_rel is not None and dst_rel != rel_path:
                        aristas.append(
                            Arista(
                                origen=prg_node,
                                destino=f"prg:{dst_rel}",
                                tipo="prg_invoca_funcion",
                            )
                        )
                elif call.call_type == "do_form":
                    aristas.append(
                        Arista(
                            origen=prg_node,
                            destino=f"form:{call.target}",
                            tipo="prg_abre_form",
                        )
                    )
                elif call.call_type == "report_form":
                    aristas.append(
                        Arista(
                            origen=prg_node,
                            destino=f"report:{call.target}",
                            tipo="prg_ejecuta_reporte",
                        )
                    )
                elif call.call_type == "usa_tabla":
                    tbl_key = Path(call.target).stem.lower()
                    tbl_dst = known_tables_lower.get(tbl_key, tbl_key)
                    aristas.append(
                        Arista(
                            origen=prg_node,
                            destino=tbl_dst,
                            tipo="prg_usa_tabla",
                        )
                    )
                elif call.call_type in {"set_classlib", "createobject", "newobject"}:
                    aristas.append(
                        Arista(
                            origen=prg_node,
                            destino=f"clase:{call.target}",
                            tipo="prg_usa_clase",
                        )
                    )

            hallazgos.extend(_consolidate_prg_risks(rel_path, parsed.risks))

    codepages_resumen = [
        CodepageResumen(
            codepage_byte=cp_byte,
            codepage_nombre=cp_name,
            cantidad_tablas=count,
            asumido=assumed,
        )
        for (cp_byte, cp_name, assumed), count in sorted(codepage_counter.items())
    ]

    # Cobertura total de archivos descubiertos (incluye faltantes declarados en .PJX).
    archivos_proyecto.sort(key=lambda a: (a.ruta_relativa.lower(), a.estado))
    total_files = len(archivos_proyecto)
    soportados = sum(1 for a in archivos_proyecto if a.estado == "soportado")
    no_soportados_count = sum(1 for a in archivos_proyecto if a.estado == "no_soportado")
    ilegibles = sum(1 for a in archivos_proyecto if a.estado == "ilegible")
    porcentaje = round((soportados / total_files) * 100.0, 2) if total_files > 0 else 0.0

    # Orden determinista y deduplicación de aristas
    unique_aristas_map = {(a.tipo, a.origen, a.destino): a for a in aristas}
    aristas_sorted = [unique_aristas_map[k] for k in sorted(unique_aristas_map)]
    hallazgos.sort(key=lambda h: (h.severidad, h.archivo, h.categoria, h.id))
    no_soportados.sort(key=lambda ns: (ns.ruta_relativa, ns.motivo))
    motivos_list = [
        MotivoNoSoportado(motivo=m, cantidad=c)
        for m, c in sorted(motivos_no_soportado.items())
    ]

    mode_label = (
        "full (datos + código)"
        if (include_data and include_code)
        else "data-only"
        if include_data
        else "code-only"
    )

    informe = InformeAnalisis(
        schema_version=1,
        run_id=effective_run_id,
        generado_en=effective_generated_at,
        herramienta=Herramienta(version=__version__, commit=git_commit),
        proyecto=Proyecto(
            nombre=project_name,
            ruta=resolved_root.as_posix(),
            archivos=archivos_proyecto,
            conteos_por_tipo=dict(sorted(conteos_por_tipo.items())),
        ),
        datos=Datos(
            tabla=tablas,
            vista=all_vistas,
            relacion=all_relaciones,
            indice=all_indices,
            codepages=codepages_resumen,
            stored_procedures=all_sps,
        ),
        logica=Logica(
            prg=prgs,
            procedimiento=procedimientos,
            funcion=funciones,
            clase=clases,
            include=includes,
            llamada=llamadas,
            loc_total=loc_total,
        ),
        dependencias=Dependencias(arista=aristas_sorted),
        riesgos=Riesgos(hallazgo=hallazgos),
        no_soportado=NoSoportado(archivo=no_soportados, motivo=motivos_list),
        estimacion=Estimacion(
            modulo=[],
            total=TotalEstimacion(
                supuestos=[
                    f"Análisis parcial ({mode_label}): la estimación v0 se genera en Sprint 4."
                ],
                confianza="baja",
                calibrado=False,
                fecha_calibracion=None,
            ),
        ),
        cobertura=Cobertura(
            archivos_total=total_files,
            archivos_clasificados=total_files,
            archivos_soportados=soportados,
            archivos_no_soportados=no_soportados_count,
            archivos_ilegibles=ilegibles,
            porcentaje=porcentaje,
        ),
        transformaciones=Transformaciones(
            codepage_override=codepage_overrides,
            campo_no_mapeado=[],
            memo_binario=memos_binarios,
        ),
    )

    graph = build_dependency_graph(informe, cyclomatic_by_prg_rel=cyclomatic_by_prg_rel)
    return informe, graph
