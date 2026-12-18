"""Arma el tema de WordPress «worldpeak» a partir de la muestra publicada.

Uso: .venv/bin/python armar.py <muestra.html> <carpeta_salida>
Corre desde la raíz de declaracion-renta (usa src.worldpeak_planes).
"""
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from src.worldpeak_planes import planes, inicio_fecha  # noqa: E402

fuente = Path(sys.argv[1]).read_text(encoding="utf-8")
sal = Path(sys.argv[2])
(sal / "assets").mkdir(parents=True, exist_ok=True)
(sal / "inc").mkdir(parents=True, exist_ok=True)
e = html.escape

# ---------- CSS ----------
css = "\n".join(re.findall(r"<style>(.*?)</style>", fuente, re.S))
css += """
/* WordPress */
body.admin-bar .nav{top:32px}@media(max-width:782px){body.admin-bar .nav{top:46px}}
.borrador{display:none!important}
"""
(sal / "assets/worldpeak.css").write_text(css, encoding="utf-8")

# ---------- Scripts ----------
scripts = []
for m in re.finditer(r"<script(\s[^>]*)?>(.*?)</script>", fuente, re.S):
    attrs, cuerpo = m.group(1) or "", m.group(2)
    if "src=" in attrs or not cuerpo.strip():
        continue
    if "/api/clic" in cuerpo or "gtag" in cuerpo or "dataLayer" in cuerpo:
        continue
    if "classList.add('js')" in cuerpo and len(cuerpo) < 80:
        continue
    scripts.append(cuerpo.strip())
js = "\n\n".join(scripts)
assert "fetch('/api/chat'" in js, "no encontré la llamada al asesor"
js = js.replace("fetch('/api/chat'", "fetch(WPK.chat")
js += r"""

/* WordPress: salidas vencidas fuera del detalle y destinos del cotizador al día */
(function(){
  var hoy = new Date(); hoy.setHours(0,0,0,0);
  function vencida(el){ var f = el.getAttribute('data-fecha'); return f && new Date(f + 'T00:00:00') < hoy; }
  function limpiar(raiz){
    raiz.querySelectorAll('[data-fecha]').forEach(function(el){ if (vencida(el)) el.remove(); });
    raiz.querySelectorAll('.wp-salida').forEach(function(s){
      var tb = s.querySelector('tbody'); if (tb && !tb.querySelector('tr')) s.remove();
      var ch = s.querySelector('.wp-chips'); if (ch && !ch.children.length) s.remove();
    });
  }
  document.querySelectorAll('template[id^="wp-det-"]').forEach(function(t){ limpiar(t.content); });
  var sel = document.querySelector('#formulario [name=destino]');
  if (sel) {
    var otro = [].filter.call(sel.options, function(o){ return o.text === 'Otro destino'; })[0];
    var hay = [].map.call(sel.options, function(o){ return o.text; });
    document.querySelectorAll('.wp-plan:not(.wp-medida) h3').forEach(function(h){
      var n = h.textContent.trim(); if (hay.indexOf(n) < 0) { var o = document.createElement('option'); o.text = n; sel.insertBefore(o, otro || null); }
    });
  }
})();
"""
(sal / "assets/worldpeak.js").write_text(js, encoding="utf-8")

# ---------- Encabezado y pie ----------
cab = re.search(r'<header class="nav".*?</header>', fuente, re.S).group(0)
cab = cab.replace('href="#', 'href="<?php echo esc_url( home_url( \'/\' ) ); ?>#')
(sal / "inc/encabezado.php").write_text(cab, encoding="utf-8")

resto = fuente.split("</main>", 1)[1].split("</body>", 1)[0]
resto = re.sub(r"<script.*?</script>", "", resto, flags=re.S)
resto = re.sub(r"<style>.*?</style>", "", resto, flags=re.S)
resto = re.sub(r'<span>Borrador hecho por <a [^>]*>Edison Monsalve</a></span>',
               '<span>Página hecha por <a href="https://wa.me/573332470715" target="_blank" rel="noopener">Edison Monsalve</a></span>',
               resto)
resto = re.sub(r'\s*data-clic="[^"]*"', "", resto)
resto = resto.replace('href="#', 'href="<?php echo esc_url( home_url( \'/\' ) ); ?>#')
assert "Borrador" not in resto, "quedó la palabra Borrador en el pie"
(sal / "inc/pie.php").write_text(resto.strip() + "\n", encoding="utf-8")

# ---------- Contenido de la página de inicio (bloques) ----------
main = fuente.split("<main>", 1)[1].split("</main>", 1)[0]
main = re.sub(r"<script.*?</script>", "", main, flags=re.S)
i_dest = main.index('<section id="destinos"')
i_porque = main.index('<section id="por-que"')
main = main[:i_dest] + "@@PLANES@@\n" + main[i_porque:]
main = re.sub(r'\s*data-clic="[^"]*"', "", main)
trozos = re.split(r'\n(?=<section[ >]|<div class="cinta"|@@PLANES@@)', main)
bloques = []
for t in trozos:
    t = t.strip()
    if not t:
        continue
    if t.startswith("@@PLANES@@"):
        bloques.append("<!-- wp:shortcode -->\n[worldpeak_planes]\n<!-- /wp:shortcode -->")
        t = t[len("@@PLANES@@"):].strip()
        if not t:
            continue
    bloques.append("<!-- wp:html -->\n" + t + "\n<!-- /wp:html -->")
(sal / "inc/inicio.html").write_text("\n\n".join(bloques) + "\n", encoding="utf-8")


# ---------- Planes (semilla) ----------
def iso(txt):
    f = inicio_fecha(txt or "")
    return f.isoformat() if f else ""


def detalle(p):
    o = ['<h4>Fechas y precios</h4>']
    if p["sin_fechas"]:
        o.append('<p class="wp-nota">Las salidas publicadas ya pasaron. Escríbanos y le contamos las próximas fechas y su precio.</p>')
    for s in p["salidas"]:
        df = ""
        if s.get("fecha") and not s["fecha"].lower().startswith("del "):
            f = iso(s["fecha"])
            df = f' data-fecha="{f}"' if f else ""
        o.append(f'<div class="wp-salida"{df}>')
        if s.get("titulo"):
            o.append(f'<p class="wp-st">{e(s["titulo"])}</p>')
        if s.get("fecha"):
            o.append(f'<p class="wp-sf">{e(s["fecha"])}</p>')
        if s.get("fechas"):
            chips = "".join(
                f'<span data-fecha="{iso(x)}">{e(x)}</span>' if iso(x) else f"<span>{e(x)}</span>" for x in s["fechas"])
            o.append(f'<p class="wp-sf">Fechas de viaje:</p><div class="wp-chips">{chips}</div>')
        cols = s["columnas"]
        th = "".join(f"<th>{e(c)}</th>" for c in cols)
        filas = []
        for fila in s["filas"]:
            df = ""
            if cols and cols[0] == "Fecha" and iso(fila[0]):
                df = f' data-fecha="{iso(fila[0])}"'
            celdas = []
            for j, v in enumerate(fila):
                if j == 0:
                    celdas.append(f"<td><b>{e(v)}</b></td>")
                else:
                    celdas.append(f'<td data-th="{e(cols[j]) if j < len(cols) else ""}">{e(v)}</td>')
            filas.append(f"<tr{df}>" + "".join(celdas) + "</tr>")
        o.append(f'<div class="wp-tabla"><table><thead><tr>{th}</tr></thead><tbody>{"".join(filas)}</tbody></table></div>')
        if s.get("nota"):
            o.append(f'<p class="wp-nota">{e(s["nota"])}</p>')
        o.append("</div>")
    o.append("<h4>Itinerario</h4>")
    if p.get("itinerario"):
        o.append('<ol class="wp-itin">' + "".join(f"<li><b>{e(a)}</b><p>{e(b)}</p></li>" for a, b in p["itinerario"]) + "</ol>")
        if p.get("itinerario_nota"):
            o.append(f'<p class="wp-nota">{e(p["itinerario_nota"])}</p>')
    else:
        o.append('<p class="wp-nota">El itinerario día a día se lo enviamos con la cotización.</p>')
    if p.get("experiencias"):
        o.append("<h4>Escoja su experiencia</h4>")
        o.append('<div class="wp-exps">' + "".join(
            f"<div><b>{k}. {e(a)}</b><p>{e(b)}</p></div>" for k, (a, b) in enumerate(p["experiencias"], 1)) + "</div>")
    if p.get("incluye") or p.get("no_incluye"):
        o.append('<div class="wp-dos">')
        if p.get("incluye"):
            o.append('<div><h4>Incluye</h4><ul class="wp-si">' + "".join(f"<li>{e(x)}</li>" for x in p["incluye"]) + "</ul></div>")
        if p.get("no_incluye"):
            o.append('<div><h4>No incluye</h4><ul class="wp-no">' + "".join(f"<li>{e(x)}</li>" for x in p["no_incluye"]) + "</ul></div>")
        o.append("</div>")
    for campo, titulo in (("alojamiento", "Alojamiento"), ("ninos", "Tarifas de niños"),
                          ("observaciones", "Observaciones"), ("recomendaciones", "Recomendaciones")):
        if p.get(campo):
            o.append(f'<details class="wp-mas"><summary>{titulo}</summary><ul>' +
                     "".join(f"<li>{e(x)}</li>" for x in p[campo]) + "</ul></details>")
    return "<!-- wp:html -->\n" + "\n".join(o) + "\n<!-- /wp:html -->"


def fechas_tarjeta(p):
    """Líneas «AAAA-MM-DD | texto» para «Próximas salidas» de la tarjeta (como en la muestra)."""
    out = []
    for s in p["salidas"]:
        if s.get("fechas"):
            out += s["fechas"]
        elif s["columnas"] and s["columnas"][0] == "Fecha":
            out += [f[0] for f in s["filas"]]
        elif s.get("fecha") and inicio_fecha(s["fecha"]) and not s["fecha"].lower().startswith("del "):
            out.append(s["fecha"].split(" · ")[0])
    return "\n".join(f"{iso(x)} | {x}" for x in out)


semilla = []
for orden, p in enumerate(planes()):
    semilla.append({
        "slug": p["id"], "titulo": p["nombre"], "orden": orden,
        "tipo": p["tipo"], "regional": bool(p.get("regional")),
        "resumen": p["resumen"], "incluye_corto": p["incluye_corto"],
        "foto": p["fotos"][0] if p.get("fotos") else "",
        "desde": p["desde"] or "", "desde_sub": p["desde_sub"] or "",
        "fechas": fechas_tarjeta(p), "contenido": detalle(p),
    })
(sal / "inc/planes.json").write_text(json.dumps(semilla, ensure_ascii=False, indent=1), encoding="utf-8")
print("css", len(css), "js", len(js), "bloques", len(bloques), "planes", len(semilla))
