"""Levanta todo (API + WebSocket + Web App compilada) en un solo proceso.

    uv run kipubim-serve                 # http://0.0.0.0:8000 (accesible desde la red local)
    uv run kipubim-serve --port 9000

Escucha en 0.0.0.0 para que el plugin de Revit/AutoCAD, en otra máquina de la misma red,
pueda conectarse. En la demo basta con una laptop: Windows con Revit + este servidor.
"""

from __future__ import annotations

import argparse


def main() -> None:
    import uvicorn

    p = argparse.ArgumentParser(description="KipuBIM 5D — servidor de la demo")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true")
    args = p.parse_args()
    uvicorn.run("kipubim.interfaces.api:app", host=args.host, port=args.port, reload=args.reload)
