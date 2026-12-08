"use client";

// Sesion del usuario: token JWT de la API guardado en sessionStorage (se borra al cerrar la pestana).
// sessionStorage se lee como almacen externo (useSyncExternalStore): en el servidor no existe y la
// pagina se hidrata sin sesion; en el navegador se toma el valor guardado.
import { createContext, useCallback, useContext, useMemo, useSyncExternalStore, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { ErrorApi, pedir } from "./api";

export interface Usuario {
  usuario: string;
  nombre: string;
  rol: string;
  departamento: string | null;
  id_empleado: number;
}

interface Sesion {
  listo: boolean;
  usuario: Usuario | null;
  ingresar: (usuario: string, clave: string) => Promise<void>;
  salir: () => void;
  api: <T>(ruta: string, opciones?: { metodo?: "GET" | "POST" | "PUT"; cuerpo?: unknown }) => Promise<T>;
}

interface Guardada {
  token: string;
  usuario: Usuario;
}

const CLAVE = "boliviadistribucion.sesion";
const ContextoSesion = createContext<Sesion | null>(null);
const oyentes = new Set<() => void>();

function suscribir(oyente: () => void) {
  oyentes.add(oyente);
  window.addEventListener("storage", oyente);
  return () => {
    oyentes.delete(oyente);
    window.removeEventListener("storage", oyente);
  };
}

function leerGuardada(): string | null {
  return sessionStorage.getItem(CLAVE);
}

function sinNavegador(): undefined {
  return undefined;
}

function guardar(valor: Guardada | null) {
  if (valor) sessionStorage.setItem(CLAVE, JSON.stringify(valor));
  else sessionStorage.removeItem(CLAVE);
  oyentes.forEach((o) => o());
}

function interpretar(crudo: string | null | undefined): Guardada | null {
  if (!crudo) return null;
  try {
    const s = JSON.parse(crudo) as Guardada;
    return s.token && s.usuario ? s : null;
  } catch {
    return null;
  }
}

export function ProveedorSesion({ children }: { children: ReactNode }) {
  const router = useRouter();
  // undefined = todavia en el servidor o hidratando; null = sin sesion
  const crudo = useSyncExternalStore<string | null | undefined>(suscribir, leerGuardada, sinNavegador);
  const sesion = useMemo(() => interpretar(crudo), [crudo]);
  const listo = crudo !== undefined;
  const token = sesion?.token ?? null;
  const usuario = sesion?.usuario ?? null;

  const salir = useCallback(() => {
    guardar(null);
    router.replace("/login");
  }, [router]);

  const ingresar = useCallback(async (u: string, clave: string) => {
    const r = await pedir<Guardada>("/api/auth/login", { metodo: "POST", cuerpo: { usuario: u, clave } });
    guardar({ token: r.token, usuario: r.usuario });
  }, []);

  const api = useCallback(
    async <T,>(ruta: string, opciones: { metodo?: "GET" | "POST" | "PUT"; cuerpo?: unknown } = {}) => {
      try {
        return await pedir<T>(ruta, { ...opciones, token });
      } catch (e) {
        if (e instanceof ErrorApi && e.estado === 401) salir();
        throw e;
      }
    },
    [token, salir],
  );

  const valor = useMemo(() => ({ listo, usuario, ingresar, salir, api }), [listo, usuario, ingresar, salir, api]);
  return <ContextoSesion.Provider value={valor}>{children}</ContextoSesion.Provider>;
}

export function useSesion(): Sesion {
  const s = useContext(ContextoSesion);
  if (!s) throw new Error("useSesion fuera de ProveedorSesion");
  return s;
}
