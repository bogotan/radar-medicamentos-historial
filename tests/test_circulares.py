"""P3 · Extracción de las circulares con verificación contra los totales que declara el propio documento."""
import csv, hashlib, json, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import circulares as CI  # noqa: E402

PRUEBAS = json.loads((RAIZ / "circulares/pruebas_de_cuadre.json").read_text(encoding="utf-8"))


def test_pesos():
    assert CI.pesos("$ 1.813.380,00") == "1813380.00"
    assert CI.pesos("$2,621,67") == "2621.67"          # coma de miles leída por OCR
    assert CI.pesos("$4,52") == "4.52" and CI.pesos("$") == ""


def test_solo_se_publica_lo_que_cuadra():
    publicadas = {p.relative_to(RAIZ).as_posix() for p in (RAIZ / "circulares").rglob("*.csv") if p.name != "pendientes.csv"}
    aceptadas = {p["publicada"] for p in PRUEBAS if p["cuadra"]}
    assert publicadas == aceptadas
    assert all(p["publicada"] is None for p in PRUEBAS if not p["cuadra"])
    pend = {(r["circular"], r["tabla"]) for r in csv.DictReader((RAIZ / "circulares/pendientes.csv").open(encoding="utf-8"))}
    assert pend == {(p["circular"], p["tabla"]) for p in PRUEBAS if not p["cuadra"]}


def test_cada_prueba_apunta_al_pdf_leido():
    for p in PRUEBAS:
        pdf = RAIZ / "fuentes/circulares/pdf" / p["archivo"]
        assert hashlib.sha256(pdf.read_bytes()).hexdigest() == p["sha256_pdf"], p["archivo"]


def test_tabla_aceptada_cuadra_al_releerla():
    for p in PRUEBAS:
        if not p["cuadra"]:
            continue
        filas = list(csv.DictReader((RAIZ / p["publicada"]).open(encoding="utf-8")))
        assert len(filas) == p["filas_extraidas"]
        assert all(f["pmv_institucional" if "pmv_institucional" in f else "pmv"] for f in filas)
        if p["circular"] == "Circular 22 de 2026":
            d = p["declarado"]
            assert sum(1 for f in filas if not f["id_submercado"]) == d["mercados_relevantes"]
            assert sum(1 for f in filas if f["id_submercado"]) == d["submercados"]
            assert f"{d['mercados_relevantes']} mercados relevantes y {d['submercados']}" in p["fuente_declaracion"]


def test_lo_que_no_cuadra_no_se_acepta(monkeypatch):
    """Una fila de más (o de menos) frente a lo declarado deja el artículo en pendientes."""
    filas = [dict(articulo=1, pagina=4, id_mr=str(1000 + i), id_submercado="", pmv_institucional="1.00", pmv_comercial="") for i in range(5)]
    monkeypatch.setattr(CI, "filas_c22", lambda pdf: filas)
    monkeypatch.setattr(CI, "texto_plano", lambda pdf: "fueron incorporados 4 mercados relevantes y 0 submercados, listados en el Artículo 1")
    r = {p["tabla"]: p for p, _ in CI.cuadre_c22(None)}
    assert r["articulo_1"]["cuadra"] is False and r["articulo_2"]["cuadra"] is False
    monkeypatch.setattr(CI, "texto_plano", lambda pdf: "fueron incorporados 5 mercados relevantes y 0 submercados, listados en el Artículo 1")
    assert {p["tabla"]: p for p, _ in CI.cuadre_c22(None)}["articulo_1"]["cuadra"] is True
