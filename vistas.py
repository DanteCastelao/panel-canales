"""Cifras para el widget del celular: python vistas.py estado.json vistas.json
Sale SIN cifrar: solo títulos de videos ya publicados, enlaces, vistas y cuánto suben. Nada más del estado."""
import json
import statistics
import sys

PASO, REDES = 600, ("ig", "tt", "yt")
e = json.load(open(sys.argv[1], encoding="utf-8"))
lecturas = sorted({p[0] for q in e["canales"].values() for c in q.values() for v in c["videos"].values() for p in v["p"]} | {c["leido"] for q in e["canales"].values() for c in q.values() if c.get("leido")})


def limpia(v):
    """Las vistas nunca bajan: si una red contesta un número viejo, vale el más alto."""
    y, s = 0, []
    for p in v["p"]:
        y = max(y, p[1] or 0)
        s.append((p[0], y))
    return s


def en(s, t, fecha):
    x = [y for a, y in s if a <= t]
    return x[-1] if x else 0 if fecha >= t - 900 else None


def cortes(fin, n):
    """Momentos de lectura separados unos 10 minutos, del último hacia atrás."""
    c = [fin]
    while len(c) <= n:
        a = [t for t in lecturas if t <= c[-1] - PASO + 45]
        if not a or c[-1] - a[-1] > 1800:
            break
        c.append(a[-1])
    return c


def publicacion(c, i, titulo):
    v = c["videos"][i]
    s, fin = limpia(v), c["leido"]
    k = cortes(fin, 12)
    y = [en(s, t, v["fecha"]) for t in k]
    d = [(k[j], k[j + 1], y[j] - y[j + 1]) for j in range(len(k) - 1) if y[j] is not None and y[j + 1] is not None]
    r = [x * PASO / (b - a) for b, a, x in d]  # a ritmo de 10 minutos
    fuerte = None
    for j in range(min(4, len(r))):  # una explosión se avisa durante unos 40 minutos
        antes = r[j + 1:j + 7]
        if len(antes) >= 3:
            base = max(statistics.median(antes), 5)
            if r[j] >= 60 and r[j] >= 3 * base:
                fuerte = {"titulo": titulo, "url": v["url"], "d": d[j][2], "min": round((d[j][0] - d[j][1]) / 60), "veces": round(r[j] / base), "t": d[j][0]}
                break
    return {"d": d[0][2] if d else None, "min": round((d[0][0] - d[0][1]) / 60) if d else None, "total": s[-1][1] if s else 0, "tramos": {b: x for b, _, x in d}}, fuerte


sal = {"t": e["t"], "canales": {}}
for q in ("propio", "militar"):
    redes, videos, alertas, barras = {r: {"d": None, "total": 0} for r in REDES}, [], [], {}
    for o in e.get("plan", {}).get(q, []):
        w = {"titulo": o["titulo"][:70], "d": None, "total": 0, "url": None, "redes": {}}
        for r in REDES:
            c = e["canales"].get(q, {}).get(r) or {}
            i = (o["redes"].get(r) or {}).get("id")
            if not c.get("leido") or i not in c.get("videos", {}) or not c["videos"][i]["p"]:
                continue
            x, f = publicacion(c, i, w["titulo"])
            w["redes"][r] = [x["d"], x["total"]]
            for z in (w, redes[r]):
                z["total"] += x["total"]
                if x["d"] is not None:
                    z["d"] = (z["d"] or 0) + x["d"]
                    z["min"] = max(z.get("min") or 0, x["min"])
            w["url"] = w["url"] or c["videos"][i]["url"]
            for t, n in x["tramos"].items():
                barras[t] = barras.get(t, 0) + n
            if f:
                alertas.append({**f, "red": r})
        if w["redes"]:
            videos.append(w)
    videos.sort(key=lambda w: (-(w["d"] or 0), -w["total"]))
    sal["canales"][q] = {"redes": redes, "videos": videos[:12], "alertas": sorted(alertas, key=lambda a: -a["d"])[:3], "tramos": sorted(barras.items())[-12:]}
json.dump(sal, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
