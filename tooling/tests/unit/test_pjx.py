"""Pruebas unitarias del lector de proyectos Visual FoxPro (.PJX + .PJT)."""

from __future__ import annotations

from pathlib import Path

import pytest

from vfp_migrator.analyzer.dbf import DbfFormatError
from vfp_migrator.analyzer.pjx import read_pjx

REPO_ROOT = Path(__file__).resolve().parents[3]
CODE_SAMPLE_DIR = REPO_ROOT / "fixtures" / "code_sample"


def test_read_pjx_extracts_header_and_entries() -> None:
    """FR-A-04: extrae cabecera, archivos incluidos, tipos, exclusiones y MAINPROG."""
    meta = read_pjx(CODE_SAMPLE_DIR / "sample.pjx")

    assert meta.name == "sample"
    assert meta.build_info.home_dir == "."
    assert meta.build_info.out_file == "sample.exe"
    assert meta.build_info.debug is True
    assert meta.build_info.save_code is True
    assert meta.build_info.encrypt is False

    by_path = {e.normalized_path: e for e in meta.entries}
    assert set(by_path.keys()) == {
        "include/app_const.h",
        "progs/calc_totals.prg",
        "progs/legacy_io.prg",
        "progs/main.prg",
        "progs/missing_module.prg",
    }

    assert by_path["progs/main.prg"].is_main is True
    assert by_path["progs/main.prg"].file_type == "prg"
    assert by_path["progs/legacy_io.prg"].excluded is True
    assert by_path["include/app_const.h"].file_type == "include"


def test_read_pjx_corrupt_raises_dbf_format_error(tmp_path: Path) -> None:
    """NFR-A-03: un .PJX truncado falla con DbfFormatError (capturado luego por el orquestador)."""
    bad_pjx = tmp_path / "broken.pjx"
    bad_pjx.write_bytes(b"\x30\x00\x01")
    with pytest.raises(DbfFormatError):
        read_pjx(bad_pjx)
