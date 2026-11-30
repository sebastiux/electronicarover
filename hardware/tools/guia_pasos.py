# -*- coding: utf-8 -*-
"""
Guia de soldadura paso a paso: una imagen por paso con las 2 tarjetas. En cada imagen, lo que se
suelda en ese paso va a todo color, lo ya soldado atenuado y lo que falta no aparece.

Uso:  cd hardware/tools && python3 guia_pasos.py
Sale: hardware/guia_pasos/paso_1.png ... paso_9.png y guia_pasos.pdf
"""
import os, subprocess
import guia_soldadura as G
from guia_soldadura import Hoja, TXT, MUTE, ROJO, RES, BANDA

OUT = os.path.join(G.HW, "guia_pasos")
PASOS = [
    (1, "Puentes de alambre", "Solo en la tarjeta de tracción: W1 a W4.",
     ["Cable aislado 22 AWG, cortado al largo que dice el dibujo.", "Va por este lado (el de las piezas); cada punta entra en su barreno y se suelda por abajo.",
      "W2 queda debajo de donde irá la ESP32: déjalo pegado a la placa."], ()),
    (2, "Resistencias", "Todas van acostadas. No tienen polaridad.",
     ["Busca cada valor por el color del dibujo y confírmalo con las bandas (o con el multímetro).", "Dobla las patas a 7.6 mm, mete, suelda por abajo y corta el sobrante."], ("R ",)),
    (3, "Diodos 1N5819", "Tienen polaridad: fíjate en la banda.",
     ["La banda plateada del diodo va del lado donde el dibujo dice “banda”.", "Al revés, la ESP32 no recibe los 5 V."], ("Diodo",)),
    (4, "Capacitores cerámicos", "No tienen polaridad.",
     ["“102” = 1 nF (6 en tracción). “104” = 100 nF (1 en servos).", "Patas abiertas a 5 mm."], ("C ",)),
    (5, "LEDs", "Tienen polaridad: pata corta en “K”.",
     ["La pata corta (lado plano del LED) va en el barreno marcado “K”.", "Verde en tracción; rojo y azul en servos."], ("LED",)),
    (6, "Headers", "Zócalos de las ESP32 y pines de los servos.",
     ["2 headers hembra 1x15 por tarjeta: suéldalos con la ESP32 puesta como guía para que queden derechos y a 25.4 mm.",
      "8 headers macho 1x3 en servos (S8 a S1).", "La ESP32 solo se enchufa; no se suelda a la tarjeta. Respeta hacia dónde va el USB."], ("Header",)),
    (7, "Electrolíticos de 1000 µF", "Tienen polaridad: pata larga en “+”.",
     ["La franja clara del cuerpo marca el negativo y va del lado contrario al “+”.", "Al revés pueden reventar."], ("Electrol",)),
    (8, "Bornas", "Con la boca del cable hacia la orilla.",
     ["J41, J42 y J43 se arman con dos bornas de 3 vías; J7 y J8, con una de 3 y una de 2. Únelas antes de soldar.",
      "El nombre de cada tornillo está en el dibujo."], ("Borna",)),
    (9, "Refuerzo y pruebas", "Antes de conectar nada.",
     ["Servos, por el lado del cobre: alambre desnudo 18 AWG sobre la fila V+ hasta el tornillo +6V de J6, y otro sobre la fila GND hasta el GND de J6.",
      "Con multímetro y SIN las ESP32: +5V contra GND y +6V contra GND no deben pitar seguido (un pitido corto es el capacitor).",
      "Todos los tornillos GND de una tarjeta dan continuidad entre sí.", "Tracción: EN contra GND en J41, J42 y J43 mide unos 10 kΩ."], ()),
]


def parrafo(h, x, y, txt, ancho, tam, col):
    """Texto con salto de linea a `ancho` caracteres. Devuelve la y siguiente."""
    lin, cur = [], ""
    for w in txt.split():
        if len(cur) + len(w) + 1 > ancho:
            lin.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lin.append(cur)
    h.t(x, y, "\n".join(lin), tam, col)
    return y + len(lin) * tam * 1.32


def main():
    os.makedirs(OUT, exist_ok=True)
    svgs = []
    for n, tit, sub, notas, claves in PASOS:
        h = Hoja()
        h.circ(18, 13, 7.0, "#1565c0")
        h.t(18, 15.8, str(n), 8.0, "#ffffff", "middle", 700)
        h.t(29, 12.5, "Paso %d de %d · %s" % (n, len(PASOS), tit), 7.0, TXT, weight=700)
        h.t(29, 18.8, sub + "  A todo color, lo de este paso; atenuado, lo ya soldado. Vista por el lado de las piezas.", 3.1, MUTE)
        oy = 34.0
        paso = None if n == 9 else n
        bw1, bh1, c1, n1 = G.tarjeta(h, "traccion", 10.0, oy, paso)
        x2 = 10.0 + G.S * bw1 + 12.0
        bw2, bh2, c2, n2 = G.tarjeta(h, "servos", x2, oy, paso)
        if n >= 6:
            for txt, yy in (("SIG", 92.17), ("V+", 94.71), ("GND", 97.25)):
                h.t(x2 + G.S * 17.6, oy + G.S * yy + 0.7, txt, 2.2, "#0d2b6b", "end", 700)
        xc = x2 + G.S * bw2 + 9.0
        wc = G.W - 8.0 - xc
        h.rect(xc, 27.0, wc, 200.0, "#f7f9fb", "#c9d3dc", 0.3, 2.0)
        h.t(xc + 4, 35.0, "Qué hacer", 4.4, TXT, weight=700)
        y = 43.0
        for nota in notas:
            h.circ(xc + 5.2, y - 1.0, 0.9, "#1565c0")
            y = parrafo(h, xc + 8.5, y, nota, 40, 2.9, TXT) + 3.0
        if claves:
            y += 3.0
            h.line(xc + 4, y - 4.0, xc + wc - 4, y - 4.0, "#c9d3dc", 0.3)
            h.t(xc + 4, y + 1.5, "Piezas de este paso", 3.6, TXT, weight=700)
            y += 8.5
            for nombre, c in (("Tracción", c1), ("Servos", c2)):
                its = sorted((k, q) for k, q in c.items() if k.startswith(claves))
                if not its:
                    continue
                h.t(xc + 4, y, nombre, 3.0, "#1565c0", weight=700)
                y += 5.0
                for k, q in its:
                    val = k[2:] if k.startswith("R ") else None
                    if val in RES:
                        col, bandas = RES[val]
                        h.rect(xc + 5, y - 2.9, 11.0, 3.8, col, "#5d4037", 0.25, 1.0)
                        for i, bn in enumerate(bandas + ("dorado",)):
                            h.rect(xc + 6.8 + i * 1.9 + (1.1 if i == 3 else 0), y - 2.9, 1.0, 3.8, BANDA[bn])
                        h.t(xc + 19, y, "%s ×%d" % (val, q), 2.9, TXT, weight=700)
                        h.t(xc + 36, y, "-".join(bandas).replace("cafe", "café"), 2.2, MUTE)
                    else:
                        nom = k.replace("C 1nF", "Cerámico 1 nF (102)").replace("C 100nF", "Cerámico 100 nF (104)")
                        h.t(xc + 5, y, "%s ×%d" % (nom, q), 2.9, TXT, weight=700)
                    y += 5.6
                y += 2.0
        elif n == 1:
            y += 3.0
            h.line(xc + 4, y - 4.0, xc + wc - 4, y - 4.0, "#c9d3dc", 0.3)
            h.t(xc + 4, y + 1.5, "Largos (ya con holgura)", 3.6, TXT, weight=700)
            y += 8.5
            for row in list(__import__("csv").reader(open(os.path.join(G.HW, "cnc_traccion", "cables.csv")), delimiter=";"))[1:]:
                h.t(xc + 5, y, "%s · %s · %s mm" % (row[0], row[1], row[7]), 3.0, ROJO, weight=700)
                y += 5.6
        svg = os.path.join(OUT, "paso_%d.svg" % n)
        open(svg, "w").write(h.svg())
        subprocess.run(["rsvg-convert", "-d", "170", "-p", "170", "-b", "white", "-o", svg[:-4] + ".png", svg], check=True)
        svgs.append(svg)
    subprocess.run(["rsvg-convert", "-f", "pdf", "-o", os.path.join(OUT, "guia_pasos.pdf")] + svgs, check=True)
    for s in svgs:
        os.remove(s)
    print("OK ->", OUT, len(svgs), "pasos")


if __name__ == "__main__":
    main()
