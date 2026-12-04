#!/usr/bin/env python3
"""Mete la app web (firmware/pi/web) dentro del firmware de la ESP32-A como arreglos gzip.
Uso: python3 tools/embed_web.py   ->  traction_ap/src/web_assets.h"""
import glob, gzip, os
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "..", "pi", "web")
js = glob.glob(os.path.join(WEB, "_expo", "static", "js", "web", "*.js"))[0]
files = [("index_html", os.path.join(WEB, "index.html")), ("app_js", js)]
out = ["// GENERADO por tools/embed_web.py - no editar", "#pragma once", "#include <stdint.h>", "#include <stddef.h>"]
for name, path in files:
    data = gzip.compress(open(path, "rb").read(), 9)
    out.append("static const uint8_t %s_gz[] = {" % name)
    for i in range(0, len(data), 24):
        out.append(",".join(str(b) for b in data[i:i + 24]) + ",")
    out.append("};\nstatic const size_t %s_gz_len = %d;" % (name, len(data)))
open(os.path.join(HERE, "..", "traction_ap", "src", "web_assets.h"), "w").write("\n".join(out) + "\n")
print("web_assets.h listo")
