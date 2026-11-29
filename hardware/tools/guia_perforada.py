# -*- coding: utf-8 -*-
"""
Guia en UNA hoja (A3 apaisada) para armar las 2 tarjetas del rover en PLACA PERFORADA (un pad por
perforacion, paso 2.54 mm), con las mismas conexiones del esquematico.

Cada tarjeta se describe aqui sobre la cuadricula: en que perforacion va cada pata, que perforaciones
se unen por el lado del cobre (soldadura o alambre desnudo) y que cables aislados hacen falta.
Antes de dibujar se comprueba contra rover_design.py (el mismo origen del esquematico y de las PCB):
 - cada pata cae en una perforacion distinta y cada perforacion lleva una sola red;
 - las uniones solo tocan patas de su misma red;
 - todas las patas de cada red quedan unidas entre si (no falta ni sobra ninguna conexion).

Uso:  cd hardware/tools && python3 guia_perforada.py
Sale: hardware/guia_perforada.png (y .pdf, .svg)
"""
import json, math, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
from guia_soldadura import Hoja, RES, BANDA, LED, TXT, MUTE, ROJO, rot_rect, etiqueta  # noqa: E402

W, H = 420.0, 297.0
P = 3.3                         # mm de hoja por perforacion
F = P / 2.9                     # factor de los textos
K = P / 2.54                    # mm de hoja por mm real


def letras(c):
    """Columna -> A..Z, AA.."""
    s = ""
    c += 1
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


def camino(*pts):
    """Lista de perforaciones de una union que pasa por los puntos dados (tramos rectos)."""
    out = [pts[0]]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        assert x0 == x1 or y0 == y1, ("tramo en diagonal", (x0, y0), (x1, y1))
        n = abs(x1 - x0) + abs(y1 - y0)
        for k in range(1, n + 1):
            out.append((x0 + (x1 - x0) * k // n, y0 + (y1 - y0) * k // n))
    return out


# =============================================================== TRACCION (31 x 49 perforaciones)
def traccion():
    C, R = 31, 49
    comps, runs, wires = [], [], []

    def comp(ref, kind, pins, **kw):
        comps.append(dict(ref=ref, kind=kind, pins=pins, **kw))

    def run(net, *pts):
        runs.append((net, camino(*pts)))

    # ESP32-A vertical, USB arriba: fila izquierda col 10 (pines 30..16), derecha col 20 (15..1)
    esp = {n: (20, 23 - (n - 1)) for n in range(1, 16)}
    esp.update({n: (10, 23 - (n - 16)) for n in range(16, 31)})
    comp("U2", "esp", esp, nombre="ESP32-A", usb="arriba")
    # bornas de los L298N en la orilla izquierda (KF301 de 5.08 mm: un tornillo cada 2 perforaciones)
    for ref, r0, rot in (("J43", 2, "L298N #3 (M5/M6)"), ("J42", 14, "L298N #2 (M3/M4)"), ("J41", 26, "L298N #1 (M1/M2)")):
        comp(ref, "borna", {i + 1: (1, r0 + 2 * i) for i in range(6)}, boca="izq", rotulo=rot)
    # J5 a un lado del eje del modulo: el enchufe USB de la ESP32 pasa por las columnas N a R
    comp("J5", "borna", {1: (21, 1), 2: (19, 1)}, boca="arriba", rotulo="entra 5 V")
    comp("C2", "elec", {1: (25, 1), 2: (25, 3)})
    comp("D5", "diodo", {1: (20, 7), 2: (20, 3)})
    comp("R25", "res", {1: (22, 7), 2: (26, 7)})
    comp("D3", "led", {1: (28, 7), 2: (27, 7)})
    comp("R21", "res", {1: (21, 11), 2: (25, 11)})
    comp("R13", "res", {1: (25, 13), 2: (21, 13)})
    comp("R14", "res", {1: (21, 14), 2: (25, 14)})
    comp("J9", "borna", {3: (28, 13), 2: (28, 15), 1: (28, 17)}, boca="der", rotulo="a la Pi (UART2)")
    # divisores de encoder: 6 bloques en fila debajo del modulo
    bx = {6: 5, 5: 9, 4: 13, 3: 17, 2: 21, 1: 25}
    for m, x in bx.items():
        comp("R%d" % m, "res", {2: (x, 39), 1: (x, 43)})
        comp("R%d" % (m + 6), "res", {1: (x + 1, 39), 2: (x + 1, 43)})
        comp("C%d" % (10 + m), "cer", {1: (x + 2, 39), 2: (x + 2, 41)})
    comp("J8", "borna", {i + 1: (1 + 2 * i, 46) for i in range(5)}, boca="abajo", rotulo="encoders M6 M5 M4")
    comp("J7", "borna", {i + 1: (25 - 2 * i, 46) for i in range(5)}, boca="abajo", rotulo="encoders M3 M2 M1")

    # ---- uniones por el lado del cobre
    run("MOTOR_EN", (3, 2), (0, 2), (0, 26), (1, 26))
    run("MOTOR_EN", (0, 14), (1, 14))
    run("MOTOR_EN", (19, 11), (21, 11))
    run("U6_IN4", (1, 4), (9, 4), (9, 11), (10, 11))
    run("U6_IN3", (1, 6), (8, 6), (8, 12), (10, 12))
    run("U6_IN2", (1, 8), (7, 8), (7, 13), (10, 13))
    run("U6_IN1", (1, 10), (6, 10), (6, 14), (10, 14))
    run("U5_IN4", (1, 16), (3, 16), (3, 15), (10, 15))
    run("U5_IN3", (1, 18), (4, 18), (4, 16), (10, 16))
    run("U5_IN2", (1, 20), (5, 20), (5, 17), (10, 17))
    run("U5_IN1", (1, 22), (6, 22), (6, 18), (10, 18))
    run("U4_IN4", (1, 28), (7, 28), (7, 19), (10, 19))
    run("U4_IN3", (1, 30), (8, 30), (8, 21), (10, 21))
    run("U4_IN2", (1, 32), (9, 32), (9, 22), (10, 22))
    run("U4_IN1", (1, 34), (10, 34), (10, 23))
    # GND
    run("GND", (19, 1), (19, 10))
    run("GND", (10, 10), (28, 10))
    run("GND", (11, 10), (11, 35), (2, 35), (2, 36), (0, 36), (0, 46), (1, 46))
    run("GND", (0, 41), (28, 41), (28, 17))
    run("GND", (16, 41), (16, 46), (17, 46))
    run("GND", (25, 3), (25, 5), (28, 5), (28, 10))
    run("GND", (25, 10), (25, 11))
    run("GND", (1, 12), (5, 12))
    run("GND", (1, 24), (5, 24))
    for x in bx.values():
        run("GND", (x + 1, 43), (x + 1, 41))
    # +5V
    # el +5V baja por la ultima columna y la ultima fila, con una perforacion libre de separacion
    run("+5V", (21, 1), (30, 1), (30, 48), (3, 48), (3, 46))
    run("+5V", (21, 1), (21, 2), (20, 2), (20, 3))
    run("+5V", (22, 1), (22, 7))
    run("+5V", (19, 48), (19, 46))
    run("VIN_A", (20, 7), (20, 9))
    run("LED5_A", (26, 7), (27, 7))
    run("ESPA_RX", (20, 13), (21, 13))
    run("ESPA_TX", (20, 14), (21, 14))
    run("PI_TXD2", (25, 13), (28, 13))
    run("PI_RXD2", (25, 14), (26, 14), (26, 15), (28, 15))
    # canal A de los encoders: del pin de la ESP32 (por debajo del modulo) al nodo de su divisor
    run("ENC6_A", (20, 17), (14, 17), (14, 36), (5, 36), (5, 39), (7, 39))
    run("ENC5_A", (20, 18), (15, 18), (15, 37), (9, 37), (9, 39), (11, 39))
    run("ENC4_A", (20, 19), (16, 19), (16, 38), (13, 38), (13, 39), (15, 39))
    run("ENC3_A", (20, 20), (17, 20), (17, 39), (19, 39))
    run("ENC2_A", (20, 21), (18, 21), (18, 37), (21, 37), (21, 39), (23, 39))
    run("ENC1_A", (20, 22), (19, 22), (19, 36), (25, 36), (25, 39), (27, 39))
    run("ENC6_A5V", (5, 43), (5, 46))
    run("ENC5_A5V", (9, 43), (9, 44), (7, 44), (7, 46))
    run("ENC4_A5V", (13, 43), (13, 45), (9, 45), (9, 46))
    run("ENC1_A5V", (25, 43), (25, 46))
    run("ENC2_A5V", (21, 43), (21, 44), (23, 44), (23, 46))
    run("ENC3_A5V", (17, 43), (17, 45), (21, 45), (21, 46))
    # ---- cables aislados (por el lado de las piezas, de perforacion libre a perforacion libre)
    wires.append(("MOTOR_EN", (3, 2), (19, 11)))
    wires.append(("GND", (5, 12), (5, 24)))
    wires.append(("GND", (4, 24), (4, 35)))
    return dict(v="traccion", titulo="TRACCIÓN", C=C, R=R, comps=comps, runs=runs, wires=wires)


# =============================================================== SERVOS (30 x 34 perforaciones)
def servos():
    C, R = 30, 34
    comps, runs, wires = [], [], []

    def comp(ref, kind, pins, **kw):
        comps.append(dict(ref=ref, kind=kind, pins=pins, **kw))

    def run(net, *pts):
        runs.append((net, camino(*pts)))

    # ESP32-B horizontal, USB a la izquierda: fila de arriba (pines 15..1) y fila de abajo (30..16)
    esp = {n: (19 - (n - 1), 10) for n in range(1, 16)}
    esp.update({n: (19 - (n - 16), 20) for n in range(16, 31)})
    comp("U3", "esp", esp, nombre="ESP32-B", usb="izquierda")
    comp("J5", "borna", {2: (1, 3), 1: (1, 5)}, boca="izq", rotulo="entra 5 V")
    comp("D6", "diodo", {2: (5, 5), 1: (5, 9)})
    comp("J2", "borna", {2: (28, 1), 1: (28, 3)}, boca="der", rotulo="batería")
    comp("R22", "res", {1: (16, 1), 2: (16, 5)})
    comp("R23", "res", {1: (16, 7), 2: (20, 7)})
    comp("C5", "cer", {1: (16, 8), 2: (18, 8)})
    comp("R24", "res", {1: (22, 1), 2: (22, 5)})
    comp("D2", "led", {2: (22, 6), 1: (22, 7)})
    comp("D4", "led", {1: (25, 7), 2: (25, 8)})
    comp("R26", "res", {2: (25, 9), 1: (25, 13)})
    comp("J6", "borna", {2: (28, 13), 1: (28, 15)}, boca="der", rotulo="entran 6 V")
    comp("C3", "elec", {1: (25, 19), 2: (27, 19)})
    comp("C4", "elec", {1: (25, 24), 2: (27, 24)})
    comp("R15", "res", {1: (7, 21), 2: (7, 25)})
    comp("R16", "res", {1: (8, 21), 2: (8, 25)})
    comp("J9", "borna", {1: (3, 32), 2: (5, 32), 3: (7, 32)}, boca="abajo", rotulo="a la Pi (UART4)")
    col = {8: 9, 7: 11, 6: 13, 5: 15, 4: 17, 3: 19, 2: 21, 1: 23}
    for n, c in col.items():
        comp("J%d" % (30 + n), "servo", {3: (c, 29), 2: (c, 30), 1: (c, 31)}, n=n)

    run("+5V", (1, 5), (5, 5))
    run("VIN_B", (5, 9), (5, 10))
    run("GND", (28, 3), (0, 3), (0, 33), (9, 33), (9, 31), (27, 31), (27, 15), (28, 15))
    run("GND", (6, 3), (6, 20))
    run("GND", (20, 3), (20, 8), (18, 8))
    run("GND", (22, 7), (26, 7), (26, 3))
    run("GND", (3, 33), (3, 32))
    run("VBAT_F", (16, 1), (28, 1))
    run("VBAT_SENSE", (16, 5), (16, 10))
    run("LED12_A", (22, 5), (22, 6))
    run("LEDS_A", (25, 9), (25, 8))
    run("SERVO_V", (9, 30), (25, 30), (25, 13), (28, 13))
    run("ESPB_RX", (7, 20), (7, 21))
    run("ESPB_TX", (8, 20), (8, 21))
    run("PI_TXD4", (7, 25), (7, 26), (5, 26), (5, 32))
    run("PI_RXD4", (8, 25), (8, 27), (7, 27), (7, 32))
    run("SERVO1", (19, 20), (19, 21), (23, 21), (23, 29))
    run("SERVO2", (18, 20), (18, 22), (21, 22), (21, 29))
    run("SERVO3", (15, 20), (15, 23), (19, 23), (19, 29))
    run("SERVO4", (14, 20), (14, 24), (17, 24), (17, 29))
    run("SERVO5", (13, 20), (13, 25), (15, 25), (15, 29))
    run("SERVO6", (11, 20), (11, 26), (13, 26), (13, 29))
    run("SERVO7", (10, 20), (10, 27), (11, 27), (11, 29))
    run("SERVO8", (9, 20), (9, 29))
    return dict(v="servos", titulo="SERVOS", C=C, R=R, comps=comps, runs=runs, wires=wires)


# =============================================================== comprobacion contra el diseno
def diseno(variante):
    code = ("import json, rover_design as D\n"
            "print('@@' + json.dumps([dict(ref=c['ref'], value=c['value'], "
            "pins={str(k): n for k, n in c['pins'].items()}) for c in D.build()]))")
    env = dict(os.environ, ROVER_VARIANT=variante)
    r = subprocess.run([sys.executable, "-c", code], cwd=HERE, env=env, capture_output=True, text=True)
    linea = [l for l in r.stdout.splitlines() if l.startswith("@@")]
    return {c["ref"]: c for c in json.loads(linea[0][2:])}


def comprueba(b):
    """Devuelve (errores, red de cada perforacion). El diseno manda: las redes de cada pata salen de
    rover_design.py, no de este archivo."""
    D = diseno(b["v"])
    err = []
    C, R = b["C"], b["R"]
    hoyo = {}                   # (c, r) -> red
    pata = {}                   # (c, r) -> "ref.pin"
    refs = set()
    for cp in b["comps"]:
        ref = cp["ref"]
        refs.add(ref)
        if ref not in D:
            err.append("%s no existe en el diseno" % ref)
            continue
        cp["value"] = D[ref]["value"]
        dp = D[ref]["pins"]
        if set(map(str, cp["pins"])) != set(dp):
            err.append("%s: patas %s, el diseno tiene %s" % (ref, sorted(map(str, cp["pins"])), sorted(dp)))
        cp["net"] = {}
        for n, h in cp["pins"].items():
            net = dp.get(str(n))
            cp["net"][n] = net
            if not (0 <= h[0] < C and 0 <= h[1] < R):
                err.append("%s.%s fuera de la placa %s" % (ref, n, h))
            if h in pata:
                err.append("%s.%s y %s en la misma perforacion %s" % (ref, n, pata[h], h))
            pata[h] = "%s.%s" % (ref, n)
            hoyo[h] = net if net else "(sin conectar %s.%s)" % (ref, n)
    faltan = [r for r in D if r not in refs and not r.startswith("H")]
    if faltan:
        err.append("piezas del diseno que faltan: %s" % faltan)
    # uniones
    padre = {}

    def find(a):
        while padre.setdefault(a, a) != a:
            padre[a] = padre[padre[a]]
            a = padre[a]
        return a

    for net, hs in b["runs"]:
        for h in hs:
            if not (0 <= h[0] < C and 0 <= h[1] < R):
                err.append("union %s fuera de la placa en %s" % (net, h))
            if hoyo.get(h, net) != net:
                err.append("union de %s pasa por %s, que es de %s (%s)" % (net, h, hoyo[h], pata.get(h, "union")))
            hoyo[h] = net
        for a, c in zip(hs, hs[1:]):
            padre[find(a)] = find(c)
    for net, a, c in b["wires"]:
        for h in (a, c):
            if h in pata:
                err.append("cable %s termina en una pata (%s)" % (net, pata[h]))
            if hoyo.get(h) != net:
                err.append("cable %s termina en %s, que es de %s" % (net, h, hoyo.get(h)))
        padre[find(a)] = find(c)
    # cada red del diseno: todas sus patas en un solo grupo
    por_red = {}
    for cp in b["comps"]:
        for n, h in cp["pins"].items():
            if cp.get("net", {}).get(n):
                por_red.setdefault(cp["net"][n], []).append((h, "%s.%s" % (cp["ref"], n)))
    for net, lst in sorted(por_red.items()):
        grupos = {}
        for h, nom in lst:
            grupos.setdefault(find(h), []).append(nom)
        if len(lst) > 1 and len(grupos) > 1:
            err.append("red %s partida en %d: %s" % (net, len(grupos), list(grupos.values())))
    # ninguna union de una red sin patas (sobraria)
    for net, hs in b["runs"]:
        if net not in por_red:
            err.append("union de una red que no existe: %s" % net)
    # dos redes distintas nunca comparten grupo (lo garantiza 'hoyo', se comprueba igual)
    red_de_grupo = {}
    for h, net in hoyo.items():
        if net.startswith("("):
            continue
        g = find(h)
        if red_de_grupo.setdefault(g, net) != net:
            err.append("CORTO entre %s y %s" % (red_de_grupo[g], net))
    b["hoyo"], b["pata"] = hoyo, pata
    return err


# =============================================================== dibujo
SENAL = ["#1565c0", "#2e7d32", "#8e24aa", "#00acc1", "#8d6e63", "#f9a825", "#546e7a"]
FIJO = {"GND": "#111111", "+5V": "#c2185b", "SERVO_V": "#e65100", "VBAT_F": "#c62828", "VIN_A": "#f06292", "VIN_B": "#f06292"}


def colores(b):
    """Un color por union de modo que dos redes en perforaciones vecinas (tambien en diagonal) nunca
    compartan color."""
    hoyo = {}
    for net, hs in b["runs"]:
        for h_ in hs:
            hoyo[h_] = net
    for cp in b["comps"]:
        for n, h_ in cp["pins"].items():
            if cp["net"][n]:
                hoyo[h_] = cp["net"][n]
    vec = {}
    for (c, r), net in hoyo.items():
        for dc in (-1, 0, 1):
            for dr in (-1, 0, 1):
                o = hoyo.get((c + dc, r + dr))
                if o and o != net:
                    vec.setdefault(net, set()).add(o)
    col = dict((n, FIJO[n]) for n in hoyo.values() if n in FIJO)
    for net in sorted(set(hoyo.values()), key=lambda n: (-len(vec.get(n, ())), n)):
        if net in col:
            continue
        usados = {col[o] for o in vec.get(net, ()) if o in col}
        libres = [c for c in SENAL if c not in usados]
        cuenta = {c: sum(1 for v in col.values() if v == c) for c in SENAL}
        col[net] = min(libres or SENAL, key=lambda c: cuenta[c])
        assert libres, "sin color libre para " + net
    return col


def vista(h, b, vx, vy, abajo):
    """Dibuja la placa `b` con la perforacion A1 en (vx, vy). abajo=True: lado del cobre (espejo)."""
    C, R = b["C"], b["R"]
    X = (lambda c: vx + (C - 1 - c) * P) if abajo else (lambda c: vx + c * P)
    Y = lambda r: vy + r * P
    sx = -1 if abajo else 1
    h.rect(vx - P * 0.9, vy - P * 0.9, (C - 1) * P + P * 1.8, (R - 1) * P + P * 1.8, "#e9dcc0" if not abajo else "#dfe7d6", "#8d6e3f", 0.4, 1.5)
    for c in range(C):
        h.t(X(c), vy - P * 1.25, letras(c), 1.55 * F, MUTE, "middle", 700)
        h.t(X(c), Y(R - 1) + P * 1.7, letras(c), 1.55 * F, MUTE, "middle", 700)
    for r in range(R):
        h.t(vx - P * 1.25, Y(r) + 0.55, str(r + 1), 1.55 * F, MUTE, "end", 700)
        h.t(vx + (C - 1) * P + P * 1.25, Y(r) + 0.55, str(r + 1), 1.55 * F, MUTE, "start", 700)
    col_red = colores(b)
    # perforaciones
    for c in range(C):
        for r in range(R):
            h.circ(X(c), Y(r), 0.42, "#ffffff", "#b8a37a" if not abajo else "#9aa88c", 0.12)
    if abajo:
        for net, hs in b["runs"]:
            col = col_red[net]
            pts = " ".join("%.2f,%.2f" % (X(c), Y(r)) for c, r in hs)
            h.a('<polyline points="%s" fill="none" stroke="%s" stroke-width="%.2f" stroke-linecap="round" stroke-linejoin="round"/>'
                % (pts, col, 1.35 if net in ("GND", "+5V", "SERVO_V") else 1.05))
        for cp in b["comps"]:
            for n, hh in cp["pins"].items():
                net = cp["net"][n]
                h.circ(X(hh[0]), Y(hh[1]), 0.78, "#ffffff" if not net else "#ffd54f", "#111111", 0.28)
        for net, a, c in b["wires"]:
            o = 0.3 * P if a[0] == c[0] else 0.0
            h.line(X(a[0]) + o, Y(a[1]), X(c[0]) + o, Y(c[1]), ROJO, 0.55, 'stroke-dasharray="1.4 0.9"')
            for q in (a, c):
                h.circ(X(q[0]), Y(q[1]), 1.0, "none", ROJO, 0.4)
        rotulos_abajo(h, b, X, Y)
        return
    # ---- lado de las piezas: uniones en transparencia
    for net, hs in b["runs"]:
        pts = " ".join("%.2f,%.2f" % (X(c), Y(r)) for c, r in hs)
        h.a('<polyline points="%s" fill="none" stroke="#7d8fa3" stroke-opacity="0.38" stroke-width="0.9" '
            'stroke-linecap="round" stroke-linejoin="round"/>' % pts)
    for cp in b["comps"]:
        pieza(h, b, cp, X, Y)
    for i, (net, a, c) in enumerate(b["wires"], 1):
        h.line(X(a[0]), Y(a[1]), X(c[0]), Y(c[1]), ROJO, 0.95)
        for q in (a, c):
            h.circ(X(q[0]), Y(q[1]), 1.05, "#ffffff", ROJO, 0.45)
        mx, my = (X(a[0]) + X(c[0])) / 2, (Y(a[1]) + Y(c[1])) / 2
        ang = math.degrees(math.atan2(Y(c[1]) - Y(a[1]), X(c[0]) - X(a[0])))
        if ang > 90 or ang < -90:
            ang += 180
        h.t(mx, my - 1.0, "cable %d · %s" % (i, etiqueta(net)), 2.0 * F, ROJO, "middle", 700, rot=ang, halo=True)


def rotulos_abajo(h, b, X, Y):
    """En el lado del cobre: contorno de las bornas y del modulo, y el nombre de cada tornillo."""
    for cp in b["comps"]:
        ps = list(cp["pins"].values())
        xs, ys = [X(p[0]) for p in ps], [Y(p[1]) for p in ps]
        if cp["kind"] == "borna":
            vert = len({p[0] for p in ps}) == 1
            for n, hh in cp["pins"].items():
                lab = etiqueta(cp["net"][n])
                if vert:
                    # en espejo, la boca "izq" queda a la derecha: el nombre va hacia adentro de la placa,
                    # media fila arriba del tornillo, para no tapar las uniones de la orilla
                    dentro = -1 if cp["boca"] == "izq" else 1
                    h.t(X(hh[0]) + dentro * 1.6 * F, Y(hh[1]) - 0.42 * P, lab, 1.75 * F, "#0d2b6b",
                        "end" if dentro < 0 else "start", 700, halo=True)
                else:
                    h.t(X(hh[0]), Y(hh[1]) + (3.0 if cp["boca"] == "abajo" else -1.9), lab, 1.65 * F, "#0d2b6b", "middle", 700, halo=True)
        elif cp["kind"] == "esp":
            h.rect(min(xs) - P * 0.7, min(ys) - P * 0.7, max(xs) - min(xs) + P * 1.4, max(ys) - min(ys) + P * 1.4,
                   "none", "#5b9bd5", 0.3, 1.0, 'stroke-dasharray="1.6 1.1"')
            h.t((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2 + 0.8, cp["nombre"], 3.0 * F, "#1565c0", "middle", 700, halo=True)
        elif cp["kind"] == "servo":
            h.t(xs[0], min(ys) - 1.6, "S%d" % cp["n"], 1.8 * F, "#0d2b6b", "middle", 700, halo=True)


def pieza(h, b, cp, X, Y):
    kind, ref, val = cp["kind"], cp["ref"], cp.get("value", "")
    pins = cp["pins"]
    if kind == "esp":
        ps = list(pins.values())
        xs, ys = [X(p[0]) for p in ps], [Y(p[1]) for p in ps]
        horiz = (max(xs) - min(xs)) > (max(ys) - min(ys))
        ex, ey = (8.0 * K, 1.4 * K) if horiz else (1.4 * K, 8.0 * K)
        x0, x1, y0, y1 = min(xs) - ex, max(xs) + ex, min(ys) - ey, max(ys) + ey
        h.rect(x0, y0, x1 - x0, y1 - y0, "#e3f2fd", "#5b9bd5", 0.35, 1.5, 'stroke-dasharray="1.8 1.2" fill-opacity="0.55"')
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if cp["usb"] == "arriba":
            h.rect(cx - 3.8 * K, y0 - 0.6, 7.6 * K, 5.0 * K, "#90a4ae", "#455a64", 0.3, 0.6)
            h.t(cx, y0 + 3.2, "USB", 2.1 * F, "#ffffff", "middle", 700)
            h.t(cx, cy - 1, cp["nombre"], 3.6 * F, "#1565c0", "middle", 700, halo=True)
            h.t(cx, cy + 3, "USB arriba", 2.0 * F, "#1565c0", "middle", 700, halo=True)
        else:
            h.rect(x0 - 0.6, cy - 3.8 * K, 5.0 * K, 7.6 * K, "#90a4ae", "#455a64", 0.3, 0.6)
            h.t(x0 + 3.3, cy, "USB", 2.1 * F, "#ffffff", "middle", 700, rot=-90)
            h.t(cx + 3, cy - 0.5, cp["nombre"], 3.6 * F, "#1565c0", "middle", 700, halo=True)
            h.t(cx + 3, cy + 3.5, "USB a la izquierda", 2.0 * F, "#1565c0", "middle", 700, halo=True)
        filas = {}
        for n, p in pins.items():
            filas.setdefault(p[1] if horiz else p[0], []).append(p)
        for k_, pts in filas.items():
            fx, fy = [X(q[0]) for q in pts], [Y(q[1]) for q in pts]
            h.rect(min(fx) - P / 2, min(fy) - P / 2, max(fx) - min(fx) + P, max(fy) - min(fy) + P, "#37474f", "#111", 0.25, 0.5)
            for q in pts:
                h.circ(X(q[0]), Y(q[1]), 0.5, "#cfd8dc")
        # numeros de pin en los extremos de cada fila
        for n in (1, 15, 16, 30):
            p = pins[n]
            if horiz:
                izq = n in (15, 30)
                h.t(X(p[0]) + (-2.6 if izq else 2.6) * F, Y(p[1]) + 0.65 * F, str(n), 1.7 * F, "#1565c0", "end" if izq else "start", 700, halo=True)
            else:
                h.t(X(p[0]) + (2.4 if n <= 15 else -2.4), Y(p[1]) + 0.6, str(n), 1.7 * F, "#1565c0", "start" if n <= 15 else "end", 700, halo=True)
        return
    if kind == "borna":
        ps = list(pins.values())
        xs, ys = [X(p[0]) for p in ps], [Y(p[1]) for p in ps]
        vert = len({p[0] for p in ps}) == 1
        # cuerpo de 7.6 mm de fondo, la boca del cable del lado de la orilla
        a, d = 5.08 * K / 2 + 0.3, 3.9 * K
        if vert:
            h.rect(min(xs) - d, min(ys) - a, 2 * d, max(ys) - min(ys) + 2 * a, "#66bb6a", "#2e7d32", 0.3, 0.7)
        else:
            h.rect(min(xs) - a, min(ys) - d, max(xs) - min(xs) + 2 * a, 2 * d, "#66bb6a", "#2e7d32", 0.3, 0.7)
        for n, hh in pins.items():
            x, y = X(hh[0]), Y(hh[1])
            h.circ(x, y, 1.25, "#eceff1", "#37474f", 0.3)
            h.line(x - 0.8, y + 0.8, x + 0.8, y - 0.8, "#37474f", 0.35)
            lab = etiqueta(cp["net"][n])
            col = {"GND": "#000000", "+5V": "#ad1457", "+6V": "#e65100", "+BAT": "#c62828"}.get(lab, "#0d2b6b")
            boca = cp["boca"]
            if boca == "izq":
                h.t(x + 1.9, y + 0.65, lab, 1.8 * F, col, "start", 700, halo=True)
            elif boca == "der":
                h.t(x - 1.9, y + 0.65, lab, 1.8 * F, col, "end", 700, halo=True)
            elif boca == "abajo":
                h.t(x, y - 1.9, lab, 1.7 * F, col, "middle", 700, halo=True)
            else:
                h.t(x, y + 3.1, lab, 1.7 * F, col, "middle", 700, halo=True)
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        txt = "%s · %s" % (ref, cp["rotulo"])
        boca = cp["boca"]
        if boca == "izq":            # el nombre va dentro del cuerpo, del lado de la boca
            h.t(min(xs) - d + 2.3 * F, cy, txt, 1.8 * F, "#0b3d0b", "middle", 700, rot=-90)
        elif boca == "der":
            h.t(max(xs) + d - 0.9 * F, cy, txt, 1.8 * F, "#0b3d0b", "middle", 700, rot=-90)
        elif boca == "abajo":
            h.t(cx, max(ys) + d - 0.8 * F, txt, 1.8 * F, "#0b3d0b", "middle", 700)
        else:
            h.t(cx, min(ys) - d + 2.2 * F, txt, 1.8 * F, "#0b3d0b", "middle", 700)
        return
    if kind == "servo":
        ps = list(pins.values())
        x = X(ps[0][0])
        ys = [Y(p[1]) for p in ps]
        h.rect(x - P / 2, min(ys) - P / 2, P, max(ys) - min(ys) + P, "#37474f", "#111", 0.25, 0.5)
        for p in ps:
            h.rect(X(p[0]) - 0.6, Y(p[1]) - 0.6, 1.2, 1.2, "#ffd54f", "#8d6e3f", 0.12)
        h.t(x, min(ys) - P / 2 - 0.8, "S%d" % cp["n"], 2.1 * F, "#0d2b6b", "middle", 700, halo=True)
        return
    p1, p2 = pins[1], pins[2]
    x1, y1, x2, y2 = X(p1[0]), Y(p1[1]), X(p2[0]), Y(p2[1])
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    L = math.hypot(x2 - x1, y2 - y1)
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
    vert = abs(x1 - x2) < 0.1
    if kind != "elec":
        h.line(x1, y1, x2, y2, "#8a8a8a", 0.4)
    for q in ((x1, y1), (x2, y2)):
        h.circ(q[0], q[1], 0.6, "#b0762c", "#6d4c1b", 0.12)
    if kind == "res":
        rot_rect(h, cx, cy, 6.3 * K, 2.4 * K, ang, RES[val][0], "#5d4037", 0.25, 0.9)
        h.t(cx, cy + 0.75, val, 2.1 * F, TXT, "middle", 700, rot=(-90 if vert else 0))
    elif kind == "cer":
        cod = {"1nF": "102", "100nF": "104"}[val]
        h.a('<ellipse cx="%.2f" cy="%.2f" rx="%.2f" ry="%.2f" fill="#ff9800" stroke="#a65c00" stroke-width="0.25" '
            'transform="rotate(%.2f %.2f %.2f)"/>' % (cx, cy, 3.0 * K, 1.25 * K, ang, cx, cy))
        h.t(cx, cy + 0.7, cod, 1.9 * F, "#3e2723", "middle", 700, rot=(-90 if vert else 0))
    elif kind == "elec":
        r = 5.0 * K
        h.circ(cx, cy, r, "#455a64", "#263238", 0.35, 'fill-opacity="0.92"')
        a2 = math.atan2(y2 - y1, x2 - x1)
        xa, ya = cx + r * math.cos(a2 - 0.62), cy + r * math.sin(a2 - 0.62)
        xb, yb = cx + r * math.cos(a2 + 0.62), cy + r * math.sin(a2 + 0.62)
        h.a('<path d="M%.2f %.2f A%.2f %.2f 0 0 1 %.2f %.2f Z" fill="#cfd8dc"/>' % (xa, ya, r, r, xb, yb))
        for q in ((x1, y1), (x2, y2)):
            h.circ(q[0], q[1], 0.6, "#b0762c", "#6d4c1b", 0.12)
        h.t(x1 - ux * 2.1, y1 - uy * 2.1 + 1.2, "+", 3.6 * F, "#ffeb3b", "middle", 700)
        px, py = -uy, ux
        h.t(cx + px * 3.0, cy + py * 3.0 + 0.7, "%s 1000µF" % ref, 1.7 * F, "#ffffff", "middle", 700, rot=(-90 if abs(px) > 0.5 else 0))
    elif kind == "diodo":
        rot_rect(h, cx, cy, 5.2 * K, 2.7 * K, ang, "#212121", "#000", 0.25, 0.6)
        bx_, by_ = cx - ux * 1.9 * K, cy - uy * 1.9 * K       # banda del lado de la pata 1 (catodo)
        rot_rect(h, bx_, by_, 0.9 * K, 2.7 * K, ang, "#e0e0e0", "#9e9e9e", 0.15, 0)
        if vert:
            h.t(bx_ - 2.4, by_ + 0.7, "banda", 1.9 * F, ROJO, "end", 700, halo=True)
            h.t(cx + 2.9, cy, "%s 1N5819" % ref, 1.8 * F, TXT, "middle", 700, rot=-90, halo=True)
        else:
            h.t(bx_, by_ + 3.6, "banda", 1.9 * F, ROJO, "middle", 700, halo=True)
            h.t(cx, cy - 2.4, "%s 1N5819" % ref, 1.8 * F, TXT, "middle", 700, halo=True)
    elif kind == "led":
        color = next(c for k_, c in LED.items() if k_ in val)
        nombre = next(k_ for k_ in LED if k_ in val)
        r = 2.5 * K
        a1 = math.atan2(y1 - y2, x1 - x2)
        xa, ya = cx + r * math.cos(a1 - 0.75), cy + r * math.sin(a1 - 0.75)
        xb, yb = cx + r * math.cos(a1 + 0.75), cy + r * math.sin(a1 + 0.75)
        h.a('<path d="M%.2f %.2f A%.2f %.2f 0 1 1 %.2f %.2f Z" fill="%s" stroke="#263238" stroke-width="0.3"/>' % (xb, yb, r, r, xa, ya, color))
        for q in ((x1, y1), (x2, y2)):
            h.circ(q[0], q[1], 0.5, "#ffffff", "#263238", 0.12)
        h.t(x1 - ux * 2.6, y1 - uy * 2.6 + 0.8, "K", 2.2 * F, ROJO, "middle", 700, halo=True)
        cp["_led"] = nombre


def main():
    placas = [traccion(), servos()]
    mal = False
    for b in placas:
        e = comprueba(b)
        np_ = sum(len(c["pins"]) for c in b["comps"])
        print("%s: %d piezas, %d patas, %d uniones, %d cables -> %s" % (b["v"], len(b["comps"]), np_, len(b["runs"]), len(b["wires"]),
                                                                   "OK, igual al esquematico" if not e else "%d ERRORES" % len(e)))
        for x in e[:40]:
            print("   ", x)
        mal = mal or bool(e)
    if mal:
        sys.exit(1)
    h = Hoja()
    h.t(10, 11, "Guía para armar en placa perforada · Rover, las 2 tarjetas tal cual el esquemático", 6.4, TXT, weight=700)
    h.t(10, 16.6, "Placa perforada de puntos (un pad por perforación), paso 2.54 mm. Cada perforación tiene nombre: columna (letra) y fila (número). "
                  "Imprimir en A3 o ver en pantalla.", 2.9, MUTE)
    T, Sv = placas
    vy = 37.0
    at, as_ = (T["C"] - 1) * P, (Sv["C"] - 1) * P
    xt1 = 16.5
    xt2 = xt1 + at + 16.5
    xs1 = xt2 + at + 18.0
    vy2 = vy + (Sv["R"] - 1) * P + 24.0

    def titulo(b, x0, y0, cobre):
        if cobre:
            h.t(x0 - 3.5, y0 - 11.4, "%s · lado del COBRE (volteada)" % b["titulo"], 3.6, TXT, weight=700)
            h.t(x0 - 3.5, y0 - 7.9, "así se ve al soldar: la columna A queda a la derecha", 2.2, MUTE)
        else:
            h.t(x0 - 3.5, y0 - 11.4, "%s · lado de las PIEZAS" % b["titulo"], 3.6, TXT, weight=700)
            h.t(x0 - 3.5, y0 - 7.9, "%d × %d perforaciones (%.0f × %.0f mm) · en gris, las uniones que van por debajo"
                % (b["C"], b["R"], b["C"] * 2.54, b["R"] * 2.54), 2.2, MUTE)

    for b, x0, y0, cobre in ((T, xt1, vy, False), (T, xt2, vy, True), (Sv, xs1, vy, False), (Sv, xs1, vy2, True)):
        titulo(b, x0, y0, cobre)
        vista(h, b, x0, y0, cobre)
    # filas de los headers de servo (lado de las piezas)
    s1 = next(c for c in Sv["comps"] if c["kind"] == "servo" and c["n"] == 1)
    for n, txt in ((3, "SIG"), (2, "+6V"), (1, "GND")):
        c, r = s1["pins"][n]
        h.t(xs1 + c * P + 2.6, vy + r * P + 0.7, txt, 2.0, "#0d2b6b", "start", 700, halo=True)
    # ---- columna derecha: que cambia y piezas
    xb = xs1 + as_ + 9.5
    wb = W - 6.0 - xb
    h.rect(xb, 24.0, wb, H - 30.0, "#f7f9fb", "#c9d3dc", 0.3, 2.0)
    h.t(xb + 3.5, 30.5, "Qué cambia respecto\na la tarjeta fresada", 3.1, TXT, weight=700)
    h.t(xb + 3.5, 40.5,
        "· Las conexiones son las mismas\n  del esquemático; solo cambia\n  dónde va cada pieza.\n"
        "· Bornas KF301 de 5.08 mm (un\n  tornillo cada 2 perforaciones).\n  Las KF350 de 3.5 mm NO entran\n  en la cuadrícula. En total:\n  10 de 3 vías y 6 de 2 vías.\n"
        "· Prueba una borna antes: si sus\n  patas no entran, agranda solo\n  esas perforaciones a 1.3 mm.\n"
        "· OJO: J7 (tracción) y J5 (servos)\n  quedan con los tornillos al revés\n  que en la tarjeta fresada. Guíate\n  por el nombre de cada tornillo.\n"
        "· Resistencias y diodo doblados a\n  4 perforaciones; cerámicos y\n  electrolíticos a 2; LED a 1.\n"
        "· Tracción: 31 × 49 perforaciones\n  y 3 cables aislados. Servos:\n  30 × 34 y ningún cable. Cada\n  una cabe en una placa de\n  9 × 15 cm (cuenta las tuyas).", 2.15, MUTE)
    yl = 112.0
    h.line(xb + 3.5, yl - 4.5, xb + wb - 3.5, yl - 4.5, "#c9d3dc", 0.3)
    h.t(xb + 3.5, yl + 1.0, "Piezas", 3.1, TXT, weight=700)
    orden = ["330", "470", "1k", "2.2k", "10k", "20k", "27k", "100k"]
    cuenta = {}
    for b in placas:
        for cp in b["comps"]:
            if cp["kind"] == "res":
                cuenta[cp["value"]] = cuenta.get(cp["value"], 0) + 1
    for i, val in enumerate(orden):
        col, bandas = RES[val]
        xx, yy = xb + 3.5, yl + 5.0 + i * 6.9
        h.rect(xx, yy, 11.0, 3.8, col, "#5d4037", 0.25, 1.0)
        for k_, bn in enumerate(bandas + ("dorado",)):
            h.rect(xx + 1.8 + k_ * 1.9 + (1.1 if k_ == 3 else 0), yy, 1.0, 3.8, BANDA[bn])
        h.t(xx + 13.5, yy + 1.8, "%s ×%d" % (val, cuenta.get(val, 0)), 2.5, TXT, weight=700)
        h.t(xx + 13.5, yy + 4.7, "-".join(bandas).replace("cafe", "café"), 1.85, MUTE)
    yy = yl + 5.0 + 8 * 6.9 + 1.5
    h.a('<ellipse cx="%.2f" cy="%.2f" rx="4.6" ry="2.0" fill="#ff9800" stroke="#a65c00" stroke-width="0.25"/>' % (xb + 9.0, yy + 1.5))
    h.t(xb + 9.0, yy + 2.3, "102", 2.2, "#3e2723", "middle", 700)
    h.t(xb + 17.0, yy + 1.5, "cerámico 1 nF ×6", 2.3, TXT, weight=700)
    h.t(xb + 17.0, yy + 4.6, "“104” = 100 nF ×1 (servos)", 1.9, MUTE)
    yy += 10.5
    h.t(xb + 3.5, yy, "Polaridad", 2.8, TXT, weight=700)
    h.t(xb + 3.5, yy + 4.2,
        "· Electrolítico 1000 µF ×3:\n  pata larga en “+”.\n· LED ×3: pata corta en “K”.\n· Diodo 1N5819 ×2: la banda\n  donde dice “banda”.\n"
        "· Resistencias y cerámicos:\n  sin polaridad.\n· ESP32: en 2 headers hembra\n  1x15, con el USB hacia donde\n  indica el dibujo.", 2.15, MUTE)
    yy += 35.0
    h.line(xb + 3.5, yy - 3.0, xb + wb - 3.5, yy - 3.0, "#c9d3dc", 0.3)
    h.t(xb + 3.5, yy + 2.0, "Lado del cobre", 2.8, TXT, weight=700)
    filas = (("#111111", "GND", 1.35), ("#c2185b", "+5V", 1.35), ("#f06292", "VIN (después del diodo)", 1.05),
             ("#e65100", "+6V de servos", 1.35), ("#c62828", "+batería", 1.05), ("#1565c0", "señales: los colores se\nrepiten; cada línea\ncontinua es una unión", 1.05))
    y_ = yy + 6.5
    for col, txt, sw in filas:
        h.line(xb + 4.0, y_, xb + 13.0, y_, col, sw)
        h.t(xb + 16.0, y_ + 0.8, txt, 2.1, MUTE)
        y_ += 4.9 + 2.8 * txt.count("\n")
    h.circ(xb + 6.0, y_ + 0.3, 0.9, "#ffd54f", "#111111", 0.3)
    h.circ(xb + 11.0, y_ + 0.3, 0.9, "#ffffff", "#111111", 0.3)
    h.t(xb + 16.0, y_ + 1.1, "pata de una pieza; en blanco,\npata sin conexión (se suelda\nigual, sin unirla a nada)", 2.1, MUTE)
    y_ += 11.5
    h.line(xb + 4.0, y_, xb + 13.0, y_, ROJO, 0.55, 'stroke-dasharray="1.4 0.9"')
    h.t(xb + 16.0, y_ + 0.8, "cable aislado: va por el\nlado de las PIEZAS", 2.1, MUTE)
    # ---- franja inferior izquierda: como armarla
    y0 = vy + (T["R"] - 1) * P + 9.5
    x1 = xs1 - 12.5
    h.rect(10, y0, x1 - 10, H - 6.0 - y0, "#f7f9fb", "#c9d3dc", 0.3, 2.0)
    h.t(14, y0 + 6.2, "Cómo armarla", 3.9, TXT, weight=700)
    pasos = [
        ("1", "Ubica las perforaciones", "Cuenta columnas (letras) y filas (números)\ndesde la esquina A1 y marca con plumón\ndónde va cada pieza."),
        ("2", "Mete las piezas por su lado", "De las más bajas a las más altas:\nresistencias, diodo, cerámicos, LED,\nheaders, electrolíticos y bornas."),
        ("3", "Une por el lado del COBRE", "Cada línea de color es una unión: une\ncon soldadura todas las perforaciones\npor las que pasa, y nada más."),
        ("4", "Líneas gruesas = corriente", "GND, +5V y +6V: con alambre de cobre\ndesnudo. En servos usa 18 AWG en el +6V\n(AC14 → columna Z → fila 31) y en su GND\n(AC16 → columna AB → fila 32)."),
        ("5", "Cables aislados (rojo)", "Por el lado de las piezas, de círculo\nrojo a círculo rojo. El cable 1 termina\ndebajo de la ESP32: suéldalo pegado a\nla placa antes de montar el módulo."),
        ("6", "Revisa con multímetro, sin las ESP32", "Dos uniones que no se tocan en el dibujo\nNO deben dar continuidad; revisa sobre todo\n+6V contra GND y contra S1 a S8, y +5V\ncontra GND (un pitido corto es el capacitor)."),
    ]
    for i, (num, tit, txt) in enumerate(pasos):
        x = 14 + (i % 3) * 73.5
        y = y0 + 13.0 + (i // 3) * 20.5
        h.circ(x + 3, y + 0.2, 2.8, "#1565c0")
        h.t(x + 3, y + 1.3, num, 3.0, "#ffffff", "middle", 700)
        h.t(x + 8, y + 1.0, tit, 2.75, TXT, weight=700)
        h.t(x + 8, y + 4.9, txt, 2.2, MUTE)
    svg = os.path.join(HW, "guia_perforada.svg")
    open(svg, "w").write(h.svg())
    png = svg[:-4] + ".png"
    subprocess.run(["rsvg-convert", "-d", "200", "-p", "200", "-b", "white", "-o", png, svg], check=True)
    subprocess.run(["rsvg-convert", "-f", "pdf", "-o", svg[:-4] + ".pdf", svg], check=True)
    print("OK ->", png)


if __name__ == "__main__":
    main()
