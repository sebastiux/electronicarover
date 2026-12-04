# -*- coding: utf-8 -*-
"""
Guia de CONEXIONES en una hoja (A3 apaisada): que cable va en cada tornillo de las 2 tarjetas.

Las tarjetas se dibujan desde los .kicad_pcb (mismo dibujo de guia_soldadura.py, con las bornas
resaltadas) y el orden de los tornillos se coteja con rover_design.py antes de dibujar.

Uso:  cd hardware/tools && python3 guia_conexiones.py
Sale: hardware/guia_conexiones.png (y .pdf, .svg)
"""
import json, os, subprocess, sys
import guia_soldadura as G

HERE, HW = G.HERE, G.HW
G.S = 1.4
# sin Raspberry: los J9 se unen entre si
for _v, _txt in (("traccion", "J9 · a servos"), ("servos", "J9 · a tracción")):
    G.ROTULOS[_v]["J9"] = (_txt,) + tuple(G.ROTULOS[_v]["J9"][1:])
W, H = G.W, G.H
TXT, MUTE = G.TXT, G.MUTE
COL = {"GND": "#212121", "+5V": "#d32f2f", "+6V": "#e65100", "+BAT": "#b71c1c", "EN": "#6a1b9a",
       "TX": "#1565c0", "RX": "#2e7d32", "IN": "#00695c", "A": "#f9a825", "SIG": "#ef6c00"}


def diseno(v):
    code = ("import json, rover_design as D\n"
            "print('@@' + json.dumps(dict(j={c['ref']: [c['pins'][k] for k in sorted(c['pins'])] for c in D.build() "
            "if c['ref'][0] == 'J'}, ext=D.external_nodes(), motors=D.MOTORS, servos=D.SERVOS)))")
    r = subprocess.run([sys.executable, "-c", code], cwd=HERE, env=dict(os.environ, ROVER_VARIANT=v),
                       capture_output=True, text=True)
    return json.loads([l for l in r.stdout.splitlines() if l.startswith("@@")][0][2:])


def color(et):
    for k in ("GND", "+5V", "+6V", "+BAT", "EN"):
        if et == k:
            return COL[k]
    return COL["TX"] if et.startswith("TXD") else COL["RX"] if et.startswith("RXD") else COL["IN"] if et.startswith("IN") \
        else COL["A"] if et[0] == "A" else COL["SIG"]


def tabla(h, x, y, w, titulo, sub, filas, c1=17.0):
    """filas: (tornillo, va a, nota). Regresa la y donde termina."""
    h.rect(x, y, w, 7.6, "#1f3a5f", "none", 0, 1.5)
    h.t(x + 3, y + 5.2, titulo, 3.2, "#ffffff", weight=700)
    if sub:
        h.t(x + w - 3, y + 5.1, sub, 2.3, "#cfe0f5", "end")
    y += 7.6
    for i, (et, va, nota) in enumerate(filas):
        n = max(va.count("\n"), nota.count("\n")) + 1
        hh = 3.2 + 3.1 * n + (3.0 if nota and va else 0) - (0 if nota and va else 0)
        hh = 2.6 + 3.2 * (va.count("\n") + 1) + (3.0 * (nota.count("\n") + 1) if nota else 0)
        h.rect(x, y, w, hh, "#f7f9fb" if i % 2 else "#ffffff", "#c9d3dc", 0.2)
        h.rect(x + 1.5, y + 1.3, c1 - 3.0, 4.4, color(et), "none", 0, 1.0)
        h.t(x + c1 / 2, y + 4.5, et, 2.5, "#ffffff", "middle", 700)
        h.t(x + c1 + 1.5, y + 4.4, va, 2.6, TXT, weight=600)
        if nota:
            h.t(x + c1 + 1.5, y + 4.4 + 3.2 * (va.count("\n") + 1), nota, 2.2, MUTE)
        y += hh
    return y + 4.0


def main():
    t, s = diseno("traccion"), diseno("servos")
    E = G.etiqueta
    # ---- el orden de tornillos que se escribe abajo debe ser el del diseno
    for k in (41, 42, 43):
        assert [E(n) for n in t["j"]["J%d" % k]] == ["EN", "IN4", "IN3", "IN2", "IN1", "GND"]
    assert [E(n) for n in t["j"]["J7"]] == ["A1", "A2", "A3", "+5V", "GND"]
    assert [E(n) for n in t["j"]["J8"]] == ["GND", "+5V", "A6", "A5", "A4"]
    assert [E(n) for n in t["j"]["J5"]] == ["+5V", "GND"] == [E(n) for n in s["j"]["J5"]]
    assert [E(n) for n in t["j"]["J9"]] == ["GND", "RXD2", "TXD2"]
    assert [E(n) for n in s["j"]["J9"]] == ["GND", "TXD4", "RXD4"]
    assert [E(n) for n in s["j"]["J2"]] == ["GND", "+BAT"] and [E(n) for n in s["j"]["J6"]] == ["GND", "+6V"]
    # Sin Raspberry: los J9 se unen entre si. Los nombres son del lado de la Pi (TXD = entrada de la ESP32),
    # asi que TXD de una tarjeta va con RXD de la otra.
    M, SV = t["motors"], s["servos"]

    h = G.Hoja()
    h.t(10, 11.5, "Guía de conexiones · sin Raspberry: la ESP32 de tracción manda (rev. 2.2)", 7.0, TXT, weight=700)
    h.t(10, 17.5, "Vista por el lado de las PIEZAS. Busca cada tornillo por su NOMBRE en el dibujo (las tablas van por nombre, no por posición). "
                  "Conecta TODO sin energía y revisa dos veces la polaridad antes de encender.", 3.1, MUTE)
    oy = 26.0
    # ================= TRACCION
    x1 = 10.0
    bw1, bh1, _c, _n = G.tarjeta(h, "traccion", x1, oy, paso=8)
    xa = x1 + G.S * bw1 + 5.0
    wa = 62.0
    y = oy
    y = tabla(h, xa, y, wa, "J5 · 5 V", "step-down de 5 V", [
        ("+5V", "salida + del step-down", "ajustado a 5.0 V antes de conectar"),
        ("GND", "salida − del step-down", "")])
    y = tabla(h, xa, y, wa, "J9 · a la tarjeta de servos", "cruzado", [
        ("TXD2", "J9 de servos: RXD4", ""),
        ("RXD2", "J9 de servos: TXD4", ""),
        ("GND", "J9 de servos: GND", "3 cables delgados; no lleva 5 V ni 3.3 V")])
    y = tabla(h, xa, y, wa, "J7 · encoders M1 M2 M3", "", [
        ("A1", "amarillo del motor M1", M["1"]),
        ("A2", "amarillo del motor M2", M["2"]),
        ("A3", "amarillo del motor M3", M["3"]),
        ("+5V", "azul de M1, M2 y M3", "los 3 juntos en el tornillo"),
        ("GND", "verde de M1, M2 y M3", "los 3 juntos en el tornillo")])
    y = tabla(h, xa, y, wa, "J8 · encoders M6 M5 M4", "", [
        ("GND", "verde de M4, M5 y M6", ""),
        ("+5V", "azul de M4, M5 y M6", ""),
        ("A6", "amarillo del motor M6", M["6"]),
        ("A5", "amarillo del motor M5", M["5"]),
        ("A4", "amarillo del motor M4", M["4"])])
    # debajo de la tarjeta: L298N y cable Pololu
    yb = oy + G.S * bh1 + 7.0
    wl = 104.0
    tabla(h, x1, yb, wl, "J41 · J42 · J43", "un L298N cada una · J41: M1 M2 · J42: M3 M4 · J43: M5 M6", [
        ("EN", "ENA y ENB del L298N (cable en Y)", "quita los 2 jumpers de ENA y ENB del módulo"),
        ("IN4", "IN4", ""), ("IN3", "IN3", ""), ("IN2", "IN2", ""), ("IN1", "IN1", ""),
        ("GND", "GND del L298N (borna azul de potencia)", "sin este cable las señales no tienen referencia")])
    xp = x1 + wl + 5.0
    wp = xa + wa - xp
    h.rect(xp, yb, wp, 82.0, "#f7f9fb", "#c9d3dc", 0.3, 2.0)
    h.t(xp + 4, yb + 6.5, "En cada L298N (potencia)", 3.4, TXT, weight=700)
    h.t(xp + 4, yb + 11.5, "· +12V ← batería + (con fusible)\n· GND ← batería −  (y el GND de la tarjeta)\n· OUT1 / OUT2 → rojo / negro del motor IMPAR\n"
                           "· OUT3 / OUT4 → rojo / negro del motor PAR\n· jumper del regulador de 5 V: PUESTO\n· la borna “+5V” del módulo: sin conectar", 2.5, MUTE)
    h.t(xp + 4, yb + 35.5, "Cable del motor Pololu 37D (6 hilos)", 3.4, TXT, weight=700)
    hilos = [("#d32f2f", "rojo", "motor → OUT del L298N"), ("#212121", "negro", "motor → OUT del L298N"),
             ("#2e7d32", "verde", "GND del encoder → J7 / J8"), ("#1565c0", "azul", "+5 V del encoder → J7 / J8"),
             ("#fdd835", "amarillo", "canal A → A1…A6"), ("#fafafa", "blanco", "canal B: NO se usa, aíslalo")]
    for i, (c, n, txt) in enumerate(hilos):
        yy = yb + 40.0 + i * 5.2
        h.rect(xp + 4, yy, 9.0, 3.4, c, "#607d8b", 0.25, 0.8)
        h.t(xp + 15, yy + 2.7, n, 2.5, TXT, weight=700)
        h.t(xp + 31, yy + 2.7, txt, 2.4, MUTE)
    h.t(xp + 4, yb + 75.5, "Izquierda: M1 M3 M5 · Derecha: M2 M4 M6\nSi una rueda gira al revés, cruza su rojo y negro.", 2.4, TXT, weight=600)

    # ================= SERVOS
    x2 = xa + wa + 8.0
    h.line(x2 - 4.0, 24.0, x2 - 4.0, H - 8.0, "#c9d3dc", 0.4)
    bw2, bh2, _c, _n = G.tarjeta(h, "servos", x2, oy, paso=8)
    for txt, yy in (("SIG", 92.17), ("V+", 94.71), ("GND", 97.25)):
        h.t(x2 + G.S * 17.6, oy + G.S * yy + 0.7, txt, 2.0, "#0d2b6b", "end", 700)
    xs = x2 + G.S * bw2 + 5.0
    ws = W - 8.0 - xs
    y = oy
    y = tabla(h, xs, y, ws, "J5 · 5 V", "step-down de 5 V", [
        ("+5V", "salida + del step-down de 5 V", "el mismo que alimenta J5 de tracción"),
        ("GND", "salida − del step-down de 5 V", "")])
    y = tabla(h, xs, y, ws, "J9 · a la tarjeta de tracción", "cruzado", [
        ("GND", "J9 de tracción: GND", ""),
        ("TXD4", "J9 de tracción: RXD2", ""),
        ("RXD4", "J9 de tracción: TXD2", "3 cables delgados; no lleva 5 V ni 3.3 V")])
    y = tabla(h, xs, y, ws, "J6 · potencia de servos", "step-down de 6 V", [
        ("GND", "salida − del step-down de servos", ""),
        ("+6V", "salida + del step-down de servos", "ajustado a 6.0 V (5 V si tus servos\nno aceptan 6 V); cable grueso")])
    y = tabla(h, xs, y, ws, "J2 · medición de batería", "solo mide", [
        ("GND", "batería −", ""),
        ("+BAT", "batería + (12 V)", "cable delgado; no alimenta nada")])
    yb2 = oy + G.S * bh2 + 7.0
    wv = xs - 5.0 - x2
    filas = [("S%s" % n, "J3%s · %s" % (n, SV[n][1].replace("Direccion", "Dirección").replace("muneca", "muñeca")), "") for n in sorted(SV)]
    yf = tabla(h, x2, yb2, wv, "J31 … J38 · servos", "el conector entra directo", filas, c1=13.0)
    h.rect(xs, yb2, ws, 44.0, "#f7f9fb", "#c9d3dc", 0.3, 2.0)
    h.t(xs + 4, yb2 + 6.5, "Conector del servo (3 hilos)", 3.2, TXT, weight=700)
    for i, (c, n, txt) in enumerate([("#ef6c00", "naranja / amarillo", "fila SIG (hacia la ESP32)"),
                                     ("#d32f2f", "rojo", "fila V+ (en medio)"),
                                     ("#5d4037", "café / negro", "fila GND (hacia la orilla)")]):
        yy = yb2 + 11.0 + i * 5.4
        h.rect(xs + 4, yy, 9.0, 3.4, c, "#607d8b", 0.25, 0.8)
        h.t(xs + 15, yy + 2.7, n, 2.5, TXT, weight=700)
        h.t(xs + 15, yy + 2.7 + 0.0, "", 2.2, MUTE)
        h.t(xs + 47, yy + 2.7, txt, 2.3, MUTE)
    h.t(xs + 4, yb2 + 31.5, "Si un servo no se mueve, revisa primero\nque su conector no esté al revés.", 2.4, TXT, weight=600)
    # ---- energia
    ye = max(yf, yb2 + 48.0)
    h.rect(x2, ye, W - 8.0 - x2, 38.0, "#fff8e1", "#f0c36d", 0.3, 2.0)
    h.t(x2 + 4, ye + 6.5, "Energía: de dónde sale cada voltaje", 3.4, TXT, weight=700)
    h.t(x2 + 4, ye + 11.8,
        "· Batería 12 V → fusible → los 3 L298N (+12V), los 2 step-down y J2 (+BAT).\n"
        "· Step-down de 5 V → J5 de las 2 tarjetas (alimenta las 2 ESP32 y los encoders).\n"
        "· Step-down de 6 V → J6 (servos).\n"
        "· Todos los negativos van unidos: batería −, los 2 step-down, los L298N y las 2 tarjetas (también por el GND de los J9).\n"
        "· Primer encendido SIN las ESP32: mide 5 V en J5 y 6 V en J6 con el multímetro; apaga, pon las ESP32 y enciende.\n"
        "· Control: WiFi “Rover” (clave rover12345) → http://192.168.4.1 en Chrome, con los datos móviles apagados.", 2.5, MUTE)

    svg = os.path.join(HW, "guia_conexiones.svg")
    open(svg, "w").write(h.svg())
    png = svg[:-4] + ".png"
    subprocess.run(["rsvg-convert", "-d", "200", "-p", "200", "-b", "white", "-o", png, svg], check=True)
    subprocess.run(["rsvg-convert", "-f", "pdf", "-o", svg[:-4] + ".pdf", svg], check=True)
    print("OK ->", png)


if __name__ == "__main__":
    main()
