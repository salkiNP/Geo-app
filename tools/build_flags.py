#!/usr/bin/env python3
"""Copies country flags from flag-icons (MIT, github.com/lipis/flag-icons) to public/flags/<ISO3>.svg.
Usage: python3 tools/build_flags.py <data-dir>   (data-dir holds ne/ and flag-icons/)"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from places import COUNTRIES
DATA = sys.argv[1] if len(sys.argv) > 1 else "../data"
OUT = os.path.join(os.path.dirname(__file__), "..", "public", "flags")
ne = json.load(open(os.path.join(DATA, "ne", "geojson", "ne_50m_admin_0_countries.geojson"), encoding="utf-8"))
a2 = {f["properties"]["ADM0_A3"]: (f["properties"]["ISO_A2_EH"] or f["properties"]["ISO_A2"]) for f in ne["features"]}
os.makedirs(OUT, exist_ok=True)
for iso in COUNTRIES:
    src = os.path.join(DATA, "flag-icons", "flags", "4x3", a2[iso].lower() + ".svg")
    svg = open(src, encoding="utf-8").read()
    svg = re.sub(r">\s+<", "><", svg).strip()
    open(os.path.join(OUT, iso + ".svg"), "w", encoding="utf-8").write(svg)
print(len(COUNTRIES), "flags")
