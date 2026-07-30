SELECT 
   CD_EKORG AS Org_Compras,
   CD_CENTRO AS Centro, 
   CD_LGORT AS Almacen,
   CD_WAERS AS Moneda, 
   CD_EBELN AS Documento_Compras, 
   NM_BP AS Proveedor,
   CD_MATERIAL_INT AS Material, 
   TX_MATERIAL AS Texto_Breve, 
   FE_BEDAT AS Fecha_Compra , -- AS Fecha_Documento 
   FE_EINDT AS Fecha_Entrega , 
   NU_MENGE AS Cantidad_De_Pedido, 
   CANTIDAD_RESTANTE AS Cantidad_Por_Entregar, 
   CANTIDAD_UMA AS Cantidad_UMA, 
   CD_BSART AS CI_Dcto_Compras, 
   BEDNR AS Numero_Necesidad, 
   NM_ERNAM AS Creado_Por, 
   MATKL AS Grupo_Articulos, 
   VL_NETPR AS Precio_Neto, 
   VL_NETWR AS Valor_Neto_Pedido, 
   VL_TOTAL_CALCULADO AS Valor_Neto_Pedido2,
   INFNR AS Reg_Info_Compras,
   FRGGR AS Indicador_Impuestos,
   FL_BSTYP AS Tipo_Doc_Compras,
   FRGGR AS Grupo_Liberacion,
   CD_MEINS AS Unidad_Medida_Almacen,
   FE_AEDAT AS Creado_El,
   MGNIV AS Por_Calcular_Cantidad,
   WTINV AS Por_Calcular_Valor,
   WTLIEF AS Por_Entregar_Valor,
   CANTIDAD_ENTREGADA,
   CANTIDAD_PEDIDO,
   VL_NETPR_MGNIV,
   NU_MENGE_MGNIV
   FROM TIENDAS_D1_HDI_DB_1.KOBA_COMPRA_ME2M_VIEW
   WHERE  CD_EJERCICIO = '2026'  
   AND CD_PERIODO = '04'      
   AND CD_WAERS <> 'COP';