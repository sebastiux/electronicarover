# Rover Control (app Android, React Native + Expo)

El celular se conecta a la red WiFi que crea la Raspberry Pi y habla por WebSocket con
`firmware/pi/rover_server.py` (puerto 8765; la app la encuentra sola, sin escribir la IP).

- **Control**: interruptor de motores, PARO, joystick (velocidad en lazo cerrado), límite de rpm,
  rpm medidas de las 6 ruedas, avisos de bloqueo, voltaje de batería y estado de las 2 ESP32.
- **Servos**: 8 deslizadores (0–180°).
- **Pruebas**: comunicación, servos, motores uno por uno, avanzar y girar, con registro en vivo.

## En la Raspberry (una vez)

    cd ~/electronicarover && git pull
    bash firmware/pi/instala_servidor.sh 'CLAVE_DE_8_O_MAS'

Crea la red `Rover` y deja el servidor arrancando solo. Sin hardware: `python3 rover_server.py --sim`.

## En la PC

    cd app
    npm install
    npx expo start          # escanea el QR con Expo Go (PC y celular en la misma red)

APK instalable (no necesita la PC después): `npx eas-cli build -p android --profile preview`.
