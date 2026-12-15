# Constitución del proyecto — `vfp-migrator`

| Campo | Valor |
|---|---|
| Versión | 1.0 |
| Fecha | 2026-12-11 |
| Estado | Ratificada por el autor (confirmación del 2026-12-11) |
| Ámbito | Todo el repositorio: `tooling/`, `web/`, `specs/`, `docs/`, `fixtures/`, `golden/` |
| Autor | Pasante (una sola persona) |
| Duración | 12 semanas / 12 sprints de 1 semana |

Esta constitución es el documento de mayor jerarquía del proyecto. Cualquier spec, plan o línea de código que la contradiga está mal, aunque funcione. Se enmienda solo por el procedimiento de la sección 7.

---

## 0. Misión y definición de éxito

**Misión.** Reducir el costo, el tiempo y el riesgo de migrar sistemas legados en Visual FoxPro 9 a un stack web moderno, mediante una herramienta y una metodología reproducibles, con evidencia medida de lo que se ahorra.

**Nicho.** Pymes, comercios y estudios contables de Argentina que siguen operando con VFP: sin soporte del fabricante, solo escritorio, DBF que se corrompen, sin integración con facturación electrónica ni otros servicios.

**El proyecto tiene éxito si al final de la semana 12 existe:**

1. Una herramienta CLI que analiza un proyecto VFP real (Tastrade) y produce un informe verificable de datos, formularios, reportes, dependencias, riesgos y estimación de esfuerzo.
2. Un migrador que lleva el 100% de las tablas de Tastrade a PostgreSQL, con reconciliación automática y sin pérdidas silenciosas.
3. Un *vertical slice* de Tastrade migrado a web (2 pantallas + 1 reporte + lógica de cálculo) con paridad funcional 1:1 en datos y cálculos.
4. Una suite de validación que compara el sistema migrado contra *golden files* capturados del VFP original y corre sin VFP.
5. Una metodología documentada (runbook + plantillas de prompts + checklist) que otra persona pueda ejecutar.
6. Métricas de tiempo y costo: baseline manual cronometrado, proceso asistido, horas ahorradas, costo de IA por pantalla.

**Criterio de honestidad:** si alguna de estas piezas no se logra, el informe final lo dice explícitamente con la causa y el alcance recortado. No se presenta como completo algo que no lo está.

---

## 1. Principios

Cada principio tiene una consecuencia operativa y una forma de verificarse. Si un principio entra en conflicto con la fecha de entrega, se recorta alcance, no el principio.

### P-01 · Evidencia antes que confianza
Ninguna migración se da por buena porque "se ve bien". Todo resultado se compara contra una fuente de verdad (reconciliación de datos, golden file, cálculo esperado).
*Verificación:* todo entregable incluye un informe de reconciliación o validación con conteos y diferencias.

### P-02 · Nada se pierde en silencio
Toda transformación, descarte o aproximación queda registrada con su causa y su conteo: campos no mapeados, registros borrados, bytes indecodificables, objetos no parseados, features no migrables.
*Verificación:* el informe de corrida tiene una sección `transformaciones` y `no_soportado`; no existe un `except: pass` ni un fallback mudo.

### P-03 · Reproducibilidad
Misma entrada + misma configuración + misma versión de prompts ⇒ mismos artefactos (hash igual). Los prompts, mapeos y fixtures están versionados.
*Verificación:* test de determinismo: dos corridas consecutivas producen artefactos byte a byte idénticos (excepto marcas de tiempo declaradas como volátiles).

### P-04 · Humano en el loop para IA
Ningún artefacto generado por IA llega a la rama principal sin pasar por un *gate* humano y por tests. La IA propone; el pasante aprueba.
*Verificación:* cada corrida del harness tiene `run.json` con los gates firmados (quién, cuándo, veredicto).

### P-05 · Spec antes que código
Se escribe y acepta la spec del componente antes de implementarlo. Si la implementación revela que la spec está mal, se corrige la spec primero.
*Verificación:* cada sprint referencia las specs y criterios de aceptación que implementa.

### P-06 · Simplicidad operativa
Todo el sistema se levanta en una notebook con `docker compose up` y comandos CLI. Sin servicios administrados, sin colas, sin orquestadores.
*Verificación:* script `demo` único que corre de cero en una máquina limpia.

### P-07 · Métrica honesta
Se reportan rangos, supuestos y tamaños de muestra. Un ahorro del 63% sobre una pantalla no se extrapola a "63% en cualquier sistema" sin decirlo.
*Verificación:* todo número del informe final tiene fuente, fecha y método.

### P-08 · Portable, sin lock-in
El proveedor de IA está detrás de un adaptador. Los artefactos son archivos estándar (JSON, CSV, SQL, Markdown). Nada depende de un servicio propietario para poder auditarse.
*Verificación:* test de contrato del adaptador + corrida con respuestas grabadas (*cassettes*) sin red.

### P-09 · Alcance protegido
El alcance confirmado no se amplía durante la ejecución. Lo nuevo se anota en el registro de decisiones y se evalúa para la fase siguiente.
*Verificación:* toda propuesta de alcance nuevo aparece como `PD-xx` en `07-registro-decisiones.md` con estado `propuesta`.

### P-10 · La documentación es entregable, no residuo
La metodología es parte del producto. Un runbook que nadie puede seguir es un defecto, no un extra.
*Verificación:* prueba de humo: una persona ajena ejecuta el runbook sobre un fixture y llega al resultado esperado.

---

## 2. Decisiones técnicas ratificadas

El detalle, contexto y alternativas están en `07-registro-decisiones.md`. Resumen vinculante:

| Área | Decisión |
|---|---|
| Motor de análisis y migración | Python 3.12 |
| Front y app destino | Node 20 LTS + TypeScript + Next.js (App Router) |
| Base de datos | PostgreSQL 16 |
| Forma del producto | CLI + librería, sin UI propia en esta etapa |
| IA | Gemini Pro pago como motor principal, detrás de un adaptador de proveedor |
| Estrategia de traducción | *Spec-first* con harness por etapas y gates humanos |
| Esquema destino | Generado desde el DBC + archivo de overrides versionado |
| Salida del migrador | `schema.sql` + CSVs + loader idempotente + informe de reconciliación |
| Pruebas | Pirámide: unit + integración con fixtures DBF + reconciliación/validación e2e con golden files |
| Repositorio | Monorepo + `docker compose`, demo local |
| Sprints | 12 × 1 semana, alcance must/should/could, colchón explícito |

---

## 3. Convenciones

### 3.1 Idioma
- Specs, documentación, informes y mensajes de cara al usuario: **español**.
- Código, nombres de variables, funciones, clases, tablas y columnas: **inglés** (`snake_case`).
- Subcomandos y flags de la CLI: **inglés** (`analyze`, `migrate`, `translate`, `validate`), por consistencia con el código.
- Commits y nombres de rama: **inglés**.

### 3.2 Formatos de archivo
- Texto y artefactos: UTF-8 sin BOM. Saltos de línea LF en archivos versionados.
- Fechas y horas en metadatos: ISO 8601 UTC (`2026-12-11T14:03:00Z`). En datos migrados, `timestamp` sin zona (ver 3.4).
- CSV: RFC 4180, coma, comillas dobles, encabezado obligatorio, UTF-8.
- JSON: un objeto por archivo, con `schema_version` en la raíz. Sin comentarios.
- Markdown: un H1 por documento, tablas para datos tabulares, sin HTML embebido.

### 3.3 Versionado
- Specs: `MAJOR.MINOR` en el encabezado; cambio de contrato ⇒ MAJOR.
- Prompts: directorio por versión (`prompts/<etapa>/v1.md`). Nunca se edita un prompt publicado: se crea `v2.md`.
- Esquema del informe: `informe.schema.v1.json`, declarado en el JSON como `schema_version: 1`.
- Producto: `v1.0.0` al cierre del sprint 12 (SemVer).
- Mapeos y overrides: versionados en git junto al caso; el informe registra el hash del archivo usado.

### 3.4 Política de datos
- **Texto:** se preserva el contenido exacto; no se recortan espacios en blanco salvo que un override lo pida explícitamente. Los espacios finales se cuentan como diagnóstico.
- **Dinero:** `numeric(19,4)`; nunca `float`.
- **Fechas vacías de VFP** (`00000000` / blancos): `NULL`, con conteo por campo en el informe. Si el cliente necesita distinguir "vacío" de "nulo", se agrega columna `<campo>_was_empty` por override.
- **Datetime:** `timestamp` sin zona horaria. VFP no guarda zona; convertir en silencio sería inventar información. La interpretación local (`America/Argentina/Buenos_Aires`) se documenta y se aplica en la capa de presentación.
- **Borrados lógicos:** no se cargan en la tabla principal; se exportan a `<tabla>__deleted` y se cuentan en la reconciliación.
- **Datos de cliente:** prohibido commitear datos reales, capturas con datos reales o enviarlos a un proveedor de IA sin anonimizar. Los fixtures son sintéticos o de Tastrade.

### 3.5 Nombres de artefactos
- Corrida: `out/<YYYYMMDD-HHMMSS>-<slug>/`.
- Informe: `informe.json`, `informe.md`, `tablas.csv`, `estimacion.csv`.
- Migración: `schema.sql`, `data/<tabla>.csv`, `mapping.effective.yaml`, `reconciliacion.json`, `reconciliacion.md`.
- Traducción: `runs/<run-id>/{00-context,01-spec,02-gen,03-verify}/`.
- Validación: `golden/<caso>/esperado.json`, `out/<run-id>/validacion/`.

### 3.6 Git
- `main` siempre verde. Ramas cortas: `feat/...`, `fix/...`, `docs/...`, `spec/...`.
- Conventional Commits: `feat(analyzer): ...`, `fix(migrator): ...`, `docs(spec): ...`.
- Un commit por cambio lógico; los artefactos generados grandes no se versionan (van a `out/`, ignorado), los fixtures chicos sí.
- Tags: `sprint-01` … `sprint-12`, `v1.0.0`.

---

## 4. Criterios de calidad y puertas

### 4.1 Definition of Done global (aplica a todo entregable)
1. Criterios de aceptación de la spec correspondiente verificados.
2. Tests automatizados verdes; los nuevos casos borde están cubiertos por al menos un test.
3. Lint y formato sin errores (`ruff` en Python, `eslint`/`prettier` en web).
4. Informe de reconciliación/validación generado cuando el entregable toca datos.
5. Documentación o runbook actualizado si cambió el uso.
6. Sin `TODO` crítico abierto ni código muerto comentado.
7. Demo ejecutada y registrada (guion + resultado) en `docs/sprints/sprint-NN.md`.

### 4.2 Definición de "spec lista" (Definition of Ready)
Una spec entra a implementación solo si tiene: propósito, alcance y no-alcance, entradas/salidas con formato, criterios de aceptación verificables, casos borde enumerados, dependencias y riesgos.

### 4.3 Umbrales mínimos
| Área | Umbral |
|---|---|
| Cobertura de tests | ≥ 80% en módulos de parsing y mapeo; ≥ 60% global en `tooling/` |
| Cobertura de inventario del proyecto analizado | 100% de archivos clasificados (soportado / no soportado / ilegible) |
| Reconciliación de datos | 0 diferencias no explicadas |
| Validación funcional del slice | 100% de casos ejecutables offline; 0 mismatches no explicados |
| Determinismo | 2 corridas ⇒ hash idéntico |
| End-to-end sin IA | ≤ 30 min en una máquina limpia |
| Reintentos de IA por artefacto | ≤ 2 en promedio; 3 es señal de que la spec o el contexto están mal |

### 4.4 Regla del colchón
Cada sprint planifica como máximo el 70% de la capacidad semanal. El 30% restante absorbe imprevistos y tareas de cierre. Si la capacidad real baja, se recorta en este orden: (1) *could*, (2) harness, (3) segunda pantalla, (4) reporte migrado. Nunca se recorta la reconciliación ni la documentación.

---

## 5. Restricciones no negociables

1. Una sola persona, tiempo parcial de pasante, 12 semanas.
2. Sin acceso garantizado a VFP 9 ni a Tastrade al inicio: el plan debe funcionar igual (con validación degradada y declarada).
3. Sin cliente real: el caso de prueba es Tastrade.
4. No se escriben specs ni código para funcionalidades fuera de alcance (sección 7).
5. No se usan datos reales de terceros sin anonimizar.
6. El costo de IA por corrida se mide y se informa.

---

## 6. Fuera de alcance (ratificado)

Estas exclusiones son parte del contrato del proyecto. El sistema debe **degradar con elegancia y reportarlo**, no ignorarlas.

| Exclusión | Comportamiento esperado |
|---|---|
| Autenticación y roles en la app migrada | Usuario único local; decisión documentada |
| Multi-tenant / SaaS | No se implementa |
| Deploy productivo en infraestructura de cliente | Solo `docker compose` local y reproducible |
| Migración de binarios sin fuentes (`.APP`, `.EXE`) | El analizador los detecta y los marca `no_migrable` |
| ActiveX / COM / OLE / Report Writer avanzado | Se detectan y se reportan como riesgo; no se migran |
| Rendimiento con tablas > 1.000.000 de registros | Se mide el techo real sobre Tastrade y se documenta |
| Facturación electrónica ARCA | Solo se menciona como motivación del nicho; sin integración |
| Análisis semántico profundo (data flow, dead code) | Solo inventario estructural, dependencias y patrones |

**Sí están en alcance y son el diferencial:** codepages 850/1252, fechas vacías, campos memo, borrado lógico, índices CDX, relaciones del DBC, reconciliación de totales, estimación de esfuerzo.

---

## 7. Gobernanza

- **Enmiendas a esta constitución:** requieren una entrada en `07-registro-decisiones.md` con motivo, impacto y fecha; versión MAJOR si cambia un principio o una exclusión.
- **Cambios de alcance:** se registran como `PD-xx` con estado `propuesta`. Solo pasan a `aceptada` si reemplazan algo de igual o menor costo dentro del sprint.
- **Conflictos entre documentos:** constitución > spec del componente > plan técnico > roadmap > código.
- **Revisión semanal:** al cierre de cada sprint se verifica que lo construido no contradiga P-01…P-10. Si lo contradice, se corrige antes de avanzar.
