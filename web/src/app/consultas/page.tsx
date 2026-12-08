"use client";

import { useState, type FormEvent } from "react";
import { Aviso, Cargando, EncabezadoPagina, Insignia } from "@/componentes/Basicos";
import Protegido from "@/componentes/Protegido";
import { DEPARTAMENTOS, ROLES_NACIONALES, SEDES, bs, departamento, entero } from "@/lib/dominio";
import { useSesion } from "@/lib/sesion";
import { useDatos } from "@/lib/useDatos";

interface FilaReporte {
  id_nodo: number; departamento_id: string; departamento?: string; cantidad_ventas: number | null; total_bs: string | null;
  ticket_promedio_bs?: string; estado?: string; detalle_error?: string | null;
}
interface Reporte { parcial: boolean; nodo_consultado: number; nodos_no_disponibles: { nodo: number; sede: string }[]; departamentos: FilaReporte[] }
interface ProductoStock { id_producto: number; nombre: string; categoria: string; stock_total: number; almacenes_bajo_minimo: number }
interface StockNacional { nodo_consultado: number; productos: ProductoStock[] }
interface StockAlmacen { id_almacen: number; nombre_almacen: string; departamento_id: string; stock_actual: number; stock_minimo: number }
interface StockProducto { id_producto: number; nodo_consultado: number; almacenes: StockAlmacen[] }
interface FilaCredito {
  id_cliente: number; razon_social: string; calificacion_riesgo: string; estado_credito: string;
  limite_credito: string; saldo_pendiente: string; compras_credito: number; total_credito_bs: string;
}
interface Credito { departamento: string; nodos_involucrados: number[]; clientes: FilaCredito[] }

function ReporteVentas() {
  const { datos, error, cargando, recargar } = useDatos<Reporte>("/api/reportes/ventas-departamento");
  // mismo orden en el reporte estricto y en el tolerante: numero de departamento (LP, SC, CB, ...)
  const orden = (f: FilaReporte) => departamento(f.departamento_id.trim())?.numero ?? 99;
  const filas = [...(datos?.departamentos ?? [])].sort((a, b) => orden(a) - orden(b));
  const totalVentas = filas.reduce((s, f) => s + Number(f.cantidad_ventas ?? 0), 0);
  const totalBs = filas.reduce((s, f) => s + Number(f.total_bs ?? 0), 0);

  return (
    <section className="tarjeta">
      <div className="separado">
        <h2>Ventas por departamento (6 nodos)</h2>
        <button type="button" className="btn-sec btn-chico" onClick={recargar} disabled={cargando}>{cargando ? "Consultando..." : "Actualizar"}</button>
      </div>
      <p className="suave">Una sola consulta sobre la relacion global de ventas; el usuario no indica en que nodo esta cada fragmento.</p>
      {error && <Aviso tipo="error">{error}</Aviso>}
      {!datos && !error && <Cargando />}
      {datos?.parcial && (
        <Aviso tipo="advertencia">
          Resultado PARCIAL: no responde {datos.nodos_no_disponibles.map((n) => `N${n.nodo} (${n.sede})`).join(", ")}.
          Los departamentos de ese nodo se marcan como no disponibles; el total no los incluye.
        </Aviso>
      )}
      {datos && (
        <>
          <p className="suave">Resuelta desde el Nodo {datos.nodo_consultado} ({SEDES[datos.nodo_consultado]}).</p>
          <div className="tabla-contenedor">
            <table className="tabla">
              <thead>
                <tr><th>Departamento</th><th>Nodo</th><th className="num">Ventas</th><th className="num">Total</th>{!datos.parcial && <th className="num">Ticket promedio</th>}<th>Estado</th></tr>
              </thead>
              <tbody>
                {filas.map((f) => (
                  <tr key={f.departamento_id}>
                    <td>{departamento(f.departamento_id.trim())?.nombre ?? f.departamento_id}</td>
                    <td>N{f.id_nodo} - {SEDES[f.id_nodo]}</td>
                    <td className="num">{entero(f.cantidad_ventas)}</td>
                    <td className="num">{bs(f.total_bs)}</td>
                    {!datos.parcial && <td className="num">{bs(f.ticket_promedio_bs)}</td>}
                    <td><Insignia estado={f.estado ?? "DISPONIBLE"} /></td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr><td colSpan={2}>Total {datos.parcial ? "disponible" : "nacional"}</td><td className="num">{entero(totalVentas)}</td><td className="num">{bs(totalBs)}</td>{!datos.parcial && <td />}<td /></tr>
              </tfoot>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function StockPorAlmacen({ id }: { id: number }) {
  const { datos, error } = useDatos<StockProducto>(`/api/reportes/stock-producto/${id}`);
  if (error) return <Aviso tipo="advertencia">{error}</Aviso>;
  if (!datos) return <Cargando />;
  return (
    <div className="tabla-contenedor">
      <table className="tabla">
        <thead><tr><th>Almacén</th><th>Departamento</th><th className="num">Stock</th><th className="num">Mínimo</th></tr></thead>
        <tbody>
          {datos.almacenes.map((a) => (
            <tr key={a.id_almacen}>
              <td>{a.id_almacen} - {a.nombre_almacen}</td>
              <td>{departamento(a.departamento_id)?.nombre ?? a.departamento_id}</td>
              <td className="num">{entero(a.stock_actual)}</td>
              <td className="num">{entero(a.stock_minimo)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function StockNacionalSeccion() {
  const [texto, setTexto] = useState("");
  const [buscar, setBuscar] = useState("");
  const [soloBajo, setSoloBajo] = useState(true);
  const [producto, setProducto] = useState<ProductoStock | null>(null);
  const parametros = new URLSearchParams({ limite: "20" });
  if (buscar) parametros.set("buscar", buscar);
  if (soloBajo) parametros.set("bajo_minimo", "true");
  const { datos, error } = useDatos<StockNacional>(`/api/reportes/stock-nacional?${parametros}`);

  function filtrar(e: FormEvent) {
    e.preventDefault();
    setBuscar(texto.trim());
  }

  return (
    <section className="tarjeta">
      <h2>Stock nacional (18 almacenes)</h2>
      <p className="suave">Consulta estricta: un total de stock sin un nodo sería engañoso; por eso, con un nodo caído, se rechaza y se indica cuál falta.</p>
      <form onSubmit={filtrar} className="fila">
        <div className="campo campo-ancho">
          <label htmlFor="buscar-stock">Producto</label>
          <input id="buscar-stock" value={texto} maxLength={60} onChange={(e) => setTexto(e.target.value)} placeholder="Nombre del producto" />
        </div>
        <div className="opciones">
          <label><input type="checkbox" checked={soloBajo} onChange={(e) => setSoloBajo(e.target.checked)} /> Con almacenes bajo el mínimo</label>
        </div>
        <button type="submit" className="btn-sec">Buscar</button>
      </form>
      {error && <Aviso tipo="advertencia">{error}</Aviso>}
      {!datos && !error && <Cargando />}
      {datos && (
        <div className="rejilla-2 espaciado-arriba-chico">
          <div className="tabla-contenedor">
            <table className="tabla">
              <thead><tr><th>Producto</th><th>Categoría</th><th className="num">Stock total</th><th className="num">Bajo mínimo</th></tr></thead>
              <tbody>
                {datos.productos.map((p) => (
                  <tr key={p.id_producto} className={producto?.id_producto === p.id_producto ? "seleccionada" : ""}>
                    <td><button type="button" className="enlace" onClick={() => setProducto(p)}>{p.id_producto} - {p.nombre}</button></td>
                    <td>{p.categoria}</td>
                    <td className="num">{entero(p.stock_total)}</td>
                    <td className="num">{entero(p.almacenes_bajo_minimo)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div>
            <h3>{producto ? `${producto.nombre}: stock en cada almacén` : "Stock por almacén"}</h3>
            {producto ? <StockPorAlmacen key={producto.id_producto} id={producto.id_producto} /> : <p className="suave">Elija un producto para ver su stock en los 18 almacenes.</p>}
          </div>
        </div>
      )}
    </section>
  );
}

function CreditoSeccion() {
  const [depto, setDepto] = useState("TJ");
  const { datos, error } = useDatos<Credito>(`/api/reportes/credito?departamento=${depto}&limite=15`);
  return (
    <section className="tarjeta">
      <h2>Clientes a crédito con su riesgo (JOIN distribuido)</h2>
      <p className="suave">
        Une las ventas a crédito y los datos generales (nodo del departamento) con los datos financieros (solo en La Paz).
        La consulta queda registrada en la bitacora de acceso financiero.
      </p>
      <div className="fila">
        <div className="campo">
          <label htmlFor="depto-credito">Departamento</label>
          <select id="depto-credito" value={depto} onChange={(e) => setDepto(e.target.value)}>
            {DEPARTAMENTOS.map((d) => <option key={d.codigo} value={d.codigo}>{d.nombre} - Nodo {d.nodo}</option>)}
          </select>
        </div>
      </div>
      {error && <Aviso tipo="advertencia">{error}</Aviso>}
      {!datos && !error && <Cargando />}
      {datos && (
        <>
          <p className="suave espaciado-arriba-chico">Nodos involucrados: {datos.nodos_involucrados.map((n) => `N${n} (${SEDES[n]})`).join(" y ")}.</p>
          <div className="tabla-contenedor">
            <table className="tabla">
              <thead>
                <tr><th>Cliente</th><th>Riesgo</th><th>Crédito</th><th className="num">Compras</th><th className="num">Total a crédito</th><th className="num">Límite</th><th className="num">Saldo</th></tr>
              </thead>
              <tbody>
                {datos.clientes.map((c) => (
                  <tr key={c.id_cliente}>
                    <td>{c.id_cliente} - {c.razon_social}</td>
                    <td>{c.calificacion_riesgo}</td>
                    <td><Insignia estado={c.estado_credito} /></td>
                    <td className="num">{entero(c.compras_credito)}</td>
                    <td className="num">{bs(c.total_credito_bs)}</td>
                    <td className="num">{bs(c.limite_credito)}</td>
                    <td className="num">{bs(c.saldo_pendiente)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function PaginaConsultas() {
  const { usuario } = useSesion();
  return (
    <>
      <EncabezadoPagina titulo="Consultas nacionales">
        Transparencia de localizacion: estas consultas combinan los fragmentos de los 6 nodos como si fueran una sola base
        de datos. Usuario: {usuario?.nombre}.
      </EncabezadoPagina>
      <ReporteVentas />
      <StockNacionalSeccion />
      <CreditoSeccion />
    </>
  );
}

export default function Pagina() {
  return (
    <Protegido roles={ROLES_NACIONALES}>
      <PaginaConsultas />
    </Protegido>
  );
}
