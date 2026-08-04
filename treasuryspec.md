# Especificación — Tablero de Planeación de Tesorería (Cuentas por Pagar)

> Estándar de datos y renderización para `resumen_pagos_tesoreria.html`.
> Objetivo: que cualquier persona pueda **regenerar el tablero con datos frescos** y
> **mantener una apariencia consistente**. Última actualización: 2026-07-31.

---

## 1. Objetivo del entregable

Tablero HTML autocontenido (un solo archivo, sin dependencias externas) para planear la
salida de caja de cuentas por pagar. Responde tres preguntas:

1. **¿Cuánto y cuándo se paga?** — calendario de egresos por **semana del mes** (driver = fecha de entrega).
2. **¿A quién / en qué?** — filtros por **proveedor**, **tipología de gasto**, **centro** y **moneda**.
3. **¿Cuánto se espera pagar hacia adelante?** — sección de **forecasting** de egresos.

Debe unificar **COP + moneda extranjera (USD/EUR)** en una vista consolidada en pesos.

---

## 2. Fuente de datos

- Vista SAP HANA Cloud: `TIENDAS_D1_HDI_DB_1.KOBA_COMPRA_ME2M_VIEW`.
- Queries base (idénticos salvo el filtro de moneda):
  - `queries/comprasCOP.sql` → `CD_WAERS = 'COP'`
  - `queries/comprasnotCOP.sql` → `CD_WAERS <> 'COP'`
- Filtro de periodo estándar: `CD_EJERCICIO = '2026' AND CD_PERIODO = '04'`.
- Conexión: `hana_koba_compra.py` + `.env` (`HOST`, `PORT`, `USER`, `PASSWORD`).
  Los valores del `.env` vienen **entre comillas** → hacer `strip('"')` al parsear.
  Requiere `hdbcli`, `pandas`, `openpyxl`. En Windows invocar Python con **`py`** (no `python`).

### Reglas de negocio de los campos (verificadas)

| Concepto | Regla |
|---|---|
| **Valor a pagar** | `VL_TOTAL_CALCULADO` (alias `Valor_Neto_Pedido2`); si es nulo, `VL_NETWR`. |
| **Driver temporal** | `FE_EINDT` (Fecha de entrega). Determina mes y semana del egreso. |
| **Tipología de gasto** | `CD_BSART` (clase de documento). `GRUPO_ARTICULOS`/`MATKL` viene **vacío** — no usar. |
| **Centro** | `CD_CENTRO` (25 centros: 6A00…6AI1). |
| **Proveedor** | `NM_BP`; nulo → `(Sin proveedor)`. Limpiar mojibake `�` → `N`/`Ñ`. |
| **Moneda en blanco** (`CD_WAERS=''`) | Compras domésticas en pesos → **tratar como COP**. |
| **Líneas con valor 0** | Excluir del cubo. |

### Semana del mes (bucketing estándar)

`LEAST(5, FLOOR((DAYOFMONTH(FE_EINDT)-1)/7)+1)` →
S1: días 1–7 · S2: 8–14 · S3: 15–21 · S4: 22–28 · S5: 29–31.

---

## 3. Extracción y agregación (crítico)

⚠️ **No traer líneas crudas.** El filtro de periodo devuelve ≈**15,5 millones de líneas COP**
(~1,03 billones COP). Se debe **agregar en HANA con `GROUP BY`**; el resultado (~1.099 filas)
es lo que se embebe en el HTML.

Query de agregación estándar (una sola consulta para COP + USD + EUR):

```sql
SELECT
    CD_WAERS AS MONEDA,
    CD_CENTRO AS CENTRO,
    YEAR(FE_EINDT)  AS Y,
    MONTH(FE_EINDT) AS M,
    LEAST(5, FLOOR((DAYOFMONTH(FE_EINDT)-1)/7)+1) AS W,
    CD_BSART AS TIPO,
    NM_BP    AS PROV,
    SUM(COALESCE(VL_TOTAL_CALCULADO, VL_NETWR)) AS VAL,
    COUNT(*) AS N,
    COUNT(DISTINCT CD_EBELN) AS NDOC
FROM TIENDAS_D1_HDI_DB_1.KOBA_COMPRA_ME2M_VIEW
WHERE CD_EJERCICIO = '2026' AND CD_PERIODO = '04' AND FE_EINDT IS NOT NULL
GROUP BY CD_WAERS, CD_CENTRO, YEAR(FE_EINDT), MONTH(FE_EINDT),
         LEAST(5, FLOOR((DAYOFMONTH(FE_EINDT)-1)/7)+1), CD_BSART, NM_BP
```

Post-proceso en Python: `''`→`COP`, nulos→`(Sin ...)`, `strip('�')`, descartar `VAL=0`,
`round(v,2)`. Volcar a `cube.json`.

### Modelo del cubo (registro embebido)

```json
{ "m":"COP", "c":"6A10", "y":2026, "mo":4, "w":2, "t":"NB",
  "p":"(Sin proveedor)", "cat":"Lacteos y huevos", "v":242270000000.0, "n":464167 }
```

| clave | significado |
|---|---|
| `m` | moneda (`COP`/`USD`/`EUR`) |
| `c` | centro |
| `y`,`mo`,`w` | año, mes (1–12), semana del mes (1–5) |
| `t` | tipología (`CD_BSART`) |
| `p` | proveedor |
| `cat` | categoría derivada del texto breve (ver §6b) |
| `v` | valor en la moneda nativa |
| `n` | # líneas |

La agregación real añade la categoría vía `CASE` (§6b). Solo `v` y `n` son aditivos.

---

## 4. Estándar de renderización

Un solo archivo `.html` con `<style>` y `<script>` inline. **Sin librerías externas, sin CDNs**
(los gráficos se dibujan con HTML/SVG a mano). Datos embebidos como `const DATA = [...]`.

### 4.1 Paleta y temas (obligatorio)
- Variables CSS por rol (`--surface`, `--ink`, `--accent`, rampa `--s0..--s6`, `--series-2`).
- **Soporte claro/oscuro**: definir los valores dark bajo `@media (prefers-color-scheme: dark)`
  **y** `:root[data-theme="dark"]`.
- Serie principal: **azul** (`--accent`). Segunda serie (proyección/línea): **naranja** (`--series-2`).
- Rampa secuencial azul `--s1..--s6` para el heatmap del calendario (intensidad ∝ monto).
- Tipografía: `system-ui`. Cifras alineadas con `font-variant-numeric: tabular-nums`.

### 4.2 Formato de cifras (obligatorio)
- Compacto es-CO en tarjetas/celdas/ejes: `Intl.NumberFormat('es-CO',{notation:'compact',maximumFractionDigits:2})`
  → `k` (miles), `M` (millones), `B` (billones). Documentar la leyenda en el encabezado.
- Valor completo en **tooltips**: `Intl.NumberFormat('es-CO',{maximumFractionDigits:0})`.
- Prefijo de moneda visible en KPIs (`COP`, `USD`, `EUR`).

### 4.3 Interacción
- **Tooltip** en toda marca de dato (`data-tip="titulo|valor|contexto"`, separado por `|`).
- Filtros en una fila superior; tablas ordenables por encabezado.
- Ejes/grid recesivos; etiqueta de eje Y con **margen izquierdo suficiente** (`pl≈96`) para no
  cortar cifras largas tipo `636,64 mil M`.

### 4.4 Secciones (orden estándar)
1. **Encabezado** — título, fuente, leyenda de cifras.
2. **Controles** — Moneda/Vista · TRM USD→COP · TRM EUR→COP · Tipología · Categoría · Centro · Buscar contraparte · Proveedor · Limpiar.
3. **KPIs** — Total a pagar · Proveedores · Líneas de pedido (con # categorías) · Ticket promedio/línea. *(No usar `COUNT(DISTINCT)` sumado en el cubo — no es aditivo; ver §6b.)*
4. **Obligaciones por semana del mes** — con **selector de Mes de entrega** (default = mes de mayor obligación). El mes elegido se desglosa por **semana (S1–S5) × tipología** (heatmap). Las órdenes de meses anteriores/posteriores **no** se desglosan por semana: se resumen en filas etiquetadas **Compromiso anterior** / **Compromiso futuro** (solo total). Así la tabla coincide con el filtro de mes.
5. **Forecasting de egresos** — ver §5.
6. **Saldo por proveedor (Top 12)** — barras.
7. **Detalle por proveedor** — tabla ordenable.
8. **Notas metodológicas** — supuestos y caveats visibles para el usuario.

---

## 5. Filtros y unificación de monedas

- **Vistas**: `COP`, `USD`, `EUR`, `Consolidado (COP)` (default).
- **Consolidado**: convierte USD y EUR a COP con **TRM editables** en el encabezado
  (defaults referenciales 4000 / 4350 — ajustar a la TRM del día). COP nativo se pasa 1:1.
- **Filtros encadenados** (cascada): las opciones de **Categoría** dependen de Vista + Tipología;
  **Centro** de Vista + Tipología + Categoría; **Proveedor** de Vista + Tipología + Categoría +
  Centro + búsqueda. "Limpiar filtros" resetea todo salvo la vista.
- **Buscar contraparte**: input de texto que filtra por subcadena (case-insensitive) sobre el
  nombre del proveedor; además estrecha las opciones del combo de Proveedor. Escribir en él
  limpia la selección exacta del combo.
- Toda sección se recalcula client-side desde `filtered()`.

## 6b. Categoría (derivada del texto breve)

- La granularidad de material/texto explota el cubo (≈327k filas / 2.646 textos), así que **no**
  se filtra por texto crudo: se deriva una **Categoría** a partir de `TX_MATERIAL`.
- **Clasificación en SQL**: `build_tablero.py` genera una expresión `CASE` a partir de la
  taxonomía `CATEGORIES` (lista ordenada de `(categoría, [palabras clave])`); gana la primera
  categoría cuya palabra clave aparezca; el resto cae en `Otros`. Se hace en HANA para que el
  `COUNT`/`SUM` por grupo sea correcto y el cubo quede pequeño (~8.3k filas, 19 categorías).
- **Mojibake**: los acentos vienen como `�` en la vista. Las palabras clave usan el comodín `_`
  de `LIKE` en la posición acentuada (`JAB_N`, `CART_N`, `HIGI_NICO`) para cubrir acento,
  mojibake y ASCII a la vez.
- **Empaque y envases**: en COP domina el material de empaque (cartones Tetra Pak `CART_N TBA`,
  tapas `RECAP`/`COMPOUND`) — ~68% del valor; sin esa categoría, `Otros` subía a ~72%. Con la
  taxonomía actual `Otros` ≈ 4%. Afinar en el set `CATEGORIES`.
- **Métrica no aditiva**: `COUNT(DISTINCT CD_EBELN)` deja de usarse — al partir por categoría, una
  orden que abarca varias categorías se contaría varias veces (inflaba el KPI a millones). Se
  reportan **líneas** (`n`, aditivo) y **valor** (`v`); el # de categorías/centros se calcula
  client-side con `Set`.

---

## 6. Forecasting de egresos (metodología)

- **Barras sólidas = comprometido** por mes de entrega (órdenes ya registradas): es el cronograma
  real de caja, **no** estimación.
- **Barras rayadas = proyección**; **línea punteada naranja = media móvil 3M** (tendencia histórica).
- Controles: **horizonte** (3/6/12 meses), **escenario** (pesimista/base/optimista),
  **% crecimiento mensual** editable, **base de proyección**.
- **Base de proyección**:
  - `Promedio 2026` (**default, recomendado**): media de los meses con compromiso en la ventana
    de 12 meses = run-rate representativo. Se prefiere porque el backlog de meses lejanos aún no
    tiene órdenes colocadas.
  - `3M reciente`: media móvil de los últimos 3 meses (refleja el agotamiento del backlog; subestima).
- Proyección mes _k_ = `base × (1 + crecimiento)^k`.
- **Caveat obligatorio en notas**: al ser un único periodo (04/2026), la proyección es indicativa;
  recalibrar con más periodos. El pico real de entregas se concentra en abril 2026.

---

## 7. Cómo regenerar

### Script único (recomendado)

```bash
py build/build_tablero.py                              # ejercicio 2026, periodo 04 (defaults)
py build/build_tablero.py --ejercicio 2026 --periodo 05
```

`build/build_tablero.py` ejecuta el flujo: conecta a HANA (`.env`) → agrega el cubo (§3) +
el texto breve (§6b) → cura → inyecta en **`build/tablero_template.html`** y escribe
**`resumen_pagos_tesoreria.html`** (en la raíz). El texto del periodo del HTML es **dinámico**
(placeholders `__EJERCICIO__` / `__PERIODO__`), así que refleja los parámetros del build.
Los logs muestran pasos con tiempos y el cuadre de totales al final. Resuelve rutas solo
(funciona desde cualquier cwd).

**Placeholders de la plantilla** (todos deben existir; el build falla si falta alguno):
`__DATA__` (cubo), `__EJERCICIO__`, `__PERIODO__`.

**Estructura de archivos:**
```
Finanzas/
├── .env                          # credenciales HANA (en la raíz)
├── resumen_pagos_tesoreria.html  # SALIDA generada (no editar a mano)
├── treasuryspec.md               # esta especificación
├── queries/                      # comprasCOP.sql, comprasnotCOP.sql, ...
└── build/
    ├── build_tablero.py          # orquestador
    └── tablero_template.html     # PLANTILLA — toda mejora de UI/render va aquí
```

### Validación posterior (recomendada)
- `node --check` sobre el `<script>` extraído (sintaxis JS).
- Comparar los totales impresos contra un `SUM` de control en HANA.
- **Render**: `msedge --headless=new --screenshot` y revisar la imagen
  (colisiones de etiquetas, corte del eje Y, layout responsive).

---

## 8. Caveats conocidos

- `doc` (# documentos) puede sobrecontar levemente si una orden abarca varios grupos del cubo.
- Centros y tipologías se muestran con su **código SAP** (6A10, ZIMP…). Si hay tabla de descripciones,
  mapear para etiquetas legibles.
- Fechas de entrega históricas (2023–2025) aparecen en el calendario por diseño (driver = `FE_EINDT`);
  son backlog/entregas pasadas del periodo consultado.
- TRM por defecto son **referenciales**, no oficiales.
