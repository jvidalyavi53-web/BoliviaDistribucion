-- =====================================================================
-- 40 - Relaciones globales: transparencia de localizacion y fragmentacion
--
-- Cada relacion global es una tabla PARTICIONADA cuyas particiones son
-- los fragmentos: el fragmento local (tabla real, adjuntada) y los
-- fragmentos remotos (tablas foraneas postgres_fdw). Asi:
--   * SELECT * FROM ventas_nacionales  -> reconstruye VENTAS = U FVk
--   * WHERE departamento_id = 'TJ'     -> el planificador poda y consulta
--                                         SOLO el nodo 4 (poda de fragmentos)
--   * async_capable                    -> los nodos remotos se consultan en paralelo
-- El usuario no necesita saber donde esta cada fila.
-- =====================================================================

-- VENTAS: lista por departamento_id
CREATE TABLE ventas_nacionales (
  id_venta bigint NOT NULL, fecha_hora timestamp NOT NULL, departamento_id char(2) NOT NULL,
  id_cliente bigint NOT NULL, id_empleado int NOT NULL, total_bs numeric(14,2) NOT NULL,
  tipo_pago varchar(10) NOT NULL, estado varchar(30) NOT NULL
) PARTITION BY LIST (departamento_id);

-- DETALLE_VENTA: rango por id_venta (los deptos de un nodo tienen numeros consecutivos)
CREATE TABLE detalle_venta_nacional (
  id_detalle bigint NOT NULL, id_venta bigint NOT NULL, id_producto int NOT NULL,
  cantidad int NOT NULL, precio_aplicado numeric(12,2) NOT NULL, subtotal numeric(14,2) NOT NULL
) PARTITION BY RANGE (id_venta);

-- CLIENTES (FC1): lista por departamento_id
CREATE TABLE clientes_nacionales (
  id_cliente bigint NOT NULL, nit_ci varchar(20) NOT NULL, razon_social text NOT NULL,
  telefono varchar(20), direccion text, departamento_id char(2) NOT NULL
) PARTITION BY LIST (departamento_id);

-- ALMACENES: lista por departamento_id
CREATE TABLE almacenes_nacionales (
  id_almacen int NOT NULL, nombre_almacen text NOT NULL, departamento_id char(2) NOT NULL, direccion text
) PARTITION BY LIST (departamento_id);

-- INVENTARIO: rango por id_almacen
CREATE TABLE inventario_nacional (
  id_almacen int NOT NULL, id_producto int NOT NULL, stock_actual int NOT NULL, stock_minimo int NOT NULL
) PARTITION BY RANGE (id_almacen);

COMMENT ON TABLE ventas_nacionales IS 'Relacion global VENTAS = FV1 U ... U FV6 (transparencia de localizacion y fragmentacion).';

-- Adjuntar fragmentos locales y crear las particiones foraneas de los demas nodos
DO $$
DECLARE
  r        record;
  v_lista  text;
  v_desde  bigint;
  v_hasta  bigint;
  v_srv    text;
  v_local  boolean;
BEGIN
  FOR r IN SELECT id_nodo FROM nodos ORDER BY id_nodo LOOP
    v_local := (r.id_nodo = nodo_actual());
    v_srv   := 'srv_nodo' || r.id_nodo;
    SELECT string_agg(quote_literal(departamento_id), ', ' ORDER BY numero)
      INTO v_lista FROM departamentos WHERE id_nodo = r.id_nodo;

    -- ventas / clientes / almacenes por lista de departamentos
    IF v_local THEN
      EXECUTE format('ALTER TABLE ventas_nacionales ATTACH PARTITION ventas FOR VALUES IN (%s)', v_lista);
      EXECUTE format('ALTER TABLE clientes_nacionales ATTACH PARTITION clientes_datos_generales FOR VALUES IN (%s)', v_lista);
      EXECUTE format('ALTER TABLE almacenes_nacionales ATTACH PARTITION almacenes FOR VALUES IN (%s)', v_lista);
    ELSE
      EXECUTE format('CREATE FOREIGN TABLE remoto.%I PARTITION OF ventas_nacionales FOR VALUES IN (%s) SERVER %I OPTIONS (schema_name %L, table_name %L)',
                     'ventas_n' || r.id_nodo, v_lista, v_srv, 'public', 'ventas');
      EXECUTE format('CREATE FOREIGN TABLE remoto.%I PARTITION OF clientes_nacionales FOR VALUES IN (%s) SERVER %I OPTIONS (schema_name %L, table_name %L)',
                     'clientes_n' || r.id_nodo, v_lista, v_srv, 'public', 'clientes_datos_generales');
      EXECUTE format('CREATE FOREIGN TABLE remoto.%I PARTITION OF almacenes_nacionales FOR VALUES IN (%s) SERVER %I OPTIONS (schema_name %L, table_name %L)',
                     'almacenes_n' || r.id_nodo, v_lista, v_srv, 'public', 'almacenes');
    END IF;

    -- detalle por rango de id_venta
    SELECT desde, hasta INTO v_desde, v_hasta FROM rango_nodo(r.id_nodo, 1000000);
    IF v_local THEN
      EXECUTE format('ALTER TABLE detalle_venta_nacional ATTACH PARTITION detalle_venta FOR VALUES FROM (%s) TO (%s)', v_desde, v_hasta);
    ELSE
      EXECUTE format('CREATE FOREIGN TABLE remoto.%I PARTITION OF detalle_venta_nacional FOR VALUES FROM (%s) TO (%s) SERVER %I OPTIONS (schema_name %L, table_name %L)',
                     'detalle_venta_n' || r.id_nodo, v_desde, v_hasta, v_srv, 'public', 'detalle_venta');
    END IF;

    -- inventario por rango de id_almacen
    SELECT desde, hasta INTO v_desde, v_hasta FROM rango_nodo(r.id_nodo, 10);
    IF v_local THEN
      EXECUTE format('ALTER TABLE inventario_nacional ATTACH PARTITION inventario FOR VALUES FROM (%s) TO (%s)', v_desde, v_hasta);
    ELSE
      EXECUTE format('CREATE FOREIGN TABLE remoto.%I PARTITION OF inventario_nacional FOR VALUES FROM (%s) TO (%s) SERVER %I OPTIONS (schema_name %L, table_name %L)',
                     'inventario_n' || r.id_nodo, v_desde, v_hasta, v_srv, 'public', 'inventario');
    END IF;
  END LOOP;
END $$;

-- ---------------------------------------------------------------------
-- Vistas de consolidacion (sirven en cualquier nodo; pensadas para N1)
-- ---------------------------------------------------------------------
CREATE VIEW reporte_ventas_departamento AS
SELECT d.id_nodo, v.departamento_id, d.nombre AS departamento,
       count(*) AS cantidad_ventas, sum(v.total_bs) AS total_bs,
       round(avg(v.total_bs), 2) AS ticket_promedio_bs,
       min(v.fecha_hora) AS primera_venta, max(v.fecha_hora) AS ultima_venta
FROM ventas_nacionales v
JOIN departamentos d USING (departamento_id)
GROUP BY d.id_nodo, v.departamento_id, d.nombre, d.numero
ORDER BY d.numero;

CREATE VIEW stock_nacional_producto AS
SELECT p.id_producto, p.nombre, p.categoria,
       sum(i.stock_actual) AS stock_total,
       count(*) FILTER (WHERE i.stock_actual < i.stock_minimo) AS almacenes_bajo_minimo
FROM inventario_nacional i
JOIN productos_catalogo p USING (id_producto)
GROUP BY p.id_producto, p.nombre, p.categoria;

-- Traspasos de todos los nodos (bitacoras de cada coordinador)
DO $$
DECLARE
  v_sql text := 'SELECT * FROM public.traspasos';
  r record;
BEGIN
  FOR r IN SELECT id_nodo FROM nodos WHERE id_nodo <> nodo_actual() ORDER BY 1 LOOP
    v_sql := v_sql || format(' UNION ALL SELECT * FROM remoto.%I', 'traspasos_n' || r.id_nodo);
  END LOOP;
  EXECUTE 'CREATE VIEW traspasos_nacional AS ' || v_sql;
END $$;

-- ---------------------------------------------------------------------
-- Consulta nacional TOLERANTE a caidas: en lugar de fallar, informa que
-- nodos no respondieron (resultado parcial documentado).
-- Un nodo que el detector de fallos marco caido se omite sin intentar la
-- conexion (respuesta inmediata); los demas se consultan normalmente.
-- La relacion ventas_nacionales, en cambio, es ESTRICTA: si un fragmento no
-- responde la consulta falla (no devuelve datos incompletos en silencio).
-- ---------------------------------------------------------------------
CREATE FUNCTION resumen_ventas_tolerante()
RETURNS TABLE (id_nodo smallint, departamento_id char(2), cantidad_ventas bigint,
               total_bs numeric, estado text, detalle_error text)
LANGUAGE plpgsql AS $$
DECLARE
  r       record;
  v_tabla text;
BEGIN
  FOR r IN SELECT n.id_nodo FROM nodos n ORDER BY n.id_nodo LOOP
    v_tabla := CASE WHEN r.id_nodo = nodo_actual() THEN 'public.ventas'
                    ELSE format('remoto.%I', 'ventas_n' || r.id_nodo) END;
    IF NOT nodo_disponible(r.id_nodo) THEN
      RETURN QUERY SELECT r.id_nodo, d.departamento_id, NULL::bigint, NULL::numeric,
                          'NO DISPONIBLE'::text, 'Nodo marcado caido por el detector de fallos'::text
                     FROM departamentos d WHERE d.id_nodo = r.id_nodo ORDER BY d.numero;
      CONTINUE;
    END IF;
    BEGIN
      RETURN QUERY EXECUTE format(
        'SELECT %s::smallint, v.departamento_id, count(*), sum(v.total_bs), ''DISPONIBLE''::text, NULL::text
           FROM %s v GROUP BY v.departamento_id ORDER BY v.departamento_id', r.id_nodo, v_tabla);
    EXCEPTION WHEN OTHERS THEN
      RETURN QUERY SELECT r.id_nodo, d.departamento_id, NULL::bigint, NULL::numeric,
                          'NO DISPONIBLE'::text, SQLERRM
                     FROM departamentos d WHERE d.id_nodo = r.id_nodo ORDER BY d.numero;
    END;
  END LOOP;
END $$;

-- Ventas de los nodos disponibles (devuelve tambien la lista de nodos omitidos via NOTICE)
CREATE FUNCTION ventas_nacionales_disponibles()
RETURNS SETOF ventas_nacionales
LANGUAGE plpgsql AS $$
DECLARE
  r         record;
  v_tabla   text;
  v_omitidos text[] := '{}';
BEGIN
  FOR r IN SELECT n.id_nodo FROM nodos n ORDER BY n.id_nodo LOOP
    v_tabla := CASE WHEN r.id_nodo = nodo_actual() THEN 'public.ventas'
                    ELSE format('remoto.%I', 'ventas_n' || r.id_nodo) END;
    IF NOT nodo_disponible(r.id_nodo) THEN
      v_omitidos := v_omitidos || ('nodo' || r.id_nodo);
      CONTINUE;
    END IF;
    BEGIN
      RETURN QUERY EXECUTE format('SELECT id_venta, fecha_hora, departamento_id, id_cliente, id_empleado, total_bs, tipo_pago, estado FROM %s', v_tabla);
    EXCEPTION WHEN OTHERS THEN
      v_omitidos := v_omitidos || ('nodo' || r.id_nodo);
    END;
  END LOOP;
  IF cardinality(v_omitidos) > 0 THEN
    RAISE NOTICE 'Resultado PARCIAL: nodos no disponibles %', v_omitidos;
  END IF;
END $$;

-- ---------------------------------------------------------------------
-- Solo Nodo 1: reconstruccion de la fragmentacion VERTICAL de CLIENTES
-- CLIENTES = FC1 (datos generales, en el nodo de cada depto) JOIN FC2 (financiero, N1)
-- ---------------------------------------------------------------------
\if :es_nodo1
CREATE VIEW clientes_completo AS
SELECT c.id_cliente, c.nit_ci, c.razon_social, c.telefono, c.direccion, c.departamento_id,
       f.limite_credito, f.saldo_pendiente, f.calificacion_riesgo, f.estado_credito
FROM clientes_nacionales c
JOIN clientes_financiero f USING (id_cliente);
COMMENT ON VIEW clientes_completo IS 'Reconstruccion de CLIENTES: FC1 (distribuido) JOIN FC2 (Nodo 1) por id_cliente.';
\endif
