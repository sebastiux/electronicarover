# -*- coding: utf-8 -*-
"""
Guia de soldadura en UNA hoja (A3 apaisada): las 2 tarjetas vistas por el lado de las piezas, con el
valor de cada pieza en su lugar, la polaridad, los puentes de alambre y el orden para soldar.

Las posiciones, valores y redes se leen de los .kicad_pcb, asi que la hoja no se separa de la PCB.

Uso:  cd hardware/tools && python3 guia_soldadura.py
Sale: hardware/guia_soldadura.png (y .pdf, .svg)
"""
import csv, math, os, re, subprocess
from xml.sax.saxutils import escape
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.join(HERE, "..")
W, H = 420.0, 297.0
S = 1.75                       # escala de las tarjetas en la hoja
O = 30.0                       # origen de la tarjeta dentro del .kicad_pcb
FONT = "Inter, 'DejaVu Sans', sans-serif"

# color del cuerpo de cada valor de resistencia y sus bandas reales (4 bandas, 5 %)
BANDA = dict(negro="#1b1b1b", cafe="#7b4a21", rojo="#d32f2f", naranja="#f57c00", amarillo="#fdd835",
             violeta="#8e24aa", dorado="#c9a227")
RES = {
    "330": ("#f8bbd0", ("naranja", "naranja", "cafe")),
    "470": ("#ce93d8", ("amarillo", "violeta", "cafe")),
    "1k": ("#a5d6a7", ("cafe", "negro", "rojo")),
    "2.2k": ("#e6ee9c", ("rojo", "rojo", "rojo")),
    "10k": ("#ffd54f", ("cafe", "negro", "naranja")),
    "20k": ("#81d4fa", ("rojo", "negro", "naranja")),
    "27k": ("#b0bec5", ("rojo", "violeta", "naranja")),
    "100k": ("#ffab91", ("cafe", "negro", "amarillo")),
}
LED = {"verde": "#43a047", "rojo": "#e53935", "azul": "#1e88e5"}
TXT, MUTE, ROJO = "#1f2328", "#5b6573", "#d50000"

# rotulos de las bornas: (texto, x, y, giro) en mm de la tarjeta
ROTULOS = {
    "traccion": {
        "J43": ("J43 → L298N #3 (M5/M6)", 11.3, 24.5, -90, "middle"), "J42": ("J42 → L298N #2 (M3/M4)", 11.3, 50.8, -90, "middle"),
        "J41": ("J41 → L298N #1 (M1/M2)", 11.3, 73.0, -90, "middle"),
        "J5": ("J5 · entra 5 V", 58.0, 5.2, 0, "end"), "J9": ("J9 · a la Pi (UART2)", 92.2, 47.4, 0, "end"),
        "J8": ("J8 · encoders M6 M5 M4", 20.5, 96.4, 0, "start"), "J7": ("J7 · encoders M1 M2 M3", 62.3, 96.4, 0, "start"),
    },
    "servos": {
        "J5": ("J5 · entra 5 V", 1.2, 15.4, 0, "start"), "J2": ("J2 · batería (solo medición)", 72.6, 16.2, 0, "end"),
        "J6": ("J6 · entran 6 V", 72.2, 94.0, -90, "middle"), "J9": ("J9 · a la Pi (UART4)", 2.8, 88.9, 0, "start"),
    },
}
# corrimiento del rotulo de referencia de algunas piezas (dx, dy en mm de la tarjeta)
MUEVE = {"traccion": {"R25": (0, 3.75)}, "servos": {}}
REF_ABAJO = {"servos": {"R26"}, "traccion": set()}      # piezas verticales con la referencia abajo
LED_IZQ = {"servos": {"D4"}, "traccion": set()}         # LED con el nombre a la izquierda
ESP = {"traccion": ("ESP32-A", "arriba"), "servos": ("ESP32-B", "izquierda")}
TITULO = {"traccion": "TARJETA DE TRACCIÓN · 96.2 × 110.5 mm", "servos": "TARJETA DE SERVOS · 73.5 × 100 mm"}


class Hoja:
    def __init__(self):
        self.o = []

    def a(self, s):
        self.o.append(s)

    def rect(self, x, y, w, h, fill="none", stroke="none", sw=0.3, rx=0, extra=""):
        self.a('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="%s" stroke="%s" stroke-width="%.2f" %s/>'
               % (x, y, w, h, rx, fill, stroke, sw, extra))

    def circ(self, x, y, r, fill="none", stroke="none", sw=0.3, extra=""):
        self.a('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s" stroke="%s" stroke-width="%.2f" %s/>' % (x, y, r, fill, stroke, sw, extra))

    def line(self, x1, y1, x2, y2, stroke=TXT, sw=0.3, extra=""):
        self.a('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="%.2f" stroke-linecap="round" %s/>'
               % (x1, y1, x2, y2, stroke, sw, extra))

    def t(self, x, y, s, size=2.6, fill=TXT, anchor="start", weight=400, rot=0, halo=False):
        tr = ' transform="rotate(%.1f %.2f %.2f)"' % (rot, x, y) if rot else ""
        for i, ln in enumerate(str(s).split("\n")):
            yy = y + i * size * 1.32
            ex = ' stroke="#ffffff" stroke-width="%.2f" paint-order="stroke" stroke-linejoin="round"' % (size * 0.28) if halo else ""
            self.a('<text x="%.2f" y="%.2f" font-family="%s" font-size="%.2f" fill="%s" text-anchor="%s" font-weight="%d"%s%s>%s</text>'
                   % (x, yy, FONT, size, fill, anchor, weight, tr, ex, escape(ln)))

    def svg(self):
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="%gmm" height="%gmm" viewBox="0 0 %g %g">'
                '<rect width="100%%" height="100%%" fill="#ffffff"/>%s</svg>' % (W, H, W, H, "".join(self.o)))


def rot_rect(h, cx, cy, L, Wd, ang, fill, stroke, sw=0.3, rx=0.6):
    h.a('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="%s" stroke="%s" stroke-width="%.2f" '
        'transform="rotate(%.2f %.2f %.2f)"/>' % (cx - L / 2, cy - Wd / 2, L, Wd, rx, fill, stroke, sw, ang, cx, cy))


def etiqueta(net):
    m = re.match(r"U\d_IN(\d)$", net)
    if m:
        return "IN" + m.group(1)
    m = re.match(r"ENC(\d)_A5V$", net)
    if m:
        return "A" + m.group(1)
    return {"MOTOR_EN": "EN", "PI_TXD2": "TXD2", "PI_RXD2": "RXD2", "PI_TXD4": "TXD4", "PI_RXD4": "RXD4",
            "VBAT_F": "+BAT", "SERVO_V": "+6V"}.get(net, net)


PASO = {"MountingHole": 0, "ESP32": 6, "TerminalBlock": 8, "Servo_Header": 6, "R_Axial": 2, "C_Disc": 4, "CP_Radial": 7,
        "D_DO": 3, "LED": 5}


def tarjeta(h, v, ox, oy, paso=None, fondo=None):
    """Dibuja la tarjeta `v` con su esquina superior izquierda en (ox, oy) de la hoja.
    Con `paso`: lo de pasos anteriores va atenuado, lo de ese paso a todo color y lo que falta no se dibuja."""
    est = [None, 0]

    def abre(st):
        cierra()
        est[0], est[1] = st, len(h.o)

    def cierra():
        st, i = est
        est[0] = None
        if paso is None or st is None or st == 0 or st == paso:
            return
        if st > paso:
            del h.o[i:]
        else:
            h.o[i:] = ['<g opacity="0.3">'] + h.o[i:] + ["</g>"]

    def paso_de(lib):
        return next((n for k, n in PASO.items() if (k in lib if k == "ESP32" else lib.startswith(k))), 0)

    b = pcbnew.LoadBoard(os.path.join(HW, "rover_%s" % v, "rover_%s.kicad_pcb" % v))
    bb = b.GetBoardEdgesBoundingBox()
    bw, bh = pcbnew.ToMM(bb.GetWidth()) - 0.1, pcbnew.ToMM(bb.GetHeight()) - 0.1
    X = lambda x: ox + S * x
    Y = lambda y: oy + S * y
    mm = lambda p: (pcbnew.ToMM(p.x) - O, pcbnew.ToMM(p.y) - O)
    h.t(ox, oy - 3.2, TITULO[v], 4.2, TXT, weight=700)
    h.rect(ox, oy, S * bw, S * bh, "#f3ead2", "#8d6e3f", 0.5, 2.5)
    if fondo:                      # p. ej. el cobre real visto a traves de la tarjeta
        fondo(h, b, X, Y)
    fps = sorted(b.GetFootprints(), key=lambda f: f.GetReference())
    cuenta = {}
    # ---- 1) ESP32: contorno del modulo debajo de todo
    for fp in fps:
        if "ESP32" not in str(fp.GetFPID().GetLibItemName()):
            continue
        abre(6)
        ps = [mm(p.GetPosition()) for p in fp.Pads()]
        xs, ys = [p[0] for p in ps], [p[1] for p in ps]
        horiz = (max(xs) - min(xs)) > (max(ys) - min(ys))      # filas a lo largo de x
        nombre, usb = ESP[v]
        if horiz:
            x0, x1, y0, y1 = min(xs) - 8.0, max(xs) + 8.0, min(ys) - 1.4, max(ys) + 1.4
        else:
            x0, x1, y0, y1 = min(xs) - 1.4, max(xs) + 1.4, min(ys) - 8.0, max(ys) + 8.0
        h.rect(X(x0), Y(y0), S * (x1 - x0), S * (y1 - y0), "#e3f2fd", "#5b9bd5", 0.45, 2.0, 'stroke-dasharray="2.2 1.4" fill-opacity="0.75"')
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if usb == "arriba":
            h.rect(X(cx - 3.8), Y(y0) - 1.0, S * 7.6, S * 5.0, "#90a4ae", "#455a64", 0.35, 0.8)
            h.t(X(cx), Y(y0 + 2.2) + 0.6, "USB", 2.6, "#ffffff", "middle", 700)
            h.t(X(cx), Y(cy) - 3, nombre, 5.2, "#1565c0", "middle", 700)
            h.t(X(cx), Y(cy) + 3.5, "va enchufada en los 2\nheaders hembra 1x15\n(no se suelda)\n\nUSB hacia ARRIBA", 2.7, "#1565c0", "middle", 500)
        else:
            h.rect(X(x0) - 1.0, Y(cy - 3.8), S * 5.0, S * 7.6, "#90a4ae", "#455a64", 0.35, 0.8)
            h.t(X(x0 + 2.0) + 0.6, Y(cy), "USB", 2.6, "#ffffff", "middle", 700, rot=-90)
            h.t(X(cx) + 4, Y(cy) - 3.5, nombre, 5.2, "#1565c0", "middle", 700)
            h.t(X(cx) + 4, Y(cy) + 2.5, "va enchufada en los 2 headers hembra 1x15\n(no se suelda) · USB hacia la IZQUIERDA", 2.7, "#1565c0", "middle", 500)
        # las 2 tiras de header
        filas = {}
        for p in ps:
            filas.setdefault(round(p[1] if horiz else p[0], 1), []).append(p)
        for k, pts in filas.items():
            fx, fy = [q[0] for q in pts], [q[1] for q in pts]
            h.rect(X(min(fx) - 1.27), Y(min(fy) - 1.27), S * (max(fx) - min(fx) + 2.54), S * (max(fy) - min(fy) + 2.54),
                   "#37474f", "#111", 0.3, 0.6)
            for q in pts:
                h.circ(X(q[0]), Y(q[1]), 0.75, "#cfd8dc")
        cuenta["Header hembra 1x15"] = 2
    cierra()
    # ---- 2) piezas
    for fp in fps:
        ref, val, lib = fp.GetReference(), fp.GetValue(), str(fp.GetFPID().GetLibItemName())
        abre(paso_de(lib))
        pads = {p.GetNumber(): (mm(p.GetPosition()), p.GetNetname()) for p in fp.Pads()}
        dx, dy = MUEVE[v].get(ref, (0, 0))
        if lib.startswith("MountingHole"):
            (x, y), _ = list(pads.values())[0]
            h.circ(X(x), Y(y), S * 1.6, "#ffffff", "#8d6e3f", 0.4)
            h.t(X(x), Y(y) + S * 1.6 + 2.4, "M3", 2.0, MUTE, "middle")
            continue
        if "ESP32" in lib:
            continue
        if lib.startswith("TerminalBlock"):
            cb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
            x0, y0 = pcbnew.ToMM(cb.GetLeft()) - O + 0.4, pcbnew.ToMM(cb.GetTop()) - O + 0.4
            x1, y1 = pcbnew.ToMM(cb.GetRight()) - O - 0.4, pcbnew.ToMM(cb.GetBottom()) - O - 0.4
            h.rect(X(x0), Y(y0), S * (x1 - x0), S * (y1 - y0), "#66bb6a", "#2e7d32", 0.4, 1.0)
            pxs = [p[0][0] for p in pads.values()]
            pys = [p[0][1] for p in pads.values()]
            ccx, ccy = (x0 + x1) / 2 - sum(pxs) / len(pxs), (y0 + y1) / 2 - sum(pys) / len(pys)
            for n, ((x, y), net) in pads.items():
                h.circ(X(x), Y(y), S * 1.25, "#eceff1", "#37474f", 0.35)
                h.line(X(x) - 1.3, Y(y) + 1.3, X(x) + 1.3, Y(y) - 1.3, "#37474f", 0.45)
                lab = etiqueta(net)
                col = {"GND": "#000000", "+5V": "#ad1457", "+6V": "#e65100", "+BAT": "#c62828"}.get(lab, "#0d2b6b")
                if abs(ccx) > abs(ccy):          # la boca del cable mira a izquierda o derecha
                    sgn = 1 if ccx > 0 else -1
                    h.t(X(x) + sgn * 3.0, Y(y) + 0.95, lab, 2.5 if len(lab) < 4 else 2.3, col, "start" if sgn > 0 else "end", 700)
                else:
                    sgn = 1 if ccy > 0 else -1
                    h.t(X(x), Y(y) + (5.6 if sgn > 0 else -3.6), lab, 2.4 if len(lab) < 4 else 2.0, col, "middle", 700)
            if ref in ROTULOS[v]:
                txt, rx, ry, rot, anc = ROTULOS[v][ref]
                h.t(X(rx), Y(ry), txt, 2.5, "#1b5e20", anc, 700, rot=rot, halo=True)
            n = len(pads)
            k = "Borna de %d vías" % n
            cuenta[k] = cuenta.get(k, 0) + 1
            continue
        if lib.startswith("Servo_Header"):
            pts = [p[0] for p in pads.values()]
            x = pts[0][0]
            ys = [p[1] for p in pts]
            h.rect(X(x - 1.27), Y(min(ys) - 1.27), S * 2.54, S * (max(ys) - min(ys) + 2.54), "#37474f", "#111", 0.3, 0.6)
            for q in pts:
                h.rect(X(q[0]) - 0.8, Y(q[1]) - 0.8, 1.6, 1.6, "#ffd54f", "#8d6e3f", 0.15)
            h.t(X(x), Y(min(ys) - 1.27) - 1.3, "S" + val.replace("SERVO", ""), 2.8, "#0d2b6b", "middle", 700)
            cuenta["Header macho 1x3"] = cuenta.get("Header macho 1x3", 0) + 1
            continue
        (p1, n1), (p2, n2) = pads["1"], pads["2"]
        cx, cy = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        ang = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0]))
        vert = abs(p1[0] - p2[0]) < 0.1
        ux, uy = (p2[0] - p1[0]) / math.hypot(p2[0] - p1[0], p2[1] - p1[1]), (p2[1] - p1[1]) / math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        # patas
        if not lib.startswith("CP_Radial"):
            h.line(X(p1[0]), Y(p1[1]), X(p2[0]), Y(p2[1]), "#9e9e9e", 0.5)
        for q in (p1, p2):
            h.circ(X(q[0]), Y(q[1]), 0.85, "#b0762c", "#6d4c1b", 0.15)
        if lib.startswith("R_Axial"):
            col = RES[val][0]
            rot_rect(h, X(cx), Y(cy), S * 6.3, S * 2.5, ang, col, "#5d4037", 0.3, 1.2)
            h.t(X(cx), Y(cy) + 1.0, val, 2.9, TXT, "middle", 700, rot=(-90 if vert else 0))
            if vert:
                abajo = ref in REF_ABAJO[v]
                yr = (max(p1[1], p2[1]) + 2.0) if abajo else (min(p1[1], p2[1]) - 1.0)
                h.t(X(cx), Y(yr) + (1.2 if abajo else 0), ref, 2.0, MUTE, "middle")
            else:
                h.t(X(cx) + dx * S, Y(cy) - S * 1.25 - 0.7 + dy * S, ref, 2.0, MUTE, "middle")
            cuenta["R " + val] = cuenta.get("R " + val, 0) + 1
        elif lib.startswith("C_Disc"):
            cod = {"1nF": "102", "100nF": "104"}[val]
            h.a('<ellipse cx="%.2f" cy="%.2f" rx="%.2f" ry="%.2f" fill="#ff9800" stroke="#a65c00" stroke-width="0.3" '
                'transform="rotate(%.2f %.2f %.2f)"/>' % (X(cx), Y(cy), S * 3.0, S * 1.3, ang, X(cx), Y(cy)))
            h.t(X(cx), Y(cy) + 0.9, cod, 2.5, "#3e2723", "middle", 700, rot=(-90 if vert else 0))
            if vert:
                h.t(X(cx), Y(min(p1[1], p2[1]) - 1.0), ref, 2.0, MUTE, "middle")
            else:
                h.t(X(cx) + S * 3.0 + 0.8, Y(cy) + 0.7, ref, 2.0, MUTE, "start")
            cuenta["C " + val] = cuenta.get("C " + val, 0) + 1
        elif lib.startswith("CP_Radial"):
            r = S * 5.0
            h.circ(X(cx), Y(cy), r, "#455a64", "#263238", 0.4)
            # franja del negativo, del lado del pad 2
            a2 = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
            x1_, y1_ = X(cx) + r * math.cos(a2 - 0.62), Y(cy) + r * math.sin(a2 - 0.62)
            x2_, y2_ = X(cx) + r * math.cos(a2 + 0.62), Y(cy) + r * math.sin(a2 + 0.62)
            h.a('<path d="M%.2f %.2f A%.2f %.2f 0 0 1 %.2f %.2f Z" fill="#cfd8dc"/>' % (x1_, y1_, r, r, x2_, y2_))
            for q in (p1, p2):
                h.circ(X(q[0]), Y(q[1]), 0.85, "#b0762c", "#6d4c1b", 0.15)
            h.t(X(p1[0]) - ux * 3.6, Y(p1[1]) - uy * 3.6 + 1.5, "+", 4.6, "#ffeb3b", "middle", 700)
            h.t(X(p2[0]) + ux * 2.9, Y(p2[1]) + uy * 2.9 + 1.0, "–", 3.4, "#263238", "middle", 700)
            h.t(X(cx), Y(cy) - 4.2, ref, 2.4, "#ffffff", "middle", 700)
            h.t(X(cx), Y(cy) + 6.2, "1000 µF", 2.4, "#ffffff", "middle", 700)
            cuenta["Electrolítico 1000 µF"] = cuenta.get("Electrolítico 1000 µF", 0) + 1
        elif lib.startswith("D_DO-41"):
            rot_rect(h, X(cx), Y(cy), S * 5.2, S * 2.7, ang, "#212121", "#000", 0.3, 0.8)
            bx, by = cx - ux * 1.9, cy - uy * 1.9            # banda del lado del pad 1 (catodo)
            rot_rect(h, X(bx), Y(by), S * 0.9, S * 2.7, ang, "#e0e0e0", "#9e9e9e", 0.2, 0)
            if vert:
                h.t(X(cx) + S * 1.35 + 2.4, Y(cy), "%s 1N5819" % ref, 2.2, TXT, "middle", 700, rot=-90)
                h.t(X(bx) - S * 1.35 - 1.0, Y(by) + 0.8, "banda", 2.5, ROJO, "end", 700)
            else:
                h.t(X(cx), Y(cy) - S * 1.35 - 0.8, "%s 1N5819" % ref, 2.2, TXT, "middle", 700)
                h.t(X(bx), Y(by) + S * 1.35 + 2.3, "banda", 2.5, ROJO, "middle", 700)
            cuenta["Diodo 1N5819"] = cuenta.get("Diodo 1N5819", 0) + 1
        elif lib.startswith("LED"):
            color = next(c for k, c in LED.items() if k in val)
            nombre = next(k for k in LED if k in val)
            r = S * 2.5
            # lado plano del lado del catodo (pad 1)
            a1 = math.atan2(p1[1] - p2[1], p1[0] - p2[0])
            xa, ya = X(cx) + r * math.cos(a1 - 0.75), Y(cy) + r * math.sin(a1 - 0.75)
            xb, yb = X(cx) + r * math.cos(a1 + 0.75), Y(cy) + r * math.sin(a1 + 0.75)
            h.a('<path d="M%.2f %.2f A%.2f %.2f 0 1 1 %.2f %.2f Z" fill="%s" stroke="#263238" stroke-width="0.35"/>' % (xb, yb, r, r, xa, ya, color))
            for q in (p1, p2):
                h.circ(X(q[0]), Y(q[1]), 0.75, "#ffffff", "#263238", 0.15)
            h.t(X(p1[0]) - ux * 3.4 * S / 1.75, Y(p1[1]) - uy * 3.4 * S / 1.75 + 1.0, "K", 2.8, ROJO, "middle", 700, halo=True)
            if ref in LED_IZQ[v]:
                h.t(X(cx) - S * 2.5 - 1.2, Y(cy) + 0.9, "%s LED %s" % (ref, nombre), 2.2, TXT, "end", 700, halo=True)
            else:
                h.t(X(cx) + S * 2.5 + 1.2, Y(cy) + 0.9, "%s LED %s" % (ref, nombre), 2.2, TXT, "start", 700, halo=True)
            cuenta["LED " + nombre] = 1
    cierra()
    # ---- 3) puentes de alambre
    cab = os.path.join(HW, "cnc_%s" % v, "cables.csv")
    ncab = 0
    if os.path.exists(cab):
        for row in list(csv.reader(open(cab), delimiter=";"))[1:]:
            if len(row) < 8:
                continue
            abre(1)
            nom, net = row[0], row[1]
            x1, y1, x2, y2 = map(float, row[2:6])
            h.line(X(x1), Y(y1), X(x2), Y(y2), ROJO, 1.1)
            for q in ((x1, y1), (x2, y2)):
                h.circ(X(q[0]), Y(q[1]), 1.5, "#ffffff", ROJO, 0.6)
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            lab = "%s · %s · %s mm" % (nom, net, row[7])
            if abs(x1 - x2) < 0.5:
                h.t(X(mx) + 2.6, Y(my), lab, 2.3, ROJO, "middle", 700, rot=-90, halo=True)
            else:
                h.t(X(mx), Y(my) - 1.8, lab, 2.3, ROJO, "middle", 700, halo=True)
            ncab += 1
    cierra()
    return bw, bh, cuenta, ncab


def main():
    h = Hoja()
    h.t(10, 11.5, "Guía para soldar · Rover, 2 tarjetas de una cara (rev. 2.2)", 7.0, TXT, weight=700)
    h.t(10, 17.5, "Vista por el lado de las PIEZAS (el cobre queda abajo). Cada pieza se mete por este lado y se suelda por el otro. "
                  "El valor de cada pieza está escrito en su lugar. Imprimir en A3 o ver en pantalla.", 3.1, MUTE)
    oy = 31.0
    bw1, bh1, c1, n1 = tarjeta(h, "traccion", 10.0, oy)
    x2 = 10.0 + S * bw1 + 12.0
    bw2, bh2, c2, n2 = tarjeta(h, "servos", x2, oy)
    # filas de los headers de servo
    for txt, yy in (("SIG", 92.17), ("V+", 94.71), ("GND", 97.25)):
        h.t(x2 + S * 17.6, oy + S * yy + 0.7, txt, 2.2, "#0d2b6b", "end", 700)
    # ---- columna derecha: orden para soldar
    xc = x2 + S * bw2 + 9.0
    wc = W - 8.0 - xc
    h.rect(xc, 24.0, wc, 199.0, "#f7f9fb", "#c9d3dc", 0.3, 2.0)
    h.t(xc + 4, 31.5, "Orden para soldar", 4.4, TXT, weight=700)
    pasos = [
        ("1", "Puentes de alambre (rojo)", "Solo tracción: W1 a W4, cable aislado 22 AWG\npor este lado; cada punta entra en su barreno\ny se suelda por abajo."),
        ("2", "Resistencias", "Todas acostadas. No tienen polaridad.\nBusca su valor por el color del dibujo."),
        ("3", "Diodos 1N5819", "La BANDA plateada va donde dice “banda”."),
        ("4", "Cerámicos 102 y 104", "Sin polaridad. Patas abiertas a 5 mm."),
        ("5", "LEDs", "La pata CORTA (lado plano) va en “K”."),
        ("6", "Headers", "Hembra 1x15 ×2 por tarjeta: suéldalos con\nla ESP32 puesta para que queden derechos.\nMacho 1x3 ×8 en servos."),
        ("7", "Electrolíticos 1000 µF", "Pata LARGA en “+”. La franja clara del\ncuerpo es el negativo."),
        ("8", "Bornas", "Con la boca del cable hacia la orilla.\nEl nombre de cada tornillo está en el dibujo.\nJ41–J43 = dos bornas de 3 unidas; J7 y J8 =\nuna de 3 + una de 2: únelas antes de soldar."),
        ("9", "Refuerzo (servos)", "Por el lado del cobre: alambre desnudo\n18 AWG sobre la fila V+ hasta el tornillo\n+6V de J6, y otro sobre la fila GND hasta\nel tornillo GND de J6."),
    ]
    y = 39.0
    for num, tit, txt in pasos:
        h.circ(xc + 7, y + 0.4, 3.0, "#1565c0")
        h.t(xc + 7, y + 1.5, num, 3.2, "#ffffff", "middle", 700)
        h.t(xc + 12.5, y + 1.0, tit, 3.0, TXT, weight=700)
        h.t(xc + 12.5, y + 5.0, txt, 2.35, MUTE)
        y += 8.2 + 3.1 * (txt.count("\n") + 1)
    h.line(xc + 4, y - 2.0, xc + wc - 4, y - 2.0, "#c9d3dc", 0.3)
    h.t(xc + 4, y + 3.0, "Antes de conectar (multímetro, SIN las ESP32)", 3.0, TXT, weight=700)
    h.t(xc + 4, y + 7.2, "· +5V contra GND y +6V contra GND: no debe pitar\n  seguido (un pitido corto es el capacitor cargándose).\n· Todos los tornillos GND de una tarjeta\n  deben dar continuidad entre sí.\n"
                         "· Tracción: EN contra GND en J41, J42 y J43\n  debe medir unos 10 kΩ.", 2.35, MUTE)
    # ---- franja inferior: como reconocer cada pieza
    yb = oy + S * max(bh1, bh2) + 9.0
    hb = H - 6.0 - yb
    h.rect(10, yb, W - 18.0, hb, "#f7f9fb", "#c9d3dc", 0.3, 2.0)
    h.t(14, yb + 6.5, "Cómo reconocer cada pieza", 4.2, TXT, weight=700)
    # resistencias
    x = 14.0
    h.t(x, yb + 12.5, "Resistencias: color del dibujo → bandas reales (4 bandas) · cuántas", 2.7, TXT, weight=700)
    orden = ["330", "470", "1k", "2.2k", "10k", "20k", "27k", "100k"]
    for i, val in enumerate(orden):
        col, bandas = RES[val]
        xx = x + (i % 4) * 47.0
        yy = yb + 17.0 + (i // 4) * 11.0
        h.line(xx, yy + 2.2, xx + 17, yy + 2.2, "#9e9e9e", 0.5)
        h.rect(xx + 2.5, yy, 12.0, 4.4, col, "#5d4037", 0.3, 1.2)
        for k, bn in enumerate(bandas + ("dorado",)):
            h.rect(xx + 4.3 + k * 2.1 + (1.2 if k == 3 else 0), yy, 1.1, 4.4, BANDA[bn])
        t1, t2 = c1.get("R " + val, 0), c2.get("R " + val, 0)
        h.t(xx + 19, yy + 2.0, val, 3.0, TXT, weight=700)
        h.t(xx + 19, yy + 5.6, "-".join(bandas).replace("cafe", "café"), 2.0, MUTE)
        h.t(xx + 31, yy + 2.0, "×%d" % (t1 + t2), 2.8, "#1565c0", weight=700)
    h.t(x, yb + hb - 3.0, "Si tus resistencias son de 5 bandas (1 %), no uses los colores: mídelas con el multímetro.", 2.2, MUTE)
    # otras piezas
    x = 208.0
    h.t(x, yb + 12.5, "Piezas con polaridad", 2.7, TXT, weight=700)
    # electrolitico
    h.circ(x + 6, yb + 23, 5.5, "#455a64", "#263238", 0.4)
    h.a('<path d="M%.2f %.2f A5.5 5.5 0 0 1 %.2f %.2f Z" fill="#cfd8dc"/>' % (x + 6 + 5.5 * math.cos(-0.62), yb + 23 + 5.5 * math.sin(-0.62),
                                                                              x + 6 + 5.5 * math.cos(0.62), yb + 23 + 5.5 * math.sin(0.62)))
    h.t(x + 3.2, yb + 24.6, "+", 4.6, "#ffeb3b", "middle", 700)
    h.t(x + 14, yb + 20.5, "Electrolítico 1000 µF ×%d" % (c1.get("Electrolítico 1000 µF", 0) + c2.get("Electrolítico 1000 µF", 0)), 2.5, TXT, weight=700)
    h.t(x + 14, yb + 24.2, "pata larga = “+”\nfranja clara = negativo", 2.2, MUTE)
    # LED
    xl = x + 58
    h.a('<path d="M%.2f %.2f A4.2 4.2 0 1 1 %.2f %.2f Z" fill="#43a047" stroke="#263238" stroke-width="0.35"/>'
        % (xl + 6 + 4.2 * math.cos(math.pi + 0.75), yb + 23 + 4.2 * math.sin(math.pi + 0.75), xl + 6 + 4.2 * math.cos(math.pi - 0.75), yb + 23 + 4.2 * math.sin(math.pi - 0.75)))
    h.t(xl - 0.6, yb + 24.0, "K", 2.8, ROJO, "middle", 700)
    h.t(xl + 14, yb + 20.5, "LED 5 mm ×3 (verde, rojo, azul)", 2.5, TXT, weight=700)
    h.t(xl + 14, yb + 24.2, "pata corta y lado plano = K\n(cátodo, va a GND)", 2.2, MUTE)
    # diodo
    xd = x + 122
    h.line(xd, yb + 23, xd + 16, yb + 23, "#9e9e9e", 0.5)
    h.rect(xd + 3.5, yb + 20.6, 9.0, 4.8, "#212121", "#000", 0.3, 0.8)
    h.rect(xd + 4.6, yb + 20.6, 1.6, 4.8, "#e0e0e0")
    h.t(xd + 19, yb + 20.5, "Diodo 1N5819 ×2", 2.5, TXT, weight=700)
    h.t(xd + 19, yb + 24.2, "la banda plateada va\ndonde dice “banda”", 2.2, MUTE)
    # sin polaridad y otros
    h.t(x, yb + 34.5, "Sin polaridad", 2.7, TXT, weight=700)
    h.a('<ellipse cx="%.2f" cy="%.2f" rx="5.2" ry="2.3" fill="#ff9800" stroke="#a65c00" stroke-width="0.3"/>' % (x + 6, yb + 40.5))
    h.t(x + 6, yb + 41.4, "102", 2.5, "#3e2723", "middle", 700)
    h.t(x + 14, yb + 39.6, "Cerámico 1 nF (dice 102) ×%d" % c1.get("C 1nF", 0), 2.4, TXT, weight=700)
    h.t(x + 14, yb + 43.0, "Cerámico 100 nF (dice 104) ×%d, en servos" % c2.get("C 100nF", 0), 2.4, TXT, weight=700)
    xl = x + 84
    h.line(xl, yb + 40.5, xl + 14, yb + 40.5, ROJO, 1.1)
    h.circ(xl, yb + 40.5, 1.5, "#ffffff", ROJO, 0.6)
    h.circ(xl + 14, yb + 40.5, 1.5, "#ffffff", ROJO, 0.6)
    h.t(xl + 19, yb + 39.6, "Puente de alambre ×%d (solo tracción)" % n1, 2.4, TXT, weight=700)
    h.t(xl + 19, yb + 43.0, "largo indicado ya con holgura; servos no lleva", 2.2, MUTE)
    # leyenda de filas de servo
    svg = os.path.join(HW, "guia_soldadura.svg")
    open(svg, "w").write(h.svg())
    png = svg[:-4] + ".png"
    subprocess.run(["rsvg-convert", "-d", "200", "-p", "200", "-b", "white", "-o", png, svg], check=True)
    subprocess.run(["rsvg-convert", "-f", "pdf", "-o", svg[:-4] + ".pdf", svg], check=True)
    print("OK ->", png)
    print("traccion:", c1, "cables", n1)
    print("servos:", c2, "cables", n2)


if __name__ == "__main__":
    main()
