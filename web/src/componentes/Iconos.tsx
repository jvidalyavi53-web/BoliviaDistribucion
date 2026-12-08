// Iconos de linea (SVG en linea, sin dependencias). Heredan el color del texto.
import type { ReactNode } from "react";

function Base({ children, tam = 18 }: { children: ReactNode; tam?: number }) {
  return (
    <svg width={tam} height={tam} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {children}
    </svg>
  );
}

export const Iconos = {
  inicio: (t?: number) => <Base tam={t}><path d="M3 11l9-7 9 7" /><path d="M5 10v10h14V10" /><path d="M10 20v-6h4v6" /></Base>,
  ventas: (t?: number) => <Base tam={t}><path d="M3 4h2l2.4 11.2a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.5L21 8H6" /><circle cx="10" cy="20" r="1" /><circle cx="17" cy="20" r="1" /></Base>,
  inventario: (t?: number) => <Base tam={t}><path d="M21 8l-9-5-9 5 9 5 9-5z" /><path d="M3 8v8l9 5 9-5V8" /><path d="M12 13v8" /></Base>,
  catalogo: (t?: number) => <Base tam={t}><path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" /></Base>,
  traspasos: (t?: number) => <Base tam={t}><path d="M7 7h13l-3-3" /><path d="M17 17H4l3 3" /></Base>,
  clientes: (t?: number) => <Base tam={t}><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0" /><path d="M16 4.5a3.5 3.5 0 0 1 0 7" /><path d="M18 14a6 6 0 0 1 3.5 6" /></Base>,
  consultas: (t?: number) => <Base tam={t}><path d="M4 20V10" /><path d="M10 20V4" /><path d="M16 20v-7" /><path d="M22 20H2" /></Base>,
  nodos: (t?: number) => <Base tam={t}><circle cx="12" cy="12" r="2.5" /><circle cx="5" cy="5" r="2" /><circle cx="19" cy="5" r="2" /><circle cx="5" cy="19" r="2" /><circle cx="19" cy="19" r="2" /><path d="M6.5 6.5l3.7 3.7M17.5 6.5l-3.7 3.7M6.5 17.5l3.7-3.7M17.5 17.5l-3.7-3.7" /></Base>,
  salir: (t?: number) => <Base tam={t}><path d="M15 4h4v16h-4" /><path d="M10 8l-4 4 4 4" /><path d="M6 12h10" /></Base>,
  menu: (t?: number) => <Base tam={t}><path d="M4 7h16M4 12h16M4 17h16" /></Base>,
  candado: (t?: number) => <Base tam={t}><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></Base>,
};

/** Marca del sistema: seis nodos unidos al nodo central (La Paz). */
export function LogoNodos({ tam = 36 }: { tam?: number }) {
  return (
    <svg width={tam} height={tam} viewBox="0 0 40 40" aria-hidden="true" focusable="false" className="marca-logo">
      <rect width="40" height="40" rx="10" fill="rgba(255,255,255,0.08)" />
      <g stroke="#93a7b8" strokeWidth="1.6">
        <path d="M20 20L11 11M20 20L30 10M20 20L32 22M20 20L27 31M20 20L10 28" />
      </g>
      <circle cx="20" cy="20" r="4.2" fill="#f9e300" />
      <circle cx="11" cy="11" r="2.6" fill="#e6edf3" />
      <circle cx="30" cy="10" r="2.6" fill="#e6edf3" />
      <circle cx="32" cy="22" r="2.6" fill="#e6edf3" />
      <circle cx="27" cy="31" r="2.6" fill="#e6edf3" />
      <circle cx="10" cy="28" r="2.6" fill="#e6edf3" />
    </svg>
  );
}
