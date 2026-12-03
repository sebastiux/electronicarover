#!/usr/bin/env python3
"""Servidor del rover para la app del celular (WebSocket, JSON por linea).

Corre en la Raspberry Pi y habla con las 2 ESP32 por rover_link.py:
    python3 rover_server.py            # puerto 8765
    python3 rover_server.py --sim      # sin hardware: simula las 2 ESP32 (para probar la app)

Requiere: sudo apt install -y python3-websockets python3-serial

Mensajes de la app -> servidor:
    {"t":"enable","on":true}            habilita / deshabilita los motores
    {"t":"drive","l":80,"r":80}         rpm lado izquierdo y derecho (repetir cada 100 ms)
    {"t":"stop"}                        frena y deshabilita
    {"t":"servo","n":1,"deg":90}        servo n (1..8) en grados
    {"t":"test","name":"com"}           pruebas: com, motores, servos, avanza, gira
    {"t":"cancel"}                      cancela la prueba en curso
Servidor -> app (5 veces por segundo):
    {"t":"state", "a":{"ok":..,"rpm":[6],"cuentas":[6],"bloq":mask,"en":bool},
                  "b":{"ok":..,"mv":..}, "test":nombre|null}
    {"t":"log","msg":"..."}             lineas de las pruebas

Seguridad: si la app deja de mandar "drive" durante 0.25 s el servidor manda STOP y EN 0 (no espera al
watchdog de 300 ms del firmware, que queda de respaldo). Paro por perdida de WiFi: menos de 0.4 s. Al desconectarse la app tambien se frena.
"""
import asyncio
import json
import math
import sys
import time

import rover_link as R

PORT = 8765
WEB_PORT = 8080           # la app como pagina web: http://10.42.0.1:8080 (carpeta web/ junto a este archivo)
DRIVE_TIMEOUT = 0.25       # la app manda "drive" cada 0.1 s: a los 0.25 s sin orden se frena y deshabilita


# ------------------------------------------------------------------ simulacion (sin hardware)
class SimTraction:
    def __init__(self):
        self.last = {}
        self.en = False
        self.ref = [0.0] * 6
        self.rpm = [0.0] * 6
        self.cnt = [0.0] * 6
        self.t_cmd = time.time()
        self.t = time.time()

    def _paso(self):
        now = time.time()
        dt, self.t = now - self.t, now
        if now - self.t_cmd > 0.3:
            self.en = False
        for i in range(6):
            obj = self.ref[i] if self.en else 0.0
            self.rpm[i] += (obj - self.rpm[i]) * min(1.0, dt / 0.15)
            self.cnt[i] += self.rpm[i] / 60.0 * R.PULSES_PER_REV * dt
        pps = [int(v * R.PULSES_PER_REV / 60.0) for v in self.rpm]
        self.last["T"] = (now, [int(c) for c in self.cnt] + pps + [0x80 if self.en else 0])

    def enable(self, on=True):
        self.t_cmd = time.time()
        self.en = bool(on)
        if not on:
            self.ref = [0.0] * 6

    def drive_rpm(self, rpm):
        self.t_cmd = time.time()
        self.ref = [float(max(-R.RPM_MAX, min(R.RPM_MAX, v))) for v in rpm]

    def tank(self, izq, der):
        self.drive_rpm([izq, der, izq, der, izq, der])

    def send(self, cmd):
        self.t_cmd = time.time()
        if cmd == "STOP":
            self.ref = [0.0] * 6

    def telemetry(self):
        self._paso()
        v = self.last["T"][1]
        return v[0:6], v[6:12], v[12] & 0x3F, bool(v[12] & 0x80)

    def close(self):
        pass


class SimServos:
    def __init__(self):
        self.last = {}
        self.ang = [90] * 8

    def angle(self, n, deg):
        self.ang[n - 1] = deg

    def send(self, cmd):
        pass

    def battery_mv(self):
        self.last["B"] = (time.time(), [int(11800 + 150 * math.sin(time.time() / 7))])
        return self.last["B"][1][0]

    def close(self):
        pass


# ------------------------------------------------------------------ rover
class Rover:
    def __init__(self, sim=False):
        self.sim = sim
        self.a = self.b = None
        self.err_a = self.err_b = None
        self.abre()
        self.drive = (0.0, 0.0)
        self.t_drive = 0.0
        self.armado = False      # la app pidio motores habilitados
        self.activo = False      # hay una orden de manejo vigente
        self.test = None
        self.clientes = set()

    def abre(self):
        if self.sim:
            if self.a is None:
                self.a, self.b = SimTraction(), SimServos()
            return
        if self.a is None:
            try:
                self.a = R.Traction()
                self.err_a = None
            except Exception as e:          # puerto ausente o sin permiso
                self.err_a = str(e)
        if self.b is None:
            try:
                self.b = R.Servos()
                self.err_b = None
            except Exception as e:
                self.err_b = str(e)

    def estado(self):
        now = time.time()
        a = {"ok": False, "rpm": [0] * 6, "cuentas": [0] * 6, "bloq": 0, "en": False, "err": self.err_a}
        if self.a:
            t = self.a.telemetry()
            ult = self.a.last.get("T")
            if t and ult and now - ult[0] < 1.0:
                a.update(ok=True, cuentas=t[0], rpm=[round(p * 60.0 / R.PULSES_PER_REV, 1) for p in t[1]], bloq=t[2], en=t[3])
        b = {"ok": False, "mv": None, "err": self.err_b}
        if self.b:
            mv = self.b.battery_mv()
            ult = self.b.last.get("B")
            if ult and now - ult[0] < 2.0:
                b.update(ok=True, mv=mv)
        return {"t": "state", "a": a, "b": b, "test": self.test, "sim": self.sim}

    def frena(self):
        self.drive = (0.0, 0.0)
        self.t_drive = 0.0
        self.armado = self.activo = False
        if self.a:
            self.a.send("STOP")
            self.a.enable(False)


async def difunde(rv, msg):
    txt = json.dumps(msg)
    for ws in list(rv.clientes):
        try:
            await ws.send(txt)
        except Exception:
            rv.clientes.discard(ws)


async def log(rv, msg):
    print(msg, flush=True)
    await difunde(rv, {"t": "log", "msg": msg})


# ------------------------------------------------------------------ pruebas de arranque
async def _mueve(rv, izq, der, seg):
    """Lazo cerrado durante `seg` segundos; el comando se repite cada 100 ms."""
    fin = time.time() + seg
    while time.time() < fin:
        rv.a.tank(izq, der) if not isinstance(izq, list) else rv.a.drive_rpm(izq)
        await asyncio.sleep(0.1)


async def prueba(rv, nombre):
    rv.test = nombre
    try:
        if nombre == "com":
            await log(rv, "Prueba de comunicación (no mueve nada)")
            for _ in range(8):
                if rv.b and not rv.sim:
                    rv.b.send("?")
                if rv.a and not rv.sim:
                    rv.a.send("?")
                await asyncio.sleep(0.25)
            e = rv.estado()
            await log(rv, "ESP32-A (tracción): " + ("RESPONDE" if e["a"]["ok"] else "NO responde" + (" · " + e["a"]["err"] if e["a"]["err"] else "")))
            await log(rv, "ESP32-B (servos): " + ("RESPONDE · batería %.2f V" % (e["b"]["mv"] / 1000.0) if e["b"]["ok"] else
                                                   "NO responde" + (" · " + e["b"]["err"] if e["b"]["err"] else "")))
            if not e["a"]["ok"] or not e["b"]["ok"]:
                await log(rv, "Revisa: ESP32 en su tarjeta, TXD/RXD de J9 sin cruzar, GND común y 5 V en la tarjeta.")
        elif nombre in ("motores", "avanza", "gira"):
            if not rv.a:
                await log(rv, "Sin enlace con la ESP32-A: " + str(rv.err_a))
                return
            rv.a.enable(True)
            await asyncio.sleep(0.1)
            if nombre == "motores":
                await log(rv, "Motores uno por uno a 60 rpm (ruedas al aire)")
                for i in range(6):
                    for s in (1, -1):
                        cmd = [0] * 6
                        cmd[i] = 60 * s
                        await _mueve(rv, cmd, None, 1.5)
                        r = rv.estado()["a"]
                        bien = abs(abs(r["rpm"][i]) - 60) < 15
                        await log(rv, "M%d %s: %5.1f rpm  %s%s" % (i + 1, "adelante" if s > 0 else "atrás  ", r["rpm"][i],
                                                                  "OK" if bien else "REVISAR", "  (bloqueado)" if r["bloq"] & (1 << i) else ""))
                    await _mueve(rv, [0] * 6, None, 0.3)
            else:
                v = 80 if nombre == "avanza" else 60
                izq, der = (v, v) if nombre == "avanza" else (v, -v)
                await log(rv, ("Avanza a %d rpm durante 3 s" if nombre == "avanza" else "Gira a %d rpm durante 2 s") % v)
                fin = time.time() + (3 if nombre == "avanza" else 2)
                k = 0
                while time.time() < fin:
                    rv.a.tank(izq, der)
                    await asyncio.sleep(0.1)
                    k += 1
                    if k % 5 == 0:
                        await log(rv, "rpm: " + " ".join("%5.0f" % x for x in rv.estado()["a"]["rpm"]))
            rv.a.send("STOP")
            await asyncio.sleep(0.6)
            await log(rv, "Fin de la prueba")
        elif nombre == "servos":
            if not rv.b:
                await log(rv, "Sin enlace con la ESP32-B: " + str(rv.err_b))
                return
            await log(rv, "Servos uno por uno: 90°, 45°, 135°, 90°")
            for n in range(1, 9):
                for d in (90, 45, 135, 90):
                    rv.b.angle(n, d)
                    await asyncio.sleep(0.4)
                await log(rv, "S%d listo" % n)
            mv = rv.b.battery_mv()
            await log(rv, "Batería: %s" % ("%.2f V" % (mv / 1000.0) if mv else "sin dato"))
        else:
            await log(rv, "Prueba desconocida: %s" % nombre)
    except asyncio.CancelledError:
        await log(rv, "Prueba cancelada")
        raise
    finally:
        if nombre in ("motores", "avanza", "gira") and rv.a:
            rv.a.send("STOP")
            rv.a.enable(False)
        rv.test = None


# ------------------------------------------------------------------ servidor
async def atiende(rv, ws):
    rv.clientes.add(ws)
    tarea = None
    try:
        await ws.send(json.dumps(rv.estado()))
        async for raw in ws:
            try:
                m = json.loads(raw)
            except ValueError:
                continue
            t = m.get("t")
            if t == "drive" and rv.a and not rv.test:
                lim = R.RPM_MAX
                rv.drive = (max(-lim, min(lim, float(m.get("l", 0)))), max(-lim, min(lim, float(m.get("r", 0)))))
                rv.t_drive = time.time()
                if rv.armado and not rv.activo:      # vuelve la orden tras un corte: rehabilita
                    rv.a.enable(True)
                rv.activo = True
            elif t == "enable" and rv.a and not rv.test:
                if m.get("on"):
                    rv.armado = True
                    rv.a.enable(True)
                else:
                    rv.frena()
            elif t == "stop":
                if tarea and not tarea.done():
                    tarea.cancel()
                rv.frena()
            elif t == "servo" and rv.b:
                n, d = int(m.get("n", 0)), int(m.get("deg", 90))
                if 1 <= n <= 8:
                    rv.b.angle(n, max(0, min(180, d)))
            elif t == "test" and not rv.test:
                rv.frena()
                tarea = asyncio.ensure_future(prueba(rv, str(m.get("name"))))
            elif t == "cancel" and tarea and not tarea.done():
                tarea.cancel()
    except Exception as e:
        if type(e).__name__ not in ("ConnectionClosedOK", "ConnectionClosedError", "ConnectionClosed"):
            import traceback
            traceback.print_exc()
    finally:
        rv.clientes.discard(ws)
        if tarea and not tarea.done():
            tarea.cancel()
        if not rv.clientes:
            rv.frena()               # se fue la app: todo quieto


async def ciclo(rv):
    """10 Hz: reenvia el ultimo 'drive' mientras este fresco; 5 Hz: publica el estado."""
    k = 0
    while True:
        await asyncio.sleep(0.1)
        if rv.a and not rv.test:
            if time.time() - rv.t_drive < DRIVE_TIMEOUT:
                if rv.armado:
                    rv.a.tank(*rv.drive)
            elif rv.activo:                           # la orden caduco: paro inmediato, sin esperar al firmware
                rv.activo = False
                rv.drive = (0.0, 0.0)
                rv.a.send("STOP")
                rv.a.enable(False)
        k += 1
        if k % 2 == 0:
            if k % 20 == 0:
                rv.abre()            # reintenta abrir un puerto que no estaba
            if rv.clientes:
                await difunde(rv, rv.estado())


def sirve_web():
    """Sirve la carpeta web/ (la misma app, compilada para navegador) en un hilo aparte."""
    import functools, http.server, os, threading
    web = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
    if not os.path.isfile(os.path.join(web, "index.html")):
        return False

    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("0.0.0.0", WEB_PORT), functools.partial(H, directory=web))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return True


async def main():
    import websockets
    rv = Rover(sim="--sim" in sys.argv)

    async def h(ws, *_):
        await atiende(rv, ws)

    async with websockets.serve(h, "0.0.0.0", PORT, ping_interval=5, ping_timeout=5):
        print("Rover listo en ws://0.0.0.0:%d %s" % (PORT, "(SIMULADO)" if rv.sim else ""), flush=True)
        if sirve_web():
            print("Control en el navegador del celular: http://10.42.0.1:%d" % WEB_PORT, flush=True)
        if rv.err_a or rv.err_b:
            print("  aviso:", rv.err_a or "", rv.err_b or "", flush=True)
        await ciclo(rv)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
