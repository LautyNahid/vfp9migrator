"""Interfaz de línea de comandos para vfp-migrator (vfpmig)."""

from __future__ import annotations

import click

from vfp_migrator import __version__


def _emit_placeholder(subcommand: str, planned_sprints: str) -> None:
    """Informa que el subcomando aún es un marcador de posición."""
    click.echo(
        f"Subcomando '{subcommand}' aún no implementado (planificado para {planned_sprints})."
    )


@click.group(help="Herramienta CLI para analizar, migrar y validar proyectos Visual FoxPro 9.")
@click.version_option(version=__version__, prog_name="vfpmig")
def cli() -> None:
    """Grupo raíz de comandos de vfp-migrator."""


@cli.command(name="analyze", help="Analiza un proyecto VFP y genera inventario y estimación.")
def analyze() -> None:
    """Marcador de posición del subcomando analyze."""
    _emit_placeholder("analyze", "S2-S4")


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
