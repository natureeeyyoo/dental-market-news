"""실적 발표 일정 지도 바탕(나라 경계선)을 assets/map-base.json으로 만든다. 한 번만 돌리면 된다.

자료: Natural Earth 1:110m 나라 경계(공공 영역). geopandas 0.14.4 배포본에 들어 있는
naturalearth_lowres.shp 를 pyshp로 읽는다.
  pip download geopandas==0.14.4 --no-deps  →  휠 압축을 풀어 .shp 경로를 넘긴다
  python scripts/build_map_base.py <naturalearth_lowres.shp>

좌표: 단순 등장방형 투영. x = (경도 - 왼쪽 경도) * cos(가운데 위도), y = (위쪽 위도 - 위도),
틀 너비가 1000이 되게 늘린다. 핀 위치도 같은 식(earnings.project)으로 계산한다.
"""
import json
import math
import os
import sys

FRAMES = {
    # 미국 본토 중심(캐나다 남부·멕시코 북부 포함)
    "na": {"bbox": [-126.0, 23.0, -64.0, 50.5], "countries": ["United States of America", "Canada", "Mexico", "Cuba", "Bahamas"]},
    # 스위스 바젤 주변
    "eu": {"bbox": [3.5, 44.5, 15.5, 50.5], "countries": ["Switzerland", "France", "Germany", "Italy", "Austria", "Luxembourg", "Belgium"]},
}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "map-base.json")


def frame_meta(bbox):
    lon0, lat0, lon1, lat1 = bbox
    k = math.cos(math.radians((lat0 + lat1) / 2))
    s = 1000 / ((lon1 - lon0) * k)
    return {"bbox": bbox, "k": k, "s": s, "w": 1000, "h": round((lat1 - lat0) * s, 1)}


def project(meta, lon, lat):
    lon0, _, _, lat1 = meta["bbox"]
    return (lon - lon0) * meta["k"] * meta["s"], (lat1 - lat) * meta["s"]


def clip(ring, w, h):
    """Sutherland–Hodgman: 다각형을 틀(0..w, 0..h) 안으로 자른다."""
    edges = [(lambda p: p[0] >= 0, lambda a, b: _ix(a, b, 0, None)),
             (lambda p: p[0] <= w, lambda a, b: _ix(a, b, w, None)),
             (lambda p: p[1] >= 0, lambda a, b: _ix(a, b, None, 0)),
             (lambda p: p[1] <= h, lambda a, b: _ix(a, b, None, h))]
    out = ring
    for inside, cut in edges:
        src, out = out, []
        for i, cur in enumerate(src):
            prev = src[i - 1]
            if inside(cur):
                if not inside(prev):
                    out.append(cut(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cut(prev, cur))
        if not out:
            break
    return out


def _ix(a, b, x, y):
    if x is not None:
        t = (x - a[0]) / (b[0] - a[0])
        return (x, a[1] + t * (b[1] - a[1]))
    t = (y - a[1]) / (b[1] - a[1])
    return (a[0] + t * (b[0] - a[0]), y)


def main(shp):
    import shapefile  # pyshp

    r = shapefile.Reader(shp, encoding="latin-1")
    names = [f[0] for f in r.fields[1:]]
    ni = names.index("name")
    out = {"source": "Natural Earth 1:110m Admin 0 – Countries (public domain)", "frames": {}}
    for key, cfg in FRAMES.items():
        meta = frame_meta(cfg["bbox"])
        lon0, lat0, lon1, lat1 = cfg["bbox"]
        paths = []
        for sr in r.iterShapeRecords():
            if sr.record[ni] not in cfg["countries"]:
                continue
            pts, parts = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
            for a, b in zip(parts, parts[1:]):
                ring = pts[a:b]
                xs, ys = [p[0] for p in ring], [p[1] for p in ring]
                if max(xs) < lon0 - 2 or min(xs) > lon1 + 2 or max(ys) < lat0 - 2 or min(ys) > lat1 + 2:
                    continue
                poly = clip([project(meta, x, y) for x, y in ring], meta["w"], meta["h"])
                if len(poly) >= 3:
                    paths.append("M" + "L".join("%.1f,%.1f" % p for p in poly) + "Z")
        out["frames"][key] = {**meta, "paths": paths}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(OUT, {k: len(v["paths"]) for k, v in out["frames"].items()})


if __name__ == "__main__":
    main(sys.argv[1])
