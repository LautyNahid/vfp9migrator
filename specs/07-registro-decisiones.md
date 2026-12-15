# Registro de decisiones, supuestos y preguntas abiertas

| Campo | Valor |
|---|---|
| Versión | 1.0 |
| Fecha | 2026-12-11 |
| Estado | Decisiones ratificadas en la conversación de diseño del 2026-12-11 |

Este registro es la memoria del proyecto. Toda decisión tiene contexto, alternativas y consecuencias. Si algo no está acá, no está decidido.

**Estados:** `confirmada` (ratificada por el autor) · `propuesta` (default técnico, requiere aprobación antes de implementar) · `descartada` · `reemplazada`.

---

## 1. Decisiones confirmadas

| ID | Decisión | Alternativas consideradas | Consecuencia principal |
|---|---|---|---|
| D-01 | Motor de análisis y migración en **Python 3.12** | .NET, Node/TS | Mejor velocidad de desarrollo en solitario para parsing binario y ETL |
| D-02 | Front y app destino en **Node 20 + TypeScript + Next.js** | .NET, Django, SPA + API | UI moderna y CRUD rápido; segunda toolchain a mantener |
| D-03 | **PostgreSQL 16** como base destino | SQL Server, MySQL, SQLite | Tipos fuertes, `COPY`, constraints, `NOT VALID` |
| D-04 | Producto como **CLI + librería**, sin UI propia | UI web, servicio/API | Máxima velocidad y testeabilidad; la UI queda para otra fase |
| D-05 | Informes en **JSON + Markdown + CSV** | Solo JSON, HTML dashboard, Excel | Machine-readable + legible + presentable a pymes |
| D-06 | **Gemini Pro pago** como motor de IA, detrás de **adaptador de proveedor** | Local/gratis, mixto, otro proveedor | Calidad y contexto largo; se mide costo por migración; sin lock-in |
| D-07 | Traducción **spec-first** con **harness por etapas y gates humanos** | Prompts sueltos, agente autónomo | Control y auditabilidad; más lento que un agente libre |
| D-08 | Esquema destino **generado desde el DBC + overrides versionados** | Esquema fijo a mano, generado puro | Fidelidad por defecto y control donde importa |
| D-09 | Migrador produce **`schema.sql` + CSV + loader + reconciliación** | Carga directa sin artefactos | Auditabilidad y reproducibilidad; un paso más de operación |
| D-10 | Pruebas en **pirámide** con fixtures DBF + reconciliación + golden files | Solo e2e, property-based | Equilibrio entre velocidad y cobertura |
| D-11 | **Monorepo + `docker compose`**, demo local | Repos separados, deploy cloud | Simplicidad operativa; sin URL pública |
| D-12 | **12 sprints de 1 semana**, alcance must/should/could, colchón 30% | 6 × 2 semanas, mixto | Feedback semanal; exige recortes disciplinados |
| D-13 | Entregable: **herramienta interna sólida + demo** | Producto empaquetado | Sin instalador ni licenciamiento en esta etapa |
| D-14 | Caso de prueba **solo Tastrade**, *vertical slice* + **100% de tablas** | Cliente real, app completa | Alcance acotado y verificable |
| D-15 | **Paridad 1:1** en datos y cálculos (UI puede diferir) | Reinterpretación con mejor UX | Permite validación automática y métrica creíble |
| D-16 | **Golden files** capturados con VFP; suite final **offline** | Solo valores documentados | Evidencia fuerte; depende de conseguir VFP a tiempo |
| D-17 | Ahorro medido con **baseline manual cronometrado** de un subconjunto + extrapolación con tarifa | Solo métricas del proceso asistido | Dato defendible; duplica trabajo en una muestra chica |
| D-18 | **Exclusiones ratificadas**: auth/roles, multi-tenant, deploy productivo, binarios sin fuentes, ActiveX/COM/Report Writer avanzado, performance > 1M | — | Foco; el sistema debe degradar y reportar, no ignorar |
| D-19 | Cierre con **demo + informe técnico + pitch de negocio + paper** | Solo demo, solo paper | Triple entregable para empresa y presentación |
| D-20 | **Specs/docs en español**, código/commits en inglés; CLI en inglés | Todo español, todo inglés | Consistencia con el código y lectura para el negocio |
| D-21 | **ARCA / facturación electrónica fuera de alcance** | Diseño, integración CAE | Solo se menciona como motivación del nicho |
| D-22 | Estimación del analizador es **heurística con rango, supuestos y confianza**, calibrada post-baseline | Estimación puntual | Honestidad; requiere calibración y comunicación cuidadosa |
| D-23 | Tensor de medición: **costo de IA por pantalla** además de horas | Solo horas | Argumento de rentabilidad más completo |

---

## 2. Supuestos

| ID | Supuesto | Impacto si es falso | Validación |
|---|---|---|---|
| A-01 | Capacidad real ≥ 20 h/semana (piso) | Se recorta alcance (harness → pantalla 2 → reporte) | Bitácora de las primeras 2 semanas |
| A-02 | Se consigue VFP 9 SP2 y Tastrade en la semana 0–1 | Golden derivada, validación parcial declarada | Checklist semana 0 |
| A-03 | El tutor/empresa acepta Python + Node y el uso de IA paga | Re-planificación de S8–S10 o cambio de app destino | Acta de la semana 0 |
| A-04 | Hay presupuesto y cuota para Gemini Pro | Corridas grabadas, modelo Flash, demo con cache | Primera factura / límite de cuota |
| A-05 | El uso de Tastrade es interno y educativo, sin redistribución | Buscar sample alternativo o fixtures propios | Revisión de licencia |
| A-06 | El entorno de desarrollo es Windows con Docker Desktop | Golden capture requiere Windows + VFP | Verificación en S1 |
| A-07 | No aparece un cliente real con datos durante la pasantía | Se mantiene Tastrade; el pitch lo usa como caso | Revisión en S6 y S10 |
| A-08 | El equipo de la empresa no cambia los requisitos a mitad de camino | Se aplica P-09 y registro de cambios | Reunión semanal |

---

## 3. Decisiones propuestas (requieren aprobación antes de implementar)

| ID | Propuesta | Default | Aprueba en | Estado |
|---|---|---|---|---|
| PD-01 | Lector DBF propio + `dbfread` como oráculo en tests | Sí, propio | S1 | `confirmada (2026-12-13)` |
| PD-02 | Prisma con introspección para la web | Sí | S1 | `confirmada (2026-12-13)` |
| PD-03 | Next.js full-stack (sin API separada) | Sí | S1 | `confirmada (2026-12-13)` |
| PD-04 | Informe de cliente en Markdown + CSV (PDF más adelante) | Sí | S4 | `propuesta` |
| PD-05 | Gemini Pro para spec/generación, Flash para borradores | Sí | S8 | `confirmada (2026-12-13)` |
| PD-06 | Secretos en `.env` local, nunca en git | Sí | S1 | `confirmada (2026-12-13)` |
| PD-07 | Borrados lógicos se exportan a `<tabla>__deleted` (no se descartan) | Sí | S5 | `propuesta` |
| PD-08 | Sin PK declarada ⇒ `id` surrogate + `_legacy_recno` | Sí | S5 | `propuesta` |
| PD-09 | FK con huérfanos ⇒ `NOT VALID` + reporte | Sí | S5 | `propuesta` |
| PD-10 | Fechas vacías ⇒ `NULL` + conteo (sin columna de flag por defecto) | Sí | S5 | `propuesta` |
| PD-11 | `timestamp` sin zona para datetimes de VFP | Sí | S5 | `propuesta` |
| PD-12 | Factores de estimación v0 son hipótesis declaradas y se recalibran en S7 | Sí | S4 | `propuesta` |
| PD-13 | Nombres de tablas/columnas se preservan en `snake_case` sin traducir; renombre solo por override | Sí | S5 | `propuesta` |
| PD-14 | Suite de validación sin VFP; captura manual única y versionada | Sí | S7 | `propuesta` |

---

## 4. Preguntas abiertas

| ID | Pregunta | Dueño | Fecha límite | Estado |
|---|---|---|---|---|
| OQ-01 | ¿Cuál es la capacidad real semanal promedio? | Autor | Fin S2 | Abierta |
| OQ-02 | ¿El tutor exige .NET o acepta Python + Node? | Autor / tutor | Semana 0 | Abierta |
| OQ-03 | ¿Cuál es el presupuesto mensual de IA? | Empresa | S8 | Abierta |
| OQ-04 | ¿Se consigue Tastrade completo con datos de ejemplo? | Autor | Semana 0 | Abierta |
| OQ-05 | ¿El informe de cliente debe ser PDF o alcanza Markdown? | Tutor | S4 | Abierta |
| OQ-06 | ¿Hay repo remoto corporativo o se usa GitHub personal? | Empresa | S1 | Abierta |
| OQ-07 | ¿Se permite mostrar el pitch con nombre de la empresa? | Empresa | S12 | Abierta |
| OQ-08 | ¿Hay interés en un cliente real para fase 2? | Empresa | S10 | Abierta |

---

## 5. Decisiones descartadas (y por qué)

| ID | Descartada | Motivo |
|---|---|---|
| X-01 | App destino en .NET | Stack no impuesto; Python/Node dan más velocidad en solitario |
| X-02 | Django full-stack (mono-lenguaje) | El front moderno pesa en la demo y en el pitch; se eligió Next |
| X-03 | SQLite como base destino | No representa el destino real ni soporta el modelo de constraints |
| X-04 | UI web propia de la herramienta | Consume 2–3 semanas sin aportar al objetivo de migración |
| X-05 | Agente autónomo de auto-corrección | Impredecible y difícil de auditar en 3 meses |
| X-06 | Property-based testing | Valioso pero no entra; se anota para fase 2 |
| X-07 | Migración de .APP/.EXE | Requiere decompilación; fuera de alcance |
| X-08 | Integración ARCA/CAE | Fuera de alcance; Tastrade no tiene equivalente para validar |
| X-09 | Deploy cloud con URL pública | Riesgo y tiempo; demo local reproducible alcanza |

---

## 6. Plantilla para nuevas decisiones

```
### D-XX · Título
Fecha:
Estado: propuesta | confirmada | descartada
Contexto:
Decisión:
Alternativas:
Consecuencias:
Revisar en:
```

Regla: una decisión sin consecuencias escritas no está tomada; está improvisada.
