"""WorldPeak: planes con fechas/precios/itinerario y conversaciones del asesor 24/7 (17-dic-2026)."""
from datetime import date

import pytest

import webapp
from webapp import app
from src import muestra_chats as mc
from src import worldpeak_planes as wp
from src.agentes_muestra import limpiar_formato, prompt_de

HOY = date(2026, 12, 17)


def _p(planes, pid):
    return next(p for p in planes if p["id"] == pid)


def test_fechas_de_los_flyers():
    assert wp.inicio_fecha("6 al 9 de noviembre") == date(2026, 11, 6)
    assert wp.inicio_fecha("30 de oct al 2 de nov") == date(2026, 10, 30)
    assert wp.inicio_fecha("29 de diciembre al 3 de enero de 2027") == date(2026, 12, 29)
    assert wp.inicio_fecha("24 al 28 de marzo de 2027 · separe su cupo con $750.000") == date(2027, 3, 24)
    assert wp.inicio_fecha("Del 2 de enero al 15 de marzo y del 24 de marzo al 30 de abril de 2027") == date(2027, 4, 30)
    assert wp.inicio_fecha("Disponibilidad todos los días") is None


def test_oculta_salidas_vencidas_y_recalcula_desde():
    planes = wp.planes(HOY)
    assert len(planes) == 15
    isla = _p(planes, "islafuerte")
    assert [s["titulo"] for s in isla["salidas"]] == ["Diciembre · 2 noches", "Fin de Año · 3 noches"]
    assert isla["salidas"][0]["fechas"] == ["18 al 21 de diciembre"]
    assert isla["desde"] == "$660.000"              # noviembre ($620.000) ya pasó
    arb = _p(planes, "arboletes")
    assert [f[0] for f in arb["salidas"][0]["filas"]] == ["18 al 21 de dic", "22 al 25 de dic", "25 al 28 de dic"]
    pp = _p(planes, "puertoplata")
    assert pp["sin_fechas"] and pp["desde"] is None
    assert _p(planes, "medellin")["desde"] == "$969.000"   # no toma la tarifa de infantes
    assert _p(planes, "dubai")["desde"] == "USD 1.345"
    eje = _p(planes, "ejecafetero")
    assert eje["tipo"] == "nac" and eje["desde"] == "$899.000" and len(eje["itinerario"]) == 4
    assert len(eje["experiencias"]) == 7


def test_pagina_tiene_pestanas_y_eje_cafetero():
    r = app.test_client().get("/muestra/worldpeak")
    html = r.data.decode()
    assert r.status_code == 200
    assert 'data-wtab="nac"' in html and 'data-wtab="int"' in html
    assert 'id="wp-det-ejecafetero"' in html and "Termales de Santa Rosa de Cabal" in html
    assert "Cotizar este plan" in html and "<option>Eje Cafetero</option>" in html


def test_agente_sin_fechas_vencidas_y_sin_asteriscos():
    p = prompt_de("worldpeak")
    assert "{planes}" not in p and "{hoy}" not in p and "Eje Cafetero" in p
    assert "Quiero este plan" not in p
    assert limpiar_formato("**Punta Cana**\n* 28 abr\n## Precio") == "Punta Cana\n- 28 abr\nPrecio"


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(webapp, "asistente_ia_activo", lambda cfg: True)
    monkeypatch.setattr(webapp, "_chat_permitido", lambda ip: True)
    monkeypatch.setattr(webapp, "responder_ia", lambda *a, **k: "**Punta Cana** desde $2.430.000")
    with app.app_context():
        mc.MuestraChat.query.filter_by(slug="worldpeak", sesion="prueba-sesion-1").delete()
        mc.db.session.commit()
    yield app.test_client()
    with app.app_context():
        mc.MuestraChat.query.filter_by(slug="worldpeak", sesion="prueba-sesion-1").delete()
        mc.db.session.commit()


def test_chat_se_guarda_y_se_lee_con_enlace_firmado(cli):
    cuerpo = {"contexto": "muestra:worldpeak", "sesion": "prueba-sesion-1",
              "mensajes": [{"rol": "user", "texto": "¿Cuánto vale Punta Cana?"}]}
    r = cli.post("/api/chat", json=cuerpo).get_json()
    assert r["respuesta"] == "Punta Cana desde $2.430.000"
    cuerpo["mensajes"] += [{"rol": "assistant", "texto": r["respuesta"]}, {"rol": "user", "texto": "¿Y para niños?"}]
    cli.post("/api/chat", json=cuerpo)
    with app.app_context():
        chat = mc.MuestraChat.query.filter_by(slug="worldpeak", sesion="prueba-sesion-1").one()
        assert chat.n == 4
        t = mc.token("worldpeak")
    assert cli.get("/muestra/worldpeak/chats").status_code == 404
    assert cli.get("/muestra/worldpeak/chats?t=malo").status_code == 404
    v = cli.get(f"/muestra/worldpeak/chats?t={t}")
    assert v.status_code == 200 and "¿Y para niños?" in v.data.decode()
    assert v.headers["Cache-Control"] == "no-store"


def test_sesion_invalida_no_guarda(cli):
    cli.post("/api/chat", json={"contexto": "muestra:worldpeak", "sesion": "<script>",
                                "mensajes": [{"rol": "user", "texto": "hola"}]})
    with app.app_context():
        assert mc.MuestraChat.query.filter_by(sesion="<script>").count() == 0


def test_whatsapp_del_visitante():
    u = lambda t: {"rol": "user", "texto": t}
    assert mc.whatsapp_de([u("Soy Ana, mi WhatsApp es 314 568 9177")]) == "314 568 9177"
    assert mc.whatsapp_de([u("+57 300-123-4567")]) == "300 123 4567"
    assert mc.whatsapp_de([u("3001234567"), u("mejor al 3209876543")]) == "320 987 6543"
    # Precios, fechas o números del asesor no son celulares del visitante.
    assert mc.whatsapp_de([u("¿Vale $2.430.000?"), {"rol": "assistant", "texto": "Escribe al 323 497 2854"}]) is None
    assert "número de WhatsApp" in prompt_de("worldpeak")


def test_chats_destaca_el_whatsapp(cli):
    cli.post("/api/chat", json={"contexto": "muestra:worldpeak", "sesion": "prueba-sesion-1",
                                "mensajes": [{"rol": "user", "texto": "Me llamo Ana, 314 568 9177"}]})
    with app.app_context():
        t = mc.token("worldpeak")
    html = cli.get(f"/muestra/worldpeak/chats?t={t}").data.decode()
    assert 'href="https://wa.me/573145689177"' in html and "WhatsApp 314 568 9177" in html


def test_convenios_solo_con_el_314():
    html = app.test_client().get("/muestra/worldpeak").data.decode()
    conv = html[html.index('id="convenios"'):html.index("</script>", html.index('id="convenios"'))]
    assert "573145689177" in conv and "573234972854" not in conv and "<select name=\"wa\"" not in conv


def test_cinta_con_el_eslogan():
    html = app.test_client().get("/muestra/worldpeak").data.decode()
    cinta = html[html.index('class="cinta"'):html.index("</div>\n</div>", html.index('class="cinta"'))]
    assert "Descubre · Viaja · Conecta" in cinta and "Tours y experiencias" not in cinta


def test_pass_muy_pronto(cli):
    """WorldPeak Pass como lo pidió Emily: «Algo especial está por llegar…» y botón «Muy pronto»."""
    html = cli.get("/muestra/worldpeak").get_data(as_text=True)
    pas = html.split('id="pass"', 1)[1].split("</section>", 1)[0]
    assert "Algo especial está por llegar" in pas and "experiencia exclusiva para nuestra comunidad" in pas
    assert 'class="pass-pronto">Muy pronto' in pas and "Descubre · Viaja · Conecta" in pas
    assert "Quiero saber más" not in pas


def test_chat_encima_de_la_barra(cli):
    """En el iPhone la barra de arriba tapaba el encabezado del chat y su X (Emily, 17-dic)."""
    import re
    html = cli.get("/muestra/worldpeak").get_data(as_text=True)
    panel = re.search(r"\.ia-panel\{position:fixed[^}]*\}", html).group(0)
    nav = re.search(r"\.nav\{position:sticky[^}]*\}", html).group(0)
    z = lambda s: int(re.search(r"z-index:(\d+)", s).group(1))
    assert z(panel) > z(nav)
    assert "100dvh - 180px" in panel


def test_chat_pide_autorizacion_de_datos(cli):
    """Emily (17-dic): antes de chatear, el asesor pregunta si autoriza el tratamiento de datos."""
    html = cli.get("/muestra/worldpeak").get_data(as_text=True)
    assert "¿Autorizas a WORLDPEAK TRAVEL AGENCY S.A.S. para recolectar, almacenar, utilizar y tratar tus datos personales" in html
    assert "Al responder SÍ, declaras que conoces y aceptas dicha política." in html
    assert "https://worldpeaktravel.com/politica-de-datos/" in html
    assert "'Sí, autorizo'" in html and "if(!t||ocupado||!aut()) return;" in html
    assert "autorizo_datos:aut()" in html


def test_autorizacion_queda_guardada_como_prueba(cli):
    cuerpo = {"contexto": "muestra:worldpeak", "sesion": "prueba-sesion-1", "autorizo_datos": "2026-12-17T23:50:00.000Z",
              "mensajes": [{"rol": "user", "texto": "¿Cuánto vale Punta Cana?"}]}
    cli.post("/api/chat", json=cuerpo)
    cli.post("/api/chat", json=cuerpo)          # la segunda vez no la repite
    with app.app_context():
        import json as _j
        msgs = _j.loads(mc.MuestraChat.query.filter_by(slug="worldpeak", sesion="prueba-sesion-1").one().mensajes)
        t = mc.token("worldpeak")
    cons = [m for m in msgs if m.get("consentimiento")]
    assert [m["texto"] for m in cons] == [mc.AUTORIZACION["worldpeak"], "Sí, autorizo"]
    assert cons[1]["t"] == "2026-12-17T23:50:00+00:00" and msgs[:2] == cons
    v = cli.get(f"/muestra/worldpeak/chats?t={t}").data.decode()
    assert "autorizó datos 17/12/2026 06:50 p. m." in v and "2 preguntas" in v


def test_muy_pronto_sin_recuadro_en_celular(cli):
    """Emily (17-dic): en el teléfono «Muy pronto» va solito en dorado, sin el recuadro; en el PC igual."""
    html = cli.get("/muestra/worldpeak").get_data(as_text=True)
    assert "background:var(--claro);color:#121316" in html            # PC: sigue el botón dorado
    movil = html[html.index("@media(max-width:640px){.pass-pronto{"):]
    movil = movil[:movil.index("}}")]
    assert "background:none" in movil and "background-clip:text" in movil and "border-radius:0" in movil
