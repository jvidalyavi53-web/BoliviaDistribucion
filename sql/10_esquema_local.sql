-- =====================================================================
-- 10 - Esquema local (igual en los 6 nodos)
-- Cada tabla de negocio es el FRAGMENTO de este nodo. Los predicados de
-- fragmentacion se agregan como CHECK construidos a partir de
-- deptos_locales(), de modo que el mismo script sirve en todos los nodos.
--
--   FVk  = sigma departamento_id IN deptos(k) (VENTAS)            horizontal primaria
--   FDk  = DETALLE_VENTA semijoin FVk                              horizontal derivada
--   FAk  = sigma departamento_id IN deptos(k) (ALMACENES)          horizontal primaria
--   FIk  = INVENTARIO semijoin FAk                                 horizontal derivada
--   FC1k = sigma departamento_id IN deptos(k) (PROJ datos generales (CLIENTES))
--   FC2  = PROJ financiero (CLIENTES)  -> solo Nodo 1 (11_esquema_nodo1.sql)
--   PRODUCTOS_CATALOGO -> replica total (publicacion en N1, suscripcion en N2..N6)
-- =====================================================================

-- ---------------------------------------------------------------------
-- PRODUCTOS_CATALOGO (replica total)
-- ---------------------------------------------------------------------
CREATE TABLE productos_catalogo (
  id_producto     int           PRIMARY KEY,
  codigo_barras   varchar(20)   NOT NULL UNIQUE,
  nombre          text          NOT NULL,
  descripcion     text,
  precio_unitario numeric(12,2) NOT NULL CHECK (precio_unitario >= 0),
  categoria       text          NOT NULL,
  actualizado_en  timestamptz   NOT NULL DEFAULT clock_timestamp()
);
COMMENT ON TABLE productos_catalogo IS 'Replica total. Maestro en Nodo 1; en N2..N6 solo la escribe la replicacion logica.';
COMMENT ON COLUMN productos_catalogo.actualizado_en IS 'Marca de tiempo del maestro (N1); permite medir el retardo de replicacion.';

-- En N1 mantiene actualizado_en; en las replicas rechaza escrituras que no
-- vengan del proceso de replicacion (el trigger no se dispara en modo replica).
CREATE FUNCTION trg_catalogo_control() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF nodo_actual() IN (0, 1) THEN
    IF TG_OP <> 'DELETE' THEN
      NEW.actualizado_en := clock_timestamp();
      RETURN NEW;
    END IF;
    RETURN OLD;
  END IF;
  RAISE EXCEPTION 'El catalogo es una replica de solo lectura en el nodo %; las modificaciones se hacen en el Nodo 1 (La Paz)', nodo_actual()
    USING ERRCODE = 'read_only_sql_transaction';
END $$;

CREATE TRIGGER tg_catalogo_control
  BEFORE INSERT OR UPDATE OR DELETE ON productos_catalogo
  FOR EACH ROW EXECUTE FUNCTION trg_catalogo_control();

-- ---------------------------------------------------------------------
-- CLIENTES_DATOS_GENERALES (fragmento vertical FC1, horizontal por depto)
-- ---------------------------------------------------------------------
CREATE TABLE clientes_datos_generales (
  id_cliente      bigint      PRIMARY KEY,
  nit_ci          varchar(20) NOT NULL UNIQUE,
  razon_social    text        NOT NULL,
  telefono        varchar(20),
  direccion       text,
  departamento_id char(2)     NOT NULL REFERENCES departamentos,
  CONSTRAINT ck_rango_id_cliente CHECK (id_cliente / 100000 = numero_departamento(departamento_id))
);
COMMENT ON TABLE clientes_datos_generales IS 'FC1: identificacion y contacto. Convencion id_cliente = numero_depto * 100000 + correlativo.';

-- ---------------------------------------------------------------------
-- ALMACENES (horizontal por depto) e INVENTARIO (derivada)
-- ---------------------------------------------------------------------
CREATE TABLE almacenes (
  id_almacen      int     PRIMARY KEY,
  nombre_almacen  text    NOT NULL,
  departamento_id char(2) NOT NULL REFERENCES departamentos,
  direccion       text,
  CONSTRAINT ck_rango_id_almacen CHECK (id_almacen / 10 = numero_departamento(departamento_id) AND id_almacen % 10 IN (1, 2))
);

CREATE TABLE inventario (
  id_almacen   int NOT NULL REFERENCES almacenes,
  id_producto  int NOT NULL REFERENCES productos_catalogo,
  stock_actual int NOT NULL CONSTRAINT ck_stock_no_negativo CHECK (stock_actual >= 0),
  stock_minimo int NOT NULL DEFAULT 0 CHECK (stock_minimo >= 0),
  PRIMARY KEY (id_almacen, id_producto)
);
COMMENT ON TABLE inventario IS 'FIk: fragmentacion derivada de ALMACENES (cada nodo gestiona solo el stock fisico de sus almacenes).';

-- ---------------------------------------------------------------------
-- VENTAS (horizontal primaria) y DETALLE_VENTA (derivada)
-- ---------------------------------------------------------------------
CREATE TABLE ventas (
  id_venta        bigint        PRIMARY KEY,
  fecha_hora      timestamp     NOT NULL,
  departamento_id char(2)       NOT NULL REFERENCES departamentos,
  id_cliente      bigint        NOT NULL REFERENCES clientes_datos_generales,
  id_empleado     int           NOT NULL,
  total_bs        numeric(14,2) NOT NULL CHECK (total_bs >= 0),
  tipo_pago       varchar(10)   NOT NULL DEFAULT 'CONTADO' CHECK (tipo_pago IN ('CONTADO', 'CREDITO')),
  estado          varchar(30)   NOT NULL DEFAULT 'REGISTRADA'
                  CHECK (estado IN ('REGISTRADA', 'PENDIENTE_VALIDACION_CREDITO', 'RECHAZADA_CREDITO')),
  CONSTRAINT ck_rango_id_venta CHECK (id_venta / 1000000 = numero_departamento(departamento_id))
);
COMMENT ON TABLE ventas IS 'FVk. Convencion id_venta = numero_depto * 1000000 + correlativo: garantiza unicidad global sin coordinacion.';
COMMENT ON COLUMN ventas.id_empleado IS 'Entero sin FK: el enunciado no define la entidad EMPLEADOS.';
COMMENT ON COLUMN ventas.estado IS 'Venta a credito con Nodo 1 caido queda PENDIENTE_VALIDACION_CREDITO (autonomia local).';
CREATE INDEX ix_ventas_fecha ON ventas (fecha_hora);
CREATE INDEX ix_ventas_cliente ON ventas (id_cliente);

CREATE TABLE detalle_venta (
  id_detalle      bigint        PRIMARY KEY,
  id_venta        bigint        NOT NULL REFERENCES ventas ON DELETE CASCADE,
  id_producto     int           NOT NULL REFERENCES productos_catalogo,
  cantidad        int           NOT NULL CHECK (cantidad > 0),
  precio_aplicado numeric(12,2) NOT NULL CHECK (precio_aplicado >= 0),
  subtotal        numeric(14,2) NOT NULL,
  CONSTRAINT ck_subtotal CHECK (subtotal = cantidad * precio_aplicado),
  CONSTRAINT ck_rango_id_detalle CHECK (id_detalle / 10 = id_venta AND id_detalle % 10 BETWEEN 1 AND 9)
);
COMMENT ON TABLE detalle_venta IS 'FDk: derivada de VENTAS por la FK id_venta (local). id_detalle = id_venta * 10 + linea.';
CREATE INDEX ix_detalle_venta ON detalle_venta (id_venta);
CREATE INDEX ix_detalle_producto ON detalle_venta (id_producto);

-- ---------------------------------------------------------------------
-- Predicados de fragmentacion (CHECK) segun el nodo
-- ---------------------------------------------------------------------
DO $$
DECLARE
  v_lista text;
BEGIN
  SELECT string_agg(quote_literal(d), ', ') INTO v_lista FROM unnest(deptos_locales()) AS d;
  EXECUTE format('ALTER TABLE ventas ADD CONSTRAINT ck_fragmento_ventas CHECK (departamento_id IN (%s))', v_lista);
  EXECUTE format('ALTER TABLE clientes_datos_generales ADD CONSTRAINT ck_fragmento_clientes CHECK (departamento_id IN (%s))', v_lista);
  EXECUTE format('ALTER TABLE almacenes ADD CONSTRAINT ck_fragmento_almacenes CHECK (departamento_id IN (%s))', v_lista);
  RAISE NOTICE 'Predicado de fragmentacion del nodo %: departamento_id IN (%)', nodo_actual(), v_lista;
END $$;

-- ---------------------------------------------------------------------
-- Secuencias de identificadores por departamento (solo los locales)
-- ---------------------------------------------------------------------
DO $$
DECLARE
  d char(2);
  n int;
BEGIN
  FOREACH d IN ARRAY deptos_locales() LOOP
    n := numero_departamento(d);
    EXECUTE format('CREATE SEQUENCE seq_venta_%s AS bigint START %s MINVALUE %s MAXVALUE %s',
                   lower(d), n * 1000000 + 1, n * 1000000 + 1, n * 1000000 + 999999);
    EXECUTE format('CREATE SEQUENCE seq_cliente_%s AS bigint START %s MINVALUE %s MAXVALUE %s',
                   lower(d), n * 100000 + 1, n * 100000 + 1, n * 100000 + 99999);
  END LOOP;
END $$;

-- ---------------------------------------------------------------------
-- Bitacora del coordinador 2PC (cada nodo coordina los traspasos que ORIGINA)
-- La fila en estado CONFIRMADO es la decision global durable.
-- ---------------------------------------------------------------------
CREATE TABLE traspasos (
  id_traspaso        bigint      PRIMARY KEY,
  gid_base           text        NOT NULL UNIQUE,
  nodo_coordinador   smallint    NOT NULL,
  id_almacen_origen  int         NOT NULL,
  id_almacen_destino int         NOT NULL,
  nodo_origen        smallint    NOT NULL,
  nodo_destino       smallint    NOT NULL,
  id_producto        int         NOT NULL,
  cantidad           int         NOT NULL CHECK (cantidad > 0),
  estado             text        NOT NULL
                     CHECK (estado IN ('INICIADO', 'CONFIRMADO', 'CONFIRMADO_PENDIENTE', 'COMPLETADO', 'ABORTADO')),
  motivo             text,
  creado_en          timestamptz NOT NULL DEFAULT clock_timestamp(),
  decidido_en        timestamptz,
  finalizado_en      timestamptz,
  auditado           boolean     NOT NULL DEFAULT false,
  CHECK (id_almacen_origen <> id_almacen_destino)
);
CREATE SEQUENCE seq_traspaso AS bigint;
COMMENT ON TABLE traspasos IS 'Bitacora durable del coordinador 2PC (nodo origen). gid de participantes: gid_base || -O / -D';

CREATE TABLE traspasos_eventos (
  id_evento   bigserial   PRIMARY KEY,
  id_traspaso bigint      NOT NULL REFERENCES traspasos,
  momento     timestamptz NOT NULL DEFAULT clock_timestamp(),
  fase        text        NOT NULL,
  detalle     text
);
CREATE INDEX ix_traspasos_eventos ON traspasos_eventos (id_traspaso);

-- Validacion de ventas a credito con el Nodo 1 (2PC venta local + saldo en N1)
CREATE TABLE validaciones_credito (
  id_validacion    bigint      PRIMARY KEY,
  gid_base         text        NOT NULL UNIQUE,
  id_venta         bigint      NOT NULL REFERENCES ventas,
  id_cliente       bigint      NOT NULL,
  monto_bs         numeric(14,2) NOT NULL,
  estado           text        NOT NULL
                   CHECK (estado IN ('INICIADO', 'CONFIRMADO', 'CONFIRMADO_PENDIENTE', 'COMPLETADO', 'ABORTADO', 'RECHAZADO')),
  motivo           text,
  creado_en        timestamptz NOT NULL DEFAULT clock_timestamp(),
  decidido_en      timestamptz,
  finalizado_en    timestamptz
);
CREATE SEQUENCE seq_validacion AS bigint;
