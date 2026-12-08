"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { Aviso } from "@/componentes/Basicos";
import { Iconos, LogoNodos } from "@/componentes/Iconos";
import { useSesion } from "@/lib/sesion";

export default function PaginaAcceso() {
  const { ingresar, usuario, listo } = useSesion();
  const router = useRouter();
  const [nombre, setNombre] = useState("");
  const [clave, setClave] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    if (listo && usuario) router.replace("/");
  }, [listo, usuario, router]);

  async function enviar(e: FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setError(null);
    try {
      await ingresar(nombre.trim().toLowerCase(), clave);
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo iniciar sesión");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="acceso-pantalla">
      <section className="acceso-marca" aria-label="BoliviaDistribución">
        <div className="franja-bandera" aria-hidden="true"><span /><span /><span /></div>
        <div className="acceso-empresa">
          <LogoNodos tam={44} />
          <div>
            <strong>BoliviaDistribución S.A.</strong>
            <span>Logística y consumo masivo</span>
          </div>
        </div>
        <div>
          <h1>Una base de datos, seis sedes, nueve departamentos.</h1>
          <p>
            Cada sede registra sus ventas e inventario en su propio nodo y sigue operando aunque otra se
            desconecte. Las consultas nacionales y los traspasos entre departamentos usan transparencia y
            compromiso en dos fases (2PC).
          </p>
          <div className="acceso-datos">
            <div><strong>6</strong><span>nodos PostgreSQL</span></div>
            <div><strong>9</strong><span>departamentos</span></div>
            <div><strong>2PC</strong><span>traspasos atómicos</span></div>
          </div>
        </div>
        <p className="acceso-pie">UAGRM · FICCT · INF212 Bases de Datos II · Empresa ficticia con fines académicos</p>
      </section>

      <section className="acceso-formulario">
        <div className="acceso-caja">
          <h2>Iniciar sesión</h2>
          <p className="suave">Personal de las sedes. Use el usuario y la contraseña que le entregó el administrador.</p>
          {error && <Aviso tipo="error">{error}</Aviso>}
          <form onSubmit={enviar} className="pila">
            <div className="campo">
              <label htmlFor="usuario">Usuario</label>
              <input id="usuario" autoComplete="username" autoCapitalize="none" spellCheck={false} value={nombre}
                     onChange={(e) => setNombre(e.target.value)} required minLength={3} maxLength={40} />
            </div>
            <div className="campo">
              <label htmlFor="clave">Contraseña</label>
              <input id="clave" type="password" autoComplete="current-password" value={clave}
                     onChange={(e) => setClave(e.target.value)} required minLength={6} maxLength={72} />
            </div>
            <button className="btn" type="submit" disabled={enviando || !nombre || !clave}>
              {Iconos.candado(16)} {enviando ? "Ingresando..." : "Ingresar"}
            </button>
          </form>
          <p className="suave espaciado-arriba">
            Cada usuario tiene su propia contraseña. Tras 10 intentos fallidos en un minuto el acceso se bloquea
            temporalmente.
          </p>
        </div>
      </section>
    </div>
  );
}
