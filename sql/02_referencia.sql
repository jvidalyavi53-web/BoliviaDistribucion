-- =====================================================================
-- 02 - Tablas de referencia (identicas en los 6 nodos, cargadas por script)
-- Son datos estaticos de la topologia: se "replican" por despliegue,
-- no por la red. Permiten que cada nodo conozca a los demas.
-- =====================================================================
CREATE TABLE nodos (
  id_nodo   smallint PRIMARY KEY,
  nombre    text     NOT NULL,
  ciudad    text     NOT NULL,
  rol       text     NOT NULL,
  host      text     NOT NULL,
  ip        inet     NOT NULL,
  puerto    int      NOT NULL DEFAULT 5432,
  base      text     NOT NULL
);
COMMENT ON TABLE nodos IS 'Topologia del SGBDD: 6 nodos regionales (0 = linea base centralizada de pruebas)';
COMMENT ON COLUMN nodos.ip IS 'IP fija en la red WAN simulada: las conexiones entre nodos no dependen del DNS. '
  'Un nodo detenido se detecta por tcp_user_timeout (~4 s) y el detector de fallos (35_detector_fallos.sql); '
  'connect_timeout no se aplica en dblink/postgres_fdw de PG 16 (ver 30_fdw.sql).';

INSERT INTO nodos VALUES
 (1, 'Nodo 1 - La Paz',     'La Paz',     'Central administrativo y consolidacion', 'nodo1', '172.30.0.11', 5432, 'nodo1'),
 (2, 'Nodo 2 - Santa Cruz', 'Santa Cruz', 'Centro logistico de agroindustria y retail', 'nodo2', '172.30.0.12', 5432, 'nodo2'),
 (3, 'Nodo 3 - Cochabamba', 'Cochabamba', 'Hub de distribucion central y ensamblaje', 'nodo3', '172.30.0.13', 5432, 'nodo3'),
 (4, 'Nodo 4 - Tarija',     'Tarija',     'Sub-nodo Sur (Tarija y Chuquisaca)', 'nodo4', '172.30.0.14', 5432, 'nodo4'),
 (5, 'Nodo 5 - Oruro',      'Oruro',      'Sub-nodo Occidente / Mineria (Oruro y Potosi)', 'nodo5', '172.30.0.15', 5432, 'nodo5'),
 (6, 'Nodo 6 - Beni',       'Trinidad',   'Sub-nodo Oriente / Amazonia (Beni y Pando)', 'nodo6', '172.30.0.16', 5432, 'nodo6');

CREATE TABLE departamentos (
  departamento_id char(2)  PRIMARY KEY,
  numero          smallint NOT NULL UNIQUE CHECK (numero BETWEEN 1 AND 9),
  nombre          text     NOT NULL,
  capital         text     NOT NULL,
  id_nodo         smallint NOT NULL REFERENCES nodos
);
COMMENT ON TABLE departamentos IS 'Los 9 departamentos y el nodo que almacena sus fragmentos. El numero define los rangos de identificadores.';

INSERT INTO departamentos VALUES
 ('LP', 1, 'La Paz',     'La Paz',                 1),
 ('SC', 2, 'Santa Cruz', 'Santa Cruz de la Sierra',2),
 ('CB', 3, 'Cochabamba', 'Cochabamba',             3),
 ('TJ', 4, 'Tarija',     'Tarija',                 4),
 ('CH', 5, 'Chuquisaca', 'Sucre',                  4),
 ('OR', 6, 'Oruro',      'Oruro',                  5),
 ('PO', 7, 'Potosi',     'Potosi',                 5),
 ('BE', 8, 'Beni',       'Trinidad',               6),
 ('PA', 9, 'Pando',      'Cobija',                 6);

-- Identidad del nodo (una sola fila)
CREATE TABLE config_nodo (
  unica   boolean  PRIMARY KEY DEFAULT true CHECK (unica),
  id_nodo smallint NOT NULL
);
INSERT INTO config_nodo (id_nodo) VALUES (:id_nodo);

-- ---------------------------------------------------------------------
-- Funciones de topologia
-- ---------------------------------------------------------------------
CREATE FUNCTION nodo_actual() RETURNS smallint
LANGUAGE sql STABLE AS $$ SELECT id_nodo FROM config_nodo $$;

-- Departamentos cuyos fragmentos viven en este nodo
-- (el nodo 0 de linea base centralizada guarda los 9)
CREATE FUNCTION deptos_locales() RETURNS char(2)[]
LANGUAGE sql STABLE AS $$
  SELECT array_agg(departamento_id ORDER BY numero)
  FROM departamentos
  WHERE id_nodo = nodo_actual() OR nodo_actual() = 0
$$;

-- Numero de departamento (1..9). IMMUTABLE porque la codificacion es fija;
-- se usa en los CHECK de rangos de identificadores.
CREATE FUNCTION numero_departamento(p char(2)) RETURNS int
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT CASE p WHEN 'LP' THEN 1 WHEN 'SC' THEN 2 WHEN 'CB' THEN 3
                WHEN 'TJ' THEN 4 WHEN 'CH' THEN 5 WHEN 'OR' THEN 6
                WHEN 'PO' THEN 7 WHEN 'BE' THEN 8 WHEN 'PA' THEN 9 END
$$;

CREATE FUNCTION nodo_de_departamento(p char(2)) RETURNS smallint
LANGUAGE sql STABLE AS $$ SELECT id_nodo FROM departamentos WHERE departamento_id = p $$;

-- Convencion: id_almacen = numero_departamento * 10 + (1|2)
CREATE FUNCTION departamento_de_almacen(p_id_almacen int) RETURNS char(2)
LANGUAGE sql STABLE AS $$
  SELECT departamento_id FROM departamentos
  WHERE numero = p_id_almacen / 10 AND p_id_almacen % 10 IN (1, 2)
$$;

CREATE FUNCTION nodo_de_almacen(p_id_almacen int) RETURNS smallint
LANGUAGE sql STABLE AS $$ SELECT nodo_de_departamento(departamento_de_almacen(p_id_almacen)) $$;

-- Rango [desde, hasta) de identificadores de un nodo segun un multiplicador.
-- Los departamentos de un mismo nodo tienen numeros consecutivos
-- (TJ=4,CH=5; OR=6,PO=7; BE=8,PA=9), por eso cada nodo es UN rango contiguo.
CREATE FUNCTION rango_nodo(p_nodo smallint, p_mult bigint, OUT desde bigint, OUT hasta bigint)
LANGUAGE sql STABLE AS $$
  SELECT min(numero) * p_mult, (max(numero) + 1) * p_mult
  FROM departamentos WHERE id_nodo = p_nodo
$$;
