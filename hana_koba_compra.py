"""
Conexión a SAP HANA Cloud, carga del reporte KOBA_COMPRA_ME2M en un DataFrame
de pandas y exportación a Excel.

Uso:
    py hana_koba_compra.py

La contraseña se pide de forma segura (no queda en el script ni en el historial).
También puede pasarse por la variable de entorno HANA_PASSWORD para ejecución
desatendida:
    $env:HANA_PASSWORD = "tu_clave"; py hana_koba_compra.py

Requiere: hdbcli, pandas, openpyxl
    py -m pip install hdbcli pandas openpyxl
"""

import os
import sys
import getpass
from datetime import datetime

import pandas as pd
from hdbcli import dbapi

# --------------------------------------------------------------------------- #
# Parámetros de conexión
# --------------------------------------------------------------------------- #
HOST = "256764ea-e4bd-402c-85fd-a0024e95cdd3.hna0.prod-us10.hanacloud.ondemand.com"
PORT = 443
USER = "PMEJIAV"

# --------------------------------------------------------------------------- #
# Consulta
# --------------------------------------------------------------------------- #
QUERY = """
SELECT
    CD_EKORG            AS Org_Compras,
    CD_CENTRO           AS Centro,
    CD_LGORT            AS Almacen,
    CD_WAERS            AS Moneda,
    CD_EBELN            AS Documento_Compras,
    NM_BP               AS Proveedor,
    CD_MATERIAL_INT     AS Material,
    TX_MATERIAL         AS Texto_Breve,
    FE_BEDAT            AS Fecha_Compra,
    FE_EINDT            AS Fecha_Entrega,
    NU_MENGE            AS Cantidad_De_Pedido,
    CANTIDAD_RESTANTE   AS Cantidad_Por_Entregar,
    CANTIDAD_UMA        AS Cantidad_UMA,
    CD_BSART            AS CI_Dcto_Compras,
    BEDNR               AS Numero_Necesidad,
    NM_ERNAM            AS Creado_Por,
    MATKL               AS Grupo_Articulos,
    VL_NETPR            AS Precio_Neto,
    VL_NETWR            AS Valor_Neto_Pedido,
    VL_TOTAL_CALCULADO  AS Valor_Neto_Pedido2,
    INFNR               AS Reg_Info_Compras,
    FRGGR               AS Indicador_Impuestos,
    FL_BSTYP            AS Tipo_Doc_Compras,
    FRGGR               AS Grupo_Liberacion,
    CD_MEINS            AS Unidad_Medida_Almacen,
    FE_AEDAT            AS Creado_El,
    MGNIV               AS Por_Calcular_Cantidad,
    WTINV               AS Por_Calcular_Valor,
    WTLIEF              AS Por_Entregar_Valor,
    CANTIDAD_ENTREGADA,
    CANTIDAD_PEDIDO,
    VL_NETPR_MGNIV,
    NU_MENGE_MGNIV
FROM TIENDAS_D1_HDI_DB_1.KOBA_COMPRA_ME2M_VIEW
WHERE CD_EJERCICIO = '2026'
  AND CD_PERIODO   = '04'
  AND CD_WAERS    <> 'COP'
"""


def get_password() -> str:
    pwd = os.environ.get("HANA_PASSWORD")
    if pwd:
        return pwd
    return getpass.getpass(f"Contraseña para {USER}@HANA: ")


def fetch_dataframe(password: str) -> pd.DataFrame:
    """Conecta a HANA, ejecuta la consulta y devuelve un DataFrame."""
    print(f"Conectando a {HOST}:{PORT} como {USER} ...")
    conn = dbapi.connect(
        address=HOST,
        port=PORT,
        user=USER,
        password=password,
        encrypt=True,               # obligatorio en HANA Cloud (443)
        sslValidateCertificate=True,
    )
    try:
        cursor = conn.cursor()
        print("Ejecutando consulta ...")
        cursor.execute(QUERY)
        columns = [d[0] for d in cursor.description]
        rows = cursor.fetchall()
        df = pd.DataFrame(rows, columns=columns)
        return df
    finally:
        conn.close()


def main() -> int:
    password = get_password()

    try:
        df = fetch_dataframe(password)
    except dbapi.Error as e:
        print(f"ERROR en HANA: {e}", file=sys.stderr)
        return 1

    print(f"\nDataFrame: {df.shape[0]} filas x {df.shape[1]} columnas")
    print(df.head(10).to_string())

    # Exporta a Excel junto al script
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_file = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        f"KOBA_COMPRA_ME2M_{stamp}.xlsx",
    )
    df.to_excel(out_file, index=False, sheet_name="KOBA_COMPRA")
    print(f"\nArchivo generado: {out_file}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
