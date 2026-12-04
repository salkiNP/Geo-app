#!/usr/bin/env python3
"""Makes one self-contained HTML file (all maps inlined) for testing without a server."""
import json, os, re, sys
root = os.path.join(os.path.dirname(__file__), "..")
html = open(os.path.join(root, "public", "index.html"), encoding="utf-8").read()
maps = {}
for fn in sorted(os.listdir(os.path.join(root, "public", "maps"))):
    maps[fn[:-5]] = json.load(open(os.path.join(root, "public", "maps", fn), encoding="utf-8"))
import base64
flags = {}
fdir = os.path.join(root, "public", "flags")
if os.path.isdir(fdir):
    for fn in sorted(os.listdir(fdir)):
        flags[fn[:-4]] = "data:image/svg+xml;base64," + base64.b64encode(open(os.path.join(fdir, fn), "rb").read()).decode()
html = re.sub(r'<link rel="(manifest|apple-touch-icon|icon)"[^>]*>\n?', "", html)
inject = "<script>window.GEO_PREVIEW=true;window.MAP_DATA=" + json.dumps(maps, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";window.FLAG_DATA=" + json.dumps(flags) + ";</script>\n"
html = html.replace("<script>\n\"use strict\";", inject + "<script>\n\"use strict\";", 1)
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(root, "preview.html")
open(out, "w", encoding="utf-8").write(html)
print(out, os.path.getsize(out) // 1024, "kB")
