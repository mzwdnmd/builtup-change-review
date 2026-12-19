"""Small-area reference implementation. 0 = other, 1 = target class, 255 = unknown."""
from pathlib import Path
from hashlib import sha256
from patches import analyze
import argparse
import csv
import json
import math
import numpy as np
from osgeo import gdal, osr, ogr

gdal.UseExceptions()
ROOT = Path(__file__).resolve().parent
LIMIT = 1_000_000

def read_stack(files):
    if len(files) != 3:
        raise ValueError("Pass exactly three GeoTIFFs, oldest first.")
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(5070)
    crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    arrays, first = [], None
    for path in files:
        ds = gdal.Open(str(path))
        srs, gt = ds.GetSpatialRef(), ds.GetGeoTransform()
        if not srs or not srs.IsSame(crs):
            raise ValueError(f"{path.name}: expected EPSG:5070 equal-area projection.")
        if not all(map(math.isfinite, gt)) or gt[1] <= 0 or gt[5] >= 0 or gt[2] or gt[4]:
            raise ValueError("Only north-up, unrotated grids are supported.")
        grid = (gt, ds.RasterXSize, ds.RasterYSize)
        if first is None:
            first = grid
        if grid != first:
            raise ValueError("Misaligned inputs. Check origin, size and pixel spacing.")
        if ds.RasterCount != 1 or grid[1]*grid[2] > LIMIT:
            raise ValueError("Use one band and at most 1,000,000 pixels per input.")
        band = ds.GetRasterBand(1)
        if band.DataType != gdal.GDT_Byte or band.GetNoDataValue() != 255:
            raise ValueError("Expected UInt8 with NoData explicitly set to 255.")
        a = band.ReadAsArray()
        a[band.GetMaskBand().ReadAsArray() == 0] = 255
        if not np.isin(a, [0, 1, 255]).all():
            raise ValueError("Remap class codes to 0, 1, 255 first.")
        arrays.append(a)
    return np.stack(arrays), first[0], crs

def vectors(labels, rows, gt, crs):
    target = osr.SpatialReference()
    target.ImportFromEPSG(4326)
    target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tx = osr.CoordinateTransformation(crs, target)
    mem = gdal.GetDriverByName("MEM").Create("", labels.shape[1], labels.shape[0], 1, gdal.GDT_Int32)
    mem.SetGeoTransform(gt)
    mem.SetProjection(crs.ExportToWkt())
    band = mem.GetRasterBand(1)
    band.WriteArray(labels)
    band.SetNoDataValue(0)
    vds = ogr.GetDriverByName("Memory").CreateDataSource("")
    layer = vds.CreateLayer("candidates", srs=crs, geom_type=ogr.wkbPolygon)
    layer.CreateField(ogr.FieldDefn("label", ogr.OFTInteger))
    gdal.Polygonize(band, band.GetMaskBand(), layer, 0)
    features = []
    for f in layer:
        row = rows[f.GetField("label")-1]
        poly = f.GetGeometryRef().Clone()
        if not math.isclose(poly.GetArea()/10000, row["area_ha"], abs_tol=1e-6):
            raise ValueError("Area check failed.")
        poly.Transform(tx)
        features.append(dict(type="Feature", properties=dict(row), geometry=json.loads(poly.ExportToJson())))
    if len(features) != len(rows):
        raise ValueError("Vector count differs from component count.")
    return dict(type="FeatureCollection", features=features)

def chips(a, labels, rows):
    out = []
    for i in range(1, len(rows)+1):
        y, x = np.nonzero(labels == i)
        y1, y2 = max(0, y.min()-6), y.max()+7
        x1, x2 = max(0, x.min()-8), x.max()+9
        step = max(1, math.ceil(max(y2-y1, x2-x1) / 150))
        b = a[:, y1:y2:step, x1:x2:step]
        j = labels[y1:y2:step, x1:x2:step] == i
        out.append(dict(grid=[[''.join('?' if q==255 else str(q) for q in line) for line in ar] for ar in b],
                        mask=[''.join('1' if q else '0' for q in line) for line in j], stride=step))
    return out

def run(files, dest):
    a, gt, crs = read_stack(files)
    labels, rows = analyze(a, abs(gt[1]*gt[5])/10000)
    geo = vectors(labels, rows, gt, crs)
    synth = any(gdal.Open(str(p)).GetMetadataItem("NOTICE","") and
                "SYNTHETIC" in gdal.Open(str(p)).GetMetadataItem("NOTICE","") for p in files)
    for feat in geo["features"]:
        feat["properties"]["synthetic"] = synth
    meta = dict(synthetic=synth, input_sha256=[sha256(p.read_bytes()).hexdigest() for p in files],
                band_values={"other":0, "target":1, "unknown":255}, crs="EPSG:5070",
                grid=list(gt), shape=list(a.shape[1:]), connectivity=4,
                valid_pair_px=int(((a[0]!=255)&(a[1]!=255)).sum()),
                excluded_pair_px=int(((a[0]==255)|(a[1]==255)).sum()),
                candidates=len(rows), scope="T0=0 and T1=1. T2 is follow-up evidence only.",
                gdal=gdal.VersionInfo("RELEASE_NAME"))
    page = (ROOT/"review-template.html").read_text(encoding="utf-8")
    data = json.dumps(dict(meta=meta, rows=rows, chips=chips(a,labels,rows)), ensure_ascii=True)
    dest.mkdir(parents=True, exist_ok=False)
    (dest/"index.html").write_text(page.replace("__FIXTURE__", data), encoding="utf-8")
    with (dest/"candidates.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames="patch_id flag pixels area_ha repeated_px reversed_px unknown_px t2_valid_pct synthetic".split())
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row, synthetic=synth))
    for name,obj in (("manifest.json",meta),("candidates.geojson",geo)):
        (dest/name).write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8")
    return rows

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("maps", nargs=3, type=Path, help="Three normalized EPSG:5070 GeoTIFFs, T0 T1 T2.")
    parser.add_argument("--out", type=Path, required=True, help="New output folder. Existing directories are protected.")
    args = parser.parse_args()
    print(f"{len(run(args.maps, args.out))} candidate patches. Open {args.out / 'index.html'}")
