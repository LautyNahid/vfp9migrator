"""Fachada retrocompatible del analizador de datos VFP (.DBF, .FPT, .DBC, .DCT)."""

from __future__ import annotations

from pathlib import Path

from vfp_migrator.analyzer.project_analyzer import (
    BINARY_NON_MIGRABLE_TYPES,
    DATA_SUPPORTED_TYPES,
    KNOWN_EXTENSIONS,
    SQL_RESERVED_WORDS,
    analyze_project,
)
from vfp_migrator.common.models import InformeAnalisis

__all__ = [
    "BINARY_NON_MIGRABLE_TYPES",
    "DATA_SUPPORTED_TYPES",
    "KNOWN_EXTENSIONS",
    "SQL_RESERVED_WORDS",
    "analyze_data",
]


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
    informe, _ = analyze_project(
        source_path,
        include_data=True,
        include_code=False,
        default_encoding=default_encoding,
        override_encoding=override_encoding,
        run_id=run_id,
        generated_at=generated_at,
        git_commit=git_commit,
    )
    return informe
