// Piezas basicas compartidas por todas las paginas.
import type { ReactNode } from "react";
import { DEPARTAMENTOS, claseEstado, entero } from "@/lib/dominio";

export function Aviso({ tipo = "info", children }: { tipo?: "info" | "error" | "exito" | "advertencia"; children: ReactNode }) {
  return (
    <div className={`aviso ${tipo === "info" ? "" : tipo}`} role={tipo === "error" ? "alert" : "status"}>
      {children}
    </div>
  );
}

export function Insignia({ estado, texto }: { estado: string | null | undefined; texto?: string }) {
  return <span className={`insignia ${claseEstado(estado)}`}>{texto ?? estado ?? "-"}</span>;
}

export function Cargando({ texto = "Cargando..." }: { texto?: string }) {
  return <p className="cargando">{texto}</p>;
}

export function EncabezadoPagina({ titulo, children }: { titulo: string; children?: ReactNode }) {
  return (
    <div className="encabezado-pagina">
      <h1>{titulo}</h1>
      {children && <p>{children}</p>}
    </div>
  );
}

export function SelectorDepartamento({
  valor, onCambio, deshabilitado, id = "departamento",
}: { valor: string; onCambio: (v: string) => void; deshabilitado?: boolean; id?: string }) {
  return (
    <div className="campo">
      <label htmlFor={id}>Departamento</label>
      <select id={id} value={valor} onChange={(e) => onCambio(e.target.value)} disabled={deshabilitado}>
        {DEPARTAMENTOS.map((d) => (
          <option key={d.codigo} value={d.codigo}>
            {d.nombre} ({d.codigo}) - Nodo {d.nodo}
          </option>
        ))}
      </select>
    </div>
  );
}

export function Paginacion({
  desde, limite, total, onCambio,
}: { desde: number; limite: number; total: number; onCambio: (desde: number) => void }) {
  if (total <= limite) return null;
  const hasta = Math.min(desde + limite, total);
  return (
    <div className="separado espaciado-arriba-chico">
      <span className="suave">{entero(desde + 1)} a {entero(hasta)} de {entero(total)}</span>
      <div className="fila">
        <button type="button" className="btn-sec btn-chico" disabled={desde === 0}
                onClick={() => onCambio(Math.max(0, desde - limite))}>Anterior</button>
        <button type="button" className="btn-sec btn-chico" disabled={hasta >= total}
                onClick={() => onCambio(desde + limite)}>Siguiente</button>
      </div>
    </div>
  );
}
