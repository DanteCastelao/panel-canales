# Una hora de trabajo: lee cada 10 minutos, y en el medio atiende enseguida lo que se pide desde la página.
main() {
  local fin=$((SECONDS + 3500)) proxima=0 leida=-60 fallas=0 modo=leer
  while :; do
    [ $SECONDS -ge $proxima ] && modo=leer
    # dos pedidos seguidos no repiten la lectura: el segundo se contesta con la que se acaba de hacer
    [ $modo = leer ] && [ $((SECONDS - leida)) -lt 45 ] && modo=cambio
    if [ $modo = leer ]; then
      git pull -q || true
      [ $SECONDS -lt $proxima ] && export A_PEDIDO=1 || unset A_PEDIDO
      proxima=$((SECONDS + 600))
    fi
    timeout 900 bash vuelta.sh $modo || { fallas=$((fallas + 1)); sleep 5; }
    [ $modo = leer ] && leida=$SECONDS
    [ $SECONDS -ge $fin ] && break
    falta=$((proxima - SECONDS)); [ $falta -gt $((fin - SECONDS)) ] && falta=$((fin - SECONDS))
    modo=nada
    [ $falta -gt 0 ] && modo=$(python3 buzon.py esperar $falta estado.json)
    if [ "$modo" != leer ] && [ "$modo" != cambio ]; then
      [ $SECONDS -ge $fin ] && break
      modo=leer
      # si la espera terminó antes de tiempo, no se adelanta la lectura
      while [ $SECONDS -lt $proxima ] && [ $SECONDS -lt $fin ]; do sleep 5; done
      [ $SECONDS -ge $fin ] && [ $SECONDS -lt $proxima ] && break
    fi
  done
  echo "vueltas con fallas: $fallas"; [ $fallas = 0 ]
}
main; exit $?
