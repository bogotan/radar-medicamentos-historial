"""P3 · Tablas de precios de las circulares de la CNPMDM, extraídas del PDF y aceptadas solo si cuadran.

Regla: una tabla extraída se publica solo si su número de filas cuadra con lo que el propio documento declara. Lo que
no cuadra, o lo que el documento no declara, no se publica: queda en circulares/pendientes.csv con el motivo.
Cada tabla guarda su prueba de cuadre en circulares/pruebas_de_cuadre.json (lo declarado, lo extraído, de dónde sale
la declaración y la huella SHA-256 del PDF leído).

Qué declara cada documento:
  Circular 22 de 2026  en los considerandos: «fueron incorporados N mercados relevantes y M submercados, listados en el
                       Artículo 1» y «N mercados relevantes y M submercados, listados en el Artículo 2». El artículo 3
                       no trae un total declarado.
  Circular 13 de 2022  cada tabla numera sus filas (columna «No.» del 1 al último): el último consecutivo es el total
                       que declara la tabla; se exige leer todos los consecutivos, cada uno con CUM y precio.

Salida: circulares/<circular>/<tabla>.csv (solo las aceptadas), circulares/pruebas_de_cuadre.json, circulares/pendientes.csv
Uso:    python scripts/circulares.py
"""
import csv, hashlib, io, json, re, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PDF = RAIZ / "fuentes/circulares/pdf"
OUT = RAIZ / "circulares"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def pesos(t):
    """'$ 1.813.380,00' · '$2,621,67' (OCR) → '1813380.00'. Los dos últimos dígitos son centavos."""
    d = re.sub(r"[^\d,.]", "", (t or "").split("$")[-1])
    m = re.fullmatch(r"(.*?)[,.](\d{2})", d)
    if not m or not re.sub(r"\D", "", m.group(1)):
        return ""
    return f"{int(re.sub(r'[^0-9]', '', m.group(1)))}.{m.group(2)}"


def texto_plano(pdf):
    return re.sub(r"\s+", " ", " ".join((p.extract_text() or "") for p in pdf.pages))


# ───────────────────────── Circular 22 de 2026 ─────────────────────────

def filas_c22(pdf):
    """Filas de los artículos 1, 2 y 3. Cada fila arranca con su ID MR (cuatro dígitos) en la columna izquierda."""
    filas, art = [], None
    for ip, p in enumerate(pdf.pages, 1):
        ws = p.extract_words()
        marcas = []
        for w in ws:
            if re.fullmatch(r"Art[íi]culo", w["text"]):
                sig = sorted([x for x in ws if abs(x["top"] - w["top"]) < 3 and x["x0"] > w["x0"]], key=lambda x: x["x0"])
                if sig and re.fullmatch(r"\d\.", sig[0]["text"]):
                    marcas.append((w["top"], int(sig[0]["text"][0])))
        anclas = sorted([w for w in ws if w["x0"] < 118 and re.fullmatch(r"\d{4}", w["text"])], key=lambda w: w["top"])
        for k, a in enumerate(anclas):
            actual = art
            for y, n in sorted(marcas):
                if y < a["top"]:
                    actual = n
            if actual not in (1, 2, 3):
                continue
            y0, y1 = a["top"] - 6, (anclas[k + 1]["top"] - 6 if k + 1 < len(anclas) else a["top"] + 20)
            b = [w for w in ws if y0 <= w["top"] < y1 and w is not a]
            sub = [w["text"] for w in b if 180 < w["x0"] < 300 and re.fullmatch(a["text"] + r"[a-z0-9]{1,2}", w["text"])]
            precios = []
            for d in sorted([w for w in b if w["text"].startswith("$")], key=lambda w: w["x0"]):
                t = d["text"]
                if t == "$":
                    sig = sorted([w for w in b if abs(w["top"] - d["top"]) < 4 and w["x0"] > d["x1"] - 1], key=lambda w: w["x0"])
                    t = "$" + (sig[0]["text"] if sig else "")
                precios.append(pesos(t))
            filas.append(dict(articulo=actual, pagina=ip, id_mr=a["text"], id_submercado=sub[0] if sub else "",
                              pmv_institucional=precios[0] if precios else "",
                              pmv_comercial=precios[1] if len(precios) > 1 else ""))
        for _, n in sorted(marcas):
            art = n
    return filas


def cuadre_c22(pdf):
    texto = texto_plano(pdf)
    filas = filas_c22(pdf)
    out = []
    for art in (1, 2, 3):
        fs = [f for f in filas if f["articulo"] == art]
        sin_sub = sum(1 for f in fs if not f["id_submercado"])
        con_sub = len(fs) - sin_sub
        sin_precio = sum(1 for f in fs if not f["pmv_institucional"])
        m = re.search(r"(\d+)\s+mercados relevantes y (\d+)\s+submercados,\s+listados en el Art[íi]culo " + str(art), texto)
        prueba = dict(circular="Circular 22 de 2026", tabla=f"articulo_{art}", filas_extraidas=len(fs),
                      mercados_sin_submercado=sin_sub, filas_de_submercado=con_sub, filas_sin_precio=sin_precio)
        if not m:
            prueba.update(declarado=None, fuente_declaracion=None, cuadra=False,
                          motivo="El documento no declara cuántos mercados o submercados lista este artículo: no hay contra qué cuadrar.")
        else:
            dm, ds = int(m.group(1)), int(m.group(2))
            ok = sin_sub == dm and con_sub == ds and sin_precio == 0
            prueba.update(declarado=dict(mercados_relevantes=dm, submercados=ds), fuente_declaracion=m.group(0), cuadra=ok,
                          motivo="Cuadra: mercados sin submercado y filas de submercado iguales a lo declarado, todas con precio." if ok else
                          f"No cuadra: se extrajeron {sin_sub} mercados y {con_sub} filas de submercado ({sin_precio} sin precio); el documento declara {dm} y {ds}.")
        out.append((prueba, fs))
    return out


# ───────────────────────── Circular 13 de 2022 ─────────────────────────

def filas_c13(pdf):
    """Mismo método que scripts/fuentes/circulares/parsear_circulares.py del Radar: cada fila arranca con su consecutivo a
    la izquierda; el CUM está partido en dos líneas (expediente- / consecutivo) y el precio sigue al signo $."""
    filas = []
    for ip, p in enumerate(pdf.pages, start=1):
        if not 4 <= ip <= 214:
            continue
        tabla = "articulo_3" if ip < 52 else "articulo_4"
        ws = [w for w in p.extract_words() if 125 < w["top"] < p.height - 40]
        anclas = sorted([w for w in ws if w["x0"] < 100 and re.fullmatch(r"\d{1,5}", w["text"])], key=lambda w: w["top"])
        for k, a in enumerate(anclas):
            y0 = a["top"] - 9
            y1 = anclas[k + 1]["top"] - 9 if k + 1 < len(anclas) else a["top"] + 14
            b = [w for w in ws if y0 <= w["top"] < y1 and w is not a]
            exp = [w["text"] for w in b if 125 <= w["x0"] < 205 and re.fullmatch(r"\d{4,9}-\d*", w["text"])]
            con = [w["text"] for w in b if 125 <= w["x0"] < 205 and re.fullmatch(r"\d{1,4}", w["text"]) and w["top"] > a["top"] - 2]
            dol = [w for w in b if "$" in w["text"]]
            ptxt = " ".join(w["text"] for w in b if dol and w["x0"] >= dol[0]["x0"] - 1 and abs(w["top"] - dol[0]["top"]) < 4) if dol else ""
            cum = ""
            if exp:
                e = exp[0]
                cum = e if re.fullmatch(r"\d+-\d+", e) else (f"{e}{con[0]}" if con else "")
            if cum or ptxt:
                filas.append(dict(tabla=tabla, pagina=ip, no=int(a["text"]), cum=cum, pmv=pesos(ptxt)))
    # Tras la fila 2455 del artículo 4 la numeración vuelve a empezar: es la tabla de vitales no disponibles (sin CUM)
    for i in range(1, len(filas)):
        if filas[i]["tabla"] == "articulo_4" and filas[i]["pagina"] > 150 and filas[i]["no"] < filas[i - 1]["no"] - 100:
            for f in filas[i:]:
                f["tabla"] = "mvnd"
            break
    return filas


def cuadre_c13(pdf):
    out = []
    filas = filas_c13(pdf)
    for tabla in ("articulo_3", "articulo_4", "mvnd"):
        fs = [f for f in filas if f["tabla"] == tabla]
        if not fs:
            continue
        n = max(f["no"] for f in fs)
        leidos = {f["no"] for f in fs}
        faltan = sorted(set(range(1, n + 1)) - leidos)
        repetidos = len(fs) - len(leidos)
        incompletas = sum(1 for f in fs if not f["pmv"] or (tabla != "mvnd" and not re.fullmatch(r"\d+-\d+", f["cum"])))
        ok = not faltan and not repetidos and not incompletas
        out.append((dict(circular="Circular 13 de 2022", tabla=tabla, declarado=dict(filas=n),
                         fuente_declaracion=f"La tabla numera sus filas del 1 al {n} (columna «No.»).",
                         filas_extraidas=len(fs), consecutivos_sin_leer=len(faltan), consecutivos_repetidos=repetidos,
                         filas_incompletas=incompletas, cuadra=ok,
                         motivo="Cuadra: se leyeron todos los consecutivos, cada uno con CUM y precio." if ok else
                         f"No cuadra: faltan {len(faltan)} consecutivos, {repetidos} repetidos y {incompletas} filas sin CUM o precio legible."),
                    fs))
    return out


DOCUMENTOS = {"circular_22_2026.pdf": cuadre_c22, "circular_13_2022.pdf": cuadre_c13}


def escribir_csv(p, filas):
    p.parent.mkdir(parents=True, exist_ok=True)
    campos = [c for c in filas[0] if c not in ("articulo", "tabla")]
    o = io.StringIO()
    w = csv.DictWriter(o, fieldnames=campos, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(filas)
    p.write_text(o.getvalue(), encoding="utf-8")


def main():
    import pdfplumber
    pruebas, pendientes = [], []
    for archivo, fn in DOCUMENTOS.items():
        ruta = PDF / archivo
        if not ruta.exists():
            continue
        huella = sha(ruta)
        with pdfplumber.open(ruta) as pdf:
            resultados = fn(pdf)
        carpeta = OUT / archivo.removesuffix(".pdf")
        for prueba, filas in resultados:
            prueba.update(archivo=archivo, sha256_pdf=huella)
            destino = carpeta / f"{prueba['tabla']}.csv"
            if prueba["cuadra"] and filas:
                escribir_csv(destino, filas)
                prueba["publicada"] = str(destino.relative_to(RAIZ))
            else:
                if destino.exists():
                    destino.unlink()   # una tabla que dejó de cuadrar no se sigue publicando
                prueba["publicada"] = None
                pendientes.append(dict(circular=prueba["circular"], tabla=prueba["tabla"], motivo=prueba["motivo"]))
            pruebas.append(prueba)
            print(f"{prueba['circular']:22s} {prueba['tabla']:12s} {'ACEPTADA ' if prueba['cuadra'] else 'pendiente'} {prueba['motivo']}")
    OUT.mkdir(exist_ok=True)
    (OUT / "pruebas_de_cuadre.json").write_text(json.dumps(pruebas, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    o = io.StringIO()
    w = csv.DictWriter(o, fieldnames=["circular", "tabla", "motivo"], lineterminator="\n")
    w.writeheader()
    w.writerows(pendientes)
    (OUT / "pendientes.csv").write_text(o.getvalue(), encoding="utf-8")
    return pruebas


if __name__ == "__main__":
    main()
