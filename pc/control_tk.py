#!/usr/bin/env python3
"""Control del rover desde la PC (tkinter). Habla con rover_server.py de la Raspberry.

    pip install websockets
    python control_tk.py                 # busca sola: marico-rasp.local y 10.42.0.1
    python control_tk.py 192.168.1.50    # o una direccion a mano

Manejo: flechas o W A S D (mantener), o arrastrar el joystick con el raton.
ESPACIO = PARO.  M = armar / desarmar motores.  1 2 3 = ECO / CRUCERO / TURBO.
"""
import asyncio
import json
import queue
import sys
import threading
import tkinter as tk

import websockets

HOSTS = sys.argv[1:] or ["marico-rasp.local", "10.42.0.1"]
PORT = 8765
MODOS = [("ECO", 60), ("CRUCERO", 130), ("TURBO", 270)]
BG, CARD, N, DIM, OK, BAD, WARN = "#03070d", "#0b1622", "#00e5ff", "#5f8aa3", "#00e676", "#ff1744", "#ffab00"


class Enlace(threading.Thread):
    """Hilo con el WebSocket: se reconecta solo y va probando las direcciones."""

    def __init__(self):
        super().__init__(daemon=True)
        self.salida = queue.Queue()
        self.estado = None
        self.logs = queue.Queue()
        self.link = "conectando"
        self.host = ""

    def send(self, **msg):
        if self.link == "conectado":
            self.salida.put(json.dumps(msg))

    def run(self):
        asyncio.run(self._ciclo())

    async def _ciclo(self):
        i = 0
        while True:
            self.host = HOSTS[i % len(HOSTS)]
            i += 1
            self.link = "conectando"
            try:
                async with websockets.connect("ws://%s:%d" % (self.host, PORT), open_timeout=2, ping_interval=5) as ws:
                    self.link = "conectado"
                    i -= 1                      # esta direccion sirve: se repite al reconectar
                    while not self.salida.empty():
                        self.salida.get_nowait()
                    await asyncio.gather(self._lee(ws), self._escribe(ws))
            except Exception:
                pass
            self.link, self.estado = "sin conexion", None
            await asyncio.sleep(0.5)

    async def _lee(self, ws):
        async for raw in ws:
            m = json.loads(raw)
            if m.get("t") == "state":
                self.estado = m
            elif m.get("t") == "log":
                self.logs.put(m["msg"])

    async def _escribe(self, ws):
        while True:
            try:
                await ws.send(self.salida.get_nowait())
            except queue.Empty:
                await asyncio.sleep(0.02)


class App:
    R = 110          # radio del joystick

    def __init__(self, root, enlace):
        self.root, self.e = root, enlace
        self.armado = False
        self.limite = 130
        self.teclas = set()
        self.raton = None            # (x, y) -1..1 mientras se arrastra
        root.title("Rover · control")
        root.configure(bg=BG)
        root.minsize(760, 560)

        # ---- arriba: estado
        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=14, pady=(10, 4))
        self.l_link = tk.Label(top, text="● conectando", fg=WARN, bg=BG, font=("Consolas", 12, "bold"))
        self.l_link.pack(side="left")
        self.l_bat = tk.Label(top, text="BATERÍA —", fg=N, bg=BG, font=("Consolas", 12, "bold"))
        self.l_bat.pack(side="right")
        self.l_esp = tk.Label(top, text="", fg=DIM, bg=BG, font=("Consolas", 10))
        self.l_esp.pack(side="right", padx=16)

        cuerpo = tk.Frame(root, bg=BG)
        cuerpo.pack(fill="both", expand=True, padx=14)

        # ---- izquierda: joystick y botones
        izq = tk.Frame(cuerpo, bg=BG)
        izq.pack(side="left", fill="y")
        self.cv = tk.Canvas(izq, width=2 * self.R + 20, height=2 * self.R + 20, bg=BG, highlightthickness=0)
        self.cv.pack(pady=6)
        c = self.R + 10
        self.cv.create_oval(10, 10, 2 * self.R + 10, 2 * self.R + 10, outline=N, width=2, fill=CARD)
        self.cv.create_line(c, 24, c, 2 * self.R - 4, fill="#12303f")
        self.cv.create_line(24, c, 2 * self.R - 4, c, fill="#12303f")
        self.knob = self.cv.create_oval(c - 34, c - 34, c + 34, c + 34, fill=N, outline="")
        self.cv.bind("<Button-1>", self._arrastra)
        self.cv.bind("<B1-Motion>", self._arrastra)
        self.cv.bind("<ButtonRelease-1>", lambda _e: setattr(self, "raton", None))

        fb = tk.Frame(izq, bg=BG)
        fb.pack(fill="x", pady=4)
        self.b_arma = tk.Button(fb, text="ARMAR (M)", command=self.arma, bg=CARD, fg=N, activebackground=CARD,
                                font=("Consolas", 12, "bold"), relief="flat", width=12, height=2)
        self.b_arma.pack(side="left", padx=(0, 6))
        tk.Button(fb, text="PARO (espacio)", command=self.paro, bg=BAD, fg="white", activebackground=BAD,
                  font=("Consolas", 12, "bold"), relief="flat", width=14, height=2).pack(side="left")
        fm = tk.Frame(izq, bg=BG)
        fm.pack(fill="x", pady=4)
        self.b_modo = []
        for k, (nom, rpm) in enumerate(MODOS):
            b = tk.Button(fm, text="%d %s\n%d rpm" % (k + 1, nom, rpm), command=lambda r=rpm: self.modo(r), bg=CARD, fg=DIM,
                          activebackground=CARD, font=("Consolas", 9, "bold"), relief="flat", width=9)
            b.pack(side="left", padx=(0, 4))
            self.b_modo.append((b, rpm))
        self.l_cmd = tk.Label(izq, text="", fg=DIM, bg=BG, font=("Consolas", 10))
        self.l_cmd.pack(anchor="w", pady=2)
        tk.Label(izq, text="Flechas / WASD: manejar", fg=DIM, bg=BG, font=("Consolas", 9)).pack(anchor="w")

        # ---- derecha: ruedas, pruebas, registro
        der = tk.Frame(cuerpo, bg=BG)
        der.pack(side="left", fill="both", expand=True, padx=(16, 0))
        self.l_vel = tk.Label(der, text="0 rpm", fg=N, bg=BG, font=("Consolas", 30))
        self.l_vel.pack(anchor="w")
        fr = tk.Frame(der, bg=BG)
        fr.pack(fill="x", pady=4)
        self.l_rpm = []
        for i in range(6):
            lb = tk.Label(fr, text="M%d    0" % (i + 1), fg=N, bg=CARD, font=("Consolas", 12), width=12, anchor="w", padx=8, pady=4)
            lb.grid(row=i // 2, column=i % 2, padx=3, pady=3, sticky="we")
            self.l_rpm.append(lb)
        tk.Label(der, text="Izquierda: M1 M3 M5 · Derecha: M2 M4 M6", fg=DIM, bg=BG, font=("Consolas", 9)).pack(anchor="w")

        fp = tk.Frame(der, bg=BG)
        fp.pack(fill="x", pady=(10, 2))
        tk.Label(fp, text="PRUEBAS", fg=DIM, bg=BG, font=("Consolas", 10, "bold")).pack(side="left", padx=(0, 8))
        for nom, ident in (("Comunicación", "com"), ("Servos", "servos"), ("Motores 1×1", "motores"), ("Avanzar", "avanza"), ("Girar", "gira")):
            tk.Button(fp, text=nom, command=lambda t=ident: self.prueba(t), bg=CARD, fg="#cfe9ff", activebackground=CARD,
                      font=("Consolas", 9), relief="flat").pack(side="left", padx=2)
        self.log = tk.Text(der, height=10, bg="#010409", fg="#cfe9ff", font=("Consolas", 10), relief="flat", state="disabled")
        self.log.pack(fill="both", expand=True, pady=6)

        root.bind("<KeyPress>", self._tecla)
        root.bind("<KeyRelease>", lambda ev: self.teclas.discard(ev.keysym.lower()))
        root.bind("<FocusOut>", lambda _e: self.teclas.clear())      # sin foco no se queda acelerando
        root.protocol("WM_DELETE_WINDOW", self.cierra)
        self.modo(self.limite)
        self.tick()

    # ---- acciones
    def arma(self, on=None):
        self.armado = (not self.armado) if on is None else on
        self.e.send(t="enable", on=self.armado)

    def paro(self):
        self.armado = False
        self.teclas.clear()
        self.raton = None
        self.e.send(t="stop")

    def modo(self, rpm):
        self.limite = rpm
        for b, r in self.b_modo:
            b.configure(fg=N if r == rpm else DIM)

    def prueba(self, nombre):
        self.armado = False
        self.e.send(t="test", name=nombre)

    def cierra(self):
        self.e.send(t="stop")
        self.root.after(150, self.root.destroy)

    def _tecla(self, ev):
        k = ev.keysym.lower()
        if k == "space":
            self.paro()
        elif k == "m":
            self.arma()
        elif k in ("1", "2", "3"):
            self.modo(MODOS[int(k) - 1][1])
        else:
            self.teclas.add(k)

    def _arrastra(self, ev):
        c = self.R + 10
        x, y = (ev.x - c) / (self.R - 34), (c - ev.y) / (self.R - 34)
        d = max(1.0, (x * x + y * y) ** 0.5)
        self.raton = (x / d, y / d)

    def _stick(self):
        if self.raton:
            return self.raton
        t = self.teclas
        y = (1 if t & {"up", "w"} else 0) - (1 if t & {"down", "s"} else 0)
        x = (1 if t & {"right", "d"} else 0) - (1 if t & {"left", "a"} else 0)
        return float(x), float(y)

    # ---- 10 veces por segundo: manda la orden y refresca la pantalla
    def tick(self):
        e, st = self.e, self.e.estado
        if e.link != "conectado":
            self.armado = False
        x, y = self._stick() if self.armado else (0.0, 0.0)
        c = self.R + 10
        px, py = c + x * (self.R - 34), c - y * (self.R - 34)
        self.cv.coords(self.knob, px - 34, py - 34, px + 34, py + 34)
        g = x * 0.6
        m = max(1.0, abs(y) + abs(g))
        izq, der = round((y + g) / m * self.limite), round((y - g) / m * self.limite)
        if self.armado:
            e.send(t="drive", l=izq, r=der)
        self.l_cmd.configure(text="orden: izq %d · der %d rpm" % (izq, der))

        a = st["a"] if st else None
        b = st["b"] if st else None
        if e.link == "conectado":
            self.l_link.configure(text="● ENLACE ACTIVO (%s)%s" % (e.host, " · SIMULADO" if st and st.get("sim") else ""), fg=OK)
        else:
            self.l_link.configure(text="● buscando al rover… (%s)" % e.host, fg=WARN)
        self.l_esp.configure(text="ESP32-A %s · ESP32-B %s" % ("OK" if a and a["ok"] else "—", "OK" if b and b["ok"] else "—"))
        self.l_bat.configure(text="BATERÍA %s" % ("%.1f V" % (b["mv"] / 1000) if b and b["ok"] and b["mv"] else "—"))
        rpm = a["rpm"] if a and a["ok"] else [0] * 6
        self.l_vel.configure(text="%.0f rpm" % (sum(rpm) / 6))
        for i, lb in enumerate(self.l_rpm):
            bloq = bool(a and a["bloq"] & (1 << i))
            lb.configure(text="M%d %5.0f%s" % (i + 1, rpm[i], " BLOQ" if bloq else ""), fg=BAD if bloq else N)
        en = bool(a and a["en"])
        self.b_arma.configure(text="ACTIVO (M)" if self.armado else "ARMAR (M)", fg=OK if self.armado and en else N)
        while not e.logs.empty():
            self.log.configure(state="normal")
            self.log.insert("end", e.logs.get_nowait() + "\n")
            self.log.see("end")
            self.log.configure(state="disabled")
        self.root.after(100, self.tick)


if __name__ == "__main__":
    enlace = Enlace()
    enlace.start()
    raiz = tk.Tk()
    App(raiz, enlace)
    raiz.mainloop()
