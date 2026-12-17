"""Planes de WorldPeak Travel Agency para su página (/muestra/worldpeak) y su asesor 24/7.

Los datos viven en worldpeak_planes.json (tomados de sus flyers de Instagram y de los
programas que Emily envía por WhatsApp). Este módulo deja solo lo vigente: las salidas
cuya fecha de inicio ya pasó no se muestran, y el «desde» se calcula con lo que queda.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

_RUTA = Path(__file__).with_name("worldpeak_planes.json")
_MESES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7,
          "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}
_RE_FECHA = re.compile(r"(\d{1,2})(?:\s+de\s+([a-záéíóú]+))?", re.I)
_RE_PRECIO = re.compile(r"^(\$|USD\s)([\d.]+)$")


def hoy_colombia() -> date:
    return (datetime.now(timezone.utc) - timedelta(hours=5)).date()


def _cargar() -> list[dict]:
    return json.loads(_RUTA.read_text(encoding="utf-8"))


def _mes(palabra: str | None) -> int | None:
    return _MESES.get((palabra or "")[:3].lower()) if palabra else None


def _anio(mes: int, texto: str) -> int:
    """Los flyers se publicaron en oct-2026: oct–dic sin año son de 2026, ene–sep de 2027."""
    m = re.search(r"\b(20\d\d)\b", texto)
    if m and mes < 10:
        return int(m.group(1))
    return 2026 if mes >= 10 else 2027


def inicio_fecha(texto: str) -> date | None:
    """Primer día de un rango como «30 de oct al 2 de nov» o «24 al 28 de marzo de 2027».
    En «Del 2 de enero al … 30 de abril» (temporada) devuelve el último día."""
    t = (texto or "").strip()
    partes = [(int(d), m) for d, m in _RE_FECHA.findall(t)]
    partes = [(d, m) for d, m in partes if 1 <= d <= 31]
    if not partes:
        return None
    temporada = t.lower().startswith("del ")
    con_mes = [(i, _mes(m)) for i, (_, m) in enumerate(partes) if _mes(m)]
    if not con_mes:
        return None
    if temporada:
        i, mes = con_mes[-1]
    else:
        i, mes = 0, con_mes[0][1]
    dia = partes[i][0]
    try:
        return date(_anio(mes, t), mes, dia)
    except ValueError:
        return None


def _vigente(texto: str | None, hoy: date) -> bool:
    f = inicio_fecha(texto or "")
    return f is None or f >= hoy


def _precio(txt: str):
    m = _RE_PRECIO.match((txt or "").strip())
    if not m:
        return None
    return (m.group(1).strip(), int(m.group(2).replace(".", "")))


def _fmt(moneda: str, valor: int) -> str:
    s = f"{valor:,}".replace(",", ".")
    return f"${s}" if moneda == "$" else f"USD {s}"


def _desde(salidas: list[dict]):
    """Menor precio publicado entre las salidas vigentes (pesos antes que dólares)."""
    mejor = None
    for s in salidas:
        cols = s["columnas"]
        for fila in s["filas"]:
            if fila and fila[0].lower().startswith(("suplemento", "opcional")):
                continue
            for j, celda in enumerate(fila[1:], start=1):
                if j < len(cols) and re.search(r"niñ|infant", cols[j], re.I):
                    continue      # el «desde» es la tarifa de adulto
                p = _precio(celda)
                if not p:
                    continue
                clave = (p[0] != "$", p[1])
                if mejor is None or clave < mejor[0]:
                    col = cols[j] if j < len(cols) else ""
                    mejor = (clave, _fmt(*p), col)
    if not mejor:
        return None, None
    col = re.sub(r"\s*desde$", "", mejor[2], flags=re.I).strip()
    sub = "por persona" if col.lower() in ("", "desde", "por persona", "precio") else f"{col.lower()}, por persona"
    return mejor[1], sub


def planes(hoy: date | None = None) -> list[dict]:
    """Planes con solo las salidas vigentes a `hoy` (por defecto, hoy en Colombia)."""
    hoy = hoy or hoy_colombia()
    salida = []
    for p in _cargar():
        vivas = []
        for s in p["salidas"]:
            s = dict(s)
            if s.get("fecha") and not _vigente(s["fecha"], hoy):
                continue
            if s.get("fechas"):
                s["fechas"] = [f for f in s["fechas"] if _vigente(f, hoy)]
                if not s["fechas"]:
                    continue
            if s["columnas"] and s["columnas"][0] == "Fecha":
                s["filas"] = [f for f in s["filas"] if _vigente(f[0], hoy)]
                if not s["filas"]:
                    continue
            vivas.append(s)
        p = dict(p, salidas=vivas)
        fechas = []
        for s in vivas:
            if s.get("fechas"):
                fechas += s["fechas"]
            elif s["columnas"] and s["columnas"][0] == "Fecha":
                fechas += [f[0] for f in s["filas"]]
            elif s.get("fecha") and inicio_fecha(s["fecha"]) and not s["fecha"].lower().startswith("del "):
                fechas.append(s["fecha"].split(" · ")[0])
        p["proximas"], p["mas_fechas"] = fechas[:3], max(0, len(fechas) - 3)
        p["desde"], p["desde_sub"] = _desde(vivas)
        p["sin_fechas"] = not vivas
        salida.append(p)
    return salida


def texto_para_agente(hoy: date | None = None) -> str:
    """Los planes vigentes en texto plano, para el asesor 24/7."""
    lineas = []
    for p in planes(hoy):
        tipo = "internacional" if p["tipo"] == "int" else "nacional"
        cab = f"- {p['nombre']} ({tipo}): {p['resumen']}. {p['incluye_corto']}."
        if p["desde"]:
            cab += f" Desde {p['desde']} ({p['desde_sub']})."
        if p["sin_fechas"]:
            cab += " Las fechas publicadas ya pasaron: las próximas salidas y precios los confirma un asesor."
        lineas.append(cab)
        for s in p["salidas"]:
            partes = [x for x in (s.get("titulo"), s.get("fecha")) if x]
            if s.get("fechas"):
                partes.append("fechas: " + ", ".join(s["fechas"]))
            filas = []
            for f in s["filas"]:
                precios = ", ".join(f"{c} {v}" for c, v in zip(s["columnas"][1:], f[1:]))
                filas.append(f"{f[0]}: {precios}")
            txt = "  · " + " — ".join(partes) + (": " if partes else "") + "; ".join(filas) + "."
            if s.get("nota"):
                txt += " " + s["nota"]
            lineas.append(txt)
        for campo, titulo in (("itinerario", "Itinerario"), ("experiencias", "Experiencias")):
            if p.get(campo):
                lineas.append(f"  · {titulo}: " + " ".join(f"{a}: {b}" for a, b in p[campo]))
        for campo, titulo in (("incluye", "Incluye"), ("no_incluye", "No incluye"), ("alojamiento", "Alojamiento"),
                              ("observaciones", "Observaciones"), ("ninos", "Tarifas de niños"),
                              ("recomendaciones", "Recomendaciones")):
            if p.get(campo):
                lineas.append(f"  · {titulo}: " + " ".join(p[campo]))
    return "\n".join(lineas)
