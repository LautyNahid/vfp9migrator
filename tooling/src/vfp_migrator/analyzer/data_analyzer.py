"""Orquestador del analizador de datos VFP (.DBF, .FPT, .DBC, .DCT)."""

from __future__ import annotations

import datetime
import hashlib
from collections import Counter
from pathlib import Path
from typing import Literal

from vfp_migrator import __version__
from vfp_migrator.analyzer.dbc import DbcMetadata, read_dbc
from vfp_migrator.analyzer.dbf import BINARY_FIELD_TYPES, DbfFormatError, DbfReader
from vfp_migrator.common.models import (
    ArchivoNoSoportado,
    ArchivoProyecto,
    Arista,
    CampoTabla,
    Cobertura,
    CodepageOverride,
    CodepageResumen,
    Datos,
    Dependencias,
    Estimacion,
    Hallazgo,
    Herramienta,
    Indice,
    InformeAnalisis,
    MemoBinario,
    MotivoNoSoportado,
    NoSoportado,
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


def _pick_pk_candidate(
    table_indexes: list[Indice],
) -> str | None:
    """Selecciona la PK candidata priorizando índice primary y luego candidate."""
    for target_type in ("primary", "candidate"):
        matches = [idx.nombre for idx in table_indexes if idx.tipo == target_type]
        if matches:
            return sorted(matches)[0]
    return None


def analyze_data(
    source_path: Path,
    *,
    default_encoding: str = "cp850",
    override_encoding: str | None = None,
    run_id: str | None = None,
    generated_at: str | None = None,
    git_commit: str = "unknown",
) -> InformeAnalisis:
    """Analiza los archivos de datos (.DBF/.FPT/.DBC/.DCT) de un proyecto VFP en solo lectura."""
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

    conteos_por_tipo: Counter[str] = Counter()
    archivos_proyecto: list[ArchivoProyecto] = []
    no_soportados: list[ArchivoNoSoportado] = []
    motivos_no_soportado: Counter[str] = Counter()
    hallazgos: list[Hallazgo] = []
    aristas: list[Arista] = []

    dbc_metadatas: list[tuple[str, DbcMetadata]] = []
    dbf_files: list[tuple[str, Path]] = []
    file_entries_by_rel: dict[str, ArchivoProyecto] = {}

    for path in files:
        rel_path = path.relative_to(base_dir).as_posix()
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

        if file_type in DATA_SUPPORTED_TYPES:
            estado: Literal["soportado", "no_soportado", "ilegible", "faltante"] = "soportado"
            entry = ArchivoProyecto(
                id=stable_id("file", rel_path),
                ruta_relativa=rel_path,
                tipo=file_type,
                estado=estado,
                tamano_bytes=size_bytes,
                sha256=file_hash,
            )
            archivos_proyecto.append(entry)
            file_entries_by_rel[rel_path] = entry

            if file_type == "dbc":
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
            elif file_type == "dbf":
                dbf_files.append((rel_path, path))
        else:
            motivo = (
                "no_migrable_binario_sin_fuentes"
                if file_type in BINARY_NON_MIGRABLE_TYPES
                else "fuera_de_modo_data_only"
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

    # Consolidar metadatos de contenedores .DBC (índices, relaciones, vistas, SPs).
    all_indices: list[Indice] = []
    all_relaciones: list[Relacion] = []
    all_vistas: list[Vista] = []
    all_sps: list[StoredProcedure] = []
    # Mapeo de nombre de archivo .dbf (en minúsculas) -> (dbc_name, logical_table_name)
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

    # Analizar cada tabla .DBF
    tablas: list[Tabla] = []
    codepage_counter: Counter[tuple[str, str, bool]] = Counter()
    codepage_overrides: list[CodepageOverride] = []
    memos_binarios: list[MemoBinario] = []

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

        # Riesgos y transformaciones por tabla (spec §6.1 y §9).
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
                    recomendacion="Revisar truncamiento de identificadores o división de columnas",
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
                    recomendacion="Definir override de renombre en mapping YAML antes de migrar",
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
                        f"Campo '{bf.name}' de tipo '{bf.field_type}' en tabla '{logical_name}'."
                    ),
                    recomendacion="Contenido binario: se preserva en cuarentena",
                )
            )

        # Memos tipo M que resultaron contener bloques binarios (block_type != 1)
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

    codepages_resumen = [
        CodepageResumen(
            codepage_byte=cp_byte,
            codepage_nombre=cp_name,
            cantidad_tablas=count,
            asumido=assumed,
        )
        for (cp_byte, cp_name, assumed), count in sorted(codepage_counter.items())
    ]

    # Cobertura total de archivos descubiertos.
    total_files = len(archivos_proyecto)
    soportados = sum(1 for a in archivos_proyecto if a.estado == "soportado")
    no_soportados_count = sum(1 for a in archivos_proyecto if a.estado == "no_soportado")
    ilegibles = sum(1 for a in archivos_proyecto if a.estado == "ilegible")
    porcentaje = round((soportados / total_files) * 100.0, 2) if total_files > 0 else 0.0

    # Ordenar listas deterministamente
    hallazgos.sort(key=lambda h: (h.severidad, h.archivo, h.categoria, h.id))
    aristas.sort(key=lambda a: (a.tipo, a.origen, a.destino))
    no_soportados.sort(key=lambda ns: (ns.ruta_relativa, ns.motivo))
    motivos_list = [
        MotivoNoSoportado(motivo=m, cantidad=c)
        for m, c in sorted(motivos_no_soportado.items())
    ]

    return InformeAnalisis(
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
        dependencias=Dependencias(arista=aristas),
        riesgos=Riesgos(hallazgo=hallazgos),
        no_soportado=NoSoportado(archivo=no_soportados, motivo=motivos_list),
        estimacion=Estimacion(
            modulo=[],
            total=TotalEstimacion(
                supuestos=[
                    "Análisis parcial (--data-only): la estimación v0 se genera en Sprint 4."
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
