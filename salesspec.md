# Especificación — Tablero de Ventas por Regional (D1)

> Estándar de datos y renderización para `ventas_por_regional.html`.
> Objetivo: regenerar el tablero con datos frescos y mantener apariencia y método
> consistentes. Última actualización: 2026-08-03.

---

## 1. Objetivo del entregable

Tablero HTML autocontenido (un solo archivo, sin dependencias externas) para analizar
la **venta neta por división regional** y responder la pregunta de negocio:

> **¿Con cuánta venta neta va a cerrar D1 en el año en curso (2026)?**

Incluye: barras apiladas por regional, participación (torta/dona), descriptivos generales
y —como pieza central— una **sección de forecast de cierre de año**.

---

## 2. Fuente de datos

- Query base: `queries/ventas.sql`.
- Vista SAP HANA: `KOBA_HDI_DB_1.KOBA_REPORTE_SALES_BY_ITEM_DAY_VIEW` (venta a nivel ítem-día).
- Métrica: **venta neta = `SUM(INGRESO)`**, agregada por mes (`TO_CHAR(FECHA,'YYYY-MM')`) y `DIVISION`.
- Ventana: 2016-01 a la fecha de corte (por defecto 2026-07-31). Los años sin datos
  (2016–2017) llegan en cero y se filtran en la plantilla.
- Conexión: `.env` en la raíz (`HOST`, `PORT`, `USER`, `PASSWORD`; valores entre comillas →
  hacer `strip('"')`). Requiere `hdbcli`. En Windows usar **`py`** (no `python`).

### Regionales (divisiones)

13 divisiones `6010–6130`, mapeadas a código regional:

| Div | Reg | Div | Reg | Div | Reg | Div | Reg |
|---|---|---|---|---|---|---|---|
| 6010 | ATN | 6040 | CNB | 6070 | SAN | 6100 | SAB |
| 6020 | ATS | 6050 | CST | 6080 | BAQ | 6110 | ATO |
| 6030 | BOS | 6060 | VAL | 6090 | EJE | 6120 | VDU |
| | | | | | | 6130 | BON |

Se muestran con su **código** (no hay tabla de nombres largos); mapear si se consigue.

---

## 3. Extracción (crítico)

⚠️ **La vista ítem-día es enorme.** Agregar todo el rango —o incluso **un año completo** de
los años recientes— **excede el límite de memoria de statement de HANA**
(`SAP Note 3191224`: "configured statement memory limit … reached").

**Solución: trocear mes a mes.** `build_ventas.py` ejecuta una consulta por mes
(`FECHA >= inicio_mes AND FECHA < inicio_mes_siguiente`), agrupando solo por `DIVISION`
(13 filas por mes). Son ~127 consultas pequeñas; cada mes cabe en memoria.

```sql
SELECT DIVISION, SUM(INGRESO) AS VENTA
FROM "KOBA_HDI_DB_1"."KOBA_REPORTE_SALES_BY_ITEM_DAY_VIEW"
WHERE FECHA >= '2026-07-01' AND FECHA < '2026-08-01'
GROUP BY DIVISION
```

- **Costo:** ~27 min (los años recientes tienen mucho más volumen; 2024 ≈ 5 min solo).
  Si se necesita más rápido: **paralelizar** los meses (hoy es secuencial).
- No confundir con el patrón de tesorería (una sola agregación server-side): aquí el driver
  es el **límite de memoria**, no el volumen de filas devueltas.

### Modelo de datos embebido

```js
const SALES = {
  regions: ["ATN","ATS","BOS","CNB","CST","VAL","SAN","BAQ","EJE","SAB","ATO","VDU","BON"],
  data: [ { "mes":"2026-07", "ATN":.., "ATS":.., ... "BON":.. }, ... ]  // una fila por mes
};
```

Una fila por mes, una columna por regional (venta neta del mes en COP). La plantilla
descarta los meses con venta total 0.

---

## 4. Estándar de renderización

Un solo `.html` con `<style>`/`<script>` inline. **Sin librerías externas ni CDNs**
(barras, torta y líneas se dibujan con HTML/SVG a mano). Datos embebidos como `const SALES`.

- **Paleta**: categórica de la guía data-viz. Colores por regional se asignan a las **7
  regionales de mayor venta histórica** (orden fijo → color estable, no por ranking del año);
  el resto se agrupa en **"Otras"** (gris). El ranking y el detalle muestran las 13.
- **Temas claro/oscuro** (media query + `data-theme`), tipografía `system-ui`, cifras
  `tabular-nums`.
- **Formato de cifras**: **billones de COP con 2 decimales** en todo (tarjetas, ejes,
  tablas, tooltips). `bil(v) = (v/1e12).toFixed(2) + ' B'` con coma decimal es-CO. No mezclar
  unidades (k/M/B): todo en B para comparar de un vistazo a la escala de D1 (~decenas de B/año).
- **Interacción**: tooltip en toda marca (`data-tip="titulo|valor|contexto"`); tablas
  ordenables; eje Y con margen suficiente para cifras largas.

### Secciones (orden estándar)

1. **Encabezado** — título, fuente, rango de datos, leyenda de cifras.
2. **Hero (la respuesta)** — proyección de cierre del año + ejecutado a la fecha.
3. **KPIs descriptivos** — Venta año (ejec.) · Crecimiento YTD vs año previo · Regional líder · Venta histórica.
4. **Controles** — Año (para ranking/torta) · granularidad de apiladas (Anual / Mensual-24m).
5. **Barras apiladas** — venta por regional (top 7 + Otras), anual o mensual.
6. **Ranking de regionales** — las 13, barras horizontales, del año seleccionado.
7. **Participación** — dona por regional del año seleccionado.
8. **Forecast — cierre de año** — hero con la respuesta + KPI de cierre + **boxplots de
   escenarios** (§5) + barras anuales y comparativo mensual 2025 vs 2026 de contexto.
9. **Detalle por regional** — tabla ordenable (año previo, ejec., proy. cierre, var%, part.).
10. **Notas metodológicas**.

---

## 5. Forecast de cierre de año (método)

Estacional **YoY** (year-over-year), transparente y ajustable:

1. `lastM` = último mes ejecutado del año en curso (p.ej. julio → 7).
2. `crecimiento_base` = venta acumulada del año en curso (meses 1..lastM) ÷ misma acumulada
   del año anterior − 1. *(Captura la tendencia real del año, preservando estacionalidad.)*
3. Para cada mes faltante `m` (lastM+1 … 12) y cada regional:
   `proyección[m] = venta_mismo_mes_año_anterior × (1 + crecimiento)`.
4. **`cierre = ejecutado (1..lastM) + Σ proyección (lastM+1..12)`**, por regional y total.
5. **Escenarios**: `base` = crecimiento_base; `optimista`/`pesimista` = ±5 pp (`SCEN`);
   además un campo de **crecimiento editable** (override) que mueve el número del hero.

**Visualización de escenarios (boxplots).** Sección "Escenarios de lo que queda de 2026":
- Panel izquierdo: un **boxplot por mes restante** (Ago–Dic). Por mes, valor = venta del
  mismo mes 2025 × (1+g); la **caja** va de pesimista (−5 pp) a optimista (+5 pp), la **mediana**
  es la base, y los **bigotes** son los escenarios extremos (±`WHISK`=10 pp). Círculo hueco = venta
  2025 real de referencia. Eje **sin origen en 0** (zoom) para que la dispersión sea visible.
- Panel derecho: un **boxplot del cierre 2026 total** (eje propio), con un **marcador** del
  escenario actualmente seleccionado (reacciona a los controles). `cierre(g) = ejecutado +
  Σ(mes 2025 restante) × (1+g)`.
Los boxplots se centran en el crecimiento **base** (muestran el rango de escenarios); los
controles de escenario/override mueven el marcador del cierre y el número del hero.

Resultado de referencia (corte jul-2026): **cierre 2026 ≈ COP 24,25 B** (+13,0% vs 2025
completo de 21,46 B); ejecutado Ene–Jul = 13,76 B; proyección Ago–Dic = 10,48 B.

**Caveat**: aplica un crecimiento agregado a la estacionalidad del año anterior; no modela
estacionalidad ni tendencia por regional de forma independiente. Recalibrar el crecimiento
según expectativa comercial. Mejora futura: forecast por regional.

---

## 6. Cómo regenerar

```bash
py build/build_ventas.py                                   # 2016 → 2026-07-31 (defaults)
py build/build_ventas.py --desde 2018 --hasta 2026-08-31   # otra ventana / corte
```

`build/build_ventas.py` conecta a HANA (`.env`), extrae **mes a mes** (§3), inyecta el JSON
en **`build/ventas_template.html`** y escribe **`ventas_por_regional.html`** (en la raíz).
Imprime logs con tiempos por año y el total de venta por año. Resuelve rutas solo.

**Estructura de archivos:**
```
Finanzas/
├── .env                          # credenciales HANA
├── ventas_por_regional.html      # SALIDA generada (no editar a mano)
├── salesspec.md                  # esta especificación
├── queries/ventas.sql            # query base
└── build/
    ├── build_ventas.py           # orquestador (extracción mensual)
    └── ventas_template.html       # PLANTILLA — toda mejora de UI/render va aquí
```

### Validación posterior
- `node --check` sobre el `<script>` extraído (sintaxis JS).
- Comparar el total de venta por año que imprime el build contra un `SUM` de control.
- **Render**: `msedge --headless=new --screenshot` y revisar la imagen (leyendas,
  eje Y sin cortes, torta/apiladas correctas).

**Iterar sin re-consultar** (la extracción tarda ~27 min): editar `ventas_template.html`,
extraer el `const SALES = {…}` del HTML ya generado y re-inyectarlo en la plantilla
actualizada (regex `const SALES = (\{.*?\});`, flag DOTALL) → regenerar el HTML.

---

## 7. Caveats conocidos

- Datos 2016–2017 llegan en cero (la vista no los cubre); se filtran en la plantilla.
- El año en curso es **parcial** (hasta el mes de corte); se rotula como tal.
- "Otras" agrupa 6 regionales en apiladas/torta (límite de 8 colores de la paleta); el
  ranking y el detalle muestran las 13.
- Regionales por **código** (ATN, CST, …); sin descripciones largas.
- Extracción secuencial y lenta (~27 min) por el troceo mensual — candidata a paralelizar.
