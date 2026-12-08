"use client";

import { useState, type FormEvent } from "react";
import { Aviso, Cargando, EncabezadoPagina, Insignia } from "@/componentes/Basicos";
import Protegido from "@/componentes/Protegido";
import { ALMACENES, ROLES_NACIONALES, SEDES, entero, etiquetaAlmacen, fechaHora, horaPrecisa } from "@/lib/dominio";
import { useSesion } from "@/lib/sesion";
import { useDatos } from "@/lib/useDatos";

const ROLES_TRASPASO = ["admin", "gerente_nacional", "jefe_sucursal"];

interface Evento { id_evento: number; momento: string; fase: string; detalle: string }
interface Traspaso {
  id_traspaso: number; gid_base: string; nodo_coordinador: number; id_almacen_origen: number; id_almacen_destino: number;
  nodo_origen: number; nodo_destino: number; id_producto: number; cantidad: number; estado: string; motivo: string | null;
  creado_en: string; decidido_en: string | null; finalizado_en: string | null; eventos?: Evento[];
}
interface ListaTraspasos { traspasos: Traspaso[]; nodos_no_disponibles: { nodo: number; sede: string }[] }
interface ItemInventario { id_producto: number; nombre: string; stock_actual: number }

// Fases del protocolo que confirman o que abortan (sql/60_2pc.sql)
function claseFase(fase: string): string {
  if (fase === "VOTO_NO" || fase === "DECISION_ABORTAR" || fase.startsWith("ROLLBACK_")) return "error";
  if (fase === "DECISION_CONFIRMAR" || fase.startsWith("COMMIT_") || fase === "FIN") return "exito";
  return "";
}

function LineaTiempo({ traspaso }: { traspaso: Traspaso }) {
  return (
    <>
      <div className="separado">
        <h3>Traspaso {traspaso.id_traspaso} (coordina el Nodo {traspaso.nodo_coordinador})</h3>
        <Insignia estado={traspaso.estado} />
      </div>
      <p className="suave">
        Producto {traspaso.id_producto}, cantidad {entero(traspaso.cantidad)}: almacén {etiquetaAlmacen(traspaso.id_almacen_origen)}
        {" "}(N{traspaso.nodo_origen}) hacia {etiquetaAlmacen(traspaso.id_almacen_destino)} (N{traspaso.nodo_destino}).
        Transaccion global <span className="mono">{traspaso.gid_base}</span>.
      </p>
      {traspaso.motivo && <Aviso tipo={traspaso.estado === "COMPLETADO" ? "info" : "advertencia"}>{traspaso.motivo}</Aviso>}
      <ul className="linea-tiempo">
        {traspaso.eventos?.map((e) => (
          <li key={e.id_evento} className={claseFase(e.fase)}>
            <div className="fase">{e.fase} <span className="suave mono">{horaPrecisa(e.momento)}</span></div>
            <div className="detalle">{e.detalle}</div>
          </li>
        ))}
      </ul>
    </>
  );
}

function FormularioTraspaso({ alCrear }: { alCrear: (t: Traspaso) => void }) {
  const { usuario, api } = useSesion();
  const nacional = usuario ? ROLES_NACIONALES.includes(usuario.rol) : false;
  const origenes = nacional ? ALMACENES : ALMACENES.filter((a) => a.departamento === usuario?.departamento);
  const [origen, setOrigen] = useState(origenes[0]?.id ?? 0);
  const destinos = ALMACENES.filter((a) => a.nodo !== ALMACENES.find((x) => x.id === origen)?.nodo);
  const [destino, setDestino] = useState(0);
  const [producto, setProducto] = useState("");
  const [cantidad, setCantidad] = useState("1");
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const inventario = useDatos<{ inventario: ItemInventario[] }>(origen ? `/api/inventario/${origen}?limite=200` : null);
  const destinoValido = destinos.some((a) => a.id === destino) ? destino : destinos[0]?.id ?? 0;

  async function enviar(e: FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setError(null);
    try {
      const t = await api<Traspaso>("/api/traspasos", {
        metodo: "POST",
        cuerpo: { almacen_origen: origen, almacen_destino: destinoValido, id_producto: Number(producto), cantidad: Number(cantidad) },
      });
      alCrear(t);
      inventario.recargar();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo ejecutar el traspaso");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <form onSubmit={enviar} className="pila">
      {error && <Aviso tipo="error">{error}</Aviso>}
      <div className="fila">
        <div className="campo campo-ancho">
          <label htmlFor="origen">Almacén origen (coordinador)</label>
          <select id="origen" value={origen} onChange={(e) => { setOrigen(Number(e.target.value)); setProducto(""); }}>
            {origenes.map((a) => <option key={a.id} value={a.id}>{a.id} - {a.nombre} (N{a.nodo})</option>)}
          </select>
        </div>
        <div className="campo campo-ancho">
          <label htmlFor="destino">Almacén destino (participante)</label>
          <select id="destino" value={destinoValido} onChange={(e) => setDestino(Number(e.target.value))}>
            {destinos.map((a) => <option key={a.id} value={a.id}>{a.id} - {a.nombre} (N{a.nodo})</option>)}
          </select>
        </div>
      </div>
      <div className="fila">
        <div className="campo campo-ancho">
          <label htmlFor="producto">Producto (stock en el origen)</label>
          <select id="producto" value={producto} onChange={(e) => setProducto(e.target.value)} required>
            <option value="">Seleccione...</option>
            {inventario.datos?.inventario.map((p) => (
              <option key={p.id_producto} value={p.id_producto}>{p.id_producto} - {p.nombre} (stock {entero(p.stock_actual)})</option>
            ))}
          </select>
        </div>
        <div className="campo">
          <label htmlFor="cantidad">Cantidad</label>
          <input id="cantidad" type="number" min={1} max={100000} value={cantidad} onChange={(e) => setCantidad(e.target.value)} required />
        </div>
        <button type="submit" className="btn" disabled={enviando || !producto || !destinoValido}>
          {enviando ? "Ejecutando 2PC..." : "Ejecutar traspaso"}
        </button>
      </div>
      {inventario.error && <Aviso tipo="error">{inventario.error}</Aviso>}
    </form>
  );
}

function PaginaTraspasos() {
  const { usuario, api } = useSesion();
  const [seleccionado, setSeleccionado] = useState<Traspaso | null>(null);
  const [errorDetalle, setErrorDetalle] = useState<string | null>(null);
  const lista = useDatos<ListaTraspasos>("/api/traspasos?limite=30", 5000);
  const puedeCrear = usuario ? ROLES_TRASPASO.includes(usuario.rol) : false;

  async function ver(t: Traspaso) {
    setErrorDetalle(null);
    try {
      setSeleccionado(await api<Traspaso>(`/api/traspasos/${t.nodo_coordinador}/${t.id_traspaso}`));
    } catch (e) {
      setErrorDetalle(e instanceof Error ? e.message : "No se pudo leer el traspaso");
    }
  }

  return (
    <>
      <EncabezadoPagina titulo="Traspasos entre almacenes (2PC)">
        Mover stock entre sedes modifica dos nodos: el nodo origen coordina un commit en dos fases (PREPARE en ambos,
        decisión registrada y COMMIT PREPARED). Si un participante no responde, el traspaso se aborta en ambos nodos.
      </EncabezadoPagina>
      <div className="rejilla-2">
        <section className="tarjeta">
          <h2>Nuevo traspaso</h2>
          {puedeCrear
            ? <FormularioTraspaso alCrear={(t) => { setSeleccionado(t); lista.recargar(); }} />
            : <p className="suave">Solo jefes de sucursal y gerencia ejecutan traspasos.</p>}
        </section>
        <section className="tarjeta">
          <h2>Protocolo paso a paso</h2>
          {errorDetalle && <Aviso tipo="error">{errorDetalle}</Aviso>}
          {seleccionado ? <LineaTiempo traspaso={seleccionado} /> : <p className="suave">Ejecute un traspaso o elija uno de la lista.</p>}
        </section>
      </div>
      <section className="tarjeta">
        <h2>Traspasos recientes</h2>
        {lista.datos && lista.datos.nodos_no_disponibles.length > 0 && (
          <Aviso tipo="advertencia">
            Sin respuesta de {lista.datos.nodos_no_disponibles.map((n) => `N${n.nodo} (${n.sede})`).join(", ")}: sus traspasos no se listan.
          </Aviso>
        )}
        {lista.error && <Aviso tipo="error">{lista.error}</Aviso>}
        {!lista.datos && !lista.error && <Cargando />}
        {lista.datos && lista.datos.traspasos.length === 0 && <p className="suave">Todavía no hay traspasos.</p>}
        {lista.datos && lista.datos.traspasos.length > 0 && (
          <div className="tabla-contenedor">
            <table className="tabla">
              <thead>
                <tr><th>Traspaso</th><th>Coordinador</th><th>Origen</th><th>Destino</th><th className="num">Producto</th><th className="num">Cantidad</th><th>Estado</th><th>Creado</th></tr>
              </thead>
              <tbody>
                {lista.datos.traspasos.map((t) => {
                  const actual = seleccionado?.id_traspaso === t.id_traspaso && seleccionado?.nodo_coordinador === t.nodo_coordinador;
                  return (
                    <tr key={`${t.nodo_coordinador}-${t.id_traspaso}`} className={`clicable ${actual ? "seleccionada" : ""}`} onClick={() => ver(t)}>
                      <td><button type="button" className="enlace mono" onClick={(e) => { e.stopPropagation(); ver(t); }}>{t.id_traspaso}</button></td>
                      <td>N{t.nodo_coordinador} - {SEDES[t.nodo_coordinador]}</td>
                      <td>{t.id_almacen_origen}</td>
                      <td>{t.id_almacen_destino}</td>
                      <td className="num">{t.id_producto}</td>
                      <td className="num">{entero(t.cantidad)}</td>
                      <td><Insignia estado={t.estado} /></td>
                      <td>{fechaHora(t.creado_en)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

export default function Pagina() {
  return (
    <Protegido>
      <PaginaTraspasos />
    </Protegido>
  );
}
