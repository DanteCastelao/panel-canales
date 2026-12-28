# Una vuelta: publica lo que toca, lee las redes y deja los datos cifrados en la rama "datos".
mal=0
python3 nube.py publicar || mal=1
git fetch -q --depth=1 origin datos && git show FETCH_HEAD:estado.bin > estado.bin && node cifrar.mjs abrir estado.bin estado.json || exit 1
python3 recolector.py estado.json || exit 1
python3 nube.py medir estado.json || mal=1
node cifrar.mjs cifrar estado.json estado.bin || exit 1
d=$(mktemp -d) && cp estado.bin "$d" && cd "$d" && git init -q -b datos && git add estado.bin
git -c user.name=panel -c user.email=panel@users.noreply.github.com commit -qm datos
git -c http.extraheader="AUTHORIZATION: basic $(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)" push -qf "https://github.com/$GITHUB_REPOSITORY.git" datos || exit 1
date; exit $mal
