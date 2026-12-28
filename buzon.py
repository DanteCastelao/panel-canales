"""Buzón cifrado entre la página y la nube: comentarios en un tema cerrado de este mismo repositorio.
La página deja órdenes cifradas con la clave del panel; la nube las cumple, las borra y anota el resultado en el estado.
python buzon.py esperar SEGUNDOS estado.json   escribe "leer", "cambio" o "nada"
python buzon.py aplicar estado.json
Cada comentario dice "tipo numero parte/total texto": las imágenes no entran en uno solo.
"""
import base64
import calendar
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

import nube

AQUI, TEMA, PARTE = pathlib.Path(__file__).resolve().parent, 1, 60000


def cifra(modo, x):
    with tempfile.TemporaryDirectory() as t:
        de, a = pathlib.Path(t) / "de", pathlib.Path(t) / "a"
        de.write_bytes(x)
        subprocess.run(["node", str(AQUI / "cifrar.mjs"), modo, str(de), str(a)], check=True, capture_output=True)
        return a.read_bytes()


def mandar(orden, tipo="cambio"):
    """Lo mismo que hace la página, desde la computadora."""
    n = os.urandom(9).hex()
    x = base64.b64encode(cifra("cifrar", json.dumps({"n": n, "t": int(time.time()), "orden": orden}, ensure_ascii=False).encode())).decode()
    partes = [x[i:i + PARTE] for i in range(0, len(x), PARTE)]
    for k, y in enumerate(partes, 1):
        nube.gh("api", f"repos/{nube.REPO}/issues/{TEMA}/comments", "--input", "-", "--silent", input=json.dumps({"body": f"{tipo} {n} {k}/{len(partes)} {y}"}))
    return n


def mensajes():
    """(tipo, texto o None si faltan partes, ids de los comentarios) de cada mensaje, en orden de llegada."""
    grupos = {}
    for c in json.loads(nube.gh("api", f"repos/{nube.REPO}/issues/{TEMA}/comments?per_page=100")):
        try:
            tipo, n, parte, texto = c["body"].split(" ")
            k, total = map(int, parte.split("/"))
        except ValueError:
            tipo, n, k, total, texto = "basura", str(c["id"]), 1, 1, ""
        g = grupos.setdefault(n, {"tipo": tipo, "total": total, "partes": {}, "ids": [], "llego": c["created_at"]})
        g["partes"][k] = texto
        g["ids"].append(c["id"])
    return [(g["tipo"], "".join(g["partes"][k] for k in sorted(g["partes"])) if len(g["partes"]) == g["total"] else None, g) for g in grupos.values()]


def esperar(segundos):
    fin = time.time() + segundos
    while time.time() < fin:
        try:
            tipos = {tipo for tipo, texto, _ in mensajes() if texto is not None}
            if tipos:
                return "leer" if "leer" in tipos else "cambio"
        except (nube.Falla, ValueError) as x:
            print("buzón:", type(x).__name__, file=sys.stderr)
            time.sleep(20)
        time.sleep(max(0, min(8, fin - time.time())))
    return "nada"


def aplicar(ruta):
    import plan
    F, t = pathlib.Path(ruta), int(time.time())
    e = json.loads(F.read_text(encoding="utf-8"))
    b = e["buzon"] = {k: v for k, v in e.get("buzon", {}).items() if v[0] > t - 2 * 86400}
    borrar = []
    for tipo, texto, g in mensajes():
        if texto is None:  # todavía están llegando las partes; si quedó cortado, se tira en una hora
            if t - calendar.timegm(time.strptime(g["llego"], "%Y-%m-%dT%H:%M:%SZ")) > 3600:
                borrar += g["ids"]
            continue
        borrar += g["ids"]
        try:
            o = json.loads(cifra("abrir", base64.b64decode(texto, validate=True)))
        except Exception as x:
            print("mensaje ilegible:", type(x).__name__)
            continue
        if o["n"] in b or not t - 2 * 86400 < o["t"] < t + 600:
            continue
        error = None
        if o["orden"]["que"] != "leer":
            try:
                plan.cambiar(e, o["orden"])
            except (ValueError, KeyError, TypeError, StopIteration, nube.Falla) as x:
                error = str(x) if type(x) in (ValueError, nube.Falla) else "No se pudo guardar"
        b[o["n"]] = [t, error]
        print("orden:", o["orden"]["que"], "con error" if error else "bien")
    F.write_text(json.dumps(e, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    F.with_suffix(".borrar").write_text(" ".join(map(str, borrar)))


def limpiar(ruta):
    """Se llama cuando el estado nuevo ya está guardado: recién ahí se borran los mensajes cumplidos."""
    for i in pathlib.Path(ruta).with_suffix(".borrar").read_text().split():
        try:
            nube.gh("api", "-X", "DELETE", f"repos/{nube.REPO}/issues/comments/{i}", "--silent")
        except nube.Falla:
            print("no se pudo borrar un mensaje")


if __name__ == "__main__":
    if sys.argv[1] == "esperar":
        print(esperar(float(sys.argv[2])))
    else:
        {"aplicar": aplicar, "limpiar": limpiar}[sys.argv[1]](sys.argv[2])
