"""Topologia del SGBDD: que nodo es dueno de cada departamento y almacen."""
from __future__ import annotations

NODOS = {
    1: {"sede": "La Paz", "deptos": ["LP"]},
    2: {"sede": "Santa Cruz", "deptos": ["SC"]},
    3: {"sede": "Cochabamba", "deptos": ["CB"]},
    4: {"sede": "Tarija", "deptos": ["TJ", "CH"]},
    5: {"sede": "Oruro", "deptos": ["OR", "PO"]},
    6: {"sede": "Beni", "deptos": ["BE", "PA"]},
}
DEPARTAMENTOS = {"LP": 1, "SC": 2, "CB": 3, "TJ": 4, "CH": 5, "OR": 6, "PO": 7, "BE": 8, "PA": 9}
NOMBRE_DEPTO = {"LP": "La Paz", "SC": "Santa Cruz", "CB": "Cochabamba", "TJ": "Tarija", "CH": "Chuquisaca",
                "OR": "Oruro", "PO": "Potosi", "BE": "Beni", "PA": "Pando"}
NODO_DE_DEPTO = {d: n for n, info in NODOS.items() for d in info["deptos"]}
DEPTO_DE_NUMERO = {v: k for k, v in DEPARTAMENTOS.items()}


def nodo_de_depto(depto: str) -> int:
    return NODO_DE_DEPTO[depto]


def depto_de_venta(id_venta: int) -> str | None:
    return DEPTO_DE_NUMERO.get(id_venta // 1_000_000)


def depto_de_almacen(id_almacen: int) -> str | None:
    if id_almacen % 10 not in (1, 2):
        return None
    return DEPTO_DE_NUMERO.get(id_almacen // 10)


def depto_de_cliente(id_cliente: int) -> str | None:
    return DEPTO_DE_NUMERO.get(id_cliente // 100_000)
