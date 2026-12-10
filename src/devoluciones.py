"""Devolución de saldos a favor ante la DIAN (renta e IVA): plazos, requisitos y hoja de ruta.

Fuente de cada regla (verificada el 9-dic-2026 en dian.gov.co, «Devoluciones o compensaciones»):
- Plazo para pedir: art. 854 E.T., dos años después del vencimiento del término para declarar.
- Términos de la DIAN: art. 855 (50 días; 30 para IVA de 477, 468-1, 468-3 y 481 con OEA;
  15 en la devolución automática, par. 5 y Decreto 963 de 2020) y art. 860 (20 con garantía).
- Pago: art. 862, TIDIS cuando el saldo supera 1.000 UVT; si no, abono en cuenta.
- Requisitos: arts. 1.6.1.21.13, .14, .15, .16 y 1.6.1.25.7 del Decreto 1625 de 2016 y
  Resolución 151 de 2012 (formatos 010, 1220, 2613, 1439).
- Rechazo e inadmisión: art. 857 E.T.; reconsideración en 2 meses (art. 720).
Los días de la DIAN se cuentan hábiles (sin sábados, domingos ni festivos de Colombia).
"""
from __future__ import annotations

import io
from datetime import date, timedelta

from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

UVT = {2024: 47_065, 2025: 49_799, 2026: 52_374}

TIPOS = {
    "renta_pn": "Renta persona natural (formulario 210)",
    "renta_pj": "Renta persona jurídica (formulario 110)",
    "iva": "IVA (formulario 300)",
}

# Quién puede pedir en devolución un saldo a favor de IVA (DIAN, «Devolución o compensación
# del saldo a favor del IVA»). El resto solo lo puede imputar en el periodo siguiente.
CALIDADES_IVA = {
    "481": "Exportador o responsable del art. 481 E.T.",
    "481_oea": "Responsable del art. 481 con calidad de Operador Económico Autorizado",
    "477": "Productor de bienes exentos (art. 477 E.T.)",
    "468": "Responsable de bienes o servicios de los arts. 468-1 o 468-3 E.T.",
    "retenciones": "Saldo originado en retenciones de IVA que le practicaron",
    "ninguna": "Ninguna de las anteriores",
}

_MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]


# ---------------------------------------------------------------------------
# Calendario: festivos de Colombia (Ley 51 de 1983) y días hábiles
# ---------------------------------------------------------------------------
def _pascua(a: int) -> date:
    g = a % 19
    c = a // 100
    h = (c - c // 4 - (8 * c + 13) // 25 + 19 * g + 15) % 30
    i = h - (h // 28) * (1 - (h // 28) * (29 // (h + 1)) * ((21 - g) // 11))
    j = (a + a // 4 + i + 2 - c + c // 4) % 7
    l = i - j
    m = 3 + (l + 40) // 44
    d = l + 28 - 31 * (m // 4)
    return date(a, m, d)


def _lunes(f: date) -> date:
    return f + timedelta(days=(7 - f.weekday()) % 7)


def festivos(a: int) -> set[date]:
    p = _pascua(a)
    fijos = {date(a, 1, 1), date(a, 5, 1), date(a, 7, 20), date(a, 8, 7), date(a, 12, 8),
             date(a, 12, 25), p - timedelta(days=3), p - timedelta(days=2)}
    lunes = {_lunes(date(a, m, d)) for m, d in ((1, 6), (3, 19), (6, 29), (8, 15), (10, 12),
                                                (11, 1), (11, 11))}
    lunes |= {p + timedelta(days=43), p + timedelta(days=64), p + timedelta(days=71)}
    return fijos | lunes


def sumar_habiles(desde: date, n: int) -> date:
    f, cuenta, cache = desde, 0, {}
    while cuenta < n:
        f += timedelta(days=1)
        if f.year not in cache:
            cache[f.year] = festivos(f.year)
        if f.weekday() < 5 and f not in cache[f.year]:
            cuenta += 1
    return f


def _dos_anios(f: date) -> date:
    try:
        return f.replace(year=f.year + 2)
    except ValueError:                       # 29 de febrero
        return f.replace(year=f.year + 2, day=28)


def fecha_txt(f: date) -> str:
    return f"{f.day} de {_MESES[f.month]} de {f.year}"


def pesos(v: float) -> str:
    return "$ " + f"{int(round(v)):,}".replace(",", ".")


# ---------------------------------------------------------------------------
# Cálculo
# ---------------------------------------------------------------------------
def calcular(d: dict, hoy: date | None = None) -> dict:
    """d: tipo, periodo, vencimiento (date), saldo (int), juridica (bool), apoderado,
    firma, garantia, automatica, arrastre, cambio_rl (bools), calidad_iva (str)."""
    hoy = hoy or date.today()
    tipo = d["tipo"]
    es_iva = tipo == "iva"
    juridica = tipo == "renta_pj" or bool(d.get("juridica"))
    saldo = int(d.get("saldo") or 0)
    venc = d["vencimiento"]
    limite = _dos_anios(venc)
    dias_quedan = (limite - hoy).days
    alertas, bloqueo = [], None

    calidad = d.get("calidad_iva") or ""
    if es_iva and calidad == "ninguna":
        bloqueo = ("Con esa calidad el saldo a favor de IVA no se puede pedir en devolución: "
                   "solo se imputa en la declaración del periodo siguiente.")
    if dias_quedan < 0:
        bloqueo = (f"El plazo para pedirlo venció el {fecha_txt(limite)}. Una solicitud "
                   "extemporánea se rechaza en forma definitiva (art. 857 E.T.).")
    elif dias_quedan <= 60:
        alertas.append(f"Quedan solo {dias_quedan} días para pedirlo: el plazo vence el "
                       f"{fecha_txt(limite)}.")
    if d.get("automatica") and not d.get("firma"):
        alertas.append("La devolución automática solo se puede pedir por el servicio informático, "
                       "con firma electrónica.")

    # Término de la DIAN (días hábiles desde la radicación en debida forma)
    if d.get("automatica") and d.get("firma"):
        dias, base = 15, "devolución automática (art. 855 par. 5)"
    elif d.get("garantia"):
        dias, base = 20, "con garantía a favor de la DIAN (art. 860)"
    elif es_iva and calidad in ("477", "468", "481_oea"):
        dias, base = 30, "IVA de productores exentos, 468-1/468-3 u OEA (art. 855 par. 4)"
    else:
        dias, base = 50, "término general (art. 855)"
    radica = hoy if dias_quedan >= 0 else None
    estimada = sumar_habiles(radica, dias) if radica else None

    uvt = UVT.get(hoy.year) or UVT[max(UVT)]
    tope = 1000 * uvt
    tidis = saldo > tope
    pago = (f"En TIDIS (títulos), porque el saldo supera 1.000 UVT ({pesos(tope)}). Se abren en la "
            "entidad financiera que indique en la solicitud y valen un año."
            if tidis else
            f"Abono a la cuenta corriente o de ahorros de la certificación bancaria (el saldo no "
            f"supera 1.000 UVT, {pesos(tope)}).")

    req = [("Formato 010, solicitud de devolución o compensación",
            "En el servicio informático de la DIAN sale prellenado con el RUT y la obligación financiera.")]
    req.append(("RUT formalizado y actualizado",
                "Sin suspensión ni cancelación hasta que la DIAN decida; la dirección de la solicitud "
                "debe ser la del RUT. Lo mismo para el representante legal y el apoderado."))
    req.append(("Certificación bancaria de cuenta corriente o de ahorros activa",
                "A nombre del titular del saldo, de entidad vigilada por la Superfinanciera, con "
                "expedición no mayor a un mes."))
    if juridica:
        req.append(("Certificado de existencia y representación legal",
                    "La DIAN lo verifica en el RUES; debe estar actualizado."))
        if d.get("cambio_rl"):
            req.append(("Certificado histórico de la Cámara de Comercio",
                        "Porque el representante legal o el revisor fiscal de hoy no son los que "
                        "firmaron la declaración."))
    if not es_iva:
        n = "por el año de la solicitud y uno por cada año del que viene arrastrado el saldo" \
            if d.get("arrastre") else "por el año de la solicitud"
        req.append(("Formato 1220, relación de retenciones y autorretenciones a título de renta",
                    f"Uno {n} (art. 1.6.1.21.14)."))
        if d.get("automatica"):
            req.append(("Formato 2613, relación de costos, gastos y deducciones",
                        "Soportados con factura electrónica con validación previa; lo exige la "
                        "devolución automática."))
    else:
        req.append(("Formato 1439, relación de impuestos descontables",
                    "Según la Resolución 151 de 2012."))
    if d.get("apoderado"):
        req.append(("Poder otorgado en debida forma",
                    "Copia del poder al apoderado (abajo va un modelo)."))
    if d.get("garantia"):
        req.append(("Garantía a favor de la Nación – DIAN y recibo de pago de la prima",
                    "Bancaria o de compañía de seguros (art. 860). El original se radica en la "
                    "seccional dentro de los 5 días hábiles siguientes a iniciar el trámite virtual."))

    if d.get("firma"):
        pasos = [
            "Entrar a MUISCA con firma electrónica y abrir el Servicio Informático de Devoluciones.",
            "Escoger la declaración, revisar el formato 010 prellenado y cargar los formatos "
            "(1220 / 2613 / 1439, según el caso).",
            "Anexar en PDF la certificación bancaria y los demás documentos.",
            "Si tiene deudas con la DIAN, seleccionarlas en «Compensación»; si no, la DIAN compensa de oficio.",
            "Firmar y radicar. El sistema asigna la seccional y da el número de radicado.",
        ]
    else:
        pasos = [
            "Diligenciar el formato 010 y reunir los documentos en un PDF de máximo 20 MB por envío.",
            "Enviarlo al buzón de devoluciones de la seccional donde se presentó la declaración "
            "inicial. Asunto: «Solicitud Devolución - Nombre o razón social - NIT - envío No. 001 - fecha».",
            "En algunas seccionales se pide cita antes; el envío se hace el día y la hora de la cita.",
            "Guardar el correo con el número de radicado que devuelve la DIAN.",
        ]
    pasos.append(f"Esperar la resolución: {dias} días hábiles, {base}.")

    return {
        "tipo": tipo, "tipo_txt": TIPOS[tipo], "periodo": d.get("periodo") or "",
        "saldo": saldo, "saldo_txt": pesos(saldo), "vencimiento": venc,
        "limite": limite, "limite_txt": fecha_txt(limite), "dias_quedan": dias_quedan,
        "dias_dian": dias, "base_dian": base, "radica": radica,
        "estimada": estimada, "estimada_txt": fecha_txt(estimada) if estimada else "",
        "pago": pago, "tidis": tidis, "uvt": uvt, "requisitos": req, "pasos": pasos,
        "alertas": alertas, "bloqueo": bloqueo, "es_iva": es_iva,
        "calidad_txt": CALIDADES_IVA.get(calidad, "") if es_iva else "",
    }


INADMISION = [
    "La declaración se tiene por no presentada (arts. 580 y 650-1 E.T.).",
    "La solicitud no trae todos los requisitos formales.",
    "La declaración tiene error aritmético.",
    "Se imputó un saldo a favor del periodo anterior distinto al declarado.",
]


# ---------------------------------------------------------------------------
# PDF: hoja de ruta
# ---------------------------------------------------------------------------
def generar_pdf(d: dict, r: dict) -> bytes:
    base = dict(fontName="Helvetica", fontSize=10, leading=13.5)
    E = {
        "tit": ParagraphStyle("tit", fontName="Helvetica-Bold", fontSize=14, leading=18,
                              alignment=TA_CENTER, spaceAfter=4),
        "sub": ParagraphStyle("sub", alignment=TA_CENTER, textColor="#555555", spaceAfter=12, **base),
        "cap": ParagraphStyle("cap", fontName="Helvetica-Bold", fontSize=11, leading=14,
                              spaceBefore=10, spaceAfter=5),
        "p": ParagraphStyle("p", alignment=TA_JUSTIFY, spaceAfter=4, **base),
        "c": ParagraphStyle("c", **base),
    }
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=LETTER, leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm,
                            title="Hoja de ruta de la devolución")
    nombre = (d.get("nombre") or "").strip()
    nit = (d.get("nit") or "").strip()
    h = [Paragraph("Hoja de ruta para pedir la devolución del saldo a favor", E["tit"]),
         Paragraph(f"Preparada el {fecha_txt(date.today())}", E["sub"])]

    filas = [["Solicitante", f"{nombre} · NIT/C.C. {nit}" if nit else nombre or "—"],
             ["Impuesto", r["tipo_txt"] + (f" · {r['periodo']}" if r["periodo"] else "")],
             ["Saldo a favor", r["saldo_txt"]],
             ["Vencimiento para declarar", fecha_txt(r["vencimiento"])],
             ["Plazo máximo para pedirlo", r["limite_txt"]]]
    if r["estimada"]:
        filas.append(["Si se radica hoy, la DIAN decide a más tardar",
                      f"{r['estimada_txt']} ({r['dias_dian']} días hábiles)"])
    if r["es_iva"]:
        filas.append(["Calidad del responsable", r["calidad_txt"]])
    t = Table([[Paragraph(a, E["c"]), Paragraph(b, E["c"])] for a, b in filas],
              colWidths=[6.2 * cm, 10.4 * cm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, "#bbbbbb"),
                           ("BACKGROUND", (0, 0), (0, -1), "#f1f1f1"),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    h.append(t)

    if r["bloqueo"]:
        h += [Paragraph("Atención", E["cap"]), Paragraph(r["bloqueo"], E["p"])]
    for a in r["alertas"]:
        h.append(Paragraph("• " + a, E["p"]))

    h.append(Paragraph("Documentos que van con la solicitud", E["cap"]))
    for i, (a, b) in enumerate(r["requisitos"], 1):
        h.append(Paragraph(f"☐ <b>{a}.</b> {b}", E["p"]))

    h.append(Paragraph("Cómo se radica", E["cap"]))
    for i, p in enumerate(r["pasos"], 1):
        h.append(Paragraph(f"{i}. {p}", E["p"]))

    h += [Paragraph("Cómo paga la DIAN", E["cap"]), Paragraph(r["pago"], E["p"])]

    h.append(Paragraph("Para que no la inadmitan (art. 857 E.T.)", E["cap"]))
    for c in INADMISION:
        h.append(Paragraph("• " + c, E["p"]))
    h.append(Paragraph("Si la inadmiten, se presenta una nueva dentro del mes siguiente, corrigiendo "
                       "la causa. Si la rechazan o la niegan, procede el recurso de reconsideración "
                       "dentro de los dos meses siguientes a la notificación (art. 720 E.T.).", E["p"]))

    if d.get("apoderado"):
        h.append(Paragraph("Modelo de poder", E["cap"]))
        ap = (d.get("apoderado_nombre") or "_______________________").strip()
        apd = (d.get("apoderado_doc") or "_______________").strip()
        h.append(Paragraph(
            f"Señores DIRECCIÓN DE IMPUESTOS Y ADUANAS NACIONALES – DIAN. Yo, {nombre or '__________________'}, "
            f"identificado(a) con NIT/C.C. {nit or '______________'}, confiero poder especial, amplio y "
            f"suficiente a {ap}, identificado(a) con C.C. {apd}, para que en mi nombre radique, tramite y "
            f"lleve hasta su terminación la solicitud de devolución y/o compensación del saldo a favor "
            f"liquidado en la declaración de {r['tipo_txt'].split(' (')[0].lower()}"
            f"{(' del periodo ' + r['periodo']) if r['periodo'] else ''}, por {r['saldo_txt']}; y para que "
            f"reciba notificaciones, aporte documentos, responda requerimientos e interponga recursos.",
            E["p"]))
        h.append(Spacer(1, 26))
        firmas = Table([["______________________________", "______________________________"],
                        ["Poderdante", "Acepto, apoderado"]], colWidths=[8.3 * cm, 8.3 * cm])
        firmas.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"),
                                    ("FONTSIZE", (0, 0), (-1, -1), 9.5)]))
        h.append(firmas)

    h += [Spacer(1, 12), Paragraph(
        "Esta hoja de ruta orienta el trámite; no reemplaza el formato 010 ni la revisión de la "
        "declaración. Fuentes: arts. 854, 855, 857, 860 y 862 del E.T.; arts. 1.6.1.21.13 a 1.6.1.21.16 "
        "y 1.6.1.25.7 del Decreto 1625 de 2016; Resolución 151 de 2012. Tributando.co", E["sub"])]
    doc.build(h)
    return buf.getvalue()
