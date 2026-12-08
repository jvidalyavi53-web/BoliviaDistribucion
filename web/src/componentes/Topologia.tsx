"use client";

// Mapa esquematico de los 6 nodos: La Paz al centro de la red (catalogo maestro, credito y
// consultas nacionales) y cada sede en su posicion aproximada dentro de Bolivia.
import { entero } from "@/lib/dominio";
import type { EstadoNodo } from "./Nodos";

const POSICION: Record<number, { x: number; y: number; ancla: "start" | "end" }> = {
  6: { x: 470, y: 50, ancla: "start" },   // Beni y Pando (norte)
  1: { x: 300, y: 128, ancla: "end" },    // La Paz (occidente)
  3: { x: 430, y: 196, ancla: "start" },  // Cochabamba (centro)
  2: { x: 690, y: 196, ancla: "start" },  // Santa Cruz (oriente)
  5: { x: 320, y: 238, ancla: "end" },    // Oruro y Potosi (occidente sur)
  4: { x: 500, y: 276, ancla: "start" },  // Tarija y Chuquisaca (sur)
};

export default function Topologia({ nodos }: { nodos: EstadoNodo[] }) {
  const porNodo = new Map(nodos.map((n) => [n.nodo, n]));
  const centro = POSICION[1];
  const laPazArriba = porNodo.get(1)?.disponible ?? false;

  return (
    <svg className="topologia" viewBox="0 0 900 316" role="img"
         aria-label={`Red de 6 nodos: ${nodos.filter((n) => n.disponible).length} disponibles`}>
      {nodos.filter((n) => n.nodo !== 1).map((n) => {
        const p = POSICION[n.nodo];
        const caido = !n.disponible || !laPazArriba;
        return <line key={`l${n.nodo}`} x1={centro.x} y1={centro.y} x2={p.x} y2={p.y} className={`enlace-wan ${caido ? "caido" : ""}`} />;
      })}
      {nodos.map((n) => {
        const p = POSICION[n.nodo];
        const estado = n.disponible ? "ok" : "caido";
        const dx = p.ancla === "start" ? 22 : -22;
        return (
          <g key={n.nodo}>
            <title>{`Nodo ${n.nodo} ${n.sede}: ${n.disponible ? "disponible" : "no disponible"}`}</title>
            <circle cx={p.x} cy={p.y} r={n.nodo === 1 ? 22 : 17} className={`halo ${estado}`} />
            <circle cx={p.x} cy={p.y} r={n.nodo === 1 ? 11 : 8.5} className={`punto ${estado}`} />
            <text x={p.x + dx} y={p.y - 3} textAnchor={p.ancla} className="nombre">N{n.nodo} · {n.sede}</text>
            <text x={p.x + dx} y={p.y + 14} textAnchor={p.ancla} className="detalle">
              {n.departamentos.join(" + ")} · {n.disponible ? `${entero(n.conteos?.ventas)} ventas · ${n.latencia_ms} ms` : "sin respuesta"}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
