"""Lector de archivos de proyecto Visual FoxPro (.PJX + .PJT)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vfp_migrator.analyzer.dbf import DbfReader

# Mapa oficial de códigos TYPE en una tabla .PJX de Visual FoxPro 9.
PJX_TYPE_MAP: dict[str, str] = {
    "H": "header",
    "P": "prg",
    "D": "dbf",
    "d": "dbc",
    "K": "scx",
    "V": "vcx",
    "R": "frx",
    "M": "mnx",
    "B": "lbx",
    "Q": "qpr",
    "T": "include",
    "x": "otro",
    "Z": "binario_vfp",
    "L": "binario_vfp",
    "S": "binario_vfp",
    "i": "otro",
}


@dataclass(frozen=True)
class PjxBuildInfo:
    """Información de cabecera y compilación extraída del registro TYPE='H' del .PJX."""

    home_dir: str = ""
    out_file: str = ""
    debug: bool = False
    encrypt: bool = False
    save_code: bool = False
    comments: str = ""


@dataclass(frozen=True)
class PjxEntry:
    """Entrada de archivo registrada dentro de un proyecto .PJX."""

    name: str
    normalized_path: str
    type_code: str
    file_type: str
    excluded: bool = False
    is_main: bool = False
    comments: str = ""


@dataclass
class PjxMetadata:
    """Metadatos completos extraídos de un archivo .PJX."""

    name: str
    path: Path
    build_info: PjxBuildInfo = field(default_factory=PjxBuildInfo)
    entries: list[PjxEntry] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _clean_pjx_text(value: Any) -> str:
    """Normaliza un valor de texto/memo del .PJX eliminando NUL terminators y espacios."""
    if value is None:
        return ""
    if isinstance(value, bytes):
        text = value.decode("cp1252", errors="replace")
    else:
        text = str(value)
    if "\x00" in text:
        text = text.split("\x00", 1)[0]
    return text.strip()


def _normalize_pjx_path(raw_path: str) -> str:
    """Normaliza una ruta declarada en .PJX a formato POSIX relativo."""
    cleaned = raw_path.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _get_field_ci(values: dict[str, Any], target: str) -> Any:
    """Obtiene un campo de un registro DBF sin distinguir mayúsculas/minúsculas."""
    target_lower = target.lower()
    for key, val in values.items():
        if key.lower() == target_lower:
            return val
    return None


def read_pjx(
    pjx_path: Path,
    *,
    default_encoding: str = "cp1252",
    override_encoding: str | None = None,
) -> PjxMetadata:
    """Lee un archivo de proyecto .PJX (+ .PJT) usando el lector DBF propio."""
    reader = DbfReader(
        pjx_path,
        default_encoding=default_encoding,
        override_encoding=override_encoding,
    )
    records, stats = reader.read_all()

    build_info = PjxBuildInfo()
    entries: list[PjxEntry] = []

    for rec in records:
        if rec.deleted:
            continue

        raw_type = _clean_pjx_text(_get_field_ci(rec.values, "TYPE"))
        type_code = raw_type[:1] if raw_type else ""
        raw_name = _clean_pjx_text(_get_field_ci(rec.values, "NAME"))
        comments = _clean_pjx_text(_get_field_ci(rec.values, "COMMENTS"))

        if type_code == "H":
            build_info = PjxBuildInfo(
                home_dir=_normalize_pjx_path(_clean_pjx_text(_get_field_ci(rec.values, "HOMEDIR"))),
                out_file=_normalize_pjx_path(_clean_pjx_text(_get_field_ci(rec.values, "OUTFILE"))),
                debug=bool(_get_field_ci(rec.values, "DEBUG")),
                encrypt=bool(_get_field_ci(rec.values, "ENCRYPT")),
                save_code=bool(_get_field_ci(rec.values, "SAVECODE")),
                comments=comments,
            )
            continue

        if not raw_name:
            continue

        normalized = _normalize_pjx_path(raw_name)
        file_type = PJX_TYPE_MAP.get(type_code, "otro")
        entries.append(
            PjxEntry(
                name=raw_name,
                normalized_path=normalized,
                type_code=type_code or "?",
                file_type=file_type,
                excluded=bool(_get_field_ci(rec.values, "EXCLUDE")),
                is_main=bool(_get_field_ci(rec.values, "MAINPROG")),
                comments=comments,
            )
        )

    entries.sort(key=lambda e: (e.normalized_path.lower(), e.type_code))

    return PjxMetadata(
        name=pjx_path.stem.lower(),
        path=pjx_path,
        build_info=build_info,
        entries=entries,
        warnings=list(stats.warnings),
    )
