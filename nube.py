"""Publica y mide sin la computadora de nadie. Lo usan GitHub Actions y programar.py.

Los permisos viven en una caja cifrada (llaves.bin) y los videos programados viajan cifrados, los dos en la
publicación "cola" del repositorio. La clave es CLAVE_SERVIDOR, distinta de la del enlace del panel.
Uso en la nube: python nube.py publicar | cuidar | medir estado.json
"""
import json
import os
import pathlib
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

AQUI = pathlib.Path(__file__).resolve().parent
REPO, COLA = "DanteCastelao/panel-canales", "cola"
IG = "https://graph.facebook.com/v25.0/"
YT, YT_SUBIR, YT_MEDIR = "https://www.googleapis.com/youtube/v3/", "https://www.googleapis.com/upload/youtube/v3/", "https://youtubeanalytics.googleapis.com/v2/reports"
BF, BF_SUBIR = "https://api.buffer.com", "https://uploads.buffer.com/uploads"
CANALES = {"propio": "Así Se Construía", "militar": "Militar por Dentro"}


class Falla(Exception):
    """Mensaje para personas. Nunca lleva direcciones, porque adentro va el permiso."""


def pedir(url, datos=None, cabeceras=None, metodo=None, crudo=False):
    if isinstance(datos, dict):
        datos = urllib.parse.urlencode(datos).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, datos, {"User-Agent": "panel", **(cabeceras or {})}, method=metodo), timeout=120) as r:
            t = r.read()
            return (t, r.headers) if crudo else json.loads(t or b"{}")
    except urllib.error.HTTPError as x:
        t = x.read().decode("utf-8", "replace")
        try:
            e = json.loads(t).get("error") or json.loads(t).get("errors")
            t = e.get("message") or str(e) if isinstance(e, dict) else str(e)
        except ValueError:
            t = ""
        raise Falla(f"{urllib.parse.urlsplit(url).hostname} respondió {x.code}: {t[:200]}") from None
    except OSError as x:
        raise Falla(f"{urllib.parse.urlsplit(url).hostname} no respondió ({type(x).__name__})") from None


# ---- GitHub y cifrado
def gh(*a, **k):
    r = subprocess.run(["gh", *a], capture_output=True, text=True, encoding="utf-8", **k)
    if r.returncode:
        raise Falla("GitHub: " + r.stderr.strip()[:200])
    return r.stdout


def cifra(modo, de, a):
    subprocess.run(["node", str(AQUI / "cifrar.mjs"), modo, str(de), str(a)], check=True, capture_output=True, env={**os.environ, "PANEL_CLAVE": os.environ["CLAVE_SERVIDOR"]})


def archivos(etiqueta=COLA):
    return {x["name"]: x["id"] for x in json.loads(gh("api", f"repos/{REPO}/releases/tags/{etiqueta}"))["assets"]}


def guardar(ruta, etiqueta=COLA):
    gh("release", "upload", etiqueta, str(ruta), "-R", REPO, "--clobber")


def borrar(nombre, etiqueta=COLA):
    gh("release", "delete-asset", etiqueta, nombre, "-R", REPO, "-y")


def abrir_archivo(nombre, d):
    gh("release", "download", COLA, "-R", REPO, "-p", nombre, "-D", str(d), "--clobber")
    cifra("abrir", d / nombre, d / "abierto")
    return (d / "abierto").read_bytes()


def llaves(cambio=None):
    """Lee la caja. Con `cambio` ({(red, canal): permiso}) la vuelve a leer, la actualiza y la guarda."""
    with tempfile.TemporaryDirectory() as t:
        d = pathlib.Path(t)
        k = json.loads(abrir_archivo("llaves.bin", d)) if "llaves.bin" in archivos() else {}
        if cambio:
            for (red, canal), v in cambio.items():
                k.setdefault(red, {})[canal] = v
            (d / "abierto").write_text(json.dumps(k), encoding="utf-8")
            cifra("cifrar", d / "abierto", d / "llaves.bin")
            guardar(d / "llaves.bin")
        return k


# ---- Instagram
def ig_publicar(p, url_video, texto, url_tapa=None):
    a = {"Authorization": "Bearer " + p["token"]}
    c = pedir(IG + p["id"] + "/media", {"media_type": "REELS", "video_url": url_video, "caption": texto, "share_to_feed": "true", **({"cover_url": url_tapa} if url_tapa else {})}, a)["id"]
    for _ in range(40):
        time.sleep(10)
        s = pedir(IG + c + "?fields=status_code,status", cabeceras=a)
        if s["status_code"] == "FINISHED":
            return lambda: pedir(IG + p["id"] + "/media_publish", {"creation_id": c}, a)["id"]
        if s["status_code"] in ("ERROR", "EXPIRED"):
            raise Falla("Instagram no aceptó el video: " + str(s.get("status"))[:160])
    raise Falla("Instagram tardó demasiado en procesar el video")


def ig_publico(p, usuario):
    """Datos públicos de cualquier cuenta profesional, por la vía oficial: no choca con el límite de la web."""
    c = f"business_discovery.username({usuario}){{followers_count,media.limit(50){{media_type,permalink,timestamp,caption,view_count,like_count,comments_count}}}}"
    d = pedir(IG + p["id"] + "?" + urllib.parse.urlencode({"fields": c}), cabeceras={"Authorization": "Bearer " + p["token"]})["business_discovery"]
    sale = {}
    for v in d.get("media", {}).get("data", []):
        if v["media_type"] == "VIDEO":
            i = v["permalink"].rstrip("/").split("/")[-1]
            sale[i] = {"titulo": (v.get("caption") or "").replace("\n", " ").strip(), "url": f"https://www.instagram.com/reel/{i}/", "fecha": v["timestamp"].replace("+0000", "+00:00"),
                       "vistas": v.get("view_count"), "likes": v.get("like_count"), "comentarios": v.get("comments_count")}
    return {"seguidores": d.get("followers_count"), "videos": sale}


def ig_medir(p):
    a, sale = {"Authorization": "Bearer " + p["token"]}, {}
    for v in pedir(IG + p["id"] + "/media?limit=25&fields=id,shortcode,media_type,like_count,comments_count", cabeceras=a)["data"]:
        if v["media_type"] != "VIDEO":
            continue
        x = {"likes": v.get("like_count"), "comentarios": v.get("comments_count")}
        for m in ("views,reach,saved,shares,ig_reels_avg_watch_time", "reels_skip_rate"):  # la segunda es nueva y puede faltar
            try:
                for q in pedir(IG + v["id"] + "/insights?metric=" + m, cabeceras=a)["data"]:
                    x[q["name"]] = q["values"][0]["value"]
            except Falla as f:
                print("ig medida:", f)
        sale[v["shortcode"]] = x
    return sale


# ---- YouTube
def yt_cabecera(p):
    r = pedir("https://oauth2.googleapis.com/token", {**{k: p[k] for k in ("client_id", "client_secret", "refresh_token")}, "grant_type": "refresh_token"})
    return {"Authorization": "Bearer " + r["access_token"]}


def yt_programar(p, ruta, titulo, texto, etiquetas, cuando_iso):
    a = yt_cabecera(p)
    ficha = {"snippet": {"title": titulo, "description": texto, "tags": etiquetas, "categoryId": "27", "defaultLanguage": "es", "defaultAudioLanguage": "es"},
             "status": {"privacyStatus": "private", "publishAt": cuando_iso, "selfDeclaredMadeForKids": False}}
    datos = ruta.read_bytes()
    _, h = pedir(YT_SUBIR + "videos?uploadType=resumable&part=snippet,status", json.dumps(ficha).encode(),
                 {**a, "Content-Type": "application/json", "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(datos))}, crudo=True)
    r = pedir(h["Location"], datos, {**a, "Content-Type": "video/mp4"}, "PUT")
    if not r["status"].get("publishAt"):
        raise Falla(f"YouTube recibió el video {r['id']} pero no aceptó la fecha; quedó privado")
    return r["id"]


def yt_medir(p, ids):
    a, hoy, sale = yt_cabecera(p), time.strftime("%Y-%m-%d"), {}

    def informe(**k):
        r = pedir(YT_MEDIR + "?" + urllib.parse.urlencode({"ids": "channel==MINE", "startDate": "2026-12-01", "endDate": hoy, **k}), cabeceras=a)
        return [dict(zip([c["name"] for c in r["columnHeaders"]], f)) for f in r.get("rows") or []]
    for x in pedir(YT + "videos?" + urllib.parse.urlencode({"part": "statistics", "id": ",".join(ids[:50])}), cabeceras=a)["items"]:
        s = x["statistics"]
        sale[x["id"]] = {"views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)), "comentarios": int(s.get("commentCount", 0))}
    try:  # YouTube entrega estas cifras con uno a tres días de demora
        for x in informe(dimensions="video", sort="-views", maxResults=200, filters="video==" + ",".join(ids), metrics="views,engagedViews,averageViewPercentage,averageViewDuration,subscribersGained,shares"):
            v = sale.setdefault(x.pop("video"), {})
            v["dueño"] = x
        for i in [i for i in sale if "dueño" in sale[i]][:25]:
            sale[i]["retencion"] = [[x["elapsedVideoTimeRatio"], x["audienceWatchRatio"]] for x in informe(dimensions="elapsedVideoTimeRatio", metrics="audienceWatchRatio", filters="video==" + i)]
            sale[i]["origen"] = [[x["insightTrafficSourceType"], x["views"]] for x in informe(dimensions="insightTrafficSourceType", metrics="views", filters="video==" + i, sort="-views")]
    except Falla as f:
        print("yt analítica:", f)
    return sale


# ---- Buffer (TikTok)
def bf(p, consulta, **v):
    r = pedir(BF, json.dumps({"query": consulta, "variables": v}).encode(), {"Authorization": "Bearer " + p["token"], "Content-Type": "application/json"})
    if r.get("errors"):
        raise Falla("Buffer: " + r["errors"][0]["message"][:200])
    return r["data"]


def bf_canales(p):
    org = bf(p, "{account{organizations{id name}}}")["account"]["organizations"][0]["id"]
    return org, bf(p, "query($o:OrganizationId!){channels(input:{organizationId:$o}){id name displayName service isDisconnected}}", o=org)["channels"]


def bf_programar(p, ruta, texto, cuando_iso):
    from base64 import b64encode
    b = lambda s: b64encode(s.encode()).decode()
    datos = ruta.read_bytes()
    t, h = pedir(BF_SUBIR, datos, {"Authorization": "Bearer " + p["token"], "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
                                   "Upload-Length": str(len(datos)), "Upload-Metadata": f"filename {b('video.mp4')},organizationId {b(p['org'])}", "Prefer": "wait=30"}, crudo=True)
    i = (json.loads(t) if t else {}).get("id") or h["Location"].rstrip("/").split("/")[-1]
    for espera in (5, 10, 20, 40, 60, 60):
        n = bf(p, "query($o:OrganizationId!,$i:[AssetId!]){assets(input:{organizationId:$o,ids:$i}){edges{node{id status}}}}", o=p["org"], i=[i])["assets"]["edges"]
        s = n[0]["node"]["status"] if n else "processing"
        if s != "processing":
            break
        time.sleep(espera)
    if s != "ready":
        raise Falla("Buffer no pudo procesar el video")
    r = bf(p, """mutation($i:CreatePostInput!){createPost(input:$i){... on PostActionSuccess{post{id status dueAt}} ... on MutationError{message}}}""",
           i={"channelId": p["canal"], "text": texto, "schedulingType": "automatic", "mode": "customScheduled", "dueAt": cuando_iso, "assets": [{"video": {"id": i}}]})["createPost"]
    if "post" not in r:
        raise Falla("Buffer: " + r.get("message", "no aceptó la publicación")[:200])
    return r["post"]["id"]


# ---- tareas de la nube
def publicar():
    """Publica los reels cuya hora llegó. Cada uno se marca antes de salir: si algo se corta, no sale dos veces."""
    ahora, fallas = time.time(), []
    for nombre, n in sorted(archivos().items()):
        if not nombre.startswith("ig-") or int(nombre.split("-")[1]) > ahora:
            continue
        marcar = lambda estado: gh("api", "-X", "PATCH", f"repos/{REPO}/releases/assets/{n}", "-f", f"name={estado}-{nombre}")
        clave = secrets.token_hex(12)
        temporales = []
        try:
            with tempfile.TemporaryDirectory() as t:
                d = pathlib.Path(t)
                x = abrir_archivo(nombre, d)
                largo = int.from_bytes(x[:4], "big")
                f, x = json.loads(x[4:4 + largo]), x[4 + largo:]
                tapa, video = x[:f["tapa"]], x[f["tapa"]:]
                # Instagram baja el video de una dirección pública: se deja unos minutos con un nombre al azar y se borra
                for fin, datos in (("mp4", video), ("jpg", tapa)):
                    if datos:
                        (d / f"{clave}.{fin}").write_bytes(datos)
                        temporales.append(f"{clave}.{fin}")
                        guardar(d / f"{clave}.{fin}")
                url = f"https://github.com/{REPO}/releases/download/{COLA}/{clave}"
                if f["canal"] not in llaves().get("ig", {}):
                    raise Falla("el Instagram de " + CANALES[f["canal"]] + " no está conectado")
                salir = ig_publicar(llaves()["ig"][f["canal"]], url + ".mp4", f["texto"], url + ".jpg" if tapa else None)
                marcar("saliendo")
                salir()
                borrar("saliendo-" + nombre)
                print("Publicado en Instagram:", CANALES[f["canal"]])
        except Exception as x:
            fallas.append(str(x) if isinstance(x, Falla) else type(x).__name__)
            if nombre in archivos():
                marcar("fallo")
        for t in temporales:
            borrar(t)
    if fallas:
        sys.exit("No salió: " + " | ".join(fallas))  # GitHub avisa por correo cuando una tarea falla


def cuidar():
    """Revisa que todos los permisos sigan vivos (los de Instagram no vencen)."""
    k, mal = llaves(), []
    for red, probar in (("ig", lambda p: pedir(IG + p["id"] + "?fields=username", cabeceras={"Authorization": "Bearer " + p["token"]})), ("yt", yt_cabecera), ("tt", bf_canales), ("gh", lambda t: pedir(f"https://api.github.com/repos/{REPO}/issues/1", cabeceras={"Authorization": "Bearer " + t}))):
        for canal, p in k.get(red, {}).items():
            try:
                probar(p)
                print(red, canal, "bien")
            except Falla as x:
                mal.append(f"{red} {canal}: {x}")
    if mal:
        sys.exit("Hay que volver a conectar: " + " | ".join(mal))


def medir(ruta):
    """Suma al estado del panel lo que solo ve el dueño de cada cuenta. Una cuenta que falla no frena al resto."""
    F = pathlib.Path(ruta)
    e, k, t = json.loads(F.read_text(encoding="utf-8")), llaves(), int(time.time())
    api = e.setdefault("api", {})
    for red, f in (("ig", lambda p, ids: ig_medir(p)), ("yt", yt_medir)):
        for canal, p in k.get(red, {}).items():
            c = e["canales"].get(canal, {}).get(red, {"videos": {}})
            if t - api.get(f"{red}-{canal}", {}).get("t", 0) < (60 if os.environ.get("A_PEDIDO") else 3000):
                continue
            try:
                api[f"{red}-{canal}"] = {"t": t, "videos": f(p, list(c["videos"]))}
                for i, x in api[f"{red}-{canal}"]["videos"].items():  # la cifra oficial corrige la última lectura pública
                    q = c["videos"].get(i, {}).get("p")
                    if q:
                        q[-1] = [q[-1][0], max(q[-1][1] or 0, x.get("views") or 0), *(y if y is not None else z for y, z in zip((x.get("likes"), x.get("comentarios")), q[-1][2:]))]
                print(red, canal, len(api[f"{red}-{canal}"]["videos"]), "videos por API")
            except (Falla, KeyError) as x:
                print(red, canal, x if isinstance(x, Falla) else "respuesta inesperada")
    F.write_text(json.dumps(e, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    {"publicar": publicar, "cuidar": cuidar, "medir": medir}[sys.argv[1]](*sys.argv[2:])
