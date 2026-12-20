"""Pruebas unitarias y de contrato para el analizador de datos VFP."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from vfp_migrator.analyzer.data_analyzer import analyze_data
from vfp_migrator.common.schema import validate_informe

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = REPO_ROOT / "fixtures"


def test_analyze_fixtures_validates_against_contract_schema() -> None:
    """El informe emitido sobre fixtures/ cumple 100% con informe.schema.v1.json."""
    informe = analyze_data(
        FIXTURES_DIR,
        run_id="test-run",
        generated_at="2026-12-19T00:00:00Z",
        git_commit="test-commit",
    )
    payload = informe.to_contract_dict()
    errors = validate_informe(payload)
    assert errors == []

    assert len(informe.datos.tabla) == 3
    names = [t.nombre for t in informe.datos.tabla]
    assert names == ["deleted_cp850", "memo_nulls", "simple"]

    deleted_tbl = next(t for t in informe.datos.tabla if t.nombre == "deleted_cp850")
    assert deleted_tbl.registros_total == 4
    assert deleted_tbl.registros_activos == 2
    assert deleted_tbl.registros_borrados == 2
    assert deleted_tbl.codepage_nombre == "cp850"


def test_analyze_handles_corrupt_dbf_and_binary_app_without_aborting(tmp_path: Path) -> None:
    """NFR-A-03 y AC-A-02: un DBF corrupto o .APP binario se registran sin abortar la corrida."""
    shutil.copy(FIXTURES_DIR / "simple" / "simple.dbf", tmp_path / "order.dbf")
    (tmp_path / "roto.dbf").write_bytes(b"\x03\x00")
    (tmp_path / "sistema.app").write_bytes(b"MZbinary")

    informe = analyze_data(
        tmp_path,
        run_id="resilience-run",
        generated_at="2026-12-19T00:00:00Z",
    )
    assert validate_informe(informe.to_contract_dict()) == []

    # simple.dbf copiado como order.dbf se analizó ok y disparó riesgo EC-A-19 (palabra reservada)
    assert len(informe.datos.tabla) == 1
    assert informe.datos.tabla[0].nombre == "order"
    assert informe.cobertura.archivos_ilegibles == 1
    assert informe.cobertura.archivos_no_soportados == 1
    assert informe.cobertura.archivos_soportados == 1

    categories = {h.categoria for h in informe.riesgos.hallazgo}
    assert "nombre_reservado_sql" in categories
    assert "binario_sin_fuentes" in categories
    assert "tabla_libre_sin_dbc" in categories


def test_analyze_unicode_path_ec_a_08(tmp_path: Path) -> None:
    """EC-A-08: rutas con acentos, ñ y espacios se procesan sin error y normalizan a UTF-8."""
    unicode_dir = tmp_path / "Año 2026 - Nómina"
    unicode_dir.mkdir()
    shutil.copy(FIXTURES_DIR / "simple" / "simple.dbf", unicode_dir / "clientes.dbf")

    informe = analyze_data(
        unicode_dir,
        run_id="unicode-run",
        generated_at="2026-12-19T00:00:00Z",
    )
    assert validate_informe(informe.to_contract_dict()) == []
    assert len(informe.datos.tabla) == 1
    assert informe.proyecto.nombre == "Año 2026 - Nómina"


def test_analyze_empty_or_missing_dir_raises_ec_a_20(tmp_path: Path) -> None:
    """EC-A-20: directorio vacío o inexistente falla con error accionable."""
    with pytest.raises(FileNotFoundError, match="no existe"):
        analyze_data(tmp_path / "inexistente")

    empty_dir = tmp_path / "vacio"
    empty_dir.mkdir()
    with pytest.raises(ValueError, match="vacío"):
        analyze_data(empty_dir)
