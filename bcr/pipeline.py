"""Analyze a complete grid or a pixel-centre-clipped polygon and write auditable outputs."""

import base64
import csv
import io
import json
import platform
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import numpy as np
import rasterio as rio
from PIL import Image
from rasterio.features import rasterize, shapes
from rasterio.warp import transform, transform_geom
from shapely import make_valid
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from .patches import analyze
from .report import report

VERSION = "1.0.0"
KEYS = "patch_id run_id flag pixels area_ha repeated_px reversed_px unknown_px t2_valid_pct lon lat transitions edge cnn_score scored_px".split()
HERE = Path(__file__).resolve().parent


def dump(p, data):
    p.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
    )


def uri(image, jpeg=False):
    buf = io.BytesIO()
    image.save(buf, format="JPEG" if jpeg else "PNG", quality=93, optimize=True)
    return (
        "data:image/"
        + ("jpeg" if jpeg else "png")
        + ";base64,"
        + base64.b64encode(buf.getvalue()).decode("ascii")
    )


def tif(path, arr, scene, nodata):
    if arr.ndim == 2:
        arr = arr[None]
    with rio.open(
        path,
        "w",
        driver="GTiff",
        count=len(arr),
        width=arr.shape[-1],
        height=arr.shape[-2],
        crs=f"EPSG:{scene.epsg}",
        transform=scene.tx,
        dtype=arr.dtype,
        compress="deflate",
        nodata=nodata,
    ) as ds:
        ds.write(arr)
        if len(arr) == 3:
            for j, y in enumerate(scene.years):
                ds.set_band_description(j + 1, str(y))


def key(s):
    h = sha256(
        json.dumps(
            [
                VERSION,
                s.name,
                s.years,
                s.epsg,
                list(s.tx),
                s.raw.shape,
                s.targets,
                s.meta,
            ],
            sort_keys=True,
        ).encode()
    )
    for ar in (s.raw, s.inside, *(s.rgb or [])):
        h.update(ar.tobytes())
    return "bcr-" + h.hexdigest()[:16]


def compact_vertices(geom, tx):
    f = ~tx
    polys = [geom] if geom.geom_type == "Polygon" else geom.geoms
    return [
        [
            [round(x), round(y)]
            for x, y in ((f.a * u + f.c, f.e * v + f.f) for u, v in ring.coords)
        ]
        for p in polys
        for ring in (p.exterior, *p.interiors)
    ]


def geometry(s, labels, rows, run):
    h, w = labels.shape
    points = [[] for _ in rows]
    for r, c in zip(*np.nonzero(labels), strict=False):
        points[int(labels[r, c]) - 1].append((int(r), int(c)))
    features = []
    back = []
    details = {}
    for obj, i in shapes(labels, mask=labels > 0, connectivity=4, transform=s.tx):
        i = int(i)
        row = rows[i - 1]
        gid = row["patch_id"]
        poly = shape(obj)
        if not poly.is_valid:
            poly = make_valid(poly)
            if poly.geom_type == "GeometryCollection":
                poly = unary_union(
                    [g for g in poly.geoms if g.geom_type in ("Polygon", "MultiPolygon")]
                )
        if (
            poly.geom_type not in ("Polygon", "MultiPolygon")
            or abs(poly.area / 10000 - row["area_ha"]) > 1e-6
        ):
            raise ValueError(f"Area mismatch at {gid}")
        y, x = zip(*points[i - 1], strict=False)
        yc, xc = np.array(y), np.array(x)
        edge = False
        for dy, dx in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            iy, ix = yc + dy, xc + dx
            if (
                (iy < 0).any()
                or (iy >= h).any()
                or (ix < 0).any()
                or (ix >= w).any()
                or not s.inside[iy, ix].all()
            ):
                edge = True
                break
        levels = Counter(tuple(map(int, t)) for t in s.raw[:, y, x].T)
        paths = " | ".join(
            ">".join(str(j) if j != 255 else "?" for j in t) + f" ({n})"
            for t, n in sorted(levels.items())
        )
        p = poly.representative_point()
        lon, lat = transform(s.epsg, 4326, [p.x], [p.y])
        inv = ~s.tx
        col, r = inv.a * p.x + inv.c, inv.e * p.y + inv.f
        values = s.score[y, x] if s.score is not None else np.empty(0)
        vals = values[np.isfinite(values)]
        row.update(
            run_id=run,
            lon=round(lon[0], 7),
            lat=round(lat[0], 7),
            transitions=paths,
            edge=edge,
            cnn_score=round(float(vals.mean()), 5) if len(vals) else None,
            scored_px=len(vals),
        )
        # Projection transforms on the same grid must preserve every original label.
        ll = transform_geom(s.epsg, 4326, mapping(poly), precision=9)
        if not shape(ll).is_valid:
            raise ValueError("Invalid geographic geometry " + gid)
        features.append(dict(type="Feature", properties=row, geometry=ll))
        back.append((transform_geom(4326, s.epsg, ll), i))
        details[gid] = dict(
            point=[col, r],
            bounds=[min(x), min(y), max(x) + 1, max(y) + 1],
            rings=compact_vertices(poly, s.tx),
            geometry=ll,
        )
    if len(features) != len(rows) or (
        rows
        and not np.array_equal(
            labels, rasterize(back, out_shape=(h, w), transform=s.tx, dtype="int32")
        )
    ):
        raise ValueError("Failed GeoJSON round trip")
    return dict(type="FeatureCollection", features=features), details


def stats(a, rows, s):
    eligible = (a[:2] != 255).all(axis=0)
    n = int(((a[0] == 0) & (a[1] == 1)).sum())
    loss = int(((a[0] == 1) & (a[1] == 0)).sum())
    follow = {k: sum(r[k] for r in rows) for k in ("repeated_px", "reversed_px", "unknown_px")}
    if n != sum(r["pixels"] for r in rows) or n != sum(follow.values()):
        raise ValueError("Count balance failed")
    area = s.tx.a**2 / 10000
    flags = {
        f: sum(r["flag"] == f for r in rows)
        for f in ["REPEATED", "REVERSED", "MIXED", "NO_FOLLOWUP"]
    }
    return dict(
        patches=len(rows),
        candidate_px=n,
        area_ha=round(n * area, 6),
        loss_px=loss,
        net_ha=round((n - loss) * area, 6),
        flags=flags,
        singles=sum(r["pixels"] == 1 for r in rows),
        valid_pair=int(eligible.sum()),
        excluded_pair=int(s.inside.sum() - eligible.sum()),
        aoi_px=int(s.inside.sum()),
        cell_ha=area,
        **follow,
    )


def palette(s, a):
    img = np.zeros(s.raw.shape + (3,), dtype="uint8")
    img[a == 0] = [38, 67, 69]
    img[a == 1] = [248, 172, 85]
    if s.meta["kind"] == "NLCD":
        for code, col in (
            (21, [115, 160, 120]),
            (22, [255, 205, 127]),
            (23, [240, 137, 70]),
            (24, [200, 62, 48]),
        ):
            img[s.raw == code] = col
    img[a == 255] = [171, 184, 193]
    return [Image.fromarray(i) for i in img]


def visual(s, a):
    layers = palette(s, a)
    pictures = []
    for img in s.rgb or []:
        pic = Image.fromarray(img)
        if not s.inside.all():
            mask = Image.fromarray(s.inside).resize(pic.size, Image.Resampling.NEAREST)
            # Source pixels outside a supplied polygon stay out of the viewer.
            pic = Image.composite(pic, Image.new("RGB", pic.size, "#25383e"), mask)
        pictures.append(pic)
    return layers, pictures


def mesh(s):
    h, w = s.inside.shape
    xs = np.linspace(0, w, 33)
    ys = np.linspace(0, h, 33)
    gx, gy = np.meshgrid(xs, ys)
    u, v = s.tx.a * gx.ravel() + s.tx.c, s.tx.e * gy.ravel() + s.tx.f
    lon, lat = transform(s.epsg, 4326, u.tolist(), v.tolist())
    return np.round(np.stack([lon, lat], axis=1).reshape(33, 33, 2), 8).tolist()


def run(s, dest):
    if dest.exists():
        raise FileExistsError(f"Use a new output directory. {dest} already exists.")
    a = s.binary()
    run_id = key(s)
    labels, rows = analyze(a, s.tx.a**2 / 10000)
    if not ((a[:2] != 255).all(axis=0)).any():
        raise ValueError("No comparable cells in this AOI.")
    geo, details = geometry(s, labels, rows, run_id)
    summary = stats(a, rows, s)
    h, w = labels.shape
    m = dict(
        version=VERSION,
        run_id=run_id,
        name=s.name,
        years=s.years,
        targets=s.targets,
        allowed=s.allowed,
        resolution=s.tx.a,
        epsg=s.epsg,
        grid=list(s.tx)[:6],
        shape=[h, w],
        connectivity=4,
        summary=summary,
        meta=s.meta,
    )
    layers, pictures = visual(s, a)
    client = report(m, rows, details, layers, pictures)
    dest.mkdir(parents=True, exist_ok=False)
    dump(dest / "candidates.geojson", geo)
    dump(
        dest / "manifest.json",
        {
            **m,
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "software": dict(
                python=platform.python_version(),
                numpy=np.__version__,
                rasterio=rio.__version__,
                gdal=rio.__gdal_version__,
            ),
        },
    )
    with (dest / "candidates.csv").open("w", encoding="utf-8", newline="") as f:
        ow = csv.DictWriter(f, fieldnames=KEYS)
        ow.writeheader()
        ow.writerows(rows)
    raw = s.raw.copy()
    raw[:, ~s.inside] = 255
    tif(dest / "classes.tif", raw, s, 255)
    tif(dest / "patches.tif", labels.astype("uint16"), s, 0)
    if s.score is not None:
        use = s.inside & (a[0] == 0) & (a[1] != 255) & np.isfinite(s.score)
        tif(
            dest / "cnn_score.tif",
            np.where(use, s.score, -9999).astype("float32"),
            s,
            -9999,
        )
    (dest / "report.html").write_text(client, encoding="utf-8")
    case = dict(
        m=m,
        rows=rows,
        details=details,
        mesh=mesh(s),
        grids=[uri(im) for im in layers],
        photos=[uri(im, True) for im in pictures],
        report=client,
    )
    viewer([case], dest / "index.html")
    return case


def viewer(cases, path):
    page = (HERE / "viewer.html").read_text(encoding="utf-8")
    data = json.dumps(
        cases, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    ).replace("<", r"\u003c")
    path.write_text(page.replace("__BCR_DATA__", data), encoding="utf-8")
