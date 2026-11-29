# -*- coding: utf-8 -*-
"""
Tabla de conexiones en una imagen: Raspberry Pi 5, ESP32-A (traccion) y ESP32-B (servos).

Todo sale de rover_design.py (variantes traccion y servos), el mismo origen del esquematico y de
las tarjetas, y se coteja con firmware/common/rover_pins.h antes de dibujar.

Uso:  cd hardware/tools && python3 tabla_conexiones.py
Sale: hardware/tabla_conexiones.png (y .html)
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.join(HERE, "..")


def diseno(variante):
    code = ("import json, rover_design as D\n"
            "print('@@' + json.dumps(dict(comps=[dict(ref=c['ref'], value=c['value'], "
            "pins={str(k): n for k, n in c['pins'].items()}) for c in D.build()], ext=D.external_nodes(), "
            "left=D.ESP32_LEFT, right=D.ESP32_RIGHT, motors=D.MOTORS, servos=D.SERVOS, rpi=D.RPI_PINS)))")
    env = dict(os.environ, ROVER_VARIANT=variante)
    r = subprocess.run([sys.executable, "-c", code], cwd=HERE, env=env, capture_output=True, text=True)
    linea = [l for l in r.stdout.splitlines() if l.startswith("@@")]
    return json.loads(linea[0][2:])


def gpio(nombre):
    """'TX2/IO17' -> 'GPIO17'; 'VP/IO36' -> 'GPIO36'; 'VIN' -> 'VIN'."""
    m = re.search(r"IO(\d+)", nombre)
    return "GPIO%s" % m.group(1) if m else nombre


def corto(net):
    m = re.match(r"U\d_IN(\d)$", net)
    if m:
        return "IN" + m.group(1)
    m = re.match(r"ENC(\d)_A5V$", net)
    if m:
        return "A" + m.group(1)
    return {"MOTOR_EN": "EN", "PI_TXD2": "TXD2", "PI_RXD2": "RXD2", "PI_TXD4": "TXD4", "PI_RXD4": "RXD4",
            "VBAT_F": "+BAT", "SERVO_V": "+6V"}.get(net, net)


class Tarjeta:
    def __init__(self, v):
        d = diseno(v)
        self.d = d
        self.comp = {c["ref"]: c for c in d["comps"]}
        self.red = {}
        for c in d["comps"]:
            for p, n in c["pins"].items():
                if n:
                    self.red.setdefault(n, []).append((c["ref"], p))
        self.u1 = {net: pin for (_, pin, net) in d["ext"] if _ == "U1"}       # red -> pin de la Pi
        self.esp = next(r for r in self.comp if r.startswith("U") and len(self.comp[r]["pins"]) == 30)
        nombres = d["left"] + d["right"]
        self.nombre = {str(i + 1): n for i, n in enumerate(nombres)}

    def otros(self, net, sin):
        return [(r, p) for r, p in self.red.get(net, []) if r != sin]

    def por_resistencia(self, net):
        """Si la red llega a una resistencia de 2 patas, devuelve (ref, valor, red del otro lado)."""
        for r, p in self.red[net]:
            if r.startswith("R"):
                otra = [n for q, n in self.comp[r]["pins"].items() if q != p][0]
                return r, self.comp[r]["value"], otra
        return None

    def borna(self, net):
        """(ref, pin) de la borna o header que lleva esa red."""
        return [(r, p) for r, p in self.red.get(net, []) if r.startswith("J")]


def filas_pi(T, S):
    rpi = T.d["rpi"]
    out = [("2 y 4", "5V", "alimentación", "+ del step-down de 5 V", "Cable 18 AWG o más. TVS SA5.0A entre 5V y GND, con la banda al 5V.")]
    for B, tarjeta, espn in ((T, "tracción", "ESP32-A"), (S, "servos", "ESP32-B")):
        for net, pin in sorted(B.u1.items(), key=lambda kv: int(kv[1])):
            fn = rpi[pin] if pin in rpi else rpi[str(pin)]
            j = [(r, p) for r, p in B.borna(net) if r == "J9"]       # la borna PI de esa tarjeta
            jtxt = " y ".join("%s de %s, tornillo %s" % (r, tarjeta, corto(net)) for r, p in j)
            if net == "GND":
                out.append((pin, "GND", "GND", jtxt, "Referencia del UART de %s%s." % (espn, " y − del step-down" if tarjeta == "tracción" else "")))
                continue
            # del otro lado de la resistencia en serie esta el pin de la ESP32
            r, val, otra = B.por_resistencia(net)
            pe = [p for rr, p in B.red[otra] if rr == B.esp][0]
            sentido = "sale de la Pi" if "TXD" in net else "entra a la Pi"
            out.append((pin, fn.replace("/", " = "), corto(net), jtxt,
                        "%s → %s de %s → %s pin %s (%s, %s de la ESP32)" % (sentido, r, val, espn, pe, gpio(B.nombre[pe]),
                                                                           "RX" if "TXD" in net else "TX")))
    return sorted(out, key=lambda f: int(re.match(r"\d+", f[0]).group()))


def filas_esp(B, variante):
    motors, servos = B.d["motors"], B.d["servos"]
    out = []
    pins = B.comp[B.esp]["pins"]
    for p in sorted(pins, key=int):
        net = pins[p]
        nom = B.nombre[p]
        if not net:
            continue
        m = re.match(r"U(\d)_IN(\d)$", net)
        if m:
            k, j = int(m.group(1)), int(m.group(2))
            (jr, jp), = B.borna(net)
            lado = "A" if j <= 2 else "B"
            mot = 2 * (k - 4) + (1 if j <= 2 else 2)
            out.append((p, gpio(nom), "IN%d del L298N #%d" % (j, k - 3), "%s, tornillo IN%d" % (jr, j),
                        "motor %s = M%d (%s)" % (lado, mot, motors[str(mot)]), "sal"))
            continue
        m = re.match(r"ENC(\d)_A$", net)
        if m:
            e = int(m.group(1))
            rs = sorted((r for r, _ in B.red[net] if r.startswith("R")), key=lambda r: int(r[1:]))
            r10 = next(r for r in rs if B.comp[r]["value"] == "10k")
            r20 = next(r for r in rs if B.comp[r]["value"] == "20k")
            (jr, jp), = B.borna("ENC%d_A5V" % e)
            out.append((p, gpio(nom), "canal A del encoder M%d" % e, "%s, tornillo A%d" % (jr, e),
                        "%s; baja de 5 V a 3.3 V con %s (10k) y %s (20k)" % (motors[str(e)], r10, r20), "ent"))
            continue
        m = re.match(r"SERVO(\d)$", net)
        if m:
            n = int(m.group(1))
            (jr, jp), = B.borna(net)
            out.append((p, gpio(nom), "señal del servo %d" % n, "%s (S%d), pin SIG" % (jr, n), servos[str(n)][1].replace("Direccion", "Dirección").replace("muneca", "muñeca"), "sal"))
            continue
        if net == "MOTOR_EN":
            js = sorted(r for r, _ in B.borna(net))
            out.append((p, gpio(nom), "habilita los 6 motores", "tornillo EN de %s" % ", ".join(js),
                        "va a ENA y ENB de cada L298N (cable en Y); R21 de 10k a GND los deja apagados al arrancar", "sal"))
            continue
        if net.startswith("ESP") and net.endswith(("_TX", "_RX")):
            r, val, otra = B.por_resistencia(net)
            (jr, jp), = B.borna(otra)
            pi = B.u1[otra]
            es_tx = net.endswith("_TX")
            out.append((p, gpio(nom), "UART %s (hacia la Pi)" % ("TX" if es_tx else "RX"), "%s de %s → %s, tornillo %s" % (r, val, jr, corto(otra)),
                        "Raspberry Pi pin %s (%s)" % (pi, B.d["rpi"][str(pi)].replace("/", " = ")), "sal" if es_tx else "ent"))
            continue
        if net == "VBAT_SENSE":
            rs = sorted((r for r, _ in B.red[net] if r.startswith("R")), key=lambda r: int(r[1:]))
            alto = next(r for r in rs if "GND" not in B.comp[r]["pins"].values())
            bajo = next(r for r in rs if "GND" in B.comp[r]["pins"].values())
            (jr, jp), = B.borna("VBAT_F")
            out.append((p, gpio(nom), "voltaje de la batería (ADC)", "%s, tornillo +BAT" % jr,
                        "divisor %s (%s) y %s (%s): 12.6 V llegan como 2.68 V" % (alto, B.comp[alto]["value"], bajo, B.comp[bajo]["value"]), "ent"))
            continue
        if net.startswith("VIN"):
            d = next(r for r, _ in B.red[net] if r.startswith("D"))
            jr = next(r for r, _ in B.borna("+5V") if r == "J5")     # la entrada de 5 V de la tarjeta
            assert "+5V" in B.comp[d]["pins"].values()
            out.append((p, "VIN", "alimentación 5 V", "%s (1N5819) ← %s, tornillo +5V" % (d, jr), "del step-down de 5 V", "pow"))
            continue
        if net == "GND":
            out.append((p, "GND", "GND", "GND de la tarjeta", "", "gnd"))
            continue
        out.append((p, gpio(nom), net, "", "", "sal"))
    libres = [gpio(B.nombre[p]) for p in sorted(pins, key=int) if not pins[p]]
    return out, libres


def coteja_firmware(T, S):
    """Compara los GPIO de la tabla con firmware/common/rover_pins.h."""
    txt = open(os.path.join(HW, "..", "firmware", "common", "rover_pins.h")).read()
    a, b = txt.split("ROVER_ESP32_B", 1)[0], txt.split("ROVER_ESP32_B", 1)[1]
    err = []

    def g(B, net):
        p = [q for q, n in B.comp[B.esp]["pins"].items() if n == net][0]
        return int(re.search(r"IO(\d+)", B.nombre[p]).group(1))

    for m, ina, inb in re.findall(r"#define PIN_M(\d) \{(\d+), (\d+)\}", a):
        m = int(m)
        k = 4 + (m - 1) // 2
        j = 1 if m % 2 else 3
        if (g(T, "U%d_IN%d" % (k, j)), g(T, "U%d_IN%d" % (k, j + 1))) != (int(ina), int(inb)):
            err.append("M%d" % m)
    for e, pin in re.findall(r"#define PIN_ENC(\d)_A (\d+)", a):
        if g(T, "ENC%s_A" % e) != int(pin):
            err.append("ENC" + e)
    if g(T, "MOTOR_EN") != int(re.search(r"#define PIN_MOTOR_EN (\d+)", a).group(1)):
        err.append("MOTOR_EN")
    for B, t, pre in ((T, a, "ESPA"), (S, b, "ESPB")):
        if g(B, pre + "_RX") != int(re.search(r"#define PIN_UART_RX (\d+)", t).group(1)):
            err.append(pre + "_RX")
        if g(B, pre + "_TX") != int(re.search(r"#define PIN_UART_TX (\d+)", t).group(1)):
            err.append(pre + "_TX")
    for n, pin in re.findall(r"#define PIN_SERVO(\d) (\d+)", b):
        if g(S, "SERVO" + n) != int(pin):
            err.append("SERVO" + n)
    if g(S, "VBAT_SENSE") != int(re.search(r"#define PIN_VBAT_SENSE (\d+)", b).group(1)):
        err.append("VBAT_SENSE")
    return err


CSS = """
:root{--ink:#1f2328;--mute:#5b6573;--line:#d8dee4;--head:#f3f5f7}
*{box-sizing:border-box}body{margin:0;background:#fff;color:var(--ink);font-family:Inter,"DejaVu Sans",sans-serif;font-size:15px;line-height:1.35}
.page{width:1760px;padding:32px 36px 26px}
td.r{color:var(--mute);font-size:13.5px;width:34%}
h1{font-size:30px;margin:0 0 4px;letter-spacing:-.3px}.sub{color:var(--mute);margin:0 0 20px;font-size:15.5px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}
.card{border:1px solid var(--line);border-radius:10px;overflow:hidden;margin-bottom:20px}
.card h2{margin:0;padding:10px 14px;font-size:18px;color:#fff}.card h2 small{font-weight:500;opacity:.92;font-size:13.5px;margin-left:8px}
table{width:100%;border-collapse:collapse}td,th{padding:6px 12px;text-align:left;vertical-align:top;border-top:1px solid var(--line)}
th{background:var(--head);font-size:12px;text-transform:uppercase;letter-spacing:.4px;color:var(--mute);border-top:none}
td.p{font-weight:700;text-align:center;white-space:nowrap;font-variant-numeric:tabular-nums}th.p{text-align:center}
td.g{font-weight:700;white-space:nowrap}td.n{color:var(--mute);font-size:13.5px}
.pi{background:#ad1457}.a{background:#1565c0}.b{background:#2e7d32}
.tag{display:inline-block;border-radius:5px;padding:0 6px;font-size:11.5px;font-weight:700;margin-left:6px;vertical-align:1px}
.sal{background:#e3f2fd;color:#0d47a1}.ent{background:#f3e5f5;color:#6a1b9a}.pow{background:#fce4ec;color:#ad1457}.gnd{background:#eceff1;color:#263238}
.foot{color:var(--mute);font-size:13.5px;padding:9px 14px;border-top:1px solid var(--line);background:#fbfcfd}
code{font-family:"DejaVu Sans Mono",monospace;font-size:13px;background:#eef1f4;border-radius:4px;padding:1px 5px}
"""
TAG = {"sal": "salida", "ent": "entrada", "pow": "5 V", "gnd": "GND"}


def tabla_esp(titulo, sub, clase, filas, libres, nota):
    h = ['<div class="card"><h2 class="%s">%s <small>%s</small></h2><table>' % (clase, titulo, sub),
         '<tr><th class="p">Pin</th><th>GPIO</th><th>Qué es</th><th>Va a (en la tarjeta)</th><th>Destino final</th></tr>']
    for p, gp, que, va, fin, tipo in filas:
        h.append('<tr><td class="p">%s</td><td class="g">%s<span class="tag %s">%s</span></td><td>%s</td><td>%s</td><td class="n">%s</td></tr>'
                 % (p, gp, tipo, TAG[tipo], que, va, fin))
    h.append('</table><div class="foot">Libres (sin conectar): %s. %s</div></div>' % (", ".join(libres), nota))
    return "\n".join(h)


def main():
    T, S = Tarjeta("traccion"), Tarjeta("servos")
    err = coteja_firmware(T, S)
    print("firmware/common/rover_pins.h:", "coincide" if not err else "DIFERENCIAS %s" % err)
    if err:
        sys.exit(1)
    fa, la = filas_esp(T, "traccion")
    fb, lb = filas_esp(S, "servos")
    fp = filas_pi(T, S)
    h = ['<!doctype html><html lang="es"><head><meta charset="utf-8"><style>%s</style></head><body><div class="page">' % CSS,
         "<h1>Rover: tabla de conexiones de la Raspberry Pi y de las dos ESP32</h1>",
         '<p class="sub">Los números de pin de las ESP32 son los del módulo DevKit V1 de 30 pines (1 a 15 de un lado, 16 a 30 del otro). '
         "Los de la Raspberry Pi son los pines físicos del conector de 40. Sale del mismo diseño que el esquemático y coincide con el firmware.</p>",
         '<div class="cols"><div>',
         '<div class="card"><h2 class="pi">Raspberry Pi 5 <small>por su HAT de bornas · 2 UART a 115200 baudios, 3.3 V</small></h2><table>',
         '<tr><th class="p">Pin</th><th>Función</th><th>Señal</th><th>Va a</th><th>Recorrido</th></tr>']
    for pin, fn, sen, va, nota in fp:
        h.append('<tr><td class="p">%s</td><td class="g">%s</td><td>%s</td><td>%s</td><td class="r">%s</td></tr>' % (pin, fn, sen, va, nota))
    h.append('</table><div class="foot">En <code>/boot/firmware/config.txt</code>: <code>dtoverlay=uart2-pi5</code> (ESP32-A, <code>/dev/ttyAMA2</code>) y '
             '<code>dtoverlay=uart4-pi5</code> (ESP32-B, <code>/dev/ttyAMA4</code>). El TX de un lado va al RX del otro; cada línea lleva 1k en serie en la tarjeta. '
             "La Pi no alimenta a las ESP32: cada tarjeta recibe sus 5 V del step-down por J5.</div></div>")
    h.append(tabla_esp("ESP32-B · tarjeta de servos", "U3 · 8 servos, batería y UART4", "b", fb, lb,
                       "Los servos se alimentan de J6 (6 V), no de la ESP32. GPIO2 también enciende el LED azul del módulo."))
    h.append("</div><div>")
    h.append(tabla_esp("ESP32-A · tarjeta de tracción", "U2 · 3 L298N, 6 encoders y UART2", "a", fa, la,
                       "GPIO12 debe quedar libre (en HIGH al encender no arranca). GPIO1 es el TX0 del USB: no uses Serial.print() con los motores conectados."))
    h.append("</div></div></div></body></html>")
    html = os.path.join(HW, "tabla_conexiones.html")
    open(html, "w").write("\n".join(h))
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          "const p=await b.newPage({viewport:{width:1760,height:900},deviceScaleFactor:2});"
          "await p.goto('file://'+process.argv[1]);await p.waitForTimeout(400);"
          "const el=await p.$('.page');await el.screenshot({path:process.argv[2]});await b.close();})();")
    png = html[:-5] + ".png"
    subprocess.run(["node", "-e", js, os.path.abspath(html), os.path.abspath(png)], check=True)
    print("OK ->", png, "| filas: Pi %d, ESP32-A %d, ESP32-B %d" % (len(fp), len(fa), len(fb)))


if __name__ == "__main__":
    main()
