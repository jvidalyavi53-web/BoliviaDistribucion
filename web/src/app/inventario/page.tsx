"use client";

import { useState, type FormEvent } from "react";
import { Aviso, Cargando, EncabezadoPagina, Insignia, Paginacion, SelectorDepartamento } from "@/componentes/Basicos";
import Protegido from "@/componentes/Protegido";
import { departamento, entero } from "@/lib/dominio";
import { useDatos } from "@/lib/useDatos";
import { useDepartamentoTrabajo } from "@/lib/useDepartamento";

const LIMITE = 25;

interface Almacen {
  id_almacen: number; nombre_almacen: string; departamento_id: string; direccion: string;
  productos: number; unidades: number; bajo_minimo: number;
}
interface FilaInventario {
  id_producto: number; nombre: string; categoria: string; stock_actual: number; stock_minimo: number; bajo_minimo: boolean;
}
interface Inventario { id_almacen: number; departamento: string; nodo: number; total: number; inventario: FilaInventario[] }

function TablaInventario({ almacen }: { almacen: number }) {
  const [texto, setTexto] = useState("");
  const [buscar, setBuscar] = useState("");
  const [soloBajo, setSoloBajo] = useState(false);
  const [desde, setDesde] = useState(0);
  const parametros = new URLSearchParams({ limite: String(LIMITE), desde: String(desde) });
  if (buscar) parametros.set("buscar", buscar);
  if (soloBajo) parametros.set("bajo_minimo", "true");
  const { datos, error } = useDatos<Inventario>(`/api/inventario/${almacen}?${parametros}`);

  function filtrar(e: FormEvent) {
    e.preventDefault();
    setBuscar(texto.trim());
    setDesde(0);
  }

  return (
    <>
      <form onSubmit={filtrar} className="fila">
        <div className="campo campo-ancho">
          <label htmlFor="buscar-inventario">Buscar producto</label>
          <input id="buscar-inventario" value={texto} maxLength={60} onChange={(e) => setTexto(e.target.value)} placeholder="Nombre del producto" />
        </div>
        <div className="opciones">
          <label><input type="checkbox" checked={soloBajo} onChange={(e) => { setSoloBajo(e.target.checked); setDesde(0); }} /> Solo bajo el mínimo</label>
        </div>
        <button type="submit" className="btn-sec">Buscar</button>
      </form>
      {error && <Aviso tipo="error">{error}</Aviso>}
      {!datos && !error && <Cargando />}
      {datos && (
        <>
          <p className="suave espaciado-arriba-chico">
            Consultado en el Nodo {datos.nodo}, dueño del almacén {datos.id_almacen} (fragmentación derivada).
          </p>
          {datos.inventario.length === 0 ? <p className="suave">Ningún producto coincide con el filtro.</p> : (
            <div className="tabla-contenedor">
              <table className="tabla">
                <thead>
                  <tr><th className="num">Id</th><th>Producto</th><th>Categoría</th><th className="num">Stock</th><th className="num">Mínimo</th><th>Estado</th></tr>
                </thead>
                <tbody>
                  {datos.inventario.map((f) => (
                    <tr key={f.id_producto}>
                      <td className="num">{f.id_producto}</td>
                      <td>{f.nombre}</td>
                      <td>{f.categoria}</td>
                      <td className="num">{entero(f.stock_actual)}</td>
                      <td className="num">{entero(f.stock_minimo)}</td>
                      <td>{f.bajo_minimo ? <Insignia estado="BAJO_MINIMO" texto="Bajo el mínimo" /> : <Insignia estado="DISPONIBLE" texto="Normal" />}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Paginacion desde={desde} limite={LIMITE} total={datos.total} onCambio={setDesde} />
        </>
      )}
    </>
  );
}

function PaginaInventario() {
  const { depto, setDepto, nacional } = useDepartamentoTrabajo();
  const [elegido, setElegido] = useState<number | null>(null);
  const almacenes = useDatos<Almacen[]>(`/api/almacenes?departamento=${depto}`);
  const d = departamento(depto);
  const lista = almacenes.datos ?? [];
  const almacen = lista.some((a) => a.id_almacen === elegido) ? elegido : lista[0]?.id_almacen ?? null;

  return (
    <>
      <EncabezadoPagina titulo="Inventario">
        Cada nodo guarda solo el stock de los almacenes de sus departamentos. {d?.nombre} se atiende en el Nodo {d?.nodo}.
      </EncabezadoPagina>
      {nacional && (
        <div className="fila">
          <SelectorDepartamento valor={depto} onCambio={(v) => { setDepto(v); setElegido(null); }} />
        </div>
      )}
      {almacenes.error && <Aviso tipo="error">{almacenes.error}</Aviso>}
      {!almacenes.datos && !almacenes.error && <Cargando />}
      <div className="rejilla espaciado-arriba">
        {lista.map((a) => (
          <section key={a.id_almacen} className={`tarjeta ${a.id_almacen === almacen ? "activa" : ""}`} aria-label={a.nombre_almacen}>
            <div className="separado">
              <h3>{a.id_almacen} - {a.nombre_almacen}</h3>
              {a.bajo_minimo > 0 && <Insignia estado="BAJO_MINIMO" texto={`${a.bajo_minimo} bajo mínimo`} />}
            </div>
            <p className="suave">{a.direccion}</p>
            <p className="suave">{entero(a.productos)} productos - {entero(a.unidades)} unidades</p>
            <button type="button" className={a.id_almacen === almacen ? "btn btn-chico" : "btn-sec btn-chico"}
                    onClick={() => setElegido(a.id_almacen)} aria-pressed={a.id_almacen === almacen}>
              {a.id_almacen === almacen ? "Mostrando" : "Ver inventario"}
            </button>
          </section>
        ))}
      </div>
      {almacen !== null && (
        <section className="tarjeta espaciado-arriba">
          <h2>Inventario del almacén {almacen}</h2>
          <TablaInventario key={almacen} almacen={almacen} />
        </section>
      )}
    </>
  );
}

export default function Pagina() {
  return (
    <Protegido>
      <PaginaInventario />
    </Protegido>
  );
}
