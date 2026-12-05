"""Rebuild web/lib/ausShapes.ts from Natural Earth admin-1 boundaries (public domain).

    pip install shapely
    curl -LO https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_1_states_provinces.geojson
    python scripts/build_map.py ne_10m_admin_1_states_provinces.geojson
"""
import json
import math
import sys
from pathlib import Path

from shapely import transform
from shapely.geometry import MultiPolygon, box, shape
from shapely.ops import unary_union

CODES = {"Western Australia": "WA", "Northern Territory": "NT", "South Australia": "SA", "Queensland": "QLD",
         "New South Wales": "NSW", "Jervis Bay Territory": "NSW", "Victoria": "VIC", "Tasmania": "TAS",
         "Australian Capital Territory": "ACT"}
K = math.cos(math.radians(27))   # equirectangular, true to scale at 27°S


def main(src: str) -> None:
    feats = [f for f in json.load(open(src))["features"] if f["properties"].get("adm0_a3") == "AUS"]
    clip = box(112, -44, 154, -9.5)   # mainland + Tasmania; drops remote islands
    groups: dict[str, list] = {}
    for f in feats:
        c = CODES.get(f["properties"]["name"])
        if c:
            groups.setdefault(c, []).append(shape(f["geometry"]).intersection(clip))
    shapes = {}
    for c, gs in groups.items():
        g = transform(unary_union(gs), lambda xy: xy * [K, -1])
        if isinstance(g, MultiPolygon):
            parts = [p for p in g.geoms if c == "ACT" or p.area > 0.02]
            g = MultiPolygon(parts) if len(parts) > 1 else parts[0]
        shapes[c] = g
    minx, miny, maxx, maxy = unary_union(list(shapes.values())).bounds
    s = 1000 / (maxx - minx)
    out = ["// Australian state and territory outlines, projected and simplified for an SVG map.",
           "// Source: Natural Earth admin-1 boundaries (public domain), naturalearthdata.com. Regenerate with scripts/build_map.py.",
           "export const MAP_W = 1000;", f"export const MAP_H = {round((maxy - miny) * s, 1)};",
           "export const SHAPES: Record<string, { d: string; cx: number; cy: number }> = {"]
    for c in ["WA", "NT", "SA", "QLD", "NSW", "VIC", "TAS", "ACT"]:
        g = shapes[c].simplify(0.02 if c == "ACT" else 0.05, preserve_topology=True)
        polys = g.geoms if isinstance(g, MultiPolygon) else [g]
        d = "".join("M" + "L".join(f"{(x - minx) * s:.1f},{(y - miny) * s:.1f}" for x, y in p.exterior.coords[:-1]) + "Z"
                    for p in polys)
        cen = shapes[c].centroid
        out.append(f'  {c}: {{ cx: {round((cen.x - minx) * s, 1)}, cy: {round((cen.y - miny) * s, 1)}, d: "{d}" }},')
    out.append("};")
    Path(__file__).resolve().parent.parent.joinpath("web/lib/ausShapes.ts").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
