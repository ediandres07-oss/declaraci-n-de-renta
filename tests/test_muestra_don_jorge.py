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


def test_precios_de_los_audios_de_don_jorge(c):
    """21-dic: Bandeja Económica a 14.000, menús con res y chicharrón, albóndigas del calentado a 18.000."""
    h = c.get("/muestra/" + SLUG).get_data(as_text=True)
    a = re.search(r'<article[^>]*data-nom="Bandeja económica".*?</article>', h, re.S)[0]
    assert 'data-p="14000"' in a and "disabled" not in a
    assert "Proteína a elegir: res, chicharrón," in h and "data-pc=" not in h
    cal = re.search(r'<article[^>]*data-nom="Calentado paisa".*?</article>', h, re.S)[0]
    assert 'data-o="Albóndigas" data-p="18000"' in cal and "10000" not in cal
    assert '"Bandeja económica", 14000]' in c.get(f"/muestra/{SLUG}-mesero").get_data(as_text=True)


def test_portada_con_las_dos_sedes(c):
    """23-dic: Edison pidió volver a poner Bello."""
    h = c.get("/muestra/don-jorge-sedes").get_data(as_text=True)
    assert f'href="/muestra/{SLUG}"' in h and 'href="/muestra/don-jorge"' in h and "Ver la carta de Bello" in h
    for ruta in (SLUG, "don-jorge"):
        assert 'href="/muestra/don-jorge-sedes">Cambiar de sede' in c.get("/muestra/" + ruta).get_data(as_text=True)


def test_pedidos_llegan_al_whatsapp_de_don_jorge(c):
    """23-dic: Edison pidió el WhatsApp de don Jorge (el de «Pedidos» de su carta), no el de Tributando."""
    h = c.get("/muestra/" + SLUG).get_data(as_text=True)
    assert "const WA='573205405368'" in h and "3332470715" not in h and "llegan a Tributando" not in h
    b = c.get("/muestra/don-jorge").get_data(as_text=True)
    assert "const WA='573108226141'" in b and "3332470715" not in b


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
