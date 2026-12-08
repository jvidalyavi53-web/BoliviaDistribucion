// Topologia y formatos compartidos (convenciones del Avance 1: codigos de departamento e ids por rangos).
export interface Departamento {
  codigo: string;
  numero: number;
  nombre: string;
  capital: string;
  nodo: number;
}

export const DEPARTAMENTOS: Departamento[] = [
  { codigo: "LP", numero: 1, nombre: "La Paz", capital: "La Paz", nodo: 1 },
  { codigo: "SC", numero: 2, nombre: "Santa Cruz", capital: "Santa Cruz de la Sierra", nodo: 2 },
  { codigo: "CB", numero: 3, nombre: "Cochabamba", capital: "Cochabamba", nodo: 3 },
  { codigo: "TJ", numero: 4, nombre: "Tarija", capital: "Tarija", nodo: 4 },
  { codigo: "CH", numero: 5, nombre: "Chuquisaca", capital: "Sucre", nodo: 4 },
  { codigo: "OR", numero: 6, nombre: "Oruro", capital: "Oruro", nodo: 5 },
  { codigo: "PO", numero: 7, nombre: "Potosí", capital: "Potosí", nodo: 5 },
  { codigo: "BE", numero: 8, nombre: "Beni", capital: "Trinidad", nodo: 6 },
  { codigo: "PA", numero: 9, nombre: "Pando", capital: "Cobija", nodo: 6 },
];

export const SEDES: Record<number, string> = {
  1: "La Paz", 2: "Santa Cruz", 3: "Cochabamba", 4: "Tarija", 5: "Oruro", 6: "Beni",
};

export const ROLES: Record<string, string> = {
  admin: "Administrador",
  gerente_nacional: "Gerencia nacional",
  auditor: "Auditoría",
  jefe_sucursal: "Jefe de sucursal",
  vendedor: "Vendedor",
};

export const ROLES_NACIONALES = ["admin", "gerente_nacional", "auditor"];
export const ROLES_FINANCIEROS = ["admin", "gerente_nacional", "auditor"];

export function departamento(codigo: string | null | undefined): Departamento | undefined {
  return DEPARTAMENTOS.find((d) => d.codigo === codigo);
}

// id_almacen = numero_depto * 10 + (1 | 2); nombres iguales a los de la carga (scripts/generar_datos.py)
export const ALMACENES = DEPARTAMENTOS.flatMap((d) => [
  { id: d.numero * 10 + 1, departamento: d.codigo, nombre: `Almacen Central ${d.capital}`, nodo: d.nodo },
  { id: d.numero * 10 + 2, departamento: d.codigo, nombre: `Almacen Zona Norte ${d.capital}`, nodo: d.nodo },
]);

export function etiquetaAlmacen(id: number): string {
  const a = ALMACENES.find((x) => x.id === id);
  return a ? `${id} - ${a.nombre}` : String(id);
}

const formatoBs = new Intl.NumberFormat("es-BO", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const formatoEntero = new Intl.NumberFormat("es-BO");

export function bs(valor: number | string | null | undefined): string {
  if (valor === null || valor === undefined) return "-";
  return `Bs ${formatoBs.format(Number(valor))}`;
}

export function entero(valor: number | string | null | undefined): string {
  if (valor === null || valor === undefined) return "-";
  return formatoEntero.format(Number(valor));
}

export function fechaHora(valor: string | null | undefined): string {
  if (!valor) return "-";
  const f = new Date(valor);
  return Number.isNaN(f.getTime()) ? valor : f.toLocaleString("es-BO");
}

export function horaPrecisa(valor: string): string {
  const f = new Date(valor);
  return Number.isNaN(f.getTime())
    ? valor
    : `${f.toLocaleTimeString("es-BO", { hour12: false })}.${String(f.getMilliseconds()).padStart(3, "0")}`;
}

// Clase visual de un estado de negocio o de un nodo
export function claseEstado(estado: string | null | undefined): string {
  if (!estado) return "";
  if (["COMPLETADO", "REGISTRADA", "DISPONIBLE", "ACTIVO"].includes(estado)) return "exito";
  if (["ABORTADO", "RECHAZADA_CREDITO", "RECHAZADO", "NO DISPONIBLE", "BLOQUEADO"].includes(estado)) return "error";
  return "aviso";
}
