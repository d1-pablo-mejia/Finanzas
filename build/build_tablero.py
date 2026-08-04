"""
build_tablero.py - Genera el tablero de tesoreria en un solo paso.

Flujo (ver treasuryspec.md):
  1. Conecta a SAP HANA con las credenciales de .env (raiz del proyecto)
  2. Ejecuta la agregacion del cubo: moneda x centro x mes x semana x tipologia x
     proveedor x CATEGORIA (derivada del texto breve TX_MATERIAL via CASE)
  3. Inyecta datos + periodo en build/tablero_template.html -> resumen_pagos_tesoreria.html
  4. Valida (cuadre de totales por moneda) e informa

Uso (desde cualquier ruta):
    py build/build_tablero.py
    py build/build_tablero.py --ejercicio 2026 --periodo 05

Requiere: hdbcli   (py -m pip install hdbcli)
"""

import os
import sys
import json
import time
import argparse
from collections import defaultdict

from hdbcli import dbapi

# Logs limpios en Windows (evita mojibake de acentos en la consola)
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

BUILD_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BUILD_DIR)
ENV_PATH = os.path.join(ROOT, ".env")
TEMPLATE = os.path.join(BUILD_DIR, "tablero_template.html")
OUTPUT = os.path.join(ROOT, "resumen_pagos_tesoreria.html")
TABLE = "TIENDAS_D1_HDI_DB_1.KOBA_COMPRA_ME2M_VIEW"

# --------------------------------------------------------------------------- #
# Taxonomia de categorias derivadas del texto breve (TX_MATERIAL)
# Orden = prioridad: gana la primera categoria cuya palabra clave aparezca.
# Palabras clave en MAYUSCULA (los textos vienen en mayuscula); se comparan como
# subcadenas sobre UPPER(TX_MATERIAL). El comodin '_' (un caracter cualquiera en
# LIKE) cubre letras acentuadas y su mojibake: 'JAB_N' matchea JABON/JAB�N/JABÓN.
# Ajustar aqui para afinar la curaduria.
# --------------------------------------------------------------------------- #
CATEGORIES = [
    ("Aceites y grasas",       ["ACEITE", "OLIVA", "GIRASOL", "CANOLA", "MANTECA", "MARGARINA"]),
    ("Lacteos y huevos",       ["LECHE", "YOGUR", "QUESO", "LATTI", "KUMIS", "MANTEQUILLA",
                                "CREMA DE LECHE", "AREQUIPE", "HUEVO"]),
    ("Panaderia y reposteria", ["HORNEAD", "GALLETA", "TOSTADA", "PONQUE", "BIZCOCHO", "BROWNIE",
                                "WAFER", "OBLEA", "REPOSTERIA", "PAN "]),
    ("Bebidas",                ["AGUA", "GASEOSA", "JUGO", "BEBIDA", "REFRESCO", "MALTA",
                                "ENERGIZANTE", "HIDRATANTE", "CERVEZA", "VINO", "N_CTAR",
                                "AROMATICA", "CAF_", "GATORADE"]),
    ("Enlatados y conservas",  ["AT_N", "SARDINA", "CONSERVA", "ENLATAD", "LOMITO", "CHAMPI",
                                "MAIZ DULCE"]),
    ("Salsas y condimentos",   ["SALSA", "NAPOLITANA", "MAYONESA", "MOSTAZA", "KETCHUP", "ADEREZO",
                                "VINAGRE", "CONDIMENTO", "CALDO", "SAZON", "ESPECIA"]),
    ("Confiteria y snacks",    ["CHOCOLAT", "GELATINA", "CARAMELO", "CHICLE", "GOMITA", "BOMBON",
                                "SNACK", "PAPAS", "PASABOCA", "MAN_ ", "CHIP", "MECATO", "DULCE"]),
    ("Abarrotes y granos",     ["ARROZ", "PASTA", "SPAGHETTI", "SPAGUETTI", "FIDEO", "LENTEJA",
                                "FRIJOL", "GARBANZO", "AZ_CAR", "PANELA", "CEREAL", "AVENA",
                                "GRANOLA", "HARINA"]),
    ("Carnicos y pescados",    ["POLLO", "CARNE", "SALCHICH", "JAM_N", "CHORIZO", "MORTADELA",
                                "TOCINETA", "PESCADO", "CAMAR_N", "PECHUGA", "LOMO DE CERDO"]),
    ("Frutas y verduras",      ["FRUTA", "VERDURA", "TOMATE", "AGUACATE", "BANANO", "MANZANA",
                                "CEBOLLA", "LIM_N", "NARANJA", "ZANAHORIA", "PAPA CRIOLLA"]),
    ("Aseo del hogar",         ["DETERGENTE", "CLORO", "LIMPIADOR", "DESINFECTANTE", "SUAVIZANTE",
                                "LAVALOZA", "ESPONJA", "ESCOBA", "TRAPERO", "AMBIENTADOR",
                                "SERVILLETA", "PAPEL HIGI_NICO", "LIMPION", "BLANQUEADOR",
                                "BOLSA DE BASURA", "BOLSA BASURA", "JAB_N REY", "JAB_N LOZA",
                                "JAB_N EN POLVO"]),
    ("Cuidado personal",       ["SHAMPOO", "CHAMP_", "CREMA DENTAL", "CEPILLO DE DIENTES",
                                "DESODORANTE", "TOALLA HIGI_NICA", "PROTECTOR DIARIO", "GEL ",
                                "BA_O", "COSMETIC", "LABIAL", "ENJUAGUE", "AFEITAR",
                                "CREMA CORPORAL", "JAB_N", "PA_AL", "PANAL", "ALGODON"]),
    ("Mascotas",               ["MASCOTA", "PERRO", "GATO", "CONCENTRADO", "ALIMENTO PARA"]),
    ("Textil y confeccion",    ["BONAROPA", "TEXTIL", "CAMISETA", "MEDIAS", "SHORT", "PANTALON",
                                "BLUSA", "INTERIOR", "CALCETIN", "PRENDA"]),
    ("Hogar y utensilios",     ["ORGANIZADOR", "BOLSO", "RECIPIENTE", "VASO", "PLATO", "OLLA",
                                "SART_N", "UTENSILIO", "BALDE", "CUBIERTO", "TERMO", "BOTELLA",
                                "CONTENEDOR", "VAJILLA", "MOLDE"]),
    ("Electro y accesorios",   ["CELULAR", "CARGADOR", "AUDIFONO", "CABLE", "BATERIA", "PILA",
                                "VIDEOCONFERENCIA", "BOMBILLO", "EXTENSION", "LINTERNA"]),
    ("Papeleria y jugueteria", ["CUADERNO", "LAPIZ", "BOLIGRAFO", "MARCADOR", "PAPELERIA",
                                "JUGUETE", "BALON", "PELUCHE"]),
    # Insumos de empaque (envases Tetra Pak, tapas, etiquetas) - alto valor en COP.
    ("Empaque y envases",      ["CART_N TBA", "CART_N TBS", "CART_N TPA", "TBA ", "TBS ", "TPA ",
                                "TAPA ", " TAPA", "RECAP", "COMPOUND", "LIGHTCAP", "FLIPTOP",
                                "PREFORMA", "ENVASE", "ETIQUETA", "PLEGADIZA", "CORRUGAD",
                                "STRETCH", "TERMOENCOG", "CART_N"]),
]


def build_case() -> str:
    """Genera la expresion CASE que asigna la categoria a partir de TX_MATERIAL."""
    whens = []
    for name, kws in CATEGORIES:
        cond = " OR ".join(f"UPPER(TX_MATERIAL) LIKE '%{kw}%'" for kw in kws)
        safe = name.replace("'", "''")
        whens.append(f"    WHEN {cond} THEN '{safe}'")
    return "CASE\n" + "\n".join(whens) + "\n    ELSE 'Otros' END"


# --------------------------------------------------------------------------- #
# Logging
# --------------------------------------------------------------------------- #
_T0 = time.perf_counter()


def log(msg: str = "", icon: str = "  ") -> None:
    print(f"[{time.perf_counter() - _T0:6.1f}s] {icon} {msg}", flush=True)


def step(msg: str) -> None:
    log(msg, icon="->")


# --------------------------------------------------------------------------- #
# .env / conexion
# --------------------------------------------------------------------------- #
def load_env(path: str) -> dict:
    """Lee .env; los valores pueden venir entre comillas (hay que quitarlas)."""
    env = {}
    if not os.path.exists(path):
        return env
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def connect(env: dict):
    step(f"Conectando a HANA {env['HOST']}:{env['PORT']} como {env['USER']}")
    return dbapi.connect(
        address=env["HOST"], port=int(env["PORT"]), user=env["USER"],
        password=env["PASSWORD"], encrypt=True, sslValidateCertificate=True,
    )


def clean(s) -> str:
    return "" if s is None else str(s).replace("�", "N").strip()


# --------------------------------------------------------------------------- #
# Cubo principal (con categoria derivada)
# --------------------------------------------------------------------------- #
def cube_query(ej: str, pe: str) -> str:
    case = build_case()
    return f"""
    SELECT CD_WAERS AS MONEDA, CD_CENTRO AS CENTRO,
           YEAR(FE_EINDT) AS Y, MONTH(FE_EINDT) AS M,
           LEAST(5, FLOOR((DAYOFMONTH(FE_EINDT)-1)/7)+1) AS W,
           CD_BSART AS TIPO, NM_BP AS PROV,
           {case} AS CAT,
           SUM(COALESCE(VL_TOTAL_CALCULADO, VL_NETWR)) AS VAL,
           COUNT(*) AS N
    FROM {TABLE}
    WHERE CD_EJERCICIO='{ej}' AND CD_PERIODO='{pe}' AND FE_EINDT IS NOT NULL
    GROUP BY CD_WAERS, CD_CENTRO, YEAR(FE_EINDT), MONTH(FE_EINDT),
             LEAST(5, FLOOR((DAYOFMONTH(FE_EINDT)-1)/7)+1), CD_BSART, NM_BP,
             {case}
    """


def fetch_cube(conn, ej: str, pe: str) -> list:
    cur = conn.cursor()
    step(f"Agregando cubo con categoria (ejercicio {ej}, periodo {pe})")
    t = time.perf_counter()
    cur.execute(cube_query(ej, pe))
    ix = {d[0].upper(): i for i, d in enumerate(cur.description)}
    rows = cur.fetchall()
    log(f"cubo: {len(rows)} grupos en {time.perf_counter()-t:.1f}s")
    recs = []
    for r in rows:
        v = r[ix["VAL"]] or 0
        if float(v) == 0:
            continue
        recs.append({
            "m": clean(r[ix["MONEDA"]]) or "COP",
            "c": clean(r[ix["CENTRO"]]) or "(Sin centro)",
            "y": int(r[ix["Y"]]), "mo": int(r[ix["M"]]), "w": int(r[ix["W"]]),
            "t": clean(r[ix["TIPO"]]),
            "p": clean(r[ix["PROV"]]) or "(Sin proveedor)",
            "cat": clean(r[ix["CAT"]]) or "Otros",
            "v": round(float(v), 2),
            "n": int(r[ix["N"]]),
        })
    return recs


# --------------------------------------------------------------------------- #
# Inyeccion en la plantilla
# --------------------------------------------------------------------------- #
def inject(cube: list, ej: str, pe: str) -> str:
    if not os.path.exists(TEMPLATE):
        raise FileNotFoundError(f"No se encontro la plantilla: {TEMPLATE}")
    tpl = open(TEMPLATE, encoding="utf-8").read()
    for marker in ("__DATA__", "__EJERCICIO__", "__PERIODO__"):
        if marker not in tpl:
            raise ValueError(f"La plantilla no contiene el marcador {marker}")
    html = (tpl
            .replace("__DATA__", json.dumps(cube, ensure_ascii=False))
            .replace("__EJERCICIO__", ej)
            .replace("__PERIODO__", pe))
    open(OUTPUT, "w", encoding="utf-8").write(html)
    return html


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser(description="Genera resumen_pagos_tesoreria.html")
    ap.add_argument("--ejercicio", default="2026")
    ap.add_argument("--periodo", default="04")
    args = ap.parse_args()
    ej, pe = args.ejercicio, str(args.periodo).zfill(2)

    log(f"Build tablero de tesoreria - ejercicio {ej}, periodo {pe}", icon="==")
    env = load_env(ENV_PATH)
    if not env.get("HOST") or not env.get("USER"):
        log(f"ERROR: faltan HOST/USER en {ENV_PATH}", icon="!!")
        return 1

    try:
        conn = connect(env)
        try:
            cube = fetch_cube(conn, ej, pe)
        finally:
            conn.close()
    except dbapi.Error as e:
        log(f"ERROR en HANA: {e}", icon="!!")
        return 1

    if not cube:
        log("Sin registros para el filtro indicado.", icon="!!")
        return 1

    step("Inyectando en la plantilla")
    html = inject(cube, ej, pe)

    # Resumen / cuadre
    tot = defaultdict(float)
    catv = defaultdict(float)
    for x in cube:
        tot[x["m"]] += x["v"]
        catv[x["cat"]] += x["v"]
    centros = sorted({x["c"] for x in cube})
    cats = sorted({x["cat"] for x in cube})
    gran = sum(tot.values()) or 1
    otros_pct = 100 * catv.get("Otros", 0) / gran

    log("", icon="==")
    log(f"Cubo: {len(cube)} filas | Categorias: {len(cats)}")
    log("Totales por moneda: " + ", ".join(f"{k} {v:,.0f}" for k, v in sorted(tot.items())))
    log(f"Centros ({len(centros)}): {', '.join(centros)}")
    top_cats = sorted(catv.items(), key=lambda kv: kv[1], reverse=True)[:6]
    log("Top categorias (por valor consolidado sin TRM): "
        + ", ".join(f"{k} {v/gran*100:.0f}%" for k, v in top_cats))
    log(f"'Otros' (sin clasificar): {otros_pct:.1f}% del valor")
    log(f"Salida: {OUTPUT} ({len(html)/1024:.0f} KB)")
    log(f"Listo en {time.perf_counter()-_T0:.1f}s", icon="OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
