"""Pruebas del analizador de código (.PJX/.PRG), grafo de dependencias y CLI --code-only."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from vfp_migrator.analyzer.project_analyzer import analyze_project
from vfp_migrator.cli import cli
from vfp_migrator.common.schema import validate_informe

REPO_ROOT = Path(__file__).resolve().parents[3]
CODE_SAMPLE_DIR = REPO_ROOT / "fixtures" / "code_sample"
FIXTURES_DIR = REPO_ROOT / "fixtures"


def test_analyze_code_sample_validates_contract_and_edge_cases() -> None:
    """Cubre FR-A-04, FR-A-05, FR-A-08, FR-A-09, EC-A-09 y EC-A-10 sobre code_sample."""
    informe, graph = analyze_project(
        CODE_SAMPLE_DIR,
        include_data=False,
        include_code=True,
        run_id="test-code-sample",
        generated_at="2026-12-22T00:00:00Z",
        git_commit="abc1234",
    )

    # Contrato informe.schema.v1.json 100% válido
    assert validate_informe(informe.to_contract_dict()) == []

    # Inventario de código
    assert len(informe.logica.prg) == 3
    assert informe.logica.loc_total > 0
    assert len(informe.logica.clase) == 1
    assert len(informe.logica.procedimiento) >= 2
    assert len(informe.logica.funcion) == 2

    # EC-A-09: archivo faltante en .PJX registrado como faltante y riesgo alta
    missing_entries = [a for a in informe.proyecto.archivos if a.estado == "faltante"]
    assert len(missing_entries) == 1
    assert missing_entries[0].ruta_relativa == "progs/missing_module.prg"
    assert any(
        h.categoria == "archivo_faltante_pjx" and h.severidad == "alta"
        for h in informe.riesgos.hallazgo
    )

    # EC-A-10: un #INCLUDE resuelto y uno no resuelto
    inc_by_path = {inc.ruta_include: inc.resuelto for inc in informe.logica.include}
    assert inc_by_path["../include/app_const.h"] is True
    assert inc_by_path["missing_defs.h"] is False
    assert any(h.categoria == "include_no_resuelto" for h in informe.riesgos.hallazgo)

    # Riesgos de código detectados
    risk_cats = {h.categoria for h in informe.riesgos.hallazgo}
    expected_risks = {
        "sqlexec_odbc",
        "activex_com",
        "declare_dll",
        "macro_substitution",
        "dynamic_eval",
    }
    assert expected_risks <= risk_cats

    # Grafo de dependencias y Top 10 por complejidad
    assert graph.schema_version == 1
    assert len(graph.nodes) > 0
    assert len(graph.edges) > 0
    assert len(graph.top_complejidad) == 3
    # El ranking está ordenado descendentemente por complejidad_score
    scores = [n.complejidad_score for n in graph.top_complejidad]
    assert scores == sorted(scores, reverse=True)


def test_analyze_code_resilient_to_corrupt_pjx(tmp_path: Path) -> None:
    """NFR-A-03 / AC-A-07: un .PJX corrupto no aborta el análisis de los .PRG restantes."""
    (tmp_path / "broken.pjx").write_bytes(b"\x30\x00\x01\x02")
    (tmp_path / "ok.prg").write_text("PROCEDURE hello\nRETURN 1\nENDPROC\n", encoding="utf-8")

    informe, _ = analyze_project(
        tmp_path,
        include_data=False,
        include_code=True,
        run_id="test-corrupt-pjx",
        generated_at="2026-12-22T00:00:00Z",
    )

    assert validate_informe(informe.to_contract_dict()) == []
    assert len(informe.logica.prg) == 1
    assert informe.cobertura.archivos_ilegibles == 1
    assert any(ns.motivo == "pjx_corrupto" for ns in informe.no_soportado.archivo)


def test_cli_analyze_code_only_and_combined_modes(tmp_path: Path) -> None:
    """Verifica CLI --code-only, --data-only --code-only y generación de grafo-dependencias.json."""
    runner = CliRunner()
    out_root = tmp_path / "out"

    res_code = runner.invoke(
        cli,
        [
            "analyze",
            str(CODE_SAMPLE_DIR),
            "--code-only",
            "--run-id",
            "cli-code",
            "--output",
            str(out_root),
        ],
    )
    assert res_code.exit_code == 0, res_code.output
    run_dir = out_root / "cli-code"
    assert (run_dir / "informe.json").is_file()
    assert (run_dir / "informe.md").is_file()
    assert (run_dir / "grafo-dependencias.json").is_file()
    assert (run_dir / "corrida.json").is_file()

    graph_json = json.loads((run_dir / "grafo-dependencias.json").read_text(encoding="utf-8"))
    assert graph_json["schema_version"] == 1
    assert len(graph_json["top_complejidad"]) == 3

    corrida = json.loads((run_dir / "corrida.json").read_text(encoding="utf-8"))
    assert corrida["modo"] == "code-only"
    assert "grafo-dependencias.json" in corrida["hashes_salida"]

    # Modo combinado sobre fixtures/ (datos + código)
    res_both = runner.invoke(
        cli,
        [
            "analyze",
            str(FIXTURES_DIR),
            "--data-only",
            "--code-only",
            "--run-id",
            "cli-both",
            "--output",
            str(out_root),
        ],
    )
    assert res_both.exit_code == 0, res_both.output
    both_json = json.loads((out_root / "cli-both" / "informe.json").read_text(encoding="utf-8"))
    assert len(both_json["datos"]["tabla"]) >= 3
    assert len(both_json["logica"]["prg"]) >= 3
