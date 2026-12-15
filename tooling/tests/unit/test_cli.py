"""Pruebas unitarias para la CLI principal de vfp-migrator."""

from __future__ import annotations

import pytest
from click.testing import CliRunner

from vfp_migrator.cli import cli


def test_cli_version() -> None:
    """La opción --version debe imprimir la versión esperada y salir con código 0."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--version"])

    assert result.exit_code == 0
    assert "vfpmig, version 0.1.0" in result.output


def test_cli_help_lists_subcommands() -> None:
    """La ayuda principal debe listar todos los subcomandos oficiales."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    for subcommand in ("analyze", "migrate", "translate", "validate"):
        assert subcommand in result.output


@pytest.mark.parametrize("subcommand", ["analyze", "migrate", "translate", "validate"])
def test_cli_stub_subcommands(subcommand: str) -> None:
    """Cada subcomando marcador de posición debe salir con código 0 y emitir salida."""
    runner = CliRunner()
    result = runner.invoke(cli, [subcommand])

    assert result.exit_code == 0
    assert result.output.strip() != ""
    assert subcommand in result.output
