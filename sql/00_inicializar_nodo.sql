-- =====================================================================
-- BoliviaDistribucion - Inicializacion de un nodo del SGBDD
-- Se ejecuta con: psql -v id_nodo=N -f /sql/00_inicializar_nodo.sql
-- Es el mismo conjunto de scripts para los 6 nodos; lo que cambia
-- (predicados de fragmentacion, servidores remotos, publicacion) se
-- deriva de la identidad del nodo y de las tablas de referencia.
-- =====================================================================
\set ON_ERROR_STOP on
\set QUIET on

-- Claves de los roles tecnicos (vienen del .env via variables de entorno)
\getenv clave_app_rw CLAVE_APP_RW
\getenv clave_fdw CLAVE_FDW_LECTOR
\getenv clave_2pc CLAVE_APP_2PC
\getenv clave_repl CLAVE_REPL

SELECT (:id_nodo = 1) AS es_nodo1, (:id_nodo = 0) AS es_central \gset

\echo '[1/9] Roles'
\ir 01_roles.sql
\echo '[2/9] Tablas de referencia (nodos, departamentos)'
\ir 02_referencia.sql
\echo '[3/9] Esquema local fragmentado'
\ir 10_esquema_local.sql
\if :es_nodo1
\echo '[3b/9] Esquema exclusivo del Nodo 1 (fragmento vertical FC2, auditoria)'
\ir 11_esquema_nodo1.sql
\endif
\echo '[4/9] Funciones de negocio locales'
\ir 50_funciones_locales.sql
\if :es_central
\echo 'Nodo de linea base centralizada: sin FDW, sin replicacion'
\ir 45_linea_base.sql
\else
\echo '[5/9] Replicacion del catalogo (publicacion en N1)'
\ir 20_replicacion.sql
\echo '[6/9] Servidores remotos (postgres_fdw y dblink)'
\ir 30_fdw.sql
\echo '[6b/9] Detector de fallos por latidos'
\ir 35_detector_fallos.sql
\echo '[7/9] Relaciones globales (transparencia de localizacion)'
\ir 40_global.sql
\echo '[8/9] Transacciones distribuidas (2PC) y recuperador'
\ir 60_2pc.sql
\endif
\echo '[9/9] Permisos'
\ir 70_permisos.sql
\echo 'Listo'
