"""Pruebas A/B de título o miniatura en un Short de YouTube.
YouTube no deja usar su prueba A/B en Shorts, así que se alternan las dos opciones en turnos iguales y se
comparan las vistas por hora. El orden de cada par de turnos (AB o BA) se va cambiando para que ni la hora del día
ni la caída natural de un video favorezcan a una opción."""
import datetime as dt
import itertools
import math

REVISIONES = {8: .01, 14: .045}  # pares completos -> qué tan improbable debe ser la diferencia por azar


def orden(par):
    return (0, 1) if bin(par).count("1") % 2 == 0 else (1, 0)


def pares(p):
    """Logaritmo de (ritmo de B / ritmo de A) en cada par de turnos completo y válido."""
    g = {}
    for b in p["bloques"]:
        if b.get("hasta") and b["vale"]:
            horas = (dt.datetime.fromisoformat(b["hasta"]) - dt.datetime.fromisoformat(b["desde"])).total_seconds() / 3600
            g.setdefault(b["par"], {})[b["op"]] = (max(0, b["v1"] - b["v0"]) + .5) / horas
    return [math.log(x[1] / x[0]) for x in g.values() if len(x) == 2]


def azar(x):
    """Probabilidad de ver una diferencia así, o mayor, si las dos opciones rindieran igual (cambio de signos exacto)."""
    s = abs(sum(x)) - 1e-9
    todos = [abs(sum(a * b for a, b in zip(x, c))) for c in itertools.product((1, -1), repeat=len(x))]
    return sum(y >= s for y in todos) / len(todos)


def evaluar(p):
    x = pares(p)
    vistas = [sum(max(0, b["v1"] - b["v0"]) for b in p["bloques"] if b.get("hasta") and b["vale"] and b["op"] == o) for o in (0, 1)]
    r = {"pares": len(x), "vistas": vistas, "mejora": math.exp(sum(x) / len(x)) - 1 if x else None, "ganadora": None}
    if len(x) in REVISIONES and azar(x) <= REVISIONES[len(x)]:
        r["ganadora"] = 1 if sum(x) > 0 else 0
    r["fin"] = r["ganadora"] is not None or len(x) >= max(REVISIONES)
    return r


def paso(p, ahora, aplicar, vistas):
    """Avanza una prueba si le toca. Devuelve True si cambió algo."""
    ult = p["bloques"][-1] if p["bloques"] else None
    if p["estado"] == "corriendo" and ult and not ult.get("hasta"):
        horas = (ahora - dt.datetime.fromisoformat(ult["desde"])).total_seconds() / 3600
        if horas < p["horas"]:
            return False
        ult.update(v1=vistas(), hasta=ahora.isoformat(timespec="seconds"), vale=horas <= p["horas"] * 1.5)
        p["resultado"] = evaluar(p)
        if p["resultado"]["fin"]:
            p["estado"], p["terminada"] = "cerrando", ult["hasta"]
    if p["estado"] == "cerrando":
        aplicar(p.get("resultado", {}).get("ganadora") or 0)  # sin diferencia clara, queda la A
        p["estado"] = "terminada"
        return True
    par, puesto = 0, 0
    if ult:
        mios = [b for b in p["bloques"] if b["par"] == ult["par"]]
        # Si el panel estuvo apagado y un turno se alargó, ese par no cuenta y se empieza otro.
        par, puesto = (ult["par"], 1) if len(mios) == 1 and ult["vale"] else (ult["par"] + 1, 0)
    op = orden(par)[puesto]
    aplicar(op)
    p["bloques"].append({"op": op, "par": par, "desde": ahora.isoformat(timespec="seconds"), "v0": vistas()})
    return True
