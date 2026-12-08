-- =====================================================================
-- 11 - Objetos exclusivos del Nodo 1 (La Paz)
-- FC2: datos financieros y de riesgo de TODOS los clientes, centralizados
-- por auditoria y regulacion de credito. Ningun otro nodo los almacena.
-- =====================================================================
CREATE TABLE clientes_financiero (
  id_cliente          bigint        PRIMARY KEY,          -- sin FK: FC1 vive en el nodo del departamento
  limite_credito      numeric(14,2) NOT NULL DEFAULT 0 CHECK (limite_credito >= 0),
  saldo_pendiente     numeric(14,2) NOT NULL DEFAULT 0 CHECK (saldo_pendiente >= 0),
  calificacion_riesgo char(1)       NOT NULL CHECK (calificacion_riesgo IN ('A', 'B', 'C', 'D')),
  estado_credito      text          NOT NULL CHECK (estado_credito IN ('ACTIVO', 'SUSPENDIDO', 'BLOQUEADO')),
  CONSTRAINT ck_saldo_limite CHECK (saldo_pendiente <= limite_credito)
);
COMMENT ON TABLE clientes_financiero IS 'FC2 = PROJ(id_cliente, limite_credito, saldo_pendiente, calificacion_riesgo, estado_credito)(CLIENTES). Solo Nodo 1.';

-- Historial financiero (movimientos de credito): tambien exclusivo de N1
CREATE TABLE movimientos_credito (
  id_movimiento   bigserial     PRIMARY KEY,
  id_cliente      bigint        NOT NULL REFERENCES clientes_financiero,
  fecha_hora      timestamptz   NOT NULL DEFAULT clock_timestamp(),
  tipo            text          NOT NULL CHECK (tipo IN ('CARGO', 'ABONO')),
  monto_bs        numeric(14,2) NOT NULL CHECK (monto_bs > 0),
  id_venta        bigint,
  departamento_id char(2),
  referencia      text
);
CREATE INDEX ix_mov_credito_cliente ON movimientos_credito (id_cliente);
CREATE UNIQUE INDEX ux_mov_credito_venta ON movimientos_credito (id_venta) WHERE tipo = 'CARGO';

-- Auditoria central: copia asincrona de operaciones sensibles de todos los nodos
CREATE TABLE auditoria_central (
  id_auditoria  bigserial   PRIMARY KEY,
  recibido_en   timestamptz NOT NULL DEFAULT clock_timestamp(),
  nodo_origen   smallint    NOT NULL,
  tipo_evento   text        NOT NULL,
  referencia    text        NOT NULL,
  detalle       jsonb       NOT NULL,
  UNIQUE (nodo_origen, tipo_evento, referencia)
);
COMMENT ON TABLE auditoria_central IS 'Recibe de cada nodo (cuando hay conexion) los traspasos y validaciones de credito finalizados.';

-- Consultas a datos financieros: quedan registradas (requisito de auditoria)
CREATE TABLE bitacora_acceso_financiero (
  id            bigserial   PRIMARY KEY,
  momento       timestamptz NOT NULL DEFAULT clock_timestamp(),
  usuario_bd    text        NOT NULL DEFAULT current_user,
  usuario_app   text,
  consulta      text        NOT NULL
);
