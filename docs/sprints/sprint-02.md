# Bitácora — Sprint 2

## Encabezado

| Campo | Valor |
|---|---|
| Sprint | 02 |
| Semana | 2026-12-19 |
| Objetivo | Analizador de datos (`.DBF`, `.FPT`, `.DBC`, `.DCT`): lector binario propio contrastado contra `dbfread`, modelos Pydantic v2, comando `vfpmig analyze --data-only` y reportes JSON/Markdown/CSV |
| Hito asociado | — (base de datos para M1 y M2) |
| Capacidad planificada | 14 h (Must según roadmap S2) |
| Capacidad real | Sesión asistida en rama `feat/sprint-2-data-analyzer` con commits atómicos |

## Alcance

| Nivel | Ítem | Estado |
|---|---|---|
| Must | Lector DBF propio: header, campos, registros, borrados (`0x2A`), `_NullFlags`, memo `.FPT`, codepages 850/1252 | hecho |
| Must | Lector DBC: tablas, campos, índices, relaciones persistentes, vistas, stored procedures | hecho |
| Must | Modelos Pydantic v2 + emisión de la sección `datos` validada contra `informe.schema.v1.json` | hecho |
| Must | Comando `vfpmig analyze --data-only` + reporte Markdown (`informe.md`) + `tablas.csv` + `corrida.json` | hecho |
| Must | ≥ 15 tests unitarios con fixtures + oráculo `dbfread` + test de determinismo (`AC-A-06`) | hecho (42 tests totales, +28 nuevos en S2) |
| Should | Detección de codepage por heurística cuando el header dice `0x00` | no (se aplica política `EC-A-04`: asumir `cp850` configurable + advertencia `encoding_asumido`) |
| Could | Inventario de expresiones `.CDX` | no (recortado según prioridad *Could*) |

## Horas reales

| Día | Horas | Qué se hizo | Bloqueos |
|---|---|---|---|
| Sáb (2026-12-19) | 0,95 h (21:54–22:50) | Instalación de Python 3.12 + Node.js LTS local, implementación modular (`codepages.py`, `fpt.py`, `dbf.py`, `dbc.py`, `models.py`, `data_analyzer.py`, `report.py`, `cli.py`), tests unitarios/contrato/determinismo y validación real sobre `E:\vfp\Samples\Tastrade\Data` | Python 3.12 y Node.js no estaban instalados en la máquina; resuelto con `winget`. `Tastrade` en VFP 9 solo incluye `Data/` + `Bitmaps/` (suficiente para S2, S5 y S6; falta app `.pjx`/`.prg`/`.scx` para S3–S4) |

## Demo (guion y resultado)

1. **Qué se muestra:**
   - Verificación completa `verify.ps1` (`ruff`, 42 tests con 89% cobertura, `tsc`, `eslint`).
   - Ejecución real de `vfpmig analyze "E:\vfp\Samples\Tastrade\Data" --data-only --run-id sprint2-tastrade`.
   - Artefactos generados: `informe.json` (válido contra `informe.schema.v1.json`), `informe.md`, `tablas.csv` y `corrida.json`.
2. **Comando o paso a paso:**
   - `powershell -ExecutionPolicy Bypass -File verify.ps1`
   - `.\.venv\Scripts\vfpmig.exe analyze "E:\vfp\Samples\Tastrade\Data" --data-only --run-id sprint2-tastrade`
3. **Resultado observado:**
   - `verify.ps1`: exit code `0` en `14.71 s` (42 passed, cobertura global **89%**: `codepages.py` 100%, `models.py` 99%, `dbc.py` 97%, `report.py` 96%, `cli.py` 93%, `fpt.py` 90%, `dbf.py` 83%, `data_analyzer.py` 74%).
   - `vfpmig analyze` sobre Tastrade `Data/`: **0.2034 s**, 0 warnings, **12 tablas DBF** (10 en `tastrade.dbc` + 2 libres), **27 índices**, **8 relaciones persistentes**, **13 vistas**, **33 stored procedures**, cobertura **55.88%** (19 archivos de datos soportados; 15 `.cdx`/`.dcx`/`.h` reportados explícitamente en `no_soportado`).
4. **Evidencia (ruta de artefacto / hash):**
   - Corrida `out/sprint2-tastrade/` (git-ignored):
     - `informe.json`: `dfbcaa67c31c0a1ba27aa0bbf2e052086a2abe2e427467978612b2cb61cb324e`
     - `informe.md`: `08b26f18517fa4bed2a83431e6e7ffbe60c7956ac383c9e67119ccfadd37a4d5`
     - `tablas.csv`: `5a679b10d643ed7a73545c6545cb65ace50b46413bafad111fc7bfa1a33dc587`

## Métricas

| Métrica | Valor |
|---|---|
| Must completado | 100% |
| Tests / cobertura | 42 passed / 89% global en `tooling/src/vfp_migrator` (≥ 83% en todos los módulos de parsing) |
| Warnings / no soportados | 0 warnings de `ruff`/`eslint`/`tsc`; 0 warnings de lectura sobre Tastrade `Data/` |
| Retrabajo (h) | 0 |
| Costo IA (USD) | N/A (harness IA inicia en S8) |
| Riesgos materializados | Tastrade de VFP 9 solo contiene `Data/` + `Bitmaps/` (sin `.pjx`/`.prg`/`.scx` para S3–S4) |

## Decisiones y desvíos

- **Decisiones confirmadas con el autor antes de implementar:**
  1. Separación modular en `codepages.py`, `fpt.py`, `dbf.py`, `dbc.py`, `data_analyzer.py` y `report.py`.
  2. Preservación exacta de texto sin `trim` silencioso, `Decimal` para `Y`/`N` (nunca `float`), fechas vacías a `None`, reemplazos de encoding contabilizados.
  3. Tolerancia a fallos (`NFR-A-03`): discrepancias de `record_count`, `.FPT` faltante/truncado y `.DBF` corruptos se registran sin abortar la corrida.
  4. Parser TLV tolerante para el campo binario `PROPERTY` de `.DBC` + extracción de `StoredProceduresSource`.
  5. Incorporación de `jinja2>=3.1` en `tooling/pyproject.toml` con plantilla `informe_datos.md.j2`.
- **Desvío respecto de la spec/plan:** ninguno en el alcance *Must*.
- **Se actualizó el registro de decisiones:** no fue necesario abrir decisiones nuevas (todas derivan de `PD-01`, `D-05` y `specs/01-spec-analizador.md`).

## Próximo sprint

- **Foco (Sprint 3):** Analizador de código (`.PJX` y `.PRG`): lector `.PJX`, parser `.PRG` (procedimientos, funciones, clases, métodos, `#INCLUDE`, LOC, llamadas), detección de features riesgosas (`SQLEXEC`, `&`, `EVALUATE`, COM, DLL, `CREATEOBJECT`), grafo de dependencias JSON y `vfpmig analyze --code-only`.
- **Riesgo principal:** conseguir el paquete completo de Tastrade con `.pjx`/`.prg`/`.scx`/`.frx` (o complementar con `E:\vfp\Samples\Solution` + fixtures sintéticos de `.prg`/`.pjx`).
- **Qué se recorta si no llega:** resolución de includes en rutas relativas (*Should*) y complejidad ciclomática simple (*Could*).
