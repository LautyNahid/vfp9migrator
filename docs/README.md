# Documentación del proyecto

Este directorio guarda **evidencia y guías de uso**. Las decisiones y especificaciones viven en `specs/`; acá se registra lo que pasó.

## Contenido

| Ruta | Qué contiene | Se completa en |
|---|---|---|
| `metricas/plantilla.md` | Plantilla de medición (baseline manual vs asistido + costo IA) | S7 y S11 |
| `metricas/registro-horas.md` | Recuento acumulado de horas reales trabajadas por sesión y sprint | S1–S12 |
| `metricas/protocolo.md` | Protocolo de captura de baseline y golden files | S7 |
| `metricas/evidencia/` | Capturas, exportaciones y anexos de la captura | S7 |
| `sprints/plantilla.md` | Bitácora semanal y guion de demo | S1–S12 |
| `sprints/sprint-NN.md` | Registro real de cada sprint | Cada semana |
| `metodologia/runbook.md` | Metodología paso a paso para replicar la migración | S12 |
| `informe-final.md` | Informe técnico con resultados y limitaciones | S12 |
| `pitch.md` | Argumento de negocio, oferta y precios | S12 |

## Reglas

- Todo número que aparezca en el informe final debe poder rastrearse hasta un archivo de este directorio.
- Las horas se registran el mismo día; no se reconstruyen de memoria.
- Las capturas con datos de clientes se anonimizan antes de guardarse.
- Los artefactos grandes (`out/`, `runs/`) no se versionan: se referencian por hash en la bitácora.
