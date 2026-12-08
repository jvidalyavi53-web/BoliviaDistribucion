-- =====================================================================
-- 35 - Detector de fallos por latidos (heartbeat)
--
-- Hallazgo medido en PostgreSQL 16.16 (evidencias de la fase 3): dblink y
-- postgres_fdw abren sus conexiones en modo no bloqueante y NO aplican
-- connect_timeout. Hacia un nodo detenido la espera dura lo que
-- tcp_user_timeout; hacia un nodo congelado (docker pause: el kernel acepta
-- la conexion TCP pero el servidor no responde) dura hasta statement_timeout.
--
-- Solucion: el servicio bd_recuperador sondea los 6 nodos cada pocos
-- segundos con pg_isready (libpq bloqueante: el limite de 3 s SI se cumple)
-- y publica en cada nodo vivo el vector de disponibilidad. Las funciones que
-- acceden a otros nodos (consultas tolerantes, 2PC, recuperador) consultan
-- nodo_disponible() ANTES de conectarse: un nodo marcado caido se omite al
-- instante en lugar de esperar.
-- Un latido viejo (> 30 s) no se usa: sin informacion fresca se intenta la
-- conexion normal (el detector nunca impide hablar con un nodo sano).
-- =====================================================================

CREATE TABLE estado_red (
  id_nodo       smallint    PRIMARY KEY REFERENCES nodos (id_nodo),
  disponible    boolean     NOT NULL,
  verificado_en timestamptz NOT NULL,
  cambio_en     timestamptz NOT NULL
);
COMMENT ON TABLE estado_red IS 'Vista de este nodo sobre la disponibilidad de los demas (publicada por el detector de fallos).';

CREATE TABLE historial_red (
  id_evento   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  id_nodo     smallint    NOT NULL REFERENCES nodos (id_nodo),
  disponible  boolean     NOT NULL,
  detectado_en timestamptz NOT NULL DEFAULT clock_timestamp()
);
COMMENT ON TABLE historial_red IS 'Transiciones de disponibilidad detectadas (caidas y recuperaciones).';

-- Antiguedad maxima de un latido para considerarlo valido
CREATE FUNCTION latido_vigente() RETURNS interval
LANGUAGE sql IMMUTABLE AS $$ SELECT interval '30 seconds' $$;

-- true salvo que el detector haya marcado el nodo como caido con un latido reciente
CREATE FUNCTION nodo_disponible(p_nodo int) RETURNS boolean
LANGUAGE sql STABLE AS $$
  SELECT p_nodo = nodo_actual() OR coalesce(
    (SELECT e.disponible OR e.verificado_en < clock_timestamp() - latido_vigente()
       FROM estado_red e WHERE e.id_nodo = p_nodo),
    true)
$$;
COMMENT ON FUNCTION nodo_disponible IS 'Consulta local (sin red): falso solo si el detector vio el nodo caido hace menos de 30 s.';

-- Nodos marcados caidos (para mensajes y para la API)
CREATE FUNCTION nodos_caidos() RETURNS smallint[]
LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(n.id_nodo ORDER BY n.id_nodo), '{}')
    FROM nodos n WHERE NOT nodo_disponible(n.id_nodo)
$$;

-- La invoca el detector en cada nodo vivo con la lista de nodos que respondieron
CREATE PROCEDURE registrar_latido(p_vivos int[])
LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO historial_red (id_nodo, disponible)
  SELECT n.id_nodo, n.id_nodo = ANY (p_vivos)
    FROM nodos n
    LEFT JOIN estado_red e USING (id_nodo)
   WHERE e.id_nodo IS NULL OR e.disponible <> (n.id_nodo = ANY (p_vivos));

  INSERT INTO estado_red (id_nodo, disponible, verificado_en, cambio_en)
  SELECT n.id_nodo, n.id_nodo = ANY (p_vivos), clock_timestamp(), clock_timestamp()
    FROM nodos n
  ON CONFLICT (id_nodo) DO UPDATE
     SET disponible    = EXCLUDED.disponible,
         verificado_en = EXCLUDED.verificado_en,
         cambio_en     = CASE WHEN estado_red.disponible = EXCLUDED.disponible
                              THEN estado_red.cambio_en ELSE EXCLUDED.cambio_en END;
END $$;
COMMENT ON PROCEDURE registrar_latido IS 'Publica el vector de disponibilidad medido por el detector de fallos.';

-- Resumen para el panel de salud
CREATE FUNCTION estado_red_json() RETURNS jsonb
LANGUAGE sql STABLE AS $$
  SELECT coalesce(jsonb_agg(jsonb_build_object(
           'id_nodo', e.id_nodo,
           'disponible', e.disponible,
           'latido_vigente', e.verificado_en >= clock_timestamp() - latido_vigente(),
           'seg_desde_latido', round(extract(epoch FROM clock_timestamp() - e.verificado_en)::numeric, 1),
           'estado_desde', e.cambio_en) ORDER BY e.id_nodo), '[]'::jsonb)
    FROM estado_red e
$$;
