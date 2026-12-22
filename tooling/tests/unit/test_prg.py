"""Pruebas unitarias del parser léxico de programas Visual FoxPro (.PRG)."""

from __future__ import annotations

from pathlib import Path

from vfp_migrator.analyzer.prg import parse_prg

REPO_ROOT = Path(__file__).resolve().parents[3]
CODE_SAMPLE_DIR = REPO_ROOT / "fixtures" / "code_sample"


def test_parse_prg_extracts_routines_classes_includes_and_loc() -> None:
    """FR-A-05: extrae funciones, DEFINE CLASS + métodos, #INCLUDE, continuaciones y LOC."""
    res = parse_prg(CODE_SAMPLE_DIR / "progs" / "calc_totals.prg", "progs/calc_totals.prg")

    assert res.name == "calc_totals"
    assert res.loc > 0
    assert [f.name for f in res.functions] == ["calc_tax", "apply_discount"]
    assert len(res.procedures) == 0  # los métodos de clase no se duplican como globales
    assert len(res.classes) == 1
    assert res.classes[0].name == "OrderCalculator"
    assert res.classes[0].parent_class == "Custom"
    assert res.classes[0].methods_count == 2
    assert [inc.include_path for inc in res.includes] == ["missing_defs.h"]
    assert any(c.target == "apply_discount" and c.call_type == "funcion" for c in res.calls)
    assert res.cyclomatic_complexity >= 4


def test_parse_prg_detects_all_risky_features_without_comment_false_positives() -> None:
    """§6.1 y EC-A-11: detecta SQLEXEC, COM, DLL, macro '&' y EVALUATE/EXECSCRIPT; ignora '&&'."""
    res = parse_prg(CODE_SAMPLE_DIR / "progs" / "legacy_io.prg", "progs/legacy_io.prg")
    categories = {r.category for r in res.risks}

    assert categories == {
        "sqlexec_odbc",
        "activex_com",
        "declare_dll",
        "macro_substitution",
        "dynamic_eval",
    }

    # main.prg tiene un comentario inline '&&' pero ninguna sustitución de macro '&var'
    main_res = parse_prg(CODE_SAMPLE_DIR / "progs" / "main.prg", "progs/main.prg")
    assert all(r.category != "macro_substitution" for r in main_res.risks)


def test_parse_prg_ignores_keywords_in_strings_and_handles_cp1252(
    tmp_path: Path,
) -> None:
    """Strings literales no generan falsos positivos; fallback cp1252 funciona sin crash."""
    prg_file = tmp_path / "strings_cp1252.prg"
    content = (
        "* Comentario con SQLEXEC y &macro que no debe disparar riesgo\n"
        "PROCEDURE mostrar_aviso\n"
        "    LOCAL lcMsg\n"
        '    lcMsg = "No usar SQLEXEC ni &lcVar ni EVALUATE() aquí: caño"\n'
        "    RETURN lcMsg\n"
        "ENDPROC\n"
    ).encode("cp1252")
    prg_file.write_bytes(content)

    res = parse_prg(prg_file, "strings_cp1252.prg")
    assert res.encoding_used == "cp1252"
    assert res.encoding_replacements == 0
    assert len(res.procedures) == 1
    assert res.risks == []


def test_parse_prg_detects_nested_macro_and_extracts_calls(tmp_path: Path) -> None:
    """EC-A-11: sustitución de macro anidada se reporta sin fallar y cuenta LOC."""
    prg_file = tmp_path / "macros.prg"
    prg_file.write_text(
        "DO helper IN utils.prg\n"
        "loObj = NEWOBJECT('MyBiz', 'libs\\biz.vcx')\n"
        "lnX = &lcOuter.&lcInner\n",
        encoding="utf-8",
    )

    res = parse_prg(prg_file, "macros.prg")
    assert res.loc == 3
    assert any(r.category == "macro_substitution" for r in res.risks)
    assert any(c.call_type == "do_proc" and c.target == "utils.prg#helper" for c in res.calls)
    assert any(c.call_type == "newobject" and c.target == "MyBiz" for c in res.calls)
