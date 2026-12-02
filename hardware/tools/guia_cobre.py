# -*- coding: utf-8 -*-
"""
Guia de soldadura con el COBRE REAL: por cada tarjeta, el lado de las piezas con las pistas vistas a
traves de la placa y el lado del cobre volteado (como se ve al soldar), con cada pad rotulado.

Uso:  cd hardware/tools && python3 guia_cobre.py
Sale: hardware/guia_cobre_traccion.png y hardware/guia_cobre_servos.png (y un PDF con las dos)
"""
import csv, math, os, subprocess
import pcbnew
import guia_soldadura as G
from guia_soldadura import Hoja, TXT, MUTE, ROJO, etiqueta

O, S = G.O, G.S
mm = pcbnew.ToMM


def cobre(h, b, X, Y, plano="#e7b27a", pista="#b8641f", op=1.0):
    """Plano de GND y pistas de B.Cu."""
    d = []
    for z in b.Zones():
        if z.GetLayer() != pcbnew.B_Cu:
            continue
        ps = z.GetFilledPolysList(pcbnew.B_Cu)
        for i in range(ps.OutlineCount()):
            for o in [ps.Outline(i)] + [ps.Hole(i, k) for k in range(ps.HoleCount(i))]:
                d.append("M" + " L".join("%.2f %.2f" % (X(mm(o.CPoint(k).x) - O), Y(mm(o.CPoint(k).y) - O)) for k in range(o.PointCount())) + "Z")
    h.a('<g opacity="%.2f"><path d="%s" fill="%s" fill-rule="evenodd"/>' % (op, " ".join(d), plano))
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA" or t.GetLayer() != pcbnew.B_Cu:
            continue
        h.line(X(mm(t.GetStart().x) - O), Y(mm(t.GetStart().y) - O), X(mm(t.GetEnd().x) - O), Y(mm(t.GetEnd().y) - O), pista, S * mm(t.GetWidth()))
    h.a("</g>")


def lado_cobre(h, v, ox, oy):
    """La tarjeta volteada: lo que se ve al soldar. Los rotulos dicen que pata es cada pad."""
    b = pcbnew.LoadBoard(os.path.join(G.HW, "rover_%s" % v, "rover_%s.kicad_pcb" % v))
    bb = b.GetBoardEdgesBoundingBox()
    bw, bh = mm(bb.GetWidth()) - 0.1, mm(bb.GetHeight()) - 0.1
    X = lambda x: ox + S * (bw - x)          # espejo izquierda-derecha
    Y = lambda y: oy + S * y
    pm = lambda p: (mm(p.x) - O, mm(p.y) - O)
    h.rect(ox, oy, S * bw, S * bh, "#35523a", "#1f3323", 0.5, 2.5)
    cobre(h, b, X, Y, "#d9955a", "#f0b27a")
    def rot(x, y, txt, tam=2.1, col="#ffffff", anc="middle", w=700):
        h.a('<text x="%.2f" y="%.2f" font-family="%s" font-size="%.2f" fill="%s" text-anchor="%s" font-weight="%d" stroke="#16261a" '
            'stroke-width="%.2f" paint-order="stroke" stroke-linejoin="round">%s</text>' % (x, y, G.FONT, tam, col, anc, w, tam * 0.32, G.escape(txt)))
    for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
        ref, val, lib = fp.GetReference(), fp.GetValue(), str(fp.GetFPID().GetLibItemName())
        pads = {p.GetNumber(): (pm(p.GetPosition()), p.GetNetname(), p) for p in fp.Pads()}
        for n, ((x, y), net, p) in pads.items():
            if lib.startswith("MountingHole"):
                h.circ(X(x), Y(y), S * 1.6, "#ffffff", "#1f3323", 0.4)
                continue
            w_, h_ = S * mm(p.GetSize().x) / 2, S * mm(p.GetSize().y) / 2
            if int(p.GetOrientation().AsDegrees()) % 180 == 90:
                w_, h_ = h_, w_
            col = "#ffd54f" if net else "#cfd8dc"
            h.rect(X(x) - w_, Y(y) - h_, 2 * w_, 2 * h_, col, "#5d4037", 0.25, min(w_, h_))
            h.circ(X(x), Y(y), S * mm(p.GetDrillSize().x) / 2, "#16261a")
        if lib.startswith("MountingHole"):
            continue
        xs = [X(q[0][0]) for q in pads.values()]
        ys = [Y(q[0][1]) for q in pads.values()]
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        if "ESP32" in lib:
            nombre = G.ESP[v][0]
            rot(cx, cy, nombre, 4.6, "#bbdefb")
            rot(cx, cy + 5, "USB hacia " + ("arriba" if G.ESP[v][1] == "arriba" else "la DERECHA (volteada)"), 2.4, "#bbdefb")
            for n in ("1", "15", "16", "30"):
                (x, y), _, _ = pads[n]
                horiz = (max(xs) - min(xs)) > (max(ys) - min(ys))
                if horiz:
                    rot(X(x) + (3.2 if X(x) > cx else -3.2), Y(y) + 0.8, n, 2.3, "#bbdefb")
                else:
                    rot(X(x), Y(y) + (-2.6 if Y(y) < cy else 4.2), n, 2.3, "#bbdefb")
            continue
        if lib.startswith("TerminalBlock"):
            vert = (max(ys) - min(ys)) > (max(xs) - min(xs))
            cb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
            ccx = X((mm(cb.GetLeft()) + mm(cb.GetRight())) / 2 - O) - cx      # hacia donde mira la boca
            ccy = Y((mm(cb.GetTop()) + mm(cb.GetBottom())) / 2 - O) - cy
            for n, ((x, y), net, p) in pads.items():
                lab = etiqueta(net)
                col = {"GND": "#ffffff", "+5V": "#ff80ab", "+6V": "#ffab40", "+BAT": "#ff8a80"}.get(lab, "#b3e5fc")
                if vert:
                    sg = 1 if ccx > 0 else -1
                    rot(X(x) + sg * 3.0, Y(y) + 0.9, lab, 2.4 if len(lab) < 4 else 2.1, col, "start" if sg > 0 else "end")
                else:
                    sg = 1 if ccy > 0 else -1
                    rot(X(x), Y(y) + (5.4 if sg > 0 else -3.4), lab, 2.3 if len(lab) < 4 else 2.0, col)
            if vert:
                rot(cx - (1 if ccx > 0 else -1) * 4.6, min(ys) - 3.2, ref, 2.4, "#c8e6c9")
            else:
                rot(min(xs) - 5.0, cy - (1 if ccy > 0 else -1) * 3.6, ref, 2.4, "#c8e6c9")
            continue
        if lib.startswith("Servo_Header"):
            rot(cx, min(ys) - 2.6, "S" + val.replace("SERVO", ""), 2.6, "#b3e5fc")
            continue
        (p1, n1, _), (p2, n2, _) = pads["1"], pads["2"]
        x1, y1, x2, y2 = X(p1[0]), Y(p1[1]), X(p2[0]), Y(p2[1])
        L = math.hypot(x2 - x1, y2 - y1)
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        vert = abs(x1 - x2) < 0.1
        txt = ref if not lib.startswith("R_Axial") else "%s %s" % (ref, val)
        if lib.startswith("C_Disc"):
            txt = "%s %s" % (ref, {"1nF": "102", "100nF": "104"}[val])
        if vert:
            h.a('<g transform="rotate(-90 %.2f %.2f)">' % (cx, cy))
            rot(cx, cy + 0.8, txt, 2.0)
            h.a("</g>")
        else:
            rot(cx, cy + 0.8, txt, 2.0)
        marca = {"CP_Radial": ("+", 4.4, "#ffeb3b"), "LED": ("K", 2.8, "#ff8a80"), "D_DO": ("banda", 2.3, "#ff8a80")}
        for k, (m, tam, col) in marca.items():
            if lib.startswith(k):
                d = 3.4 if m != "banda" else 4.6
                rot(x1 - ux * d, y1 - uy * d + tam * 0.35, m, tam, col)
    cab = os.path.join(G.HW, "cnc_%s" % v, "cables.csv")
    if os.path.exists(cab):
        for row in list(csv.reader(open(cab), delimiter=";"))[1:]:
            if len(row) < 8:
                continue
            x1, y1, x2, y2 = map(float, row[2:6])
            h.line(X(x1), Y(y1), X(x2), Y(y2), "#ff5252", 0.7, 'stroke-dasharray="1.6 1.0"')
            for q in ((x1, y1), (x2, y2)):
                h.circ(X(q[0]), Y(q[1]), 2.0, "none", "#ff5252", 0.6)
            rot((X(x1) + X(x2)) / 2 + (2.8 if abs(x1 - x2) < 0.5 else 0), (Y(y1) + Y(y2)) / 2 - (0 if abs(x1 - x2) < 0.5 else 1.6), row[0], 2.4, "#ff8a80")
    if v == "servos":
        j = b.FindFootprintByReference("J38")
        for p in j.Pads():
            x, y = pm(p.GetPosition())
            rot(X(x) + 3.0, Y(y) + 0.8, {"3": "SIG", "2": "V+", "1": "GND"}[p.GetNumber()], 2.0, "#b3e5fc", "start")
    return bw, bh


def main():
    svgs = []
    for v in ("traccion", "servos"):
        h = Hoja()
        h.t(10, 11.5, "Guía de soldadura con el cobre real · tarjeta de %s (rev. 2.2)" % ("TRACCIÓN" if v == "traccion" else "SERVOS"), 6.6, TXT, weight=700)
        h.t(10, 17.5, "Izquierda: lado de las piezas, con las pistas vistas a través de la placa. Derecha: la misma tarjeta VOLTEADA de izquierda a derecha, "
                      "como la ves al soldar.", 3.0, MUTE)
        oy = 33.0
        bw, bh, c, n = G.tarjeta(h, v, 10.0, oy, fondo=lambda h_, b_, X, Y: cobre(h_, b_, X, Y, "#ecc9a0", "#c98a4b", 0.75))
        if v == "servos":
            for txt, yy in (("SIG", 92.17), ("V+", 94.71), ("GND", 97.25)):
                h.t(10.0 + S * 17.6, oy + S * yy + 0.7, txt, 2.2, "#0d2b6b", "end", 700)
        x2 = 10.0 + S * bw + 14.0
        h.t(x2, oy - 3.2, "LADO DEL COBRE (volteada) · así se ve al soldar", 4.2, TXT, weight=700)
        lado_cobre(h, v, x2, oy)
        yb = oy + S * bh + 8.0
        h.rect(10, yb, x2 + S * bw - 10, 33, "#f7f9fb", "#c9d3dc", 0.3, 2.0)
        h.t(14, yb + 6.5, "Cómo comprobar que vas en el sentido correcto", 3.8, TXT, weight=700)
        h.t(14, yb + 12.0,
            "· Al voltear la tarjeta, lo que estaba a la IZQUIERDA queda a la DERECHA; arriba y abajo no cambian. Compara la forma de las pistas con el dibujo de la derecha.\n"
            "· Cada pad lleva el nombre de su pieza. Con polaridad: “+” es la pata larga del electrolítico, “K” la pata corta del LED y “banda” el lado de la banda del diodo.\n"
            "· Amarillo = pad conectado; gris = pin de la ESP32 sin conexión (se suelda igual). En las bornas, el nombre de cada tornillo está junto a su pad.\n"
            + ("· Línea roja punteada = puente de alambre W1 a W4: va por el otro lado; aquí solo se sueldan sus dos puntas (círculos rojos)." if v == "traccion"
               else "· Esta tarjeta no lleva puentes. Los headers de servo: SIG hacia la ESP32, V+ en medio y GND hacia la orilla."), 2.7, MUTE)
        svg = os.path.join(G.HW, "guia_cobre_%s.svg" % v)
        open(svg, "w").write(h.svg())
        png = svg[:-4] + ".png"
        subprocess.run(["rsvg-convert", "-d", "200", "-p", "200", "-b", "white", "-o", png, svg], check=True)
        subprocess.run(["convert", png, "-trim", "-bordercolor", "white", "-border", "40", png], check=True)
        svgs.append(svg)
        print("OK ->", png)
    subprocess.run(["rsvg-convert", "-f", "pdf", "-o", os.path.join(G.HW, "guia_cobre.pdf")] + svgs, check=True)
    for s in svgs:
        os.remove(s)


if __name__ == "__main__":
    main()
