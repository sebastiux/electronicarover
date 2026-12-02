#!/bin/bash
# Deja la Raspberry lista para la app del celular:
#   1) crea la red WiFi "Rover" (punto de acceso, la Pi queda en 10.42.0.1)
#   2) arranca rover_server.py solo al encender (servicio systemd "rover")
# Uso:  bash instala_servidor.sh 'CLAVE_DE_8_O_MAS'  [NOMBRE_DE_LA_RED]
# OJO: wlan0 deja de ser cliente WiFi (la Pi se queda sin internet por WiFi). Instala antes lo que
#      necesite internet. Para volver:  sudo nmcli con down rover-ap
set -e
CLAVE="$1"; RED="${2:-Rover}"
if [ ${#CLAVE} -lt 8 ]; then echo "Uso: bash instala_servidor.sh 'CLAVE_DE_8_O_MAS' [NOMBRE_DE_LA_RED]"; exit 1; fi
DIR="$(cd "$(dirname "$0")" && pwd)"

python3 -c "import websockets, serial" 2>/dev/null || sudo apt install -y python3-websockets python3-serial

sudo tee /etc/systemd/system/rover.service >/dev/null <<UNIT
[Unit]
Description=Servidor del rover (app del celular)
After=network.target

[Service]
User=$USER
WorkingDirectory=$DIR
Environment=ROVER_ESPB_PORT=/dev/ttyAMA4
Environment=PYTHONUNBUFFERED=1
ExecStart=/usr/bin/python3 $DIR/rover_server.py
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now rover.service

sudo nmcli con delete rover-ap 2>/dev/null || true
sudo nmcli con add type wifi ifname wlan0 con-name rover-ap ssid "$RED" \
    connection.autoconnect yes connection.autoconnect-priority 100 \
    wifi.mode ap wifi.band bg ipv4.method shared ipv4.addresses 10.42.0.1/24 \
    wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$CLAVE"
echo "Servicio instalado. Encendiendo la red '$RED' (si estas por WiFi, aqui se corta el ssh)..."
sudo nmcli con up rover-ap
echo "Listo: conecta el celular a '$RED' y abre la app (10.42.0.1:8765)."
