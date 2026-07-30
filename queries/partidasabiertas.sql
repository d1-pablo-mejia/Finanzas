WITH BSIK AS
(
    SELECT
        ZLSPR, HBKID, LIFNR, EBELN, EBELP, BUKRS, GJAHR,
        BELNR, BUZEI, BLART, BUDAT, BLDAT, MONAT,
        SAKNR, GSBER, XREF1, XREF3, XBLNR, ZUONR,
        ZTERM, ZFBDT, WAERS, SHKZG,
        DMBTR, WRBTR, DMBE2, DMBE3,
        PYAMT, UMSKS, UMSKZ,
        AUGDT, AUGBL, SGTXT
    FROM D1_DWH_HDI_DB_1.VT_ABAP_BSIK
    WHERE BUKRS = '6A00'
      AND GJAHR = 2026
      --AND WAERS <> 'COP'
      AND BLART IN
      (
          'SK','AB','RE','SA','KF','FC','KS','KT','TX',
          'DK','KU','KP','KA','KG','KC','ZC','KR','RF'
      )
),
DOCFI AS
(
    SELECT
        CD_BELNR,
        CD_BLART,
        KURSF,
        USNAM,
        CD_EJERCICIO
    FROM
    (
        SELECT
            CD_BELNR,
            KURSF,
            CD_BLART,
            USNAM,
            CD_EJERCICIO,
            ROW_NUMBER() OVER
            (
                PARTITION BY CD_BELNR
                ORDER BY KURSF DESC
            ) RN
        FROM D1_DWH_HDI_DB_1.DIM_DOCFI
        WHERE KURSF > 0
    )
    WHERE RN = 1
),
EKBE AS
(
    SELECT
        BELNR,
        GJAHR,
        EBELN
    FROM
    (
        SELECT
            BELNR,
            GJAHR,
            EBELN,
            ROW_NUMBER() OVER
            (
                PARTITION BY BELNR,GJAHR
                ORDER BY EBELN
            ) RN
        FROM D1_DWH_HDI_DB_1.STG_ABAP_EKBE_FULL
        WHERE VGABE IN ('2')
    )
    WHERE RN=1
)
SELECT
    X.ZLSPR                           AS Bloqueo_Pago,
    X.HBKID                           AS Banco_Propio,
    X.LIFNR                           AS Num_Proveedor,
    X.EBELN                           AS Num_Dcto_Compra,
    X.EBELP                           AS Posicion_Dcto_Compra,
    X.BUDAT                           AS Fecha_Contabilizacion,
    X.GJAHR                           AS EJERCICIO,
    X.MONAT                           AS CD_PERIODO,
    X.SAKNR                           AS Num_Cta_Contable,
    X.GSBER                           AS Area_Negocio,
    X.XREF1                           AS Referencia_Adicional_1,
    X.XREF3                           AS Referencia_Adicional_2,
    X.XBLNR                           AS Num_Referencia,
    X.BELNR                           AS Num_Dcto,
    FE.EBELN                          AS OC_EKBE, 
    X.BLART                           AS Tipo_Dcto,
    X.ZFBDT                           AS Fecha_Vencimiento,
    X.UMSKS                           AS Indicador_Bloqueo,
    CASE
        WHEN X.SHKZG = 'H' THEN X.DMBTR * -100
        ELSE X.DMBTR  * 100
    END                               AS IMPORTE_MONEDA_LOCAL_1,
    CASE
        WHEN X.SHKZG = 'H' THEN X.DMBE2 * -100
        ELSE X.DMBE2 * 100
    END                               AS IMPORTE_MONEDA_LOCAL_2, 
    CASE
        WHEN X.SHKZG = 'H' THEN X.DMBE3 * -100
        ELSE X.DMBE3 * 100
    END                               AS IMPORTE_MONEDA_LOCAL_3, 
    CASE
        WHEN X.SHKZG = 'H' THEN X.WRBTR * -1
        ELSE X.WRBTR * 1
    END                               AS IMPORTE_MONEDA_DOCUMENTO,
    X.PYAMT                           AS Monto_Pago,
    X.WAERS                           AS Moneda_Dcto,
    X.SGTXT                           AS Texto_De_Dcto,
    D.USNAM                           AS Nombre_Usuario,
    X.ZLSPR                           AS Indicador_Razon_Social,
    X.ZFBDT                           AS Base_P_Plazo_Pago,
    X.ZTERM                           AS Condicion_Pago,
    X.AUGDT                           AS Fecha_Compensacion,
    X.PYAMT                           AS Importe_Moneda_Pago,
    X.AUGBL                           AS Doc_Compensacion,
    X.HBKID                           AS Num_Cta_Bancaria,
    CASE
        WHEN X.SHKZG = 'H' THEN X.WRBTR * -1
        ELSE X.WRBTR
    END                               AS Importe_Moneda_Local,
    X.AUGDT                           AS Fecha_Compensacion,
    X.UMSKZ                           AS Indicador_CME,
    D.KURSF                           AS Tipo_Cambio
FROM BSIK X
LEFT JOIN DOCFI D 
       ON D.CD_BELNR = X.BELNR 
       AND D.CD_EJERCICIO = X.GJAHR
       AND D.CD_BLART = X.BLART
LEFT JOIN D1_DWH_HDI_DB_1.DIM_DOC_FACTURA_RBKP RBKP
       ON X.XBLNR = RBKP.XBLNR
       AND X.BUDAT = RBKP.BUDAT
       AND X.BLART = RBKP.BLART
       AND X.ZUONR = RBKP.ZUONR
LEFT JOIN EKBE FE
       ON FE.BELNR = RBKP.BELNR
       AND FE.GJAHR = RBKP.GJAHR
ORDER BY
    X.WAERS,
    X.LIFNR,
    X.BUDAT,
    X.BELNR,
    X.BUZEI;