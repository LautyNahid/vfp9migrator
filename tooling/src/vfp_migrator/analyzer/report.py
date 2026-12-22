"""Generación de reportes de análisis (informe, grafo-dependencias, tablas.csv, corrida)."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from jinja2 import Environment

from vfp_migrator.analyzer.graph import DependencyGraph, build_dependency_graph
from vfp_migrator.common.models import InformeAnalisis
from vfp_migrator.common.schema import validate_informe

_TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "informe_datos.md.j2"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def render_data_markdown(
    informe: InformeAnalisis,
    *,
    graph: DependencyGraph | None = None,
) -> str:
    """Renderiza el informe Markdown de análisis usando Jinja2."""
    effective_graph = graph if graph is not None else build_dependency_graph(informe)
    template_source = _TEMPLATE_PATH.read_text(encoding="utf-8")
    env = Environment(autoescape=False, trim_blocks=True, lstrip_blocks=True)
    template = env.from_string(template_source)
    riesgos = informe.riesgos.hallazgo
    includes_resueltos = sum(1 for inc in informe.logica.include if inc.resuelto)
    includes_no_resueltos = len(informe.logica.include) - includes_resueltos
    rendered = template.render(
        informe=informe,
        graph=effective_graph,
        riesgos_alta=sum(1 for h in riesgos if h.severidad == "alta"),
        riesgos_media=sum(1 for h in riesgos if h.severidad == "media"),
        riesgos_baja=sum(1 for h in riesgos if h.severidad == "baja"),
        sp_loc_total=sum(sp.loc for sp in informe.datos.stored_procedures),
        includes_resueltos=includes_resueltos,
        includes_no_resueltos=includes_no_resueltos,
    )
    return rendered.rstrip() + "\n"


def write_tablas_csv(informe: InformeAnalisis, csv_path: Path) -> None:
    """Escribe tablas.csv en formato RFC 4180 UTF-8 con encabezado."""
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            [
                "nombre",
                "ruta_relativa",
                "dbc",
                "registros_total",
                "registros_activos",
                "registros_borrados",
                "campos_count",
                "tiene_memo",
                "tiene_null_flags",
                "pk_candidata",
                "codepage_byte",
                "codepage_nombre",
                "advertencias_count",
            ]
        )
        for tbl in informe.datos.tabla:
            writer.writerow(
                [
                    tbl.nombre,
                    tbl.ruta_relativa,
                    tbl.dbc or "",
                    tbl.registros_total,
                    tbl.registros_activos,
                    tbl.registros_borrados,
                    len(tbl.campos),
                    str(tbl.tiene_memo).lower(),
                    str(tbl.tiene_null_flags).lower(),
                    tbl.pk_candidata or "",
                    tbl.codepage_byte,
                    tbl.codepage_nombre,
                    len(tbl.advertencias),
                ]
            )


def write_analysis_outputs(
    informe: InformeAnalisis,
    output_dir: Path,
    *,
    duration_seconds: float,
    mode: str = "data-only",
    graph: DependencyGraph | None = None,
) -> dict[str, Path]:
    """Valida contra informe.schema.v1.json y escribe los artefactos en ``output_dir``."""
    payload = informe.to_contract_dict()
    schema_errors = validate_informe(payload)
    if schema_errors:
        joined = "; ".join(schema_errors[:5])
        raise ValueError(
            f"El informe generado no cumple con informe.schema.v1.json: {joined}"
        )

    effective_graph = graph if graph is not None else build_dependency_graph(informe)
    output_dir.mkdir(parents=True, exist_ok=True)

    informe_json_path = output_dir / "informe.json"
    informe_json_bytes = (
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    informe_json_path.write_bytes(informe_json_bytes)

    graph_json_path = output_dir / "grafo-dependencias.json"
    graph_json_bytes = (
        json.dumps(effective_graph.to_dict(), indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    graph_json_path.write_bytes(graph_json_bytes)

    informe_md_path = output_dir / "informe.md"
    informe_md_bytes = render_data_markdown(informe, graph=effective_graph).encode("utf-8")
    informe_md_path.write_bytes(informe_md_bytes)

    tablas_csv_path = output_dir / "tablas.csv"
    write_tablas_csv(informe, tablas_csv_path)
    tablas_csv_bytes = tablas_csv_path.read_bytes()

    warnings_count = sum(len(t.advertencias) for t in informe.datos.tabla)
    corrida_payload = {
        "schema_version": 1,
        "run_id": informe.run_id,
        "generado_en": informe.generado_en,
        "modo": mode,
        "herramienta": payload["herramienta"],
        "duracion_segundos": round(duration_seconds, 4),
        "warnings_count": warnings_count,
        "no_soportados_count": len(informe.no_soportado.archivo),
        "hashes_salida": {
            "informe.json": _sha256_bytes(informe_json_bytes),
            "informe.md": _sha256_bytes(informe_md_bytes),
            "grafo-dependencias.json": _sha256_bytes(graph_json_bytes),
            "tablas.csv": _sha256_bytes(tablas_csv_bytes),
        },
    }
    corrida_json_path = output_dir / "corrida.json"
    corrida_json_path.write_text(
        json.dumps(corrida_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    return {
        "informe.json": informe_json_path,
        "informe.md": informe_md_path,
        "grafo-dependencias.json": graph_json_path,
        "tablas.csv": tablas_csv_path,
        "corrida.json": corrida_json_path,
    }
