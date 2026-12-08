// Cliente de la API de BoliviaDistribucion (FastAPI). Todas las llamadas pasan por aqui.
export const URL_API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ErrorApi extends Error {
  constructor(public estado: number, mensaje: string, public datos?: unknown) {
    super(mensaje);
  }
}

type Metodo = "GET" | "POST" | "PUT";

interface ErrorValidacion {
  loc?: (string | number)[];
  msg?: string;
}

function mensajeDeError(estado: number, datos: unknown): string {
  const detalle = (datos as { detail?: unknown } | null)?.detail;
  if (typeof detalle === "string") return detalle;
  if (Array.isArray(detalle)) {
    const partes = (detalle as ErrorValidacion[]).map((e) => {
      const campo = (e.loc ?? []).filter((x) => x !== "body").join(".");
      return campo ? `${campo}: ${e.msg}` : e.msg;
    });
    return `Datos invalidos. ${partes.join("; ")}`;
  }
  return `Error ${estado}`;
}

export async function pedir<T>(
  ruta: string,
  opciones: { metodo?: Metodo; cuerpo?: unknown; token?: string | null } = {},
): Promise<T> {
  const cabeceras: Record<string, string> = {};
  if (opciones.cuerpo !== undefined) cabeceras["Content-Type"] = "application/json";
  if (opciones.token) cabeceras["Authorization"] = `Bearer ${opciones.token}`;
  let respuesta: Response;
  try {
    respuesta = await fetch(URL_API + ruta, {
      method: opciones.metodo ?? "GET",
      headers: cabeceras,
      body: opciones.cuerpo !== undefined ? JSON.stringify(opciones.cuerpo) : undefined,
      cache: "no-store",
    });
  } catch {
    throw new ErrorApi(0, "No se pudo contactar la API. Verifique que este en ejecucion.");
  }
  const texto = await respuesta.text();
  let datos: unknown = null;
  try {
    datos = texto ? JSON.parse(texto) : null;
  } catch {
    datos = null;
  }
  if (!respuesta.ok) throw new ErrorApi(respuesta.status, mensajeDeError(respuesta.status, datos), datos);
  return datos as T;
}
