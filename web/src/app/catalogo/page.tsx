"use client";

import { useState, type FormEvent } from "react";
import { Aviso, Cargando, EncabezadoPagina, Paginacion } from "@/componentes/Basicos";
import Protegido from "@/componentes/Protegido";
import { SEDES, bs, fechaHora } from "@/lib/dominio";
import { useSesion } from "@/lib/sesion";
import { useDatos } from "@/lib/useDatos";

const LIMITE = 25;
const ROLES_PRECIO = ["admin", "gerente_nacional"];

interface Producto {
  id_producto: number; codigo_barras: string; nombre: string; descripcion: string | null;
  precio_unitario: string; categoria: string; actualizado_en: string;
}
interface Catalogo {
  nodo_consultado: number; replica_de_respaldo: boolean; total: number; huella_catalogo: string; productos: Producto[];
}

function EditorPrecio({ producto, alGuardar, alCancelar }: { producto: Producto; alGuardar: () => void; alCancelar: () => void }) {
  const { api } = useSesion();
  const [precio, setPrecio] = useState(producto.precio_unitario);
  const [error, setError] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);

  async function guardar(e: FormEvent) {
    e.preventDefault();
    setGuardando(true);
    setError(null);
    try {
      await api(`/api/catalogo/${producto.id_producto}/precio`, { metodo: "PUT", cuerpo: { precio_unitario: precio } });
      alGuardar();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo cambiar el precio");
      setGuardando(false);
    }
  }

  return (
    <form onSubmit={guardar} className="fila">
      <div className="campo">
        <label htmlFor={`precio-${producto.id_producto}`}>Nuevo precio (Bs)</label>
        <input id={`precio-${producto.id_producto}`} type="number" min={0} max={1000000} step="0.01" value={precio}
               onChange={(e) => setPrecio(e.target.value)} required />
      </div>
      <button type="submit" className="btn btn-chico" disabled={guardando}>{guardando ? "Guardando..." : "Guardar"}</button>
      <button type="button" className="btn-sec btn-chico" onClick={alCancelar}>Cancelar</button>
      {error && <span className="campo-error">{error}</span>}
    </form>
  );
}

function PaginaCatalogo() {
  const { usuario } = useSesion();
  const [texto, setTexto] = useState("");
  const [buscar, setBuscar] = useState("");
  const [categoria, setCategoria] = useState("");
  const [desde, setDesde] = useState(0);
  const [editando, setEditando] = useState<number | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const parametros = new URLSearchParams({ limite: String(LIMITE), desde: String(desde) });
  if (buscar) parametros.set("buscar", buscar);
  if (categoria) parametros.set("categoria", categoria);
  const { datos, error, recargar } = useDatos<Catalogo>(`/api/catalogo?${parametros}`);
  const categorias = useDatos<string[]>("/api/catalogo/categorias");
  const puedeEditar = usuario ? ROLES_PRECIO.includes(usuario.rol) : false;

  function filtrar(e: FormEvent) {
    e.preventDefault();
    setBuscar(texto.trim());
    setDesde(0);
  }

  return (
    <>
      <EncabezadoPagina titulo="Catálogo de productos">
        Réplica total: los 6 nodos tienen el catálogo completo. Se lee de la réplica de su sede y, si no responde, de otra.
        Los precios solo se cambian en el maestro (La Paz) y la replicación lógica los lleva a las demás sedes.
      </EncabezadoPagina>
      {mensaje && <Aviso tipo="exito">{mensaje}</Aviso>}
      <section className="tarjeta">
        <form onSubmit={filtrar} className="fila">
          <div className="campo campo-ancho">
            <label htmlFor="buscar-catalogo">Buscar</label>
            <input id="buscar-catalogo" value={texto} maxLength={60} onChange={(e) => setTexto(e.target.value)} placeholder="Nombre o código de barras" />
          </div>
          <div className="campo">
            <label htmlFor="categoria">Categoría</label>
            <select id="categoria" value={categoria} onChange={(e) => { setCategoria(e.target.value); setDesde(0); }}>
              <option value="">Todas</option>
              {categorias.datos?.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <button type="submit" className="btn-sec">Buscar</button>
        </form>
        {error && <Aviso tipo="error">{error}</Aviso>}
        {!datos && !error && <Cargando />}
        {datos && (
          <>
            {datos.replica_de_respaldo && (
              <Aviso tipo="advertencia">
                La réplica de su sede no responde: el catálogo se leyó del Nodo {datos.nodo_consultado} ({SEDES[datos.nodo_consultado]}).
              </Aviso>
            )}
            <p className="suave espaciado-arriba-chico">
              Leído de la réplica del Nodo {datos.nodo_consultado} ({SEDES[datos.nodo_consultado]}). Huella del catálogo:{" "}
              <span className="mono">{datos.huella_catalogo.slice(0, 16)}</span>
            </p>
            <div className="tabla-contenedor">
              <table className="tabla">
                <thead>
                  <tr><th className="num">Id</th><th>Producto</th><th>Categoría</th><th className="num">Precio</th><th>Actualizado</th>{puedeEditar && <th>Precio en el maestro</th>}</tr>
                </thead>
                <tbody>
                  {datos.productos.map((p) => (
                    <tr key={p.id_producto}>
                      <td className="num">{p.id_producto}</td>
                      <td>{p.nombre}<div className="suave mono">{p.codigo_barras}</div></td>
                      <td>{p.categoria}</td>
                      <td className="num">{bs(p.precio_unitario)}</td>
                      <td>{fechaHora(p.actualizado_en)}</td>
                      {puedeEditar && (
                        <td>
                          {editando === p.id_producto ? (
                            <EditorPrecio producto={p} alCancelar={() => setEditando(null)}
                                          alGuardar={() => {
                                            setEditando(null);
                                            setMensaje(`Precio de ${p.nombre} cambiado en La Paz; las 6 réplicas lo reciben por replicación lógica.`);
                                            recargar();
                                          }} />
                          ) : (
                            <button type="button" className="btn-sec btn-chico" onClick={() => { setEditando(p.id_producto); setMensaje(null); }}
                                    aria-label={`Cambiar precio de ${p.nombre}`}>
                              Cambiar precio
                            </button>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Paginacion desde={desde} limite={LIMITE} total={datos.total} onCambio={setDesde} />
          </>
        )}
      </section>
    </>
  );
}

export default function Pagina() {
  return (
    <Protegido>
      <PaginaCatalogo />
    </Protegido>
  );
}
