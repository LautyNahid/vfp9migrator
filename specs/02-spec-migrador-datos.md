# Spec 02 — Migrador de datos DBF/DBC → PostgreSQL

| Campo | Valor |
|---|---|
| Componente | `tooling/` → `vfp_migrator.migrator` |
| Versión | 1.0 |
| Estado | Aprobada para implementación (sprint 5–6) |
| Sprints | S5 (esquema), S6 (datos y reconciliación), S11 (endurecimiento) |
| Depende de | `00-constitucion.md`, `01-spec-analizador.md` (contrato de datos) |
| Especificado por | Pasante |

---

## 1. Propósito

Llevar el 100% de las tablas de un sistema VFP a PostgreSQL **sin pérdida silenciosa**, resolviendo las particularidades del formato (encodings, memos, fechas vacías, borrados, índices, nulos) y produciendo evidencia de que la migración es correcta.

El resultado no es solo una base: es un paquete auditable (`schema.sql` + datos + loader + reconciliación) que se puede revisar, reejecutar y entregar.

**No es** un ETL en tiempo real ni una sincronización continua. Es una migración por lotes, de una sola pasada, idempotente.

---

## 2. Alcance

### 2.1 Dentro
- Lectura de tablas libres (`.DBF`) y de tablas contenidas en `.DBC`.
- Resolución de codepages (850, 1252, 437, 1250, 1251) con override por archivo.
- Campos: `C`, `V`, `N`, `F`, `I`, `B`, `Y`, `D`, `T`, `L`, `M`, `G`, `P`, `W`, `0` (`_NullFlags`), `+` (autoincrement).
- Borrado lógico: exclusión de la tabla principal + exportación a cuarentena.
- Índices `.CDX`: identificación de claves candidatas → PK; resto → índices de rendimiento opcionales.
- Relaciones persistentes del DBC → FKs validadas.
- Generación de esquema con overrides (renombres, tipos, descartes, columnas adicionales).
- Carga idempotente por lote, con transacción y rollback ante fallo.
- Informe de reconciliación por tabla y global.

### 2.2 Fuera
- Sincronización incremental o CDC (change data capture).
- Migración de stored procedures, triggers o vistas de VFP (se documentan, no se traducen).
- Migración de datos binarios OLE a un formato funcional: se preservan en cuarentena.
- Optimización para tablas > 1.000.000 de registros.
- Limpieza de datos de negocio (deduplicar clientes, normalizar direcciones): se reporta, no se corrige.
- Escritura en el origen: solo lectura, igual que el analizador.

---

## 3. Flujo

```
DBF/DBC + overrides
      │
      ├─ 1. Introspección ──────► mapping.effective.yaml + hallazgos
      ├─ 2. Derivación de esquema ► schema.sql (+ cuarentena)
      ├─ 3. Extracción ──────────► data/<tabla>.csv (UTF-8)
      ├─ 4. Carga ───────────────► PostgreSQL (transacción por corrida)
      └─ 5. Reconciliación ──────► reconciliacion.json / .md
```

Cada etapa es un subcomando independiente y también corre en pipeline (`vfpmig migrate all`). Las etapas 1–3 no requieren base de datos; la 4 sí; la 5 compara archivos contra la base.

---

## 4. Contrato de artefactos

| Artefacto | Contenido | Reejecutable |
|---|---|---|
| `mapping.effective.yaml` | Mapeo final aplicado: tabla, campo, tipo origen, tipo destino, transformaciones, descartes | Sí, es la entrada de auditoría |
| `schema.sql` | DDL completo: tablas, PK, FK, índices, comentarios, tablas de cuarentena y de auditoría | Sí, idempotente |
| `data/<tabla>.csv` | Datos activos, UTF-8, RFC 4180, orden estable por PK o `_legacy_recno` | Sí (byte a byte) |
| `data/<tabla>__deleted.csv` | Registros con marca de borrado + metadatos de importación | Sí |
| `data/_migracion_metadata.csv` | Tabla, codepage, registros header, leídos, borrados, hash | Sí |
| `load` (comando) | Carga transaccional desde CSVs a PostgreSQL | Sí, idempotente |
| `reconciliacion.json` / `.md` | Evidencia: conteos, sumas, nulos, huérfanos, hashes, veredicto | — |

Nombres: las tablas y columnas destino son `snake_case` en inglés cuando el override lo define; por defecto se preserva el nombre original en `snake_case` (sin traducir), para que el cliente reconozca sus datos. El renombre es explícito, nunca automático.

---

## 5. Mapeo de tipos

| Tipo VFP | Condición | Tipo PostgreSQL | Notas |
|---|---|---|---|
| `C(n)` | n ≤ 254 | `varchar(n)` | Se preservan espacios; se cuentan los finales |
| `V(n)` | n ≤ 255 | `varchar(n)` | Igual que `C`, sin padding |
| `N(w,d)` | d = 0 y valor dentro de int64 | `bigint` | Validar rango real de datos antes de decidir |
| `N(w,d)` | d > 0 o fuera de int64 | `numeric(w,d)` | Nunca `float` para valores monetarios |
| `F(w,d)` | — | `double precision` | Semántica binaria; se marca para revisión si se usa como dinero |
| `I` | — | `integer` | |
| `B` | — | `double precision` | |
| `Y` | — | `numeric(19,4)` | Moneda; 4 decimales fijos |
| `D` | valor válido | `date` | `00000000`/blancos → `NULL` (contado) |
| `D` | vacío | `date` NULL | Conteo por campo en reconciliación |
| `T` | — | `timestamp` (sin zona) | VFP no guarda zona; no se convierte en silencio |
| `L` | — | `boolean` | `?` (desconocido) → `NULL` si el campo es nullable |
| `M` | texto | `text` | UTF-8; memo binario → cuarentena |
| `G`, `P`, `W` | — | Sin columna en la tabla principal | Se preserva en `<tabla>__binarios` con `_recno` y bytes |
| `0` (`_NullFlags`) | — | No se migra | Se usa para marcar nullabilidad real |
| `+` (autoincrement) | — | `bigint` | Se preservan los valores; la secuencia se reposiciona al final |

Reglas adicionales:
- Longitud de identificador > 63 bytes: se trunca con hash corto y se registra el renombre en el mapeo.
- Palabra reservada de PostgreSQL: se renombra con sufijo `_` y se registra.
- Colisión de nombres al pasar a `snake_case`: se desambigua con sufijo numérico y se registra.
- Columnas de auditoría en cada tabla migrada (opcionales por override, activadas por defecto): `_legacy_recno bigint`, `_migrated_at timestamptz`.

---

## 6. Políticas de datos

### 6.1 Encoding
1. Se lee la marca de codepage del header del DBF (byte 29).
2. Se decodifica con la tabla de codepages soportada: 850, 1252, 437, 1250, 1251.
3. Codepage `0x00` o desconocido: se usa el default configurado (850), se marca `encoding_asumido` y se advierte.
4. Byte inválido para el codepage declarado: se decodifica con carácter de reemplazo, se cuenta por campo y se reporta. Nunca se descarta la fila.
5. Override por archivo o por tabla en el YAML; tiene prioridad sobre el header.
6. Salida siempre UTF-8. La normalización Unicode (NFC/NFD) no se aplica por defecto; si un override la pide, se registra.

### 6.2 Nulos y fechas vacías
- `_NullFlags` determina nullabilidad real por campo; los campos sin null flag se consideran `NOT NULL` solo si los datos lo confirman al 100%.
- Fecha vacía → `NULL` + conteo. No se usa `0001-01-01` ni `1900-01-01` como reemplazo.
- `L` desconocido (`?`) → `NULL` si el campo admite nulos; si no, se reporta y se usa `false` con advertencia.

### 6.3 Borrado lógico
- Los registros con marca `0x2A` no se cargan en la tabla principal.
- Se exportan a `<tabla>__deleted` con todas sus columnas + `_legacy_recno` + `_deleted_reason = 'logical_delete'`.
- Se cuentan en la reconciliación como categoría separada. El total (activos + borrados) debe coincidir con el header (o la diferencia debe estar explicada).

### 6.4 Memos
- Memo de texto: se decodifica y se carga en `text`.
- Memo con contenido binario (contiene bytes de control o falla la decodificación): se envía a `<tabla>__binarios` con su `_recno` y `_field`; se reporta.
- Bloque memo huérfano o puntero inválido: se registra como `memo_ilegible`; el campo queda `NULL`; la fila se conserva.

### 6.5 Claves e índices
- **PK candidata:** índice primario o candidato (único, sin nulos) del `.CDX`/`.DBC`, o el definido por override.
- **Sin PK:** se agrega `id bigint generated always as identity` como PK técnica, se conserva `_legacy_recno` y se advierte que la tabla no tenía clave declarada.
- **Duplicados en la clave candidata:** no se puede crear PK; se crea índice único parcial sobre las filas válidas y se reportan los duplicados con sus `_legacy_recno` para decisión humana. Nunca se descarta una fila en silencio.
- **FK desde relaciones del DBC:** se valida la integridad. Si hay huérfanos, se crea la FK como `NOT VALID` y se reporta el conteo y una muestra; si no hay huérfanos, se crea validada.
- **Índices no únicos:** se migran solo los declarados en el override; el resto se documenta (no se inventan índices).
- **CDX con colación/expresión:** se reporta como `indice_no_migrable`; no se traduce.

### 6.6 Idempotencia y transacción
- La carga corre en una transacción única; si falla, rollback total.
- Modos: `--recreate` (drop + create + load, default en desarrollo) y `--upsert` (merge por PK, para reruns sobre datos existentes).
- Los CSV se regeneran siempre desde el origen y se comparan por hash: si no cambiaron, la etapa de extracción no se rehace (cache por hash de entradas y versión).
- Orden de filas estable: por PK si existe, si no por `_legacy_recno`.

---

## 7. Reconciliación

Por tabla:

| Métrica | Regla |
|---|---|
| Registros en header | Leído del DBF |
| Registros leídos / activos / borrados | Suma debe igualar leídos |
| Diferencia header vs leídos | Debe ser 0 o estar explicada con causa |
| Nulos por campo nullable | Conteo origen vs destino |
| `min`, `max` y `sum` por campo numérico/moneda | Origen vs destino, tolerancia 0 |
| `min`/`max` por fecha y datetime | Origen vs destino |
| Claves distintas y duplicados | Origen vs destino |
| Huérfanos por FK | Conteo + muestra |
| Hash de la tabla canónica | Origen (CSV generado) vs destino (re-exportado) |

Global: totales por categoría, transformaciones aplicadas, warnings, veredicto.

**Veredicto:**
- `OK` — 0 diferencias no explicadas y 0 warnings críticos.
- `OK_CON_ADVERTENCIAS` — diferencias explicadas y registradas.
- `FALLA` — cualquier diferencia no explicada; la migración no se considera entregable.

---

## 8. Criterios de aceptación

### AC-M-01 · Esquema completo
```gherkin
Dado el DBC de Tastrade con N tablas
Cuando ejecuto "vfpmig migrate schema"
Entonces schema.sql contiene N tablas activas + cuarentenas necesarias
Y se aplica en un PostgreSQL vacío sin errores
Y cada tabla y columna tiene su entrada en mapping.effective.yaml
Y todo campo no mapeado aparece en el informe con motivo
```

### AC-M-02 · Migración completa y sin pérdidas
```gherkin
Dado el esquema aplicado y los DBF de origen
Cuando ejecuto "vfpmig migrate data --load"
Entonces se cargan todas las tablas en una transacción
Y la suma de activos + borrados + binarios + errores explicados iguala el total leído
Y no existe ninguna fila descartada sin registro
```

### AC-M-03 · Reconciliación
```gherkin
Dado una carga terminada
Cuando ejecuto "vfpmig migrate reconcile"
Entonces se genera reconciliacion.json con las métricas de la sección 7
Y el veredicto es OK u OK_CON_ADVERTENCIAS
Y toda diferencia tiene causa y cantidad
```

### AC-M-04 · Idempotencia
```gherkin
Dado una migración ya ejecutada
Cuando vuelvo a ejecutarla con la misma configuración
Entonces los CSV y schema.sql tienen el mismo hash
Y la base queda con los mismos conteos y sumas
Y el segundo run no duplica filas
```

### AC-M-05 · Encoding
```gherkin
Dado un DBF con codepage 850 y textos con acentos y ñ
Cuando migro
Entonces los valores en PostgreSQL son UTF-8 correctos
Y no hay caracteres de reemplazo si el byte era válido en 850
Y cada sustitución está contada en el informe
```

### AC-M-06 · Fechas vacías y borrados
```gherkin
Dado un DBF con fechas 00000000 y registros marcados como borrados
Cuando migro
Entonces las fechas quedan NULL y el conteo por campo está en la reconciliación
Y los borrados están en <tabla>__deleted con su _legacy_recno
Y no aparecen en la tabla principal
```

### AC-M-07 · Integridad referencial
```gherkin
Dado el DBC con relaciones persistentes
Cuando genero el esquema
Entonces cada relación produce una FK
Y si hay huérfanos, la FK es NOT VALID y el conteo está en el informe
Y si no hay huérfanos, la FK queda validada
```

### AC-M-08 · Reversibilidad operativa
```gherkin
Dado un fallo en la carga de la tabla k
Cuando el loader termina con error
Entonces la transacción hace rollback total
Y el informe indica la tabla, la fila y la causa
Y la base queda en el estado previo
```

---

## 9. Casos borde conocidos

| ID | Caso | Comportamiento esperado |
|---|---|---|
| EC-M-01 | Codepage declarado no coincide con los bytes | Detección heurística, override posible, advertencia con muestra |
| EC-M-02 | Dos campos con el mismo nombre tras `snake_case` | Desambiguación con sufijo y registro en el mapeo |
| EC-M-03 | Nombre de tabla > 63 caracteres | Truncado con hash; renombre registrado |
| EC-M-04 | Tabla llamada `user`, `order`, `select`, etc. | Renombre con `_` y advertencia; el mapeo lo refleja |
| EC-M-05 | `N(20,0)` con valores > int64 | Se promueve a `numeric(20,0)`; se reporta |
| EC-M-06 | `N` con basura (letras, `*`) en un campo numérico | Fila se conserva; valor a `NULL` o cuarentena de valor; conteo y muestra |
| EC-M-07 | Fecha con año 0 o fuera de rango de PostgreSQL | `NULL` + registro en cuarentena de valores; nunca aborta la tabla |
| EC-M-08 | `T` con milisegundos y día juliano inválido | `timestamp` válido o cuarentena; se reporta |
| EC-M-09 | `M` con 0 bytes o puntero a bloque inexistente | `NULL` + `memo_ilegible` |
| EC-M-10 | `M` con contenido binario (imagen, OLE) | Cuarentena en `<tabla>__binarios`; conserva bytes |
| EC-M-11 | PK duplicada o con nulos | PK no se crea; índice único parcial; duplicados listados |
| EC-M-12 | Registros borrados con PK duplicada respecto de activos | Cuarentena separada; no colisiona con la principal |
| EC-M-13 | Tabla sin `.CDX` ni PK | Surrogate `id` + `_legacy_recno` + advertencia |
| EC-M-14 | FK con huérfanos | FK `NOT VALID` + conteo + muestra de 20 casos |
| EC-M-15 | DBF con header corrupto (offset de campos inválido) | Se intenta recuperación por heurística; si falla, tabla marcada `ilegible`; el resto continúa |
| EC-M-16 | DBF de dBase III/FoxPro 2.x sin DBC | Se migra como tabla libre; sin relaciones; advertencia |
| EC-M-17 | Campo con `CHR(0)` embebido en texto | Se preserva como byte; PostgreSQL rechaza `\u0000` en `text` → cuarentena de valor y reporte |
| EC-M-18 | Espacios finales significativos en códigos | Se preservan; se advierte el riesgo de comparaciones |
| EC-M-19 | Tabla con 0 registros pero con estructura | Se crea vacía; cuenta en el inventario |
| EC-M-20 | Rerun parcial tras fallo de una tabla | Rollback total; no quedan tablas a medio cargar |
| EC-M-21 | Override apunta a campo inexistente | Error de configuración antes de tocar la base |
| EC-M-22 | Misma tabla referenciada con distinto casing | Se unifica y se advierte |

---

## 10. Requisitos no funcionales

| ID | Requisito | Verificación |
|---|---|---|
| NFR-M-01 | Migración completa de Tastrade (datos) en ≤ 10 min en notebook de referencia | Medición |
| NFR-M-02 | 100% de tablas del DBC procesadas o explícitamente fallidas | Informe |
| NFR-M-03 | Reejecución determinista (hash de CSV y schema) | Test |
| NFR-M-04 | Sin conexión obligatoria para las etapas 1–3 | Corrida sin red/base |
| NFR-M-05 | Errores con tabla, fila, campo, causa y acción | Revisión |
| NFR-M-06 | Cero escritura en el origen | Hash del directorio |

---

## 11. Métricas del migrador

| Métrica | Uso |
|---|---|
| Tablas migradas / totales | Cobertura |
| Filas activas, borradas, en cuarentena | Integridad |
| Campos con override / campos automáticos | Calidad del mapeo |
| Sustituciones de encoding y valores inválidos | Riesgo de datos |
| Huérfanos por FK | Calidad del modelo origen |
| Tiempo por etapa | Performance |
| Veredicto de reconciliación | Puerta de entrega |
