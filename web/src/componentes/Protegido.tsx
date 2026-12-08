"use client";

// Muestra la pagina solo con sesion iniciada (y, si se indica, con uno de los roles permitidos).
import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { useSesion } from "@/lib/sesion";
import { Aviso } from "./Basicos";

export default function Protegido({ roles, children }: { roles?: string[]; children: ReactNode }) {
  const { listo, usuario } = useSesion();
  const router = useRouter();

  useEffect(() => {
    if (listo && !usuario) router.replace("/login");
  }, [listo, usuario, router]);

  if (!listo || !usuario) return <p className="cargando">Cargando...</p>;
  if (roles && !roles.includes(usuario.rol)) {
    return <Aviso tipo="error">Su rol no tiene acceso a esta sección.</Aviso>;
  }
  return <>{children}</>;
}
