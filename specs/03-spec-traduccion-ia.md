# Spec 03 — Traducción asistida por IA (harness spec-first)

| Campo | Valor |
|---|---|
| Componente | `tooling/` → `vfp_migrator.harness` + `prompts/` + `web/` (destino) |
| Versión | 1.0 |
| Estado | Aprobada con alcance recortable (marcada *should* en el roadmap) |
| Sprints | S8 (piloto), S9 (segunda pantalla + lógica), S10 (reporte) |
| Depende de | `01-spec-analizador.md` (contexto), `02-spec-migrador-datos.md` (datos), `06-roadmap-sprints.md` |
| Especificado por | Pasante |

---

## 1. Propósito

Convertir artefactos de VFP (pantallas, lógica, reportes) en código web equivalente, de forma **repetible, auditable y medible**, combinando IA con revisión humana.

La unidad de trabajo no es "un prompt suelto": es un **pipeline por etapas** con artefactos intermedios versionados. La IA redacta primero una especificación; el humano la aprueba; recién después la IA genera código contra esa spec y contra tests.

**No es** un agente autónomo que se auto-corrige sin control. Tampoco es traducción automática de VFP a JavaScript: se traduce *comportamiento*, no sintaxis.

---

## 2. Alcance

### 2.1 Dentro
- 2 pantallas del *vertical slice* de Tastrade, con sus validaciones y eventos principales.
- 1 cálculo de negocio (totales/impuestos/descuentos) con paridad 1:1.
- 1 reporte migrado como vista/página de datos (sin replicar layout pixel a pixel).
- Plantillas de prompts versionadas por etapa.
- Adaptador de proveedor (Gemini principal) con cache y registro de costo.
- Gates humanos y registro de corrida.

### 2.2 Fuera
- Generación automática de la app completa de Tastrade.
- Fidelidad visual pixel a pixel, theming, accesibilidad avanzada.
- Autenticación, roles, multi-tenant, i18n (ver exclusiones de la constitución).
- Auto-corrección autónoma sin revisión (máximo 2 reintentos con error como feedback, y siempre con gate).
- Migración de dependencias nativas (COM, ActiveX, DLL): se detectan y se marcan.

---

## 3. Modelo de trabajo: seis etapas

```
[1] contexto ──► [2] spec ──► GATE 1 ──► [3] contrato ──► [4] generar ──► [5] verificar ──► GATE 2/3 ──► [6] registrar
      │              │                            │              │               │
   recorte       spec.md                     rutas/API       código         tests + diff
   del informe   aprobada                    + queries       + estilos      + golden
```

### Etapa 1 — Contexto
- **Entrada:** `informe.json`, objeto SCX/PRG seleccionado, esquema destino, pantalla de referencia.
- **Proceso:** recorte determinista para no exceder el presupuesto de tokens. Se incluye: árbol de objetos, propiedades relevantes, métodos no vacíos, tablas/campos usados, dependencias directas. Se excluye: código no relacionado, comentarios, propiedades por defecto.
- **Salida:** `00-context/context-pack.md` + `00-context/manifest.json` (qué se incluyó, qué se excluyó y por qué).
- **Regla:** el recorte es reproducible y auditable; nunca se manda un archivo entero "porque sí".

### Etapa 2 — Especificación
- **Entrada:** `context-pack.md` + plantilla `prompts/spec/v1.md`.
- **Salida:** `01-spec/spec.md` con: propósito de la pantalla, campos y tipos, reglas de validación, cálculos, eventos y flujos, consultas necesarias, criterios de aceptación propios, dudas abiertas.
- **Gate 1 (humano, obligatorio):** el pasante revisa la spec contra el VFP original. Se corrige a mano si hace falta. Se guarda `01-spec/spec.aprobada.md` + firma en `run.json`.
- **Prohibido:** generar código a partir de una spec no aprobada.

### Etapa 3 — Contrato técnico
- **Entrada:** spec aprobada + convenciones del proyecto web.
- **Salida:** `01-spec/contrato.md`: ruta/página, componentes, endpoints o *server actions*, consultas al esquema, mapeo campo→control, criterios de test.
- **Gate 1b (humano, optativo):** solo si el contrato toca datos sensibles o cambia el esquema.

### Etapa 4 — Generación
- **Entrada:** spec aprobada + contrato + plantillas `prompts/generate/v1.md`.
- **Salida:** archivos en `02-gen/` (página, componentes, tipos, consultas, tests).
- **Reglas:** el código generado se copia al repo solo después del gate; se ejecuta lint y type-check automáticamente; si falla, vuelve a la etapa 5 como error.

### Etapa 5 — Verificación
- **Automática:** tests del proyecto, comparación de cálculos contra golden, chequeo de tipos y lint.
- **Semántica:** diff contra el comportamiento esperado de la spec (campos faltantes, reglas no implementadas).
- **Retrabajo:** máximo 2 reintentos con el error como feedback (`prompts/fix/v1.md`). Al tercero, se considera que el problema es de spec o de contexto: se vuelve a la etapa 1/2 y se registra.
- **Gate 2 (humano):** revisión de código y de comportamiento en la app.
- **Gate 3 (humano):** verificación funcional contra el VFP original o el golden file.

### Etapa 6 — Registro
- **Salida:** `run.json` con modelo, versión de prompt, hash de entrada, tokens, costo, latencia, reintentos, gates, artefactos y veredicto.
- **Uso:** métricas de costo por pantalla, comparación de versiones de prompts, evidencia para el informe final.

---

## 4. Contrato de artefactos por corrida

```
runs/<run-id>/
  00-context/context-pack.md
  00-context/manifest.json
  01-spec/spec.md
  01-spec/spec.aprobada.md
  01-spec/contrato.md
  02-gen/            # borradores generados
  03-verify/         # resultados de tests, diffs, comparaciones
  run.json           # metadatos, costo, gates
```

`run.json` (campos mínimos): `run_id`, `objeto_origen`, `etapa`, `modelo`, `prompt_version`, `input_hash`, `tokens_in`, `tokens_out`, `costo_usd`, `latencia_ms`, `cache_hit`, `reintentos`, `gates[]`, `artefactos[]`, `veredicto`.

---

## 5. Gobernanza de prompts

1. Un prompt vive en `prompts/<etapa>/vN.md`; nunca se edita una versión publicada.
2. Cada prompt declara en su encabezado: propósito, entradas requeridas, formato de salida esperado y criterios de rechazo.
3. Los cambios de prompt se prueban contra el mismo `context-pack` y se comparan resultados (calidad, tokens, costo).
4. Los prompts no contienen datos de clientes ni rutas absolutas de la máquina.
5. Las respuestas crudas del modelo se guardan en `runs/` (ignorado por git) para auditoría local; en git solo se versionan las respuestas aprobadas y las *cassettes* de test.
6. Prohibido usar datos reales de terceros: los prompts trabajan con Tastrade o datos anonimizados.

---

## 6. Adaptador de proveedor

| Requisito | Detalle |
|---|---|
| Interfaz única | `generar(prompt, contexto, opciones) → texto + metadatos` |
| Proveedor principal | Gemini Pro (pago), configurable por variable de entorno |
| Fallback | Adaptador local opcional (para pruebas sin costo), no obligatorio |
| Cache | Por hash de (prompt_version + contexto + modelo + temperatura); evita repetir costo |
| Costo | Registro obligatorio por llamada, con precio configurable |
| Sin red en tests | Tests usan *cassettes* grabadas; la suite nunca depende del proveedor |
| Errores | Cuota, timeout y respuesta inválida se reintentan con backoff acotado y se registran |

Regla de presupuesto: cada corrida declara un tope de costo; al superarlo, se detiene y se pide decisión humana. No hay gasto silencioso.

---

## 7. Reproducibilidad

- Temperatura baja y fija por etapa (documentada en el prompt).
- `input_hash` y `prompt_version` en cada corrida.
- Misma entrada + misma versión ⇒ salida esperada equivalente; las diferencias se registran como variación del modelo, no como error.
- Para el informe final: se reporta el número de corridas, el retrabajo y la varianza observada, no una única corrida "afortunada".

---

## 8. Criterios de aceptación

### AC-T-01 · Spec antes que código
```gherkin
Dado un formulario de Tastrade seleccionado para el slice
Cuando ejecuto la etapa de especificación
Entonces se genera spec.md con campos, validaciones, cálculos y eventos
Y el código no se genera hasta que existe spec.aprobada.md
Y run.json registra quién aprobó y cuándo
```

### AC-T-02 · Trazabilidad de la generación
```gherkin
Dada una spec aprobada
Cuando ejecuto la generación
Entonces cada archivo generado queda en 02-gen y se lista en run.json
Y se registran tokens, costo, modelo y versión de prompt
Y el código cumple lint y type-check antes del gate
```

### AC-T-03 · Paridad de cálculos
```gherkin
Dado un cálculo migrado (por ejemplo, total de un pedido)
Cuando ejecuto los tests de paridad contra el golden file
Entonces el resultado coincide exactamente o dentro de la tolerancia definida
Y cualquier diferencia está explicada en 03-verify
```

### AC-T-04 · Límite de reintentos
```gherkin
Dado un fallo de tests en el código generado
Cuando se reintenta la generación
Entonces se permiten como máximo 2 reintentos con el error como contexto
Y al tercer fallo el harness se detiene y marca "revisar spec/contexto"
```

### AC-T-05 · Costo medido
```gherkin
Dada una corrida completa de una pantalla
Cuando leo run.json
Entonces existen tokens de entrada y salida, costo en USD y latencia
Y el total de la pantalla aparece en el informe de métricas
```

### AC-T-06 · Reproducibilidad con cache
```gherkin
Dada una corrida ya ejecutada con la misma entrada y prompt
Cuando la vuelvo a ejecutar
Entonces se usa la cache (cache_hit = true)
Y no se genera costo adicional
Y el artefacto resultante es idéntico
```

### AC-T-07 · Sin datos sensibles
```gherkin
Dado un contexto con datos de un cliente
Cuando se construye el context-pack
Entonces los datos personales están anonimizados o excluidos
Y el manifest declara la política aplicada
```

---

## 9. Casos borde conocidos

| ID | Caso | Comportamiento esperado |
|---|---|---|
| EC-T-01 | Pantalla con lógica en 10+ métodos y variables globales | Se divide en sub-especificaciones; se advierte el riesgo; puede quedar fuera del slice |
| EC-T-02 | `Grid` con `RecordSource` dinámico | Se especifica como consulta parametrizada; se documenta la diferencia |
| EC-T-03 | Validaciones en eventos `Valid`/`When`/`LostFocus` | Se traducen a validación de formulario + servidor; se listan en la spec |
| EC-T-04 | Herencia de clases VCX (subclases de subclases) | Se aplana en la spec; se documenta la jerarquía original |
| EC-T-05 | Dependencia de `SET("...")`, `_SCREEN`, variables públicas | Se marca `acoplamiento_global`; requiere decisión humana |
| EC-T-06 | Llamada a DLL/COM/ActiveX | Se marca `no_migrable`; se propone reemplazo o se excluye de la pantalla |
| EC-T-07 | Reporte con formato condicional y expresiones | Se migra el conjunto de datos; layout se aproxima; se advierte |
| EC-T-08 | Contexto que excede el presupuesto de tokens | Se recorta por método/propiedad con criterio y se registra en `manifest.json` |
| EC-T-09 | Respuesta del modelo con código incompleto o inválido | Falla el type-check → reintento con error; si persiste, gate humano |
| EC-T-10 | Respuesta con supuestos no pedidos (campos inventados) | La verificación semántica los detecta; se rechaza y se corrige el prompt |
| EC-T-11 | Cuota agotada o timeout del proveedor | Backoff acotado; si falla, se detiene la corrida y se informa |
| EC-T-12 | Dos pantallas comparten componente | Se genera un componente común; se registra la dependencia |
| EC-T-13 | Textos con acentos y ñ en la UI | Se preservan en UTF-8; se testea |
| EC-T-14 | Cambio de versión de prompt a mitad del slice | Se registra la versión por artefacto; no se mezclan versiones en un mismo entregable |

---

## 10. Métricas del harness

| Métrica | Fórmula / fuente |
|---|---|
| Tiempo por pantalla (asistido) | Horas humanas registradas en `run.json` + bitácora |
| Costo por pantalla | Suma de `costo_usd` de la corrida |
| Reintentos promedio | `reintentos` / artefactos |
| Tasa de aceptación al primer gate | specs aprobadas sin cambios / total |
| Cobertura de la spec | campos y reglas de la spec con test asociado |
| Varianza entre corridas | diferencias entre 2 corridas con misma entrada |

---

## 11. Riesgos específicos

| Riesgo | Mitigación |
|---|---|
| La IA "inventa" comportamiento no presente en VFP | Spec aprobada antes de generar + verificación semántica + golden |
| Costo se dispara por reintentos | Tope por corrida, cache, temperatura baja, contexto recortado |
| Dependencia de un proveedor | Adaptador + cassettes + prompts agnósticos |
| El slice no entra en el tiempo | Pantalla 1 es *must*; pantalla 2 y reporte son *should*; el harness es recortable |
| Fatiga de revisión humana | Gates acotados a checklist de 5 puntos, no revisión libre |
