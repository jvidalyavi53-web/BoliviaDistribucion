"""Pruebas de integracion de la API (Fase 4) contra el cluster real; guarda la salida como evidencia."""
from __future__ import annotations

import io
import os
import subprocess
import sys

from comun import DIR_EVIDENCIAS, RAIZ, ahora


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-m", "pytest", "-v", "-p", "no:cacheprovider", "-W",
                        "ignore::DeprecationWarning"], cwd=RAIZ / "api", capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=entorno)
    salida = r.stdout + r.stderr
    print(salida)
    destino = DIR_EVIDENCIAS / "fase4" / "01_pruebas_api.txt"
    destino.parent.mkdir(parents=True, exist_ok=True)
    encabezado = ("=" * 78 + "\nPRUEBAS DE INTEGRACION DE LA API (FASE 4)\n"
                  f"Fecha de ejecucion: {ahora()}\n"
                  "Cluster real de 6 nodos; usuarios de demostracion (api/crear_usuarios.py).\n" + "=" * 78 + "\n")
    pie = "-" * 78 + "\nRESULTADO: " + ("TODAS LAS PRUEBAS PASARON" if r.returncode == 0 else "HAY PRUEBAS FALLIDAS") + "\n"
    destino.write_bytes((encabezado + salida.replace("\r\n", "\n") + pie).encode("utf-8"))
    print(f"Evidencia guardada en {destino.relative_to(RAIZ)}")
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
