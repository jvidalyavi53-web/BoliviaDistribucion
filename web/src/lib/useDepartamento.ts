"use client";

// Departamento sobre el que trabaja una pagina: los roles nacionales lo eligen; los demas usan el suyo.
import { useState } from "react";
import { ROLES_NACIONALES } from "./dominio";
import { useSesion } from "./sesion";

export function useDepartamentoTrabajo() {
  const { usuario } = useSesion();
  const nacional = usuario ? ROLES_NACIONALES.includes(usuario.rol) : false;
  const [elegido, setElegido] = useState(usuario?.departamento ?? "LP");
  return { depto: nacional ? elegido : (usuario?.departamento ?? "LP"), setDepto: setElegido, nacional };
}
