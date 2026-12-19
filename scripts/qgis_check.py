"""Run using the Python environment shipped with QGIS. Recount every patch from source clips."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import json
import sys
from pathlib import Path

import numpy as np
from osgeo import gdal
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsGeometry,
    QgsProject,
    QgsRectangle,
    QgsVectorLayer,
)

gdal.UseExceptions()
ROOT = Path(__file__).resolve().parents[1]


def source(city, year):
    ds = gdal.Open(str(ROOT / "data" / city / f"{year}.tif"))
    return ds.GetRasterBand(1).ReadAsArray()


def verify(dest, city, year=2022, low=22):
    raw = np.stack([source(city, y) for y in range(year, year + 3)])
    gt = gdal.Open(str(ROOT / "data" / city / f"{year}.tif")).GetGeoTransform()
    target = (raw >= low) & (raw <= 24)
    pixels = {tuple(p) for p in np.argwhere(~target[0] & target[1])}
    expected = len(pixels)
    patches = []
    while pixels:
        first = min(pixels)
        pixels.remove(first)
        queue = [first]
        for r, c in queue:
            for p in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if p in pixels:
                    pixels.remove(p)
                    queue.append(p)
        patches.append(queue)
    layer = QgsVectorLayer(str(dest / "candidates.geojson"), "Austin", "ogr")
    if not layer.isValid() or layer.featureCount() != len(patches):
        raise ValueError("Unexpected feature count")
    tx = QgsCoordinateTransform(
        layer.crs(), QgsCoordinateReferenceSystem("EPSG:5070"), QgsProject.instance()
    )
    diffs, areas, seen = [], [], set()
    for f in layer.getFeatures():
        idx = int(f["patch_id"][1:]) - 1
        if idx in seen:
            raise ValueError("Repeated ID")
        seen.add(idx)
        cells = patches[idx]
        rects = []
        for r, c in cells:
            x = float(gt[0] + c * 30)
            y = float(gt[3] - r * 30)
            rects.append(QgsGeometry.fromRect(QgsRectangle(x, y - 30, x + 30, y)))
        reference = QgsGeometry.unaryUnion(rects)
        poly = f.geometry()
        poly.transform(tx)
        if not poly.isGeosValid() or poly.isEmpty():
            raise ValueError(f["patch_id"])
        delta = poly.symDifference(reference)
        if delta.isNull():
            raise ValueError("Geometry overlay failure")
        diffs.append(delta.area())
        areas.append(abs(poly.area() - 10000 * float(f["area_ha"])))
        repeated = sum(int(target[2, r, c]) for r, c in cells)
        if (
            len(cells) != f["pixels"]
            or repeated != f["repeated_px"]
            or len(cells) - repeated != f["reversed_px"]
        ):
            raise ValueError("Pixel mismatch at " + f["patch_id"])
    if max(diffs + areas) >= 0.5:
        raise ValueError("Difference exceeds 0.5 square metres")
    return dict(
        patches=len(patches),
        pixels=expected,
        max_sym_difference_m2=round(max(diffs), 6),
        max_area_error_m2=round(max(areas), 6),
        tolerance_m2=0.5,
        result="PASS",
    )


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    try:
        out = Path(sys.argv[1]).resolve()
        result = dict(qgis=Qgis.QGIS_VERSION)
        for name in ("austin", "aurora", "austin-open", "aurora-open", "austin-prior"):
            result[name] = verify(
                out / name,
                name.split("-")[0],
                year=2021 if "prior" in name else 2022,
                low=21 if "open" in name else 22,
            )
        print(json.dumps(result, indent=2))
    finally:
        app.exitQgis()
