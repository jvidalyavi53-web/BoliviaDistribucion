-- =====================================================================
-- 30 - Acceso entre nodos
--   postgres_fdw : consultas distribuidas (vistas y tablas globales), rol fdw_lector (solo lectura)
--   dblink       : sesiones independientes para el 2PC (PREPARE / COMMIT PREPARED), rol app_2pc
-- Los servidores no se conectan al crearse; solo al consultarlos. Por eso
-- cada nodo puede inicializarse aunque los demas aun no existan.
-- hostaddr (IP fija, sin DNS) y tcp_user_timeout de 4 s: hacia un nodo detenido la conexion
-- falla en ~4 s. connect_timeout se declara pero dblink/postgres_fdw de PG 16 no lo aplican
-- (conexion no bloqueante); por eso existe el detector de fallos (35_detector_fallos.sql).
-- =====================================================================
CREATE EXTENSION postgres_fdw;
CREATE EXTENSION dblink;

CREATE SCHEMA remoto;
COMMENT ON SCHEMA remoto IS 'Tablas foraneas que apuntan a los fragmentos de los demas nodos';

-- Servidores postgres_fdw hacia los OTROS nodos
SELECT format(
  'CREATE SERVER %I FOREIGN DATA WRAPPER postgres_fdw OPTIONS ('
  'host %L, hostaddr %L, port %L, dbname %L, connect_timeout %L, keepalives %L, keepalives_idle %L, '
  'keepalives_interval %L, keepalives_count %L, tcp_user_timeout %L, application_name %L, '
  'fetch_size %L, async_capable %L, use_remote_estimate %L)',
  'srv_nodo' || id_nodo, host, host(ip), puerto::text, base, '3', '1', '5', '2', '2', '4000',
  'fdw_desde_nodo' || :id_nodo, '10000', 'true', 'false')
FROM nodos WHERE id_nodo <> :id_nodo ORDER BY id_nodo
\gexec

SELECT format('CREATE USER MAPPING FOR PUBLIC SERVER %I OPTIONS (user %L, password %L)',
              'srv_nodo' || id_nodo, 'fdw_lector', :'clave_fdw')
FROM nodos WHERE id_nodo <> :id_nodo ORDER BY id_nodo
\gexec

-- Servidores dblink hacia TODOS los nodos (incluido el propio: el coordinador
-- necesita una sesion aparte para preparar su propia parte del 2PC)
SELECT format(
  'CREATE SERVER %I FOREIGN DATA WRAPPER dblink_fdw OPTIONS ('
  'host %L, hostaddr %L, port %L, dbname %L, connect_timeout %L, keepalives %L, keepalives_idle %L, '
  'keepalives_interval %L, keepalives_count %L, tcp_user_timeout %L, application_name %L)',
  'srv_dbl_nodo' || id_nodo, host, host(ip), puerto::text, base, '3', '1', '5', '2', '2', '4000',
  'dblink_2pc_desde_nodo' || :id_nodo)
FROM nodos ORDER BY id_nodo
\gexec

SELECT format('CREATE USER MAPPING FOR PUBLIC SERVER %I OPTIONS (user %L, password %L)',
              'srv_dbl_nodo' || id_nodo, 'app_2pc', :'clave_2pc')
FROM nodos ORDER BY id_nodo
\gexec

-- Crea una tabla foranea con las mismas columnas que una tabla local
CREATE FUNCTION crear_tabla_foranea(p_local regclass, p_nombre text, p_nodo smallint, p_tabla_remota text)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  v_cols text;
BEGIN
  SELECT string_agg(format('%I %s', attname, format_type(atttypid, atttypmod)), ', ' ORDER BY attnum)
    INTO v_cols
    FROM pg_attribute
   WHERE attrelid = p_local AND attnum > 0 AND NOT attisdropped;
  EXECUTE format('CREATE FOREIGN TABLE remoto.%I (%s) SERVER %I OPTIONS (schema_name %L, table_name %L)',
                 p_nombre, v_cols, 'srv_nodo' || p_nodo, 'public', p_tabla_remota);
END $$;

-- Replicas remotas del catalogo y bitacoras 2PC de los demas nodos (verificacion y auditoria)
SELECT crear_tabla_foranea('productos_catalogo', 'productos_catalogo_n' || id_nodo, id_nodo, 'productos_catalogo'),
       crear_tabla_foranea('traspasos', 'traspasos_n' || id_nodo, id_nodo, 'traspasos')
FROM nodos WHERE id_nodo <> :id_nodo;
