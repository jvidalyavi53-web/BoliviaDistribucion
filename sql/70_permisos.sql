-- =====================================================================
-- 70 - Permisos de minimo privilegio
-- =====================================================================

-- ---------- app_rw (la API) ----------
GRANT SELECT ON nodos, departamentos, config_nodo TO app_rw;
GRANT SELECT, INSERT, UPDATE ON ventas, detalle_venta, clientes_datos_generales, almacenes, inventario TO app_rw;
GRANT SELECT ON productos_catalogo TO app_rw;
GRANT SELECT, INSERT, UPDATE ON traspasos, traspasos_eventos, validaciones_credito TO app_rw;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO app_rw;

\if :es_nodo1
-- En La Paz la aplicacion administra el catalogo maestro (se replica a N2..N6)
GRANT INSERT, UPDATE ON productos_catalogo TO app_rw;
GRANT INSERT ON bitacora_acceso_financiero TO app_rw;
-- Datos financieros: solo el rol de gerencia. app_rw puede ASUMIR el rol
-- (SET ROLE) cuando la API verifico que el usuario es gerente o auditor,
-- pero no hereda sus privilegios (PostgreSQL 16: INHERIT FALSE).
GRANT SELECT ON clientes_financiero, movimientos_credito, auditoria_central TO rol_gerencia;
GRANT rol_gerencia TO app_rw WITH INHERIT FALSE, SET TRUE;
\endif

\if :es_central
GRANT SELECT ON reporte_ventas_departamento TO app_rw;
\else
GRANT USAGE ON SCHEMA remoto TO app_rw;
GRANT SELECT ON ALL TABLES IN SCHEMA remoto TO app_rw;
-- Detector de fallos: la API y las funciones tolerantes/2PC leen la vista de disponibilidad
GRANT SELECT ON estado_red, historial_red TO app_rw;
GRANT SELECT ON ventas_nacionales, detalle_venta_nacional, clientes_nacionales, almacenes_nacionales,
                inventario_nacional, reporte_ventas_departamento, stock_nacional_producto, traspasos_nacional TO app_rw;
\if :es_nodo1
-- La gerencia nacional (SET ROLE rol_gerencia) cruza datos financieros con las relaciones globales
GRANT SELECT ON clientes_completo, ventas_nacionales, detalle_venta_nacional, clientes_nacionales,
                almacenes_nacionales, inventario_nacional, reporte_ventas_departamento,
                stock_nacional_producto, traspasos_nacional, productos_catalogo, departamentos TO rol_gerencia;
\endif

-- dblink con nombre de servidor exige USAGE sobre el servidor
SELECT format('GRANT USAGE ON FOREIGN SERVER %I TO app_rw', 'srv_dbl_nodo' || id_nodo) FROM nodos
\gexec

-- ---------- fdw_lector (lo usan los OTROS nodos via postgres_fdw) ----------
-- Nunca recibe permiso sobre clientes_financiero: el fragmento FC2 no sale de N1 por FDW.
GRANT SELECT ON ventas, detalle_venta, clientes_datos_generales, almacenes, inventario,
                productos_catalogo, traspasos TO fdw_lector;

-- ---------- app_2pc (sesiones dblink del protocolo 2PC) ----------
GRANT SELECT ON nodos, departamentos, config_nodo, almacenes, productos_catalogo TO app_2pc;
GRANT SELECT, INSERT, UPDATE ON inventario TO app_2pc;
GRANT SELECT, UPDATE ON ventas TO app_2pc;
GRANT SELECT ON traspasos, validaciones_credito TO app_2pc;
\if :es_nodo1
GRANT SELECT, UPDATE ON clientes_financiero TO app_2pc;
GRANT INSERT ON movimientos_credito, auditoria_central TO app_2pc;
-- INSERT ... ON CONFLICT (nodo_origen, tipo_evento, referencia) exige SELECT sobre esas columnas
GRANT SELECT (nodo_origen, tipo_evento, referencia) ON auditoria_central TO app_2pc;
GRANT USAGE ON SEQUENCE movimientos_credito_id_movimiento_seq, auditoria_central_id_auditoria_seq TO app_2pc;
\endif
\endif
