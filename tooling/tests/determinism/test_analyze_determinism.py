"""Pruebas de determinismo (AC-A-06) y solo lectura (NFR-A-02) del analizador."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from vfp_migrator.analyzer.data_analyzer import analyze_data
from vfp_migrator.analyzer.project_analyzer import analyze_project
from vfp_migrator.analyzer.report import write_analysis_outputs

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = REPO_ROOT / "fixtures"


def _dir_hashes(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        result[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def test_two_runs_produce_identical_non_volatile_outputs(tmp_path: Path) -> None:
    """AC-A-06 y NFR-A-02: dos corridas producen el mismo hash y no modifican el origen."""
    before_hashes = _dir_hashes(FIXTURES_DIR)

    inf_1 = analyze_data(
        FIXTURES_DIR,
        run_id="run-a",
        generated_at="2026-12-19T10:00:00Z",
        git_commit="abc1234",
    )
    out_1 = write_analysis_outputs(inf_1, tmp_path / "run-a", duration_seconds=0.1)

    inf_2 = analyze_data(
        FIXTURES_DIR,
        run_id="run-b",
        generated_at="2026-12-19T11:00:00Z",
        git_commit="abc1234",
    )
    out_2 = write_analysis_outputs(inf_2, tmp_path / "run-b", duration_seconds=0.2)

    after_hashes = _dir_hashes(FIXTURES_DIR)
    assert before_hashes == after_hashes

    # tablas.csv debe ser idéntico byte a byte.
    assert out_1["tablas.csv"].read_bytes() == out_2["tablas.csv"].read_bytes()

    # informe.json debe ser idéntico al quitar los campos volátiles declarados.
    json_1 = json.loads(out_1["informe.json"].read_text(encoding="utf-8"))
    json_2 = json.loads(out_2["informe.json"].read_text(encoding="utf-8"))
    for volatile in ("run_id", "generado_en"):
        json_1.pop(volatile)
        json_2.pop(volatile)
    assert json_1 == json_2


def test_code_analysis_and_graph_are_deterministic(tmp_path: Path) -> None:
    """AC-A-06: dos corridas en modo código producen hashes idénticos en informe y grafo."""
    code_dir = FIXTURES_DIR / "code_sample"
    before_hashes = _dir_hashes(code_dir)

    inf_1, graph_1 = analyze_project(
        code_dir,
        include_data=False,
        include_code=True,
        run_id="code-a",
        generated_at="2026-12-22T00:00:00Z",
        git_commit="abc1234",
    )
    out_1 = write_analysis_outputs(
        inf_1, tmp_path / "code-a", duration_seconds=0.1, mode="code-only", graph=graph_1
    )

    inf_2, graph_2 = analyze_project(
        code_dir,
        include_data=False,
        include_code=True,
        run_id="code-b",
        generated_at="2026-12-22T01:00:00Z",
        git_commit="abc1234",
    )
    out_2 = write_analysis_outputs(
        inf_2, tmp_path / "code-b", duration_seconds=0.2, mode="code-only", graph=graph_2
    )

    assert before_hashes == _dir_hashes(code_dir)
    assert (
        out_1["grafo-dependencias.json"].read_bytes()
        == out_2["grafo-dependencias.json"].read_bytes()
    )

    json_1 = json.loads(out_1["informe.json"].read_text(encoding="utf-8"))
    json_2 = json.loads(out_2["informe.json"].read_text(encoding="utf-8"))
    for volatile in ("run_id", "generado_en"):
        json_1.pop(volatile)
        json_2.pop(volatile)
    assert json_1 == json_2
