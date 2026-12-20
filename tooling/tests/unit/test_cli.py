"""Pruebas unitarias para la CLI principal de vfp-migrator."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from vfp_migrator.cli import cli
from vfp_migrator.common.schema import validate_informe_file

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = REPO_ROOT / "fixtures"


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


def test_cli_analyze_data_only_on_fixtures(tmp_path: Path) -> None:
    """vfpmig analyze --data-only genera informe.json válido, informe.md, tablas.csv y corrida."""
    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "analyze",
            str(FIXTURES_DIR),
            "--data-only",
            "--output",
            str(tmp_path),
            "--run-id",
            "cli-test",
        ],
    )

    assert result.exit_code == 0, result.output
    run_dir = tmp_path / "cli-test"
    assert (run_dir / "informe.json").is_file()
    assert (run_dir / "informe.md").is_file()
    assert (run_dir / "tablas.csv").is_file()
    assert (run_dir / "corrida.json").is_file()

    assert validate_informe_file(run_dir / "informe.json") == []
    corrida = json.loads((run_dir / "corrida.json").read_text(encoding="utf-8"))
    assert corrida["schema_version"] == 1
    assert corrida["modo"] == "data-only"


def test_cli_analyze_missing_path_exits_nonzero(tmp_path: Path) -> None:
    """EC-A-20: ruta inexistente devuelve código de salida 1 con mensaje claro."""
    runner = CliRunner()
    result = runner.invoke(cli, ["analyze", str(tmp_path / "no-existe"), "--data-only"])

    assert result.exit_code == 1
    assert "no existe" in result.output.lower()


@pytest.mark.parametrize("subcommand", ["migrate", "translate", "validate"])
def test_cli_stub_subcommands(subcommand: str) -> None:
    """Cada subcomando marcador de posición debe salir con código 0 y emitir salida."""
    runner = CliRunner()
    result = runner.invoke(cli, [subcommand])

    assert result.exit_code == 0
    assert result.output.strip() != ""
    assert subcommand in result.output
