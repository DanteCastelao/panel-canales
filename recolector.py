"""Suma una lectura al estado. Uso: python recolector.py estado.json"""
import datetime as dt
import json
import pathlib
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nube
from lectores import LECTORES

F = pathlib.Path(sys.argv[1])
CUENTAS = {
    "propio": {"yt": {"canal": "UC7O-HGT_zzGdniedNtt4d9Q"}, "ig": {"usuario": "asiseconstruia"}, "tt": {"usuario": "asiseconstruia"}},
    "militar": {"yt": {"canal": "UCFGkPNKESCodyK33Xmxd9vA"}, "ig": {"usuario": "militarpordentro"}, "tt": {"usuario": "militarpordentro3d"}},
    "amigo": {"yt": {"canal": "UCl09zf6f8poW6yiTtODoDQA"}, "ig": {"usuario": "pieza_por_pieza3d"}},
}


def palabras(s):
    return set(re.findall(r"\w{4,}", (s or "").lower()))


def parecido(a, b):
    a, b = palabras(a), palabras(b)
    return len(a & b) / max(1, min(len(a), len(b)))


def sumar(e, quien, red, x, t):
    c = e.setdefault("canales", {}).setdefault(quien, {}).setdefault(red, {"videos": {}, "seg": []})
    if x.get("oficial") and not c.get("oficial"):  # Meta cuenta las vistas distinto que la web: la historia vieja se guarda aparte
        c["oficial"] = t
        for w in c["videos"].values():
            w["p_web"], w["p"] = w["p"], []
    if x["seguidores"] is not None and (not c["seg"] or c["seg"][-1][1] != x["seguidores"]):
        c["seg"].append([t, x["seguidores"]])
    for i, v in x["videos"].items():
        w = c["videos"].setdefault(i, {"p": []})
        w.update(titulo=v["titulo"][:140], url=v["url"], fecha=int(dt.datetime.fromisoformat(v["fecha"]).timestamp()))
        p = w["p"]
        ant = p[-1] if p else [0, None, None, None]
        # si la red no mostró un dato, queda el anterior
        n = [v[k] if v[k] is not None else ant[j] for j, k in ((1, "vistas"), (2, "likes"), (3, "comentarios"))]
        if n != ant[1:] or t - ant[0] >= 3600:
            p.append([t, *n])
        viejos = [q for q in p if q[0] < t - 8 * 86400]  # de lo viejo, una lectura cada 6 horas
        w["p"] = list({q[0] // 21600: q for q in viejos}.values()) + [q for q in p if q[0] >= t - 8 * 86400]
    c["leido"], c["error"] = t, None


def unir(e, quien):
    """Junta las publicaciones de un canal propio del mismo video en las tres redes."""
    todas = e.setdefault("obras", [])
    for red, c in e["canales"].get(quien, {}).items():
        obras = [o for o in todas if o.get("de", "propio") == quien]
        usados = {o["redes"].get(red) for o in obras}
        for i, v in sorted(c["videos"].items(), key=lambda y: y[1]["fecha"]):
            if i in usados:
                continue
            cand = [(max(parecido(v["titulo"], s) for s in o["textos"]), o) for o in obras if red not in o["redes"] and abs(o["fecha"] - v["fecha"]) < 5 * 86400]
            cand.sort(key=lambda y: -y[0])
            if cand and cand[0][0] >= .4:
                cand[0][1]["redes"][red] = i
                cand[0][1]["textos"].append(v["titulo"])
            else:
                nueva = {"de": quien, "titulo": re.sub(r"\s*[#¿?].*| [^\w\s,.()¡!:]+$", "", v["titulo"]).strip() or v["titulo"], "textos": [v["titulo"]], "fecha": v["fecha"], "redes": {red: i}}
                todas.append(nueva)
                obras.append(nueva)


def main():
    e = json.loads(F.read_text(encoding="utf-8")) if F.exists() else {}
    t = int(time.time())
    oficial = {}
    try:
        permisos = nube.llaves()["ig"]
        for q in CUENTAS:
            try:
                oficial[q] = {**nube.ig_publico(next(iter(permisos.values())), CUENTAS[q]["ig"]["usuario"]), "oficial": True}
            except Exception as x:
                print(q, "ig oficial:", x)
    except Exception as x:
        print("ig oficial:", type(x).__name__)
    ya = {q for q in CUENTAS if e.get("canales", {}).get(q, {}).get("ig", {}).get("oficial")} - set(oficial)
    # respaldo para cuentas que nunca se leyeron por la vía oficial: la web frena (429), va una sola por ronda
    turno = e.setdefault("turno_ig", {})
    toca = min((q for q in CUENTAS if q not in oficial and q not in ya), key=lambda q: turno.get(q, 0), default=None)
    if toca:
        turno[toca] = t
    tareas = [(q, r, c) for q, rr in CUENTAS.items() for r, c in rr.items() if r != "ig" or q == toca]

    def leer(a):
        q, r, c = a
        previos = list(e.get("canales", {}).get(q, {}).get(r, {}).get("videos", {}))
        for intento in (1, 2):
            try:
                return q, r, LECTORES[r]({**c, "ids": previos}), None
            except Exception as x:
                error = f"{type(x).__name__}: {x}"[:140]
                if "429" in error:
                    break
                time.sleep(3)
        return q, r, None, error
    with ThreadPoolExecutor(5) as h:
        res = list(h.map(leer, tareas))
    res += [(q, "ig", x, None) for q, x in oficial.items()] + [(q, "ig", None, "Meta no respondió") for q in ya]
    for q, r, x, error in res:
        if error:
            e.setdefault("canales", {}).setdefault(q, {}).setdefault(r, {"videos": {}, "seg": []})["error"] = error
        else:
            sumar(e, q, r, x, t)
        print(q, r, error or f"{len(x['videos'])} videos")
    unir(e, "propio")
    unir(e, "militar")
    e["t"] = t
    F.write_text(json.dumps(e, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if all(error for *_, error in res):
        sys.exit("No respondió ninguna red")


if __name__ == "__main__":
    main()
