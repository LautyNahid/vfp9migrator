# Bitácora — Sprint 3

## Encabezado

| Campo | Valor |
|---|---|
| Sprint | 03 |
| Semana | 2026-12-21 / 2026-12-22 |
| Objetivo | Analizador de código (`.PJX` y `.PRG`): lector `.PJX`/`.PJT`, parser `.PRG`, detección de features riesgosas (§6.1), grafo de dependencias `grafo-dependencias.json` + top 10 por complejidad y CLI `vfpmig analyze --code-only` |
| Hito asociado | — (base de código y dependencias para M1 en S4) |
| Capacidad planificada | 14 h (Must según roadmap S3) |
| Capacidad real | Sesión asistida en rama `feat/sprint-3-code-analyzer` |

## Alcance

| Nivel | Ítem | Estado |
|---|---|---|
| Must | Lector `.PJX` (+ `.PJT`) reutilizando `DbfReader`: cabecera, archivos incluidos, tipos, exclusiones, `MAINPROG` y detección de archivos faltantes (`EC-A-09`) | hecho |
| Must | Parser `.PRG`: procedimientos, funciones, clases (`DEFINE CLASS`), métodos, `#INCLUDE`, LOC efectivas, continuaciones `;`, comentarios, llamadas | hecho |
| Must | Detección de features riesgosas (`SQLEXEC`/ODBC, `CREATEOBJECT` COM/ActiveX, `DECLARE ... IN ... DLL`, macros `&` según `EC-A-11`, `EVALUATE`/`EXECSCRIPT`) | hecho |
| Must | Grafo de dependencias JSON (`grafo-dependencias.json`) + Top 10 por complejidad + `vfpmig analyze --code-only` y modo combinado `--data-only --code-only` / `--full` | hecho |
| Must | Tests unitarios, de contrato y de determinismo (`AC-A-06`) + fixture sintético `fixtures/code_sample/` | hecho (52 tests totales, +10 nuevos en S3) |
| Should | Resolución de `#INCLUDE` en rutas relativas (`EC-A-10`) | hecho |
| Could | Conteo de complejidad ciclomática simple alimentando el Top 10 | hecho |

## Horas reales

| Día | Horas | Qué se hizo | Bloqueos |
|---|---|---|---|
| Lun–Mar (2026-12-21/22) | — (registrar en `docs/metricas/registro-horas.md`) | Commit de documentación pendiente en `develop`, diseño e implementación modular (`models.py`, `fpt.py`, `pjx.py`, `prg.py`, `graph.py`, `project_analyzer.py`, `data_analyzer.py`, `report.py`, `cli.py`), generación de `fixtures/code_sample/`, tests unitarios y de determinismo, verificación completa con `verify.ps1` | Ninguno. Para demostración sobre código real de VFP 9 se puede ejecutar adicionalmente contra `E:\vfp\Samples\Solution` si está disponible en disco |

## Demo (guion y resultado)

1. **Qué se muestra:**
   - Verificación completa `verify.ps1` (`ruff`, 52 tests con 91% cobertura global, `tsc`, `eslint`).
   - Ejecución de `vfpmig analyze fixtures/code_sample --code-only --run-id sprint3-code-sample`.
   - Artefactos generados: `informe.json` (válido contra `informe.schema.v1.json`), `informe.md`, `grafo-dependencias.json` (nodos, aristas y Top 10 por complejidad), `tablas.csv` y `corrida.json`.
2. **Comando o paso a paso:**
   - `powershell -ExecutionPolicy Bypass -File verify.ps1`
   - `.\.venv\Scripts\vfpmig.exe analyze fixtures/code_sample --code-only --run-id sprint3-code-sample`
3. **Resultado observado:**
   - `verify.ps1`: exit code `0` en `22.96 s` (52 passed, cobertura global **91%**: `graph.py` 97%, `prg.py` 95%, `pjx.py` 92%, `project_analyzer.py` 82%, `data_analyzer.py` 100%, `models.py` 99%, `report.py` 96%, `cli.py` 91%).
   - `vfpmig analyze fixtures/code_sample --code-only`: **0.1003 s**, **3 PRGs (50 LOC)**, **2 procedimientos**, **2 funciones**, **1 clase (2 métodos)**, **10 nodos / 13 aristas**, **7 riesgos** (Alta: 4, Media: 2, Baja: 1), cobertura **85.71%** (6/7 archivos soportados; 1 archivo faltante `progs/missing_module.prg` reportado según `EC-A-09`).
4. **Evidencia (ruta de artefacto / hash):**
   - Corrida `out/sprint3-code-sample/` (git-ignored):
     - `informe.json`: `4c7795cef5678863830c03c1a5b0b2ea2a70a9429e88e9c0372965742322de03`
     - `informe.md`: `c95cb33a84cfeddea84dc79c19a06980c8bf513154f42812a2c730820969128a`
     - `grafo-dependencias.json`: `079f7ed60271a667178ed2be758a469f6a6ba7d4d15a94463bca208acfe30986`
     - `tablas.csv`: `d9bde0ce8aad447f9c1294749ce363350f1d82f970a42cb46c983d90de05b8f8`

## Métricas

| Métrica | Valor |
|---|---|
| Must completado | 100% (más *Should* y *Could* incluidos) |
| Tests / cobertura | 52 passed / 91% global en `tooling/src/vfp_migrator` (≥ 92% en `pjx.py`, `prg.py` y `graph.py`) |
| Warnings / no soportados | 0 errores en `ruff`/`eslint`/`tsc`; 0 warnings de lectura en `code_sample` |
| Retrabajo (h) | 0 |
| Costo IA (USD) | N/A (harness IA inicia en S8) |
| Riesgos materializados | Ninguno nuevo (se mantiene la nota de S2 sobre Tastrade sin `.pjx`/`.prg`, mitigada con `fixtures/code_sample/`) |

## Decisiones y desvíos

- **Decisiones aprobadas antes de implementar (`D-S3-1` a `D-S3-7`):**
  1. Reutilización de `DbfReader` para `.PJX`/`.PJT` y extensión del mapa de memos en `fpt.py` (dejando listas también las extensiones `.sct`/`.vct`/`.frt`/`.mnt`/`.lbt` de Sprint 4).
  2. Parser `.PRG` léxico/por líneas tolerante con stripping de comentarios (`*`, `NOTE`, `&&`), enmascaramiento de literales de texto y unión de continuaciones `;`.
  3. Cascada de encoding UTF-8 → `cp1252` (con override `--encoding` y registro de reemplazos).
  4. Orquestador unificado `project_analyzer.py` manteniendo `data_analyzer.py` como fachada retrocompatible.
  5. Emisión de `grafo-dependencias.json` (`schema_version: 1`) con fórmula explícita de `complejidad_score` y Top 10 determinista, sin alterar `informe.schema.v1.json`.
  6. Inclusión de resolución de `#INCLUDE` relativos (*Should*) y complejidad ciclomática simple (*Could*).
- **Desvío respecto de la spec/plan:** ninguno.

## Próximo sprint

- **Foco (Sprint 4 · Hito M1):** Analizador de UI y reportes (`.SCX`, `.VCX`, `.FRX`), estimador v0 con rango/supuestos/confianza (`estimacion.csv`), `informe.md` ejecutivo completo y revisión con el tutor.
- **Riesgo principal:** R-02 (parsing de propiedades y métodos en `.SCX`/`.VCX`/`.FRX`); se reutilizará `DbfReader` + `fpt.py` ya preparado para `.sct`/`.vct`/`.frt`.
- **Qué se recorta si no llega:** inventario de menús/etiquetas (*Should*) y diff entre dos corridas (*Could*); ante contingencia mayor, recortar `.FRX` a inventario manteniendo `.SCX`/`.VCX`.
