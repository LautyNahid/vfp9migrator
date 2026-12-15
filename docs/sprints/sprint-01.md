# Bitácora — Sprint 1

## Encabezado

| Campo | Valor |
|---|---|
| Sprint | 01 |
| Semana | 2026-12-13 (sesión de arranque) |
| Objetivo | Fundaciones y contrato del informe (`informe.schema.v1.json`, esqueleto de monorepo, 3 fixtures DBF sintéticos, `verify.ps1`) |
| Hito asociado | — (base para M1) |
| Capacidad planificada | 12 h (Must según roadmap S1) |
| Capacidad real | Sesión orquestada en 3 roles (`data-contracts-architect`, `engine-engineer`, `qa-verifier`) |

## Alcance

| Nivel | Ítem | Estado |
|---|---|---|
| Must | Estructura de repo, `tooling/pyproject.toml`, `web/package.json`, `.gitignore`, `docker-compose.yml` | hecho |
| Must | Script `verify.ps1`: `ruff` + `pytest` + `tsc` + `eslint` (< 3 min) | hecho |
| Must | `specs/schemas/informe.schema.v1.json` + validador + `informe-ejemplo.json` | hecho |
| Must | 3 fixtures DBF sintéticos (`simple`, `memo_nulls` + `.fpt`, `deleted_cp850`) + `MANIFEST.json` con SHA-256 | hecho |
| Must | CLI `vfpmig` esqueleto con `--version` y subcomandos `analyze`, `migrate`, `translate`, `validate` | hecho |
| Must | Cerrar `PD-01` a `PD-06` en `specs/07-registro-decisiones.md` | hecho (`PD-01`, `PD-02`, `PD-03`, `PD-05`, `PD-06` confirmadas; `PD-04` permanece propuesta para S4 según roadmap) |
| Should | Captura preliminar de un DBF de Tastrade | no (insumo Tastrade aún no disponible; plan B R-01 con fixtures sintéticos) |

## Horas reales

| Día | Horas | Qué se hizo | Bloqueos |
|---|---|---|---|
| Dom (2026-12-13) | — (sesión asistida) | Definición de regla del proyecto, cierre de `PD-01..03/05/06`, contratos, fixtures, esqueleto `tooling/` + `web/`, suite de tests y `verify.ps1` | `docker` no instalado en la máquina (no requerido hasta S5–S6; `docker-compose.yml` validado por YAML) |

## Demo (guion y resultado)

1. **Qué se muestra:**
   - CLI `vfpmig --version` y subcomandos base.
   - Validación del contrato `specs/schemas/informe-ejemplo.json` contra `specs/schemas/informe.schema.v1.json`.
   - Lectura independiente con oráculo `dbfread` de los 3 fixtures sintéticos y verificación de hashes SHA-256.
   - Suite de verificación completa `verify.ps1`.
2. **Comando o paso a paso:**
   - `.\.venv\Scripts\vfpmig.exe --version`
   - `powershell -ExecutionPolicy Bypass -File verify.ps1`
   - `.\.venv\Scripts\python.exe -c "import yaml; data = yaml.safe_load(open('docker-compose.yml', encoding='utf-8')); print('services:', list(data.get('services', {}).keys()))"`
3. **Resultado observado:**
   - `vfpmig --version`: `vfpmig, version 0.1.0` (código 0).
   - `verify.ps1`: exit code `0` en `23.40 s`:
     - `ruff check tooling`: `All checks passed!`
     - `pytest tooling/tests --cov=vfp_migrator --cov-report=term-missing`: **14 passed** in 4.33 s, cobertura total **91%** (`cli.py` 95%, `schema.py` 87%).
     - `web`: `tsc --noEmit` OK, `eslint .` OK.
   - `docker-compose.yml`: sintaxis YAML válida (`services: ['postgres', 'adminer']`). No se ejecutó `docker compose up` porque Docker no está instalado aún en el entorno local.
4. **Evidencia (ruta de artefacto / hash / captura):**
   - `fixtures/simple/simple.dbf` (300 bytes): `d677759553607c98d26fd844d808eee6c846cac37a0799d53889dc40adfd6d0d`
   - `fixtures/memo_nulls/memo_nulls.dbf` (515 bytes): `c3692453bf8318f01cc94ed522fc3b7141c7fd391ea4f104f9edf8eb1138fbf4`
   - `fixtures/memo_nulls/memo_nulls.fpt` (768 bytes): `5d19bd8ae173ecf34358c9d0f6b28b127bdd335011872ef19397f92492fc7778`
   - `fixtures/deleted_cp850/deleted_cp850.dbf` (374 bytes): `c33ff494672c4c7a08d84a0ce6b7a3803c2431e1bbadce958a8766ff24564149`

## Métricas

| Métrica | Valor |
|---|---|
| Must completado | 100% |
| Tests / cobertura | 14 passed / 91% total en `tooling/src/vfp_migrator` (87% en `common/schema.py`, 95% en `cli.py`) |
| Warnings / no soportados | 0 warnings de ruff/eslint/tsc |
| Retrabajo (h) | 0 (1 ajuste menor en `tooling/pyproject.toml` por `readme = "../README.md"` fuera de `tooling/`) |
| Costo IA (USD) | N/A (harness IA inicia en S8) |
| Riesgos materializados | Docker pendiente de instalación (impacto nulo en S1–S4; necesario en S5–S6) |

## Decisiones y desvíos

- **Decisión tomada:** Se confirmaron `PD-01`, `PD-02`, `PD-03`, `PD-05` y `PD-06` en `specs/07-registro-decisiones.md` con fecha `2026-12-13`. Se mantuvo `PD-04` como `propuesta` para decidir en S4 según el registro.
- **Desvío respecto de la spec/plan:** No se ejecutó `docker compose up` en vivo por no estar instalado Docker en la máquina; se validó el archivo `docker-compose.yml` por parser YAML. En Windows PowerShell con política de ejecución restringida, `verify.ps1` invoca `npm.cmd` y se ejecuta con `-ExecutionPolicy Bypass`.
- **Se actualizó el registro de decisiones:** sí (`specs/07-registro-decisiones.md`).

## Próximo sprint

- **Foco (Sprint 2):** Analizador de datos (`.DBF`, `.FPT`, `.DBC`): lector binario propio contrastado contra `dbfread`, decodificación CP850/CP1252, `_NullFlags`, borrados lógicos, comando `vfpmig analyze --data-only` y reporte Markdown de datos.
- **Riesgo principal:** R-01 (disponibilidad de Tastrade completo) y casos borde binarios de `.DBC`/`.FPT`.
- **Qué se recorta si no llega:** Heurística de codepage cuando el header dice `0x00` (*Should*) e inventario `.CDX` (*Could*).
