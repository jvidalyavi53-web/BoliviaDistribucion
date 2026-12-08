-- =====================================================================
-- 01 - Roles de minimo privilegio (en cada nodo)
--   admin_nodo  : superusuario, solo migraciones (lo crea la imagen)
--   app_rw      : la API; CRUD de lo local, invoca funciones y 2PC
--   fdw_lector  : SOLO lectura, usado por postgres_fdw desde otros nodos
--   app_2pc     : usado por dblink para preparar/confirmar transacciones
--   repl_user   : replicacion logica del catalogo (N1 -> N2..N6)
--   rol_gerencia: grupo con acceso a datos financieros (solo existe uso en N1)
-- =====================================================================
CREATE ROLE app_rw LOGIN PASSWORD :'clave_app_rw';
CREATE ROLE fdw_lector LOGIN PASSWORD :'clave_fdw';
CREATE ROLE app_2pc LOGIN PASSWORD :'clave_2pc';
CREATE ROLE repl_user LOGIN REPLICATION PASSWORD :'clave_repl';
CREATE ROLE rol_gerencia NOLOGIN;

-- Nadie fuera de los roles explicitos puede crear objetos ni conectarse
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"DBNAME" TO app_rw, fdw_lector, app_2pc, repl_user;

-- Limites de seguridad para los roles tecnicos
ALTER ROLE fdw_lector SET default_transaction_read_only = on;
ALTER ROLE fdw_lector SET statement_timeout = '60s';
ALTER ROLE app_2pc SET lock_timeout = '5s';
ALTER ROLE app_2pc SET idle_in_transaction_session_timeout = '60s';
ALTER ROLE app_rw SET statement_timeout = '120s';
