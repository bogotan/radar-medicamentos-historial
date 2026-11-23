"""Registro legible de «qué cambió»: compara cada fuente capturada con su versión anterior en Git.

Qué registra (una fila por cambio, con fecha, valor anterior y valor nuevo):
  pmv               entra_control · sale_control · sube · baja (por cada precio máximo) · otro_dato (texto, cantidad,
                    margen, circular o fecha de vigencia que cambió sin cambiar el precio)
  sismed            archivo_nuevo · archivo_retirado · archivo_reemplazado · formato_nuevo (un nombre de archivo que
                    no calza con los formatos conocidos: señal de la estructura de la Circular 21 de 2026)
  circulares        circular_nueva · circular_derogada · documento_nuevo · documento_cambia
  consulta_publica  fuente_actualizada

Salidas (todas en cambios/):
  registro.csv            todo el historial, una fila por cambio (solo crece)
  capturas/AAAA-MM-DD.csv y .json   los cambios de una captura
  recientes.json          lo que lee la sección «Qué cambió esta semana» del Radar
  ESTA-SEMANA.md          el mismo resumen, para leer en GitHub

Reserva estadística: en los conteos (resúmenes por tipo) toda cifra entre 1 y 4 se publica como «< 5».
Uso: python scripts/cambios.py   (después de scripts/capturar.py y antes del commit)
"""
import csv, io, json, subprocess, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
F, C = RAIZ / "fuentes", RAIZ / "cambios"
CAMPOS = ["captura", "fecha", "desde", "fuente", "tipo", "clave", "nombre", "campo", "valor_anterior", "valor_nuevo",
          "variacion_pct", "detalle"]
PRECIOS = {"pmv_institucional": "Precio máximo institucional (transacción primaria, secundaria y final)",
           "pmv_comercial": "Precio máximo comercial (transacción primaria y secundaria)",
           "pmv_final_comercial": "Precio máximo comercial (transacción final)"}
OTROS_PMV = ["medicamento", "mercado_relevante", "cantidad", "unidad", "margen_ips", "circular", "inicio_vigencia"]
TIPOS = {
    "entra_control": "Entra a control de precios", "sale_control": "Sale del listado de control", "sube": "Precio máximo sube",
    "baja": "Precio máximo baja", "otro_dato": "Otro dato del listado cambia", "archivo_nuevo": "SISMED publica un archivo",
    "archivo_retirado": "SISMED retira un archivo", "archivo_reemplazado": "SISMED reemplaza un archivo",
    "formato_nuevo": "SISMED publica con un formato nuevo", "circular_nueva": "Circular nueva en el catálogo",
    "circular_derogada": "Circular pasa a derogada", "documento_nuevo": "PDF de circular nuevo",
    "documento_cambia": "PDF de circular cambia", "fuente_actualizada": "La fuente se actualizó",
}
RUTAS = {"pmv": "fuentes/pmv/pmv.csv", "sismed": "fuentes/sismed/catalogo.csv", "circulares": "fuentes/circulares/catalogo.csv",
         "documentos": "fuentes/circulares/documentos.csv", "consulta_publica": "fuentes/consulta_publica/meta.json",
         "estado": "fuentes/estado.json"}


def reservar(n):
    """Reserva estadística: 1 a 4 → «< 5»."""
    return "< 5" if isinstance(n, int) and 0 < n < 5 else n


def anterior(ruta, ref="HEAD"):
    """Contenido de la ruta en el último commit, o None si no existía (línea base)."""
    r = subprocess.run(["git", "show", f"{ref}:{ruta}"], cwd=RAIZ, capture_output=True)
    return r.stdout.decode("utf-8") if r.returncode == 0 else None


def actual(ruta):
    p = RAIZ / ruta
    return p.read_text(encoding="utf-8") if p.exists() else None


def filas(texto, clave):
    if texto is None:
        return None
    return {clave(r): r for r in csv.DictReader(io.StringIO(texto))}


def variacion(a, b):
    try:
        a, b = float(a), float(b)
        return f"{(b - a) / a * 100:.2f}" if a else ""
    except (TypeError, ValueError):
        return ""


def cambios_pmv(antes, ahora):
    k = lambda r: (r["cum"], r["id_mr"])
    A, B = filas(antes, k), filas(ahora, k)
    if A is None or B is None:
        return []
    out = []
    det = lambda r: f"ID MR {r['id_mr']} · {r['mercado_relevante']} · {r['circular']} · vigente desde {r['inicio_vigencia']}"
    for key in sorted(B.keys() - A.keys()):
        r = B[key]
        out.append(dict(tipo="entra_control", clave=r["cum"], nombre=r["medicamento"], campo="pmv_institucional",
                        valor_anterior="", valor_nuevo=r["pmv_institucional"], detalle=det(r)))
    for key in sorted(A.keys() - B.keys()):
        r = A[key]
        out.append(dict(tipo="sale_control", clave=r["cum"], nombre=r["medicamento"], campo="pmv_institucional",
                        valor_anterior=r["pmv_institucional"], valor_nuevo="", detalle=det(r)))
    for key in sorted(A.keys() & B.keys()):
        a, b = A[key], B[key]
        for campo in PRECIOS:
            if a[campo] != b[campo]:
                try:
                    tipo = "sube" if float(b[campo]) > float(a[campo]) else "baja"
                except ValueError:
                    tipo = "otro_dato"   # «No Regulado» ↔ precio: se registra, pero no es una subida ni una bajada
                out.append(dict(tipo=tipo, clave=b["cum"], nombre=b["medicamento"], campo=campo, valor_anterior=a[campo],
                                valor_nuevo=b[campo], variacion_pct=variacion(a[campo], b[campo]), detalle=det(b)))
        for campo in OTROS_PMV:
            if a[campo] != b[campo]:
                out.append(dict(tipo="otro_dato", clave=b["cum"], nombre=b["medicamento"], campo=campo, valor_anterior=a[campo],
                                valor_nuevo=b[campo], detalle=det(b)))
    return out


def cambios_sismed(antes, ahora):
    A, B = filas(antes, lambda r: r["nombre"]), filas(ahora, lambda r: r["nombre"])
    if A is None or B is None:
        return []
    out = []
    for n in sorted(B.keys() - A.keys()):
        r = B[n]
        out.append(dict(tipo="formato_nuevo" if r["formato"] == "nuevo" else "archivo_nuevo", clave=n, nombre=r["periodo"] or n,
                        campo="archivo", valor_nuevo=f"{r['tamano']} · {r['fecha_publicacion']}",
                        detalle="Nombre fuera de los formatos conocidos: revisar la cadena del Radar (Circular 21 de 2026)" if r["formato"] == "nuevo" else f"Formato {r['formato']}"))
    for n in sorted(A.keys() - B.keys()):
        r = A[n]
        out.append(dict(tipo="archivo_retirado", clave=n, nombre=r["periodo"] or n, campo="archivo",
                        valor_anterior=f"{r['tamano']} · {r['fecha_publicacion']}"))
    for n in sorted(A.keys() & B.keys()):
        a, b = A[n], B[n]
        if (a["tamano"], a["fecha_publicacion"]) != (b["tamano"], b["fecha_publicacion"]):
            out.append(dict(tipo="archivo_reemplazado", clave=n, nombre=b["periodo"] or n, campo="tamaño · fecha",
                            valor_anterior=f"{a['tamano']} · {a['fecha_publicacion']}", valor_nuevo=f"{b['tamano']} · {b['fecha_publicacion']}"))
    return out


def cambios_circulares(antes, ahora, docs_antes, docs_ahora):
    out = []
    k = lambda r: f"Circular {int(r['numero'])} de {r['anio']}"
    A, B = filas(antes, k), filas(ahora, k)
    if A is not None and B is not None:
        for n in sorted(B.keys() - A.keys()):
            out.append(dict(tipo="circular_nueva", clave=n, nombre=B[n]["titulo"], campo="catálogo", valor_nuevo=B[n]["enlace"]))
        for n in sorted(A.keys() & B.keys()):
            if A[n]["derogada"] != B[n]["derogada"] and B[n]["derogada"] == "sí":
                out.append(dict(tipo="circular_derogada", clave=n, nombre=B[n]["titulo"], campo="derogada",
                                valor_anterior=A[n]["derogada"], valor_nuevo=B[n]["derogada"]))
    DA, DB = filas(docs_antes, lambda r: r["archivo"]), filas(docs_ahora, lambda r: r["archivo"])
    if DA is not None and DB is not None:
        for n in sorted(DB.keys() - DA.keys()):
            out.append(dict(tipo="documento_nuevo", clave=n, nombre=k(DB[n]), campo="sha256", valor_nuevo=DB[n]["sha256"], detalle=DB[n]["url"]))
        for n in sorted(DA.keys() & DB.keys()):
            if DA[n]["sha256"] != DB[n]["sha256"]:
                out.append(dict(tipo="documento_cambia", clave=n, nombre=k(DB[n]), campo="sha256",
                                valor_anterior=DA[n]["sha256"], valor_nuevo=DB[n]["sha256"], detalle=DB[n]["url"]))
    return out


def cambios_consulta(antes, ahora):
    if antes is None or ahora is None:
        return []
    a, b = json.loads(antes), json.loads(ahora)
    if a.get("actualizado_portal") != b.get("actualizado_portal"):
        return [dict(tipo="fuente_actualizada", clave=b.get("dataset", ""), nombre=b.get("nombre_portal", ""), campo="actualizado_portal",
                     valor_anterior=a.get("actualizado_portal") or "", valor_nuevo=b.get("actualizado_portal") or "")]
    return []


def leer_registro():
    p = C / "registro.csv"
    return list(csv.DictReader(p.open(encoding="utf-8"))) if p.exists() else []


def escribir_csv(p, filas_):
    p.parent.mkdir(parents=True, exist_ok=True)
    o = io.StringIO()
    w = csv.DictWriter(o, fieldnames=CAMPOS, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(filas_)
    p.write_text(o.getvalue(), encoding="utf-8")


def conteo(filas_):
    c = {}
    for r in filas_:
        c[r["tipo"]] = c.get(r["tipo"], 0) + 1
    return c


def resumen_md(ultimo, capturas, estado):
    L = ["# Qué cambió esta semana", "",
         f"Última captura: **{estado.get('ultima_captura', '')[:10]}**. "
         + (f"Último cambio registrado: **{ultimo['fecha']}** (frente a la captura del {ultimo['desde']})." if ultimo else "Todavía no hay cambios registrados: la primera captura es la línea base."),
         "", "Fuentes oficiales y públicas; valores tal como los publica cada entidad. "
         "En los conteos, toda cifra entre 1 y 4 se muestra como «< 5».", ""]
    if ultimo:
        L += ["| Tipo de cambio | Registros |", "|---|---|"]
        L += [f"| {TIPOS.get(t, t)} | {reservar(n)} |" for t, n in sorted(ultimo["conteo"].items(), key=lambda x: -x[1])]
        L += ["", f"Detalle: [`cambios/capturas/{ultimo['fecha']}.csv`](capturas/{ultimo['fecha']}.csv) · "
                  "todo el historial: [`cambios/registro.csv`](registro.csv)", ""]
    L += ["## Estado de las fuentes en la última captura", "", "| Fuente | Estado | Detalle |", "|---|---|---|"]
    L += [f"| {k} | {v.get('estado')} | {v.get('detalle', '')} |" for k, v in sorted(estado.get("fuentes", {}).items())]
    L += ["", "¿Ve algo que no cuadra o quiere seguir otra fuente? Escríbanos por WhatsApp al +57 316 614 9797. Hagámoslo juntos.", ""]
    return "\n".join(L)


def main(ref="HEAD"):
    estado = json.loads(actual(RUTAS["estado"]) or "{}")
    estado_prev = json.loads(anterior(RUTAS["estado"], ref) or "{}")
    captura = estado.get("ultima_captura", "")
    desde = (estado_prev.get("ultima_captura") or "")[:10]
    nuevos = []
    for fuente, lista in (
        ("pmv", cambios_pmv(anterior(RUTAS["pmv"], ref), actual(RUTAS["pmv"]))),
        ("sismed", cambios_sismed(anterior(RUTAS["sismed"], ref), actual(RUTAS["sismed"]))),
        ("circulares", cambios_circulares(anterior(RUTAS["circulares"], ref), actual(RUTAS["circulares"]),
                                          anterior(RUTAS["documentos"], ref), actual(RUTAS["documentos"]))),
        ("consulta_publica", cambios_consulta(anterior(RUTAS["consulta_publica"], ref), actual(RUTAS["consulta_publica"]))),
    ):
        for r in lista:
            nuevos.append({**{c: "" for c in CAMPOS}, **r, "captura": captura, "fecha": captura[:10], "desde": desde, "fuente": fuente})

    # Correr dos veces sobre la misma captura no duplica: se reemplazan las filas de esa captura.
    registro = [r for r in leer_registro() if r["captura"] != captura] + nuevos
    escribir_csv(C / "registro.csv", registro)
    if nuevos:
        escribir_csv(C / "capturas" / f"{captura[:10]}.csv", nuevos)
        (C / "capturas" / f"{captura[:10]}.json").write_text(json.dumps(nuevos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    por_captura = {}
    for r in registro:
        por_captura.setdefault(r["captura"], []).append(r)
    capturas = [dict(captura=k, fecha=v[0]["fecha"], desde=v[0]["desde"], conteo=conteo(v), total=len(v))
                for k, v in sorted(por_captura.items())]
    ultimo = capturas[-1] if capturas else None
    recientes = dict(
        producto="Radar de Medicamentos · Sinergística · Datos",
        ultima_captura=captura, captura_anterior=estado_prev.get("ultima_captura"),
        ultimo_cambio=dict(fecha=ultimo["fecha"], desde=ultimo["desde"]) if ultimo else None,
        tipos=TIPOS, campos_precio=PRECIOS,
        reserva="En los conteos, toda cifra entre 1 y 4 se publica como «< 5».",
        estado_fuentes=estado.get("fuentes", {}),
        capturas=[dict(fecha=x["fecha"], desde=x["desde"], total=reservar(x["total"]),
                       conteo={t: reservar(n) for t, n in x["conteo"].items()}) for x in capturas[-26:]],
        cambios=por_captura[ultimo["captura"]][:5000] if ultimo else [],
        enlaces=dict(registro="cambios/registro.csv", capturas="cambios/capturas/"),
    )
    (C / "recientes.json").write_text(json.dumps(recientes, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (C / "ESTA-SEMANA.md").write_text(resumen_md(ultimo, capturas, estado), encoding="utf-8")
    print(f"{len(nuevos)} cambio(s) en la captura {captura[:10]}; {len(registro)} en el registro")
    return nuevos


if __name__ == "__main__":
    main(*(sys.argv[1:2] or []))
