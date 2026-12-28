"""Lee las cifras públicas de YouTube, TikTok e Instagram, sin claves."""
import datetime as dt
import json
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

NS = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/", "y": "http://www.youtube.com/xml/schemas/2015"}


def local(segundos):
    return dt.datetime.fromtimestamp(int(segundos)).astimezone().isoformat(timespec="seconds")


def pagina(url):
    r = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Language": "es"})
    return urllib.request.urlopen(r, timeout=25).read().decode("utf-8", "replace")


def num(patron, texto):
    m = re.search(patron, texto)
    return int(re.sub(r"\D", "", m[1])) if m else None


# ---- cada lector devuelve {"videos": {id: {vistas, likes, comentarios, titulo, fecha, url}}, "seguidores": n}
def leer_yt(cuenta):
    raiz = ET.fromstring(pagina("https://www.youtube.com/feeds/videos.xml?channel_id=" + cuenta["canal"]))
    videos, seguidores = {}, None
    for v in raiz.findall("a:entry", NS):
        i = v.find("y:videoId", NS).text
        videos[i] = {"vistas": int(v.find(".//m:statistics", NS).get("views")), "likes": int(v.find(".//m:starRating", NS).get("count")),
                     "comentarios": None, "titulo": v.find("a:title", NS).text, "url": "https://www.youtube.com/shorts/" + i,
                     "fecha": dt.datetime.fromisoformat(v.find("a:published", NS).text).astimezone().isoformat(timespec="seconds")}
    def detalle(i):
        try:
            return i, pagina("https://www.youtube.com/watch?v=" + i)
        except Exception:
            return i, ""
    with ThreadPoolExecutor(4) as h:
        for i, t in h.map(detalle, videos):
            # La página del video suele ir más adelantada que el listado del canal.
            videos[i]["vistas"] = max(videos[i]["vistas"], num(r'"viewCount":"(\d+)"', t) or 0)
            videos[i]["likes"] = max(videos[i]["likes"], num(r'"likeCount":"(\d+)"', t) or 0)
            videos[i]["comentarios"] = num(r'"contextualInfo":\{"runs":\[\{"text":"([\d.,]+)"', t)
            m = re.search(r'"subscriberCountText":.{0,120}?"label":"([\d.,]+) suscriptor', t)
            seguidores = int(re.sub(r"\D", "", m[1])) if m else seguidores
    return {"videos": videos, "seguidores": seguidores}


def leer_tt(cuenta):
    for espera in (4, 10, 20, 0):  # a los servidores de la nube TikTok a veces los frena un momento
        try:
            t = pagina("https://www.tiktok.com/embed/@" + cuenta["usuario"])
            break
        except urllib.error.HTTPError as x:
            if x.code != 429 or not espera:
                raise
            time.sleep(espera)
    estado = json.loads(re.search(r'<script id="__FRONTITY_CONNECT_STATE__"[^>]*>(.*?)</script>', t, re.S)[1])
    lista = []
    def buscar(o):
        if isinstance(o, dict):
            if "playCount" in o and "id" in o:
                lista.append(o)
            for x in o.values():
                buscar(x)
        elif isinstance(o, list):
            for x in o:
                buscar(x)
    buscar(estado)
    videos = {}
    for v in lista:
        i = str(v["id"])
        videos[i] = {"vistas": int(v["playCount"]), "likes": None, "comentarios": None, "titulo": v.get("desc") or "", "fecha": local(int(i) >> 32),
                     "url": f"https://www.tiktok.com/@{cuenta['usuario']}/video/{i}"}
    if not videos and '"videoList":[]' not in t:
        raise ValueError("TikTok no mostró los videos esta vez")
    try:
        p = pagina("https://www.tiktok.com/@" + cuenta["usuario"])
    except Exception as x:  # el perfil solo agrega seguidores y likes; las vistas ya están
        print("tt perfil:", x)
        p = ""
    likes = num(r'"stats":\{[^}]*"heartCount":(\d+)', p)
    if len(videos) == 1 and num(r'"stats":\{[^}]*"videoCount":(\d+)', p) == 1:
        next(iter(videos.values()))["likes"] = likes  # con un solo video, el total de la cuenta es el del video
    return {"videos": videos, "seguidores": num(r'"stats":\{"followerCount":(\d+)', p), "likes_cuenta": likes}


def fecha_ig(codigo):
    """El código de un reel lleva adentro el momento en que se creó."""
    n = 0
    for c in codigo[:11]:
        n = n * 64 + "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_".index(c)
    return local(((n >> 23) + 1314220021721) / 1000)


def leer_ig(cuenta):
    p = pagina(f"https://www.instagram.com/{cuenta['usuario']}/embed/").replace("\\", "")
    if "followers_count" not in p:
        raise ValueError("Instagram no mostró el perfil esta vez")
    ids = list(dict.fromkeys(re.findall(r'"shortcode":"([\w-]+)"', p) + cuenta.get("ids", [])))
    def detalle(i):
        try:
            return i, pagina(f"https://www.instagram.com/reel/{i}/embed/captioned/")
        except Exception:
            return i, ""
    videos = {}
    with ThreadPoolExecutor(4) as h:
        for i, t in h.map(detalle, ids):
            s = t.replace("\\", "")
            if "video_view_count" not in s:
                continue
            m = re.search(r'edge_media_to_caption.{0,40}?text\\*":\\*"(.*?)\\*"\}\}', t)
            titulo = m[1].replace("\\\\u", "\\u").replace("\\\\n", " ") if m else ""
            titulo = json.loads('"' + re.sub(r'\\(?!u[0-9a-fA-F]{4})', "", titulo) + '"') if m else ""
            videos[i] = {"vistas": num(r'"video_view_count":(\d+)', s), "likes": num(r'"edge_liked_by":\{"count":(\d+)', s),
                         "comentarios": num(r'"edge_media_to_comment":\{"count":(\d+)', s), "fecha": fecha_ig(i),
                         "titulo": titulo, "url": f"https://www.instagram.com/reel/{i}/"}
    if ids and not videos:
        raise ValueError("Instagram no mostró las cifras esta vez")
    return {"videos": videos, "seguidores": num(r'"followers_count":(\d+)', p)}


LECTORES = {"ig": leer_ig, "tt": leer_tt, "yt": leer_yt}
