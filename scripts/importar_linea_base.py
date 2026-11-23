"""Línea base del historial: las copias que la cadena del Radar descargó el 8 de octubre de 2026.

El historial arranca con la última versión oficial que el Radar ya tenía guardada (con su fecha de descarga y la fecha
de actualización del portal), para que la primera captura semanal ya muestre cambios reales y no solo una foto.
Se usan las mismas funciones de normalización que la captura semanal, así que no aparecen diferencias de formato.

Uso (una sola vez, con la carpeta data/raw del Radar):
    python scripts/importar_linea_base.py RUTA/data/raw
"""
import csv, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capturar as K  # noqa: E402


def main(raw):
    raw = Path(raw)
    origen = json.loads((raw / "otras/pmv_precio_maximo_venta.csv.origen.json").read_text(encoding="utf-8"))
    filas = K.normalizar_pmv((raw / "otras/pmv_precio_maximo_venta.csv").read_text(encoding="utf-8"))
    sha = K.escribir_csv(K.F / "pmv" / "pmv.csv", K.CAMPOS_PMV, filas)
    K.escribir_json(K.F / "pmv" / "meta.json", dict(dataset=origen["socrata"], nombre_portal=origen["nombre_portal"],
                    actualizado_portal=origen["actualizado_portal"], columnas_portal=origen["columnas_portal"],
                    filas=len(filas), sha256_normalizado=sha))
    sis = json.loads((raw / "sismed/_catalogo.json").read_text(encoding="utf-8"))
    K.escribir_csv(K.F / "sismed" / "catalogo.csv", K.CAMPOS_SISMED, K.normalizar_catalogo_sismed(sis))
    cat = {}
    for c in json.loads((raw / "circulares/_catalogo.json").read_text(encoding="utf-8")):
        enlace = c.get("url_texto") or ((c.get("documentos") or [{}])[0].get("url", ""))
        cat[(c["anio"], c["numero"])] = dict(anio=c["anio"], numero=c["numero"], titulo=c.get("titulo", ""),
                                             derogada="sí" if c.get("derogada") else "no", enlace=enlace)
    K.escribir_csv(K.F / "circulares" / "catalogo.csv", K.CAMPOS_CIRC, [cat[k] for k in sorted(cat)])
    K.escribir_json(K.F / "estado.json", dict(
        ultima_captura=origen["descargado"], captura_anterior=None,
        nota="Línea base: copias que la cadena del Radar descargó el 2026-10-08 (data/raw). Sin documentos PDF ni consulta pública.",
        fuentes={"pmv": dict(estado="ok", detalle=f"{len(filas)} filas", consultado=origen["descargado"]),
                 "sismed": dict(estado="ok", detalle=f"{len(sis)} archivos", consultado=origen["descargado"]),
                 "circulares": dict(estado="ok", detalle=f"{len(cat)} circulares", consultado=origen["descargado"])}))
    print(len(filas), "filas de precio máximo,", len(sis), "archivos SISMED,", len(cat), "circulares")


if __name__ == "__main__":
    main(sys.argv[1])
