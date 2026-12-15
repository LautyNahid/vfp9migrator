# Roadmap de sprints

| Campo | Valor |
|---|---|
| Versión | 1.0 |
| Fecha | 2026-12-11 |
| Duración | 12 semanas · 12 sprints de 1 semana |
| Capacidad base de planificación | 20 h/semana (supuesto; si sube, se adelanta alcance, no se agrega) |
| Compromiso por sprint | ≤ 14 h (70%) + 6 h de colchón |
| Referencias | `05-plan-tecnico.md`, specs 01–04 |

---

## 1. Reglas del roadmap

1. **Cada viernes hay demo.** Si no hay algo que mostrar, el sprint falló y se registra la causa; no se estira.
2. **Alcance en tres niveles.** `Must` = sin esto no hay demo. `Should` = entra si hay tiempo. `Could` = solo si sobra. El colchón no se usa para adelantar `could`.
3. **Recorte ordenado.** Si la semana se cae: (1) `could`, (2) harness, (3) segunda pantalla, (4) reporte migrado. Nunca se recorta reconciliación, validación N1 ni documentación.
4. **Un riesgo con disparador activa plan B** (sección 7) sin renegociar todo el plan.
5. **Bitácora obligatoria.** `docs/sprints/sprint-NN.md` con: objetivo, hecho, no hecho, horas reales, decisiones, demo, próximo paso.
6. **No se agrega alcance.** Lo nuevo va al registro de decisiones como propuesta.

### Ritual semanal
| Día | Actividad | Duración |
|---|---|---|
| Lunes | Planificar el sprint, fijar must/should/could, actualizar tablero | 30 min |
| Miércoles | Checkpoint: ¿el must llega al viernes? Si no, recortar ya | 15 min |
| Viernes | Demo (guion escrito) + bitácora + tag `sprint-NN` | 45 min |

---

## 2. Capacidad

| Concepto | Horas |
|---|---|
| Capacidad nominal (12 × 20 h) | 240 h |
| Comprometida (70%) | 168 h |
| Colchón total | 72 h |
| Estimación de trabajo planificado | ~150 h |
| Reserva para imprevistos mayores | ~18 h |

Si la capacidad real es 30 h/semana, el excedente se usa en endurecer (tests, casos borde) y no en ampliar alcance. Si es 15 h/semana, se aplica el recorte de la sección 7 desde el sprint 1.

---

## 3. Vista general

| Sprint | Objetivo | Entregable demostrable | Hito |
|---|---|---|---|
| 0 | Insumos y permisos | Checklist firmado (VFP, Tastrade, Gemini) | — |
| 1 | Fundaciones y contrato del informe | Repo reproducible + schema v1 + fixtures | — |
| 2 | Analizador de datos | Informe de tablas/relaciones/índices de Tastrade | — |
| 3 | Analizador de código | Grafo de dependencias + riesgos | — |
| 4 | Analizador de UI/reportes + estimación | Informe completo + estimación en CSV | **M1** |
| 5 | Esquema destino | `schema.sql` aplicado en Postgres | — |
| 6 | Datos + reconciliación | Tastrade cargado + reconciliación OK | **M2** |
| 7 | Golden files + baseline manual | `golden/` + horas manuales medidas | — |
| 8 | Harness + pantalla 1 | Pantalla 1 funcionando + costo/tiempo medido | — |
| 9 | Pantalla 2 + lógica | Flujo maestro-detalle + cálculo con tests | **M3** |
| 10 | Reporte + validación | Suite de validación con matriz de casos | — |
| 11 | Endurecimiento + métricas | E2E reproducible + informe de ahorro | **M4** |
| 12 | Metodología + cierre | Runbook + pitch + demo final + `v1.0.0` | **M5** |

### Hitos
- **M1 — Analizador completo:** informe de Tastrade con datos, UI, reportes, dependencias, riesgos y estimación.
- **M2 — Datos migrados:** 100% de tablas en PostgreSQL con reconciliación sin diferencias no explicadas.
- **M3 — Slice funcional:** 2 pantallas + 1 cálculo + datos reales, con paridad validada.
- **M4 — Evidencia:** suite de validación + métricas de ahorro y costo.
- **M5 — Entrega:** metodología, pitch, paper y demo final.

---

## 4. Semana 0 (pre-sprint, sin compromiso de alcance)

**Objetivo:** eliminar los bloqueantes externos antes del sprint 1.

| Tarea | Resultado |
|---|---|
| Conseguir e instalar VFP 9 SP2 (licencia/medio) | IDE funcionando en Windows |
| Conseguir Tastrade (sample de VFP 9) | Proyecto abre y compila |
| Verificar cuentas: Gemini API, GitHub, Docker | Accesos operativos |
| Acordar con el tutor: stack (Python + Node), alcance, presupuesto IA | Aprobación escrita (mail o acta) |
| Definir horario semanal y sala de demo | Calendario |
| Crear repo y tablero | Repo remoto listo |

**Criterio de salida:** checklist en `docs/sprints/sprint-00.md` con estado por ítem. Si algo falla, se activa el plan B correspondiente (sección 7) y se arranca igual el sprint 1.

---

## 5. Sprints

### Sprint 1 — Fundaciones y contrato de datos
**Objetivo:** repo reproducible y contrato del informe congelado, para que todo lo demás se construya contra algo estable.
**Must (≤ 12 h):**
- Estructura de repo, `pyproject.toml`, `package.json`, `.gitignore`, `docker-compose.yml` (Postgres 16 + Adminer).
- Script `verify`: ruff + pytest + tsc + eslint; corre en < 3 min.
- `specs/schemas/informe.schema.v1.json` + validador + ejemplo válido.
- 3 fixtures DBF sintéticos: simple (C/N/D/L), con memo + nulls, con borrados + codepage 850.
- CLI esqueleto con `--version` y subcomandos vacíos.
- Cerrar PD-01 a PD-06 en el registro de decisiones.

**Should:** captura preliminar de un DBF de Tastrade si el insumo llegó.
**Entregable/demo:** `docker compose up`, `vfpmig --version`, validar `informe-ejemplo.json` contra el schema, tests verdes.
**Dependencias:** semana 0 (repo, Docker). **DoD:** CI local verde, schema v1 aprobado, fixtures con hash, bitácora.

---

### Sprint 2 — Analizador de datos (DBF/DBC)
**Objetivo:** inventario de datos confiable, base de todo el resto.
**Must (≤ 14 h):**
- Lector DBF: header, campos, registros, borrados, `_NullFlags`, memo `.FPT`, codepages 850/1252.
- Lector DBC: tablas, campos, índices, relaciones persistentes, vistas.
- Modelo Pydantic + emisión de la sección `datos` del informe.
- Comando `analyze --data-only` + reporte Markdown de datos.
- 15 tests unitarios con fixtures + test de determinismo.

**Should:** detección de codepage por heurística cuando el header dice 0.
**Could:** `.CDX` con expresiones (solo inventario).
**Entregable/demo:** `vfpmig analyze --data-only <tastrade>` → tabla por tabla con registros, campos, PK candidata, relaciones.
**Dependencias:** S1 (fixtures, schema). **DoD:** Tastrade sin crash, diferencias header/real informadas, cobertura declarada.
**Riesgo:** R-01 (sin Tastrade se demuestra con fixtures y se declara).

---

### Sprint 3 — Analizador de código (PRG/PJX)
**Objetivo:** entender la lógica y las dependencias, y detectar lo que no se puede migrar.
**Must (≤ 14 h):**
- Lector PJX: archivos incluidos, tipos, exclusiones.
- Parser PRG: procedimientos, funciones, clases, métodos, `#INCLUDE`, LOC, llamadas.
- Detección de features riesgosas (SQLEXEC, `&`, `EVALUATE`, COM, DLL, `CREATEOBJECT`).
- Grafo de dependencias JSON + top 10 por complejidad.

**Should:** resolución de includes en rutas relativas.
**Could:** conteo de complejidad ciclomática simple.
**Entregable/demo:** `analyze --code-only` → grafo navegable + riesgos por severidad.
**Dependencias:** S2 (modelo). **DoD:** ≥ 90% de PRG parseados; no resueltos listados; determinismo.
**Riesgo:** R-02.

---

### Sprint 4 — Analizador de UI y reportes + estimación v0 · **M1**
**Objetivo:** cerrar el informe completo que se le puede mostrar a un cliente.
**Must (≤ 14 h):**
- Lector SCX/VCX: árbol de objetos, controles, propiedades clave, métodos, dataenvironment.
- Lector FRX: bandas, expresiones, tablas/campos referenciados.
- Estimador v0 con rango, supuestos y confianza declarada.
- `informe.md` con resumen ejecutivo + `tablas.csv` + `estimacion.csv`.
- Revisión del informe con el tutor.

**Should:** inventario de menús/etiquetas.
**Could:** comparación de dos corridas y diff de cambios.
**Entregable/demo:** informe completo de Tastrade leído en 10 minutos por alguien no técnico.
**Dependencias:** S2, S3. **DoD:** 100% de archivos clasificados; estimación con rango; demo grabada.
**Hito M1.** Si no se alcanza: se recorta FRX a inventario y se mantiene SCX/VCX.

---

### Sprint 5 — Migrador: esquema
**Objetivo:** derivar un esquema PostgreSQL fiel y auditable.
**Must (≤ 14 h):**
- Mapping de tipos VFP → PostgreSQL + overrides YAML (renombres, descartes, tipos).
- Generación de `schema.sql`: tablas, PK, FK candidatas, cuarentenas, columnas de auditoría.
- PK desde índice candidato; surrogate si no existe.
- Aplicación en Postgres vacío + `mapping.effective.yaml`.

**Should:** detección de nombres reservados y colisiones.
**Could:** comentarios de columna con el nombre original.
**Entregable/demo:** `migrate schema` sobre Tastrade + `psql \dt` con todas las tablas.
**Dependencias:** S2. **DoD:** schema aplica sin errores; cada campo tiene mapeo o motivo; tests por tipo.

---

### Sprint 6 — Migrador: datos + reconciliación · **M2**
**Objetivo:** datos cargados y probados.
**Must (≤ 14 h):**
- Extracción CSV UTF-8 con policies de §6 de la spec 02 (fechas, memos, borrados, nulos).
- Loader transaccional idempotente (`COPY`).
- Reconciliación N1: conteos, sumas, nulos, huérfanos, hashes.
- `reconciliacion.md` legible + veredicto.

**Should:** modo `--upsert`.
**Could:** índices de rendimiento sugeridos.
**Entregable/demo:** base Tastrade cargada + reconciliación `OK`/`OK_CON_ADVERTENCIAS` con 0 diferencias no explicadas.
**Dependencias:** S5. **DoD:** 100% tablas; rerun idéntico; < 10 min; log de transformaciones.
**Hito M2.**

---

### Sprint 7 — Golden files + baseline manual (medición)
**Objetivo:** tener la verdad contra la cual validar y la línea base para medir el ahorro.
**Must (≤ 14 h):**
- Protocolo de captura escrito (`docs/metricas/protocolo.md`).
- Captura de goldens del slice: 2 cálculos, 1 validación, 1 flujo, 1 reporte (V-02…V-08).
- Dataset congelado con hash.
- **Baseline manual cronometrado:** 1 pantalla + 1 cálculo + 1 reporte, hechos a mano sin IA, con bitácora de horas, dudas y decisiones.

**Should:** segundo cálculo con variante (descuento).
**Could:** medir una pantalla "simple" y una "compleja".
**Entregable/demo:** `golden/` + tabla de horas manuales (con desglose) + lecciones que ajustan la estimación.
**Dependencias:** VFP + Tastrade (crítica), S6. **DoD:** goldens con procedencia; baseline auditado (fecha, tarea, criterio de terminado).
**Riesgo:** R-11. Si no hay VFP: goldens derivadas + baseline manual igual posible (sin comparar contra VFP).

---

### Sprint 8 — Harness + pantalla 1
**Objetivo:** demostrar que la IA acelera sin perder control.
**Must (≤ 14 h):**
- Harness por etapas con gates y `run.json`.
- Adaptador Gemini + cache + tope de costo + registro.
- `prompts/spec/v1.md`, `prompts/generate/v1.md`, `prompts/fix/v1.md`.
- App web base (Next + Prisma + Tailwind) consumiendo la base migrada.
- Pantalla 1: spec aprobada → código → test → gate.

**Should:** `context-pack` automático desde el informe.
**Could:** comparación de dos modelos.
**Entregable/demo:** pantalla 1 funcionando con datos reales + corrida registrada (tiempo, tokens, costo).
**Dependencias:** S6, S7. **DoD:** spec aprobada antes de generar; lint/typecheck verdes; ≤ 2 reintentos.
**Riesgo:** R-03, R-08. Si se cae: se recorta el harness a un solo prompt de generación y se mantiene la pantalla.

---

### Sprint 9 — Pantalla 2 + lógica de negocio · **M3**
**Objetivo:** cubrir el caso difícil (maestro-detalle + cálculo) y ajustar los prompts con evidencia.
**Must (≤ 14 h):**
- Pantalla 2 con grid maestro-detalle o validaciones complejas.
- 1 cálculo migrado con tests de paridad (golden).
- Prompts v2 con aprendizajes de S8.
- Registro de retrabajo y varianza.

**Should:** componente compartido entre pantallas.
**Could:** tercera pantalla.
**Entregable/demo:** flujo completo alta → cálculo → guardado → consulta, con totales correctos.
**Dependencias:** S8. **DoD:** tests de cálculo verdes; costo por pantalla; revisión de código.
**Hito M3.**

---

### Sprint 10 — Reporte + validación diferencial
**Objetivo:** cerrar la evidencia funcional.
**Must (≤ 14 h):**
- Reporte migrado como página de datos + totales.
- Runner `validate` + comparadores + tolerancias.
- Ejecución de V-01…V-08 + `informe-validacion.md`.
- Clasificación de diferencias.

**Should:** ejecución guiada de casos N4 en CI local.
**Could:** exportación CSV del reporte.
**Entregable/demo:** `vfpmig validate` → matriz verde con diferencias explicadas.
**Dependencias:** S7, S9. **DoD:** 100% de casos automáticos offline; 0 fails no explicados.
**Riesgo:** R-11. Si faltan goldens: se reduce la matriz y se declara cobertura.

---

### Sprint 11 — Endurecimiento + métricas · **M4**
**Objetivo:** que otro pueda correrlo y que los números se sostengan.
**Must (≤ 14 h):**
- Casos borde prioritarios del migrador (encoding mixto, memo binario, fechas inválidas, PK duplicada).
- Mensajes de error accionables.
- Script `demo` end-to-end desde cero.
- Informe de métricas: baseline vs asistido, horas, costo IA, cobertura, retrabajo, extrapolación con supuestos.

**Should:** perfilado de performance del analizador.
**Could:** comparación de prompts v1 vs v2.
**Entregable/demo:** pipeline completo en una máquina limpia + informe de ahorro con intervalos y supuestos.
**Dependencias:** S10. **DoD:** E2E < 30 min sin IA; números con fuente y fecha; revisión del tutor.
**Hito M4.**

---

### Sprint 12 — Metodología, pitch y cierre · **M5**
**Objetivo:** convertir el trabajo en un entregable que se pueda usar y vender.
**Must (≤ 14 h):**
- Runbook de metodología (`docs/metodologia/runbook.md`): pasos, plantillas, checklist, tiempos, costos.
- Guía de uso de la herramienta (README + ejemplos).
- Pitch de negocio: nicho, dolor, oferta, precios, competencia, riesgos, TAM estimado con fuentes.
- Informe técnico/paper (8–12 páginas) con método, resultados y limitaciones.
- Demo final ensayada (20 min) + limpieza de repo + tag `v1.0.0`.

**Should:** página de aterrizaje estática (1 hoja) para el pitch.
**Could:** video de 3 minutos.
**Entregable/demo:** presentación final completa, repo etiquetado, runbook probado por una persona ajena.
**Dependencias:** todo. **DoD:** prueba de humo del runbook; documentos revisados; changelog.
**Hito M5.**

---

## 6. Métricas por sprint

Se registran en `docs/sprints/sprint-NN.md`:

| Métrica | Cómo |
|---|---|
| Horas reales vs planificadas | Bitácora diaria |
| Must completado | % de ítems must |
| Artefactos generados | Conteo |
| Tests y cobertura | `verify` |
| Warnings / no soportados | Informe de corrida |
| Retrabajo | Reaperturas y causas |
| Costo IA (desde S8) | `run.json` |
| Riesgos materializados | Qué plan B se activó |

---

## 7. Disparadores y planes B

| Disparador | Cuándo se evalúa | Acción |
|---|---|---|
| No hay VFP 9 ni Tastrade | Fin de semana 0 y fin de S1 | Activar R-01: fixtures sintéticos, goldens derivadas, validación declarada parcial. Continuar el plan. |
| Tutor no acepta Python/Node | Fin de semana 0 | R-07: motor Python igual (entregable interno), app destino en el stack pedido; se re-planifica S8–S10. |
| SCX/VCX no parsean ≥ 80% | Fin de S4 | R-02: reducir a inventario + análisis manual asistido; el informe sigue siendo válido. |
| Must de S6 no llega (datos) | Fin de S6 | R-04: recortar harness completo; priorizar analizador + migrador + N1; el slice se reduce a 1 pantalla sin IA. |
| Baseline manual supera 20 h | Fin de S7 | Reducir el baseline a 1 pantalla; documentar la muestra chica. |
| Pantalla 1 no pasa el gate | Fin de S8 | R-03: congelar IA en esa pantalla, completar a mano y medir el híbrido; el paper reporta el caso real. |
| Capacidad semanal < 15 h | Cualquier lunes | Aplicar recorte: `could` → harness → segunda pantalla → reporte. Mantener M1, M2, M4. |
| Costo IA > presupuesto mensual | Cualquier corrida | Bajar a Flash para borradores; cache obligatoria; demo con corridas grabadas. |

---

## 8. Criterio de "terminado" del proyecto

El proyecto está terminado cuando:

1. `vfpmig` corre end-to-end sobre Tastrade en una máquina limpia con un comando.
2. Existe un informe de análisis completo y una estimación con supuestos.
3. El 100% de las tablas está migrado y reconciliado sin diferencias no explicadas.
4. El slice (2 pantallas + 1 cálculo + 1 reporte) funciona y pasa la suite de validación.
5. El informe final responde: cuánto tardó a mano, cuánto asistido, cuánto costó la IA y qué no se pudo migrar.
6. El runbook permite que otra persona repita el proceso.
7. Todo lo anterior está en `specs/` y `docs/`, versionado, con tag `v1.0.0`.
