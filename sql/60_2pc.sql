-- =====================================================================
-- 60 - Transacciones distribuidas con Compromiso en Dos Fases (2PC)
--
-- postgres_fdw NO ofrece commit atomico entre servidores (confirma los
-- remotos uno tras otro), por eso los traspasos usan 2PC EXPLICITO:
--   Fase 1 (votacion): cada participante ejecuta su parte en una sesion
--     dblink propia y la deja en PREPARE TRANSACTION (voto SI). Un error,
--     stock insuficiente o un nodo inalcanzable es un voto NO.
--   Decision: el COORDINADOR (= nodo ORIGEN del traspaso) registra
--     CONFIRMADO en su bitacora y hace COMMIT local: punto sin retorno.
--   Fase 2: COMMIT PREPARED en cada participante (o ROLLBACK PREPARED si
--     la decision fue ABORTAR).
-- Si un participante no responde en la fase 2, el traspaso queda
-- CONFIRMADO_PENDIENTE y el recuperador termina el trabajo cuando vuelve.
-- Identificadores globales (gid): tr-<nodo coordinador>-<id>-<O|D>
--                                 cr-<nodo coordinador>-<id>-<V|F>
-- Requiere max_prepared_transactions > 0 en todos los nodos.
-- =====================================================================

-- Registro de eventos para seguir el protocolo en vivo
CREATE FUNCTION tr_evento(p_id bigint, p_fase text, p_detalle text)
RETURNS void LANGUAGE sql AS $$
  INSERT INTO traspasos_eventos (id_traspaso, fase, detalle) VALUES (p_id, p_fase, p_detalle)
$$;

-- Decision global de una transaccion que coordina ESTE nodo
CREATE FUNCTION decision_global(p_gid_base text)
RETURNS text LANGUAGE sql STABLE AS $$
  SELECT coalesce(
    (SELECT estado FROM traspasos WHERE gid_base = p_gid_base),
    (SELECT estado FROM validaciones_credito WHERE gid_base = p_gid_base),
    'DESCONOCIDO')
$$;
COMMENT ON FUNCTION decision_global IS 'Consultada por los participantes (via dblink) para resolver transacciones preparadas en duda.';

-- Cierra una conexion dblink si existe (nunca falla)
CREATE FUNCTION dbl_cerrar(p_conn text)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  IF p_conn = ANY (coalesce(dblink_get_connections(), '{}'::text[])) THEN
    PERFORM dblink_disconnect(p_conn);
  END IF;
EXCEPTION WHEN OTHERS THEN
  NULL;
END $$;

-- =====================================================================
-- TRASPASO INTERDEPARTAMENTAL DE INVENTARIO
-- Se invoca en el nodo ORIGEN:  CALL traspaso_2pc(21, 81, 15, 40);
-- p_simular (solo pruebas y demostracion):
--   PAUSA_ENTRE_PREPARES : tras preparar el primer participante (caida del destino antes de PREPARE)
--   PAUSA_ANTES_DECISION : ambos preparados, antes de registrar la decision
--   PAUSA_ANTES_COMMIT   : decision registrada, antes de COMMIT PREPARED (caida del destino o del coordinador)
-- =====================================================================
CREATE PROCEDURE traspaso_2pc(
  p_almacen_origen  int,
  p_almacen_destino int,
  p_id_producto     int,
  p_cantidad        int,
  INOUT p_id_traspaso bigint DEFAULT NULL,
  INOUT p_estado      text   DEFAULT NULL,
  p_simular         text   DEFAULT NULL,
  p_pausa_seg       int    DEFAULT 0)
LANGUAGE plpgsql AS $$
DECLARE
  v_nodo    smallint := nodo_actual();
  v_n_o     smallint := nodo_de_almacen(p_almacen_origen);
  v_n_d     smallint := nodo_de_almacen(p_almacen_destino);
  v_id      bigint;
  v_gid     text;
  v_orden   text[];
  v_rol     text;
  v_nodo_p  smallint;
  v_conn    text;
  v_prep_o  boolean := false;
  v_prep_d  boolean := false;
  v_fin_o   boolean := false;
  v_fin_d   boolean := false;
  v_error   text;
  v_err2    text;
  v_res     text;
  v_ok      boolean;
  v_i       int;
BEGIN
  -- ---------------- validaciones ----------------
  IF v_n_o IS NULL OR v_n_d IS NULL THEN
    RAISE EXCEPTION 'Almacen inexistente (convencion id_almacen = numero_depto*10 + 1|2): % -> %', p_almacen_origen, p_almacen_destino;
  END IF;
  IF p_almacen_origen = p_almacen_destino THEN
    RAISE EXCEPTION 'El almacen origen y el destino deben ser distintos';
  END IF;
  IF v_n_o <> v_nodo THEN
    RAISE EXCEPTION 'El traspaso debe iniciarse en el nodo origen (nodo %), este es el nodo %', v_n_o, v_nodo;
  END IF;
  IF p_cantidad IS NULL OR p_cantidad <= 0 THEN
    RAISE EXCEPTION 'La cantidad debe ser mayor a cero';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM productos_catalogo WHERE id_producto = p_id_producto) THEN
    RAISE EXCEPTION 'El producto % no existe en el catalogo', p_id_producto;
  END IF;
  IF p_simular IS NOT NULL AND p_simular NOT IN ('PAUSA_ENTRE_PREPARES', 'PAUSA_ANTES_DECISION', 'PAUSA_ANTES_COMMIT') THEN
    RAISE EXCEPTION 'Simulacion desconocida: %', p_simular;
  END IF;

  -- ---------------- registro INICIADO (durable) ----------------
  v_id  := nextval('seq_traspaso');
  v_gid := format('tr-%s-%s', v_nodo, v_id);
  INSERT INTO traspasos (id_traspaso, gid_base, nodo_coordinador, id_almacen_origen, id_almacen_destino,
                         nodo_origen, nodo_destino, id_producto, cantidad, estado)
  VALUES (v_id, v_gid, v_nodo, p_almacen_origen, p_almacen_destino, v_n_o, v_n_d, p_id_producto, p_cantidad, 'INICIADO');
  PERFORM tr_evento(v_id, 'INICIO', format(
    'Coordinador: nodo %s. Origen almacen %s (nodo %s) -> destino almacen %s (nodo %s). Producto %s, cantidad %s.',
    v_nodo, p_almacen_origen, v_n_o, p_almacen_destino, v_n_d, p_id_producto, p_cantidad));
  p_id_traspaso := v_id;
  COMMIT;

  -- ---------------- FASE 1: votacion (orden por id_almacen: evita interbloqueos) ----------------
  v_orden := CASE WHEN p_almacen_origen < p_almacen_destino THEN ARRAY['O', 'D'] ELSE ARRAY['D', 'O'] END;

  FOR v_i IN 1 .. 2 LOOP
    v_rol    := v_orden[v_i];
    v_nodo_p := CASE v_rol WHEN 'O' THEN v_n_o ELSE v_n_d END;
    v_conn   := v_gid || '-' || v_rol;

    IF v_i = 2 AND p_simular = 'PAUSA_ENTRE_PREPARES' THEN
      PERFORM tr_evento(v_id, 'SIMULACION', format('Pausa de %s s antes de preparar el segundo participante', p_pausa_seg));
      COMMIT;
      PERFORM pg_sleep(p_pausa_seg);
    END IF;

    BEGIN
      IF NOT nodo_disponible(v_nodo_p) THEN
        RAISE EXCEPTION 'nodo marcado caido por el detector de fallos (no se intenta la conexion)';
      END IF;
      PERFORM dblink_connect(v_conn, 'srv_dbl_nodo' || v_nodo_p);
      PERFORM dblink_exec(v_conn, 'BEGIN');
      IF v_rol = 'O' THEN
        v_res := dblink_exec(v_conn, format(
          'UPDATE inventario SET stock_actual = stock_actual - %s WHERE id_almacen = %s AND id_producto = %s',
          p_cantidad, p_almacen_origen, p_id_producto));
        IF v_res <> 'UPDATE 1' THEN
          RAISE EXCEPTION 'El almacen % no registra el producto %', p_almacen_origen, p_id_producto;
        END IF;
      ELSE
        PERFORM dblink_exec(v_conn, format(
          'INSERT INTO inventario (id_almacen, id_producto, stock_actual, stock_minimo) VALUES (%s, %s, %s, 0) '
          'ON CONFLICT (id_almacen, id_producto) DO UPDATE SET stock_actual = inventario.stock_actual + EXCLUDED.stock_actual',
          p_almacen_destino, p_id_producto, p_cantidad));
      END IF;
      PERFORM dblink_exec(v_conn, format('PREPARE TRANSACTION %L', v_conn));
      IF v_rol = 'O' THEN v_prep_o := true; ELSE v_prep_d := true; END IF;
    EXCEPTION WHEN OTHERS THEN
      v_error := format('Participante %s (nodo %s) voto NO: %s',
                        CASE v_rol WHEN 'O' THEN 'ORIGEN' ELSE 'DESTINO' END, v_nodo_p, SQLERRM);
      PERFORM dbl_cerrar(v_conn);   -- cerrar la sesion descarta su transaccion no preparada
    END;

    IF v_error IS NULL THEN
      PERFORM tr_evento(v_id, CASE v_rol WHEN 'O' THEN 'PREPARADO_ORIGEN' ELSE 'PREPARADO_DESTINO' END,
                        format('PREPARE TRANSACTION ''%s'' en nodo %s: voto SI', v_conn, v_nodo_p));
      COMMIT;
    ELSE
      PERFORM tr_evento(v_id, 'VOTO_NO', v_error);
      COMMIT;
      EXIT;
    END IF;
  END LOOP;

  -- ---------------- DECISION ----------------
  IF v_prep_o AND v_prep_d THEN
    IF p_simular = 'PAUSA_ANTES_DECISION' THEN
      PERFORM tr_evento(v_id, 'SIMULACION', format('Pausa de %s s con ambos participantes preparados, antes de decidir', p_pausa_seg));
      COMMIT;
      PERFORM pg_sleep(p_pausa_seg);
    END IF;
    UPDATE traspasos SET estado = 'CONFIRMADO', decidido_en = clock_timestamp()
     WHERE id_traspaso = v_id AND estado = 'INICIADO';
    IF FOUND THEN
      PERFORM tr_evento(v_id, 'DECISION_CONFIRMAR', 'Ambos votaron SI. Decision global CONFIRMAR registrada en la bitacora (punto sin retorno).');
      COMMIT;
    ELSE
      v_error := 'El recuperador ya habia abortado el traspaso (tiempo de decision vencido)';
    END IF;
  ELSIF v_error IS NULL THEN
    v_error := 'Fase 1 incompleta';
  END IF;

  -- ---------------- ABORTO: deshacer lo preparado ----------------
  IF v_error IS NOT NULL THEN
    UPDATE traspasos SET estado = 'ABORTADO', decidido_en = coalesce(decidido_en, clock_timestamp()), motivo = v_error
     WHERE id_traspaso = v_id AND estado IN ('INICIADO', 'ABORTADO');
    PERFORM tr_evento(v_id, 'DECISION_ABORTAR', 'Decision global ABORTAR: ' || v_error);
    COMMIT;
    FOREACH v_rol IN ARRAY ARRAY['O', 'D'] LOOP
      v_conn   := v_gid || '-' || v_rol;
      v_nodo_p := CASE v_rol WHEN 'O' THEN v_n_o ELSE v_n_d END;
      IF (v_rol = 'O' AND v_prep_o) OR (v_rol = 'D' AND v_prep_d) THEN
        v_ok := false;
        BEGIN
          IF NOT nodo_disponible(v_nodo_p) THEN
            RAISE EXCEPTION 'nodo % marcado caido por el detector de fallos', v_nodo_p;
          END IF;
          PERFORM dblink_exec(v_conn, format('ROLLBACK PREPARED %L', v_conn));
          v_ok := true;
        EXCEPTION WHEN OTHERS THEN
          v_err2 := SQLERRM;
        END;
        PERFORM tr_evento(v_id, 'ROLLBACK_' || CASE v_rol WHEN 'O' THEN 'ORIGEN' ELSE 'DESTINO' END,
          CASE WHEN v_ok THEN format('ROLLBACK PREPARED ''%s'' ejecutado: el stock vuelve a su valor original', v_conn)
               ELSE format('No se pudo deshacer ''%s'' ahora (%s); lo resolvera el recuperador', v_conn, v_err2) END);
        COMMIT;
      END IF;
      PERFORM dbl_cerrar(v_conn);
    END LOOP;
    UPDATE traspasos SET finalizado_en = clock_timestamp() WHERE id_traspaso = v_id;
    COMMIT;
    p_estado := 'ABORTADO';
    RETURN;
  END IF;

  -- ---------------- FASE 2: confirmar en cada participante ----------------
  IF p_simular = 'PAUSA_ANTES_COMMIT' THEN
    PERFORM tr_evento(v_id, 'SIMULACION', format('Pausa de %s s entre la decision y COMMIT PREPARED', p_pausa_seg));
    COMMIT;
    PERFORM pg_sleep(p_pausa_seg);
  END IF;

  FOREACH v_rol IN ARRAY v_orden LOOP
    v_conn   := v_gid || '-' || v_rol;
    v_nodo_p := CASE v_rol WHEN 'O' THEN v_n_o ELSE v_n_d END;
    v_ok := false;
    IF NOT nodo_disponible(v_nodo_p) THEN
      v_err2 := 'nodo marcado caido por el detector de fallos';
    ELSE
      BEGIN
        PERFORM dblink_exec(v_conn, format('COMMIT PREPARED %L', v_conn));
        v_ok := true;
      EXCEPTION WHEN OTHERS THEN
        -- la sesion pudo romperse: un reintento con conexion nueva
        BEGIN
          PERFORM dbl_cerrar(v_conn);
          IF NOT nodo_disponible(v_nodo_p) THEN
            RAISE EXCEPTION 'nodo marcado caido por el detector de fallos';
          END IF;
          PERFORM dblink_exec('srv_dbl_nodo' || v_nodo_p, format('COMMIT PREPARED %L', v_conn));
          v_ok := true;
        EXCEPTION WHEN OTHERS THEN
          v_err2 := SQLERRM;
        END;
      END;
    END IF;
    IF v_rol = 'O' THEN v_fin_o := v_ok; ELSE v_fin_d := v_ok; END IF;
    PERFORM tr_evento(v_id, 'COMMIT_' || CASE v_rol WHEN 'O' THEN 'ORIGEN' ELSE 'DESTINO' END,
      CASE WHEN v_ok THEN format('COMMIT PREPARED ''%s'' en nodo %s', v_conn, v_nodo_p)
           ELSE format('Nodo %s no confirmo ''%s'' (%s); queda pendiente para el recuperador', v_nodo_p, v_conn, v_err2) END);
    COMMIT;
    PERFORM dbl_cerrar(v_conn);
  END LOOP;

  IF v_fin_o AND v_fin_d THEN
    UPDATE traspasos SET estado = 'COMPLETADO', finalizado_en = clock_timestamp() WHERE id_traspaso = v_id;
    PERFORM tr_evento(v_id, 'FIN', 'Traspaso completado en ambos nodos');
    p_estado := 'COMPLETADO';
  ELSE
    UPDATE traspasos SET estado = 'CONFIRMADO_PENDIENTE' WHERE id_traspaso = v_id;
    PERFORM tr_evento(v_id, 'FIN_PENDIENTE', 'Decision CONFIRMAR registrada; falta el acuse de un participante');
    p_estado := 'CONFIRMADO_PENDIENTE';
  END IF;
  COMMIT;
END $$;
COMMENT ON PROCEDURE traspaso_2pc IS 'Traspaso de inventario entre almacenes de distintos departamentos con 2PC explicito. Coordinador = nodo origen.';

-- =====================================================================
-- VENTA A CREDITO: 2PC entre el nodo de la venta y el Nodo 1 (financiero)
--   Participante V (nodo local): la venta pasa de PENDIENTE_VALIDACION_CREDITO a REGISTRADA
--   Participante F (Nodo 1)    : verifica limite y estado, carga el saldo y registra el movimiento
-- Si el Nodo 1 no responde, la venta queda PENDIENTE (autonomia local) y
-- el recuperador reintenta. Si el credito no alcanza, se RECHAZA y se repone el stock.
-- =====================================================================
CREATE PROCEDURE validar_credito_2pc(
  p_id_venta   bigint,
  p_id_almacen int,
  INOUT p_estado text DEFAULT NULL,
  INOUT p_motivo text DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE
  v_nodo     smallint := nodo_actual();
  v_venta    record;
  v_id       bigint;
  v_gid      text;
  v_conn_v   text;
  v_conn_f   text;
  v_prep_v   boolean := false;
  v_prep_f   boolean := false;
  v_rechazo  text;
  v_error    text;
  v_fin      boolean := true;
  v_fin_rol  boolean;
  v_disp     numeric;
  v_estado_c text;
  v_conn     text;
BEGIN
  SELECT * INTO v_venta FROM ventas WHERE id_venta = p_id_venta;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'La venta % no existe en este nodo', p_id_venta;
  END IF;
  IF v_venta.estado <> 'PENDIENTE_VALIDACION_CREDITO' THEN
    p_estado := v_venta.estado;
    p_motivo := 'La venta no esta pendiente de validacion';
    RETURN;
  END IF;

  v_id     := nextval('seq_validacion');
  v_gid    := format('cr-%s-%s', v_nodo, v_id);
  v_conn_v := v_gid || '-V';
  v_conn_f := v_gid || '-F';
  INSERT INTO validaciones_credito (id_validacion, gid_base, id_venta, id_cliente, monto_bs, estado, motivo)
  VALUES (v_id, v_gid, p_id_venta, v_venta.id_cliente, v_venta.total_bs, 'INICIADO', 'almacen=' || p_id_almacen);
  COMMIT;

  -- Fase 1, participante F (Nodo 1): bloquea la fila financiera y verifica el credito
  BEGIN
    IF NOT nodo_disponible(1) THEN
      RAISE EXCEPTION 'marcado caido por el detector de fallos (no se intenta la conexion)';
    END IF;
    PERFORM dblink_connect(v_conn_f, 'srv_dbl_nodo1');
    PERFORM dblink_exec(v_conn_f, 'BEGIN');
    SELECT t.disponible, t.estado_credito INTO v_disp, v_estado_c
      FROM dblink(v_conn_f, format(
        'SELECT limite_credito - saldo_pendiente, estado_credito FROM clientes_financiero WHERE id_cliente = %s FOR UPDATE',
        v_venta.id_cliente)) AS t(disponible numeric, estado_credito text);
    IF v_estado_c IS NULL THEN
      v_rechazo := 'El cliente no tiene registro financiero en el Nodo 1';
    ELSIF v_estado_c <> 'ACTIVO' THEN
      v_rechazo := 'Credito ' || v_estado_c;
    ELSIF v_disp < v_venta.total_bs THEN
      v_rechazo := format('Credito insuficiente: disponible %s Bs, venta %s Bs', v_disp, v_venta.total_bs);
    ELSE
      PERFORM dblink_exec(v_conn_f, format(
        'UPDATE clientes_financiero SET saldo_pendiente = saldo_pendiente + %s WHERE id_cliente = %s',
        v_venta.total_bs, v_venta.id_cliente));
      PERFORM dblink_exec(v_conn_f, format(
        'INSERT INTO movimientos_credito (id_cliente, tipo, monto_bs, id_venta, departamento_id, referencia) VALUES (%s, %L, %s, %s, %L, %L)',
        v_venta.id_cliente, 'CARGO', v_venta.total_bs, p_id_venta, v_venta.departamento_id, v_gid));
      PERFORM dblink_exec(v_conn_f, format('PREPARE TRANSACTION %L', v_conn_f));
      v_prep_f := true;
    END IF;
  EXCEPTION WHEN OTHERS THEN
    v_error := 'Nodo 1 (financiero) no disponible o con error: ' || SQLERRM;
  END;
  IF NOT v_prep_f THEN
    PERFORM dbl_cerrar(v_conn_f);
  END IF;

  -- Fase 1, participante V (nodo local)
  IF v_prep_f THEN
    BEGIN
      PERFORM dblink_connect(v_conn_v, 'srv_dbl_nodo' || v_nodo);
      PERFORM dblink_exec(v_conn_v, 'BEGIN');
      IF dblink_exec(v_conn_v, format(
           'UPDATE ventas SET estado = %L WHERE id_venta = %s AND estado = %L',
           'REGISTRADA', p_id_venta, 'PENDIENTE_VALIDACION_CREDITO')) <> 'UPDATE 1' THEN
        RAISE EXCEPTION 'La venta cambio de estado durante la validacion';
      END IF;
      PERFORM dblink_exec(v_conn_v, format('PREPARE TRANSACTION %L', v_conn_v));
      v_prep_v := true;
    EXCEPTION WHEN OTHERS THEN
      v_error := 'Participante local: ' || SQLERRM;
      PERFORM dbl_cerrar(v_conn_v);
    END;
  END IF;

  -- Decision
  IF v_prep_f AND v_prep_v THEN
    UPDATE validaciones_credito SET estado = 'CONFIRMADO', decidido_en = clock_timestamp()
     WHERE id_validacion = v_id AND estado = 'INICIADO';
    IF NOT FOUND THEN
      v_error := 'Validacion abortada por el recuperador';
    END IF;
    COMMIT;
  END IF;

  IF NOT (v_prep_f AND v_prep_v) OR v_error IS NOT NULL THEN
    UPDATE validaciones_credito
       SET estado = CASE WHEN v_rechazo IS NOT NULL THEN 'RECHAZADO' ELSE 'ABORTADO' END,
           decidido_en = clock_timestamp(), finalizado_en = clock_timestamp(),
           motivo = coalesce(v_rechazo, v_error) || ' | almacen=' || p_id_almacen
     WHERE id_validacion = v_id AND estado = 'INICIADO';
    COMMIT;
    FOREACH v_conn IN ARRAY ARRAY[v_conn_f, v_conn_v] LOOP
      IF (v_conn = v_conn_f AND v_prep_f) OR (v_conn = v_conn_v AND v_prep_v) THEN
        BEGIN
          IF v_conn = v_conn_f AND NOT nodo_disponible(1) THEN
            RAISE EXCEPTION 'Nodo 1 marcado caido por el detector de fallos';
          END IF;
          PERFORM dblink_exec(v_conn, format('ROLLBACK PREPARED %L', v_conn));
        EXCEPTION WHEN OTHERS THEN
          NULL;  -- lo resuelve el recuperador (decision ABORTADO)
        END;
      END IF;
      PERFORM dbl_cerrar(v_conn);
    END LOOP;
    IF v_rechazo IS NOT NULL THEN
      UPDATE ventas SET estado = 'RECHAZADA_CREDITO' WHERE id_venta = p_id_venta AND estado = 'PENDIENTE_VALIDACION_CREDITO';
      PERFORM reponer_stock_venta(p_id_venta, p_id_almacen);
      COMMIT;
      p_estado := 'RECHAZADO';
      p_motivo := v_rechazo;
    ELSE
      p_estado := 'PENDIENTE_VALIDACION_CREDITO';
      p_motivo := v_error;
    END IF;
    RETURN;
  END IF;

  -- Fase 2
  FOREACH v_conn IN ARRAY ARRAY[v_conn_f, v_conn_v] LOOP
    v_fin_rol := false;
    BEGIN
      IF v_conn = v_conn_f AND NOT nodo_disponible(1) THEN
        RAISE EXCEPTION 'Nodo 1 marcado caido por el detector de fallos';
      END IF;
      PERFORM dblink_exec(v_conn, format('COMMIT PREPARED %L', v_conn));
      v_fin_rol := true;
    EXCEPTION WHEN OTHERS THEN
      v_fin := false;
    END;
    PERFORM dbl_cerrar(v_conn);
  END LOOP;
  UPDATE validaciones_credito
     SET estado = CASE WHEN v_fin THEN 'COMPLETADO' ELSE 'CONFIRMADO_PENDIENTE' END,
         finalizado_en = CASE WHEN v_fin THEN clock_timestamp() END
   WHERE id_validacion = v_id;
  COMMIT;
  p_estado := CASE WHEN v_fin THEN 'REGISTRADA' ELSE 'CONFIRMADO_PENDIENTE' END;
  p_motivo := 'Credito aprobado y cargado en el Nodo 1';
END $$;

-- =====================================================================
-- RECUPERADOR (lo ejecuta el servicio bd_recuperador cada 10 s en cada nodo)
--  A) Participante: resuelve transacciones preparadas en duda preguntando la
--     decision al coordinador (prefijo del gid). Sin respuesta del
--     coordinador NO decide: es la propiedad de bloqueo de 2PC.
--  B) Coordinador: aborto presumido de lo que quedo INICIADO mas de 60 s.
--  C) Coordinador: completa los CONFIRMADO / CONFIRMADO_PENDIENTE.
--  D) Envia a La Paz (auditoria_central) los traspasos finalizados.
--  E) Reintenta validar ventas a credito pendientes (Nodo 1 volvio).
-- =====================================================================
CREATE PROCEDURE recuperar_2pc(INOUT p_resumen text DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE
  r          record;
  v_coord    smallint;
  v_base     text;
  v_dec      text;
  v_accion   text;
  v_log      text[] := '{}';
  v_rol      text;
  v_nodo_p   smallint;
  v_gid      text;
  v_cnt      bigint;
  v_pend     int;
  v_estado   text;
  v_motivo   text;
  v_alm      int;
BEGIN
  -- A) preparadas locales en duda
  FOR r IN
    SELECT gid FROM pg_prepared_xacts
     WHERE database = current_database()
       AND gid ~ '^(tr|cr)-[0-9]+-[0-9]+-[A-Z]$'
       AND prepared < clock_timestamp() - interval '15 seconds'
     ORDER BY prepared
  LOOP
    v_coord := split_part(r.gid, '-', 2)::smallint;
    v_base  := regexp_replace(r.gid, '-[A-Z]$', '');
    v_dec   := NULL;
    BEGIN
      IF v_coord = nodo_actual() THEN
        v_dec := decision_global(v_base);
      ELSIF NOT nodo_disponible(v_coord) THEN
        RAISE EXCEPTION 'coordinador marcado caido por el detector de fallos';
      ELSE
        SELECT t.d INTO v_dec
          FROM dblink('srv_dbl_nodo' || v_coord, format('SELECT decision_global(%L)', v_base)) AS t(d text);
      END IF;
    EXCEPTION WHEN OTHERS THEN
      v_dec := NULL;
      v_log := v_log || format('%s en duda: coordinador nodo %s inalcanzable, se mantiene preparada', r.gid, v_coord);
    END;
    v_accion := CASE
      WHEN v_dec IN ('CONFIRMADO', 'CONFIRMADO_PENDIENTE', 'COMPLETADO') THEN 'COMMIT PREPARED'
      WHEN v_dec IN ('ABORTADO', 'RECHAZADO', 'DESCONOCIDO') THEN 'ROLLBACK PREPARED'
      ELSE NULL END;
    IF v_accion IS NOT NULL THEN
      BEGIN
        PERFORM dblink_exec('srv_dbl_nodo' || nodo_actual(), format('%s %L', v_accion, r.gid));
        v_log := v_log || format('%s %s (decision del coordinador: %s)', v_accion, r.gid, v_dec);
      EXCEPTION WHEN OTHERS THEN
        v_log := v_log || format('Error resolviendo %s: %s', r.gid, SQLERRM);
      END;
    END IF;
  END LOOP;

  -- B) aborto presumido
  FOR r IN SELECT id_traspaso, gid_base FROM traspasos
            WHERE estado = 'INICIADO' AND creado_en < clock_timestamp() - interval '60 seconds' LOOP
    UPDATE traspasos SET estado = 'ABORTADO', decidido_en = clock_timestamp(), finalizado_en = clock_timestamp(),
           motivo = coalesce(motivo || ' | ', '') || 'Aborto presumido: sin decision tras 60 s'
     WHERE id_traspaso = r.id_traspaso AND estado = 'INICIADO';
    PERFORM tr_evento(r.id_traspaso, 'RECUPERADOR', 'Aborto presumido (sin decision tras 60 s)');
    v_log := v_log || format('%s abortado por tiempo', r.gid_base);
  END LOOP;
  UPDATE validaciones_credito SET estado = 'ABORTADO', decidido_en = clock_timestamp(), finalizado_en = clock_timestamp(),
         motivo = coalesce(motivo || ' | ', '') || 'Aborto presumido'
   WHERE estado = 'INICIADO' AND creado_en < clock_timestamp() - interval '60 seconds';
  COMMIT;

  -- C) completar confirmaciones pendientes (traspasos)
  FOR r IN SELECT * FROM traspasos
            WHERE estado IN ('CONFIRMADO', 'CONFIRMADO_PENDIENTE')
              AND decidido_en < clock_timestamp() - interval '15 seconds' LOOP
    v_pend := 0;
    FOREACH v_rol IN ARRAY ARRAY['O', 'D'] LOOP
      v_nodo_p := CASE v_rol WHEN 'O' THEN r.nodo_origen ELSE r.nodo_destino END;
      v_gid    := r.gid_base || '-' || v_rol;
      IF NOT nodo_disponible(v_nodo_p) THEN
        v_pend := v_pend + 1;
        CONTINUE;
      END IF;
      BEGIN
        SELECT t.c INTO v_cnt FROM dblink('srv_dbl_nodo' || v_nodo_p,
          format('SELECT count(*) FROM pg_prepared_xacts WHERE gid = %L', v_gid)) AS t(c bigint);
        IF v_cnt > 0 THEN
          PERFORM dblink_exec('srv_dbl_nodo' || v_nodo_p, format('COMMIT PREPARED %L', v_gid));
          v_log := v_log || format('COMMIT PREPARED %s en nodo %s (recuperacion)', v_gid, v_nodo_p);
        END IF;
      EXCEPTION WHEN OTHERS THEN
        v_pend := v_pend + 1;
      END;
    END LOOP;
    IF v_pend = 0 THEN
      UPDATE traspasos SET estado = 'COMPLETADO', finalizado_en = clock_timestamp() WHERE id_traspaso = r.id_traspaso;
      PERFORM tr_evento(r.id_traspaso, 'RECUPERADOR', 'Participantes confirmados: traspaso COMPLETADO');
      v_log := v_log || format('%s completado por el recuperador', r.gid_base);
    ELSIF r.estado = 'CONFIRMADO' THEN
      UPDATE traspasos SET estado = 'CONFIRMADO_PENDIENTE' WHERE id_traspaso = r.id_traspaso;
    END IF;
    COMMIT;
  END LOOP;

  -- C2) completar confirmaciones pendientes (credito)
  FOR r IN SELECT * FROM validaciones_credito
            WHERE estado IN ('CONFIRMADO', 'CONFIRMADO_PENDIENTE')
              AND decidido_en < clock_timestamp() - interval '15 seconds' LOOP
    v_pend := 0;
    FOREACH v_rol IN ARRAY ARRAY['F', 'V'] LOOP
      v_nodo_p := CASE v_rol WHEN 'F' THEN 1 ELSE nodo_actual() END;
      v_gid    := r.gid_base || '-' || v_rol;
      IF NOT nodo_disponible(v_nodo_p) THEN
        v_pend := v_pend + 1;
        CONTINUE;
      END IF;
      BEGIN
        SELECT t.c INTO v_cnt FROM dblink('srv_dbl_nodo' || v_nodo_p,
          format('SELECT count(*) FROM pg_prepared_xacts WHERE gid = %L', v_gid)) AS t(c bigint);
        IF v_cnt > 0 THEN
          PERFORM dblink_exec('srv_dbl_nodo' || v_nodo_p, format('COMMIT PREPARED %L', v_gid));
        END IF;
      EXCEPTION WHEN OTHERS THEN
        v_pend := v_pend + 1;
      END;
    END LOOP;
    IF v_pend = 0 THEN
      UPDATE validaciones_credito SET estado = 'COMPLETADO', finalizado_en = clock_timestamp() WHERE id_validacion = r.id_validacion;
    ELSE
      UPDATE validaciones_credito SET estado = 'CONFIRMADO_PENDIENTE' WHERE id_validacion = r.id_validacion;
    END IF;
    COMMIT;
  END LOOP;

  -- D) auditoria central en La Paz (si no responde, se reintenta en el proximo ciclo)
  FOR r IN SELECT * FROM traspasos WHERE NOT auditado AND estado IN ('COMPLETADO', 'ABORTADO') ORDER BY id_traspaso LOOP
    IF NOT nodo_disponible(1) THEN
      v_log := v_log || 'Auditoria diferida: Nodo 1 marcado caido por el detector de fallos'::text;
      EXIT;
    END IF;
    BEGIN
      PERFORM dblink_exec('srv_dbl_nodo1', format(
        'INSERT INTO auditoria_central (nodo_origen, tipo_evento, referencia, detalle) VALUES (%s, %L, %L, %L::jsonb) '
        'ON CONFLICT (nodo_origen, tipo_evento, referencia) DO NOTHING',
        nodo_actual(), 'TRASPASO_' || r.estado, r.gid_base, to_jsonb(r)::text));
      UPDATE traspasos SET auditado = true WHERE id_traspaso = r.id_traspaso;
    EXCEPTION WHEN OTHERS THEN
      v_log := v_log || 'Auditoria diferida: Nodo 1 no disponible'::text;
      EXIT;
    END;
  END LOOP;
  COMMIT;

  -- E) ventas a credito pendientes: reintentar cuando el Nodo 1 responda
  FOR r IN
    SELECT v.id_venta,
           (SELECT substring(vc.motivo FROM 'almacen=([0-9]+)')::int
              FROM validaciones_credito vc WHERE vc.id_venta = v.id_venta
             ORDER BY vc.id_validacion DESC LIMIT 1) AS id_almacen
      FROM ventas v
     WHERE v.estado = 'PENDIENTE_VALIDACION_CREDITO'
       AND NOT EXISTS (SELECT 1 FROM validaciones_credito vc
                        WHERE vc.id_venta = v.id_venta AND vc.estado IN ('INICIADO', 'CONFIRMADO', 'CONFIRMADO_PENDIENTE'))
       AND EXISTS (SELECT 1 FROM validaciones_credito vc
                    WHERE vc.id_venta = v.id_venta AND vc.creado_en < clock_timestamp() - interval '15 seconds')
     LIMIT 20
  LOOP
    EXIT WHEN r.id_almacen IS NULL OR NOT nodo_disponible(1);
    v_estado := NULL; v_motivo := NULL;
    CALL validar_credito_2pc(r.id_venta, r.id_almacen, v_estado, v_motivo);
    v_log := v_log || format('Venta %s a credito: %s', r.id_venta, v_estado);
    EXIT WHEN v_estado = 'PENDIENTE_VALIDACION_CREDITO';  -- Nodo 1 sigue caido
  END LOOP;

  p_resumen := CASE WHEN cardinality(v_log) = 0 THEN 'sin pendientes' ELSE array_to_string(v_log, '; ') END;
END $$;
COMMENT ON PROCEDURE recuperar_2pc IS 'Resolucion de transacciones en duda, aborto presumido, confirmaciones pendientes, auditoria diferida y credito pendiente.';
