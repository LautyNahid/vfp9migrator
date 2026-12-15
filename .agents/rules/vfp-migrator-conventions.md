---
trigger: always_on
description: Convenciones, principios constitucionales (P-01 a P-10), política de datos VFP→PostgreSQL y reglas de calidad de vfp-migrator.
---

# Reglas del proyecto — `vfp-migrator`

Estas reglas derivan de `specs/00-constitucion.md` y aplican a todo el repositorio.

## 1. Jerarquía y gobernanza
- Orden de precedencia ante conflictos: **constitución (`specs/00-constitucion.md`) > spec del componente (`specs/01..04`) > plan técnico (`specs/05`) > roadmap (`specs/06`) > código**.
- **Spec antes que código (P-05):** si al implementar se descubre que una spec está mal o incompleta, corregir la spec primero.
- **Alcance protegido (P-09):** no agregar funcionalidades fuera de alcance. Toda propuesta nueva se registra como `PD-xx` (`estado: propuesta`) en `specs/07-registro-decisiones.md`.

## 2. Principios obligatorios
- **Evidencia antes que confianza (P-01):** toda transformación o migración de datos debe emitir informe de reconciliación/validación con conteos y diferencias.
- **Nada se pierde en silencio (P-02):** prohibido `except: pass` o fallbacks mudos. Todo descarte, reemplazo de encoding, campo no mapeado o archivo ilegible se registra con causa y conteo en `transformaciones` / `no_soportado`.
- **Reproducibilidad (P-03):** salidas deterministas (orden estable, IDs derivados de ruta relativa + nombre, dos corridas ⇒ mismo hash salvo campos volátiles declarados).
- **Humano en el loop para IA (P-04):** ningún código generado por IA entra a la app sin spec aprobada (`spec.aprobada.md`), gates registrados en `run.json` y tests verdes.
- **Solo lectura en el origen:** el analizador y el migrador nunca modifican archivos VFP de entrada.
- **Métrica honesta (P-07):** todo número reportado incluye fuente, fecha, método y supuestos; prohibido publicar estimaciones puntuales sin rango.

## 3. Arquitectura y stack
- **Desacoplamiento estricto:** `tooling/` (Python) no depende de `web/` (Next.js) y `web/` no depende de `tooling/`. Se comunican únicamente por PostgreSQL y artefactos versionados.
- **`tooling/` (Python 3.12):** CLI con `Click`, modelos `Pydantic v2`, lector DBF propio (`dbfread` solo como oráculo en tests), carga a PostgreSQL 16 con `psycopg` 3 + `COPY` (sin ORM), reportes con `Jinja2`, IA (Gemini) detrás de adaptador con cache y tope de costo.
- **`web/` (Node 20 + TypeScript):** Next.js (App Router) + Tailwind + shadcn/ui + Prisma (introspección del esquema generado por el migrador).
- **Infraestructura:** solo `docker compose` local (PostgreSQL 16 + Adminer). Sin servicios administrados ni deploy cloud.

## 4. Idioma, formato y Git
- **Español:** specs, documentación, informes (`informe.md`, `reconciliacion.md`) y mensajes de cara al usuario.
- **Inglés:** código fuente, identificadores (`snake_case`), subcomandos/flags CLI (`analyze`, `migrate`, `translate`, `validate`), ramas (`feat/...`, `fix/...`, `docs/...`, `spec/...`) y Conventional Commits (`feat(analyzer): ...`).
- **Archivos:** UTF-8 sin BOM, saltos de línea LF. Metadatos en ISO 8601 UTC. CSV en RFC 4180 con encabezado. JSON con `schema_version` en la raíz.
- **Prompts:** versionados en `prompts/<etapa>/vN.md`. Nunca editar una versión publicada; crear `v(N+1).md`.
- **Artefactos grandes (`out/`, `runs/`):** nunca versionar en git; los fixtures chicos sí.

## 5. Política de datos VFP → PostgreSQL
- **Dinero (`Y`, `N` monetario):** `numeric(19,4)` o `numeric(w,d)`. **Nunca `float`**.
- **Texto (`C`, `V`):** preservar contenido exacto sin `trim` silencioso; contar espacios finales como diagnóstico. Salida siempre UTF-8.
- **Fechas vacías (`D` = `00000000`/blancos):** mapear a `NULL` con conteo por campo. No usar fechas centinela (`1900-01-01`).
- **Datetime (`T`):** `timestamp` sin zona horaria (no inventar zona al migrar).
- **Borrados lógicos (`0x2A`):** excluir de la tabla principal y exportar a `<tabla>__deleted` con `_legacy_recno`.
- **Binarios (`G`, `P`, `W` y memos binarios):** cuarentena en `<tabla>__binarios`, nunca descartar en silencio.
- **Integridad:** sin PK declarada ⇒ `id` surrogate + `_legacy_recno`; FK con huérfanos ⇒ `NOT VALID` + conteo y muestra en el informe.
- **Privacidad:** prohibido commitear datos reales de clientes, secretos/API keys o enviar datos sin anonimizar a la IA. Usar solo Tastrade o fixtures sintéticos.

## 6. Fuera de alcance (degradar y reportar, no implementar)
- Autenticación/roles, multi-tenant/SaaS, deploy productivo en la nube.
- Decompilación de `.APP`/`.EXE` (marcar `no_migrable`).
- Migración de ActiveX/COM/OLE/DLL o Report Writer avanzado (detectar y reportar riesgo).
- Facturación electrónica ARCA/CAE.
- Optimización para tablas > 1.000.000 de registros o análisis semántico profundo (data flow).

## 7. Calidad y pruebas
- Todo bug o caso borde (`EC-xx`) lleva su test de regresión.
- Umbrales: cobertura ≥ 80% en parsing/mapeo y ≥ 60% global en `tooling/`; `ruff` (Python) y `eslint`/`tsc` (web) sin errores.
- **Tests offline:** la suite nunca hace llamadas reales a Gemini (usar *cassettes* grabadas) ni depende de VFP instalado.
- No dejar `TODO` críticos abiertos ni código muerto comentado.
- **Cierre de sprint:** al finalizar cada sprint, además de la bitácora (`docs/sprints/sprint-NN.md`), generar `docs/sprints/sprint-NN-resumen.md` explicando en español lo implementado, cómo funciona y cómo verificarlo.
