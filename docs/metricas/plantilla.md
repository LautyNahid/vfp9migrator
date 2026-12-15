# Plantilla de medición de ahorro

Se completa una fila por tarea medida. El cálculo del ahorro se hace **por tarea comparable**, no por impresiones.

---

## 1. Definición de la muestra

| Campo | Valor |
|---|---|
| Fecha | |
| Responsable | |
| Dataset (hash) | |
| Sistema origen | Tastrade VFP 9 SP2 / otro: |
| Alcance medido | pantalla / cálculo / reporte |
| Criterio de terminado | (qué significa "terminado" para esta tarea) |
| Herramientas disponibles | VFP / Gemini / ninguna (baseline) |

**Regla:** la tarea del baseline y la tarea asistida deben ser equivalentes en alcance. Si cambian, se declara la diferencia y se descuenta del cálculo.

---

## 2. Baseline manual (sin IA)

| Métrica | Valor |
|---|---|
| Inicio | |
| Fin | |
| Horas netas | |
| Interrupciones (h) | |
| Dudas / idas y vueltas | (cantidad y minutos) |
| Retrabajo | (cantidad y minutos) |
| Artefactos producidos | |
| Observaciones | |

Detalle por actividad (opcional pero recomendado):

| Actividad | Horas |
|---|---|
| Lectura del código VFP | |
| Diseño de la pantalla/lógica | |
| Implementación | |
| Corrección de errores | |
| Pruebas manuales | |

---

## 3. Proceso asistido (con IA)

| Métrica | Valor |
|---|---|
| Inicio | |
| Fin | |
| Horas netas | |
| Interrupciones (h) | |
| Corridas del harness | |
| Reintentos | |
| Tokens entrada / salida | |
| Costo USD | |
| Modelo / versión de prompt | |
| Gates humanos | (cuántos y cuánto tiempo insumieron) |
| Retrabajo | |
| Artefactos producidos | |

Desglose:

| Actividad | Horas |
|---|---|
| Preparación de contexto | |
| Revisión de spec | |
| Generación | |
| Revisión de código | |
| Corrección | |
| Validación | |

---

## 4. Comparación

| Métrica | Baseline | Asistido | Diferencia |
|---|---|---|---|
| Horas | | | |
| Costo de IA (USD) | 0 | | |
| Costo total (horas × tarifa + IA) | | | |
| Retrabajo (h) | | | |
| Ahorro % (horas) | — | — | |

**Tarifa usada:** $____/hora. **Fuente de la tarifa:** (convenio, mercado, empresa).

---

## 5. Extrapolación (si se hace)

| Supuesto | Valor | Sensibilidad |
|---|---|---|
| Tareas similares en el sistema | | |
| Complejidad promedio | | |
| Tasa de retrabajo esperada | | |
| Costo de IA por tarea | | |

**Resultado:** rango de ahorro estimado para el sistema completo: ____ h a ____ h.
**Confianza:** baja / media / alta. **Motivo:**
**Advertencia obligatoria:** la extrapolación se basa en una muestra de N tareas de un solo sistema; no es una garantía para otros sistemas.

---

## 6. Lecciones

- Qué funcionó:
- Qué no funcionó:
- Qué cambiaría en el próximo caso:
- Ajuste a la estimación del analizador: (factor anterior → factor nuevo, fecha)
