#!/usr/bin/env python3
"""Builds the map files in public/maps/ from Natural Earth and Lantmäteriet data.

Usage: python3 tools/build_maps.py <data-dir>
<data-dir> must contain:
  ne/geojson/ne_50m_admin_0_countries.geojson, ne_10m_lakes.geojson, ne_50m_geography_marine_polys.geojson,
  ne/geojson/ne_50m_land.geojson, ne/geojson/ne_10m_populated_places_simple.geojson
  svenska-landskap/svenska-landskap-klippt.geo.json
"""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from places import *

DATA = sys.argv[1] if len(sys.argv) > 1 else "../data"
OUT = os.path.join(os.path.dirname(__file__), "..", "public", "maps")
NE = os.path.join(DATA, "ne", "geojson")
load = lambda p: json.load(open(p, encoding="utf-8"))

countries = load(os.path.join(NE, "ne_50m_admin_0_countries.geojson"))["features"]
lakes10 = load(os.path.join(NE, "ne_10m_lakes.geojson"))["features"]
marine = load(os.path.join(NE, "ne_50m_geography_marine_polys.geojson"))["features"]
land50 = load(os.path.join(NE, "ne_50m_land.geojson"))["features"]
places = load(os.path.join(NE, "ne_10m_populated_places_simple.geojson"))["features"]
landskap = load(os.path.join(DATA, "svenska-landskap", "svenska-landskap-klippt.geo.json"))["features"]

def polys(geom):
    if geom["type"] == "Polygon": return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon": return geom["coordinates"]
    return []

# ---------- projections ----------
def laea(lon0, lat0):
    l0, p0 = math.radians(lon0), math.radians(lat0)
    def f(lon, lat):
        l, p = math.radians(lon), math.radians(lat)
        c = math.sin(p0) * math.sin(p) + math.cos(p0) * math.cos(p) * math.cos(l - l0)
        if c < -0.97: return None
        k = math.sqrt(2 / (1 + c))
        return (k * math.cos(p) * math.sin(l - l0), k * (math.cos(p0) * math.sin(p) - math.sin(p0) * math.cos(p) * math.cos(l - l0)))
    return f

def natural_earth(lon, lat):
    l, p = math.radians(lon), math.radians(lat)
    p2 = p * p; p4 = p2 * p2
    x = l * (0.8707 - 0.131979 * p2 + p4 * (-0.013791 + p4 * (0.003971 * p2 - 0.001529 * p4)))
    y = p * (1.007226 + p2 * (0.015085 + p4 * (-0.044475 + 0.028874 * p2 - 0.005916 * p4)))
    return (x, y)

# ---------- geometry helpers ----------
def dp(pts, tol):
    """Douglas-Peucker for an open polyline."""
    if len(pts) < 3: return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    t2 = tol * tol
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]; bx, by = pts[b]
        dx, dy = bx - ax, by - ay; L = dx * dx + dy * dy
        best, bi = -1, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            if L == 0: d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
                d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d > best: best, bi = d, i
        if best > t2:
            keep[bi] = True; stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]

def simplify_ring(r, tol):
    if len(r) < 4: return r
    # split the closed ring at its farthest point so both halves keep their shape
    far = max(range(len(r)), key=lambda i: (r[i][0] - r[0][0]) ** 2 + (r[i][1] - r[0][1]) ** 2)
    a = dp(r[:far + 1], tol); b = dp(r[far:], tol)
    return a[:-1] + b

def clip(ring, x0, y0, x1, y1):
    """Sutherland-Hodgman clip of a closed ring to a rectangle."""
    def edge(pts, inside, inter):
        out = []
        for i in range(len(pts)):
            cur, prev = pts[i], pts[i - 1]
            if inside(cur):
                if not inside(prev): out.append(inter(prev, cur))
                out.append(cur)
            elif inside(prev): out.append(inter(prev, cur))
        return out
    def ix(x): return lambda p, q: (x, p[1] + (q[1] - p[1]) * (x - p[0]) / (q[0] - p[0]))
    def iy(y): return lambda p, q: (p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]), y)
    pts = ring
    for inside, inter in ((lambda p: p[0] >= x0, ix(x0)), (lambda p: p[0] <= x1, ix(x1)),
                          (lambda p: p[1] >= y0, iy(y0)), (lambda p: p[1] <= y1, iy(y1))):
        if not pts: break
        pts = edge(pts, inside, inter)
    return pts

def path(rings):
    out = []
    for r in rings:
        if len(r) < 3: continue
        q = [(round(x, 1), round(y, 1)) for x, y in r]
        s = f"M{q[0][0]:g} {q[0][1]:g}"
        px, py = q[0]; parts = []
        for x, y in q[1:]:
            dx, dy = round(x - px, 1), round(y - py, 1)
            if dx == 0 and dy == 0: continue
            parts.append(f"{dx:g} {dy:g}".replace(" -", "-")); px, py = x, y
        if len(parts) < 2: continue
        out.append(s + "l" + " ".join(parts) + "z")
    return "".join(out)

def area(r):
    return abs(sum(r[i - 1][0] * r[i][1] - r[i][0] * r[i - 1][1] for i in range(len(r)))) / 2

class Map:
    def __init__(self, mid, proj, window, size=1000, tol=0.35, wrap=None):
        self.id, self.proj, self.tol, self.wrap = mid, proj, tol, wrap
        # window = (lon0, lat0, lon1, lat1): view = projected bbox of the window outline
        lo0, la0, lo1, la1 = window
        pts = []
        for i in range(41):
            for lon, lat in ((lo0 + (lo1 - lo0) * i / 40, la0), (lo0 + (lo1 - lo0) * i / 40, la1),
                             (lo0, la0 + (la1 - la0) * i / 40), (lo1, la0 + (la1 - la0) * i / 40)):
                p = proj(lon, lat)
                if p: pts.append(p)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self.x0, self.x1, self.y0, self.y1 = min(xs), max(xs), min(ys), max(ys)
        self.s = size / max(self.x1 - self.x0, self.y1 - self.y0)
        self.w = round((self.x1 - self.x0) * self.s); self.h = round((self.y1 - self.y0) * self.s)
        self.pieces, self.items, self.bg, self.water = {}, {}, [], []
        self.m = 0.06 * size

    def pt(self, lon, lat):
        if self.wrap is not None and lon < self.wrap: lon += 360
        p = self.proj(lon, lat)
        if p is None: return None
        return ((p[0] - self.x0) * self.s, (self.y1 - p[1]) * self.s)

    def rings(self, geom, min_area=0.3, tol=None):
        out = []
        for poly in polys(geom):
            for k, ring in enumerate(poly):
                r = [self.pt(lon, lat) for lon, lat in ring]
                if any(p is None for p in r): continue
                r = clip(r, -self.m, -self.m, self.w + self.m, self.h + self.m)
                if len(r) < 3: continue
                r = simplify_ring(r, tol or self.tol)
                if len(r) < 3 or area(r) < min_area: continue
                out.append(r)
        return out

    def add_piece(self, pid, geoms, min_area=0.3):
        rings = []
        for g in geoms: rings += self.rings(g, min_area)
        if not rings:  # keep at least the biggest ring of tiny places
            for g in geoms: rings += self.rings(g, 0)
            rings = sorted(rings, key=area)[-1:]
        if rings:
            self.pieces[pid] = rings
        return bool(rings)

    def bbox(self, pids):
        pts = [p for pid in pids for r in self.pieces.get(pid, []) for p in r]
        if not pts: return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    def centroid(self, pids):
        best = max((r for pid in pids for r in self.pieces.get(pid, [])), key=area, default=None)
        if not best: return None
        a = 0; cx = cy = 0
        for i in range(len(best)):
            x0, y0 = best[i - 1]; x1, y1 = best[i]
            f = x0 * y1 - x1 * y0; a += f; cx += (x0 + x1) * f; cy += (y0 + y1) * f
        if abs(a) < 1e-9: return best[0]
        return (cx / (3 * a), cy / (3 * a))

    def in_view(self, x, y, pad=0):
        return -pad <= x <= self.w + pad and -pad <= y <= self.h + pad

    def save(self):
        data = {"id": self.id, "w": self.w, "h": self.h,
                "bg": path(self.bg), "water": path(self.water),
                "pieces": {k: path(v) for k, v in self.pieces.items()},
                "items": self.items}
        os.makedirs(OUT, exist_ok=True)
        fn = os.path.join(OUT, self.id + ".json")
        with open(fn, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        n = sum(len(v) for v in self.items.values())
        print(f"{self.id}: {self.w}x{self.h}, {len(self.pieces)} pieces, {n} items, {os.path.getsize(fn)//1024} kB")

def inside(m, pids, pt):
    x, y = pt; hit = False
    for pid in pids:
        for r in m.pieces.get(pid, []):
            for i in range(len(r)):
                (x1, y1), (x2, y2) = r[i - 1], r[i]
                if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: hit = not hit
    return hit

def r1(p): return [round(p[0], 1), round(p[1], 1)]

def item(m, iid, name, pids, alt=(), marker=None, **extra):
    it = {"id": iid, "name": name, "p": pids}
    if alt: it["alt"] = list(alt)
    bb = m.bbox(pids)
    c = marker if marker and inside(m, pids, marker) else m.centroid(pids)
    if c: it["c"] = r1(c)
    if bb:
        it["bb"] = [round(v, 1) for v in bb]
        tot = sum(area(r) for pid in pids for r in m.pieces.get(pid, []))
        if max(bb[2] - bb[0], bb[3] - bb[1]) < 0.016 * max(m.w, m.h) or tot < 40:
            it["dot"] = 1  # too small to see or tap: the app shows a marker
    it.update(extra)
    return it

# ---------- country lookup ----------
by_a3 = {}
for f in countries: by_a3[f["properties"]["ADM0_A3"]] = f
merged_into = {}
for src, dst in MERGE.items(): merged_into.setdefault(dst, []).append(src)

def capital_xy(iso, en):
    manual = {"BDI": (29.93, -3.43), "NRU": (166.92, -0.55), "PLW": (134.62, 7.50)}
    if iso in manual: return manual[iso]
    if not en: return None
    for f in places:
        p = f["properties"]
        if p["name"] == en and "capital" in (p["featurecla"] or ""):
            return (p["longitude"], p["latitude"])
    for f in places:
        p = f["properties"]
        if p["name"] == en or p["nameascii"] == en:
            return (p["longitude"], p["latitude"])
    print("  ! capital not found", iso, en)
    return None

def lake_geoms(ne_names):
    out = []
    for n in ne_names:
        if n.startswith("@"):
            out += [f["geometry"] for f in marine if f["properties"]["name"] == n[1:]]
        else:
            out += [f["geometry"] for f in lakes10 if f["properties"]["name"] == n]
    if not out: print("  ! lake not found", ne_names)
    return out

def continent_map(mid, center, window, wrap=None):
    m = Map(mid, laea(*center), window, wrap=wrap)
    mine = [iso for iso, v in COUNTRIES.items() if v[0] == mid]
    taken = set(mine) | {s for d in mine for s in merged_into.get(d, [])}
    # context: every other country that shows up in the view
    for f in countries:
        a3 = f["properties"]["ADM0_A3"]
        if a3 in taken: continue
        m.bg += m.rings(f["geometry"], 0.5)
    lst = []
    for iso in mine:
        f = by_a3[iso]
        pids = [iso]
        m.add_piece(iso, [f["geometry"]])
        for src in merged_into.get(iso, []):
            if m.add_piece(src, [by_a3[src]["geometry"]]): pids.append(src)
        p = f["properties"]
        name = NAME_FIX.get(iso, p["NAME_SV"])
        lab = m.pt(p["LABEL_X"], p["LABEL_Y"])
        _, cap, cap_en, cap_alt = COUNTRIES[iso]
        extra = {}
        if cap:
            xy = capital_xy(iso, cap_en)
            extra["cap"] = {"name": cap}
            if cap_alt: extra["cap"]["alt"] = cap_alt
            if xy:
                q = m.pt(*xy)
                if q: extra["cap"]["x"], extra["cap"]["y"] = round(q[0], 1), round(q[1], 1)
            if iso in CAP_NOTE: extra["cap"]["note"] = CAP_NOTE[iso]
        lst.append(item(m, iso, name, pids, NAME_ALT.get(iso, []), marker=lab, **extra))
    m.items["lander"] = sorted(lst, key=lambda i: i["name"])
    # lakes are part of the background here; the quiz is about the seas around the continent
    for lid, name, ne_names, maps, alt in LAKES:
        if mid in maps:
            for g in lake_geoms(ne_names): m.water += m.rings(g, 0.05)
    defs = {sid: (name, ne, alt) for sid, name, ne, alt in SEAS + EXTRA_SEAS}
    for oid, name, ne, alt in OCEANS: defs[oid] = (name, ne, alt)   # only the open ocean itself here
    hv = []
    for sid in CONT_SEAS[mid]:
        name, ne_names, alt = defs[sid]
        pids = []
        for n in ne_names:
            fs = [f for f in marine if f["properties"]["name"] == n]
            if not fs: print("  ! sea missing", n); continue
            pid = "M:" + n
            if pid in m.pieces or m.add_piece(pid, [f["geometry"] for f in fs], 0.2): pids.append(pid)
        if not pids: print("  ! sea outside map", mid, name); continue
        it = item(m, sid, name, pids, alt)
        it.pop("dot", None)
        if not m.in_view(*it["c"]):   # centre of a huge ocean can fall outside the view
            bb = it["bb"]; it["c"] = [round(max(20, min(m.w - 20, (bb[0] + bb[2]) / 2)), 1), round(max(20, min(m.h - 20, (bb[1] + bb[3]) / 2)), 1)]
        hv.append(it)
    m.items["hav"] = hv
    m.save()

def sweden_map():
    m = Map("sverige", laea(16.5, 62.5), (10.6, 55.1, 24.4, 69.2), tol=0.3)
    for a3 in ("NOR", "FIN", "DNK", "EST", "LVA", "LTU", "RUS", "POL", "DEU"):
        m.bg += m.rings(by_a3[a3]["geometry"], 0.5)
    # Åland belongs to Finland
    m.bg += m.rings(by_a3["ALD"]["geometry"], 0.2)
    ls = []
    for f in landskap:
        name = f["properties"]["landskap"]
        pid = "P:" + name
        m.add_piece(pid, [f["geometry"]], 0.15)
        ls.append(item(m, name, name, [pid], landsdel=f["properties"]["landsdel"]))
    m.items["landskap"] = sorted(ls, key=lambda i: i["name"])
    # lakes: all NE lakes in the view are background water; the known ones become items
    used = set()
    lk = []
    def cen(f):
        xs, ys = [], []
        for poly in polys(f["geometry"]):
            for lon, lat in poly[0]: xs.append(lon); ys.append(lat)
        return sum(xs) / len(xs), sum(ys) / len(ys)
    swe_lakes = [f for f in lakes10 if 10.5 < cen(f)[0] < 24.5 and 55 < cen(f)[1] < 69.5]
    for lid, name, key in SWE_LAKES:
        if isinstance(key, str): fs = [f for f in swe_lakes if f["properties"]["name"] == key]
        else: fs = [min(swe_lakes, key=lambda f: (cen(f)[0] - key[0]) ** 2 + (cen(f)[1] - key[1]) ** 2)]
        if not fs: print("  ! swedish lake missing", name); continue
        for f in fs: used.add(id(f))
        if m.add_piece("L:" + lid, [f["geometry"] for f in fs], 0.05):
            lk.append(item(m, lid, name, ["L:" + lid]))
    for f in swe_lakes:
        if id(f) not in used: m.water += m.rings(f["geometry"], 0.4)
    m.items["sjoar"] = lk
    cs = []
    for name, lat, lon, tier in CITIES:
        x, y = m.pt(lon, lat)
        cs.append({"id": name, "name": name, "x": round(x, 1), "y": round(y, 1), "tier": tier})
    m.items["stader"] = cs
    m.save()

CONTINENTS = [
  ("europa", "Europa", []), ("asien", "Asien", []), ("afrika", "Afrika", []),
  ("nordamerika", "Nordamerika", []), ("sydamerika", "Sydamerika", []),
  ("oceanien", "Oceanien", ["Australien", "Australien och Oceanien"]), ("antarktis", "Antarktis", ["Antarktica"]),
]
NE_CONT = {"Europe": "europa", "Asia": "asien", "Africa": "afrika", "North America": "nordamerika",
           "South America": "sydamerika", "Oceania": "oceanien", "Antarctica": "antarktis"}

def clip_lon(geom, lo, hi):
    """Cut a polygon to a band of longitudes (used to split Russia at the Ural mountains)."""
    out = []
    for poly in polys(geom):
        ring = clip(poly[0], lo, -90, hi, 90)
        if len(ring) >= 3: out.append([ring + [ring[0]]])
    return {"type": "MultiPolygon", "coordinates": out}

def world_map():
    m = Map("varlden", natural_earth, (-180, -85, 180, 85), tol=0.5)
    # oceans (sea polygons lie under the land)
    names = {}
    for f in marine:
        p = f["properties"]
        if p["featurecla"] in ("river", "reef"): continue
        n = p["name"]; k = names.get(n, 0); names[n] = k + 1
        pid = "M:" + n + (f"#{k}" if k else "")
        m.add_piece(pid, [f["geometry"]], 0.2)
    def pids_for(nm):
        return [pid for pid in m.pieces if pid == "M:" + nm or pid.startswith("M:" + nm + "#")]
    oc = []
    for oid, name, ne_names, alt in OCEANS:
        core = [pid for n in ne_names for pid in pids_for(n)]
        extra = [pid for n in OCEAN_OF.get(oid, []) for pid in pids_for(n)]
        oc.append(item(m, oid, name, core + extra, alt))
    m.items["oceaner"] = oc
    # continents: every country joined into its continent; Russia is split at 60° E (the Urals)
    geoms = {c: [] for c, _, _ in CONTINENTS}
    for f in countries:
        p = f["properties"]; a3 = p["ADM0_A3"]
        if a3 == "RUS":
            geoms["europa"].append(clip_lon(f["geometry"], -180, 60))
            geoms["asien"].append(clip_lon(f["geometry"], 60, 180))
            continue
        c = COUNTRIES[a3][0] if a3 in COUNTRIES else NE_CONT.get(p["CONTINENT"])
        if a3 in MERGE: c = COUNTRIES[MERGE[a3]][0]
        if c: geoms[c].append(f["geometry"])
    ks = []
    for cid, name, alt in CONTINENTS:
        pid = "K:" + cid
        m.add_piece(pid, geoms[cid], 0.4)
        it = item(m, cid, name, [pid], alt); it.pop("dot", None)
        ks.append(it)
    m.items["kontinenter"] = ks
    # coastline drawn on top
    for f in land50: m.water += m.rings(f["geometry"], 0.6)
    m.save()

if __name__ == "__main__":
    sweden_map()
    continent_map("europa", (15, 52), (-25, 34, 45, 71.5))
    continent_map("asien", (90, 35), (26, -11, 150, 56))
    continent_map("afrika", (18, 2), (-26, -36, 58, 38))
    continent_map("nordamerika", (-92, 45), (-170, 7, -15, 83), wrap=None)
    continent_map("sydamerika", (-60, -22), (-93, -56, -30, 13))
    continent_map("oceanien", (165, -12), (110, -48, 210, 15), wrap=-30)
    world_map()
