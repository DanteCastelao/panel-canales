"""Guarda en la caja cifrada los permisos de cada cuenta. Las claves se leen del portapapeles y nunca se muestran.

python conectar.py ig militar     (después de tocar Copiar en la página de Meta)
python conectar.py buffer         (después de tocar Copiar en la página de Buffer)
python conectar.py pagina         (después de copiar la clave en GitHub)
python conectar.py yt militar     (abre un enlace de Google)
python conectar.py yt-propio      (pasa el permiso que ya tenía el panel de la PC)
"""
import base64
import hashlib
import http.server
import json
import os
import pathlib
import secrets
import subprocess
import sys
import time
import urllib.parse

import nube

PRIVADO = pathlib.Path(__file__).resolve().parent.parent / "privado"
CLAVE = PRIVADO / "clave_servidor.txt"
if CLAVE.exists():
    os.environ["CLAVE_SERVIDOR"] = CLAVE.read_text().strip()
YT_ID = {"propio": "UC7O-HGT_zzGdniedNtt4d9Q", "militar": "UCFGkPNKESCodyK33Xmxd9vA"}
IG_ID = {"militar": "17841411949296628", "propio": "17841480885786394"}  # sale en la página de Meta, abajo del usuario
USUARIO = {"propio": "asiseconstruia", "militar": "militarpordentro"}
PUERTO = 8791


def portapapeles():
    t = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, text=True).stdout.strip()
    if len(t) < 20 or any(c.isspace() for c in t):
        sys.exit("En el portapapeles no hay una clave")
    return t


def pagina():
    """El permiso con el que la página escribe en el buzón. Solo se guarda si no sirve para nada más."""
    t = portapapeles()
    a, r = {"Authorization": "Bearer " + t}, "https://api.github.com/repos/" + nube.REPO
    _, h = nube.pedir(r + "/issues/1", cabeceras=a, crudo=True)
    if not t.startswith("github_pat_"):
        sys.exit("Esa clave no es de las limitadas a un solo repositorio")
    for ruta in ("/actions/secrets", "/keys", "/hooks"):
        try:
            nube.pedir(r + ruta, cabeceras=a)
        except nube.Falla:
            continue
        sys.exit("Esa clave puede hacer más de lo necesario: no la guardé")
    nube.llaves({("gh", "pagina"): t})
    print("Botón de la página conectado. Vence:", h.get("github-authentication-token-expiration") or "nunca")


def ig(canal):
    t = portapapeles()
    y = nube.pedir(nube.IG + IG_ID[canal] + "?fields=username", cabeceras={"Authorization": "Bearer " + t})
    if y["username"] != USUARIO[canal]:
        sys.exit(f"Esa clave es de @{y['username']}, no de @{USUARIO[canal]}")
    nube.llaves({("ig", canal): {"token": t, "id": IG_ID[canal], "t": int(time.time())}})
    print("Instagram conectado:", y["username"])


def buffer(*pares):
    """Sin nada, muestra los canales. Con canal=id, los guarda."""
    p = {"token": portapapeles()} if not pares else dict(nube.llaves()["buffer"]["cuenta"])
    p["org"], cc = nube.bf_canales(p)
    if not pares:
        nube.llaves({("buffer", "cuenta"): p})
    for c in cc:
        print(c["id"], c["service"], c["name"], c["displayName"], "DESCONECTADO" if c["isDisconnected"] else "")
    validos = {c["id"] for c in cc if c["service"] == "tiktok"}
    cambio = {("tt", q): {**p, "canal": i} for q, i in (x.split("=") for x in pares) if q in USUARIO and i in validos}
    if cambio:
        nube.llaves(cambio)
        print("Guardado:", [q for _, q in cambio])


def yt(canal):
    c = json.loads((PRIVADO / "cliente.json").read_text(encoding="utf-8"))
    v, s, vuelta, llega = secrets.token_urlsafe(48), secrets.token_urlsafe(16), f"http://127.0.0.1:{PUERTO}/google", {}
    print("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": vuelta, "response_type": "code", "state": s, "access_type": "offline", "prompt": "consent select_account",
        "scope": "https://www.googleapis.com/auth/youtube https://www.googleapis.com/auth/yt-analytics.readonly",
        "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode(), "code_challenge_method": "S256"}), flush=True)

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            if q.get("state") == s:
                llega.update(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("Listo, ya puedes cerrar esta pestaña.".encode())

        def log_message(self, *a):
            pass
    w = http.server.HTTPServer(("127.0.0.1", PUERTO), H)
    w.timeout = 5
    fin = time.time() + 1500
    while not llega and time.time() < fin:
        w.handle_request()
    if "code" not in llega:
        sys.exit("No llegó el permiso de Google")
    r = nube.pedir("https://oauth2.googleapis.com/token", {**c, "code": llega["code"], "code_verifier": v, "grant_type": "authorization_code", "redirect_uri": vuelta})
    guardar_yt(canal, {**c, "refresh_token": r["refresh_token"]})


def guardar_yt(canal, p):
    x = nube.pedir(nube.YT + "channels?part=id,snippet&mine=true", cabeceras=nube.yt_cabecera(p))["items"][0]
    if x["id"] != YT_ID[canal]:
        sys.exit(f"Ese permiso es del canal {x['snippet']['title']}")
    nube.llaves({("yt", canal): p})
    print("YouTube conectado:", x["snippet"]["title"])


if __name__ == "__main__":
    q, *r = sys.argv[1:]
    try:
        if q == "yt-propio":
            guardar_yt("propio", {**json.loads((PRIVADO / "cliente.json").read_text(encoding="utf-8")), "refresh_token": json.loads((PRIVADO / "permiso.json").read_text(encoding="utf-8"))["refresh_token"]})
        else:
            {"ig": ig, "buffer": buffer, "yt": yt, "pagina": pagina}[q](*r)
    except nube.Falla as x:
        sys.exit(str(x))
