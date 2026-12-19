"""Generate three tiny, completely fictional maps for the acceptance test."""
from pathlib import Path
import numpy as np
from osgeo import gdal, osr

gdal.UseExceptions()
ORIGIN = (0, 30, 0, 1500000, 0, -30)
WINDOWS = [(10, 13), (34, 13), (58, 13)]

def write_tif(path, a, transform=ORIGIN, epsg=5070):
    s = osr.SpatialReference()
    s.ImportFromEPSG(epsg)
    ds = gdal.GetDriverByName("GTiff").Create(str(path), a.shape[1], a.shape[0], 1, gdal.GDT_Byte)
    ds.SetGeoTransform(transform)
    ds.SetProjection(s.ExportToWkt())
    ds.SetMetadataItem("NOTICE", "SYNTHETIC TEST DATA. Arbitrary coordinate anchor. Do not use for site analysis.")
    b = ds.GetRasterBand(1)
    b.SetNoDataValue(255)
    b.WriteArray(a)
    ds.FlushCache()
    ds = None

def grids():
    base = np.zeros((29, 72), dtype=np.uint8)
    rng = np.random.default_rng(68)
    for y in range(0, 29, 4):
        for x in range(0, 72, 5):
            if rng.random() < .6:
                base[y:y + int(rng.integers(1, 4)), x:x + int(rng.integers(2, 5))] = 1
    base[6:7, :] = 1
    base[22:23, :] = 1
    base[:, [5, 29, 53]] = 1
    for x, y in WINDOWS:
        base[y-2:y+5, x-2:x+6] = 0
    first, later = base.copy(), base.copy()
    for (x, y), value in zip(WINDOWS, (1, 0, 255)):
        first[y:y+3, x:x+4] = 1
        later[y:y+3, x:x+4] = value
    return base, first, later

if __name__ == "__main__":
    root = Path(__file__).resolve().parent / "fixtures"
    root.mkdir(exist_ok=True)
    for i, a in enumerate(grids()):
        write_tif(root / f"t{i}.tif", a)
