"""Conversaciones del asesor 24/7 de las páginas de muestra (17-dic-2026, pedido de WorldPeak).

Cada visitante que escribe al asesor queda guardado como una conversación (por la
«sesión» que el navegador genera al abrir la página). El dueño de la página las lee
en /muestra/<slug>/chats con un enlace firmado (sin usuario ni clave guardados aquí).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import datetime, timedelta, timezone

from flask import Blueprint, Response, abort, has_request_context, render_template, request

from src.auth import db

MAX_MENSAJES = 200            # por conversación
_RE_SESION = re.compile(r"^[A-Za-z0-9_-]{8,40}$")

bp = Blueprint("muestra_chats", __name__)

# Pregunta de autorización de datos que el asesor muestra antes de chatear
# (texto de Emily, WorldPeak, 17-dic-2026). Si el visitante dice «Sí, autorizo»,
# el navegador manda «autorizo_datos» (fecha ISO) y aquí queda como prueba.
AUTORIZACION = {
    "worldpeak": ("¿Autorizas a WORLDPEAK TRAVEL AGENCY S.A.S. para recolectar, almacenar, utilizar y "
                  "tratar tus datos personales con el fin de gestionar tus solicitudes, cotizaciones, "
                  "reservas y servicios turísticos, de acuerdo con nuestra Política de Tratamiento de "
                  "Datos Personales? Al responder SÍ, declaras que conoces y aceptas dicha política."),
}


def _autorizo_del_pedido(ahora: datetime) -> str | None:
    """Fecha ISO en que el visitante autorizó (la que mandó el navegador, si es creíble)."""
    if not has_request_context():
        return None
    v = (request.get_json(silent=True) or {}).get("autorizo_datos")
    if not isinstance(v, str) or not v.strip():
        return None
    try:
        dt = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if abs((ahora - dt).total_seconds()) > 400 * 86400:
            dt = ahora
    except ValueError:
        dt = ahora
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


class MuestraChat(db.Model):
    __tablename__ = "muestra_chats"
    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(60), index=True, nullable=False)
    sesion = db.Column(db.String(40), index=True, nullable=False)
    mensajes = db.Column(db.Text, default="[]")     # [{"rol": "user"|"assistant", "texto": "", "t": iso}]
    n = db.Column(db.Integer, default=0)
    pagina = db.Column(db.String(200), default="")
    creada = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    ultima = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), index=True)


def token(slug: str) -> str:
    from src.prospectos import _secreto
    return hmac.new(_secreto(), ("chats-muestra|" + slug).encode(), hashlib.sha256).hexdigest()[:24]


def url_chats(slug: str) -> str:
    from src.prospectos import URL
    return f"{URL}/muestra/{slug}/chats?t={token(slug)}"


def token_valido(slug: str, t: str | None) -> bool:
    return bool(t) and hmac.compare_digest(str(t), token(slug))


def sesion_valida(s) -> str | None:
    return s if isinstance(s, str) and _RE_SESION.match(s) else None


def guardar(slug: str, sesion: str | None, pregunta: str, respuesta: str, pagina: str = "") -> None:
    """Agrega la pregunta y la respuesta a la conversación de esa sesión (la crea si no existe)."""
    sesion = sesion_valida(sesion)
    if not sesion:
        return
    ahora = datetime.now(timezone.utc)
    chat = MuestraChat.query.filter_by(slug=slug, sesion=sesion).first()
    if chat is None:
        chat = MuestraChat(slug=slug, sesion=sesion, mensajes="[]", n=0, pagina=(pagina or "")[:200], creada=ahora)
        db.session.add(chat)
    msgs = json.loads(chat.mensajes or "[]")
    t = ahora.isoformat(timespec="seconds")
    autorizo = _autorizo_del_pedido(ahora) if slug in AUTORIZACION else None
    if autorizo and not any(m.get("consentimiento") for m in msgs):
        msgs[:0] = [{"rol": "assistant", "texto": AUTORIZACION[slug], "t": autorizo, "consentimiento": True},
                    {"rol": "user", "texto": "Sí, autorizo", "t": autorizo, "consentimiento": True}]
    msgs.append({"rol": "user", "texto": (pregunta or "")[:2000], "t": t})
    msgs.append({"rol": "assistant", "texto": (respuesta or "")[:4000], "t": t})
    cons = [m for m in msgs if m.get("consentimiento")]
    resto = [m for m in msgs if not m.get("consentimiento")]
    msgs = cons + resto[-(MAX_MENSAJES - len(cons)):]
    chat.mensajes = json.dumps(msgs, ensure_ascii=False)
    chat.n = len(msgs)
    chat.ultima = ahora
    db.session.commit()


# Celular colombiano que el visitante deja en el chat: 3xx xxx xxxx, con o sin +57,
# espacios, puntos o guiones.
_RE_CEL = re.compile(r"(?<!\d)(?:\+?57[\s.-]*)?(3\d{2})[\s.-]*(\d{3})[\s.-]*(\d{4})(?!\d)")


def whatsapp_de(mensajes: list[dict]) -> str | None:
    """El último celular que el visitante escribió en la conversación, como «3xx xxx xxxx»."""
    for m in reversed(mensajes):
        if m.get("rol") != "user":
            continue
        hallados = _RE_CEL.findall(m.get("texto") or "")
        if hallados:
            a, b, c = hallados[-1]
            return f"{a} {b} {c}"
    return None


def _hora_col(dt: datetime | None) -> str:
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (dt - timedelta(hours=5)).strftime("%d/%m/%Y %I:%M %p").replace("AM", "a. m.").replace("PM", "p. m.")


@bp.get("/muestra/<slug>/chats")
def ver_chats(slug):
    from src.agentes_muestra import AGENTES
    t = request.args.get("t")
    if slug not in AGENTES or not token_valido(slug, t):
        abort(404)
    filas = MuestraChat.query.filter_by(slug=slug).order_by(MuestraChat.ultima.desc()).limit(500).all()
    chats = []
    for c in filas:
        msgs = json.loads(c.mensajes or "[]")
        for m in msgs:
            m["hora"] = _hora_col(datetime.fromisoformat(m["t"])) if m.get("t") else ""
        primera = next((m["texto"] for m in msgs if m["rol"] == "user" and not m.get("consentimiento")), "")
        chats.append({"id": c.id, "inicio": _hora_col(c.creada), "ultima": _hora_col(c.ultima),
                      "preguntas": sum(1 for m in msgs if m["rol"] == "user" and not m.get("consentimiento")),
                      "autorizo": next((m["hora"] for m in msgs if m.get("consentimiento")), ""),
                      "primera": primera, "mensajes": msgs, "whatsapp": whatsapp_de(msgs)})
    html = render_template("muestras/chats_muestra.html", chats=chats, slug=slug,
                           nombre={"worldpeak": "WorldPeak Travel Agency"}.get(slug, slug))
    resp = Response(html, mimetype="text/html")
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp
