"""P2 · Historial público de cambios del dato: pruebas de la captura y del registro «qué cambió»."""
import csv, io, json, re, subprocess, sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import capturar as K  # noqa: E402
import cambios as CB  # noqa: E402

CAB = ('No,ID MR,Mercado Relevante,CUM,Medicamento,Cantidad por unidad de medida,Unidad de medida,'
       '"Precio máximo de venta transacción primaria, secundaria y final Institucional",Margen para IPS,'
       'Precio máximo de venta transacción primaria y secundaria comercial,Precio máximo de venta transacción final comercial,'
       'Circular CNPMDM,Fecha de inicio vigencia precio máximo de venta\n')


def pmv_csv(filas):
    return CAB + "".join(f'{i},{mr},MR {mr},{cum},Med {cum},10,mg,{p},0,{p},,Circular 22 de 2026,08/19/2026 12:00:00 AM\n'
                         for i, (mr, cum, p) in enumerate(filas, 1))


def a_texto(filas):
    o = io.StringIO()
    w = csv.DictWriter(o, fieldnames=K.CAMPOS_PMV, lineterminator="\n")
    w.writeheader()
    w.writerows(filas)
    return o.getvalue()


# ── normalización ──

def test_normaliza_sin_numero_de_fila_y_ordenado():
    f = K.normalizar_pmv(pmv_csv([("2", "B-1", "9738.0"), ("1", "A-1", "100")]))
    assert [r["cum"] for r in f] == ["A-1", "B-1"]
    assert "No" not in f[0] and f[1]["pmv_institucional"] == "9738"
    assert f[0]["inicio_vigencia"] == "2026-08-19"


def test_normaliza_rechaza_columnas_que_faltan():
    with pytest.raises(ValueError):
        K.normalizar_pmv("No,CUM\n1,A-1\n")


def test_reordenar_el_portal_no_es_un_cambio():
    a = a_texto(K.normalizar_pmv(pmv_csv([("1", "A-1", "100"), ("2", "B-1", "200")])))
    b = a_texto(K.normalizar_pmv(pmv_csv([("2", "B-1", "200"), ("1", "A-1", "100")])))
    assert a == b and CB.cambios_pmv(a, b) == []


# ── tipos de cambio ──

def test_cambios_pmv_entra_sale_sube_baja():
    antes = a_texto(K.normalizar_pmv(pmv_csv([("1", "A-1", "100"), ("2", "B-1", "200"), ("3", "C-1", "300")])))
    ahora = a_texto(K.normalizar_pmv(pmv_csv([("1", "A-1", "150"), ("2", "B-1", "180"), ("4", "D-1", "50")])))
    c = CB.cambios_pmv(antes, ahora)
    tipos = {(r["tipo"], r["clave"], r["campo"]) for r in c}
    assert ("entra_control", "D-1", "pmv_institucional") in tipos
    assert ("sale_control", "C-1", "pmv_institucional") in tipos
    assert ("sube", "A-1", "pmv_institucional") in tipos and ("sube", "A-1", "pmv_comercial") in tipos
    assert ("baja", "B-1", "pmv_institucional") in tipos
    sube = next(r for r in c if r["tipo"] == "sube" and r["campo"] == "pmv_institucional")
    assert (sube["valor_anterior"], sube["valor_nuevo"], sube["variacion_pct"]) == ("100", "150", "50.00")


def test_sismed_formato_nuevo_se_marca():
    assert K.periodo_sismed("Publicacion_PreciosReportados_20261a20263MED100MPRE__1.XLSX") == ("2026-01 a 2026-03", "2019 en adelante")
    assert K.periodo_sismed("Publicacion_PreciosReportados_2015-01_a_2015-03.XLS")[1] == "2015-2019"
    assert K.periodo_sismed("SISMED_Rol1_2027_01.xlsx")[1] == "nuevo"
    antes = "nombre,periodo,formato,tamano,fecha_publicacion\na.xlsx,2026-01 a 2026-03,2019 en adelante,1 MB,2026-07-15\n"
    ahora = antes + "SISMED_Rol1_2027_01.xlsx,,nuevo,2 MB,2027-03-01\n"
    c = CB.cambios_sismed(antes, ahora)
    assert [r["tipo"] for r in c] == ["formato_nuevo"]


def test_reserva_estadistica_en_conteos():
    assert [CB.reservar(n) for n in (0, 1, 4, 5, 466)] == [0, "< 5", "< 5", 5, 466]


def test_linea_base_no_registra_cambios():
    assert CB.cambios_pmv(None, "x") == [] and CB.cambios_sismed("x", None) == []


# ── idempotencia con un repositorio de juguete ──

def test_dos_corridas_sobre_la_misma_captura_no_duplican(tmp_path, monkeypatch):
    for d in ("fuentes/pmv", "cambios"):
        (tmp_path / d).mkdir(parents=True)
    g = lambda *a: subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    g("init", "-q"); g("config", "user.email", "t@t"); g("config", "user.name", "t")
    (tmp_path / "fuentes/pmv/pmv.csv").write_text(a_texto(K.normalizar_pmv(pmv_csv([("1", "A-1", "100")]))), encoding="utf-8")
    (tmp_path / "fuentes/estado.json").write_text(json.dumps({"ultima_captura": "2026-10-08T00:00:00+00:00"}), encoding="utf-8")
    g("add", "-A"); g("commit", "-qm", "base")
    (tmp_path / "fuentes/pmv/pmv.csv").write_text(a_texto(K.normalizar_pmv(pmv_csv([("1", "A-1", "120"), ("2", "B-1", "9")]))), encoding="utf-8")
    (tmp_path / "fuentes/estado.json").write_text(json.dumps({"ultima_captura": "2026-11-23T00:00:00+00:00"}), encoding="utf-8")
    monkeypatch.setattr(CB, "RAIZ", tmp_path)
    monkeypatch.setattr(CB, "F", tmp_path / "fuentes")
    monkeypatch.setattr(CB, "C", tmp_path / "cambios")
    n1 = CB.main()
    n2 = CB.main()
    reg = list(csv.DictReader((tmp_path / "cambios/registro.csv").open(encoding="utf-8")))
    assert len(n1) == len(n2) == len(reg) == 3   # entra B-1, sube A-1 institucional y comercial
    rec = json.loads((tmp_path / "cambios/recientes.json").read_text(encoding="utf-8"))
    assert rec["ultimo_cambio"] == {"fecha": "2026-11-23", "desde": "2026-10-08"}
    assert rec["capturas"][-1]["conteo"] == {"entra_control": "< 5", "sube": "< 5"}


# ── el historial publicado en este repositorio ──

def test_registro_y_recientes_concuerdan():
    reg = list(csv.DictReader((RAIZ / "cambios/registro.csv").open(encoding="utf-8")))
    rec = json.loads((RAIZ / "cambios/recientes.json").read_text(encoding="utf-8"))
    if not reg:
        assert rec["ultimo_cambio"] is None
        return
    ultima = max(r["captura"] for r in reg)
    assert rec["ultimo_cambio"]["fecha"] == ultima[:10]
    assert len(rec["cambios"]) == sum(1 for r in reg if r["captura"] == ultima)
    for c in rec["capturas"]:   # ningún conteo publicado entre 1 y 4
        assert all(not (isinstance(v, int) and 0 < v < 5) for v in [c["total"], *c["conteo"].values()])


def test_nada_protegido_en_el_historial():
    """Solo datos oficiales ya públicos: ni los productos con clave del Radar ni sus insumos."""
    ids = {f["id"] for f in json.loads((RAIZ / "fuentes.json").read_text(encoding="utf-8"))["fuentes"]}
    assert ids == {"pmv", "consulta_publica", "sismed", "circulares"}
    prohibido = re.compile(r"oportunidad|ventana[ _-]de[ _-]entrada|patentes?\b|orange ?book|w8hf-jz4a|9n7g-3red|4vvt-vbpv|vmm4-famf",
                           re.I)
    for p in [*(RAIZ / "fuentes").rglob("*"), *(RAIZ / "cambios").rglob("*")]:
        if p.is_file() and p.suffix in (".csv", ".json", ".md"):
            texto = p.read_text(encoding="utf-8")
            hallado = prohibido.search(texto)
            assert not hallado, f"{p.relative_to(RAIZ)} contiene «{hallado.group(0)}»"


def test_sin_correo_ni_mailto():
    for p in RAIZ.rglob("*"):
        if p.is_file() and ".git" not in p.parts and p.name != Path(__file__).name and p.suffix in (".md", ".json", ".py", ".yml", ".csv"):
            t = p.read_text(encoding="utf-8", errors="ignore")
            assert "mailto" + ":" not in t and "hola@" + "sinergistica.com" not in t, p
