"use client";

import { useState } from "react";
import { Aviso, Cargando, EncabezadoPagina, Insignia } from "@/componentes/Basicos";
import { TarjetasNodos, type Salud } from "@/componentes/Nodos";
import Protegido from "@/componentes/Protegido";
import { SEDES, fechaHora } from "@/lib/dominio";
import { useSesion } from "@/lib/sesion";
import { useDatos } from "@/lib/useDatos";

const MODOS = [
  { modo: "stop", texto: "Detener", explicacion: "apaga el servidor del nodo (docker stop)" },
  { modo: "pause", texto: "Congelar", explicacion: "el nodo deja de responder sin cerrar conexiones (docker pause)" },
  { modo: "red", texto: "Aislar de la red", explicacion: "el nodo sigue vivo pero nadie lo alcanza (docker network disconnect)" },
];

function PanelDemo({ alTerminar }: { alTerminar: () => void }) {
  const { api } = useSesion();
  const [nodo, setNodo] = useState(6);
  const [mensaje, setMensaje] = useState<{ tipo: "exito" | "error"; texto: string } | null>(null);
  const [ocupado, setOcupado] = useState(false);

  async function ejecutar(ruta: string, cuerpo: object, descripcion: string) {
    if (!window.confirm(`${descripcion}. Continuar?`)) return;
    setOcupado(true);
    setMensaje(null);
    try {
      await api(ruta, { metodo: "POST", cuerpo });
      setMensaje({ tipo: "exito", texto: `${descripcion}: listo. El detector de fallos lo reflejará en pocos segundos.` });
      alTerminar();
    } catch (e) {
      setMensaje({ tipo: "error", texto: e instanceof Error ? e.message : "Error" });
    } finally {
      setOcupado(false);
    }
  }

  return (
    <section className="tarjeta">
      <h2>Modo demostración: simular fallos</h2>
      <p className="suave">Solo administrador. Controla el contenedor del nodo elegido para mostrar autonomia y tolerancia a fallos.</p>
      {mensaje && <Aviso tipo={mensaje.tipo}>{mensaje.texto}</Aviso>}
      <div className="fila">
        <div className="campo">
          <label htmlFor="nodo-demo">Nodo</label>
          <select id="nodo-demo" value={nodo} onChange={(e) => setNodo(Number(e.target.value))}>
            {Object.entries(SEDES).map(([n, s]) => <option key={n} value={n}>N{n} - {s}</option>)}
          </select>
        </div>
        {MODOS.map((m) => (
          <button key={m.modo} type="button" className="btn-peligro" disabled={ocupado}
                  onClick={() => ejecutar("/api/demo/caida", { nodo, modo: m.modo }, `${m.texto} el nodo ${nodo} (${SEDES[nodo]})`)}>
            {m.texto}
          </button>
        ))}
        <button type="button" className="btn" disabled={ocupado}
                onClick={() => ejecutar("/api/demo/recuperar", { nodo }, `Recuperar el nodo ${nodo} (${SEDES[nodo]})`)}>
          Recuperar
        </button>
      </div>
      <p className="suave espaciado-arriba-chico">
        {MODOS.map((m) => `${m.texto}: ${m.explicacion}.`).join(" ")} Recuperar: vuelve a encender o conectar el nodo.
      </p>
    </section>
  );
}

function PanelNodos() {
  const { usuario } = useSesion();
  const { datos, error, recargar } = useDatos<Salud>("/api/salud", 3000);

  return (
    <>
      <EncabezadoPagina titulo="Nodos y tolerancia a fallos">
        Estado de los 6 nodos (se actualiza cada 3 s), vista del detector de fallos por latidos y replicación del catálogo.
      </EncabezadoPagina>
      {usuario?.rol === "admin" && <PanelDemo alTerminar={recargar} />}
      {error && <Aviso tipo="error">{error}</Aviso>}
      {!datos && !error && <Cargando />}
      {datos && (
        <>
          {datos.detector_fallos.caidos.length > 0 ? (
            <Aviso tipo="advertencia">
              Detector de fallos: no responde {datos.detector_fallos.caidos.map((n) => `N${n} (${SEDES[n]})`).join(", ")}.
              Las consultas nacionales devuelven resultados parciales explícitos y los traspasos hacia ese nodo se abortan sin esperar.
            </Aviso>
          ) : (
            <Aviso tipo="exito">Los 6 nodos responden. Catálogo {datos.catalogo_convergente ? "idéntico en las 6 réplicas" : "en sincronización"}.</Aviso>
          )}
          <TarjetasNodos nodos={datos.nodos} />
          <div className="rejilla-2 espaciado-arriba">
            <section className="tarjeta">
              <h2>Vista del detector de fallos</h2>
              <div className="tabla-contenedor">
                <table className="tabla">
                  <thead><tr><th>Nodo</th><th>Estado</th><th className="num">Último latido</th><th>Desde</th></tr></thead>
                  <tbody>
                    {datos.detector_fallos.vista.map((v) => (
                      <tr key={v.id_nodo}>
                        <td>N{v.id_nodo} - {SEDES[v.id_nodo]}</td>
                        <td><Insignia estado={v.disponible ? "DISPONIBLE" : "NO DISPONIBLE"} /></td>
                        <td className="num">hace {v.seg_desde_latido} s</td>
                        <td>{fechaHora(v.estado_desde)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="tarjeta">
              <h2>Transiciones recientes</h2>
              {datos.detector_fallos.transiciones_recientes.length === 0 && <p className="suave">Sin transiciones registradas.</p>}
              <ul className="linea-tiempo">
                {datos.detector_fallos.transiciones_recientes.map((t, i) => (
                  <li key={i} className={t.disponible ? "exito" : "error"}>
                    <div className="fase">N{t.id_nodo} {SEDES[t.id_nodo]}: {t.disponible ? "disponible" : "caido"}</div>
                    <div className="detalle">{fechaHora(t.detectado_en)}</div>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </>
      )}
    </>
  );
}

export default function Pagina() {
  return (
    <Protegido>
      <PanelNodos />
    </Protegido>
  );
}
