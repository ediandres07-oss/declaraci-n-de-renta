"""Prospección de empresas nuevas (base del RUES, beneficio a empresarios).

Dos segmentos:
- «empresa»: sociedad recién inscrita con su propio correo → contabilidad en la
  nube, la app y la nómina electrónica.
- «contador»: correo que registra varias empresas o tiene pinta de contador →
  la app para contadores.

Reglas: sale desde contacto@tributando.co (PROSP_SMTP_USER / PROSP_SMTP_PASS),
con tope diario (PROSPECTOS_POR_DIA), un solo correo por prospecto, enlace para
darse de baja en cada correo, y APAGADO hasta que PROSPECTOS_ON=1.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import os
import re
from collections import Counter, defaultdict
from datetime import datetime

from src.auth import db

URL = os.environ.get("URL_PUBLICA", "https://tributando.co").rstrip("/")
_RE_CONTADOR = re.compile(r"contab|contad|asesor|tribut|auditor|impuest|finanz|revisor", re.I)
# 5-nov-2026: CONTA ELITE SAS (contaelite26@, actividad «contabilidad, teneduría de libros…») cayó como
# «empresa» y le llegó la oferta de llevarle la contabilidad. Una firma cuya ACTIVIDAD es contable va
# por el correo de contadores aunque su correo no lo diga.
_RE_FIRMA_CONTABLE = re.compile(r"contab|tenedur|auditor|revisor[ií]a fiscal|asesor[ií]a tributaria|6920", re.I)
_MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]


class Prospecto(db.Model):
    __tablename__ = "prospectos"
    email = db.Column(db.String(200), primary_key=True)
    segmento = db.Column(db.String(12), default="empresa")      # empresa | contador | comerciante
    razon_social = db.Column(db.String(250), default="")        # contador: lista de empresas
    n_empresas = db.Column(db.Integer, default=1)
    nit = db.Column(db.String(20), default="")
    municipio = db.Column(db.String(80), default="")
    actividad = db.Column(db.String(250), default="")
    fecha_matricula = db.Column(db.String(10), default="")       # AAAA-MM-DD
    origen = db.Column(db.String(60), default="rues")
    estado = db.Column(db.String(12), default="pendiente")      # pendiente | enviado | error | baja
    enviado_en = db.Column(db.DateTime)
    error = db.Column(db.String(300), default="")
    creado = db.Column(db.DateTime, default=datetime.utcnow)
    # CRM: en qué va la conversación comercial. «respondio» y «rebotado» los
    # marca solo la lectura del buzón; lo demás lo pone Edison.
    etapa = db.Column(db.String(20), default="")       # '' | respondio | propuesta | cliente | descartado | rebotado
    nota = db.Column(db.String(500), default="")
    respondio_en = db.Column(db.DateTime)
    # Quién abrió el portafolio: cada correo lleva SU enlace firmado.
    visto_en = db.Column(db.DateTime)
    visitas = db.Column(db.Integer, default=0)
    bienvenida_en = db.Column(db.DateTime)      # saludo al abrir el portafolio (una sola vez)
    logo_url = db.Column(db.String(300), default="")  # logo propio en su página /sitio
    segundo_en = db.Column(db.DateTime)         # 2.º correo (restaurantes: carta + CRM), 5-nov-2026


class AppVisita(db.Model):
    """Visitantes únicos por día de cada app pública de tributando.co/apps (14-oct-2026).
    Una fila por (app, día, huella de IP+navegador): no se guarda la IP, solo su hash."""
    __tablename__ = "app_visitas"
    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(60), index=True)
    dia = db.Column(db.String(10), index=True)          # AAAA-MM-DD (hora Colombia)
    huella = db.Column(db.String(16))
    __table_args__ = (db.UniqueConstraint("slug", "dia", "huella", name="uq_app_visita"),)


_BOT = re.compile(r"bot|crawl|spider|preview|whatsapp|facebookexternalhit|slurp|curl|python|headless|monitor", re.I)


def registrar_visita_app(slug: str, ip: str, ua: str) -> None:
    """Cuenta una visita humana (sin bots ni vistas previas de WhatsApp). Nunca falla."""
    try:
        if not ua or _BOT.search(ua):
            return
        from datetime import timedelta
        dia = (datetime.utcnow() - timedelta(hours=5)).strftime("%Y-%m-%d")
        h = hashlib.sha256(f"{ip}|{ua}|{dia}".encode()).hexdigest()[:16]
        if AppVisita.query.filter_by(slug=slug, dia=dia, huella=h).first():
            return
        db.session.add(AppVisita(slug=slug, dia=dia, huella=h))
        db.session.commit()
    except Exception:                                            # noqa: BLE001
        db.session.rollback()


def resumen_apps() -> list[dict]:
    """Por app: visitantes totales, de hoy y descargas (leads con origen app-<slug>)."""
    from datetime import timedelta
    hoy = (datetime.utcnow() - timedelta(hours=5)).strftime("%Y-%m-%d")
    out = []
    try:
        filas = db.session.query(AppVisita.slug, db.func.count(), db.func.sum(
            db.case((AppVisita.dia == hoy, 1), else_=0))).group_by(AppVisita.slug).all()
        for slug, total, de_hoy in filas:
            leads = Prospecto.query.filter(Prospecto.origen == f"app-{slug}",
                                           ~Prospecto.email.like("prueba%")).count()
            out.append({"slug": slug, "visitas": int(total or 0), "hoy": int(de_hoy or 0), "leads": leads})
    except Exception:                                            # noqa: BLE001
        db.session.rollback()
    return sorted(out, key=lambda x: -x["visitas"])


class BajaCorreo(db.Model):
    """Correos que pidieron no recibir más mensajes comerciales (todas las campañas)."""
    __tablename__ = "bajas_correo"
    email = db.Column(db.String(200), primary_key=True)
    fecha = db.Column(db.DateTime, default=datetime.utcnow)
    origen = db.Column(db.String(40), default="enlace")


def esta_de_baja(email: str) -> bool:
    return bool(email) and db.session.get(BajaCorreo, email.lower().strip()) is not None


def _secreto() -> bytes:
    return (os.environ.get("SECRET_KEY") or os.environ.get("PASE_SECRET") or "tributando").encode()


def token_baja(email: str) -> str:
    return hmac.new(_secreto(), email.lower().strip().encode(), hashlib.sha256).hexdigest()[:24]


def url_baja(email: str) -> str:
    from urllib.parse import quote
    return f"{URL}/baja?e={quote(email)}&t={token_baja(email)}"


def token_portafolio(email: str) -> str:
    return hmac.new(_secreto(), ("portafolio|" + email.lower().strip()).encode(),
                    hashlib.sha256).hexdigest()[:20]


def url_portafolio(email: str) -> str:
    from urllib.parse import quote
    return f"{URL}/portafolio?e={quote(email)}&t={token_portafolio(email)}"


def registrar_visita(email: str, token: str) -> bool:
    """Anota que ese prospecto abrió el portafolio (enlace firmado; sin firma
    válida no se anota nada: la visita cuenta igual en /admin/visitas)."""
    email = (email or "").lower().strip()
    if not email or not hmac.compare_digest(token or "", token_portafolio(email)):
        return False
    p = db.session.get(Prospecto, email)
    if not p:
        return False
    p.visto_en = datetime.utcnow()
    p.visitas = (p.visitas or 0) + 1
    db.session.commit()
    if not p.bienvenida_en and os.environ.get("PROSP_BIENVENIDA_ON", "").strip() == "1":
        _bienvenida_en_hilo(p.email)
    return True


def plantilla_bienvenida(p: "Prospecto") -> tuple[str, str]:
    """Saludo a quien abre el portafolio: pide los 3 datos para cotizar."""
    nombre = (p.razon_social or "su empresa").strip()
    asunto = f"Gracias por su interés, {nombre}"
    cuerpo = f"""<p>Hola,</p>
<p>Gracias por revisar el portafolio de <b>Tributando</b>. Con gusto le preparamos una propuesta a la medida de <b>{nombre}</b>.</p>
<p>Para cotizarle bien, responda este correo con tres datos:</p>
<ol style="padding-left:18px">
<li>A qué se dedica la empresa.</li>
<li>Cuántas facturas emite y recibe al mes, más o menos.</li>
<li>Cuántos empleados tiene o va a contratar.</li>
</ol>
<p>Si prefiere, escríbame por WhatsApp y lo hablamos.</p>"""
    return asunto, _envolver(cuerpo, p.email, "Escribir por WhatsApp", "https://wa.me/573332470715")


def _bienvenida_en_hilo(email: str) -> None:
    """Manda el saludo sin hacer esperar la página (hilo aparte, una sola vez)."""
    import threading
    from flask import current_app
    app = current_app._get_current_object()

    def _tarea():
        with app.app_context():
            p = db.session.get(Prospecto, email)
            cfg = _config_smtp()
            if not p or p.bienvenida_en or not cfg or esta_de_baja(email):
                return
            from src.correo import enviar_email
            try:
                asunto, html = plantilla_bienvenida(p)
                enviar_email(p.email, asunto, html, cfg)
                p.bienvenida_en = datetime.utcnow()
                db.session.commit()
            except Exception:  # noqa: BLE001
                db.session.rollback()
    threading.Thread(target=_tarea, daemon=True).start()


def dar_de_baja(email: str, token: str) -> bool:
    email = (email or "").lower().strip()
    if not email or not hmac.compare_digest(token or "", token_baja(email)):
        return False
    if not db.session.get(BajaCorreo, email):
        db.session.add(BajaCorreo(email=email))
    p = db.session.get(Prospecto, email)
    if p:
        p.estado = "baja"
    db.session.commit()
    return True


# ---------------------------------------------------------------- carga
def cargar_csv(datos: bytes, origen: str = "rues") -> dict:
    """Carga el CSV del beneficio RUES (separado por «;», latin-1). No duplica:
    un correo que ya existe no se toca. Devuelve el conteo por segmento."""
    for enc in ("utf-8-sig", "latin-1"):
        try:
            txt = datos.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sep = ";" if txt[:600].count(";") > txt[:600].count(",") else ","
    # Personas naturales solo si vienen VERIFICADAS como comerciantes: el archivo trae la
    # columna «establecimiento» (cruce con los establecimientos de comercio del RUES por
    # correo o dirección). Ese segmento es «comerciante» y recibe su propio correo.
    filas = [f for f in csv.DictReader(io.StringIO(txt), delimiter=sep)
             if "@" in (f.get("correo_comercial") or "")
             and ("jur" in (f.get("org_juridica") or "").lower()
                  or ("natural" in (f.get("org_juridica") or "").lower()
                      and (f.get("establecimiento") or "").strip()))]
    usos = Counter(f["correo_comercial"].strip().lower() for f in filas)
    por_correo = defaultdict(list)
    for f in filas:
        por_correo[f["correo_comercial"].strip().lower()].append(f)
    nuevos = {"empresa": 0, "contador": 0, "comerciante": 0, "ya_estaban": 0}
    for email, fs in por_correo.items():
        if db.session.get(Prospecto, email):
            nuevos["ya_estaban"] += 1
            continue
        f = max(fs, key=lambda x: x.get("fecha_matricula", ""))
        natural = "natural" in (f.get("org_juridica") or "").lower()
        contador = not natural and (usos[email] >= 2 or bool(_RE_CONTADOR.search(email))
                                    or bool(_RE_FIRMA_CONTABLE.search(f.get("actividad_economica") or "")))
        segmento = "comerciante" if natural else ("contador" if contador else "empresa")
        p = Prospecto(
            email=email, segmento=segmento,
            # del comerciante se guarda el NOMBRE DEL NEGOCIO, no el de la persona
            razon_social=(f["establecimiento"].strip() if natural else
                          " · ".join(x["razon_social"].strip() for x in fs) if contador
                          else f["razon_social"].strip())[:250],
            n_empresas=len(fs), nit=(f.get("numero_identificacion") or "").lstrip("0")[:20],
            municipio=(f.get("municipio") or "").title()[:80],
            actividad=(f.get("actividad_economica") or "")[:250],
            fecha_matricula=(f.get("fecha_matricula") or "")[:10],
            origen=((f.get("origen") or "").strip() or origen)[:60],   # google_web: sacado de su página
            estado="baja" if esta_de_baja(email) else "pendiente")
        db.session.add(p)
        nuevos[segmento] += 1
    db.session.commit()
    return nuevos


# ---------------------------------------------------------------- correos
def _fecha_larga(iso: str) -> str:
    try:
        a, m, d = (int(x) for x in iso.split("-"))
        return f"{d} de {_MESES[m]}"
    except Exception:
        return "estas semanas"


PIE_RUES = "Te escribimos porque el correo de tu empresa o negocio figura en el Registro Mercantil (RUES), que es público."


def _envolver(cuerpo: str, email: str, cta_txt: str, cta_url: str,
              cta2_txt: str = "", cta2_url: str = "", pie: str = PIE_RUES) -> str:
    navy, dorado = "#1e2432", "#b8955f"
    cta2 = (f' <a href="{cta2_url}" style="display:inline-block;margin:6px 0;background:{navy};color:#fff;text-decoration:none;'
            f'padding:11px 18px;border-radius:8px;font-weight:700">{cta2_txt}</a>') if cta2_url else ""
    return f"""<!DOCTYPE html><html><body style="margin:0;background:#f5f7fa;font-family:-apple-system,Segoe UI,Roboto,sans-serif;color:#1e2b3a">
<div style="max-width:560px;margin:0 auto;padding:24px"><div style="background:#fff;border-radius:14px;overflow:hidden">
<div style="background:{navy};color:#fff;padding:18px 24px;font-weight:800">Tributando<span style="color:{dorado}">.co</span></div>
<div style="padding:22px 24px;font-size:15px;line-height:1.6">{cuerpo}
<p style="margin:22px 0"><a href="{cta_url}" style="display:inline-block;margin:6px 0;background:{dorado};color:#fff;text-decoration:none;padding:11px 18px;border-radius:8px;font-weight:700">{cta_txt}</a>{cta2}</p>
<p>Un saludo,<br><b>Edison Monsalve</b><br>Contador público · Tributando.co<br>WhatsApp: <a href="https://wa.me/573332470715" style="color:{dorado};font-weight:700">333 247 0715</a></p></div></div>
<p style="font-size:11px;color:#8a94a6;line-height:1.5;padding:12px 8px">{pie}
Si no quieres recibir más mensajes, <a href="{url_baja(email)}" style="color:#8a94a6">haz clic aquí para darte de baja</a> y no te volveremos a escribir.</p>
</div></body></html>"""


def _url_sitio(email: str) -> str:
    from src.sitios import url_sitio
    return url_sitio(email)


_RE_RESTAURANTE = re.compile(r"expendio a la mesa|expendio por autoservicio de comidas|comidas preparadas|"
                             r"restaurante|cafeter[ií]a|asadero|comidas r[aá]pidas", re.I)


def es_restaurante(p: "Prospecto") -> bool:
    return p.segmento != "contador" and bool(_RE_RESTAURANTE.search(p.actividad or ""))


def plantilla_restaurante(p: "Prospecto") -> tuple[str, str]:
    """3-nov-2026 (Edison): a los restaurantes, la carta digital con pedidos + el CRM de pedidos y,
    de último (4-nov: «primero la carta y el CRM»), la contabilidad con impuesto al consumo."""
    negocio = (p.razon_social or "tu restaurante").strip()
    negocio = negocio.title() if negocio.isupper() else negocio
    asunto = f"{negocio}: su carta digital con pedidos por WhatsApp"
    de_google = (p.origen or "").startswith("google")
    saludo = (f"Vi <b>{negocio}</b> en Google Maps y le escribo porque le hacemos a su restaurante:"
              if de_google else
              f"Vi que <b>{negocio}</b> se inscribió en la Cámara de Comercio el {_fecha_larga(p.fecha_matricula)}. ¡Felicitaciones! Le hacemos a su restaurante:")
    cuerpo = f"""<p>Hola,</p>
<p>{saludo}</p>
<ul style="padding-left:18px">
<li>📱 <b>Su carta digital con pedidos por WhatsApp</b>: el cliente escoge, arma el pedido y le llega a su WhatsApp. <a href="{URL}/muestra/carta-ejemplo" style="color:#b8955f;font-weight:700">Mire un ejemplo</a>.</li>
<li>📊 <b>Un CRM de pedidos y clientes</b>: ve cada pedido (recibido, en preparación, listo), quién le compra y las ventas del día, desde el celular. <a href="{URL}/muestra/carta-ejemplo-pedidos" style="color:#b8955f;font-weight:700">Mire cómo se ve</a>.</li>
</ul>
<p>Y si le sirve, también le llevamos <b>la contabilidad del restaurante</b>: el <b>impuesto al consumo</b> (formulario 310 cada dos meses), la <b>nómina electrónica</b> y la renta, con un contador que lo revisa.</p>
<p>Responda este correo y le cuento cómo funciona y cuánto cuesta para {negocio.rstrip(".")}.</p>"""
    return asunto, _envolver(cuerpo, p.email, "Ver la carta de ejemplo", f"{URL}/muestra/carta-ejemplo",
                             "Ver el CRM de pedidos", f"{URL}/muestra/carta-ejemplo-pedidos",
                             pie=(PIE_WEB if de_google else PIE_RUES))


PIE_WEB = "Le escribimos porque el correo de su restaurante aparece publicado en su página web."


# El correo de restaurantes (carta + CRM) salió desde el 3-nov-2026 21:37 (hora Colombia).
# Los restaurantes que recibieron antes el correo general reciben UNA segunda vez el de restaurantes.
_INICIO_PLANTILLA_REST = datetime(2026, 11, 4, 2, 38)     # UTC
_ETAPAS_NO_SEGUNDO = ("rebotado", "descartado", "cliente", "propuesta", "respondio")


def plantilla_restaurante_2(p: "Prospecto") -> tuple[str, str]:
    """Segundo correo a restaurantes (5-nov-2026, Edison): ya recibieron el general de contabilidad;
    ahora la carta digital con pedidos y el CRM, como en la campaña de WhatsApp."""
    negocio = (p.razon_social or "su restaurante").strip()
    negocio = negocio.title() if negocio.isupper() else negocio
    asunto = f"{negocio}: su carta digital con pedidos por WhatsApp"
    cuerpo = f"""<p>Hola,</p>
<p>Hace unas semanas le escribimos cuando <b>{negocio}</b> se inscribió en la Cámara de Comercio. Hoy le cuento lo que le estamos haciendo a los restaurantes:</p>
<ul style="padding-left:18px">
<li>📱 <b>Su carta digital con pedidos por WhatsApp</b>: el cliente escoge, arma el pedido (domicilio, para recoger o desde la mesa con un QR) y le llega a su WhatsApp. <a href="{URL}/muestra/carta-ejemplo" style="color:#b8955f;font-weight:700">Mire un ejemplo</a>.</li>
<li>📊 <b>Un CRM de pedidos, reservas y clientes</b>: ve cada pedido (recibido, en preparación, listo), las reservas, las propinas y las ventas del día, desde el celular. <a href="{URL}/muestra/carta-ejemplo-pedidos" style="color:#b8955f;font-weight:700">Mire cómo se ve</a>.</li>
</ul>
<p>Y si le sirve, también le llevamos <b>la contabilidad del restaurante</b>: el <b>impuesto al consumo</b> (formulario 310), la <b>nómina electrónica</b> y la renta, con un contador que lo revisa.</p>
<p>Responda este correo o escríbame al WhatsApp y le cuento cuánto cuesta para {negocio.rstrip(".")}.</p>"""
    return asunto, _envolver(cuerpo, p.email, "Ver la carta de ejemplo", f"{URL}/muestra/carta-ejemplo",
                             "Ver el CRM de pedidos", f"{URL}/muestra/carta-ejemplo-pedidos")


def candidatos_restaurante_2(limite: int = 2000) -> list:
    """Restaurantes que recibieron el correo GENERAL (antes del de restaurantes) y aún no el segundo.
    Fuera: bajas, rebotados y los que ya están en conversación (respondió, propuesta, cliente, descartado)."""
    qry = (Prospecto.query.filter(Prospecto.estado == "enviado", Prospecto.segundo_en.is_(None),
                                  Prospecto.enviado_en < _INICIO_PLANTILLA_REST,
                                  Prospecto.segmento != "contador")
           .order_by(Prospecto.fecha_matricula.desc()))
    return [p for p in qry.limit(limite * 4).all()
            if es_restaurante(p) and (p.etapa or "") not in _ETAPAS_NO_SEGUNDO
            and not esta_de_baja(p.email)
            and not _RE_FIRMA_CONTABLE.search(p.actividad or "")][:limite]


def enviar_restaurantes_2(limite: int = 150) -> int:
    """Manda el segundo correo (restaurantes) a hasta `limite` candidatos, una sola conexión SMTP,
    con pausa. Marca segundo_en para no repetir. Solo con PROSPECTOS_ON=1."""
    import smtplib
    import time
    if os.environ.get("PROSPECTOS_ON", "").strip() != "1":
        return 0
    cfg = _config_smtp()
    if not cfg:
        return 0
    from src.correo import armar_mensaje
    pausa = float(os.environ.get("PROSPECTOS_PAUSA", "4") or 4)
    enviados, smtp = 0, None
    try:
        for p in candidatos_restaurante_2(limite):
            asunto, html = plantilla_restaurante_2(p)
            msg = armar_mensaje(p.email, asunto, html, cfg)
            cortar = False
            for intento in (1, 2):
                try:
                    if smtp is None:
                        smtp = _abrir_smtp(cfg)
                    smtp.send_message(msg)
                    p.segundo_en = datetime.utcnow()
                    enviados += 1
                    break
                except smtplib.SMTPRecipientsRefused as exc:
                    p.segundo_en, p.error = datetime.utcnow(), ("2.º rechazado: " + str(exc))[:300]
                    break
                except (smtplib.SMTPException, OSError):
                    try:
                        smtp and smtp.close()
                    except Exception:  # noqa: BLE001
                        pass
                    smtp = None
                    if intento == 2:
                        cortar = True
            db.session.commit()
            if cortar:
                break
            time.sleep(pausa)
    finally:
        try:
            smtp and smtp.quit()
        except Exception:  # noqa: BLE001
            pass
    return enviados


def _resumen_propuesta(nombre: str) -> str:
    """La propuesta de contabilidad, en el primer correo (Edison 29-nov-2026:
    «hay que enviarle todo, la propuesta, todo»). Mismo texto y precio del
    correo de propuesta que antes solo salía cuando escribían por WhatsApp."""
    return (f'<p>📌 <b>Nuestra propuesta para {nombre}:</b> <b>Plan Empresa Nueva por $875.000 al mes</b> '
            '(medio salario mínimo; cada año sube lo mismo que el mínimo), con el montaje incluido y '
            'nómina electrónica a $25.000 por empleado si la necesitan. La renta (una mensualidad) y la '
            'exógena (otra mensualidad) se cobran aparte. Y a medida que tu empresa crece, nosotros '
            'crecemos con ella.</p>')


def plantilla(p: Prospecto) -> tuple[str, str]:
    if es_restaurante(p):
        return plantilla_restaurante(p)
    if p.segmento == "contador":
        n = p.n_empresas or 1
        asunto = "Lector XML DIAN: de la DIAN a tu programa contable, sin digitar facturas"
        if n <= 1 and _RE_FIRMA_CONTABLE.search(p.actividad or ""):
            firma = (p.razon_social or "tu firma").strip().rstrip(".")
            saludo = (f"Vi que <b>{firma}</b> se inscribió en la Cámara de Comercio como firma de contabilidad. "
                      "¡Felicitaciones! Soy contador y armé el <b>Lector XML DIAN</b> para que los contadores dejemos de digitar facturas:")
        else:
            saludo = (f"Vi que {'registraste ' + str(n) + ' empresas nuevas' if n > 1 else 'acompañaste el registro de una empresa nueva'} "
                      "en la Cámara de Comercio estas semanas. Soy contador y armé el <b>Lector XML DIAN</b> para dejar de digitar facturas:")
        cuerpo = f"""<p>Hola,</p>
<p>{saludo}</p>
<ul style="padding-left:18px">
<li><b>Descarga las facturas electrónicas</b> de tus clientes desde la DIAN por rango de fechas, con el <b>IVA discriminado</b>.</li>
<li>Aprende las cuentas de cada cliente y arma el <b>plano listo</b> para Siigo, World Office, Helisa o Contai en un clic.</li>
<li>Multi-cliente: cada empresa con su historial.</li>
</ul>
<p><b>1 mes gratis con 1 cliente, sin tarjeta.</b> Pones tu correo, te llega un código y entras.</p>
<p>Y si quieres llevar la <b>contabilidad completa en la nube</b>: la <b>app de Tributando para contadores</b> lleva a todos tus clientes en una sola cuenta, causa sola esas facturas, concilia bancos, saca el IVA, la retención y la exógena, y liquida la <b>nómina electrónica</b>. También con un mes de prueba.</p>
<p>A tus clientes les puedes ofrecer <b>factura electrónica</b> (con 5 facturas gratis para probar), <b>nómina electrónica</b> y <b>POS electrónico</b>: nosotros los habilitamos ante la DIAN.</p>
<p>📺 Mira en video cómo el <b>Recolector</b> baja todo de la DIAN y queda causado, con los enlaces y una guía de 6 pasos: <a href="{URL}/contadores/herramientas" style="color:#b8955f;font-weight:700">tributando.co/contadores/herramientas</a>.</p>"""
        return asunto, _envolver(cuerpo, p.email, "Ver las herramientas para contadores", f"{URL}/contadores/herramientas")
    if p.segmento == "comerciante":
        negocio = (p.razon_social or "tu negocio").strip().title()
        asunto = f"{negocio}: lo que la DIAN le pide a tu negocio"
        cuerpo = f"""<p>Hola,</p>
<p>Vi que abriste <b>{negocio}</b> y te inscribiste en la Cámara de Comercio el {_fecha_larga(p.fecha_matricula)}. ¡Felicitaciones! Como comerciante, esto es lo que más se olvida en el primer año:</p>
<ul style="padding-left:18px">
<li><b>Llevar la contabilidad</b> del negocio: el Código de Comercio se la pide a todo comerciante inscrito.</li>
<li><b>Facturar bien</b>: si eres responsable de IVA o te lo piden tus clientes, necesitas <b>factura electrónica</b> o <b>POS electrónico</b> habilitados ante la DIAN.</li>
<li>Si tienes empleados: <b>seguridad social y nómina electrónica</b> cada mes.</li>
<li>Revisar si te conviene el <b>Régimen Simple</b>, que une renta e ICA en un solo pago, y si te toca <b>declarar renta</b>.</li>
<li><b>Renovar la matrícula</b> antes del 31 de marzo.</li>
</ul>
<p>En <b>Tributando</b> te damos todo en un solo lugar:</p>
<ul style="padding-left:18px">
<li>📒 <b>Contabilidad e impuestos</b>: te llevamos la contabilidad del negocio en la nube, alimentada sola con tus facturas de la DIAN, y un contador la revisa y presenta tus declaraciones.</li>
<li>📄 <b>Facturación electrónica</b>: te habilitamos ante la DIAN y facturas desde el celular. <b>$230.000 al año</b> con hasta 120 documentos (facturas, notas y documentos soporte). <b>Las primeras 5 facturas te las regalamos</b> para que la pruebes.</li>
<li>👥 <b>Nómina electrónica</b> para tus empleados: <b>$25.000 por empleado al mes</b>, con tope de $150.000: de 6 empleados en adelante pagas máximo $150.000.</li>
</ul>
{_resumen_propuesta(negocio)}"""
        return asunto, _envolver(cuerpo, p.email, "Ver la propuesta", url_propuesta(p.email),
                                 "Ver nuestro portafolio", url_portafolio(p.email))
    nombre = (p.razon_social or "tu empresa").strip()
    asunto = f"{nombre}: lo que la DIAN le pide a una empresa nueva"
    cuerpo = f"""<p>Hola,</p>
<p>Vi que <b>{nombre}</b> se inscribió en la Cámara de Comercio el {_fecha_larga(p.fecha_matricula)}. ¡Felicitaciones! En los primeros meses una empresa nueva debe:</p>
<ul style="padding-left:18px">
<li><b>Habilitar la facturación electrónica</b> ante la DIAN antes de su primera venta.</li>
<li>Si contrata personal: <b>seguridad social y nómina electrónica</b> cada mes.</li>
<li>Presentar las declaraciones que salen en su RUT (IVA, retención en la fuente).</li>
<li><b>Renovar la matrícula</b> antes del 31 de marzo.</li>
</ul>
<p>En <b>Tributando</b> te llevamos la <b>contabilidad en la nube</b>, alimentada sola con tus facturas de la DIAN, la <b>nómina electrónica</b> y los impuestos, con un contador que lo revisa.</p>
{_resumen_propuesta(nombre.rstrip("."))}
<p>🧾 <b>Prueba la factura electrónica gratis:</b> te habilitamos ante la DIAN y te regalamos tus <b>primeras 5 facturas electrónicas</b>, sin compromiso.</p>
"""
    return asunto, _envolver(cuerpo, p.email, "Ver la propuesta", url_propuesta(p.email),
                             "Ver nuestro portafolio", url_portafolio(p.email))


# ---------------------------------------------------------------- envío
def _config_smtp() -> dict | None:
    from src.correo import cargar_config_email
    user, pwd = os.environ.get("PROSP_SMTP_USER", "").strip(), os.environ.get("PROSP_SMTP_PASS", "").strip()
    if not (user and pwd):
        return None
    cfg = dict(cargar_config_email())
    cfg.update({"user": user, "password": pwd, "remitente": user, "host": "smtp.gmail.com",
                "port": 465, "ssl": True, "remitente_nombre": "Edison · Tributando",
                "responder_a": user})
    return cfg


ETAPAS = (("", "Sin respuesta"), ("respondio", "Respondió"), ("propuesta", "Propuesta enviada"),
          ("cliente", "Cliente"), ("descartado", "Descartado"), ("rebotado", "Rebotó"))
DESDE_IMAP = "28-Sep-2026"          # inicio de la prospección


def _norm(email: str) -> str:
    """Gmail ignora los puntos del usuario: carnicosdelnorte.ge@ = carnicosdelnortege@."""
    email = (email or "").strip().lower()
    u, _, d = email.partition("@")
    if d in ("gmail.com", "googlemail.com"):
        u = u.split("+")[0].replace(".", "")
    return f"{u}@{d}"


def _abrir_smtp(cfg):
    import smtplib
    s = smtplib.SMTP_SSL(cfg.get("host", "smtp.gmail.com"), int(cfg.get("port", 465)), timeout=40)
    s.login(cfg["user"], cfg["password"])
    return s


def enviar_lote(limite: int | None = None) -> int:
    """Manda hasta `limite` correos a prospectos pendientes (los más recientes
    primero) por UNA sola conexión SMTP y con pausa entre correos.

    Antes se abría una conexión e inicio de sesión por correo y Gmail cortaba
    («Connection unexpectedly closed»): 1.438 quedaron como «error» aunque
    cientos sí habían salido. Ahora, si Gmail corta, se reintenta una vez con
    conexión nueva y, si vuelve a cortar, se PARA el lote y el resto queda
    pendiente para mañana; solo un destinatario rechazado queda en error.
    Apagado salvo PROSPECTOS_ON=1. Devuelve cuántos envió."""
    import smtplib
    import time
    if os.environ.get("PROSPECTOS_ON", "").strip() != "1":
        return 0
    cfg = _config_smtp()
    if not cfg:
        return 0
    from src.correo import armar_mensaje
    try:
        revisar_buzon(cfg)          # primero: errores viejos que sí salieron, respuestas y rebotes
    except Exception:  # noqa: BLE001
        db.session.rollback()
    limite = limite or int(os.environ.get("PROSPECTOS_POR_DIA", "150") or 150)
    pausa = float(os.environ.get("PROSPECTOS_PAUSA", "4") or 4)
    enviados, smtp = 0, None
    try:
        for p in (Prospecto.query.filter_by(estado="pendiente")
                  .order_by(Prospecto.fecha_matricula.desc()).limit(limite * 2).all()):
            if enviados >= limite:
                break
            if esta_de_baja(p.email):
                p.estado = "baja"
                db.session.commit()
                continue
            asunto, html = plantilla(p)
            msg = armar_mensaje(p.email, asunto, html, cfg)
            cortar = False
            for intento in (1, 2):
                try:
                    if smtp is None:
                        smtp = _abrir_smtp(cfg)
                    smtp.send_message(msg)
                    p.estado, p.enviado_en, p.error = "enviado", datetime.utcnow(), ""
                    enviados += 1
                    break
                except smtplib.SMTPRecipientsRefused as exc:
                    p.estado, p.error = "error", ("rechazado: " + str(exc))[:300]
                    break
                except (smtplib.SMTPException, OSError) as exc:
                    try:
                        smtp and smtp.close()
                    except Exception:  # noqa: BLE001
                        pass
                    smtp = None
                    if intento == 2:
                        cortar = True
                        p.error = ("corte (queda pendiente): " + str(exc))[:300]
            db.session.commit()
            if cortar:
                break
            time.sleep(pausa)
    finally:
        try:
            smtp and smtp.quit()
        except Exception:  # noqa: BLE001
            pass
    return enviados


# ---------------------------------------------------------------- buzón
def _imap(cfg):
    import imaplib
    m = imaplib.IMAP4_SSL("imap.gmail.com")
    m.login(cfg["user"], cfg["password"])
    return m


def _carpeta(m, atributo: str) -> str | None:
    """Nombre de la carpeta con ese atributo (\\Sent): en Gmail en español es
    «[Gmail]/Enviados»; se busca por el atributo para no depender del idioma."""
    _t, lineas = m.list()
    for ln in lineas or []:
        txt = ln.decode("utf-8", "ignore") if isinstance(ln, bytes) else str(ln)
        if atributo in txt:
            return txt.rsplit(' "/" ', 1)[-1].strip()
    return None


def _cabeceras(m, carpeta: str, campos: str) -> list:
    """Cabeceras pedidas de los mensajes de la carpeta desde DESDE_IMAP."""
    from email.parser import HeaderParser
    m.select(carpeta, readonly=True)
    _t, datos = m.search(None, f"SINCE {DESDE_IMAP}")
    ids = (datos[0] or b"").split()
    out = []
    for k in range(0, len(ids), 400):
        _t, resp = m.fetch(b",".join(ids[k:k + 400]), f"(BODY.PEEK[HEADER.FIELDS ({campos})])")
        for parte in resp or []:
            if isinstance(parte, tuple) and parte[1]:
                out.append(HeaderParser().parsestr(parte[1].decode("utf-8", "ignore")))
    return out


def revisar_buzon(cfg: dict | None = None) -> dict:
    """Lee contacto@ por IMAP y pone al día la prospección:
    - «error» que SÍ aparece en Enviados → enviado (no se le vuelve a escribir);
      el resto de «error» por corte de conexión → pendiente (se reintenta).
    - Respuestas en la bandeja de entrada de un prospecto → etapa «respondio».
    - Rebotes (X-Failed-Recipients) → etapa «rebotado»."""
    from email.utils import getaddresses
    cfg = cfg or _config_smtp()
    if not cfg:
        return {"error": "sin credenciales"}
    # Los que una revisión anterior pasó a pendiente sin haber podido leer
    # Enviados (conservan el mensaje del corte viejo): vuelven a «error» y se
    # concilian de nuevo abajo. Así nunca se le escribe dos veces a nadie.
    for p in Prospecto.query.filter(Prospecto.estado == "pendiente",
                                    Prospecto.error.like("Connection unexpectedly closed%")).all():
        p.estado = "error"
    db.session.commit()
    m = _imap(cfg)
    diag = {}
    try:
        enviados = set()
        sent = _carpeta(m, "\\Sent")
        candidatas = [c for c in (sent, '"[Gmail]/Enviados"', '"[Gmail]/Sent Mail"') if c]
        for c in candidatas:
            try:
                for h in _cabeceras(m, c, "TO"):
                    enviados.update(_norm(a) for _n, a in getaddresses(h.get_all("To", [])))
            except Exception as exc:  # noqa: BLE001
                diag.setdefault("fallos", []).append(f"{c}: {str(exc)[:80]}")
            if enviados:
                diag["carpeta"] = c
                break
        diag["direcciones_en_enviados"] = len(enviados)
        remitentes, fallidos = {}, set()
        for h in _cabeceras(m, "INBOX", "FROM DATE X-FAILED-RECIPIENTS"):
            for a in (h.get("X-Failed-Recipients") or "").split(","):
                if "@" in a:
                    fallidos.add(_norm(a))
            for _n, a in getaddresses(h.get_all("From", [])):
                remitentes.setdefault(_norm(a), h.get("Date", ""))
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass
    r = {"conciliados": 0, "a_pendiente": 0, "respondieron": 0, "rebotes": 0, **diag}
    # Sin una lectura creíble de Enviados NO se toca ningún «error»: pasarlos
    # a pendiente sería volver a escribirles a cientos que ya recibieron el correo.
    leer_ok = len(enviados) >= 20
    r["enviados_leidos"] = leer_ok
    for p in Prospecto.query.filter(Prospecto.estado.in_(("error", "enviado"))).all():
        n = _norm(p.email)
        if p.estado == "error" and leer_ok:
            if n in enviados:
                p.estado, p.error = "enviado", ""
                r["conciliados"] += 1
            elif "rechazado" not in (p.error or ""):
                p.estado = "pendiente"
                p.error = "no estaba en Enviados: " + (p.error or "")[:200]
                r["a_pendiente"] += 1
        if n in fallidos and p.etapa in ("", None):
            p.etapa = "rebotado"
            r["rebotes"] += 1
        elif n in remitentes and p.etapa in ("", None, "rebotado") and n not in fallidos:
            p.etapa, p.respondio_en = "respondio", datetime.utcnow()
            r["respondieron"] += 1
    db.session.commit()
    return r


def lista_crm(etapa: str | None = None, estado: str | None = None, q: str = "",
              limite: int = 300) -> list:
    qry = Prospecto.query
    if etapa == "vio":
        qry = qry.filter(Prospecto.visto_en.isnot(None))
    elif etapa is not None and etapa != "todas":
        qry = qry.filter(Prospecto.etapa == etapa)
    if estado:
        qry = qry.filter(Prospecto.estado == estado)
    if q:
        like = f"%{q.strip()}%"
        qry = qry.filter(db.or_(Prospecto.razon_social.ilike(like), Prospecto.email.ilike(like),
                                Prospecto.municipio.ilike(like), Prospecto.nit.ilike(like)))
    return qry.order_by(Prospecto.respondio_en.desc().nullslast(),
                        Prospecto.visto_en.desc().nullslast(),
                        Prospecto.fecha_matricula.desc()).limit(limite).all()


def poner_etapa(email: str, etapa: str, nota: str | None = None) -> bool:
    p = db.session.get(Prospecto, (email or "").strip().lower())
    if not p or etapa not in dict(ETAPAS):
        return False
    p.etapa = etapa
    if nota is not None:
        p.nota = nota.strip()[:500]
    db.session.commit()
    return True


def resumen() -> dict:
    q = db.session.query(Prospecto.segmento, Prospecto.estado, db.func.count()).group_by(
        Prospecto.segmento, Prospecto.estado).all()
    out = defaultdict(dict)
    for seg, est, n in q:
        out[seg][est] = n
    # Los errores agrupados por su mensaje (primeros 90 caracteres): sin esto
    # el panel solo decía «error: 1.372» y no había cómo saber si era el cupo
    # diario de Gmail, un correo inválido o una falla de conexión.
    errores = Counter()
    for (e,) in db.session.query(Prospecto.error).filter(Prospecto.estado == "error").all():
        errores[(e or "sin mensaje")[:90]] += 1
    return {"por_segmento": dict(out), "bajas": BajaCorreo.query.count(),
            "errores_top": errores.most_common(8),
            "por_etapa": dict(db.session.query(Prospecto.etapa, db.func.count())
                              .group_by(Prospecto.etapa).all()),
            "vieron_portafolio": Prospecto.query.filter(Prospecto.visto_en.isnot(None)).count(),
            "bienvenidas": Prospecto.query.filter(Prospecto.bienvenida_en.isnot(None)).count(),
            "bienvenida_encendida": os.environ.get("PROSP_BIENVENIDA_ON", "") == "1",
            "encendido": os.environ.get("PROSPECTOS_ON", "") == "1",
            "smtp": bool(_config_smtp()),
            "por_dia": int(os.environ.get("PROSPECTOS_POR_DIA", "150") or 150)}


# ---------------------------------------------------------------- WhatsApp: asesor de empresas
class WaProspecto(db.Model):
    """Qué número de WhatsApp corresponde a qué prospecto (lo identifica el asesor)."""
    __tablename__ = "wa_prospectos"
    remitente = db.Column(db.String(40), primary_key=True)
    email = db.Column(db.String(200), default="")
    nombre = db.Column(db.String(120), default="")
    creado = db.Column(db.DateTime, default=datetime.utcnow)
    propuesta_en = db.Column(db.DateTime)


def url_propuesta(email: str) -> str:
    from urllib.parse import quote
    base = os.environ.get("BASE_URL", "https://tributando.co").rstrip("/")
    return f"{base}/propuesta?e={quote(email)}&t={token_portafolio(email)}"


def enviar_propuesta_correo(p: Prospecto) -> bool:
    """Manda por correo (desde contacto@) el enlace a la propuesta personalizada."""
    cfg = _config_smtp()
    if not cfg or not p or not p.email:
        return False
    from src.correo import armar_mensaje
    nombre = (p.razon_social or "su empresa").strip()
    asunto = f"Propuesta de contabilidad para {nombre}"
    url = url_propuesta(p.email)
    cuerpo = f"""<p>Hola,</p>
<p>Gracias por escribirnos por WhatsApp. Aquí está la propuesta para <b>{nombre}</b>:</p>
<p><a href="{url}" style="display:inline-block;background:#37D38F;color:#0F2A22;font-weight:800;text-decoration:none;padding:12px 20px;border-radius:10px">Ver la propuesta</a></p>
<p>En resumen: <b>Plan Empresa Nueva por $875.000 al mes</b> (medio salario mínimo; cada año sube lo mismo que el mínimo), con el montaje incluido y nómina electrónica a $25.000 por empleado si la necesitan. La renta (una mensualidad) y la exógena (otra mensualidad) se cobran aparte. Y a medida que su empresa crece, nosotros crecemos con ella.</p>
<p>Edison Monsalve<br>Contador Público · Tributando.co · WhatsApp 333 247 0715</p>"""
    s = None
    try:
        s = _abrir_smtp(cfg)
        s.send_message(armar_mensaje(p.email, asunto, cuerpo, cfg))
        return True
    except Exception:  # noqa: BLE001
        return False
    finally:
        try:
            s and s.quit()
        except Exception:  # noqa: BLE001
            pass


def enviar_propuesta_ventaneria(p: Prospecto, nombre_rl: str = "") -> bool:
    """Propuesta para empresas de vidrio y aluminio: cotizador de ventanería
    (módulo aparte) + contabilidad, con botón al portafolio
    firmados, y de adjuntos la ventana desde foto y una cotización de ejemplo.
    Marca el prospecto como enviado y en etapa «propuesta» (el lote ya no le
    manda el correo general)."""
    if VENTANERIA_PAUSADA:
        return False
    cfg = _config_smtp()
    if not cfg or not p or not p.email or esta_de_baja(p.email):
        return False
    from src.correo import armar_mensaje
    razon = (p.razon_social or "su empresa").strip()
    ciudad = (p.municipio or "").strip().title()
    saludo = f"Buenos días, {nombre_rl}:" if nombre_rl else "Buenos días:"
    asunto = f"{razon}: cotice ventanas desde una foto y lleve su contabilidad en el mismo programa"
    cuerpo = f"""<p>{saludo}</p>
<p>Soy Edison Monsalve, contador público de Tributando.co. Vimos que <b>{razon}</b> arrancó hace poco{(' en ' + ciudad) if ciudad else ''}, y le escribo porque tenemos algo hecho justo para empresas de vidrio y aluminio:</p>
<ul style="padding-left:18px">
<li><b>Cotizador de ventanería:</b> escoge el diseño (corrediza, proyectante, fija…), pone las medidas y sale la cotización con perfiles, vidrio y accesorios calculados con sus precios.</li>
<li><b>Ventana desde una foto:</b> le toma una foto al vano y el sistema le muestra al cliente cómo queda la ventana instalada, sin modificar el espacio. Va un antes y después adjunto.</li>
<li><b>Por WhatsApp:</b> la cotización, la remisión o la factura le llegan al cliente en PDF por WhatsApp o por correo.</li>
<li><b>Contabilidad completa:</b> lo que cotiza y factura pasa a la contabilidad, con IVA, retención, nómina electrónica y declaraciones con la DIAN, con un contador detrás.</li>
</ul>
<p>El cotizador de ventanería es un módulo aparte de la contabilidad; con gusto le doy el valor en una videollamada de 15 minutos, donde se lo muestro con un diseño de su empresa.</p>"""
    html = _envolver(cuerpo, p.email, "Ver el portafolio y mi precio", url_portafolio(p.email))
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "propuestas")
    adjuntos = []
    # OJO: nunca adjuntar documentos de un cliente real (11-oct se fue una cotización
    # con el nombre, NIT y precios de Alumital). Solo material genérico.
    for nombre, archivo, mime in (("Ventana desde foto - antes y despues.jpg", "ventana-desde-foto.jpg", "image/jpeg"),):
        try:
            with open(os.path.join(base, archivo), "rb") as fh:
                adjuntos.append((nombre, fh.read(), mime))
        except OSError:
            pass
    s = None
    try:
        s = _abrir_smtp(cfg)
        s.send_message(armar_mensaje(p.email, asunto, html, cfg, adjuntos=adjuntos))
        p.estado, p.enviado_en, p.error = "enviado", datetime.utcnow(), ""
        p.etapa = "propuesta"
        db.session.commit()
        return True
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        p.error = ("propuesta ventanería: " + str(exc))[:300]
        db.session.commit()
        return False
    finally:
        try:
            s and s.quit()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------- ventanerías (1-nov-2026)
VENT_ORIGEN = "maps-ventaneria"
# 5-nov-2026 Edison: «bloquea el anuncio del cotizador». Mientras esté en True no sale
# ningún correo de ventanería a talleres (el cotizador está cerrado, ver bloqueos.py).
VENTANERIA_PAUSADA = False   # 8-nov-2026 Edison: «abre el cotizador para todos»
PIE_WEB = "Le escribimos porque el correo de su negocio aparece publicado en su página web."


def lista_ventanerias() -> list[dict]:
    """Talleres de aluminio de Antioquia (Google Maps, con aluminio confirmado y correo de su web)."""
    import json
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ventanerias_correo.json")
    try:
        return json.load(open(ruta, encoding="utf-8"))
    except OSError:
        return []


def plantilla_ventaneria(nombre: str, municipio: str = "") -> tuple[str, str]:
    from urllib.parse import quote
    asunto = f"{nombre}: cotice ventanas de aluminio en un minuto, desde el celular"
    donde = f" en {municipio}" if municipio else ""
    cuerpo = f"""<p>Buenos días:</p>
<p>Soy Edison Monsalve, de Tributando.co. Vimos a <b>{nombre}</b>{donde} en Google Maps y le escribo porque tenemos un programa hecho para talleres de aluminio y vidrio:</p>
<ul style="padding-left:18px">
<li><b>El precio sale solo:</b> escoge el diseño (corrediza, proyectante, puerta, cabina…), pone ancho y alto, y sale la cotización con perfiles, vidrio, accesorios y mano de obra, con sus propios precios.</li>
<li><b>Su cliente la ve en 3D</b> antes de aprobar y, con una foto del vano, ve cómo queda la ventana instalada.</li>
<li><b>Por WhatsApp:</b> la cotización le llega al cliente en PDF y la aprueba desde el celular.</li>
<li><b>Para el taller:</b> lista de cortes barra por barra, retales en bodega, abonos y agenda de instalación.</li>
</ul>
<p>Le dejo un video de 40 segundos del programa funcionando. Si me manda las medidas de una ventana que esté cotizando, se la devuelvo cotizada para que vea cómo queda. Los primeros 15 días son gratis.</p>"""
    wa = "https://wa.me/573332470715?text=" + quote(f"Hola, soy de {nombre}. Vi el correo del cotizador de ventanería.")
    return asunto, cuerpo, wa


def enviar_ventaneria(t: dict, smtp=None, cfg=None) -> str:
    """Manda la propuesta a UN taller y lo deja en el CRM (etapa «propuesta»). Devuelve el estado."""
    if VENTANERIA_PAUSADA:
        return "pausado"
    email = (t.get("email") or "").lower().strip()
    if not email:
        return "sin correo"
    if esta_de_baja(email):
        return "de baja"
    p = db.session.get(Prospecto, email)
    if p and p.origen == VENT_ORIGEN and p.estado == "enviado":
        return "ya enviado"
    if p and p.estado == "enviado":
        return "ya estaba en prospectos"
    cfg = cfg or _config_smtp()
    if not cfg:
        return "sin SMTP"
    from src.correo import armar_mensaje
    asunto, cuerpo, wa = plantilla_ventaneria(t.get("nombre") or "su taller", t.get("municipio") or "")
    html = _envolver(cuerpo, email, "Ver el video y el programa", URL + "/ventaneria",
                     "Escribir por WhatsApp", wa, pie=PIE_WEB)
    if p is None:
        p = Prospecto(email=email, segmento="empresa", origen=VENT_ORIGEN)
        db.session.add(p)
    p.razon_social, p.municipio = (t.get("nombre") or "")[:250], (t.get("municipio") or "")[:80]
    p.actividad, p.origen = "Ventanería en aluminio y vidrio", VENT_ORIGEN
    try:
        s = smtp or _abrir_smtp(cfg)
        s.send_message(armar_mensaje(email, asunto, html, cfg))
        p.estado, p.enviado_en, p.error, p.etapa = "enviado", datetime.utcnow(), "", "propuesta"
        db.session.commit()
        return "enviado"
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        return f"error: {exc}"[:200]
