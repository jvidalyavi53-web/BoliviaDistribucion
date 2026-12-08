"use client";

// Tarjetas de estado de los 6 nodos (respuesta de /api/salud).
import { entero } from "@/lib/dominio";
import { Insignia } from "./Basicos";

export interface EstadoNodo {
  nodo: number;
  sede: string;
  departamentos: string[];
  disponible: boolean;
  latencia_ms?: number;
  conteos?: { ventas: number; inventario: number; clientes: number; productos: number; traspasos: number };
  preparadas?: number;
  traspasos_pendientes?: number;
  ventas_credito_pendientes?: number;
  huella_catalogo?: string;
}

export interface Salud {
  nodos: EstadoNodo[];
  disponibles: number;
  catalogo_convergente: boolean;
  detector_fallos: {
    caidos: number[];
    vista: { id_nodo: number; disponible: boolean; latido_vigente: boolean; seg_desde_latido: number; estado_desde: string }[];
    transiciones_recientes: { id_nodo: number; disponible: boolean; detectado_en: string }[];
  };
}

export function TarjetasNodos({ nodos, compacto }: { nodos: EstadoNodo[]; compacto?: boolean }) {
  return (
    <div className={`rejilla ${compacto ? "rejilla-nodos" : ""}`}>
      {nodos.map((n) => (
        <section key={n.nodo} className={`tarjeta nodo ${n.disponible ? "" : "caido"}`}
                 aria-label={`Nodo ${n.nodo} ${n.sede}`}>
          <div className="separado">
            <h3>N{n.nodo} - {n.sede}</h3>
            <Insignia estado={n.disponible ? "DISPONIBLE" : "NO DISPONIBLE"} />
          </div>
          <div className="suave">Departamentos: {n.departamentos.join(", ")}</div>
          {n.disponible && !compacto && (
            <dl>
              <dt>Ventas locales</dt><dd>{entero(n.conteos?.ventas)}</dd>
              <dt>Clientes (FC1)</dt><dd>{entero(n.conteos?.clientes)}</dd>
              <dt>Inventario</dt><dd>{entero(n.conteos?.inventario)}</dd>
              <dt>Preparadas 2PC</dt><dd>{entero(n.preparadas)}</dd>
              <dt>Traspasos pendientes</dt><dd>{entero(n.traspasos_pendientes)}</dd>
              <dt>Crédito pendiente</dt><dd>{entero(n.ventas_credito_pendientes)}</dd>
              <dt>Latencia</dt><dd>{n.latencia_ms} ms</dd>
              <dt>Huella catálogo</dt><dd className="mono">{n.huella_catalogo?.slice(0, 10)}</dd>
            </dl>
          )}
          {n.disponible && compacto && (
            <div className="suave">{entero(n.conteos?.ventas)} ventas locales - {n.latencia_ms} ms</div>
          )}
          {!n.disponible && <p className="suave espaciado-arriba-chico">No responde. Las demás sedes siguen operando.</p>}
        </section>
      ))}
    </div>
  );
}
