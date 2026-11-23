"""Un solo comando para la corrida semanal: captura las fuentes y escribe el registro de cambios.

    python scripts/actualizar.py

Lo corre .github/workflows/captura-semanal.yml cada lunes; después el flujo hace el commit «Captura AAAA-MM-DD».
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capturar, cambios  # noqa: E402

if __name__ == "__main__":
    capturar.main()
    cambios.main()
