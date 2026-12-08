"use client";

// Carga datos de la API para una ruta; ruta null = no cargar todavia. Con refrescoMs vuelve a
// pedirlos periodicamente. El estado solo se actualiza cuando llega la respuesta y se descarta
// si mientras tanto cambio la ruta o se desmonto el componente.
import { useCallback, useEffect, useState } from "react";
import { useSesion } from "./sesion";

interface Estado<T> {
  ruta: string | null;
  datos: T | null;
  error: string | null;
}

export function useDatos<T>(ruta: string | null, refrescoMs?: number) {
  const { api, usuario } = useSesion();
  const [estado, setEstado] = useState<Estado<T>>({ ruta: null, datos: null, error: null });
  const [cargando, setCargando] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!ruta || !usuario) return;
    let vigente = true;
    const traer = () => {
      api<T>(ruta)
        .then(
          (datos) => vigente && setEstado({ ruta, datos, error: null }),
          (e) => vigente && setEstado((previo) => ({
            // los datos de otra ruta no se muestran junto a un error de esta
            ruta, datos: previo.ruta === ruta ? previo.datos : null, error: e instanceof Error ? e.message : "Error inesperado",
          })),
        )
        .finally(() => vigente && setCargando(false));
    };
    traer();
    const intervalo = refrescoMs ? setInterval(traer, refrescoMs) : undefined;
    return () => {
      vigente = false;
      if (intervalo) clearInterval(intervalo);
    };
  }, [api, ruta, usuario, refrescoMs, version]);

  const recargar = useCallback(() => {
    setCargando(true);
    setVersion((v) => v + 1);
  }, []);

  // los datos anteriores se conservan mientras llega la nueva respuesta (sin parpadeo al paginar);
  // un error solo se muestra si corresponde a la ruta actual
  return { datos: estado.datos, error: estado.ruta === ruta ? estado.error : null, cargando, recargar };
}
