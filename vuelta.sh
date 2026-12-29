# Una vuelta. "leer": publica lo que toca y lee las redes. "cambio": solo aplica lo que se tocó en la página.
modo=${1:-leer}; mal=0
[ "$modo" = leer ] && { python3 nube.py publicar || mal=1; }
git fetch -q --depth=1 origin datos && git show FETCH_HEAD:estado.bin > estado.bin && node cifrar.mjs abrir estado.bin estado.json || exit 1
python3 buzon.py aplicar estado.json || mal=1
if [ "$modo" = leer ]; then
  python3 recolector.py estado.json || exit 1
  python3 nube.py medir estado.json || mal=1
fi
python3 plan.py estado.json || mal=1
node cifrar.mjs cifrar estado.json estado.bin || exit 1
d=$(mktemp -d) && cp estado.bin "$d"
# cifras sin cifrar para el widget del celular: si falla, el panel sigue igual
python3 vistas.py estado.json "$d/vistas.json" || { rm -f "$d/vistas.json"; mal=1; }
cd "$d" && git init -q -b datos && git add .
git -c user.name=panel -c user.email=panel@users.noreply.github.com commit -qm datos
git -c http.extraheader="AUTHORIZATION: basic $(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)" push -qf "https://github.com/$GITHUB_REPOSITORY.git" datos || exit 1
cd "$OLDPWD" && python3 buzon.py limpiar estado.json
date; exit $mal
