"""Lo que la persona decide: videos, guiones, fechas, enlaces, cifras a mano y pruebas A/B. Vive cifrado dentro del estado."""
import base64
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import sys
import urllib.parse

import buzon
import nube
import pruebas

REDES, PROPIOS = ("ig", "tt", "yt"), ("propio", "militar")


def ahora():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


# ---- imágenes: cifradas, en la rama "medios"
def guardar_medio(b):
    n = hashlib.sha256(b).hexdigest()[:24] + ".bin"
    ruta = f"repos/{nube.REPO}/contents/{n}"
    try:
        nube.gh("api", ruta + "?ref=medios", "--silent")
    except nube.Falla:
        nube.gh("api", "-X", "PUT", ruta, "--input", "-", "--silent", input=json.dumps({"message": "medio", "branch": "medios", "content": base64.b64encode(buzon.cifra("cifrar", b)).decode()}))
    return n


def leer_medio(n):
    return buzon.cifra("abrir", nube.pedir(f"https://raw.githubusercontent.com/{nube.REPO}/medios/{n}", crudo=True)[0])


# ---- cambios
def id_de(url):
    for r, p in (("yt", r"^https://(?:www\.|m\.)?(?:youtube\.com/(?:shorts/|watch\?v=)|youtu\.be/)([\w-]{11})"), ("tt", r"^https://(?:www\.)?tiktok\.com/@[\w.]+/video/(\d+)"), ("ig", r"^https://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:reels?|p)/([\w-]+)")):
        m = re.search(p, url)
        if m:
            return r, m[1]
    raise ValueError("Ese enlace no es de un video de YouTube, TikTok o Instagram. En TikTok, usa el enlace largo.")


def nueva_prueba(e, canal, videos, lista, c):
    if c["tipo"] == "version":
        r, a, b = c["red"], c["a"], c["b"]
        vistos = e["canales"][canal][r]["videos"]
        if a == b or a not in vistos or b not in vistos:
            raise ValueError("Elige dos publicaciones distintas de la misma red.")
        p = {"red": r, "opciones": [a, b]}
    elif c["tipo"] in ("titulo", "miniatura"):
        v = next(x for x in videos if x["id"] == c["video"])
        if not v["redes"].get("yt"):
            raise ValueError("Ese video todavía no está en YouTube.")
        if any(p.get("video") == v["id"] and p["tipo"] != "version" and p["estado"] in ("corriendo", "cerrando") for p in lista):
            raise ValueError("Ese video ya tiene una prueba en marcha. Dos a la vez se mezclan.")
        o = [str(c["a"]).strip(), str(c["b"]).strip()]
        if o[0] == o[1] or not all(o):
            raise ValueError("Hacen falta dos opciones distintas.")
        if c["tipo"] == "titulo" and any(len(x) > 100 or "<" in x or ">" in x for x in o):
            raise ValueError("El título admite hasta 100 caracteres, sin < ni >.")
        if c["tipo"] == "miniatura" and not set(o) <= set(v.get("miniaturas", [])):
            raise ValueError("Elige dos miniaturas de la lista.")
        p = {"video": v["id"], "yt": v["redes"]["yt"]["id"], "opciones": o, "horas": int(c["horas"]) if int(c["horas"]) in (3, 6, 12) else 6, "bloques": []}
    else:
        raise ValueError("Prueba desconocida")
    lista.append({"id": os.urandom(4).hex(), "tipo": c["tipo"], "creada": ahora(), "estado": "corriendo", **p})


def cambiar(e, c):
    canal, que = c["canal"], c["que"]
    if canal not in PROPIOS:
        raise ValueError("Canal desconocido")
    videos, lista = e.setdefault("plan", {}).setdefault(canal, []), e.setdefault("pruebas", {}).setdefault(canal, [])
    if que == "probar":
        return nueva_prueba(e, canal, videos, lista, c)
    if que in ("cancelar", "borrar"):
        p = next(x for x in lista if x["id"] == c["id"])
        if que == "cancelar" and p["tipo"] != "version" and p["estado"] == "corriendo":
            p["estado"], p["terminada"], p["cortada"] = "cerrando", ahora(), True  # vuelve a la opción A
        elif que == "borrar" and (p["tipo"] == "version" or p["estado"] == "terminada"):
            lista.remove(p)
        return
    if que == "video":  # lo manda la computadora: agrega un video, o completa los campos que trae
        n = c["video"]
        if not re.fullmatch(r"[\w-]{1,40}", n["id"]):
            raise ValueError("Nombre de video no válido")
        v = next((x for x in videos if x["id"] == n["id"]), None)
        if v is None:
            videos.append({"titulo": n["id"], "serie": "", "estado": "planificado", "plan": "", "duracion": None, "portada": "", "redes": {}, "guion": [], "textos": {}, **n})
        else:
            v.update(n)
        return
    v = next(x for x in videos if x["id"] == c["id"])
    if que == "plan":
        v["plan"] = dt.datetime.fromisoformat(c["valor"]).isoformat(timespec="minutes") if c["valor"] else ""
    elif que == "estado" and c["valor"] in ("planificado", "produccion", "listo"):
        v["estado"] = c["valor"]
    elif que == "enlace":
        r, i = id_de(c["valor"])
        if any(x["redes"].get(r, {}).get("id") == i for x in videos if x is not v):
            raise ValueError("Ese enlace ya está puesto en otro video.")
        poner(e, canal, v, r, i, c["valor"].split("?si=")[0])
    elif que == "manual" and c["red"] in REDES and c["campo"] in ("likes", "comentarios", "compartidos", "guardados", "alcance", "quedaron"):
        m = v.setdefault("manual", {}).setdefault(c["red"], {})
        x = str(c["valor"]).strip()
        if x and c["campo"] == "quedaron" and int(x) > 100:
            raise ValueError("Es un porcentaje: de 0 a 100.")
        m.pop(c["campo"], None)
        if x:
            m[c["campo"]], m["fecha"] = max(0, int(x)), ahora()
    elif que == "miniatura":
        b = base64.b64decode(c["valor"].split(",")[1], validate=True)
        if not b.startswith(b"\xff\xd8\xff"):
            raise ValueError("Esa imagen no se pudo leer.")
        n = guardar_medio(b)
        if n not in v.setdefault("miniaturas", []):
            v["miniaturas"].append(n)
    else:
        raise ValueError("Cambio desconocido")


def poner(e, canal, v, r, i, url):
    visto = e["canales"].get(canal, {}).get(r, {}).get("videos", {}).get(i, {})
    fecha = dt.datetime.fromtimestamp(visto["fecha"]).astimezone().isoformat() if visto.get("fecha") else ahora()
    v["redes"][r] = {"id": i, "url": visto.get("url") or url, "fecha": fecha}


def parecido(a, b):
    a, b = (set(re.findall(r"\w{4,}", s.lower())) for s in (a, b))
    return len(a & b) / max(1, min(len(a), len(b)))


def asociar(e):
    """Una publicación nueva se une sola a su video si el texto coincide."""
    for canal in PROPIOS:
        videos = e.get("plan", {}).get(canal, [])
        for r in REDES:
            usados = {v["redes"][r]["id"] for v in videos if v["redes"].get(r)}
            for i, x in e["canales"].get(canal, {}).get(r, {}).get("videos", {}).items():
                if i in usados:
                    continue
                k = {"ig": "ig", "tt": "tt", "yt": "yt_titulo"}[r]
                c = sorted(((parecido(x["titulo"], v["textos"].get(k) or v["titulo"]), n) for n, v in enumerate(videos) if not v["redes"].get(r)), reverse=True)
                if c and c[0][0] >= .7 and (len(c) == 1 or c[1][0] < c[0][0]):
                    poner(e, canal, videos[c[0][1]], r, i, x["url"])
                    videos[c[0][1]]["estado"] = "listo"


# ---- pruebas A/B en YouTube
def yt_titulo(p, i, nuevo):
    a = nube.yt_cabecera(p)
    r = nube.pedir(nube.YT + "videos?" + urllib.parse.urlencode({"part": "snippet", "id": i}), cabeceras=a)
    if not r["items"]:
        raise nube.Falla("YouTube no encuentra ese video.")
    s = r["items"][0]["snippet"]
    if s["title"] != nuevo:
        ficha = {k: s[k] for k in ("description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage") if k in s}
        nube.pedir(nube.YT + "videos?part=snippet", json.dumps({"id": i, "snippet": {**ficha, "title": nuevo}}).encode(), {**a, "Content-Type": "application/json"}, "PUT")


def yt_miniatura(p, i, medio):
    nube.pedir(nube.YT_SUBIR + "thumbnails/set?uploadType=media&videoId=" + urllib.parse.quote(i), leer_medio(medio), {**nube.yt_cabecera(p), "Content-Type": "image/jpeg"}, "POST")


def yt_vistas(p, i):
    return int(nube.pedir(nube.YT + "videos?" + urllib.parse.urlencode({"part": "statistics", "id": i}), cabeceras=nube.yt_cabecera(p))["items"][0]["statistics"].get("viewCount", 0))


def avanzar(e, permisos):
    for canal, lista in e.get("pruebas", {}).items():
        for p in lista:
            if p["tipo"] == "version" or p["estado"] not in ("corriendo", "cerrando"):
                continue
            try:
                k, i = permisos["yt"][canal], p["yt"]
                poner_ = yt_titulo if p["tipo"] == "titulo" else yt_miniatura
                if pruebas.paso(p, dt.datetime.now().astimezone(), lambda o: poner_(k, i, p["opciones"][o]), lambda: yt_vistas(k, i)):
                    print("prueba A/B:", p["estado"])
                p["error"] = None
            except (nube.Falla, KeyError, IndexError) as x:
                p["error"] = str(x) if isinstance(x, nube.Falla) else "YouTube dio una respuesta inesperada."
                print("prueba A/B: con error")


if __name__ == "__main__":  # python plan.py estado.json: lo que toca en cada vuelta
    F = pathlib.Path(sys.argv[1])
    e = json.loads(F.read_text(encoding="utf-8"))
    permisos = nube.llaves()
    e["gh"] = permisos.get("gh", {}).get("pagina")  # con esto la página puede escribir en el buzón, y en nada más
    asociar(e)
    avanzar(e, permisos)
    e["m"] = int(dt.datetime.now().timestamp())
    F.write_text(json.dumps(e, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
