"""
build_ventas.py - Genera el tablero de ventas por regional.

Flujo:
  1. Conecta a SAP HANA con las credenciales de .env (raiz del proyecto)
  2. Extrae venta neta mensual por division (queries/ventas.sql), AGREGADA POR ANIO
     para no exceder el limite de memoria de HANA en la vista item-dia.
  3. Inyecta el JSON en build/ventas_template.html -> ventas_por_regional.html
  4. Informa totales por anio y region.

Uso (desde cualquier ruta):
    py build/build_ventas.py
    py build/build_ventas.py --desde 2016 --hasta 2026-07-31

Requiere: hdbcli
"""

import os
import sys
import json
import time
import argparse
from collections import defaultdict

from hdbcli import dbapi

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

BUILD_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BUILD_DIR)
ENV_PATH = os.path.join(ROOT, ".env")
TEMPLATE = os.path.join(BUILD_DIR, "ventas_template.html")
OUTPUT = os.path.join(ROOT, "ventas_por_regional.html")
VIEW = '"KOBA_HDI_DB_1"."KOBA_REPORTE_SALES_BY_ITEM_DAY_VIEW"'

# division -> codigo regional (ver queries/ventas.sql)
DIV = {"6010": "ATN", "6020": "ATS", "6030": "BOS", "6040": "CNB", "6050": "CST",
       "6060": "VAL", "6070": "SAN", "6080": "BAQ", "6090": "EJE", "6100": "SAB",
       "6110": "ATO", "6120": "VDU", "6130": "BON"}
REGIONS = list(DIV.values())

_T0 = time.perf_counter()


def log(msg="", icon="  "):
    print(f"[{time.perf_counter()-_T0:6.1f}s] {icon} {msg}", flush=True)


def load_env(path):
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def month_query(lo, hi_excl):
    # Chunk mensual: la vista item-dia es muy grande; agregar 1 mes evita exceder
    # el limite de memoria de HANA (agregar un anio completo lo excede).
    return f"""
    SELECT DIVISION, SUM(INGRESO) AS VENTA
    FROM {VIEW}
    WHERE FECHA >= '{lo}' AND FECHA < '{hi_excl}'
    GROUP BY DIVISION
    """


def month_iter(y0, y_end, m_end):
    for y in range(y0, y_end + 1):
        for m in range(1, 13):
            if y == y_end and m > m_end:
                return
            lo = f"{y}-{m:02d}-01"
            hi = f"{y+1}-01-01" if m == 12 else f"{y}-{m+1:02d}-01"
            yield y, m, f"{y}-{m:02d}", lo, hi


def fetch(env, y0, hasta):
    y_end, m_end = int(hasta[:4]), int(hasta[5:7])
    log(f"Conectando a HANA {env['HOST']}:{env['PORT']} como {env['USER']}", icon="->")
    conn = dbapi.connect(address=env["HOST"], port=int(env["PORT"]), user=env["USER"],
                         password=env["PASSWORD"], encrypt=True, sslValidateCertificate=True)
    months = {}
    try:
        cur = conn.cursor()
        cur_y, t_y = None, time.perf_counter()
        for y, m, mes, lo, hi in month_iter(y0, y_end, m_end):
            if y != cur_y:
                if cur_y is not None:
                    log(f"{cur_y}: ok ({time.perf_counter()-t_y:.1f}s)")
                cur_y, t_y = y, time.perf_counter()
            cur.execute(month_query(lo, hi))
            d = {r: 0.0 for r in REGIONS}
            for div, venta in cur.fetchall():
                rg = DIV.get(str(div))
                if rg:
                    d[rg] += float(venta or 0)
            months[mes] = d
        log(f"{cur_y}: ok ({time.perf_counter()-t_y:.1f}s)")
    finally:
        conn.close()

    recs = []
    for mes in sorted(months):
        row = {"mes": mes}
        for r in REGIONS:
            row[r] = round(months[mes][r], 2)
        recs.append(row)
    return recs


def inject(recs):
    tpl = open(TEMPLATE, encoding="utf-8").read()
    if "__SALES__" not in tpl:
        raise ValueError("La plantilla no contiene el marcador __SALES__")
    payload = {"regions": REGIONS, "data": recs}
    html = tpl.replace("__SALES__", json.dumps(payload, ensure_ascii=False))
    open(OUTPUT, "w", encoding="utf-8").write(html)
    return html


def main():
    ap = argparse.ArgumentParser(description="Genera ventas_por_regional.html")
    ap.add_argument("--desde", type=int, default=2016)
    ap.add_argument("--hasta", default="2026-07-31", help="fecha fin (YYYY-MM-DD)")
    args = ap.parse_args()

    log(f"Build ventas por regional - {args.desde} a {args.hasta}", icon="==")
    env = load_env(ENV_PATH)
    if not env.get("HOST") or not env.get("USER"):
        log(f"ERROR: faltan HOST/USER en {ENV_PATH}", icon="!!")
        return 1
    try:
        recs = fetch(env, args.desde, args.hasta)
    except dbapi.Error as e:
        log(f"ERROR en HANA: {e}", icon="!!")
        return 1
    if not recs:
        log("Sin datos.", icon="!!")
        return 1

    html = inject(recs)

    ya = defaultdict(float)
    for x in recs:
        ya[x["mes"][:4]] += sum(x[r] for r in REGIONS)
    log("", icon="==")
    log(f"Meses: {len(recs)} ({recs[0]['mes']} a {recs[-1]['mes']})")
    log("Venta por anio: " + ", ".join(f"{y}={v:,.0f}" for y, v in sorted(ya.items())))
    log(f"Salida: {OUTPUT} ({len(html)/1024:.0f} KB)")
    log(f"Listo en {time.perf_counter()-_T0:.1f}s", icon="OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
