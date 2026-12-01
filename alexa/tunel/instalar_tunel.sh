#!/bin/bash
# Deja listo el túnel ngrok en la Raspberry Pi para que Alexa llegue a la API.
# Se puede correr varias veces. NO activa el túnel: eso lo haces tú al final.
#
# Antes:
#  1. Instala ngrok en la Pi siguiendo la página oficial (elige Linux / Raspberry Pi):
#       https://ngrok.com/downloads/linux
#  2. servidor/.env ya debe tener API_CLAVE (si no, el túnel queda abierto sin clave).
#  3. La Pi debe tener internet (ver INTERNET_PARA_ALEXA.md).
#
# Uso, en la Pi, con tu usuario normal (NO con sudo):
#   bash ~/sweepsense/alexa/tunel/instalar_tunel.sh

set -e

if [ "$(id -u)" -eq 0 ]; then
  echo "Corre este script con tu usuario normal, sin sudo (él pide sudo cuando lo necesita)."
  exit 1
fi

CARPETA_SCRIPT="$(cd "$(dirname "$0")" && pwd)"
USUARIO=$(whoami)
ENV_API="$CARPETA_SCRIPT/../../servidor/.env"

NGROK=$(command -v ngrok || true)
if [ -z "$NGROK" ]; then
  echo "No encuentro ngrok. Instálalo primero: https://ngrok.com/downloads/linux"
  exit 1
fi

# Sin clave en la API el túnel dejaría el robot abierto a internet: no seguimos
if ! grep -q '^API_CLAVE=.\{16,\}' "$ENV_API" 2>/dev/null || grep -q 'escribe_aqui' "$ENV_API"; then
  echo "servidor/.env no tiene una API_CLAVE real (de 16 caracteres o más)."
  echo "Genera una con:  python3 -c \"import secrets; print(secrets.token_urlsafe(24))\""
  echo "y escríbela en servidor/.env como API_CLAVE=... ; luego vuelve a correr este script."
  exit 1
fi

# El authtoken lo escribes tú en la terminal (no se guarda en este archivo)
if ! "$NGROK" config check > /dev/null 2>&1; then
  echo "ngrok aún no tiene tu authtoken (lo ves en https://dashboard.ngrok.com)."
  read -r -s -p "Authtoken de ngrok (no se ve al escribir): " TOKEN
  echo
  "$NGROK" config add-authtoken "$TOKEN"
fi

echo "== Instalando el servicio roomba-tunel (queda APAGADO)"
sed -e "s|@USUARIO@|$USUARIO|g" -e "s|@NGROK@|$NGROK|g" "$CARPETA_SCRIPT/roomba-tunel.service" \
  | sudo tee /etc/systemd/system/roomba-tunel.service > /dev/null
sudo systemctl daemon-reload

cat <<'FIN'

Listo. El túnel NO está encendido. Para usarlo:
  sudo systemctl start roomba-tunel        # encender
  sudo systemctl status roomba-tunel       # ver que diga «active (running)»
  sudo systemctl stop roomba-tunel         # apagar cuando no lo uses
Tu URL pública es el dominio fijo de tu cuenta (panel de ngrok → Domains).
Pruébala desde fuera de la red de la Pi:
  curl -i https://TU-DOMINIO/api/estado     # debe dar 401 (sin clave)
FIN
