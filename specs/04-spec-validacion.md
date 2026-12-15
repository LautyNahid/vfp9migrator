# Spec 04 — Validación diferencial

| Campo | Valor |
|---|---|
| Componente | `tooling/` → `vfp_migrator.validator` + `golden/` |
| Versión | 1.0 |
| Estado | Aprobada para implementación (S7 captura, S10 ejecución, S11 cierre) |
| Sprints | S7 (golden + baseline), S10 (runner + informe), S11 (endurecimiento) |
| Depende de | `02-spec-migrador-datos.md`, `03-spec-traduccion-ia.md` |
| Especificado por | Pasante |

---

## 1. Propósito

Demostrar con evidencia que el sistema migrado hace lo mismo que el original: mismos totales, mismas validaciones, mismos resultados de cálculo, mismos datos.

Es la pieza que convierte "migré una app" en "migré una app correctamente". Sin validación, el ahorro de tiempo es irrelevante porque no hay confianza.

**Principio rector:** la suite final corre **sin VFP**. VFP se usa una sola vez, temprano, para capturar la verdad (*golden files*). Después, la verdad es un archivo versionado.

---

## 2. Alcance

### 2.1 Dentro
- Validación de datos migrados (reconciliación): reutiliza el informe del migrador como primer nivel.
- Validación de cálculos y reglas de negocio del slice.
- Validación de flujos funcionales mínimos (alta/edición de una entidad y cálculo asociado).
- Captura y versionado de *golden files* desde VFP.
- Runner offline con comparadores y tolerancias explícitas.
- Informe legible para técnicos y para el cliente.

### 2.2 Fuera
- Comparación pixel a pixel de pantallas (UI distinta por diseño).
- Pruebas de performance y carga.
- Pruebas de seguridad.
- Regresión continua contra VFP en cada cambio.
- Cobertura de módulos fuera del slice.

---

## 3. Niveles de validación

| Nivel | Qué compara | Fuente de verdad | Automatizable |
|---|---|---|---|
| N1 · Datos | Conteos, sumas, nulos, huérfanos, claves | Origen DBF / informe del migrador | Sí, 100% |
| N2 · Cálculos | Totales, impuestos, descuentos, stock | Golden file capturado en VFP | Sí, 100% |
| N3 · Reglas | Validaciones de campos, condiciones de negocio | Golden file + spec aprobada | Parcial (casos definidos) |
| N4 · Flujo | Secuencia alta → cálculo → guardado → consulta | Golden file de estado final | Parcial (recorrido guiado) |
| N5 · Reporte | Conjunto de datos y totales del reporte | Golden file (datos, no layout) | Sí, si se define el dataset |

N1 se ejecuta siempre. N2–N5 se ejecutan sobre los casos del slice definidos en la matriz (sección 6).

---

## 4. Golden files

### 4.1 Formato
Un archivo JSON por caso, en `golden/<caso>/esperado.json`:

```
{
  "caso": "pedido-total-con-descuento",
  "nivel": "N2",
  "origen": "Tastrade VFP 9 SP2",
  "capturado_en": "2026-01-15T18:20:00Z",
  "capturado_por": "pasante",
  "metodo": "ejecución manual en VFP + exportación de totales",
  "dataset": "tastrade-2026-01-15",
  "entradas": { ... },
  "salidas": { "total": 12345.67, "iva": 2595.59, "descuento": 0.00 },
  "tolerancias": { "moneda": 0.01, "ratio": 1e-6 },
  "notas": "Cliente con descuento del 5% y 2 ítems sin stock"
}
```

Reglas:
- `origen` y `metodo` son obligatorios: sin procedencia, el golden no es evidencia.
- Los montos se guardan como string decimal o número con 4 decimales, nunca como float binario.
- Un golden no se edita para "hacer pasar" el test. Si el comportamiento esperado cambia, se crea una nueva versión con motivo.
- Los golden se versionan en git; los datasets grandes no (se referencian por hash).

### 4.2 Protocolo de captura
1. Congelar un dataset de origen identificable (copia de los DBF + hash).
2. En VFP, ejecutar el caso con entradas documentadas.
3. Registrar salidas en pantalla/reporte y exportar a JSON con el formato anterior.
4. Guardar captura de pantalla o export como anexo en `docs/metricas/evidencia/`.
5. Verificar que el caso es repetible en VFP: dos ejecuciones dan el mismo resultado. Si no, el caso no sirve como golden: se documenta la no determinación.

Si no hay VFP disponible: el golden se construye desde la spec/documentación y se marca `procedencia: derivada`, lo que **degrada la confianza** y se declara en el informe final.

---

## 5. Comparadores y tolerancias

| Tipo de dato | Comparación | Tolerancia |
|---|---|---|
| Enteros, claves, conteos | Exacta | 0 |
| Texto | Exacta tras normalización declarada (trim, colapso de espacios) | 0 |
| Moneda | Absoluta | ±0.01 ARS por defecto, configurable por caso |
| Ratios/porcentajes | Relativa | 1e-6 |
| Fechas | Exacta (día) | 0 |
| Timestamps | Exacta al segundo | 0 |
| Conjuntos sin orden | Por clave declarada | 0 |
| Reportes | Por dataset + totales | Igual que moneda/enteros |

Reglas:
- Toda tolerancia distinta de 0 se justifica en el caso. "Tolerancia para que pase" está prohibido (P-01).
- Si el orden no está definido en el negocio, el comparador es de conjunto, no de secuencia.
- Diferencias de formato (anchos, padding, separadores de miles) no son diferencias de datos: se normalizan antes de comparar.
- Redondeo: se documenta la regla del negocio (half-up vs banker's) y se aplica la misma en ambos lados.

---

## 6. Matriz de casos del slice

Mínimo obligatorio (se completa en S7):

| ID | Nivel | Caso | Entradas | Salidas esperadas |
|---|---|---|---|---|
| V-01 | N1 | Reconciliación global de tablas | Dataset Tastrade | Conteos, sumas, nulos, huérfanos |
| V-02 | N2 | Total de pedido sin descuento | 3 ítems, precios conocidos | Subtotal, IVA, total |
| V-03 | N2 | Total de pedido con descuento | Cliente con 5% | Descuento, total |
| V-04 | N2 | Cálculo de stock posterior a venta | Stock inicial, cantidad | Stock final |
| V-05 | N3 | Validación de campo obligatorio | Formulario sin cliente | Error de validación |
| V-06 | N3 | Validación de fecha inválida | Fecha vacía/ inválida | Error o normalización definida |
| V-07 | N4 | Alta de pedido completo | Cliente + 2 ítems | Pedido persistido, total correcto |
| V-08 | N5 | Reporte de ventas por período | Rango de fechas | Filas y total del reporte |

Cada caso declara: precondición, pasos, resultado esperado, tolerancia, evidencia y estado (`pass`, `fail`, `explicado`, `no ejecutable`).

---

## 7. Runner

- Comando: `vfpmig validate --suite slice --golden golden/ --target <url o conexión>`.
- Ejecuta los casos en orden, con dataset limpio por caso (reset de base o transacción con rollback).
- Salidas: `out/<run-id>/validacion/{resultados.json, informe.md, diffs/}`.
- Código de salida: `0` si todos pasan o están explicados; `1` si hay fallos no explicados; `2` si la suite no pudo ejecutarse.
- El runner no requiere VFP ni intervención manual, salvo los casos N3/N4 que se marcan como "guiados" y tienen un paso humano documentado (con checklist).
- Cada resultado incluye hash del golden, hash de la respuesta y versión de la app.

---

## 8. Criterios de aceptación

### AC-V-01 · Suite offline
```gherkin
Dado un conjunto de golden files versionados
Cuando ejecuto "vfpmig validate" en una máquina sin VFP
Entonces la suite corre completa y produce resultados.json e informe.md
Y no se requiere conexión a VFP ni intervención manual para los casos automáticos
```

### AC-V-02 · Sin fallos no explicados
```gherkin
Dada la suite del slice
Cuando la ejecuto sobre la app migrada
Entonces cada caso tiene estado pass, fail o explicado
Y no existe ningún fail sin causa documentada
```

### AC-V-03 · Trazabilidad del golden
```gherkin
Dado un caso de validación
Cuando abro su esperado.json
Entonces tiene origen, método, fecha, responsable, dataset y tolerancias
Y el informe muestra la procedencia de cada golden
```

### AC-V-04 · Primer nivel siempre
```gherkin
Dada una migración de datos
Cuando ejecuto la validación
Entonces N1 se ejecuta siempre y su veredicto aparece en el informe
Y un veredicto FALLA de N1 bloquea la validación funcional
```

### AC-V-05 · Diferencias legibles
```gherkin
Dado un caso con diferencia
Cuando leo el informe
Entonces veo el valor esperado, el obtenido, la diferencia y la ruta del campo
Y la diferencia está clasificada (dato, cálculo, formato, redondeo, no determinismo)
```

### AC-V-06 · Tolerancias justificadas
```gherkin
Dado un caso con tolerancia distinta de cero
Cuando reviso el golden
Entonces la tolerancia tiene justificación escrita y no supera el máximo declarado por tipo
```

### AC-V-07 · Reproducibilidad
```gherkin
Dada la misma app y el mismo golden
Cuando ejecuto la suite dos veces
Entonces los resultados son idénticos
Y los casos no deterministas están marcados como tales y excluidos del veredicto automático
```

---

## 9. Casos borde conocidos

| ID | Caso | Comportamiento esperado |
|---|---|---|
| EC-V-01 | Sin VFP disponible para capturar | Golden `derivada`, confianza baja declarada; se intenta captura tardía |
| EC-V-02 | Caso no determinista en VFP (orden, hora) | Se marca `no_determinista`; se compara solo lo estable o se excluye |
| EC-V-03 | Diferencia por redondeo de moneda | Se documenta la regla y se ajusta el comparador; no se cambia el golden sin motivo |
| EC-V-04 | Diferencia por collation/orden de texto | Comparación de conjunto o normalización declarada |
| EC-V-05 | Diferencia por zona horaria | Se fija `America/Argentina/Buenos_Aires` en ambos lados o se comparan fechas sin hora |
| EC-V-06 | Reporte con formato distinto pero mismos datos | Pass a nivel datos; se registra la diferencia de layout como observación |
| EC-V-07 | Dataset cambia entre captura y validación | Hash de dataset en el golden; si no coincide, el caso se invalida |
| EC-V-08 | La app migrada no expone el cálculo directamente | Se valida por API/consulta o por el estado persistido, documentando el método |
| EC-V-09 | Caso con datos personales | Se anonimiza el dataset de validación |
| EC-V-10 | Falla de infraestructura (base no disponible) | Código de salida 2, sin marcar fail de negocio |
| EC-V-11 | Golden con tolerancia 0 y app con diferencia 0.001 | Fail; se investiga. No se relaja la tolerancia sin justificación |
| EC-V-12 | Cambio de esquema posterior a la captura | Se regenera el golden o se documenta la migración del caso |

---

## 10. Informe de validación

Estructura de `informe.md`:

1. Resumen ejecutivo: casos totales, pass, fail, explicados, no ejecutables, veredicto.
2. Procedencia de los golden (VFP / derivada) y su impacto en la confianza.
3. Matriz de casos con estado y evidencia.
4. Detalle de diferencias (esperado vs obtenido, causa, acción).
5. Cobertura: qué parte del sistema quedó sin validar y por qué.
6. Conclusión explícita: "apto para demo", "apto con reservas", "no apto".

---

## 11. Métricas

| Métrica | Uso |
|---|---|
| Casos pass / total | Confianza |
| % de casos derivados vs capturados en VFP | Calidad de la evidencia |
| Diferencias por categoría | Diagnóstico |
| Tiempo de ejecución de la suite | Operación |
| Cobertura del slice | Honestidad del alcance |
