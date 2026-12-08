"""Generador determinista de datos de prueba de BoliviaDistribucion.

Semilla fija (2026): cada corrida produce exactamente los mismos datos, de modo
que las cifras del documento se pueden reproducir.

Convenciones heredadas del Avance 1:
  id_venta   = n_depto * 1.000.000 + correlativo
  id_detalle = id_venta * 10 + linea   (linea 1..9; aqui 1..4)
  id_almacen = n_depto * 10 + (1|2)
  id_cliente = n_depto * 100.000 + correlativo
Total de ventas: 52.000.
"""
from __future__ import annotations

import datetime as dt
import random
from decimal import Decimal, ROUND_HALF_UP

from comun import DEPARTAMENTOS, NUM_DEPTO

SEMILLA = 2026

VENTAS_POR_DEPTO = {"LP": 10000, "SC": 15000, "CB": 10000, "TJ": 4000, "CH": 3000,
                    "OR": 3500, "PO": 2500, "BE": 2500, "PA": 1500}
CLIENTES_POR_DEPTO = {"LP": 2000, "SC": 3000, "CB": 2000, "TJ": 800, "CH": 600,
                      "OR": 700, "PO": 500, "BE": 500, "PA": 300}
assert sum(VENTAS_POR_DEPTO.values()) == 52000

FECHA_INICIO = dt.datetime(2026, 1, 1)
FECHA_FIN = dt.datetime(2026, 11, 30, 23, 59, 59)
PROPORCION_CREDITO = 0.20
EMPLEADOS_POR_DEPTO = 15

# Catalogo generico (sin marcas reales): categoria -> ({articulo: [presentaciones]}, rango de precio Bs)
CATALOGO_BASE = {
    "Abarrotes": ({"Arroz grano largo": ["1 kg", "5 kg", "25 kg"], "Azucar blanca": ["1 kg", "5 kg", "46 kg"],
                   "Fideo tallarin": ["400 g", "1 kg", "5 kg"], "Harina de trigo": ["1 kg", "5 kg", "46 kg"],
                   "Aceite vegetal": ["900 ml", "2 l", "5 l"], "Sal yodada": ["500 g", "1 kg"],
                   "Quinua real": ["500 g", "1 kg", "5 kg"], "Lenteja": ["500 g", "1 kg"],
                   "Avena en hojuelas": ["400 g", "900 g"], "Maiz pipoca": ["500 g", "1 kg"],
                   "Chuno seleccionado": ["1 kg", "5 kg"], "Mani pelado": ["500 g", "1 kg"],
                   "Arveja seca": ["500 g", "1 kg"], "Frejol rojo": ["500 g", "1 kg"], "Sardina en lata": ["125 g", "425 g"],
                   "Atun en lata": ["170 g", "pack 3 u"], "Mermelada de frutilla": ["250 g", "500 g"], "Galleta de agua": ["paquete 6 u", "caja 24 u"]}, (6, 180)),
    "Bebidas": ({"Agua mineral": ["500 ml", "2 l", "6 l"], "Gaseosa sabor cola": ["500 ml", "2 l", "3 l"],
                 "Gaseosa sabor naranja": ["500 ml", "2 l"], "Jugo de durazno": ["1 l", "2 l"],
                 "Refresco de mocochinchi": ["500 ml", "1 l"], "Bebida isotonica": ["500 ml", "1 l"],
                 "Cafe molido": ["250 g", "500 g"], "Te de coca": ["caja 25 u", "caja 100 u"],
                 "Mate de manzanilla": ["caja 25 u", "caja 100 u"], "Chicha morada": ["1 l", "2 l"],
                 "Api morado instantaneo": ["500 g", "1 kg"], "Cocoa en polvo": ["200 g", "400 g"], "Jugo de naranja": ["1 l", "2 l"],
                 "Agua saborizada": ["600 ml", "2 l"]}, (4, 70)),
    "Lacteos": ({"Leche entera": ["946 ml", "1 l"], "Leche deslactosada": ["946 ml", "1 l"],
                 "Yogurt bebible": ["1 l", "2 l"], "Queso fresco": ["500 g", "1 kg"],
                 "Mantequilla": ["200 g", "500 g"], "Leche en polvo": ["400 g", "900 g"],
                 "Queso menonita": ["500 g", "1 kg"], "Dulce de leche": ["250 g", "500 g"],
                 "Crema de leche": ["200 ml", "1 l"], "Yogurt griego": ["150 g", "500 g"], "Leche saborizada": ["200 ml", "1 l"]}, (6, 90)),
    "Limpieza": ({"Detergente en polvo": ["500 g", "1 kg", "5 kg"], "Lavavajilla liquido": ["500 ml", "1 l"],
                  "Lavandina": ["1 l", "4 l"], "Jabon de ropa": ["pack 3 u", "pack 6 u"],
                  "Desinfectante de pisos": ["1 l", "4 l"], "Esponja multiuso": ["pack 3 u", "pack 6 u"],
                  "Escoba de plastico": ["1 u"], "Bolsas de basura": ["pack 10 u", "pack 30 u"],
                  "Suavizante de ropa": ["1 l", "3 l"], "Limpiavidrios": ["500 ml", "1 l"], "Trapeador de algodon": ["1 u"],
                  "Guantes de goma": ["talla M", "talla G"]}, (5, 95)),
    "Cuidado personal": ({"Jabon de tocador": ["90 g", "pack 3 u"], "Shampoo": ["400 ml", "750 ml"],
                          "Pasta dental": ["90 g", "pack 3 u"], "Papel higienico": ["pack 4 u", "pack 12 u", "pack 24 u"],
                          "Desodorante": ["150 ml"], "Toalla humeda": ["pack 50 u", "pack 100 u"],
                          "Crema corporal": ["200 ml", "400 ml"], "Panal desechable": ["talla M", "talla G"],
                          "Cepillo dental": ["1 u", "pack 3 u"], "Alcohol en gel": ["250 ml", "1 l"], "Protector solar": ["120 ml"],
                          "Acondicionador": ["400 ml", "750 ml"]}, (5, 140)),
    "Ferreteria": ({"Clavo de acero": ["caja 100 u", "1 kg"], "Tornillo para madera": ["caja 100 u", "caja 500 u"],
                    "Cinta aislante": ["1 u", "pack 5 u"], "Foco LED": ["9 W", "12 W", "18 W"],
                    "Cable electrico": ["rollo 10 m", "rollo 50 m"], "Candado de bronce": ["40 mm", "50 mm"],
                    "Pintura latex": ["1 galon", "4 galones"], "Martillo de una": ["16 oz"],
                    "Destornillador plano": ["1 u", "juego 6 u"], "Silicona transparente": ["280 ml"], "Extension electrica": ["3 m", "5 m"],
                    "Llave de paso": ["1/2 pulgada", "3/4 pulgada"], "Lija de agua": ["pack 10 u"]}, (8, 320)),
    "Papeleria": ({"Cuaderno espiral": ["100 h", "200 h"], "Boligrafo azul": ["1 u", "caja 12 u"],
                   "Hoja bond carta": ["paquete 500 h", "caja 5000 h"], "Marcador permanente": ["1 u", "caja 12 u"],
                   "Archivador de palanca": ["carta", "oficio"], "Cinta adhesiva": ["1 u", "pack 6 u"],
                   "Calculadora basica": ["1 u"], "Mochila escolar": ["1 u"],
                   "Lapiz negro": ["caja 12 u"], "Goma de borrar": ["1 u", "caja 24 u"], "Folder manila": ["paquete 25 u"],
                   "Pegamento en barra": ["21 g", "40 g"], "Regla de 30 cm": ["1 u"], "Tijera escolar": ["1 u"]}, (2, 180)),
    "Electrohogar": ({"Hervidor electrico": ["1,7 l"], "Licuadora": ["1,5 l", "2 l"], "Plancha a vapor": ["1 u"],
                      "Ventilador de pie": ["16 pulgadas"], "Arrocera": ["1 l", "1,8 l"], "Tostadora": ["2 rebanadas"],
                      "Estufa electrica": ["2 hornillas"], "Termo de acero": ["1 l"],
                      "Batidora de mano": ["1 u"], "Microondas": ["20 l", "28 l"], "Ducha electrica": ["5500 W"], "Olla arrocera": ["2,8 l"],
                      "Sandwichera": ["1 u"], "Cafetera de goteo": ["12 tazas"]}, (90, 650)),
}

NOMBRES = ["Juan", "Maria", "Carlos", "Ana", "Luis", "Rosa", "Jorge", "Carmen", "Pedro", "Lucia",
           "Miguel", "Elena", "Jose", "Patricia", "Fernando", "Silvia", "Ricardo", "Gabriela",
           "Marco", "Daniela", "Alvaro", "Veronica", "Hugo", "Claudia", "Rene", "Ximena",
           "Wilfredo", "Roxana", "Edwin", "Nelly"]
APELLIDOS = ["Mamani", "Quispe", "Flores", "Choque", "Condori", "Gutierrez", "Vargas", "Rojas",
             "Fernandez", "Lopez", "Garcia", "Mendoza", "Torrez", "Aguilar", "Copa", "Huanca",
             "Rodriguez", "Sanchez", "Medina", "Arce", "Cruz", "Rivera", "Salazar", "Justiniano",
             "Suarez", "Velasco", "Zambrana", "Paz", "Ortiz", "Calle"]
RUBROS = ["Comercial", "Distribuidora", "Minimarket", "Tienda", "Almacen", "Importadora", "Bazar"]
SOCIEDADES = ["S.R.L.", "Ltda.", "S.A.", ""]
CALLES = ["Av. 6 de Agosto", "Av. Bolivar", "Calle Sucre", "Av. Busch", "Calle Junin", "Av. America",
          "Calle Ayacucho", "Av. Blanco Galindo", "Calle Potosi", "Av. Banzer", "Calle Bolivar",
          "Av. Heroinas", "Calle Comercio", "Av. Ejercito", "Calle Santa Cruz", "Av. Libertad"]
ZONAS = ["Centro", "Norte", "Sur", "Este", "Oeste", "Villa Fatima", "Equipetrol", "Queru Queru",
         "San Roque", "Las Panosas", "Mercado Campesino", "Pampa de la Isla"]


def bs(valor: float | Decimal) -> Decimal:
    return Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def ean13(prefijo: str, cuerpo: int) -> str:
    """Codigo EAN-13 con prefijo 777 (Bolivia) y digito verificador correcto."""
    base = f"{prefijo}{cuerpo:09d}"
    suma = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(base))
    return base + str((10 - suma % 10) % 10)


def fecha_aleatoria(rnd: random.Random) -> dt.datetime:
    dias = (FECHA_FIN.date() - FECHA_INICIO.date()).days
    dia = FECHA_INICIO + dt.timedelta(days=rnd.randint(0, dias))
    # horario comercial 08:00 a 20:59
    return dia.replace(hour=rnd.randint(8, 20), minute=rnd.randint(0, 59), second=rnd.randint(0, 59))


def generar() -> dict:
    rnd = random.Random(SEMILLA)
    capital = {d[0]: d[3] for d in DEPARTAMENTOS}

    # ---------------- productos (replica total) ----------------
    productos = []
    candidatos = []
    for categoria, (articulos, rango) in CATALOGO_BASE.items():
        for art, presentaciones in articulos.items():
            for pres in presentaciones:
                candidatos.append((categoria, f"{art} {pres}", rango))
    assert len(candidatos) >= 200, len(candidatos)
    rnd.shuffle(candidatos)
    candidatos = sorted(candidatos[:200], key=lambda c: (c[0], c[1]))
    for i, (categoria, nombre, (pmin, pmax)) in enumerate(candidatos, start=1):
        precio = bs(rnd.uniform(pmin, pmax))
        productos.append((i, ean13("777", 100000 + i), nombre,
                          f"{nombre} - categoria {categoria.lower()}", precio, categoria))
    precio_de = {p[0]: p[4] for p in productos}

    # ---------------- clientes (FC1 por depto) y financiero (FC2 en N1) ----------------
    clientes, financiero = [], []
    clientes_de: dict[str, list[int]] = {}
    estado_fin: dict[int, str] = {}
    nits = set()
    for dep, cant in CLIENTES_POR_DEPTO.items():
        n = NUM_DEPTO[dep]
        ids = []
        for k in range(1, cant + 1):
            idc = n * 100000 + k
            es_empresa = rnd.random() < 0.25
            while True:
                nit = str(rnd.randint(1000000000, 9999999999)) if es_empresa else str(rnd.randint(1000000, 14999999))
                if nit not in nits:
                    nits.add(nit)
                    break
            if es_empresa:
                razon = f"{rnd.choice(RUBROS)} {rnd.choice(APELLIDOS)} {rnd.choice(SOCIEDADES)}".strip()
            else:
                razon = f"{rnd.choice(NOMBRES)} {rnd.choice(APELLIDOS)} {rnd.choice(APELLIDOS)}"
            telefono = f"{rnd.choice('67')}{rnd.randint(0, 9999999):07d}"
            direccion = f"{rnd.choice(CALLES)} Nro {rnd.randint(1, 2500)}, Zona {rnd.choice(ZONAS)}, {capital[dep]}"
            clientes.append((idc, nit, razon, telefono, direccion, dep))
            ids.append(idc)
            estado_fin[idc] = rnd.choices(["ACTIVO", "SUSPENDIDO", "BLOQUEADO"], [92, 5, 3])[0]
        clientes_de[dep] = ids

    # ---------------- almacenes e inventario ----------------
    almacenes, inventario = [], []
    for dep, n, nombre, cap, _nodo in DEPARTAMENTOS:
        for sufijo, tipo in ((1, "Central"), (2, "Zona Norte")):
            ida = n * 10 + sufijo
            almacenes.append((ida, f"Almacen {tipo} {cap}", dep,
                              f"{rnd.choice(CALLES)} Nro {rnd.randint(1, 3000)}, {cap}"))
            for idp, *_ in productos:
                inventario.append((ida, idp, rnd.randint(40, 600), rnd.randint(5, 30)))

    # ---------------- ventas y detalle ----------------
    ventas, detalles = [], []
    cargos: list[tuple] = []           # (id_cliente, fecha, monto, id_venta, depto)
    for dep, cant in VENTAS_POR_DEPTO.items():
        n = NUM_DEPTO[dep]
        activos = [c for c in clientes_de[dep] if estado_fin[c] == "ACTIVO"]
        fechas = sorted(fecha_aleatoria(rnd) for _ in range(cant))
        for corr, fecha in enumerate(fechas, start=1):
            idv = n * 1000000 + corr
            credito = rnd.random() < PROPORCION_CREDITO
            idc = rnd.choice(activos if credito else clientes_de[dep])
            idemp = n * 1000 + rnd.randint(1, EMPLEADOS_POR_DEPTO)
            nlineas = rnd.choices([1, 2, 3, 4], [35, 30, 22, 13])[0]
            total = Decimal("0.00")
            for linea, idp in enumerate(rnd.sample(range(1, len(productos) + 1), nlineas), start=1):
                cantidad = rnd.choices([1, 2, 3, 4, 5, 6, 8, 10, 12], [30, 22, 14, 10, 8, 6, 4, 3, 3])[0]
                precio = precio_de[idp]
                subtotal = bs(precio * cantidad)
                total += subtotal
                detalles.append((idv * 10 + linea, idv, idp, cantidad, precio, subtotal))
            ventas.append((idv, fecha, dep, idc, idemp, total,
                           "CREDITO" if credito else "CONTADO", "REGISTRADA"))
            if credito:
                cargos.append((idc, fecha, total, idv, dep))

    # ---------------- movimientos de credito (N1) ----------------
    movimientos = []
    saldo: dict[int, Decimal] = {}
    for idc, fecha, monto, idv, dep in cargos:
        movimientos.append((idc, fecha, "CARGO", monto, idv, dep, f"Venta a credito {idv}"))
        saldo[idc] = saldo.get(idc, Decimal("0.00")) + monto
        if rnd.random() < 0.80:
            fecha_abono = fecha + dt.timedelta(days=rnd.randint(5, 60), hours=rnd.randint(0, 6))
            if fecha_abono <= FECHA_FIN:
                movimientos.append((idc, fecha_abono, "ABONO", monto, idv, dep, f"Pago de venta {idv}"))
                saldo[idc] -= monto
    movimientos.sort(key=lambda m: m[1])

    for idc, *_ in clientes:
        s = saldo.get(idc, Decimal("0.00"))
        base = Decimal(rnd.choice([3000, 5000, 10000, 20000, 50000]))
        minimo = (s * Decimal("1.25") / 1000).to_integral_value(rounding="ROUND_CEILING") * 1000
        limite = max(base, minimo)
        calif = rnd.choices("ABCD", [40, 35, 18, 7])[0]
        financiero.append((idc, bs(limite), bs(s), calif, estado_fin[idc]))

    return {
        "productos": productos, "clientes": clientes, "financiero": financiero,
        "almacenes": almacenes, "inventario": inventario, "ventas": ventas,
        "detalles": detalles, "movimientos": movimientos,
    }


if __name__ == "__main__":
    d = generar()
    for k, v in d.items():
        print(f"{k:12s} {len(v):>8,d}".replace(",", "."))
