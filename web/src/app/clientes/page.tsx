"use client";

import { useState, type FormEvent } from "react";
import { Aviso, Cargando, EncabezadoPagina, Insignia, Paginacion, SelectorDepartamento } from "@/componentes/Basicos";
import Protegido from "@/componentes/Protegido";
import { ROLES_FINANCIEROS, bs, departamento, fechaHora } from "@/lib/dominio";
import { useSesion } from "@/lib/sesion";
import { useDatos } from "@/lib/useDatos";
import { useDepartamentoTrabajo } from "@/lib/useDepartamento";

const LIMITE = 25;

interface Cliente { id_cliente: number; nit_ci: string; razon_social: string; telefono: string | null; direccion: string | null; departamento_id: string }
interface ListaClientes { departamento: string; nodo: number; total: number; clientes: Cliente[] }
interface Movimiento { fecha_hora: string; tipo: string; monto_bs: string; id_venta: number | null; departamento_id: string; referencia: string | null }
interface Ficha extends Cliente {
  limite_credito: string; saldo_pendiente: string; calificacion_riesgo: string; estado_credito: string;
  movimientos: Movimiento[]; nodos: { datos_generales_FC1: number; datos_financieros_FC2: number };
}

function FichaCliente({ ficha }: { ficha: Ficha }) {
  return (
    <>
      <h3>{ficha.razon_social}</h3>
      <div className="rejilla-2">
        <div>
          <h4>Datos generales (FC1, Nodo {ficha.nodos.datos_generales_FC1})</h4>
          <dl className="definiciones">
            <dt>Cliente</dt><dd>{ficha.id_cliente}</dd>
            <dt>NIT / CI</dt><dd>{ficha.nit_ci}</dd>
            <dt>Teléfono</dt><dd>{ficha.telefono ?? "-"}</dd>
            <dt>Dirección</dt><dd>{ficha.direccion ?? "-"}</dd>
            <dt>Departamento</dt><dd>{departamento(ficha.departamento_id)?.nombre}</dd>
          </dl>
        </div>
        <div>
          <h4>Datos financieros (FC2, Nodo {ficha.nodos.datos_financieros_FC2})</h4>
          <dl className="definiciones">
            <dt>Límite de crédito</dt><dd>{bs(ficha.limite_credito)}</dd>
            <dt>Saldo pendiente</dt><dd>{bs(ficha.saldo_pendiente)}</dd>
            <dt>Riesgo</dt><dd>{ficha.calificacion_riesgo}</dd>
            <dt>Estado del crédito</dt><dd><Insignia estado={ficha.estado_credito} /></dd>
          </dl>
        </div>
      </div>
      <h4>Últimos movimientos de crédito</h4>
      {ficha.movimientos.length === 0 ? <p className="suave">Sin movimientos.</p> : (
        <div className="tabla-contenedor">
          <table className="tabla">
            <thead><tr><th>Fecha</th><th>Tipo</th><th className="num">Monto</th><th>Venta</th><th>Referencia</th></tr></thead>
            <tbody>
              {ficha.movimientos.map((m, i) => (
                <tr key={i}>
                  <td>{fechaHora(m.fecha_hora)}</td>
                  <td>{m.tipo}</td>
                  <td className="num">{bs(m.monto_bs)}</td>
                  <td className="mono">{m.id_venta ?? "-"}</td>
                  <td>{m.referencia ?? "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="suave espaciado-arriba-chico">Este acceso quedo registrado en la bitacora de acceso financiero del Nodo 1.</p>
    </>
  );
}

function PaginaClientes() {
  const { usuario, api } = useSesion();
  const { depto, setDepto, nacional } = useDepartamentoTrabajo();
  const [texto, setTexto] = useState("");
  const [buscar, setBuscar] = useState("");
  const [desde, setDesde] = useState(0);
  const [ficha, setFicha] = useState<Ficha | null>(null);
  const [errorFicha, setErrorFicha] = useState<string | null>(null);
  const parametros = new URLSearchParams({ departamento: depto, limite: String(LIMITE), desde: String(desde) });
  if (buscar) parametros.set("buscar", buscar);
  const { datos, error } = useDatos<ListaClientes>(`/api/clientes?${parametros}`);
  const financiero = usuario ? ROLES_FINANCIEROS.includes(usuario.rol) : false;
  const d = departamento(depto);

  function filtrar(e: FormEvent) {
    e.preventDefault();
    setBuscar(texto.trim());
    setDesde(0);
  }

  async function verFicha(id: number) {
    setErrorFicha(null);
    try {
      setFicha(await api<Ficha>(`/api/clientes/${id}/ficha`));
    } catch (e) {
      setErrorFicha(e instanceof Error ? e.message : "No se pudo leer la ficha");
    }
  }

  return (
    <>
      <EncabezadoPagina titulo="Clientes">
        Fragmentación vertical: los datos de contacto (FC1) viven en el nodo del departamento; los datos de crédito (FC2)
        viven solo en La Paz y solo los consulta gerencia o auditoría.
      </EncabezadoPagina>
      <section className="tarjeta">
        <form onSubmit={filtrar} className="fila">
          {nacional && <SelectorDepartamento valor={depto} onCambio={(v) => { setDepto(v); setDesde(0); setFicha(null); }} />}
          <div className="campo campo-ancho">
            <label htmlFor="buscar-cliente">Buscar</label>
            <input id="buscar-cliente" value={texto} maxLength={60} onChange={(e) => setTexto(e.target.value)} placeholder="Razón social o NIT/CI exacto" />
          </div>
          <button type="submit" className="btn-sec">Buscar</button>
        </form>
        {!financiero && <p className="suave espaciado-arriba-chico">Su rol ve solo los datos generales (FC1). La ficha financiera está reservada a gerencia y auditoría.</p>}
        {error && <Aviso tipo="error">{error}</Aviso>}
        {!datos && !error && <Cargando />}
        {datos && (
          <>
            <p className="suave espaciado-arriba-chico">{d?.nombre}: datos generales leidos del Nodo {datos.nodo}.</p>
            {datos.clientes.length === 0 ? <p className="suave">Ningún cliente coincide con la búsqueda.</p> : (
              <div className="tabla-contenedor">
                <table className="tabla">
                  <thead>
                    <tr><th className="num">Cliente</th><th>Razón social</th><th>NIT / CI</th><th>Teléfono</th><th>Dirección</th>{financiero && <th>Ficha</th>}</tr>
                  </thead>
                  <tbody>
                    {datos.clientes.map((c) => (
                      <tr key={c.id_cliente} className={ficha?.id_cliente === c.id_cliente ? "seleccionada" : ""}>
                        <td className="num">{c.id_cliente}</td>
                        <td>{c.razon_social}</td>
                        <td className="mono">{c.nit_ci}</td>
                        <td>{c.telefono ?? "-"}</td>
                        <td>{c.direccion ?? "-"}</td>
                        {financiero && (
                          <td><button type="button" className="btn-sec btn-chico" onClick={() => verFicha(c.id_cliente)}
                                    aria-label={`Ficha completa del cliente ${c.id_cliente}`}>Ficha completa</button></td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Paginacion desde={desde} limite={LIMITE} total={datos.total} onCambio={setDesde} />
          </>
        )}
      </section>
      {financiero && (errorFicha || ficha) && (
        <section className="tarjeta">
          <h2>Ficha completa: FC1 JOIN FC2</h2>
          {errorFicha && <Aviso tipo="error">{errorFicha}</Aviso>}
          {ficha && <FichaCliente ficha={ficha} />}
        </section>
      )}
    </>
  );
}

export default function Pagina() {
  return (
    <Protegido>
      <PaginaClientes />
    </Protegido>
  );
}
