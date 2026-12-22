"""Construcción determinista del grafo de dependencias y ranking de complejidad."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from vfp_migrator.common.models import InformeAnalisis

COMPLEXITY_FORMULA = (
    "loc + 5 * complejidad_ciclomatica + 3 * fan_out + 10 * riesgos_alta + 4 * riesgos_media"
)


@dataclass(frozen=True)
class GraphNode:
    """Nodo del grafo de dependencias del proyecto VFP."""

    id: str
    tipo: str
    nombre: str
    ruta_relativa: str | None = None
    loc: int = 0
    complejidad_ciclomatica: int = 0
    fan_in: int = 0
    fan_out: int = 0
    riesgos_alta: int = 0
    riesgos_media: int = 0
    complejidad_score: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "tipo": self.tipo,
            "nombre": self.nombre,
            "ruta_relativa": self.ruta_relativa,
            "loc": self.loc,
            "complejidad_ciclomatica": self.complejidad_ciclomatica,
            "fan_in": self.fan_in,
            "fan_out": self.fan_out,
            "riesgos_alta": self.riesgos_alta,
            "riesgos_media": self.riesgos_media,
            "complejidad_score": self.complejidad_score,
        }


@dataclass(frozen=True)
class GraphEdge:
    """Arista dirigida entre dos nodos del grafo."""

    origen: str
    destino: str
    tipo: str

    def to_dict(self) -> dict[str, str]:
        return {
            "origen": self.origen,
            "destino": self.destino,
            "tipo": self.tipo,
        }


@dataclass(frozen=True)
class DependencyGraph:
    """Representación serializable de grafo-dependencias.json."""

    schema_version: int = 1
    formula_complejidad: str = COMPLEXITY_FORMULA
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    top_complejidad: list[GraphNode] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "formula_complejidad": self.formula_complejidad,
            "resumen": {
                "nodos_total": len(self.nodes),
                "aristas_total": len(self.edges),
                "top_complejidad_count": len(self.top_complejidad),
            },
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
            "top_complejidad": [n.to_dict() for n in self.top_complejidad],
        }


def _infer_node_type_and_name(node_id: str) -> tuple[str, str]:
    if ":" in node_id:
        prefix, rest = node_id.split(":", 1)
        if prefix in {"prg", "pjx", "vista", "form", "report", "include", "clase", "tabla"}:
            return prefix, rest
    return "externo", node_id


def build_dependency_graph(
    informe: InformeAnalisis,
    *,
    cyclomatic_by_prg_rel: dict[str, int] | None = None,
    top_n: int = 10,
) -> DependencyGraph:
    """Construye el grafo de dependencias y el ranking top N de complejidad."""
    cyclomatic_map = cyclomatic_by_prg_rel or {}

    # Conteo de riesgos por archivo
    alta_by_file: Counter[str] = Counter()
    media_by_file: Counter[str] = Counter()
    for h in informe.riesgos.hallazgo:
        if h.severidad == "alta":
            alta_by_file[h.archivo] += 1
        elif h.severidad == "media":
            media_by_file[h.archivo] += 1

    # Aristas únicas y ordenadas determinísticamente
    edge_keys: set[tuple[str, str, str]] = set()
    edges: list[GraphEdge] = []
    fan_out_counter: Counter[str] = Counter()
    fan_in_counter: Counter[str] = Counter()

    for arista in informe.dependencias.arista:
        key = (arista.origen, arista.destino, arista.tipo)
        if key in edge_keys:
            continue
        edge_keys.add(key)
        edges.append(GraphEdge(origen=arista.origen, destino=arista.destino, tipo=arista.tipo))
        fan_out_counter[arista.origen] += 1
        fan_in_counter[arista.destino] += 1

    edges.sort(key=lambda e: (e.tipo, e.origen, e.destino))

    # Registro de nodos conocidos
    node_meta: dict[str, tuple[str, str, str | None, int, int]] = {}

    for tbl in informe.datos.tabla:
        node_meta[tbl.nombre] = ("tabla", tbl.nombre, tbl.ruta_relativa, 0, 0)

    for vista in informe.datos.vista:
        vid = f"vista:{vista.nombre}"
        node_meta[vid] = ("vista", vista.nombre, None, 0, 0)

    for prg in informe.logica.prg:
        pid = f"prg:{prg.ruta_relativa}"
        cc = cyclomatic_map.get(prg.ruta_relativa, 1)
        node_meta[pid] = ("prg", prg.nombre, prg.ruta_relativa, prg.loc, cc)

    for arch in informe.proyecto.archivos:
        if arch.tipo == "pjx":
            jid = f"pjx:{arch.ruta_relativa}"
            node_meta[jid] = ("pjx", arch.ruta_relativa, arch.ruta_relativa, 0, 0)

    # Asegurar que todo origen/destino de aristas exista como nodo
    for edge in edges:
        for endpoint in (edge.origen, edge.destino):
            if endpoint not in node_meta:
                inferred_type, inferred_name = _infer_node_type_and_name(endpoint)
                node_meta[endpoint] = (inferred_type, inferred_name, None, 0, 0)

    nodes: list[GraphNode] = []
    for node_id in sorted(node_meta):
        tipo, nombre, rel_path, loc, cc = node_meta[node_id]
        fan_in = fan_in_counter[node_id]
        fan_out = fan_out_counter[node_id]
        r_alta = alta_by_file[rel_path] if rel_path else 0
        r_media = media_by_file[rel_path] if rel_path else 0
        score = loc + 5 * cc + 3 * fan_out + 10 * r_alta + 4 * r_media
        nodes.append(
            GraphNode(
                id=node_id,
                tipo=tipo,
                nombre=nombre,
                ruta_relativa=rel_path,
                loc=loc,
                complejidad_ciclomatica=cc,
                fan_in=fan_in,
                fan_out=fan_out,
                riesgos_alta=r_alta,
                riesgos_media=r_media,
                complejidad_score=score,
            )
        )

    # Top N por complejidad: prioriza nodos de código (prg); si no hay PRGs, usa nodos con score > 0
    prg_nodes = [n for n in nodes if n.tipo == "prg"]
    candidates = prg_nodes if prg_nodes else [n for n in nodes if n.complejidad_score > 0]
    top_complejidad = sorted(
        candidates,
        key=lambda n: (-n.complejidad_score, -n.loc, n.id),
    )[:top_n]

    return DependencyGraph(
        schema_version=1,
        formula_complejidad=COMPLEXITY_FORMULA,
        nodes=nodes,
        edges=edges,
        top_complejidad=top_complejidad,
    )
