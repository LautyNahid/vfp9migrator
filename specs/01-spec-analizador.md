# Spec 01 — Analizador de proyectos VFP

| Campo | Valor |
|---|---|
| Componente | `tooling/` → `vfp_migrator.analyzer` |
| Versión | 1.0 |
| Estado | Aprobada para implementación (sprint 1) |
| Sprints | S1 (contrato y fixtures), S2 (datos), S3 (código), S4 (UI, reportes, estimación) |
| Depende de | `00-constitucion.md` |
| Especificado por | Pasante |

---

## 1. Propósito

Leer un proyecto Visual FoxPro 9 sin modificarlo y producir un **inventario verificable** que permita:

1. Entender qué hay en el sistema (datos, pantallas, reportes, lógica, dependencias).
2. Detectar riesgos y piezas no migrables **antes** de cotizar.
3. Estimar el esfuerzo de migración con un rango y supuestos explícitos.

Es la primera pieza del producto y la que se vende sola: el informe es el entregable que un estudio contable o una pyme puede leer para decidir si migra.

**No es** un compilador, ni un decompilador, ni un intérprete de VFP. No ejecuta código del cliente.

---

## 2. Usuarios y escenarios

- **Pasante (operador):** corre `vfpmig analyze <ruta>` y revisa el informe.
- **Dueño de la pyme / contador (lector):** lee `informe.md` y `estimacion.csv` para decidir.
- **Desarrollador que migra (yo, en S8+):** usa el JSON y el grafo de dependencias como insumo del harness de traducción.

---

## 3. Alcance

### 3.1 Dentro
| Tipo | Extensión | Qué se extrae |
|---|---|---|
| Proyecto | `.PJX` (+`.PJT`) | Archivos incluidos, tipos, exclusiones, información de build |
| Programa | `.PRG` | Procedimientos, funciones, clases, métodos, `#INCLUDE`, LOC, llamadas, features riesgosas |
| Formulario | `.SCX` | Árbol de objetos, controles, propiedades relevantes, métodos, dataenvironment, clases base |
| Clase visual | `.VCX` | Igual que SCX + jerarquía de herencia y subclases |
| Reporte | `.FRX` | Bandas, expresiones, tablas/campos referenciados, controles |
| Base de datos | `.DBC` (+`.DCT`) | Contenedor, tablas, campos, índices, relaciones persistentes, vistas, stored procedures |
| Tabla | `.DBF` (+`.FPT`/`.CDX`) | Header, campos, registros, borrados, null flags, memos, índices, codepage |
| Menú / etiqueta | `.MNX`, `.LBX` | Inventario y conteo; sin análisis profundo |

También: detección de binarios (`.APP`, `.EXE`, `.FLL`, `.OCX`) y de dependencias externas (DLL, COM, ODBC) como **riesgos**, no como parseo.

### 3.2 Fuera
- Ejecutar, compilar o depurar código VFP.
- Decompilar `.APP`/`.EXE` (se reportan como `no_migrable`).
- Interpretar semánticamente la lógica (data flow, dead code, refactoring).
- Modificar el proyecto de origen: el análisis es **estrictamente de solo lectura**.
- Estimar con precisión de horas-hombre garantizada (la estimación es heurística y calibrable).

---

## 4. Entradas

| Entrada | Obligatoria | Formato | Validación |
|---|---|---|---|
| Ruta del proyecto | Sí | Directorio o `.pjx` | Debe existir y ser legible; se aceptan rutas con acentos y `ñ` (Windows) |
| Modo | No | `--data-only`, `--code-only`, `--ui-only`, `--full` (default) | Enum |
| Overrides | No | YAML | `encoding`, `tablas_excluidas`, `rutas_ignoradas` |
| Formato de salida | No | `json` + `md` + `csv` (default) | En esta etapa siempre se emiten los tres |
| Timeout por archivo | No | Segundos (default 30) | Entero > 0 |

Supuesto: el proyecto está en un disco local. No se soportan rutas de red ni archivos bloqueados por otra aplicación (se reporta error accionable).

---

## 5. Salidas

Una corrida produce un directorio `out/<run-id>/` con:

| Archivo | Contenido | Consumidor |
|---|---|---|
| `informe.json` | Inventario completo, conforme a `informe.schema.v1.json` | Herramientas / harness |
| `informe.md` | Versión legible, con resumen ejecutivo y riesgos | Personas |
| `tablas.csv` | Una fila por tabla: registros, campos, índice, PK candidata, codepage | Estimación / cliente |
| `estimacion.csv` | Una fila por módulo/objeto con horas bajo/esperado/alto y supuestos | Cliente |
| `grafo-dependencias.json` | Nodos y aristas (objeto → tabla, form → VCX, PRG → PRG, reporte → tabla) | Harness / análisis |
| `corrida.json` | Versión de la herramienta, hash de entradas, duración, warnings, no soportados | Auditoría |

### 5.1 Secciones de `informe.json` (contrato v1)

```
schema_version, run_id, generado_en, herramienta{version, commit}
proyecto{nombre, ruta, archivos[], conteos_por_tipo}
datos{d tabla[], vista[], relacion[], indice[], codepages[], stored_procedures[]}
ui{formulario[], clase_visual[], control_por_tipo{}, dataenvironment[]}
reportes{reporte[], expresion_riesgosa[]}
logica{prg[], procedimiento[], funcion[], clase[], include[], llamada[], loc_total}
dependencias{arista[]}
riesgos{hallazgo[]}
no_soportado{archivo[], motivo[]}
estimacion{modulo[], total{rango, supuestos[], confianza}}
cobertura{archivos_clasificados, archivos_soportados, archivos_ilegibles, porcentaje}
transformaciones{codepage_override[], campo_no_mapeado[], memo_binario[]}
```

Reglas del contrato:
- Todo campo desconocido para la herramienta se emite como `"desconocido"`, nunca se omite ni se inventa.
- Todo conteo tiene su par `*_total` y `*_legibles`.
- Los IDs son estables entre corridas (derivados de ruta relativa + nombre de objeto, no de orden de lectura).

---

## 6. Requisitos funcionales

| ID | Requisito | Prioridad |
|---|---|---|
| FR-A-01 | Descubrir archivos del proyecto de forma insensible a mayúsculas, incluyendo rutas con Unicode, y clasificarlos por tipo | Must |
| FR-A-02 | Leer `.DBF`: header, campos, registros, marca de borrado, `_NullFlags`, memos `.FPT`, codepage declarado en el header | Must |
| FR-A-03 | Leer `.DBC`: tablas, campos, índices, relaciones persistentes, vistas y stored procedures (referencia, sin ejecutar) | Must |
| FR-A-04 | Leer `.PJX`: archivos incluidos, tipos, exclusiones e información de build | Must |
| FR-A-05 | Parsear `.PRG`: procedimientos, funciones, clases, métodos, `#INCLUDE`, LOC efectivas, llamadas y features riesgosas | Must |
| FR-A-06 | Parsear `.SCX`/`.VCX`: árbol de objetos, controles, propiedades clave, métodos, dataenvironment y clases base/bibliotecas | Must |
| FR-A-07 | Parsear `.FRX`: bandas, expresiones, tablas y campos referenciados, controles | Must |
| FR-A-08 | Construir el grafo de dependencias entre objetos, tablas, clases y reportes | Must |
| FR-A-09 | Clasificar hallazgos de riesgo con severidad y recomendación | Must |
| FR-A-10 | Estimar esfuerzo por módulo con rango (bajo/esperado/alto), supuestos y nivel de confianza | Must |
| FR-A-11 | Emitir JSON, Markdown y CSV de forma determinista | Must |
| FR-A-12 | Reportar cobertura y todo lo no soportado, sin abortar la corrida completa | Must |
| FR-A-13 | Permitir análisis parcial (`--data-only`, `--code-only`) para desbloquear trabajo si un tipo de archivo falla | Should |
| FR-A-14 | Cruzar el informe contra un baseline de calibración para ajustar la estimación | Could (S7+) |

### 6.1 Features de VFP que se detectan como riesgo

| Feature | Detección | Severidad | Recomendación en el informe |
|---|---|---|---|
| `SQLEXEC`, `SQLCONNECT`, ODBC | Texto en PRG/SCX | Alta | "Lógica acoplada a base externa: revisar antes de migrar" |
| `CREATEOBJECT` con ActiveX/COM | PRG/SCX | Alta | "Dependencia Windows/terceros: reemplazo manual" |
| `DECLARE ... IN ... DLL` | PRG | Alta | "Llamada nativa: no portable" |
| Sustitución de macros `&` | PRG | Media | "Evaluación dinámica: requiere revisión manual" |
| `EVALUATE`, `EXECSCRIPT` | PRG | Media | "Código dinámico: no traducible automáticamente" |
| Campos `G`, `P`, `W` (OLE/blob) | DBF/DBC | Media | "Contenido binario: se preserva en cuarentena" |
| Report Writer avanzado / controles OLE en FRX | FRX | Media | "Layout no reproducible automáticamente" |
| Binarios `.APP`/`.EXE`/`.FLL`/`.OCX` | Inventario | Alta | "Sin fuentes: no migrable" |
| Sin DBC (tablas libres) | Estructura | Baja | "Sin integridad declarada: revisar relaciones por código" |
| Codepage no declarado (`0x00`) | Header DBF | Media | "Encoding asumido: validar con el cliente" |

---

## 7. Requisitos no funcionales

| ID | Requisito | Verificación |
|---|---|---|
| NFR-A-01 | Análisis completo de Tastrade en ≤ 60 s en una notebook de referencia | Medición en CI local |
| NFR-A-02 | Nunca modifica archivos de entrada | Hash del directorio antes/después |
| NFR-A-03 | Un archivo corrupto no aborta la corrida: se registra y se sigue | Test con fixture truncado |
| NFR-A-04 | Salida determinista (mismo hash en 2 corridas) | Test de determinismo |
| NFR-A-05 | Funciona sin conexión a red ni base de datos | Corrida en contenedor sin red |
| NFR-A-06 | Sin dependencia de VFP instalado | Máquina sin VFP |
| NFR-A-07 | Todo error incluye archivo, causa y acción sugerida | Revisión de mensajes |

---

## 8. Criterios de aceptación

### AC-A-01 · Análisis completo de Tastrade
```gherkin
Dado un proyecto VFP 9 con .pjx, .dbf, .dbc, .prg, .scx, .vcx y .frx
Cuando ejecuto "vfpmig analyze <ruta> --full"
Entonces se genera informe.json válido contra informe.schema.v1.json
Y se genera informe.md, tablas.csv, estimacion.csv y grafo-dependencias.json
Y la corrida termina con código 0 aunque existan advertencias
Y ningún archivo de entrada fue modificado
```

### AC-A-02 · Cobertura declarada
```gherkin
Dado un proyecto con archivos ilegibles o no soportados
Cuando ejecuto el análisis
Entonces la sección cobertura informa el 100% de los archivos clasificados
Y cada archivo no soportado aparece en no_soportado con su motivo
Y el porcentaje de cobertura se muestra en el resumen ejecutivo de informe.md
```

### AC-A-03 · Reconciliación de inventario de datos
```gherkin
Dado el DBC y los DBF de Tastrade
Cuando ejecuto "--data-only"
Entonces el número de tablas del informe coincide con las tablas del DBC
Y para cada tabla se informan registros totales, activos y borrados
Y las relaciones persistentes del DBC aparecen como aristas del grafo
Y toda diferencia entre header y lectura real se informa como advertencia
```

### AC-A-04 · Detección de riesgos
```gherkin
Dado un PRG con SQLEXEC y un FRX con un control OLE
Cuando ejecuto el análisis
Entonces ambos hallazgos aparecen en riesgos con severidad Alta y recomendación
Y el resumen ejecutivo los cuenta por severidad
```

### AC-A-05 · Estimación trazable
```gherkin
Dado un informe completo
Cuando leo estimacion.csv
Entonces cada fila tiene horas bajo, esperado y alto, módulo y supuestos
Y el total tiene nivel de confianza y fecha de calibración
Y si no hay baseline, la confianza se declara "baja (sin calibrar)"
```

### AC-A-06 · Determinismo
```gherkin
Dado el mismo proyecto y la misma configuración
Cuando ejecuto el análisis dos veces
Entonces informe.json, grafo-dependencias.json y tablas.csv tienen el mismo hash
Y solo difieren los campos declarados volátiles (run_id, generado_en, duración)
```

### AC-A-07 · Análisis parcial resiliente
```gherkin
Dado un proyecto donde todos los .scx están corruptos
Cuando ejecuto "--data-only --code-only"
Entonces el análisis de datos y código se completa
Y los .scx se reportan como ilegibles
Y el código de salida es 0 con advertencias
```

---

## 9. Casos borde conocidos

| ID | Caso | Comportamiento esperado |
|---|---|---|
| EC-A-01 | `.FPT` faltante o truncado | Memo se reporta vacío con advertencia `memo_ilegible`; la corrida continúa |
| EC-A-02 | DBF sin registros | Tabla válida con 0 filas; no es error |
| EC-A-03 | Header con `record_count` distinto del real | Se informa la diferencia; se usa el conteo leído |
| EC-A-04 | Codepage `0x00` o desconocido | Se asume 850 (configurable) y se registra `encoding_asumido` |
| EC-A-05 | Byte inválido para el codepage declarado | Se decodifica con reemplazo, se cuenta en `transformaciones` |
| EC-A-06 | `_NullFlags` presente con campos nullables | Se marca `nullable: true` en el campo correspondiente |
| EC-A-07 | Nombre de archivo en mayúsculas/minúsculas mezcladas | Se descubre igual (case-insensitive en Windows) |
| EC-A-08 | Ruta con acentos, `ñ`, espacios o caracteres Unicode | Se procesa sin error; se normaliza en el JSON como UTF-8 |
| EC-A-09 | `.PJX` que referencia archivos ausentes | El archivo se lista como `faltante` con severidad Alta |
| EC-A-10 | `.PRG` con `#INCLUDE` inexistente | Se registra `include_no_resuelto`; el resto del PRG se parsea |
| EC-A-11 | PRG con sustitución de macros anidada | Se detecta como riesgo; el LOC se cuenta igual; no se intenta resolver |
| EC-A-12 | SCX con `BASECLASS` desconocida o clase de librería ausente | Objeto se reporta con `herencia_no_resuelta` |
| EC-A-13 | FRX con expresiones compuestas o funciones definidas por usuario | Expresión se guarda como texto crudo + marca `expresion_no_analizada` |
| EC-A-14 | Formulario con `RecordSource` asignado en runtime | Se reporta `datasource_dinamico`; la tabla no se vincula en el grafo |
| EC-A-15 | Archivo bloqueado por otro proceso | Error accionable por archivo; se continúa con el resto |
| EC-A-16 | Proyecto con 2 archivos con el mismo nombre lógico | Se desambigua por ruta relativa y se advierte |
| EC-A-17 | `.DBC` sin stored procedures | Sección vacía, no error |
| EC-A-18 | Tabla con más de 255 campos o nombres > 63 caracteres | Se advierte el riesgo de truncamiento al migrar a PostgreSQL |
| EC-A-19 | Tabla con nombre que es palabra reservada de SQL | Se advierte; el override de renombre es obligatorio para migrar |
| EC-A-20 | Proyecto vacío o ruta inexistente | Error con código de salida ≠ 0 y mensaje claro |

---

## 10. Modelo de estimación (v0)

La estimación es una **heurística explícita**, no una promesa. Su valor está en ser comparable y recalibrable.

```
horas_esperadas = Σ (cantidad_objeto_tipo × factor_tipo × factor_complejidad)
rango = [horas_esperadas × 0.6, horas_esperadas × 1.8]
```

- `factor_tipo`: hipótesis inicial por tipo de objeto (tabla, formulario simple, formulario con grid, reporte, PRG, clase visual, integración externa). Los valores iniciales son **supuestos declarados**, no datos medidos.
- `factor_complejidad`: derivado de controles por formulario, LOC por procedimiento, cantidad de dependencias y presencia de riesgos altos.
- La calibración es obligatoria después del baseline manual (S7): se recalibran factores y se registra la fecha y el error observado.
- El informe debe declarar: `confianza: baja | media | alta`, `calibrado: sí/no`, `fecha_calibracion`, `supuestos[]`.
- Prohibido publicar un único número sin rango.

**Criterio de utilidad:** el rango debe contener el tiempo real del baseline manual del slice. Si no lo contiene, la estimación se corrige y se documenta el desvío.

---

## 11. Métricas del analizador

| Métrica | Dónde se mide |
|---|---|
| % archivos clasificados / soportados | `informe.json → cobertura` |
| Objetos por tipo y LOC | `informe.json → logica`, `ui` |
| Hallazgos por severidad | `riesgos` |
| Relaciones DBC vs FKs propuestas | `datos.relacion`, `tablas.csv` |
| Tiempo de corrida por tipo | `corrida.json` |
| Desvío de estimación vs baseline | `docs/metricas/` |

---

## 12. Dependencias y riesgos específicos

| Dependencia | Impacto si falta |
|---|---|
| Muestra real de Tastrade | Se trabaja con fixtures sintéticos; la cobertura real se declara menor |
| Documentación del formato SCX/VCX/FRX | Parsing por ingeniería inversa: más lento, se acota a propiedades usadas |
| VFP 9 para contrastar | No se puede validar el inventario contra el IDE; se usa doble lector independiente |

Riesgos técnicos principales (detalle en `05-plan-tecnico.md`): R-02 (calidad de parsing de SCX/VCX/FRX) y R-10 (credibilidad de la estimación).

---

## 13. Preguntas abiertas

| ID | Pregunta | Se resuelve en |
|---|---|---|
| OQ-A-01 | ¿Se necesita soportar proyectos de FoxPro 2.x sin DBC? | S2, según lo que aparezca en Tastrade |
| OQ-A-02 | ¿El cliente valora un PDF del informe o alcanza Markdown/CSV? | S12 (pitch) |
| OQ-A-03 | ¿Se agrega detección de formularios generados dinámicamente? | S4, solo si aparece en Tastrade |
