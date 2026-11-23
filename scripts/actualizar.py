"""Un solo comando para la corrida semanal: captura las fuentes, escribe el registro de cambios y extrae las
tablas de las circulares (solo las que cuadran).

    python scripts/actualizar.py

Lo corre .github/workflows/captura-semanal.yml cada lunes; después el flujo hace el commit «Captura AAAA-MM-DD».
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capturar, cambios, circulares  # noqa: E402

if __name__ == "__main__":
    capturar.main()
    cambios.main()
    circulares.main()   # P3: tablas de las circulares, aceptadas solo si cuadran con lo que declara el documento
