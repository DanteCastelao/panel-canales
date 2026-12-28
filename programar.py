"""Programa un video en las redes de un canal. Después de esto la computadora puede estar apagada.

python programar.py militar C:/.../01_banera_a_tanque "2026-12-30 19:00" [yt,ig,tt] [--probar]
python programar.py lista
La carpeta lleva video.mp4 (o video_liviano.mp4), portada.jpg y textos.txt con [yt_titulo] [yt_desc] [ig] [tt].
"""
import datetime as dt
import json
import pathlib
import re
import secrets
import sys
import tempfile

import conectar  # deja CLAVE_SERVIDOR a mano
import nube


def textos(ruta):
    p = re.split(r"^\[(\w+)\]\s*$", ruta.read_text(encoding="utf-8"), flags=re.M)
    return {k: v.strip() for k, v in zip(p[1::2], p[2::2])}


def reel(canal, video, tapa, texto, cuando):
    tapa = tapa.read_bytes() if tapa.exists() else b""
    ficha = json.dumps({"canal": canal, "texto": texto, "tapa": len(tapa)}).encode()
    with tempfile.TemporaryDirectory() as t:
        d = pathlib.Path(t)
        (d / "x").write_bytes(len(ficha).to_bytes(4, "big") + ficha + tapa + video.read_bytes())
        n = f"ig-{int(cuando.timestamp())}-{secrets.token_hex(4)}.bin"
        nube.cifra("cifrar", d / "x", d / n)
        nube.guardar(d / n)
    return n


def lista():
    for n in sorted(nube.archivos()):
        m = re.fullmatch(r"(?:(fallo|saliendo)-)?ig-(\d+)-\w+\.bin", n)
        if m:
            print("Instagram", dt.datetime.fromtimestamp(int(m[2])).strftime("%d/%m %H:%M"), {"fallo": "FALLÓ", "saliendo": "CORTADO: mirar si salió"}.get(m[1], "programado"))


def main():
    if sys.argv[1] == "lista":
        return lista()
    probar = "--probar" in sys.argv
    a = [x for x in sys.argv[1:] if x != "--probar"]
    canal, carpeta, cuando = a[0], pathlib.Path(a[1]), dt.datetime.fromisoformat(a[2]).astimezone()
    redes = a[3].split(",") if len(a) > 3 else ["yt", "ig", "tt"]
    if canal not in nube.CANALES:
        sys.exit("Canal: propio o militar")
    if cuando < dt.datetime.now().astimezone() + dt.timedelta(minutes=20):
        sys.exit("La hora tiene que ser al menos 20 minutos más adelante")
    tx, k = textos(carpeta / "textos.txt"), nube.llaves()
    grande = carpeta / "video.mp4"
    liviano = carpeta / "video_liviano.mp4"
    liviano = liviano if liviano.exists() else grande
    iso = cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    # se revisa todo antes de mandar nada
    falta = [f"{r}: cuenta sin conectar" for r in redes if canal not in k.get(r, {})]
    falta += [f"falta [{x}] en textos.txt" for r, xs in {"yt": ["yt_titulo", "yt_desc"], "ig": ["ig"], "tt": ["tt"]}.items() if r in redes for x in xs if not tx.get(x)]
    falta += [] if grande.exists() else ["falta video.mp4"]
    if falta:
        sys.exit("No mandé nada. " + "; ".join(falta))
    print(nube.CANALES[canal], cuando.strftime("%d/%m %H:%M"), redes)
    if probar:
        return print("Está todo para programarlo")
    pasos = {"yt": lambda: nube.yt_programar(k["yt"][canal], grande, tx["yt_titulo"], tx["yt_desc"], re.findall(r"#(\w+)", tx["yt_desc"]), iso),
             "tt": lambda: nube.bf_programar(k["tt"][canal], liviano, tx["tt"], iso),
             "ig": lambda: reel(canal, liviano, carpeta / "portada.jpg", tx["ig"], cuando)}
    mal = 0
    for r in redes:
        try:
            print(r, "programado", pasos[r]())
        except nube.Falla as x:
            mal = 1
            print(r, "NO se programó:", x)
    sys.exit(mal)


if __name__ == "__main__":
    main()
