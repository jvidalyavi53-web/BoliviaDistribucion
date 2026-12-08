"use client";

import Link from "next/link";
import { Aviso, Cargando } from "@/componentes/Basicos";
import { Iconos } from "@/componentes/Iconos";
import { TarjetasNodos, type Salud } from "@/componentes/Nodos";
import Protegido from "@/componentes/Protegido";
import Topologia from "@/componentes/Topologia";
import { ROLES, ROLES_NACIONALES, departamento, entero } from "@/lib/dominio";
import { useSesion } from "@/lib/sesion";
import { useDatos } from "@/lib/useDatos";

interface Acceso { ruta: string; icono: keyof typeof Iconos; titulo: string; texto: string }

/** Accesos directos: cada rol ve solo lo que puede hacer (la API aplica las mismas reglas). */
function accesosDe(rol: string): Acceso[] {
  const vende = ["admin", "jefe_sucursal", "vendedor"].includes(rol);
  const traspasa = ["admin", "gerente_nacional", "jefe_sucursal"].includes(rol);
  const precios = ["admin", "gerente_nacional"].includes(rol);
  const nacional = ROLES_NACIONALES.includes(rol);
  const lista: (Acceso | false)[] = [
    vende
      ? { ruta: "/ventas", icono: "ventas", titulo: "Registrar venta", texto: "Al contado o a crédito (validación con La Paz)" }
      : { ruta: "/ventas", icono: "ventas", titulo: "Consultar ventas", texto: "Ventas recientes por departamento" },
    { ruta: "/inventario", icono: "inventario", titulo: "Inventario", texto: "Stock de los almacenes en su nodo" },
    traspasa
      ? { ruta: "/traspasos", icono: "traspasos", titulo: "Nuevo traspaso", texto: "Entre departamentos con 2PC" }
      : { ruta: "/traspasos", icono: "traspasos", titulo: "Ver traspasos", texto: "Bitácora del protocolo 2PC" },
    { ruta: "/clientes", icono: "clientes", titulo: "Clientes", texto: nacional ? "Datos generales y ficha financiera" : "Datos generales de su departamento" },
    { ruta: "/catalogo", icono: "catalogo", titulo: precios ? "Actualizar precios" : "Catálogo", texto: "Réplica local de los 200 productos" },
    nacional && { ruta: "/consultas", icono: "consultas", titulo: "Consultas nacionales", texto: "Los 6 nodos como una sola base" },
  ];
  return lista.filter((a): a is Acceso => Boolean(a));
}

function Inicio() {
  const { usuario } = useSesion();
  const { datos, error } = useDatos<Salud>("/api/salud", 5000);
  if (!usuario) return null;
  const depto = departamento(usuario.departamento);
  const ventas = datos?.nodos.reduce((s, n) => s + (n.disponible ? n.conteos?.ventas ?? 0 : 0), 0) ?? 0;
  const preparadas = datos?.nodos.reduce((s, n) => s + (n.preparadas ?? 0), 0) ?? 0;

  return (
    <>
      <div className="bienvenida">
        <div>
          <h1>Hola, {usuario.nombre}</h1>
          <p className="suave">
            {ROLES[usuario.rol]}{depto
              ? ` de ${depto.nombre}: sus operaciones se guardan en el Nodo ${depto.nodo} (${depto.capital}) y siguen funcionando aunque otra sede se desconecte.`
              : " · alcance nacional sobre los 6 nodos."}
          </p>
        </div>
        <span className="chip-sede">{Iconos.nodos(16)} {depto ? `Nodo ${depto.nodo} · ${depto.nombre}` : "Nacional · 6 nodos"}</span>
      </div>

      <div className="accesos">
        {accesosDe(usuario.rol).map((a) => (
          <Link key={a.titulo} href={a.ruta} className="acceso-rapido">
            <span className="icono-caja">{Iconos[a.icono](20)}</span>
            <span><strong>{a.titulo}</strong><span>{a.texto}</span></span>
          </Link>
        ))}
      </div>

      {error && <Aviso tipo="error">{error}</Aviso>}
      {!datos && !error && <Cargando />}
      {datos && (
        <>
          <div className="rejilla espaciado-arriba-chico">
            <section className="tarjeta">
              <div className="suave">Nodos disponibles</div>
              <div className="cifra">{datos.disponibles} de 6</div>
            </section>
            <section className="tarjeta">
              <div className="suave">Ventas en los nodos disponibles</div>
              <div className="cifra">{entero(ventas)}</div>
            </section>
            <section className="tarjeta">
              <div className="suave">Catálogo replicado</div>
              <div className="cifra">{datos.catalogo_convergente ? "Sincronizado" : "Sincronizando"}</div>
            </section>
            <section className="tarjeta">
              <div className="suave">Transacciones 2PC en duda</div>
              <div className="cifra">{entero(preparadas)}</div>
            </section>
          </div>

          <section className="tarjeta espaciado-arriba">
            <div className="separado">
              <div>
                <h2>Red de nodos</h2>
                <p className="suave">
                  La Paz mantiene el catálogo maestro y los datos de crédito; cada sede guarda sus propias ventas,
                  clientes e inventario y sigue operando si otra se desconecta.
                </p>
              </div>
              <Link className="btn-sec btn-chico" href="/nodos">
                {usuario.rol === "admin" ? "Ver detalle y simular fallos" : "Ver detalle de los nodos"}
              </Link>
            </div>
            <Topologia nodos={datos.nodos} />
            <TarjetasNodos nodos={datos.nodos} compacto />
          </section>
        </>
      )}
    </>
  );
}

export default function Pagina() {
  return (
    <Protegido>
      <Inicio />
    </Protegido>
  );
}
