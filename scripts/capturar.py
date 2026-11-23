"""Captura las fuentes oficiales del Radar de Medicamentos y las deja en fuentes/, listas para versionar en Git.

Cada fuente se normaliza (columnas con nombre estable, filas ordenadas, sin el número de fila del portal) para que
Git muestre solo lo que de verdad cambió. Si una fuente no responde, se conserva la copia anterior y estado.json lo
dice: una caída del portal nunca se registra como un cambio del dato.

Uso:  python scripts/capturar.py            (todas las fuentes)
      python scripts/capturar.py pmv sismed  (solo esas)
Solo usa la biblioteca estándar de Python.
"""
import csv, hashlib, html, http.cookiejar, io, json, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
F = RAIZ / "fuentes"
CFG = json.loads((RAIZ / "fuentes.json").read_text(encoding="utf-8"))
UA = {"User-Agent": "Mozilla/5.0 (radar-medicamentos-historial; +https://datos.sinergistica.com/medicamentos/tablero)"}
SOCRATA = "https://www.datos.gov.co"

# Columnas del portal → nombre estable. «No» (número de fila) se descarta: cambia con cada reordenamiento del portal.
COLS_PMV = {
    "ID MR": "id_mr",
    "Mercado Relevante": "mercado_relevante",
    "CUM": "cum",
    "Medicamento": "medicamento",
    "Cantidad por unidad de medida": "cantidad",
    "Unidad de medida": "unidad",
    "Precio máximo de venta transacción primaria, secundaria y final Institucional": "pmv_institucional",
    "Margen para IPS": "margen_ips",
    "Precio máximo de venta transacción primaria y secundaria comercial": "pmv_comercial",
    "Precio máximo de venta transacción final comercial": "pmv_final_comercial",
    "Circular CNPMDM": "circular",
    "Fecha de inicio vigencia precio máximo de venta": "inicio_vigencia",
}
CAMPOS_PMV = list(COLS_PMV.values())
CAMPOS_SISMED = ["nombre", "periodo", "formato", "tamano", "fecha_publicacion"]
CAMPOS_CIRC = ["anio", "numero", "titulo", "derogada", "enlace"]
CAMPOS_DOCS = ["anio", "numero", "archivo", "bytes", "sha256", "url"]


def ahora():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def pedir(url, data=None, opener=None, timeout=180, intentos=3):
    ultimo = None
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, data=data, headers=UA)
            with (opener.open(req, timeout=timeout) if opener else urllib.request.urlopen(req, timeout=timeout)) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 — se reintenta cualquier falla de red
            ultimo = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"{url[:90]}: {ultimo}")


def escribir_csv(ruta, campos, filas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    o = io.StringIO()
    w = csv.DictWriter(o, fieldnames=campos, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(filas)
    ruta.write_text(o.getvalue(), encoding="utf-8")
    return hashlib.sha256(o.getvalue().encode("utf-8")).hexdigest()


def escribir_json(ruta, obj):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def fecha_iso(t):
    """'08/19/2026 12:00:00 AM' o '2026-08-19T00:00:00.000' → '2026-08-19'. Si no se reconoce, se deja como viene."""
    t = (t or "").strip()
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", t)
    if m:
        return f"{m.group(3)}-{m.group(1)}-{m.group(2)}"
    m = re.match(r"(\d{4}-\d{2}-\d{2})", t)
    return m.group(1) if m else t


def numero(t):
    """Los precios llegan como texto ('56916', '2335421.7'). Se escriben sin ceros sobrantes para que no haya
    cambios falsos por formato ('9738.0' y '9738' son el mismo precio)."""
    t = (t or "").strip()
    try:
        v = float(t)
    except ValueError:
        return t
    return str(int(v)) if v == int(v) else repr(round(v, 4))


# ───────────────────────── precio máximo de venta (datos.gov.co) ─────────────────────────

def normalizar_pmv(texto):
    lector = csv.DictReader(io.StringIO(texto.lstrip("﻿")))
    faltan = [c for c in COLS_PMV if c not in (lector.fieldnames or [])]
    if faltan:
        raise ValueError(f"el portal cambió las columnas del precio máximo; faltan: {faltan}")
    filas = []
    for r in lector:
        f = {COLS_PMV[c]: (r.get(c) or "").strip() for c in COLS_PMV}
        for c in ("pmv_institucional", "margen_ips", "pmv_comercial", "pmv_final_comercial", "cantidad"):
            f[c] = numero(f[c])
        f["inicio_vigencia"] = fecha_iso(f["inicio_vigencia"])
        filas.append(f)
    filas.sort(key=lambda f: (f["cum"], f["id_mr"]))
    return filas


def meta_socrata(dataset):
    d = json.loads(pedir(f"{SOCRATA}/api/views/{dataset}.json", timeout=90))
    ts = d.get("rowsUpdatedAt")
    return dict(dataset=dataset, nombre_portal=d.get("name"),
                actualizado_portal=datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts else None,
                columnas_portal=[c["name"] for c in d.get("columns", [])])


def capturar_pmv(fuente):
    texto = pedir(f"{SOCRATA}/api/views/{fuente['dataset']}/rows.csv?accessType=DOWNLOAD", timeout=300).decode("utf-8")
    filas = normalizar_pmv(texto)
    if len(filas) < 30000:
        raise ValueError(f"el precio máximo trajo {len(filas)} filas (se esperan más de 30 000); se conserva la copia anterior")
    sha = escribir_csv(F / "pmv" / "pmv.csv", CAMPOS_PMV, filas)
    escribir_json(F / "pmv" / "meta.json", dict(meta_socrata(fuente["dataset"]), filas=len(filas), sha256_normalizado=sha))
    return f"{len(filas)} filas"


def capturar_consulta_publica(fuente):
    escribir_json(F / "consulta_publica" / "meta.json", meta_socrata(fuente["dataset"]))
    return "metadatos"


# ───────────────────────── SISMED (catálogo de SISPRO) ─────────────────────────

PATRONES_SISMED = [  # formatos conocidos (scripts/fuentes/descargar_sismed.py del Radar)
    (r"_(\d{4})(\d{1,2})a(\d{4})(\d{1,2})MED", "2019 en adelante"),
    (r"_(\d{4})-(\d{2})_a_(\d{4})-(\d{2})\.", "2015-2019"),
    (r"_(\d{4})(\d{2})a(\d{4})(\d{2})\.xlsx?$", "2012-2014"),
]


def periodo_sismed(nombre):
    """Periodo y formato del archivo. Un nombre que no calza con ningún formato conocido se marca «nuevo»: es la
    señal de que SISPRO empezó a publicar con la estructura de la Circular 21 de 2026 y la cadena debe revisarse."""
    for pat, fmt in PATRONES_SISMED:
        m = re.search(pat, nombre, flags=re.I)
        if m:
            a1, m1, a2, m2 = (int(g) for g in m.groups())
            return f"{a1}-{m1:02d} a {a2}-{m2:02d}", fmt
    return "", "nuevo"


def normalizar_catalogo_sismed(items):
    filas = []
    for it in items:
        nombre = re.sub(r"\s+", "", it["nombre"])
        per, fmt = periodo_sismed(nombre)
        filas.append(dict(nombre=nombre, periodo=per, formato=fmt, tamano=it.get("tam", "").strip(),
                          fecha_publicacion=fecha_iso(it.get("fecha", ""))))
    filas.sort(key=lambda f: f["nombre"])
    return filas


def listar_sismed(url):
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    s = pedir(url, opener=op, timeout=120).decode("utf-8", "ignore")
    campos = {}
    for m in re.finditer(r"<input[^>]+>", s):
        t = m.group(0)
        n, v = re.search(r'name="([^"]+)"', t), re.search(r'value="([^"]*)"', t)
        if n and "hidden" in t:
            campos[n.group(1)] = html.unescape(v.group(1) if v else "")
    campos.update({"__EVENTTARGET": "ctl00$cntContenido$dpggrvFiles$ddlPageSize", "__EVENTARGUMENT": "",
                   "ctl00$cntContenido$dpggrvFiles$ddlPageSize": "300"})
    s = pedir(url, data=urllib.parse.urlencode(campos).encode(), opener=op, timeout=240).decode("utf-8", "ignore")
    pat = r'lnkName" href="([^"]+)"[^>]*>([^<]+)</a>.*?lblLength">([^<]+)<.*?lblCreationTime">([^<]+)<'
    return [dict(nombre=n, tam=t, fecha=f) for _, n, t, f in re.findall(pat, s, flags=re.S)]


def capturar_sismed(fuente):
    filas = normalizar_catalogo_sismed(listar_sismed(fuente["portal"]))
    if len(filas) < 100:
        raise ValueError(f"SISPRO listó {len(filas)} archivos (se esperan más de 100); se conserva el catálogo anterior")
    escribir_csv(F / "sismed" / "catalogo.csv", CAMPOS_SISMED, filas)
    return f"{len(filas)} archivos"


# ───────────────────────── circulares de la CNPMDM ─────────────────────────

def parsear_compilacion(s, base):
    items = re.findall(r'<a href="(docs/[^"]+)"[^>]*>.*?class="id-documento">\s*(.*?)\s*</div>.*?'
                       r'class="descripcion-documento">\s*(.*?)\s*</div>', s, flags=re.S)
    cat = {}
    for href, ident, desc in items:
        ident = html.unescape(re.sub(r"<[^>]+>", " ", ident))
        desc = html.unescape(re.sub(r"<[^>]+>", " ", desc))
        m = re.search(r"Circular\s+(\d+)\s+de\s+(\d{4})", ident)
        if m:
            n, a = int(m.group(1)), int(m.group(2))
            cat[(a, n)] = dict(anio=a, numero=n, titulo=re.sub(r"^Derogad[oa]\s+", "", re.sub(r"\s+", " ", desc).strip()),
                               derogada="sí" if ("Derogad" in ident or desc.strip().startswith("Derogad")) else "no",
                               enlace=base + href)
    return cat


def normalizar_catalogo_circulares(cat, documentos):
    for d in documentos:   # circulares que el normograma todavía no compila (las de 2026, por ejemplo)
        cat.setdefault((d["anio"], d["numero"]), dict(anio=d["anio"], numero=d["numero"], titulo="", derogada="no", enlace=d["url"]))
    return [cat[k] for k in sorted(cat)]


def capturar_circulares(fuente):
    base = fuente["portal"].rsplit("/", 1)[0] + "/"
    cat = parsear_compilacion(pedir(fuente["portal"], timeout=120).decode("utf-8", "ignore"), base)
    if len(cat) < 20:
        raise ValueError(f"el normograma listó {len(cat)} circulares (se esperan más de 20); se conserva el catálogo anterior")
    escribir_csv(F / "circulares" / "catalogo.csv", CAMPOS_CIRC, normalizar_catalogo_circulares(cat, fuente["documentos"]))
    docs, avisos = [], []
    previos = {}
    p_docs = F / "circulares" / "documentos.csv"
    if p_docs.exists():
        previos = {r["archivo"]: r for r in csv.DictReader(p_docs.open(encoding="utf-8"))}
    for d in fuente["documentos"]:
        ruta = F / "circulares" / "pdf" / d["archivo"]
        try:
            datos = pedir(d["url"], timeout=180)
            if not datos.startswith(b"%PDF-"):
                raise ValueError("la respuesta no es un PDF")
            sha = hashlib.sha256(datos).hexdigest()
            if d.get("sha256") and sha != d["sha256"]:
                raise ValueError("la huella SHA-256 no es la del documento revisado")
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(datos)
            docs.append(dict(anio=d["anio"], numero=d["numero"], archivo=d["archivo"], bytes=len(datos), sha256=sha, url=d["url"]))
        except Exception as e:  # noqa: BLE001
            avisos.append(f"{d['archivo']}: {e}")
            if d["archivo"] in previos:
                docs.append(previos[d["archivo"]])
    escribir_csv(p_docs, CAMPOS_DOCS, sorted(docs, key=lambda r: (int(r["anio"]), int(r["numero"]))))
    return f"{len(cat)} circulares, {len(docs)} PDF" + (f" (sin descargar: {'; '.join(avisos)})" if avisos else "")


CAPTURA = {"socrata": capturar_pmv, "socrata_meta": capturar_consulta_publica,
           "sismed_catalogo": capturar_sismed, "sispro_catalogo": capturar_sismed, "circulares": capturar_circulares}


def main(ids=None):
    estado_p = F / "estado.json"
    estado = json.loads(estado_p.read_text(encoding="utf-8")) if estado_p.exists() else {"fuentes": {}}
    estado["captura_anterior"] = estado.get("ultima_captura")
    estado["ultima_captura"] = ahora()
    fallas = 0
    for fuente in CFG["fuentes"]:
        if ids and fuente["id"] not in ids:
            continue
        try:
            res = CAPTURA[fuente["tipo"]](fuente)
            estado["fuentes"][fuente["id"]] = dict(estado="ok", detalle=res, consultado=estado["ultima_captura"])
        except Exception as e:  # noqa: BLE001 — una fuente caída no detiene a las demás
            fallas += 1
            previo = estado["fuentes"].get(fuente["id"], {})
            estado["fuentes"][fuente["id"]] = dict(estado="no disponible", detalle=str(e)[:300], consultado=estado["ultima_captura"],
                                                   ultima_ok=previo.get("consultado") if previo.get("estado") == "ok" else previo.get("ultima_ok"))
        print(f"{fuente['id']:18s} {estado['fuentes'][fuente['id']]['estado']:14s} {estado['fuentes'][fuente['id']]['detalle']}")
    escribir_json(estado_p, estado)
    return fallas


if __name__ == "__main__":
    n = main(sys.argv[1:] or None)
    # Sale con 0 aunque una fuente falle: el registro de cambios debe correr con lo que sí llegó.
    print(f"{n} fuente(s) sin respuesta" if n else "todas las fuentes respondieron")
