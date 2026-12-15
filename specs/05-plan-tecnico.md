# Plan técnico

| Campo | Valor |
|---|---|
| Versión | 1.0 |
| Fecha | 2026-12-11 |
| Estado | Aprobado (con decisiones abiertas marcadas) |
| Referencias | `00-constitucion.md`, specs 01–04, `06-roadmap-sprints.md`, `07-registro-decisiones.md` |

---

## 1. Resumen

El sistema se compone de un **motor en Python** (analizador, migrador, harness de IA, validador) que produce artefactos en disco, una **base PostgreSQL** que recibe los datos migrados y una **app web en Next.js** que consume esa base y representa el *vertical slice* de Tastrade.

La regla de diseño es: **el motor no depende de la web y la web no depende del motor**. Se comunican por la base de datos y por artefactos versionados. Eso permite demostrar el analizador y el migrador sin la app, y permite reemplazar la app sin tocar el motor.

---

## 2. Arquitectura

```
┌──────────────────────────────┐        ┌──────────────────────────────┐
│  FUENTE VFP (solo lectura)    │        │  OPERADOR (CLI)              │
│  .PJX .PRG .SCX .VCX .FRX     │        │  vfpmig analyze|migrate|...   │
│  .DBC .DBF .FPT .CDX          │        └──────────────┬───────────────┘
└──────────────┬───────────────┘                       │
               │                                       ▼
               │                    ┌──────────────────────────────────┐
               │                    │  tooling/ (Python 3.12)          │
               │                    │  ┌────────────┐ ┌─────────────┐  │
               └───────────────────►│  │ analyzer   │ │ migrator    │  │
                                    │  └─────┬──────┘ └──────┬──────┘  │
                                    │        │               │         │
                                    │  ┌─────▼──────┐  ┌─────▼──────┐  │
                                    │  │ harness IA │  │ validator  │  │
                                    │  └─────┬──────┘  └─────┬──────┘  │
                                    └────────┼───────────────┼─────────┘
                                             │               │
                        ┌────────────────────▼───┐   ┌───────▼──────────┐
                        │ Gemini (adaptador)     │   │ PostgreSQL 16    │
                        │ + cache + costo        │   │ (docker compose) │
                        └────────────────────────┘   └───────┬──────────┘
                                                             │
                                              ┌──────────────▼───────────┐
                                              │ web/ (Next.js + TS)      │
                                              │ 2 pantallas + 1 reporte  │
                                              └──────────────────────────┘

Artefactos: out/<run-id>/{informe.json, ...} · runs/<run-id>/ · golden/ · data/*.csv
```

### 2.1 Componentes

| Componente | Responsabilidad | No hace |
|---|---|---|
| `analyzer` | Leer binarios y fuentes VFP, inventariar, graficar dependencias, estimar | No ejecuta código VFP, no modifica origen |
| `migrator` | Derivar esquema, extraer datos, cargar, reconciliar | No sincroniza, no limpia datos de negocio |
| `harness` | Orquestar etapas con IA, gates, costo, cache | No genera sin spec aprobada, no decide solo |
| `validator` | Ejecutar golden files, comparar, informar | No captura golden automáticamente desde VFP |
| `web` | UI del slice, consume Postgres | No conoce VFP, no contiene lógica de migración |
| `common` | Modelos, logging, hashing, schemas, config | — |

### 2.2 Flujo end-to-end

1. `analyze` → informe + grafo + estimación.
2. `migrate schema` → `schema.sql` + overrides.
3. `migrate data --load` → CSV + base cargada.
4. `migrate reconcile` → evidencia N1.
5. `translate` → specs + código del slice (con gates).
6. `validate` → evidencia N2–N5.
7. Informe final de métricas (manual vs asistido + costo IA).

Cada paso es idempotente y puede correrse solo. El pipeline completo se ejecuta con un comando de demo (`demo.ps1` / `demo.sh`).

---

## 3. Stack y justificación

| Capa | Elección | Por qué | Alternativa descartada |
|---|---|---|---|
| Lenguaje del motor | Python 3.12 | Mejor relación velocidad/ecosistema para parsing binario, ETL y prototipado de IA en solitario; `pytest` y `pydantic` maduros | .NET (más ceremonía para este alcance), Node (peor para binarios/ETL) |
| CLI | Click | Simple, estable, testeable, sin magia | Typer (ok, pero agrega dependencia), argparse (más verboso) |
| Modelos de datos | Pydantic v2 | Validación + serialización JSON con contrato explícito | dataclasses (sin validación) |
| DBF | Lector propio + `dbfread` como oráculo en tests | Control total de casos raros; el oráculo detecta errores propios | Solo `dbfread` (no cubre VFP/nulls/memos como se necesita) |
| Carga a PostgreSQL | `psycopg` 3 + `COPY` | Rápido, transaccional, sin ORM innecesario | SQLAlchemy (peso extra sin beneficio) |
| Reportes | Jinja2 | Plantillas Markdown/HTML simples | Motores de PDF (fuera de alcance) |
| IA | SDK oficial de Gemini detrás de adaptador | Mejor calidad/costo para código; contexto largo; ya decidido | Local (calidad insuficiente), otro proveedor (adaptador lo permite) |
| Front | Next.js 15 (App Router) + TypeScript + Tailwind + shadcn/ui | CRUD rápido, server actions, ecosistema; demo creíble | SPA con Vite + API aparte (más piezas), Django (mono-lenguaje descartado) |
| Acceso a datos web | Prisma (introspección del esquema migrado) | Tipos generados desde la base real; menos código manual | Drizzle (bueno, más decisiones), SQL crudo (más trabajo) |
| Base | PostgreSQL 16 | Tipos fuertes (`numeric`, `timestamp`), `COPY`, constraints, `NOT VALID`, JSONB para auditoría | SQLite (no representa el destino real), MySQL (sin ventaja) |
| Empaquetado local | Docker Compose (Postgres + Adminer) + toolchain nativo | Reproducible sin administrar servicios | Kubernetes/SaaS (fuera de alcance) |

### 3.1 Decisiones de diseño propuestas (revisar en S1)
- **Lector DBF propio** en vez de librería: implica ~2 días extra, pero elimina el riesgo de no poder leer casos raros. *Propuesta: sí, con oráculo en tests.*
- **Prisma con introspección**: el esquema lo define el migrador, no el ORM. *Propuesta: sí.*
- **Sin ORM en el motor**: SQL/COPY directo. *Propuesta: sí.*

---

## 4. Estructura del repositorio

```
pps/
├─ specs/                      # fuente de verdad SDD (este directorio)
│  ├─ 00-constitucion.md
│  ├─ 01-spec-analizador.md
│  ├─ 02-spec-migrador-datos.md
│  ├─ 03-spec-traduccion-ia.md
│  ├─ 04-spec-validacion.md
│  ├─ 05-plan-tecnico.md
│  ├─ 06-roadmap-sprints.md
│  ├─ 07-registro-decisiones.md
│  └─ schemas/                 # JSON Schemas de los artefactos (se crea en S1)
├─ tooling/
│  ├─ pyproject.toml
│  ├─ src/vfp_migrator/
│  │  ├─ common/               # modelos, logging, hashing, config
│  │  ├─ analyzer/             # dbf, dbc, pjx, prg, scx, vcx, frx, graph, estimate
│  │  ├─ migrator/             # mapping, schema, extract, load, reconcile
│  │  ├─ harness/              # stages, providers, prompts, cost, gates
│  │  └─ validator/            # golden, compare, report
│  └─ tests/                   # unit + integration (fixtures)
├─ prompts/                    # plantillas versionadas (v1, v2...)
├─ web/                        # Next.js (app router, prisma, components)
├─ fixtures/                   # DBF sintéticos + extractos chicos de Tastrade
├─ golden/                     # casos de validación capturados en VFP
├─ docs/
│  ├─ README.md
│  ├─ metricas/                # baseline, asistido, plantilla
│  ├─ sprints/                 # bitácora y demo de cada sprint
│  └─ metodologia/             # runbook final (S12)
├─ out/                        # artefactos generados (git-ignored)
├─ runs/                       # corridas del harness (git-ignored)
├─ docker-compose.yml
└─ README.md
```

Regla: `specs/` es fuente de verdad; `docs/` es evidencia y guía de uso. Nada de decisiones solo en la cabeza o en un chat.

---

## 5. Contratos entre componentes

| Contrato | Formato | Versionado | Consumidor |
|---|---|---|---|
| Informe del analizador | JSON Schema `informe.schema.v1.json` | `schema_version` | harness, validator, personas |
| Mapeo efectivo | YAML | git + hash en informe | migrator, auditoría |
| Reconciliación | JSON + Markdown | git | validator, cliente |
| Context pack | Markdown + manifest JSON | `run_id` | harness |
| Spec de pantalla | Markdown con secciones fijas | git | humano, generación |
| Golden file | JSON | git + hash de dataset | validator |
| Resultados de validación | JSON + Markdown | `run_id` | informe final |

Cambiar un contrato es un cambio MAJOR de spec y requiere actualizar consumidores y tests.

---

## 6. Testing

| Nivel | Qué cubre | Herramienta | Dónde |
|---|---|---|---|
| Unit | Decodificación de headers, campos, memo, codepages, mapeo de tipos, parser PRG, comparadores | pytest | `tooling/tests/unit` |
| Integración | DBF fixture → CSV → Postgres → reconciliación; lector propio vs `dbfread` | pytest + testcontainers o compose | `tooling/tests/integration` |
| Contrato | JSON contra schema; adaptador de IA contra cassettes | pytest + jsonschema | `tooling/tests/contract` |
| Determinismo | Dos corridas ⇒ mismo hash | pytest | `tooling/tests/determinism` |
| E2E | Analizar → migrar → validar sobre Tastrade/fixtures | script de demo + suite | `tooling/tests/e2e` |
| Web | Componentes y flujos del slice | Vitest/Playwright (mínimo) | `web/` |

Reglas:
- La suite nunca llama a Gemini: usa cassettes grabadas.
- Los fixtures son chicos (< 1 MB), sintéticos y versionados, con hash.
- Todo bug encontrado genera un test de regresión con su `EC-xx`.
- Cobertura mínima según constitución §4.3.

---

## 7. Entornos y tooling

| Entorno | Uso | Requisitos |
|---|---|---|
| Dev (Windows 11) | Desarrollo, captura de golden, demo | Python 3.12, Node 20, Docker Desktop, VFP 9 (solo para captura) |
| CI local | `verify` antes de cada commit | ruff, pytest, mypy (opcional), eslint, tsc |
| Contenedor | Postgres 16 + Adminer | `docker compose up -d` |
| Máquina limpia | Prueba de reproducibilidad | Docker + Python + Node |

Comandos previstos: `verify` (lint + tests + typecheck), `demo` (pipeline completo sobre fixtures), `golden:check` (validación de integridad de goldens).

CI remoto (GitHub Actions) es *could*: el criterio es que `verify` corra local en < 3 min.

---

## 8. Performance

| Operación | Objetivo | Medición |
|---|---|---|
| Análisis completo de Tastrade | ≤ 60 s | `corrida.json` |
| Migración de datos (extracción + carga) | ≤ 10 min | log de etapas |
| Reconciliación | ≤ 2 min | log |
| Validación del slice | ≤ 3 min | resultados |
| Web (pantalla con grid de 1.000 filas) | ≤ 2 s en local | medición manual |

Sin objetivos de carga ni concurrencia (fuera de alcance).

---

## 9. Seguridad y privacidad

- Claves de API solo por variable de entorno; nunca en git ni en logs.
- `.gitignore`: `out/`, `runs/`, `*.env`, datos de clientes, binarios de VFP.
- El analizador no abre red; el harness sí, pero solo envía el `context-pack` (anonimizado si hay datos reales).
- Principio de mínimo privilegio en la base: el loader usa un usuario con permisos solo sobre el esquema de migración.
- Los informes no incluyen contenido de datos personales salvo conteos y muestras anonimizadas.
- Riesgo legal: VFP está discontinuado; el uso de Tastrade es interno y educativo. No se redistribuyen binarios de Microsoft.

---

## 10. Observabilidad

- Logs estructurados (JSON lines) con `run_id`, etapa, archivo, duración, warnings.
- Códigos de salida: `0` ok con advertencias, `1` error de negocio/configuración, `2` error de infraestructura, `3` error de validación.
- Cada corrida deja `corrida.json` con versión, commit, hashes de entrada y duración.
- Métricas de costo de IA siempre presentes cuando se usa el proveedor.

---

## 11. Riesgos técnicos

Probabilidad (P) e impacto (I): A alta, M media, B baja.

| ID | Riesgo | P | I | Mitigación | Plan B |
|---|---|---|---|---|---|
| R-01 | No conseguir VFP 9 / Tastrade | A | A | Gestionar en semana 0; fixtures sintéticos desde S1 | Golden derivada + validación parcial declarada |
| R-02 | Parsing de SCX/VCX/FRX incompleto | A | A | Parser tolerante, cobertura declarada, priorizar Tastrade | Inventario por archivo + análisis manual asistido |
| R-03 | Calidad de traducción IA insuficiente | M | A | Spec-first, pantalla piloto, gates, prompts versionados | Recortar a 1 pantalla y lógica; el valor está en el motor |
| R-04 | Tiempo insuficiente | A | A | Colchón 30%, must/should/could, recorte ordenado | Entregable mínimo: analizador + migrador + validación N1 |
| R-05 | Codepages ambiguos | M | M | Override + detector + conteo de sustituciones | Migrar texto como bytes y documentar |
| R-06 | Claves duplicadas/huérfanas | M | M | Cuarentena, PK surrogate, FK `NOT VALID` | Dejar integridad como tarea del cliente, documentada |
| R-07 | Stack no aceptado por el tutor | M | A | Gate en semana 1; demo temprana del valor | Motor en Python igual; app destino en el stack que pidan |
| R-08 | Costo/cuota de Gemini | B | M | Tope por corrida, cache, modelo flash para borradores | Bajar a modelos gratuitos solo para demo |
| R-09 | Licencias/uso de Tastrade | M | B | Uso interno, sin redistribución | Fixtures propios |
| R-10 | Estimación poco creíble | A | M | Rangos, supuestos, calibración post-baseline | Presentar la estimación como "orden de magnitud" |
| R-11 | Captura de golden depende de Windows+VFP | A | M | Congelar goldens en S7 | Goldens derivadas + casos guiados |
| R-12 | Deriva de alcance en la UI | M | M | Slice fijo, sin auth/diseño | Congelar pantallas en S8 |

Los riesgos R-01, R-02, R-04 y R-07 tienen **disparadores** definidos en el roadmap: si ocurren, se ejecuta el plan B sin renegociar todo el proyecto.

---

## 12. Decisiones abiertas (a resolver en S1)

| ID | Decisión | Opciones | Default propuesto |
|---|---|---|---|
| PD-01 | Lector DBF propio vs librería | propio / `dbfread` / híbrido | propio + oráculo |
| PD-02 | ORM del front | Prisma / Drizzle / SQL | Prisma introspección |
| PD-03 | Estructura de la app web | Next full-stack / SPA + API | Next full-stack |
| PD-04 | Formato de informe para cliente | Markdown / PDF | Markdown + CSV (PDF luego) |
| PD-05 | Modelo Gemini por etapa | Pro / Flash | Pro para spec y generación, Flash para borradores |
| PD-06 | Gestión de secretos en demo | `.env` local | `.env` local, nunca en git |

Cada una se cierra con una entrada en `07-registro-decisiones.md` antes de implementar.

---

## 13. Limitaciones conocidas (declaradas)

- La estimación es heurística y depende de una calibración con una sola muestra.
- El parsing de FRX/SCX cubre lo que usa Tastrade, no todo VFP.
- El slice no valida toda la app: valida el camino crítico.
- La comparación de reportes es de datos, no de layout.
- El costo de IA depende del precio del proveedor al momento de la corrida.
- El sistema no es multi-usuario ni apto para producción sin auth y hardening.
