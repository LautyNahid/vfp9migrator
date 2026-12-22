"""Interfaz de línea de comandos para vfp-migrator (vfpmig)."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

import click

from vfp_migrator import __version__
from vfp_migrator.analyzer.project_analyzer import analyze_project
from vfp_migrator.analyzer.report import write_analysis_outputs


def _emit_placeholder(subcommand: str, planned_sprints: str) -> None:
    """Informa que el subcomando aún es un marcador de posición."""
    click.echo(
        f"Subcomando '{subcommand}' aún no implementado (planificado para {planned_sprints})."
    )


def _detect_git_commit() -> str:
    """Obtiene el hash corto del commit actual de git si está disponible."""
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=3,
        )
        commit = completed.stdout.strip()
        return commit or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


@click.group(help="Herramienta CLI para analizar, migrar y validar proyectos Visual FoxPro 9.")
@click.version_option(version=__version__, prog_name="vfpmig")
def cli() -> None:
    """Grupo raíz de comandos de vfp-migrator."""


@cli.command(name="analyze", help="Analiza un proyecto VFP y genera inventario y estimación.")
@click.argument("source", type=click.Path(path_type=Path))
@click.option(
    "--data-only",
    is_flag=True,
    default=False,
    help="Analiza archivos de datos (.DBF, .FPT, .DBC, .DCT).",
)
@click.option(
    "--code-only",
    is_flag=True,
    default=False,
    help="Analiza archivos de código (.PJX, .PJT, .PRG, .H) y grafo de dependencias.",
)
@click.option(
    "--full",
    "full_mode",
    is_flag=True,
    default=False,
    help="Ejecuta el análisis completo disponible (datos + código; UI/reportes en S4).",
)
@click.option(
    "-o",
    "--output",
    "output_root",
    type=click.Path(path_type=Path),
    default=Path("out"),
    show_default=True,
    help="Directorio raíz donde se creará la carpeta <run-id>/ con los artefactos.",
)
@click.option(
    "--run-id",
    default=None,
    help="Identificador explícito de corrida (útil para pruebas reproducibles).",
)
@click.option(
    "--encoding",
    "override_encoding",
    default=None,
    help="Override de encoding para tablas DBF y fuentes PRG (ej. cp850, cp1252).",
)
@click.option(
    "--default-encoding",
    default="cp850",
    show_default=True,
    help="Encoding asumido cuando el header DBF declara codepage 0x00 o desconocido.",
)
def analyze(
    source: Path,
    data_only: bool,
    code_only: bool,
    full_mode: bool,
    output_root: Path,
    run_id: str | None,
    override_encoding: str | None,
    default_encoding: str,
) -> None:
    """Ejecuta el analizador en modo solo lectura sobre un directorio o archivo VFP."""
    started = time.perf_counter()

    if full_mode or (not data_only and not code_only):
        include_data = True
        include_code = True
        mode = "full"
    else:
        include_data = data_only
        include_code = code_only
        if include_data and include_code:
            mode = "data+code"
        elif include_data:
            mode = "data-only"
        else:
            mode = "code-only"

    try:
        informe, graph = analyze_project(
            source,
            include_data=include_data,
            include_code=include_code,
            default_encoding=default_encoding,
            override_encoding=override_encoding,
            run_id=run_id,
            git_commit=_detect_git_commit(),
        )
        duration = time.perf_counter() - started
        run_dir = output_root / informe.run_id
        written = write_analysis_outputs(
            informe,
            run_dir,
            duration_seconds=duration,
            mode=mode,
            graph=graph,
        )
    except (FileNotFoundError, ValueError) as exc:
        click.echo(f"Error: {exc}", err=True)
        raise SystemExit(1) from exc

    click.echo(
        f"Análisis completado ({mode}): {len(informe.datos.tabla)} tablas, "
        f"{len(informe.logica.prg)} PRGs ({informe.logica.loc_total} LOC), "
        f"{len(informe.dependencias.arista)} dependencias, "
        f"{len(informe.riesgos.hallazgo)} riesgos, "
        f"cobertura {informe.cobertura.porcentaje}%."
    )
    click.echo(f"Artefactos generados en: {run_dir}")
    for name in sorted(written):
        click.echo(f" - {written[name]}")


@cli.command(name="migrate", help="Migra esquema y datos VFP hacia PostgreSQL con reconciliación.")
def migrate() -> None:
    """Marcador de posición del subcomando migrate."""
    _emit_placeholder("migrate", "S5-S6")


@cli.command(name="translate", help="Orquesta la traducción asistida por IA con gates humanos.")
def translate() -> None:
    """Marcador de posición del subcomando translate."""
    _emit_placeholder("translate", "S8-S10")


@cli.command(name="validate", help="Valida datos y salidas migradas contra golden files.")
def validate() -> None:
    """Marcador de posición del subcomando validate."""
    _emit_placeholder("validate", "S7-S11")


if __name__ == "__main__":
    cli()
