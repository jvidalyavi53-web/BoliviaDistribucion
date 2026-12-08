-- =====================================================================
-- 50 - Funciones de negocio LOCALES (autonomia: no usan tablas remotas)
-- Una venta se valida y registra solo con datos del nodo y con el
-- catalogo replicado, por eso sigue funcionando aunque la red caiga.
-- =====================================================================

-- Registrar una venta en el fragmento local y descontar stock del almacen.
-- p_items: [{"id_producto": 12, "cantidad": 3}, ...]  (1 a 9 lineas)
CREATE FUNCTION registrar_venta(
  p_departamento char(2),
  p_id_cliente   bigint,
  p_id_empleado  int,
  p_id_almacen   int,
  p_items        jsonb,
  p_tipo_pago    text DEFAULT 'CONTADO')
RETURNS bigint
LANGUAGE plpgsql AS $$
DECLARE
  v_id     bigint;
  v_linea  int := 0;
  v_total  numeric(14,2) := 0;
  v_precio numeric(12,2);
  it       record;
BEGIN
  IF NOT (p_departamento = ANY (deptos_locales())) THEN
    RAISE EXCEPTION 'El departamento % no pertenece al nodo % (fragmento %)',
      p_departamento, nodo_actual(), deptos_locales() USING ERRCODE = 'check_violation';
  END IF;
  IF departamento_de_almacen(p_id_almacen) IS DISTINCT FROM p_departamento THEN
    RAISE EXCEPTION 'El almacen % no pertenece al departamento %', p_id_almacen, p_departamento;
  END IF;
  IF p_tipo_pago NOT IN ('CONTADO', 'CREDITO') THEN
    RAISE EXCEPTION 'Tipo de pago invalido: %', p_tipo_pago;
  END IF;
  IF jsonb_typeof(p_items) <> 'array' OR jsonb_array_length(p_items) NOT BETWEEN 1 AND 9 THEN
    RAISE EXCEPTION 'La venta debe tener entre 1 y 9 lineas';
  END IF;

  v_id := nextval(format('seq_venta_%s', lower(p_departamento))::regclass);

  INSERT INTO ventas (id_venta, fecha_hora, departamento_id, id_cliente, id_empleado, total_bs, tipo_pago, estado)
  VALUES (v_id, localtimestamp, p_departamento, p_id_cliente, p_id_empleado, 0, p_tipo_pago,
          CASE WHEN p_tipo_pago = 'CREDITO' THEN 'PENDIENTE_VALIDACION_CREDITO' ELSE 'REGISTRADA' END);

  -- Bloquea primero las filas de inventario de la venta en orden de producto: dos ventas
  -- simultaneas con los mismos productos en distinto orden (A,B y B,A) no se interbloquean.
  -- Es el mismo criterio de orden fijo que usa traspaso_2pc (por id_almacen).
  PERFORM 1 FROM inventario
   WHERE id_almacen = p_id_almacen
     AND id_producto IN (SELECT (e ->> 'id_producto')::int FROM jsonb_array_elements(p_items) AS e)
   ORDER BY id_producto
     FOR UPDATE;

  FOR it IN
    SELECT (e ->> 'id_producto')::int AS id_producto, (e ->> 'cantidad')::int AS cantidad
    FROM jsonb_array_elements(p_items) AS e
  LOOP
    v_linea := v_linea + 1;
    IF it.cantidad IS NULL OR it.cantidad <= 0 THEN
      RAISE EXCEPTION 'Cantidad invalida en la linea %', v_linea;
    END IF;
    SELECT precio_unitario INTO v_precio FROM productos_catalogo WHERE id_producto = it.id_producto;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'El producto % no existe en el catalogo', it.id_producto;
    END IF;
    UPDATE inventario SET stock_actual = stock_actual - it.cantidad
     WHERE id_almacen = p_id_almacen AND id_producto = it.id_producto;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'El producto % no tiene inventario en el almacen %', it.id_producto, p_id_almacen;
    END IF;
    INSERT INTO detalle_venta (id_detalle, id_venta, id_producto, cantidad, precio_aplicado, subtotal)
    VALUES (v_id * 10 + v_linea, v_id, it.id_producto, it.cantidad, v_precio, it.cantidad * v_precio);
    v_total := v_total + it.cantidad * v_precio;
  END LOOP;

  UPDATE ventas SET total_bs = v_total WHERE id_venta = v_id;
  RETURN v_id;
END $$;
COMMENT ON FUNCTION registrar_venta IS 'Operacion 100% local: fragmento de ventas + inventario propio + catalogo replicado.';

-- Devuelve al inventario lo descontado por una venta (rechazo de credito)
CREATE FUNCTION reponer_stock_venta(p_id_venta bigint, p_id_almacen int)
RETURNS void LANGUAGE sql AS $$
  -- bloqueo en orden de producto antes de actualizar (evita interbloqueos con ventas simultaneas)
  SELECT 1 FROM inventario i
   WHERE i.id_almacen = p_id_almacen
     AND i.id_producto IN (SELECT d.id_producto FROM detalle_venta d WHERE d.id_venta = p_id_venta)
   ORDER BY i.id_producto
     FOR UPDATE;
  UPDATE inventario i SET stock_actual = i.stock_actual + d.cantidad
    FROM detalle_venta d
   WHERE d.id_venta = p_id_venta AND i.id_almacen = p_id_almacen AND i.id_producto = d.id_producto
$$;

-- Huella del catalogo: igual en todos los nodos cuando la replica convergio
CREATE FUNCTION huella_catalogo() RETURNS text
LANGUAGE sql STABLE AS $$
  SELECT md5(coalesce(string_agg(id_producto || '|' || codigo_barras || '|' || nombre || '|' || precio_unitario, ',' ORDER BY id_producto), ''))
  FROM productos_catalogo
$$;

-- Estado del nodo para el panel de salud y "make estado"
CREATE FUNCTION estado_nodo() RETURNS jsonb
LANGUAGE plpgsql STABLE AS $$
DECLARE
  v jsonb;
  v_repl jsonb;
BEGIN
  IF nodo_actual() IN (0, 1) THEN
    SELECT coalesce(jsonb_agg(jsonb_build_object(
             'slot', slot_name, 'activo', active,
             'wal_retenido_bytes', pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn))), '[]'::jsonb)
      INTO v_repl
      FROM pg_replication_slots WHERE slot_type = 'logical';
    v_repl := jsonb_build_object('rol', 'publicador', 'slots', v_repl);
  ELSE
    SELECT coalesce(jsonb_agg(jsonb_build_object(
             'suscripcion', s.subname,
             'activa', s.subenabled,
             'worker_activo', st.pid IS NOT NULL,
             'ultimo_mensaje', st.last_msg_receipt_time,
             'seg_desde_ultimo_mensaje', round(extract(epoch FROM (clock_timestamp() - st.last_msg_send_time))::numeric, 3))), '[]'::jsonb)
      INTO v_repl
      FROM pg_subscription s
      LEFT JOIN pg_stat_subscription st ON st.subid = s.oid AND st.relid IS NULL;
    v_repl := jsonb_build_object('rol', 'suscriptor', 'suscripciones', v_repl);
  END IF;

  SELECT jsonb_build_object(
    'id_nodo', nodo_actual(),
    'departamentos', to_jsonb(deptos_locales()),
    'hora_servidor', clock_timestamp(),
    'conteos', jsonb_build_object(
        'ventas', (SELECT count(*) FROM ventas),
        'detalle_venta', (SELECT count(*) FROM detalle_venta),
        'clientes', (SELECT count(*) FROM clientes_datos_generales),
        'almacenes', (SELECT count(*) FROM almacenes),
        'inventario', (SELECT count(*) FROM inventario),
        'productos', (SELECT count(*) FROM productos_catalogo),
        'traspasos', (SELECT count(*) FROM traspasos)),
    'preparadas', (SELECT count(*) FROM pg_prepared_xacts WHERE database = current_database()),
    'preparadas_antiguas', (SELECT count(*) FROM pg_prepared_xacts
                             WHERE database = current_database() AND prepared < now() - interval '30 seconds'),
    'traspasos_pendientes', (SELECT count(*) FROM traspasos WHERE estado IN ('INICIADO', 'CONFIRMADO', 'CONFIRMADO_PENDIENTE')),
    'ventas_credito_pendientes', (SELECT count(*) FROM ventas WHERE estado = 'PENDIENTE_VALIDACION_CREDITO'),
    'huella_catalogo', huella_catalogo(),
    'replicacion', v_repl)
  INTO v;
  -- Vista del detector de fallos (no existe en la linea base centralizada)
  IF to_regprocedure('estado_red_json()') IS NOT NULL THEN
    EXECUTE 'SELECT estado_red_json()' INTO v_repl;
    v := v || jsonb_build_object('detector_fallos', v_repl);
  END IF;
  RETURN v;
END $$;
