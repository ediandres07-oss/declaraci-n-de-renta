"""/api/asesor/responder: lo usa la bandeja del 333 (línea comercial).
6-dic-2026: a un dueño de ferretería que pedía contabilidad lo atendía el bot de contadores."""
import webapp
from webapp import app
from src import asesor_empresas


def _post(cl, **extra):
    d = {"historial": [{"rol": "user", "texto": "Tengo una ferretería, ¿cuánto me cobran por la contabilidad?"}],
         "remitente": "573000000000", **extra}
    return cl.post("/api/asesor/responder", json=d, headers={"X-Bandeja-Token": "clave"})


def test_la_bandeja_siempre_usa_el_asesor_comercial(monkeypatch):
    monkeypatch.setenv("BANDEJA_REMOTO_TOKEN", "clave")
    monkeypatch.setattr(asesor_empresas, "es_empresa", lambda r, t: False)       # número desconocido
    monkeypatch.setattr(asesor_empresas, "generar", lambda h, r, cfg, marcas_out=None: "asesor comercial")
    monkeypatch.setattr(webapp, "responder_ia", lambda h, cfg, contexto="": "bot de contadores")
    cl = app.test_client()
    assert _post(cl).get_json()["respuesta"] == "asesor comercial"
    assert _post(cl, contexto="auto").get_json()["respuesta"] == "bot de contadores"   # el camino viejo, a pedido
    assert cl.post("/api/asesor/responder", json={}, headers={"X-Bandeja-Token": "otra"}).status_code == 403


def test_si_el_asesor_lo_pasa_a_edison_la_bandeja_se_entera(monkeypatch):
    monkeypatch.setenv("BANDEJA_REMOTO_TOKEN", "clave")

    def gen(h, r, cfg, marcas_out=None):
        marcas_out.add("EDISON")
        return "Eso te lo responde Edison."
    monkeypatch.setattr(asesor_empresas, "generar", gen)
    cl = app.test_client()
    assert _post(cl).get_json()["respuesta"] == "Eso te lo responde Edison. [[EDISON]]"
