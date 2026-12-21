"""Demo de Don Jorge (Manrique): las páginas abren y el pedido llega a cocina con el precio de su carta."""
import re

import pytest

from webapp import app

SLUG = "don-jorge-manrique"


@pytest.fixture
def c():
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.parametrize("ruta", [SLUG, SLUG + "-pedidos", SLUG + "-mesero", SLUG + "-cocina", SLUG + "-caja",
                                  "don-jorge-sedes", "don-jorge", "taco-tabasco"])
def test_abre(c, ruta):
    r = c.get("/muestra/" + ruta)
    assert r.status_code == 200
    assert "noindex" in r.headers.get("X-Robots-Tag", "")


def test_fotos_existen(c):
    import os
    for ruta in (SLUG, "don-jorge-sedes", SLUG + "-pedidos"):
        h = c.get("/muestra/" + ruta).get_data(as_text=True)
        for f in set(re.findall(r'src="(/static/[^"]+)"', h)):
            assert os.path.exists(app.root_path + f), f


def test_bandeja_economica_no_se_puede_pedir(c):
    h = c.get("/muestra/" + SLUG).get_data(as_text=True)
    a = re.search(r'<article[^>]*data-nom="Bandeja económica".*?</article>', h, re.S)[0]
    assert "Precio por confirmar" in a and "disabled" in a
    assert "Bandeja económica" not in c.get(f"/muestra/{SLUG}-mesero").get_data(as_text=True)


def test_app_instalable(c):
    assert c.get(f"/muestra/{SLUG}.webmanifest").get_json(force=True)["name"] == "Don Jorge"


def test_pedido_llega_a_cocina_y_se_cobra(c):
    api = f"/api/muestra/{SLUG}"
    c.post(api + "/reiniciar", json={})
    r = c.post(api + "/comanda", json={"mesa": 5, "origen": "qr", "mesero": "Cliente (QR)",
                                       "items": [{"n": "Picada de carne (Grande)", "p": 85000, "c": 1},
                                                 {"n": "Bandeja paisa", "p": 40000, "c": 2}]})
    assert r.status_code == 200, r.get_data(as_text=True)

    def abiertas():
        return c.get(api + "/comandas").get_json()["abiertas"]

    x = abiertas()[0]
    assert (x["mesa"], x["total"]) == (5, 165000)
    assert c.post(f"{api}/comanda/{x['id']}/estado", json={"estado": "lista"}).status_code == 200
    assert c.post(api + "/mesa/5/cerrar", json={"medio": "Efectivo", "propina": 0}).status_code == 200
    assert not abiertas()
    c.post(api + "/reiniciar", json={})
