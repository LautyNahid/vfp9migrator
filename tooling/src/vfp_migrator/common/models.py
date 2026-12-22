"""Modelos Pydantic v2 para el contrato informe.schema.v1.json."""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _StrictModel(BaseModel):
    """Modelo base estricto que rechaza campos no declarados en el contrato."""

    model_config = ConfigDict(extra="forbid")


def stable_id(prefix: str, *parts: str) -> str:
    """Genera un identificador determinista derivado de ruta relativa y nombre."""
    normalized = "|".join(p.replace("\\", "/").strip().lower() for p in parts)
    digest = hashlib.sha256(f"{prefix}:{normalized}".encode()).hexdigest()[:12]
    return f"{prefix}_{digest}"


class Herramienta(_StrictModel):
    version: str
    commit: str


class ArchivoProyecto(_StrictModel):
    id: str
    ruta_relativa: str
    tipo: str
    estado: Literal["soportado", "no_soportado", "ilegible", "faltante"]
    tamano_bytes: int = Field(ge=0)
    sha256: str | None = None
    incluido_en_pjx: bool | None = None
    observaciones: str | None = None


class Proyecto(_StrictModel):
    nombre: str
    ruta: str
    archivos: list[ArchivoProyecto] = Field(default_factory=list)
    conteos_por_tipo: dict[str, int] = Field(default_factory=dict)


class CampoTabla(_StrictModel):
    nombre: str
    tipo: str
    longitud: int = Field(ge=0)
    decimales: int = Field(ge=0)
    nullable: bool
    sistema: bool = False


class Tabla(_StrictModel):
    id: str
    nombre: str
    ruta_relativa: str
    dbc: str | None = None
    registros_total: int = Field(ge=0)
    registros_legibles: int = Field(ge=0)
    registros_activos: int = Field(ge=0)
    registros_borrados: int = Field(ge=0)
    codepage_byte: str
    codepage_nombre: str
    tiene_memo: bool
    tiene_null_flags: bool
    pk_candidata: str | None = None
    campos: list[CampoTabla] = Field(default_factory=list)
    advertencias: list[str] = Field(default_factory=list)


class Vista(_StrictModel):
    id: str
    nombre: str
    dbc: str
    tablas_origen: list[str] = Field(default_factory=list)
    sql: str


class Relacion(_StrictModel):
    id: str
    dbc: str
    tabla_padre: str
    tabla_hija: str
    expresion_padre: str
    expresion_hija: str
    indice_padre: str | None = None
    indice_hija: str | None = None
    integridad_referencial: str | None = None


class Indice(_StrictModel):
    id: str
    nombre: str
    tabla: str
    archivo: str
    expresion: str
    tipo: Literal["primary", "candidate", "unique", "regular", "desconocido"]


class CodepageResumen(_StrictModel):
    codepage_byte: str
    codepage_nombre: str
    cantidad_tablas: int = Field(ge=0)
    asumido: bool


class StoredProcedure(_StrictModel):
    id: str
    nombre: str
    dbc: str
    loc: int = Field(ge=0)


class Datos(_StrictModel):
    tabla: list[Tabla] = Field(default_factory=list)
    vista: list[Vista] = Field(default_factory=list)
    relacion: list[Relacion] = Field(default_factory=list)
    indice: list[Indice] = Field(default_factory=list)
    codepages: list[CodepageResumen] = Field(default_factory=list)
    stored_procedures: list[StoredProcedure] = Field(default_factory=list)


class Ui(_StrictModel):
    formulario: list[dict[str, object]] = Field(default_factory=list)
    clase_visual: list[dict[str, object]] = Field(default_factory=list)
    control_por_tipo: dict[str, int] = Field(default_factory=dict)
    dataenvironment: list[dict[str, object]] = Field(default_factory=list)


class Reportes(_StrictModel):
    reporte: list[dict[str, object]] = Field(default_factory=list)
    expresion_riesgosa: list[dict[str, object]] = Field(default_factory=list)


class Prg(_StrictModel):
    id: str
    nombre: str
    ruta_relativa: str
    loc: int = Field(ge=0)
    procedimientos_count: int = Field(ge=0)
    funciones_count: int = Field(ge=0)
    clases_count: int = Field(ge=0)


class Procedimiento(_StrictModel):
    id: str
    nombre: str
    archivo: str
    linea_inicio: int = Field(ge=1)
    loc: int = Field(ge=0)


class Funcion(_StrictModel):
    id: str
    nombre: str
    archivo: str
    linea_inicio: int = Field(ge=1)
    loc: int = Field(ge=0)


class ClaseLogica(_StrictModel):
    id: str
    nombre: str
    clase_padre: str
    archivo: str
    metodos_count: int = Field(ge=0)
    loc: int = Field(ge=0)


class IncludeRef(_StrictModel):
    archivo_origen: str
    ruta_include: str
    resuelto: bool


class Llamada(_StrictModel):
    origen: str
    destino: str
    archivo: str
    linea: int = Field(ge=1)
    tipo: str


class Logica(_StrictModel):
    prg: list[Prg] = Field(default_factory=list)
    procedimiento: list[Procedimiento] = Field(default_factory=list)
    funcion: list[Funcion] = Field(default_factory=list)
    clase: list[ClaseLogica] = Field(default_factory=list)
    include: list[IncludeRef] = Field(default_factory=list)
    llamada: list[Llamada] = Field(default_factory=list)
    loc_total: int = Field(default=0, ge=0)


class Arista(_StrictModel):
    origen: str
    destino: str
    tipo: str


class Dependencias(_StrictModel):
    arista: list[Arista] = Field(default_factory=list)


class Hallazgo(_StrictModel):
    id: str
    severidad: Literal["alta", "media", "baja"]
    categoria: str
    archivo: str
    descripcion: str
    recomendacion: str


class Riesgos(_StrictModel):
    hallazgo: list[Hallazgo] = Field(default_factory=list)


class ArchivoNoSoportado(_StrictModel):
    ruta_relativa: str
    tipo: str
    motivo: str


class MotivoNoSoportado(_StrictModel):
    motivo: str
    cantidad: int = Field(ge=0)


class NoSoportado(_StrictModel):
    archivo: list[ArchivoNoSoportado] = Field(default_factory=list)
    motivo: list[MotivoNoSoportado] = Field(default_factory=list)


class RangoEstimacion(_StrictModel):
    bajo: float = Field(default=0.0, ge=0.0)
    esperado: float = Field(default=0.0, ge=0.0)
    alto: float = Field(default=0.0, ge=0.0)


class ModuloEstimacion(_StrictModel):
    nombre: str
    horas_bajo: float = Field(ge=0.0)
    horas_esperado: float = Field(ge=0.0)
    horas_alto: float = Field(ge=0.0)
    supuestos: list[str] = Field(default_factory=list)


class TotalEstimacion(_StrictModel):
    rango: RangoEstimacion = Field(default_factory=RangoEstimacion)
    supuestos: list[str] = Field(default_factory=list)
    confianza: Literal["baja", "media", "alta"] = "baja"
    calibrado: bool = False
    fecha_calibracion: str | None = None


class Estimacion(_StrictModel):
    modulo: list[ModuloEstimacion] = Field(default_factory=list)
    total: TotalEstimacion = Field(default_factory=TotalEstimacion)


class Cobertura(_StrictModel):
    archivos_total: int = Field(ge=0)
    archivos_clasificados: int = Field(ge=0)
    archivos_soportados: int = Field(ge=0)
    archivos_no_soportados: int = Field(ge=0)
    archivos_ilegibles: int = Field(ge=0)
    porcentaje: float = Field(ge=0.0, le=100.0)


class CodepageOverride(_StrictModel):
    archivo: str
    codepage_declarado: str
    codepage_aplicado: str
    registros_afectados: int = Field(ge=0)
    reemplazos_decodificacion: int = Field(ge=0)


class CampoNoMapeado(_StrictModel):
    tabla: str
    campo: str
    tipo_vfp: str
    motivo: str


class MemoBinario(_StrictModel):
    tabla: str
    campo: str
    registros_afectados: int = Field(ge=0)
    motivo: str


class Transformaciones(_StrictModel):
    codepage_override: list[CodepageOverride] = Field(default_factory=list)
    campo_no_mapeado: list[CampoNoMapeado] = Field(default_factory=list)
    memo_binario: list[MemoBinario] = Field(default_factory=list)


class InformeAnalisis(_StrictModel):
    """Modelo raíz conforme a specs/schemas/informe.schema.v1.json."""

    schema_version: Literal[1] = 1
    run_id: str
    generado_en: str
    herramienta: Herramienta
    proyecto: Proyecto
    datos: Datos = Field(default_factory=Datos)
    ui: Ui = Field(default_factory=Ui)
    reportes: Reportes = Field(default_factory=Reportes)
    logica: Logica = Field(default_factory=Logica)
    dependencias: Dependencias = Field(default_factory=Dependencias)
    riesgos: Riesgos = Field(default_factory=Riesgos)
    no_soportado: NoSoportado = Field(default_factory=NoSoportado)
    estimacion: Estimacion = Field(default_factory=Estimacion)
    cobertura: Cobertura
    transformaciones: Transformaciones = Field(default_factory=Transformaciones)

    def to_contract_dict(self) -> dict[str, object]:
        """Serializa el informe omitiendo campos opcionales en None cuando corresponde."""
        raw = self.model_dump(mode="json")
        # Conservar campos nullable del contrato (dbc, pk_candidata, fecha_calibracion)
        # y omitir opcionales no presentes en ArchivoProyecto / Relacion.
        for archivo in raw["proyecto"]["archivos"]:
            for opt in ("sha256", "incluido_en_pjx", "observaciones"):
                if archivo.get(opt) is None:
                    archivo.pop(opt, None)
        for rel in raw["datos"]["relacion"]:
            for opt in ("indice_padre", "indice_hija", "integridad_referencial"):
                if rel.get(opt) is None:
                    rel.pop(opt, None)
        return raw
