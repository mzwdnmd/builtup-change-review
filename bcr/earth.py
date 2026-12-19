"""Optional Earth Engine adapter. A caller supplies an initialized project and a small AOI."""

from math import ceil, floor
from urllib.request import urlopen

import numpy as np
import rasterio as rio
from rasterio.warp import transform_geom
from shapely.geometry import mapping, shape

from .sources import MAX_CELLS, Scene, dates, region

CREDIT = (
    "This dataset is produced for the Dynamic World Project by Google in partnership with National Geographic Society and the World Resources Institute. "
    "Dynamic World V1 (CC BY 4.0), modified by annual vote aggregation and clipping. "
)
DW = "GOOGLE/DYNAMICWORLD/V1"
S2 = "COPERNICUS/S2_SR_HARMONIZED"


def make_grid(aoi):
    p = region(aoi)
    west, south, east, north = shape(transform_geom(4326, 6933, mapping(p))).bounds
    left = floor(west / 10) * 10
    top = ceil(north / 10) * 10
    w = ceil((east - left) / 10)
    h = ceil((top - south) / 10)
    if not (0 < w <= 3000 and 0 < h <= 3000 and w * h <= MAX_CELLS):
        raise ValueError(
            "Use a smaller AOI. Limit the projected bounding box to 1,000,000 cells and 3,000 per side at 10 m."
        )
    return p, rio.Affine(10, 0, left, 0, -10, top), w, h


def classify(f, count, min_obs=3, cutoff=0.6):
    """NumPy mirror of the annual decision rule used to test missing and ambiguous pixels."""
    return np.where(
        (count < min_obs) | ~np.isfinite(f),
        255,
        np.where(f >= cutoff, 1, np.where(f <= 1 - cutoff, 0, 255)),
    ).astype("uint8")


def graph(ee, geometry, year, min_obs=3, cutoff=0.6):
    # Masked placeholders keep an empty year valid and produce unknowns everywhere.
    start = f"{year}-01-01"
    end = f"{year + 1}-01-01"
    obs = ee.ImageCollection(DW).filterBounds(geometry).filterDate(start, end).select("label")

    def vote(image):
        return image.eq(6).rename("built").toByte()

    stub = ee.Image.constant(0).rename("built").toByte().selfMask()
    collection = obs.map(vote).merge(ee.ImageCollection([stub]))
    frac = collection.mean()
    ok = collection.count().gte(min_obs)
    # Use built vote share among available observations, not the mean class ID.
    labels = frac.gte(cutoff).updateMask(ok.And(frac.gte(cutoff).Or(frac.lte(1 - cutoff))))
    labels = labels.unmask(255, False).rename("label").toUint8()

    def clear(image):
        scl = image.select("SCL")
        mask = scl.eq(4).Or(scl.eq(5)).Or(scl.eq(6))
        return image.select(["B4", "B3", "B2"]).updateMask(mask).toFloat()

    rgb_stub = ee.Image.constant([0, 0, 0]).rename(["B4", "B3", "B2"]).toFloat().selfMask()
    sr = ee.ImageCollection(S2).filterBounds(geometry).filterDate(start, end).map(clear)
    rgb = (
        sr.merge(ee.ImageCollection([rgb_stub]))
        .median()
        .divide(3000)
        .clamp(0, 1)
        .multiply(254)
        .add(1)
    )
    return labels.addBands(rgb.unmask(0, False).toUint8())


def download(ee, p, tx, width, height, year):
    geom = ee.Geometry(mapping(p), proj="EPSG:4326", geodesic=False)
    img = graph(ee, geom, year)
    params = {
        "format": "GEO_TIFF",
        "crs": "EPSG:6933",
        "crs_transform": list(tx)[:6],
        "dimensions": [width, height],
        "filePerBand": False,
    }
    url = img.getDownloadURL(params)
    try:
        with urlopen(url, timeout=180) as f:
            body = f.read(33_554_433)
    except OSError:
        raise RuntimeError(
            "Earth Engine download failed. Verify project access or reduce the region and retry."
        ) from None
    with rio.io.MemoryFile(body) as mem, mem.open() as ds:
        if (
            ds.crs.to_epsg() != 6933
            or ds.shape != (height, width)
            or not tx.almost_equals(ds.transform)
            or ds.count != 4
            or any(t != "uint8" for t in ds.dtypes)
        ):
            raise ValueError("Unexpected Earth Engine grid or band layout.")
        return ds.read()


def earth(aoi, years, project, name="Dynamic World", login=False, fetch=None):
    p, tx, w, h = make_grid(aoi)
    dates(years)
    if any(y < 2016 for y in years):
        raise ValueError("Choose full calendar years from 2016 onward.")
    if fetch is None:
        import ee

        if not project.strip():
            raise ValueError("A registered Earth Engine project ID is required.")
        if login:
            ee.Authenticate()
        ee.Initialize(project=project.strip())

        def fetch(y):
            return download(ee, p, tx, w, h, y)

    results = [fetch(y) for y in years]
    if any(a.shape != (4, h, w) or a.dtype != np.uint8 for a in results):
        raise ValueError("Unexpected Earth Engine response.")
    meta = dict(
        kind="Dynamic World",
        collections=[DW, S2],
        dates=[str(y) + " median" for y in years],
        method="Class 6 votes >=60% built, <=40% other, at least three observations. Annual S2 SCL 4/5/6 median RGB.",
        credit=CREDIT
        + "Contains modified Copernicus Sentinel data ("
        + ", ".join(map(str, years))
        + ").",
    )
    scene = Scene(
        name,
        tuple(years),
        np.stack([a[0] for a in results]),
        tx,
        6933,
        (1,),
        (0, 1),
        meta,
        [a[1:].transpose(1, 2, 0) for a in results],
    ).clip(aoi)
    if not np.any((scene.binary()[:2] != 255).all(axis=0)):
        raise ValueError("No valid first/second-year pair. Check the dates and coverage.")
    return scene
