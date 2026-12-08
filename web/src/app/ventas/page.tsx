"use client";

import { useState, type FormEvent } from "react";
import { Aviso, Cargando, EncabezadoPagina, Insignia, SelectorDepartamento } from "@/componentes/Basicos";
import Protegido from "@/componentes/Protegido";
import { ALMACENES, bs, departamento, entero, fechaHora } from "@/lib/dominio";
import { useSesion } from "@/lib/sesion";
import { useDatos } from "@/lib/useDatos";
import { useDepartamentoTrabajo } from "@/lib/useDepartamento";

const ROLES_VENTA = ["admin", "jefe_sucursal", "vendedor"];
const ESTADOS = ["REGISTRADA", "PENDIENTE_VALIDACION_CREDITO", "RECHAZADA_CREDITO"];

interface Detalle { id_detalle: number; id_producto: number; nombre: string; cantidad: number; precio_aplicado: string; subtotal: string }
interface Venta {
  id_venta: number; fecha_hora: string; departamento_id: string; id_cliente: number; id_empleado: number;
  total_bs: string; tipo_pago: string; estado: string; detalle?: Detalle[]; nodo?: number;
  validacion_credito?: { resultado: string; motivo: string | null } | null;
}
interface ListaVentas { departamento: string; nodo: number; resumen: { cantidad: number; total_bs: string }; ventas: Venta[] }
interface Cliente { id_cliente: number; razon_social: string }
interface ItemInventario { id_producto: number; nombre: string; stock_actual: number }
interface Item { id_producto: string; cantidad: string }

function DetalleVenta({ venta }: { venta: Venta }) {
  return (
    <>
      <div className="separado">
        <h3>Venta {venta.id_venta}</h3>
        <Insignia estado={venta.estado} />
      </div>
      <p className="suave">
        {fechaHora(venta.fecha_hora)} - cliente {venta.id_cliente} - empleado {venta.id_empleado} - {venta.tipo_pago}
        {venta.nodo ? ` - registrada en el Nodo ${venta.nodo}` : ""}
      </p>
      {venta.validacion_credito && (
        <Aviso tipo={venta.validacion_credito.resultado === "REGISTRADA" ? "exito" : "advertencia"}>
          Validación de crédito con La Paz (2PC): {venta.validacion_credito.resultado}
          {venta.validacion_credito.motivo ? `. ${venta.validacion_credito.motivo}` : ""}
        </Aviso>
      )}
      <div className="tabla-contenedor">
        <table className="tabla">
          <thead><tr><th>Producto</th><th className="num">Cantidad</th><th className="num">Precio</th><th className="num">Subtotal</th></tr></thead>
          <tbody>
            {venta.detalle?.map((d) => (
              <tr key={d.id_detalle}>
                <td>{d.id_producto} - {d.nombre}</td>
                <td className="num">{entero(d.cantidad)}</td>
                <td className="num">{bs(d.precio_aplicado)}</td>
                <td className="num">{bs(d.subtotal)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot><tr><td colSpan={3}>Total</td><td className="num">{bs(venta.total_bs)}</td></tr></tfoot>
        </table>
      </div>
    </>
  );
}

function FormularioVenta({ depto, alRegistrar }: { depto: string; alRegistrar: (v: Venta) => void }) {
  const { api } = useSesion();
  const almacenes = ALMACENES.filter((a) => a.departamento === depto);
  const [almacen, setAlmacen] = useState(almacenes[0]?.id ?? 0);
  const [cliente, setCliente] = useState("");
  const [tipoPago, setTipoPago] = useState("CONTADO");
  const [items, setItems] = useState<Item[]>([{ id_producto: "", cantidad: "1" }]);
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const almacenValido = almacenes.some((a) => a.id === almacen) ? almacen : almacenes[0]?.id ?? 0;
  const clientes = useDatos<{ clientes: Cliente[] }>(`/api/clientes?departamento=${depto}&limite=50`);
  const inventario = useDatos<{ inventario: ItemInventario[] }>(almacenValido ? `/api/inventario/${almacenValido}?limite=200` : null);

  function cambiarItem(i: number, campo: keyof Item, valor: string) {
    setItems((actual) => actual.map((it, j) => (j === i ? { ...it, [campo]: valor } : it)));
  }

  async function enviar(e: FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setError(null);
    try {
      const venta = await api<Venta>("/api/ventas", {
        metodo: "POST",
        cuerpo: {
          departamento: depto,
          id_cliente: Number(cliente),
          id_almacen: almacenValido,
          tipo_pago: tipoPago,
          items: items.map((it) => ({ id_producto: Number(it.id_producto), cantidad: Number(it.cantidad) })),
        },
      });
      alRegistrar(venta);
      setItems([{ id_producto: "", cantidad: "1" }]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo registrar la venta");
    } finally {
      setEnviando(false);
    }
  }

  const completo = cliente && items.every((it) => it.id_producto && Number(it.cantidad) > 0);

  return (
    <form onSubmit={enviar} className="pila">
      {error && <Aviso tipo="error">{error}</Aviso>}
      <div className="fila">
        <div className="campo campo-ancho">
          <label htmlFor="cliente">Cliente</label>
          <select id="cliente" value={cliente} onChange={(e) => setCliente(e.target.value)} required>
            <option value="">Seleccione...</option>
            {clientes.datos?.clientes.map((c) => <option key={c.id_cliente} value={c.id_cliente}>{c.id_cliente} - {c.razon_social}</option>)}
          </select>
        </div>
        <div className="campo">
          <label htmlFor="almacen">Almacén</label>
          <select id="almacen" value={almacenValido} onChange={(e) => setAlmacen(Number(e.target.value))}>
            {almacenes.map((a) => <option key={a.id} value={a.id}>{a.id} - {a.nombre}</option>)}
          </select>
        </div>
        <div className="campo">
          <label htmlFor="tipo-pago">Tipo de pago</label>
          <select id="tipo-pago" value={tipoPago} onChange={(e) => setTipoPago(e.target.value)}>
            <option value="CONTADO">Contado</option>
            <option value="CREDITO">Crédito (2PC con La Paz)</option>
          </select>
        </div>
      </div>
      {inventario.error && <Aviso tipo="error">{inventario.error}</Aviso>}
      {items.map((it, i) => (
        <div className="fila" key={i}>
          <div className="campo campo-ancho">
            <label htmlFor={`producto-${i}`}>Producto {i + 1}</label>
            <select id={`producto-${i}`} value={it.id_producto} onChange={(e) => cambiarItem(i, "id_producto", e.target.value)} required>
              <option value="">Seleccione...</option>
              {inventario.datos?.inventario.map((p) => (
                <option key={p.id_producto} value={p.id_producto}>{p.id_producto} - {p.nombre} (stock {entero(p.stock_actual)})</option>
              ))}
            </select>
          </div>
          <div className="campo">
            <label htmlFor={`cantidad-${i}`}>Cantidad</label>
            <input id={`cantidad-${i}`} type="number" min={1} max={10000} value={it.cantidad}
                   onChange={(e) => cambiarItem(i, "cantidad", e.target.value)} required />
          </div>
          {items.length > 1 && (
            <button type="button" className="btn-sec" onClick={() => setItems(items.filter((_, j) => j !== i))}>Quitar</button>
          )}
        </div>
      ))}
      <div className="fila">
        <button type="button" className="btn-sec" disabled={items.length >= 9}
                onClick={() => setItems([...items, { id_producto: "", cantidad: "1" }])}>Agregar producto</button>
        <button type="submit" className="btn" disabled={enviando || !completo}>
          {enviando ? "Registrando..." : "Registrar venta"}
        </button>
      </div>
    </form>
  );
}

function PaginaVentas() {
  const { usuario, api } = useSesion();
  const { depto, setDepto, nacional } = useDepartamentoTrabajo();
  const [estado, setEstado] = useState("");
  const [seleccionada, setSeleccionada] = useState<Venta | null>(null);
  const [errorDetalle, setErrorDetalle] = useState<string | null>(null);
  const lista = useDatos<ListaVentas>(`/api/ventas?departamento=${depto}&limite=30${estado ? `&estado=${estado}` : ""}`);
  const puedeVender = usuario ? ROLES_VENTA.includes(usuario.rol) : false;
  const d = departamento(depto);

  async function verVenta(id: number) {
    setErrorDetalle(null);
    try {
      setSeleccionada(await api<Venta>(`/api/ventas/${id}`));
    } catch (e) {
      setErrorDetalle(e instanceof Error ? e.message : "No se pudo leer la venta");
    }
  }

  return (
    <>
      <EncabezadoPagina titulo="Ventas">
        Cada venta se registra en el nodo de su departamento ({d?.nombre}: Nodo {d?.nodo}). Una venta a crédito se valida
        además con La Paz mediante 2PC; si La Paz no responde queda pendiente y se valida al volver.
      </EncabezadoPagina>
      {nacional && (
        <div className="fila espaciado-arriba-chico">
          <SelectorDepartamento valor={depto} onCambio={(v) => { setDepto(v); setSeleccionada(null); }} />
        </div>
      )}
      <div className="rejilla-2 espaciado-arriba">
        <section className="tarjeta">
          <h2>Registrar venta</h2>
          {puedeVender
            ? <FormularioVenta key={depto} depto={depto} alRegistrar={(v) => { setSeleccionada(v); lista.recargar(); }} />
            : <p className="suave">Su rol puede consultar ventas pero no registrarlas.</p>}
        </section>
        <section className="tarjeta">
          <h2>Detalle</h2>
          {errorDetalle && <Aviso tipo="error">{errorDetalle}</Aviso>}
          {seleccionada ? <DetalleVenta venta={seleccionada} /> : <p className="suave">Registre una venta o elija una de la lista.</p>}
        </section>
      </div>
      <section className="tarjeta">
        <div className="separado">
          <h2>Ventas recientes de {d?.nombre}</h2>
          <div className="campo">
            <label htmlFor="filtro-estado">Estado</label>
            <select id="filtro-estado" value={estado} onChange={(e) => setEstado(e.target.value)}>
              <option value="">Todos</option>
              {ESTADOS.map((e) => <option key={e} value={e}>{e}</option>)}
            </select>
          </div>
        </div>
        {lista.error && <Aviso tipo="error">{lista.error}</Aviso>}
        {!lista.datos && !lista.error && <Cargando />}
        {lista.datos && (
          <>
            <p className="suave">
              Nodo {lista.datos.nodo}: {entero(lista.datos.resumen.cantidad)} ventas por {bs(lista.datos.resumen.total_bs)}.
            </p>
            <div className="tabla-contenedor">
              <table className="tabla">
                <thead>
                  <tr><th>Venta</th><th>Fecha</th><th className="num">Cliente</th><th>Pago</th><th>Estado</th><th className="num">Total</th></tr>
                </thead>
                <tbody>
                  {lista.datos.ventas.map((v) => (
                    <tr key={v.id_venta} className={`clicable ${seleccionada?.id_venta === v.id_venta ? "seleccionada" : ""}`}
                        onClick={() => verVenta(v.id_venta)}>
                      <td><button type="button" className="enlace mono" onClick={(e) => { e.stopPropagation(); verVenta(v.id_venta); }}>{v.id_venta}</button></td>
                      <td>{fechaHora(v.fecha_hora)}</td>
                      <td className="num">{v.id_cliente}</td>
                      <td>{v.tipo_pago}</td>
                      <td><Insignia estado={v.estado} /></td>
                      <td className="num">{bs(v.total_bs)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
    </>
  );
}

export default function Pagina() {
  return (
    <Protegido>
      <PaginaVentas />
    </Protegido>
  );
}
