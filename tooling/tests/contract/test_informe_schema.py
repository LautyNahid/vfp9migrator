"""Pruebas de contrato del esquema JSON v1 para informes de análisis."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from vfp_migrator.common.schema import validate_informe, validate_informe_file

REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = REPO_ROOT / "specs" / "schemas" / "informe.schema.v1.json"
EXAMPLE_PATH = REPO_ROOT / "specs" / "schemas" / "informe-ejemplo.json"


def _load_example() -> dict[str, Any]:
    data = json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_informe_ejemplo_validates_without_errors() -> None:
    """El ejemplo oficial de informe debe validar sin errores contra el esquema v1."""
    errors = validate_informe_file(EXAMPLE_PATH, schema_path=SCHEMA_PATH)
    assert errors == []


def test_missing_required_root_field_fails() -> None:
    """La ausencia de un campo obligatorio en la raíz debe fallar la validación."""
    payload = copy.deepcopy(_load_example())
    payload.pop("cobertura")

    errors = validate_informe(payload, schema_path=SCHEMA_PATH)
    assert len(errors) > 0
    assert any("cobertura" in err for err in errors)


def test_wrong_schema_version_fails() -> None:
    """Una versión de esquema distinta de 1 debe ser rechazada."""
    payload = copy.deepcopy(_load_example())
    payload["schema_version"] = 2

    errors = validate_informe(payload, schema_path=SCHEMA_PATH)
    assert len(errors) > 0
    assert any("schema_version" in err for err in errors)


def test_unexpected_extra_root_property_fails() -> None:
    """Las propiedades adicionales no declaradas en la raíz deben ser rechazadas."""
    payload = copy.deepcopy(_load_example())
    payload["campo_inesperado"] = "valor"

    errors = validate_informe(payload, schema_path=SCHEMA_PATH)
    assert len(errors) > 0
    assert any("campo_inesperado" in err or "Additional properties" in err for err in errors)
