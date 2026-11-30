#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera el proyecto KiCad completo del Rover Controller:

  hardware/rover_controller/
      rover_controller.kicad_pro / .kicad_sch / .kicad_pcb
      rover.kicad_sym   (simbolos propios)
      rover.pretty/     (footprints propios: L298N, ESP32, RPi5)
      sym-lib-table, fp-lib-table

Uso (requiere KiCad 7+ con su python, que trae el modulo pcbnew):
    python3 hardware/tools/generate.py            # sch + pcb sin rutear
    python3 hardware/tools/generate.py --route    # + ruteo de una capa

El ruteo (--route) usa router1l.py: UNA sola capa de cobre (B.Cu) + puentes de
alambre (dibujados en F.Cu solo como guia). Requiere numpy y scipy.
"""
import json
import math
import os
import re
import subprocess
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rover_design as D  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", D.PROJECT))
KICAD_SYM_DIR = os.environ.get("KICAD7_SYMBOL_DIR", "/usr/share/kicad/symbols")
KICAD_FP_DIR = os.environ.get("KICAD7_FOOTPRINT_DIR", "/usr/share/kicad/footprints")
NS = uuid.UUID("6f1c1d1e-0000-4000-8000-0000000c0de5")


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(str(p) for p in parts)))


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def f(v):
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ============================================================================
#  SIMBOLOS PROPIOS
# ============================================================================
def box_symbol(name, ref, left, right, width=20.32, value=None, fp="", descr=""):
    """left/right: lista de (numero, nombre) o None para hueco."""
    n = max(len(left), len(right))
    h = 2.54 * (n + 1)
    top = h / 2.0
    top = round(top / 1.27) * 1.27
    hw = width / 2.0
    lines = []
    lines.append('  (symbol %s (in_bom yes) (on_board yes)' % q(name))
    lines.append('    (property "Reference" %s (at 0 %s 0) (effects (font (size 1.27 1.27))))'
                 % (q(ref), f(top + 1.27)))
    lines.append('    (property "Value" %s (at 0 %s 0) (effects (font (size 1.27 1.27))))'
                 % (q(value or name), f(top - h - 1.27)))
    lines.append('    (property "Footprint" %s (at 0 0 0) (effects (font (size 1.27 1.27)) hide))' % q(fp))
    lines.append('    (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
    lines.append('    (property "Description" %s (at 0 0 0) (effects (font (size 1.27 1.27)) hide))' % q(descr))
    lines.append('    (symbol %s' % q(name + "_0_1"))
    lines.append('      (rectangle (start %s %s) (end %s %s) (stroke (width 0.254) (type default)) (fill (type background)))'
                 % (f(-hw), f(top), f(hw), f(top - h)))
    lines.append('    )')
    lines.append('    (symbol %s' % q(name + "_1_1"))
    pins = []
    for side, plist in (("L", left), ("R", right)):
        for i, p in enumerate(plist):
            if p is None:
                continue
            num, pname = p
            y = top - 2.54 * (i + 1)
            if side == "L":
                x, ang = -hw - 2.54, 0
            else:
                x, ang = hw + 2.54, 180
            pins.append((num, x, y, ang))
            lines.append('      (pin passive line (at %s %s %d) (length 2.54) (name %s (effects (font (size 1.27 1.27)))) (number %s (effects (font (size 1.27 1.27)))))'
                         % (f(x), f(y), ang, q(pname), q(num)))
    lines.append('    )')
    lines.append('  )')
    return "\n".join(lines), pins


def custom_symbols():
    syms = {}
    # L298N
    left = [("1", "OUT1"), ("2", "OUT2"), ("3", "OUT3"), ("4", "OUT4"), None,
            ("5", "+12V"), ("6", "GND"), ("7", "+5V")]
    right = [("8", "ENA"), ("9", "IN1"), ("10", "IN2"), ("11", "IN3"), ("12", "IN4"), ("13", "ENB")]
    syms["L298N_Module"] = box_symbol("L298N_Module", "U", left, right, 15.24,
                                      fp="rover:L298N_Module_Pins",
                                      descr="Modulo L298N HW-095 montado con pines")
    # ESP32
    left = [(str(i + 1), n) for i, n in enumerate(D.ESP32_LEFT)]
    right = [(str(i + 16), n) for i, n in enumerate(D.ESP32_RIGHT)]
    syms["ESP32_DevKitV1_30P"] = box_symbol("ESP32_DevKitV1_30P", "U", left, right, 20.32,
                                            fp="rover:" + esp32_fp_name(),
                                            descr="ESP32 DevKit V1 (DOIT) 30 pines")
    # RPi
    left = [(str(n), D.RPI_PINS[n]) for n in range(1, 41, 2)]
    right = [(str(n), D.RPI_PINS[n]) for n in range(2, 41, 2)]
    syms["RaspberryPi5_GPIO"] = box_symbol("RaspberryPi5_GPIO", "U", left, right, 25.4,
                                           fp="rover:RPi5_HAT_Header_2x20",
                                           descr="Raspberry Pi 5 - header GPIO 40 pines")
    # Pololu
    left = [("1", "M+ (rojo)"), ("2", "M- (negro)"), ("3", "GND (verde)"),
            ("4", "VCC (azul)"), ("5", "A (amarillo)"), ("6", "B (blanco)")]
    syms["Pololu_37D_Encoder"] = box_symbol("Pololu_37D_Encoder", "J", left, [], 17.78,
                                            descr="Conector cable Pololu 37D con encoder")
    syms["XT60_Battery"] = box_symbol("XT60_Battery", "J", [("1", "- (biselado)"), ("2", "+ (recto)")], [], 12.7,
                                      fp="Connector_AMASS:AMASS_XT60-M_1x02_P7.20mm_Vertical",
                                      descr="Conector XT60 macho para bateria")
    syms["Servo_Header"] = box_symbol("Servo_Header", "J",
                                      [("1", "GND"), ("2", "V+"), ("3", "SIG")], [], 7.62,
                                      descr="Servo 3 pines")
    syms["Aux_Header_4"] = box_symbol("Aux_Header_4", "J",
                                      [(str(i), "P%d" % i) for i in range(1, 5)], [], 5.08)
    syms["Aux_Header_8"] = box_symbol("Aux_Header_8", "J",
                                      [(str(i), "P%d" % i) for i in range(1, 9)], [], 5.08)
    return syms


def lib_symbol_text(lib, name):
    path = os.path.join(KICAD_SYM_DIR, lib + ".kicad_sym")
    txt = open(path, encoding="utf-8").read()
    i = txt.find('(symbol "%s"' % name)
    if i < 0:
        raise RuntimeError("simbolo %s:%s no encontrado" % (lib, name))
    depth, j = 0, i
    in_str = False
    while True:
        ch = txt[j]
        if ch == '"' and txt[j - 1] != "\\":
            in_str = not in_str
        elif not in_str:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
        j += 1
    block = txt[i:j + 1]
    if "(extends" in block:
        raise RuntimeError("simbolo con extends no soportado: " + name)
    return block


def parse_pins(block):
    pins = []
    for m in re.finditer(r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\)\s*\(length ([\d.]+)\)'
                         r'.*?\(number "([^"]+)"', block, re.S):
        pins.append((m.group(5), float(m.group(1)), float(m.group(2)), int(m.group(3))))
    return pins


def parse_props(block):
    props = {}
    for m in re.finditer(r'\(property "([^"]+)" "([^"]*)" \(at ([-\d.]+) ([-\d.]+) (\d+)\)', block):
        props[m.group(1)] = (float(m.group(3)), float(m.group(4)), int(m.group(5)))
    return props


# ============================================================================
#  FOOTPRINTS PROPIOS
# ============================================================================
def fp_header(name, descr, tags):
    return ['(footprint %s (version 20221018) (generator pcbnew)' % q(name),
            '  (layer "F.Cu")',
            '  (descr %s)' % q(descr),
            '  (tags %s)' % q(tags),
            '  (attr through_hole)']


def fp_text(kind, text, x, y, layer, size=1.0, hide=False):
    return ('  (fp_text %s %s (at %s %s) (layer %s)%s (effects (font (size %s %s) (thickness %s))))'
            % (kind, q(text), f(x), f(y), q(layer), " hide" if hide else "", f(size), f(size), f(size * 0.15)))


def fp_rect(x0, y0, x1, y1, layer, w=0.12):
    return ('  (fp_rect (start %s %s) (end %s %s) (stroke (width %s) (type default)) (fill none) (layer %s))'
            % (f(x0), f(y0), f(x1), f(y1), f(w), q(layer)))


def fp_line(x0, y0, x1, y1, layer, w=0.12):
    return ('  (fp_line (start %s %s) (end %s %s) (stroke (width %s) (type default)) (layer %s))'
            % (f(x0), f(y0), f(x1), f(y1), f(w), q(layer)))


def fp_pad(num, x, y, size, drill, shape="circle"):
    return ('  (pad %s thru_hole %s (at %s %s) (size %s %s) (drill %s) (layers "*.Cu" "*.Mask"))'
            % (q(num), shape, f(x), f(y), f(size), f(size), f(drill)))


def fp_npth(x, y, drill):
    return ('  (pad "" np_thru_hole circle (at %s %s) (size %s %s) (drill %s) (layers "*.Cu" "*.Mask"))'
            % (f(x), f(y), f(drill), f(drill), f(drill)))


def footprint_l298n():
    g = D.L298N
    s = g["size"] / 2
    L = fp_header("L298N_Module_Pins",
                  "Modulo L298N rojo (HW-095) 43.9x43.9mm (barrenos 36.5-38.5 mm) montado con pines en lugar de bornas. "
                  "VERIFICAR cotas imprimiendo 1:1 antes de fabricar.",
                  "L298N module motor driver")
    L.append(fp_text("reference", "REF**", 0, -s - 1.5, "F.SilkS", 1.2))
    L.append(fp_text("value", "L298N_Module", 0, 0, "F.Fab", 1.2))
    L.append(fp_rect(-s, -s, s, s, "F.SilkS", 0.15))
    L.append(fp_rect(-s, -s, s, s, "F.Fab", 0.1))
    L.append(fp_rect(-s - 0.5, -s - 0.5, s + 0.5, s + 0.5, "F.CrtYd", 0.05))
    # disipador (referencia)
    L.append(fp_rect(-11.5, -s, 11.5, -s + 9, "F.Fab", 0.1))
    L.append(fp_text("user", "DISIPADOR", 0, -s + 4.5, "F.SilkS", 1.0))
    for (x, y) in g["mount_holes"]:
        L.append(fp_npth(x, y, g["mount_drill"]))
    pd, pp = g["power_drill"], g["power_pad"]
    num = 1
    for key in ("OUT1", "OUT2", "OUT3", "OUT4", "+12V", "GND", "+5V"):
        x, y = g[key]
        L.append(fp_pad(str(num), x, y, pp, pd, "rect" if num in (1, 3, 5) else "circle"))
        lx = x + (3.6 if x < 0 else -3.6) if key.startswith("OUT") else x
        ly = y if key.startswith("OUT") else y - 2.9
        L.append(fp_text("user", key, lx, ly, "F.SilkS", 0.8))
        num += 1
    hx, hy = g["header_first"]
    for i, key in enumerate(("ENA", "IN1", "IN2", "IN3", "IN4", "ENB")):
        x = hx + 2.54 * i
        L.append(fp_pad(str(8 + i), x, hy, g["logic_pad"], g["logic_drill"], "rect" if i == 0 else "circle"))
        L.append(fp_text("user", key, x, hy - 2.2, "F.SilkS", 0.6))
    L.append(fp_text("user", "Quitar jumpers ENA/ENB", 0, 10.5, "F.SilkS", 0.8))
    L.append(fp_text("user", "${REFERENCE}", 0, -6, "F.Fab", 1.0))
    L.append(")")
    return "\n".join(L)


def esp32_fp_name():
    return "ESP32_DevKitV1_30P_1x15" if D.ESP32.get("una_fila") else "ESP32_DevKitV1_30P_DualPitch"


def footprint_esp32():
    g = D.ESP32
    una = g.get("una_fila")
    L = fp_header(esp32_fp_name(),
                  "ESP32 DevKit V1 (DOIT) 30 pines en 2 headers hembra 1x15 a 25.4 mm entre filas." if una else
                  "ESP32 DevKit V1 (DOIT) 30 pines. Fila derecha doble: 25.4mm o 22.86mm entre filas. "
                  "Soldar el header hembra en la fila que coincida con tu placa.",
                  "ESP32 DevKit DOIT 30 pin")
    x0, y0, x1, y1 = g["outline"]
    L.append(fp_text("reference", "REF**", 0, y0 - 1.5, "F.SilkS", 1.2))
    L.append(fp_text("value", "ESP32_DevKitV1_30P", 0, 0, "F.Fab", 1.0))
    L.append(fp_rect(x0, y0, x1, y1, "F.SilkS", 0.15))
    L.append(fp_rect(x0, y0, x1, y1, "F.Fab", 0.1))
    if g.get("courtyard") == "rows":
        # patio solo en las filas de pines: bajo el modulo caben piezas de perfil bajo
        n2 = g["pitch"] * (g["pins_per_side"] - 1) / 2
        for (xa, xb) in ((g["row_left_x"], g["row_left_x"]),
                         (g["row_right_x"] if una else g["row_right_alt_x"], g["row_right_x"])):
            L.append(fp_rect(xa - 1.5, -n2 - 1.5, xb + 1.5, n2 + 1.5, "F.CrtYd", 0.05))
    else:
        L.append(fp_rect(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5, "F.CrtYd", 0.05))
    ax0, ay0, ax1, ay1 = g["antenna_keepout"]
    L.append(fp_rect(ax0, ay0, ax1, ay1, "F.SilkS", 0.12))
    L.append(fp_text("user", "ANTENA", 0, (ay0 + ay1) / 2, "F.SilkS", 1.0))
    L.append(fp_text("user", "USB", 0, y1 - 2.5, "F.SilkS", 1.0))
    n = g["pins_per_side"]
    ytop = -g["pitch"] * (n - 1) / 2
    for i in range(n):
        y = ytop + g["pitch"] * i
        L.append(fp_pad(str(i + 1), g["row_left_x"], y, g["pad"], g["drill"], "rect" if i == 0 else "circle"))
        L.append(fp_pad(str(i + 16), g["row_right_x"], y, g["pad"], g["drill"]))
        if not una:
            L.append(fp_pad(str(i + 16), g["row_right_alt_x"], y, g["pad"], g["drill"]))
        L.append(fp_text("user", D.ESP32_LEFT[i].split("/")[-1], g["row_left_x"] + 3.6, y, "F.SilkS", 0.6))
        L.append(fp_text("user", D.ESP32_RIGHT[i].split("/")[-1],
                         (g["row_right_x"] if una else g["row_right_alt_x"]) - 3.8, y, "F.SilkS", 0.6))
    L.append(fp_text("user", "25.4", g["row_right_x"], ytop - 2.6, "F.SilkS", 0.7))
    if not una:
        L.append(fp_text("user", "22.86", g["row_right_alt_x"] - 0.6, ytop - 4.0, "F.SilkS", 0.7))
    L.append(")")
    return "\n".join(L)


def footprint_servo():
    """Header 1x3 para servo (GND, V+, SIG) con patio ajustado a 2.54 mm, para poder
    apilar conectores de servo uno junto al otro como en un shield de servos."""
    L = fp_header("Servo_Header_1x03", "Header macho 1x3 2.54mm para servo (GND, V+, SIG)",
                  "servo header 1x3")
    L.append(fp_text("reference", "REF**", 0, -2.2, "F.SilkS", 0.8, hide=True))
    L.append(fp_text("value", "Servo", 0, 7.0, "F.Fab", 0.8))
    L.append(fp_rect(-1.27, -1.27, 1.27, 6.35, "F.Fab", 0.1))
    L.append(fp_rect(-1.25, -1.6, 1.25, 6.68, "F.CrtYd", 0.05))
    for i in range(3):
        L.append(fp_pad(str(i + 1), 0, 2.54 * i, 1.7, 1.0, "rect" if i == 0 else "circle"))
    L.append(")")
    return "\n".join(L)


def footprint_rpi():
    g = D.RPI
    L = fp_header("RPi5_HAT_Header_2x20",
                  "Raspberry Pi 5 montada DEBAJO de la PCB (estilo HAT). PCB de una capa: usar "
                  "stacking header 2x20 de pines largos insertado desde abajo y soldado por la "
                  "cara de cobre. Agujeros M2.5 58x49mm.",
                  "raspberry pi 5 hat gpio")
    L.append(fp_text("reference", "REF**", 4, 9, "F.SilkS", 1.2))
    L.append(fp_text("value", "RaspberryPi5", 30, 30, "F.Fab", 1.5))
    L.append(fp_rect(0, 0, g["pi_w"], g["pi_h"], "F.Fab", 0.1))
    L.append(fp_rect(0, 0, g["hat_w"], g["hat_h"], "F.SilkS", 0.15))
    # patio solo alrededor del header: el resto del area de la Pi admite componentes
    # de perfil bajo (resistencias/transistores con patas cortadas al ras)
    px0 = g["pin1"][0] - 1.6
    L.append(fp_rect(px0, g["row_even_y"] - 1.6, px0 + 2.54 * 19 + 3.2, g["pin1"][1] + 1.6, "F.CrtYd", 0.05))
    L.append(fp_text("user", "RASPBERRY PI 5 (montada debajo)", 32.5, 22, "F.SilkS", 2.0))
    L.append(fp_text("user", "Header hembra 2x20 en la cara INFERIOR", 32.5, 27, "F.SilkS", 1.4))
    L.append(fp_text("user", "(soldar por arriba) - standoffs M2.5", 32.5, 31, "F.SilkS", 1.2))
    L.append(fp_text("user", "USB/ETH ->", 60, 45, "F.SilkS", 1.5))
    for (x, y) in g["holes"]:
        L.append(fp_npth(x, y, g["hole_drill"]))
    px, py = g["pin1"]
    for n in range(1, 41):
        idx = (n - 1) // 2
        x = px + 2.54 * idx
        y = py if n % 2 == 1 else g["row_even_y"]
        L.append(fp_pad(str(n), x, y, g["pad"], g["drill"], "rect" if n == 1 else "circle"))
    L.append(fp_text("user", "1", px - 2.0, py + 0.2, "F.SilkS", 0.8))
    L.append(fp_text("user", "40", px + 2.54 * 19 + 2.4, g["row_even_y"], "F.SilkS", 0.8))
    L.append(")")
    return "\n".join(L)


# ============================================================================
#  ESQUEMATICO
# ============================================================================
GRID = 1.27
SHEETS = None      # hojas del esquematico (None: una sola hoja raiz)


def snap(v):
    return round(v / GRID) * GRID


def write_symbol_lib(syms):
    out = ['(kicad_symbol_lib (version 20220914) (generator kicad_symbol_editor)']
    for name, (txt, _) in syms.items():
        out.append(txt)
    out.append(')')
    open(os.path.join(OUT, "rover.kicad_sym"), "w", encoding="utf-8").write("\n".join(out) + "\n")


def write_schematic(comps, syms):
    root = uid("root-sheet")
    lib_blocks = {}
    pin_defs = {}
    prop_defs = {}
    for c in comps:
        lib, name = c["symbol"].split(":")
        if c["symbol"] in lib_blocks:
            continue
        if lib == "rover":
            txt, pins = syms[name]
            block = txt.strip()
            pin_defs[c["symbol"]] = pins
        else:
            block = lib_symbol_text(lib, name)
            pin_defs[c["symbol"]] = parse_pins(block)
        prop_defs[c["symbol"]] = parse_props(block)
        # renombrar el simbolo raiz a lib:name (los sub-simbolos conservan el nombre)
        block = block.replace('(symbol "%s"' % name, '(symbol "%s:%s"' % (lib, name), 1)
        lib_blocks[c["symbol"]] = block

    L = ['(kicad_sch (version 20230121) (generator eeschema)',
         '  (uuid %s)' % root,
         '  (paper "A1")',
         '  (title_block (title %s) (date "2026-11-17") (rev %s) (company "electronicarover")'
         % (q(D.TITLE), q(D.REVISION)),
         '    (comment 1 "Generado por hardware/tools/generate.py - no editar a mano, editar rover_design.py")'
         ,
         '  )',
         '  (lib_symbols']
    for b in lib_blocks.values():
        L.append("    " + b.replace("\n", "\n    "))
    L.append('  )')

    used_nets = {}
    for c in comps:
        sx, sy = snap(c["sch"][0]), snap(c["sch"][1])
        sym_uuid = uid("sym", c["ref"])
        c["sym_uuid"] = sym_uuid
        props = prop_defs[c["symbol"]]
        fp = c["footprint"]
        L.append('  (symbol (lib_id %s) (at %s %s 0) (unit 1)' % (q(c["symbol"]), f(sx), f(sy)))
        L.append('    (in_bom yes) (on_board yes) (dnp no)')
        L.append('    (uuid %s)' % sym_uuid)
        rx, ry, rr = props.get("Reference", (0, 2.54, 0))
        vx, vy, vr = props.get("Value", (0, -2.54, 0))
        L.append('    (property "Reference" %s (at %s %s %d) (effects (font (size 1.27 1.27))))'
                 % (q(c["ref"]), f(sx + rx), f(sy - ry), rr))
        L.append('    (property "Value" %s (at %s %s %d) (effects (font (size 1.27 1.27))))'
                 % (q(c["value"]), f(sx + vx), f(sy - vy), vr))
        L.append('    (property "Footprint" %s (at %s %s 0) (effects (font (size 1.27 1.27)) hide))'
                 % (q(fp), f(sx), f(sy)))
        L.append('    (property "Datasheet" "~" (at %s %s 0) (effects (font (size 1.27 1.27)) hide))' % (f(sx), f(sy)))
        L.append('    (property "Descripcion" %s (at %s %s 0) (effects (font (size 1.27 1.27)) hide))'
                 % (q(c.get("desc", "")), f(sx), f(sy)))
        L.append('    (property "MPN" %s (at %s %s 0) (effects (font (size 1.27 1.27)) hide))'
                 % (q(c.get("mpn", c["value"])), f(sx), f(sy)))
        for (num, px, py, ang) in pin_defs[c["symbol"]]:
            L.append('    (pin %s (uuid %s))' % (q(num), uid("pin", c["ref"], num)))
        L.append('    (instances (project %s (path "/%s" (reference %s) (unit 1))))'
                 % (q(D.PROJECT), root, q(c["ref"])))
        L.append('  )')
        # etiquetas en cada pin
        for (num, px, py, ang) in pin_defs[c["symbol"]]:
            ex, ey = sx + px, sy - py
            net = c["pins"].get(num) if num in c["pins"] else c["pins"].get(int(num)) if num.isdigit() else None
            key_present = (num in c["pins"]) or (num.isdigit() and int(num) in c["pins"])
            if not key_present and c["pins"]:
                raise RuntimeError("%s pin %s sin asignar" % (c["ref"], num))
            if net is None:
                L.append('  (no_connect (at %s %s) (uuid %s))' % (f(ex), f(ey), uid("nc", c["ref"], num)))
                continue
            used_nets.setdefault(net, 0)
            used_nets[net] += 1
            # direccion hacia afuera del simbolo
            d = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[ang]
            wx, wy = ex + d[0] * 2.54, ey + d[1] * 2.54
            L.append('  (wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid %s))'
                     % (f(ex), f(ey), f(wx), f(wy), uid("w", c["ref"], num)))
            lang, just = {(-1, 0): (180, "right"), (1, 0): (0, "left"),
                          (0, 1): (270, "right"), (0, -1): (90, "left")}[d]
            L.append('  (label %s (at %s %s %d) (fields_autoplaced) (effects (font (size 1.27 1.27)) (justify %s bottom)) (uuid %s))'
                     % (q(net), f(wx), f(wy), lang, just, uid("lbl", c["ref"], num)))

    # textos de bloque
    notes = D.SCH_NOTES
    for (x, y, t) in notes:
        L.append('  (text %s (at %s %s 0) (effects (font (size 2 2) (thickness 0.4) bold) (justify left bottom)) (uuid %s))'
                 % (q(t), f(x), f(y), uid("txt", t)))
    L.append('  (sheet_instances (path "/" (page "1")))')
    L.append(')')
    open(os.path.join(OUT, D.PROJECT + ".kicad_sch"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    # chequeo: toda red con >= 2 conexiones
    lonely = [n for n, k in used_nets.items() if k < 2]
    if lonely:
        raise RuntimeError("Redes con un solo pin: %s" % lonely)
    return used_nets


# ============================================================================
#  PROYECTO
# ============================================================================
def write_tables():
    open(os.path.join(OUT, "sym-lib-table"), "w").write(
        '(sym_lib_table\n  (lib (name "rover")(type "KiCad")(uri "${KIPRJMOD}/rover.kicad_sym")(options "")(descr "Rover Controller"))\n)\n')
    open(os.path.join(OUT, "fp-lib-table"), "w").write(
        '(fp_lib_table\n  (lib (name "rover")(type "KiCad")(uri "${KIPRJMOD}/rover.pretty")(options "")(descr "Rover Controller"))\n)\n')


def netclass_json(name, track, clr, vd, vdr):
    return {
        "bus_width": 12, "clearance": clr, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
        "diff_pair_width": 0.2, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
        "name": name, "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
        "track_width": track, "via_diameter": vd, "via_drill": vdr, "wire_width": 6,
    }


def write_rules():
    """Reglas extra de DRC (.kicad_dru): D.REGLAS_DRC = [(nombre, minimo mm, condicion)]."""
    path = os.path.join(OUT, D.PROJECT + ".kicad_dru")
    reglas = getattr(D, "REGLAS_DRC", None)
    if not reglas:
        if os.path.exists(path):
            os.remove(path)
        return
    txt = ["(version 1)",
           "# Fresa de 1.0 mm: entre pistas, plano y piezas hay %.1f mm. Excepciones: lo que va a paso de" % getattr(D, "CLR", 1.0),
           "# 2.54 mm (pads vecinos de un header y los rieles de los headers de servo) queda a 1.14 mm."]
    for nombre, clr, cond in reglas:
        txt += ['(rule "%s"' % nombre, "  (constraint clearance (min %.2fmm))" % clr, '  (condition "%s"))' % cond]
    open(path, "w").write("\n".join(txt) + "\n")


def write_project(netnames):
    write_rules()
    path = os.path.join(OUT, D.PROJECT + ".kicad_pro")
    classes = [netclass_json("Default", *D.DEFAULT_CLASS)]
    classes[0]["priority"] = 2147483647
    assignments = {}
    for (name, tw, clr, vd, vdr, pats) in D.NETCLASSES:
        classes.append(netclass_json(name, tw, clr, vd, vdr))
        for n in netnames:
            for p in pats:
                if re.fullmatch(p.replace("+", r"\+").replace("?", "."), n):
                    assignments[n] = name
    pro = {
        "board": {
            "design_settings": {
                "defaults": {"board_outline_line_width": 0.1, "copper_line_width": 0.2,
                             "copper_text_size_h": 1.5, "copper_text_size_v": 1.5,
                             "copper_text_thickness": 0.3, "silk_line_width": 0.15,
                             "silk_text_size_h": 1.0, "silk_text_size_v": 1.0,
                             "silk_text_thickness": 0.15},
                "rules": {"min_clearance": 0.2, "min_track_width": 0.2, "min_via_diameter": 0.6,
                          "min_through_hole_diameter": 0.3, "min_hole_to_hole": 0.25,
                          "min_copper_edge_clearance": round(getattr(D, "BORDE", 0.5) - 0.1, 2), "min_hole_clearance": 0.25,
                          "min_silk_clearance": 0.0, "solder_mask_to_copper_clearance": 0.0,
                          "min_text_height": 0.5, "min_text_thickness": 0.08},
                "rule_severities": {"silk_over_copper": "ignore", "silk_overlap": "ignore",
                                    "silk_edge_clearance": "ignore", "text_height": "ignore",
                                    "text_thickness": "ignore", "lib_footprint_issues": "ignore",
                                    "lib_footprint_mismatch": "ignore",
                                    **getattr(D, "EXTRA_SEVERITIES", {})},
                "track_widths": [0.0, 0.3, 0.5, 1.0, 2.0, 3.0],
                "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.8, "drill": 0.4},
                                   {"diameter": 1.2, "drill": 0.6}, {"diameter": 1.6, "drill": 0.8}],
            },
        },
        "meta": {"filename": D.PROJECT + ".kicad_pro", "version": 1},
        "net_settings": {
            "classes": classes,
            "meta": {"version": 3},
            "net_colors": None,
            "netclass_assignments": assignments,
            "netclass_patterns": [],
        },
        "pcbnew": {"last_paths": {}, "page_layout_descr_file": ""},
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": [],
                      "drawing": {"intersheets_ref_show": False, "intersheets_ref_own_page": False,
                                  "intersheets_ref_short": False, "intersheets_ref_prefix": "[",
                                  "intersheets_ref_suffix": "]"}},
        "sheets": SHEETS or [[uid("root-sheet"), ""]],
        "text_variables": {},
    }
    json.dump(pro, open(path, "w"), indent=2)
    return assignments


# ============================================================================
#  PCB
# ============================================================================
def build_pcb(comps, netnames, assignments, route=False):
    import pcbnew
    from pcbnew import VECTOR2I, FromMM

    def P(x, y):
        return VECTOR2I(FromMM(x + OX), FromMM(y + OY))

    OX, OY = 30.0, 30.0
    pcb_path = os.path.join(OUT, D.PROJECT + ".kicad_pcb")
    board = pcbnew.BOARD()
    ds = board.GetDesignSettings()
    board.SetCopperLayerCount(2)

    # titulo
    tb = board.GetTitleBlock()
    tb.SetTitle(D.TITLE)
    tb.SetRevision(D.REVISION)
    tb.SetCompany("electronicarover")
    tb.SetDate("2026-11-17")

    netmap = {}
    for n in netnames:
        ni = pcbnew.NETINFO_ITEM(board, n)
        board.Add(ni)
        netmap[n] = ni

    # contorno con esquinas redondeadas
    W, H, R = D.BOARD_W, D.BOARD_H, 3.0
    segs = [((R, 0), (W - R, 0)), ((W, R), (W, H - R)), ((W - R, H), (R, H)), ((0, H - R), (0, R))]
    for (a, b) in segs:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(*a))
        s.SetEnd(P(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(FromMM(0.1))
        board.Add(s)
    k = R - R / math.sqrt(2)
    arcs = [((0, R), (k, k), (R, 0)), ((W - R, 0), (W - k, k), (W, R)),
            ((W, H - R), (W - k, H - k), (W - R, H)), ((R, H), (k, H - k), (0, H - R))]
    for (a0, am, a1) in arcs:
        a = pcbnew.PCB_SHAPE(board)
        a.SetShape(pcbnew.SHAPE_T_ARC)
        a.SetArcGeometry(P(*a0), P(*am), P(*a1))
        a.SetLayer(pcbnew.Edge_Cuts)
        a.SetWidth(FromMM(0.1))
        board.Add(a)

    fps = {}
    for c in comps:
        lib, name = c["footprint"].split(":")
        libdir = os.path.join(OUT, "rover.pretty") if lib == "rover" else os.path.join(KICAD_FP_DIR, lib + ".pretty")
        fp = pcbnew.FootprintLoad(libdir, name)
        if fp is None:
            raise RuntimeError("footprint no encontrado " + c["footprint"])
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(c["ref"])
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH(c.get("sym_path", "/" + c["sym_uuid"])))
        x, y, rot = c["pcb"]
        fp.SetPosition(P(x, y))
        fp.SetOrientationDegrees(rot)
        board.Add(fp)
        for pad in fp.Pads():
            num = pad.GetNumber()
            if num == "":
                continue
            key = int(num) if num.isdigit() else num
            net = c["pins"].get(key)
            if net:
                pad.SetNet(netmap[net])
        fp.Reference().SetTextSize(VECTOR2I(FromMM(1.0), FromMM(1.0)))
        fp.Reference().SetTextThickness(FromMM(0.15))
        fps[c["ref"]] = fp

    # barrenos a la medida de la pieza que de verdad se monta (BARRENOS = [(texto en la huella, mm)])
    for fp in fps.values():
        fpid = fp.GetFPIDAsString()
        for clave, dmm in getattr(D, "BARRENOS", []):
            if clave in fpid:
                for p in fp.Pads():
                    if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                        p.SetDrillSize(VECTOR2I(FromMM(dmm), FromMM(dmm)))
    # prototipado sin metalizar: anillo de cobre >= 0.5 mm donde el paso lo permite
    if D.FAB == "proto":
        for fp in fps.values():
            pads = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
            for p in pads:
                d = pcbnew.ToMM(p.GetDrillSize().x)
                cur = pcbnew.ToMM(min(p.GetSize().x, p.GetSize().y))
                pc = p.GetPosition()
                dmin = 99.0
                for q in pads:
                    if q is p:
                        continue
                    qc = q.GetPosition()
                    dd = math.hypot(pcbnew.ToMM(pc.x - qc.x), pcbnew.ToMM(pc.y - qc.y))
                    if dd > 0.01:
                        dmin = min(dmin, dd)
                new = min(max(cur, d + 1.0, getattr(D, "PAD_MIN", 0.0)), max(cur, dmin - getattr(D, "PAD_GAP", 0.5)))
                if new > cur + 0.01:
                    sx, sy = pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)
                    k = new / cur
                    p.SetSize(VECTOR2I(FromMM(sx * k), FromMM(sy * k)))

    # pads ovalados (una sola fresa de 1 mm): en paso fino el pad se angosta a lo largo de la
    # fila (paso - PAD_GAP) y conserva PAD_MIN a lo ancho, para que la fresa pase entre pads
    if getattr(D, "PAD_OVAL", False):
        for fp in fps.values():
            pads = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
            for p in pads:
                d = pcbnew.ToMM(p.GetDrillSize().x)
                p0 = p.GetPos0()
                best, vec = 99.0, (1.0, 0.0)
                for q in pads:
                    if q is p or q.GetNumber() == p.GetNumber():
                        continue
                    q0 = q.GetPos0()
                    dx, dy = pcbnew.ToMM(q0.x - p0.x), pcbnew.ToMM(q0.y - p0.y)
                    dd = math.hypot(dx, dy)
                    if 0.01 < dd < best:
                        best, vec = dd, (dx, dy)
                cur = pcbnew.ToMM(min(p.GetSize().x, p.GetSize().y))
                largo = min(best - D.PAD_GAP, max(cur, D.PAD_MIN))
                ancho = max(cur, D.PAD_MIN)
                if largo >= ancho - 0.01:
                    p.SetSize(VECTOR2I(FromMM(ancho), FromMM(ancho)))
                    continue
                largo = max(largo, d + 0.4)
                a_lo_x = abs(vec[0]) >= abs(vec[1])
                sx, sy = (largo, ancho) if a_lo_x else (ancho, largo)
                if p.GetShape() != pcbnew.PAD_SHAPE_RECT:
                    p.SetShape(pcbnew.PAD_SHAPE_OVAL)
                p.SetSize(VECTOR2I(FromMM(sx), FromMM(sy)))

    # pads forzados por variante (p. ej. bornas de encoders de 2.0 mm: entre pin y pin pasa el plano de GND)
    for ref, dpad in getattr(D, "PAD_SIZE", {}).items():
        for p in fps[ref].Pads():
            p.SetSize(VECTOR2I(FromMM(dpad), FromMM(dpad)))

    # textos de serigrafia
    def silk(text, x, y, size=1.2, layer=pcbnew.F_SilkS, rot=0, bold=False):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetPosition(P(x, y))
        t.SetLayer(layer)
        t.SetTextSize(VECTOR2I(FromMM(size), FromMM(size)))
        t.SetTextThickness(FromMM(size * (0.2 if bold else 0.15)))
        t.SetTextAngleDegrees(rot)
        board.Add(t)

    def at(ref):
        return next(cc for cc in comps if cc["ref"] == ref)["pcb"]
    D.pcb_labels(silk, at, comps)

    # zonas de GND en ambas caras
    def zone(layer, netname, pts, prio=0, clearance=0.4):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(netmap[netname])
        ol = z.Outline()
        ol.NewOutline()
        for (x, y) in pts:
            ol.Append(FromMM(x + OX), FromMM(y + OY))
        z.SetLocalClearance(FromMM(clearance))
        z.SetMinThickness(FromMM(getattr(D, "ZONE_MIN", 0.3)))
        z.SetThermalReliefGap(FromMM(0.5))
        z.SetThermalReliefSpokeWidth(FromMM(0.8))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if getattr(D, "ZONE_FULL", False) else pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetAssignedPriority(prio)
        board.Add(z)
        return z

    bo = getattr(D, "BORDE", 0.5)            # el plano tampoco se acerca a la orilla
    rect = [(bo, bo), (W - bo, bo), (W - bo, H - bo), (bo, H - bo)]
    # plano de GND (en las dos caras si la PCB es de 2 capas)
    zone(pcbnew.B_Cu, "GND", rect, clearance=getattr(D, "ZONE_CLR", 0.5))
    if D.LAYERS == 2 and (D.FAB != "proto" or getattr(D, "TOP_GND_POUR", False)):
        zone(pcbnew.F_Cu, "GND", rect, clearance=0.5)

    # keepout de cobre bajo las antenas de los ESP32
    for ref in getattr(D, "ANTENNA_KEEPOUT_REFS", ("U2", "U3")):
        x, y, rot = next(cc for cc in comps if cc["ref"] == ref)["pcb"]
        ax0, ay0, ax1, ay1 = D.ESP32["antenna_keepout"]
        # girar el rectangulo de la antena con el modulo
        a = math.radians(-rot)
        cs = [(px * math.cos(a) - py * math.sin(a), px * math.sin(a) + py * math.cos(a))
              for (px, py) in [(ax0, ay0), (ax1, ay0), (ax1, ay1), (ax0, ay1)]]
        ax0, ax1 = min(c[0] for c in cs), max(c[0] for c in cs)
        ay0, ay1 = min(c[1] for c in cs), max(c[1] for c in cs)
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowCopperPour(True)
        # sin plano de cobre bajo la antena; se permiten pistas finas
        z.SetDoNotAllowTracks(False)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        ls = pcbnew.LSET()
        ls.AddLayer(pcbnew.F_Cu)
        ls.AddLayer(pcbnew.B_Cu)
        z.SetLayerSet(ls)
        ol = z.Outline()
        ol.NewOutline()
        for (px, py) in [(ax0, ay0), (ax1, ay0), (ax1, ay1), (ax0, ay1)]:
            ol.Append(FromMM(x + px + OX), FromMM(y + py + OY))
        z.SetZoneName("ANTENA_" + ref)
        board.Add(z)

    pcbnew.SaveBoard(pcb_path, board)
    return pcb_path


# ============================================================================
#  RUTEO DE UNA CAPA
# ============================================================================
def cables_de_la_placa(board):
    """Cables por arriba de una tarjeta de una cara: cada grupo conexo de pistas de F.Cu
    (del router o pre-trazadas) es un alambre entre sus 2 extremos."""
    import pcbnew
    segs = [t for t in board.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetLayer() == pcbnew.F_Cu]
    mm = pcbnew.ToMM
    pts = lambda t: [(round(mm(t.GetStart().x), 2), round(mm(t.GetStart().y), 2)),
                     (round(mm(t.GetEnd().x), 2), round(mm(t.GetEnd().y), 2))]
    par = list(range(len(segs)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            if segs[i].GetNetname() == segs[j].GetNetname() and set(pts(segs[i])) & set(pts(segs[j])):
                par[find(i)] = find(j)
    grupos = {}
    for i in range(len(segs)):
        grupos.setdefault(find(i), []).append(segs[i])
    out = []
    for g in grupos.values():
        grado = {}
        for t in g:
            for q in pts(t):
                grado[q] = grado.get(q, 0) + 1
        ends = [q for q, k in grado.items() if k == 1] or list(grado)[:2]
        (xa, ya), (xb, yb) = ends[0], ends[-1]
        L = sum(math.hypot(a[0] - c[0], a[1] - c[1]) for a, c in (pts(t) for t in g))
        out.append((g[0].GetNetname(), xa, ya, xb, yb, L))
    out.sort(key=lambda j: (round(min(j[2], j[4]) / 10), min(j[1], j[3])))
    return out


def chaflanes(board, d):
    """Cambia cada esquina de 90 grados de una pista de cobre (2 tramos de la misma red que se
    juntan en un punto sin pad, via ni tercer tramo) por un chaflan a 45 grados de `d` mm por lado."""
    import math
    import pcbnew
    hechos = 0
    for _ in range(3):
        segs = [t for t in board.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetLayer() == pcbnew.B_Cu]
        ocup = set()
        for t in board.GetTracks():
            if t.GetClass() == "PCB_VIA":
                ocup.add((t.GetPosition().x, t.GetPosition().y))
        for fp in board.GetFootprints():
            for p in fp.Pads():
                ocup.add((p.GetPosition().x, p.GetPosition().y))
        nodo = {}
        for t in segs:
            for e in (0, 1):
                q = t.GetStart() if e == 0 else t.GetEnd()
                nodo.setdefault((q.x, q.y), []).append((t, e))
        n = 0
        for (x, y), lst in nodo.items():
            if len(lst) != 2 or (x, y) in ocup:
                continue
            (t1, e1), (t2, e2) = lst
            if t1.GetNetCode() != t2.GetNetCode() or t1 is t2:
                continue
            o1 = t1.GetEnd() if e1 == 0 else t1.GetStart()
            o2 = t2.GetEnd() if e2 == 0 else t2.GetStart()
            v1, v2 = (o1.x - x, o1.y - y), (o2.x - x, o2.y - y)
            l1, l2 = math.hypot(*v1), math.hypot(*v2)
            if l1 < 1 or l2 < 1:
                continue
            cs = (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)
            if cs < -0.2:                       # 135 grados o mas abierto: ya esta bien
                continue
            k = min(pcbnew.FromMM(d), 0.45 * l1, 0.45 * l2)
            a = pcbnew.VECTOR2I(int(round(x + v1[0] / l1 * k)), int(round(y + v1[1] / l1 * k)))
            c = pcbnew.VECTOR2I(int(round(x + v2[0] / l2 * k)), int(round(y + v2[1] / l2 * k)))
            (t1.SetStart if e1 == 0 else t1.SetEnd)(a)
            (t2.SetStart if e2 == 0 else t2.SetEnd)(c)
            nt = pcbnew.PCB_TRACK(board)
            nt.SetStart(a)
            nt.SetEnd(c)
            nt.SetWidth(min(t1.GetWidth(), t2.GetWidth()))
            nt.SetLayer(pcbnew.B_Cu)
            nt.SetNet(t1.GetNet())
            board.Add(nt)
            n += 1
        hechos += n
        if not n:
            break
    return hechos


def quita_cables_sobrantes(board):
    """Quita los cables por arriba que no hacen falta (el router no ve los pre-trazados y
    puede duplicarlos): se prueba cada uno, del mas largo al mas corto, con la
    conectividad de KiCad (planos rellenados)."""
    import pcbnew
    filler = pcbnew.ZONE_FILLER(board)

    def abiertas():
        filler.Fill(board.Zones())
        board.BuildConnectivity()
        return board.GetConnectivity().GetUnconnectedCount(True)
    base = abiertas()
    mm = pcbnew.ToMM
    cab = cables_de_la_placa(board)
    cab.sort(key=lambda c: -c[5])
    quitados = 0
    # los cables pre-trazados (preroutes con "F.Cu") son fijos: no se prueban ni se quitan
    fijos = set()
    for pr in D.preroutes():
        if pr[0] != "VIA" and len(pr) > 3 and pr[3] == "F.Cu":
            fijos |= {(pr[0], round(pr[1][0][0], 1), round(pr[1][0][1], 1)),
                      (pr[0], round(pr[1][-1][0], 1), round(pr[1][-1][1], 1))}
    for (net, xa, ya, xb, yb, L) in cab:
        if (net, round(xa - 30.0, 1), round(ya - 30.0, 1)) in fijos or (net, round(xa, 1), round(ya, 1)) in fijos:
            continue
        f = [t for t in board.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetLayer() == pcbnew.F_Cu
             and t.GetNetname() == net]
        ends = {(round(xa, 1), round(ya, 1)), (round(xb, 1), round(yb, 1))}
        # pistas F del cable: las conectadas a sus extremos (mismo grupo)
        grupo, pts = [], set(ends)
        cambio = True
        while cambio:
            cambio = False
            for t in f:
                if t in grupo:
                    continue
                a = (round(mm(t.GetStart().x), 1), round(mm(t.GetStart().y), 1))
                c = (round(mm(t.GetEnd().x), 1), round(mm(t.GetEnd().y), 1))
                if a in pts or c in pts:
                    grupo.append(t); pts |= {a, c}; cambio = True
        vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == net and
                (round(mm(t.GetPosition().x), 1), round(mm(t.GetPosition().y), 1)) in ends]
        items = grupo + vias
        for t in items:
            board.Remove(t)
        if abiertas() <= base:
            quitados += 1
        else:
            for t in items:
                board.Add(t)
    for _ in range(10):                 # tramos que quedaron colgando
        board.BuildConnectivity()
        conn = board.GetConnectivity()
        d = [t for t in board.GetTracks() if conn.TestTrackEndpointDangling(t, False)]
        if not d:
            break
        for t in d:
            board.Remove(t)
    abiertas()
    if quitados:
        print("Cables sobrantes quitados: %d" % quitados)


def label_jumpers(board, jumpers):
    """Etiqueta W1..Wn en la serigrafia junto a cada puente de alambre."""
    import pcbnew
    for k, (n, xa, ya, xb, yb, L) in enumerate(jumpers, 1):
        t = pcbnew.PCB_TEXT(board)
        t.SetText("W%d" % k)
        mx, my = (xa + xb) / 2, (ya + yb) / 2
        dx, dy = xb - xa, yb - ya
        ln = math.hypot(dx, dy) or 1.0
        t.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(mx - dy / ln * 1.4), pcbnew.FromMM(my + dx / ln * 1.4)))
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
        t.SetTextThickness(pcbnew.FromMM(0.12))
        board.Add(t)


def route_board(relaxed_pass=True):
    import pcbnew
    import router1l
    router1l.EDGE_EXTRA = max(0.0, getattr(D, "BORDE", 0.0) - D.DEFAULT_CLASS[1])
    pcb_path = os.path.join(OUT, D.PROJECT + ".kicad_pcb")
    board = pcbnew.LoadBoard(pcb_path)
    for t in list(board.GetTracks()):
        board.Remove(t)
    nets_by_name = board.GetNetsByName()
    for pr in D.preroutes():
        if pr[0] == "VIA":
            vd, vdr = D.DEFAULT_CLASS[2:4]
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(pr[2] + 30.0), pcbnew.FromMM(pr[3] + 30.0)))
            v.SetWidth(pcbnew.FromMM(vd))
            v.SetDrill(pcbnew.FromMM(vdr))
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetNet(nets_by_name[pr[1]])
            board.Add(v)
            continue
        net, pts, w = pr[:3]
        lay = pcbnew.F_Cu if (len(pr) > 3 and pr[3] == "F.Cu") else pcbnew.B_Cu
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0] + 30.0), pcbnew.FromMM(a[1] + 30.0)))
            t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(c[0] + 30.0), pcbnew.FromMM(c[1] + 30.0)))
            t.SetWidth(pcbnew.FromMM(w))
            t.SetLayer(lay)
            t.SetNet(nets_by_name[net])
            board.Add(t)
    classes = {"Default": D.DEFAULT_CLASS[:2]}
    assignments = {}
    for (name, tw, clr, vd, vdr, pats) in D.NETCLASSES:
        classes[name] = (tw, clr)
    # clases a partir de rover_design (no depender del .kicad_pro cacheado)
    assignments = write_project(D.nets())
    ox, oy = 30.0, 30.0
    reserved = [(x0 + ox, y0 + oy, x1 + ox, y1 + oy, a) for (x0, y0, x1, y1, a) in D.routing_reserved()]
    via_sizes = {"Default": D.DEFAULT_CLASS[2:4]}
    for (name, tw, clr, vd, vdr, pats) in D.NETCLASSES:
        via_sizes[name] = (vd, vdr)
    r = router1l.route(board, classes, assignments, relaxed_pass=relaxed_pass,
                       two_layer=(D.LAYERS == 2), via_sizes=via_sizes,
                       pad_side=D.pad_side, via_cost_mm=(12.0 if D.FAB == "proto" else 3.0),
                       no_via_under_parts=(D.FAB == "proto"),
                       via_pad_gap=getattr(D, "VIA_PAD_ESPACIO", getattr(D, "MIN_PAD_ESPACIO", 0.0)),
                       min_w=(D.DEFAULT_CLASS[0] if getattr(D, "MIN_PAD_ESPACIO", 0) else 0.5),
                       reserved=reserved, early_refs=D.ROUTING_EARLY, late=D.ROUTING_LATE,
                       first=D.ROUTING_FIRST, skip=set(getattr(D, "ROUTING_SKIP", ())))
    # limpieza: quitar tramos/vias colgantes (no aportan conexion)
    for _ in range(10):
        board.BuildConnectivity()
        conn = board.GetConnectivity()
        dangling = [t for t in board.GetTracks() if conn.TestTrackEndpointDangling(t, False)]
        if not dangling:
            break
        for t in dangling:
            board.Remove(t)
    if D.LAYERS == 1:
        quita_cables_sobrantes(board)
        r.jumpers = cables_de_la_placa(board)      # incluye los cables pre-trazados
        label_jumpers(board, r.jumpers)
    if getattr(D, "CHAFLAN", 0):
        print("Esquinas de 90 grados achaflanadas: %d" % chaflanes(board, D.CHAFLAN))
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(pcb_path, board)
    write_project(D.nets())
    if D.LAYERS == 2:
        nv = sum(1 for t in board.GetTracks() if t.GetClass() == "PCB_VIA")
        print("Vias: %d   Fallidas: %d" % (nv, len(r.failed)))
        for f_ in r.failed:
            print("  FALLO", f_)
        stale = os.path.join(OUT, "puentes_alambre.csv")
        if os.path.exists(stale):
            os.remove(stale)
        return r
    # lista de puentes de alambre
    with open(os.path.join(OUT, "puentes_alambre.csv"), "w") as fh:
        fh.write("Puente;Red;X1(mm);Y1(mm);X2(mm);Y2(mm);Largo(mm)\n")
        for k, (n, xa, ya, xb, yb, L) in enumerate(r.jumpers, 1):
            fh.write("W%d;%s;%.2f;%.2f;%.2f;%.2f;%.1f\n" % (k, n, xa - 30, ya - 30, xb - 30, yb - 30, L))
    print("Puentes de alambre: %d   Fallidas: %d" % (len(r.jumpers), len(r.failed)))
    for f_ in r.failed:
        print("  FALLO", f_)
    return r


def write_bom(comps):
    groups = {}
    for c in comps:
        key = (c["value"], c["footprint"], c.get("mpn", c["value"]))
        groups.setdefault(key, []).append(c)
    rows = ["Cant;Referencias;Valor;Footprint;Parte sugerida;Descripcion"]
    for (val, fp, mpn), cs in sorted(groups.items(), key=lambda kv: kv[1][0]["ref"]):
        refs = ",".join(sorted((c["ref"] for c in cs), key=lambda r: (r.rstrip("0123456789"), int(re.sub(r"\D", "", r) or 0))))
        rows.append("%d;%s;%s;%s;%s;%s" % (len(cs), refs, val, fp, mpn, cs[0].get("desc", "")))
    open(os.path.join(OUT, "bom.csv"), "w", encoding="utf-8").write("\n".join(rows) + "\n")


def main():
    route = "--route" in sys.argv
    pcb_path = os.path.join(OUT, D.PROJECT + ".kicad_pcb")
    if os.path.exists(pcb_path) and not route and "--force" not in sys.argv:
        if "(segment" in open(pcb_path, encoding="utf-8").read():
            print("La PCB ya esta ruteada: no se sobrescribe. Usa --route para rehacer todo "
                  "o --force para regenerar sin rutear.")
            return
    os.makedirs(os.path.join(OUT, "rover.pretty"), exist_ok=True)
    comps = D.build()
    syms = custom_symbols()
    write_symbol_lib(syms)
    for name, txt in (("L298N_Module_Pins", footprint_l298n()),
                      (esp32_fp_name(), footprint_esp32()),
                      ("RPi5_HAT_Header_2x20", footprint_rpi()),
                      ("Servo_Header_1x03", footprint_servo())):
        open(os.path.join(OUT, "rover.pretty", name + ".kicad_mod"), "w").write(txt + "\n")
    write_tables()
    if getattr(D, "VARIANT", "") in ("cubiko", "traccion", "servos"):
        # esquematico jerarquico por bloques (esquematico.py)
        import esquematico
        global SHEETS
        SHEETS = esquematico.escribir(comps, syms, OUT, D.TITLE)
    else:
        write_schematic(comps, syms)
    write_bom(comps)
    netnames = D.nets()
    print("Componentes: %d  Redes: %d" % (len(comps), len(netnames)))
    build_pcb(comps, netnames, None, route)
    # SaveBoard sobrescribe el .kicad_pro: escribir el nuestro despues
    write_project(netnames)
    if route:
        route_board()
        if getattr(D, "ANTI_TIRAS", False):
            # relleno de los huecos de mas de 2 fresas (dejarian tiras sueltas al fresar)
            import subprocess
            subprocess.run([sys.executable, os.path.join(HERE, "anti_tiras.py")], check=True)
    print("OK ->", OUT)


if __name__ == "__main__":
    main()
