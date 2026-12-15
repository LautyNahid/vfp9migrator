"""Carga y validación del contrato JSON Schema para informes de análisis."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, ValidationError

DEFAULT_SCHEMA_PATH: Path = (
    Path(__file__).resolve().parents[4] / "specs" / "schemas" / "informe.schema.v1.json"
)


def _format_json_path(error: ValidationError) -> str:
    """Formatea la ruta JSON de un error de validación de manera determinista."""
    if not error.absolute_path:
        return "$"
    parts: list[str] = ["$"]
    for segment in error.absolute_path:
        if isinstance(segment, int):
            parts.append(f"[{segment}]")
        else:
            parts.append(f".{segment}")
    return "".join(parts)


def load_informe_schema(schema_path: Path | None = None) -> dict[str, Any]:
    """Carga el JSON Schema del informe desde disco y verifica que sea un objeto válido."""
    target_path = schema_path if schema_path is not None else DEFAULT_SCHEMA_PATH
    if not target_path.is_file():
        raise FileNotFoundError(
            f"No se encontró el archivo de esquema JSON en '{target_path}'."
        )

    raw_text = target_path.read_text(encoding="utf-8")
    loaded = json.loads(raw_text)
    if not isinstance(loaded, dict):
        raise ValueError(
            f"El esquema JSON en '{target_path}' debe ser un objeto JSON en la raíz."
        )

    Draft202012Validator.check_schema(loaded)
    return loaded


def validate_informe(
    data: dict[str, Any],
    schema_path: Path | None = None,
) -> list[str]:
    """Valida un informe en memoria contra el JSON Schema y devuelve errores ordenados."""
    schema = load_informe_schema(schema_path=schema_path)
    validator = Draft202012Validator(schema)
    errors = [
        f"{_format_json_path(err)}: {err.message}"
        for err in validator.iter_errors(data)
    ]
    return sorted(errors)


def validate_informe_file(
    informe_path: Path,
    schema_path: Path | None = None,
) -> list[str]:
    """Lee un archivo informe JSON desde disco y lo valida contra el JSON Schema."""
    if not informe_path.is_file():
        raise FileNotFoundError(
            f"No se encontró el archivo de informe JSON en '{informe_path}'."
        )

    raw_text = informe_path.read_text(encoding="utf-8")
    data = json.loads(raw_text)
    if not isinstance(data, dict):
        raise ValueError(
            f"El informe en '{informe_path}' debe contener un objeto JSON en la raíz."
        )

    return validate_informe(data, schema_path=schema_path)
