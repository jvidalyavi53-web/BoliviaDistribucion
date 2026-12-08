"use client";

// Estructura comun de todas las paginas: barra lateral con la navegacion del rol, contenido y pie.
// Sin sesion (pantalla de acceso) la pagina ocupa todo el ancho.
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { ROLES, ROLES_NACIONALES, departamento } from "@/lib/dominio";
import { useSesion } from "@/lib/sesion";
import { Iconos, LogoNodos } from "./Iconos";

interface Enlace { ruta: string; texto: string; icono: keyof typeof Iconos; roles?: string[] }

const GRUPOS: { titulo: string; enlaces: Enlace[] }[] = [
  {
    titulo: "Operación de la sede",
    enlaces: [
      { ruta: "/", texto: "Inicio", icono: "inicio" },
      { ruta: "/ventas", texto: "Ventas", icono: "ventas" },
      { ruta: "/inventario", texto: "Inventario", icono: "inventario" },
      { ruta: "/traspasos", texto: "Traspasos 2PC", icono: "traspasos" },
      { ruta: "/clientes", texto: "Clientes", icono: "clientes" },
    ],
  },
  {
    titulo: "Datos nacionales",
    enlaces: [
      { ruta: "/catalogo", texto: "Catálogo", icono: "catalogo" },
      { ruta: "/consultas", texto: "Consultas nacionales", icono: "consultas", roles: ROLES_NACIONALES },
    ],
  },
  { titulo: "Sistema", enlaces: [{ ruta: "/nodos", texto: "Nodos y fallos", icono: "nodos" }] },
];

function iniciales(nombre: string): string {
  const partes = nombre.split(/\s+/).filter((p) => p.length > 2);
  return (partes[0]?.[0] ?? "") + (partes[1]?.[0] ?? "");
}

function Marca() {
  return (
    <Link href="/" className="marca">
      <LogoNodos />
      <span>
        <span className="marca-nombre">BoliviaDistribución</span>
        <span className="marca-sub">SGBDD · 6 nodos PostgreSQL</span>
      </span>
    </Link>
  );
}

export default function Marco({ children }: { children: ReactNode }) {
  const ruta = usePathname();
  const { usuario, salir } = useSesion();
  const [abierto, setAbierto] = useState(false);

  if (!usuario) {
    return <div className="app sin-sesion">{children}</div>;
  }

  const depto = departamento(usuario.departamento);
  const grupos = GRUPOS.map((g) => ({
    ...g, enlaces: g.enlaces.filter((e) => !e.roles || e.roles.includes(usuario.rol)),
  })).filter((g) => g.enlaces.length > 0);

  return (
    <div className="app">
      <aside className={`lateral ${abierto ? "abierto" : ""}`}>
        <div className="franja-bandera" aria-hidden="true"><span /><span /><span /></div>
        <div className="barra-movil">
          <Marca />
          <button type="button" className="boton-menu" aria-expanded={abierto} aria-controls="navegacion-principal"
                  onClick={() => setAbierto((a) => !a)}>
            {Iconos.menu(16)} Menú
          </button>
        </div>
        <Marca />
        <nav id="navegacion-principal" className="navegacion" aria-label="Secciones">
          {grupos.map((g) => (
            <div key={g.titulo} className="grupo-nav">
              <p className="grupo-nav-titulo">{g.titulo}</p>
              {g.enlaces.map((e) => (
                <Link key={e.ruta} href={e.ruta} aria-current={ruta === e.ruta ? "page" : undefined}
                      onClick={() => setAbierto(false)}>
                  {Iconos[e.icono]()}
                  {e.texto}
                </Link>
              ))}
            </div>
          ))}
        </nav>
        <div className="usuario-caja">
          <span className="avatar" aria-hidden="true">{iniciales(usuario.nombre).toUpperCase()}</span>
          <div className="usuario-datos">
            <strong title={usuario.nombre}>{usuario.nombre}</strong>
            <span>{ROLES[usuario.rol] ?? usuario.rol} · {depto ? `${depto.nombre} (Nodo ${depto.nodo})` : "Nacional"}</span>
          </div>
          <button type="button" className="btn-sec btn-chico" onClick={salir}>
            {Iconos.salir(16)} Cerrar sesión
          </button>
        </div>
      </aside>
      <div className="principal">
        <main className="contenido">{children}</main>
        <footer className="pie">
          Hecho en Bolivia · UAGRM FICCT · INF212 Bases de Datos II. Empresa ficticia con fines académicos.
        </footer>
      </div>
    </div>
  );
}
