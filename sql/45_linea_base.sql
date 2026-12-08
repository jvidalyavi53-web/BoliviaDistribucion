-- =====================================================================
-- 45 - Solo linea base centralizada (nodo 0, prueba de estres)
-- El nodo 0 guarda los 9 departamentos en tablas locales; para comparar
-- el reporte consolidado se define la MISMA vista que en el sistema
-- distribuido (40_global.sql), pero sobre la tabla local de ventas.
-- =====================================================================
CREATE VIEW reporte_ventas_departamento AS
SELECT d.id_nodo, v.departamento_id, d.nombre AS departamento,
       count(*) AS cantidad_ventas, sum(v.total_bs) AS total_bs,
       round(avg(v.total_bs), 2) AS ticket_promedio_bs,
       min(v.fecha_hora) AS primera_venta, max(v.fecha_hora) AS ultima_venta
FROM ventas v
JOIN departamentos d USING (departamento_id)
GROUP BY d.id_nodo, v.departamento_id, d.nombre, d.numero
ORDER BY d.numero;
