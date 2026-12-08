-- =====================================================================
-- 20 - Replicacion total de PRODUCTOS_CATALOGO
-- Maestro: Nodo 1 (publicacion). Replicas: Nodos 2..6 (suscripcion).
-- Replicacion LOGICA y ASINCRONA (consistencia eventual): el Nodo 1
-- confirma sin esperar a las replicas; cada replica aplica los cambios
-- en orden. Si una replica cae, el slot en N1 retiene el WAL y la
-- replica se pone al dia sola al volver (sincronizacion diferida de Beni).
-- Las suscripciones se crean en docker/scripts/configurar_cluster.sh,
-- porque necesitan que el Nodo 1 este en linea.
-- =====================================================================
\if :es_nodo1
CREATE PUBLICATION pub_catalogo FOR TABLE productos_catalogo;
GRANT SELECT ON productos_catalogo TO repl_user;
\endif
