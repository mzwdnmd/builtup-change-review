"""Read the bundled scenes or three equal-area maps. All input validation lives here."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
import rasterio as rio
from PIL import Image
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject, transform_geom
from shapely.geometry import box, mapping, shape
from shapely.ops import unary_union

from .model import DEFAULT, ROOT, clear_cells, predict, read_rgb

NLCD = (11, 12, 21, 22, 23, 24, 31, 41, 42, 43, 52, 71, 81, 82, 90, 95)
MAX_CELLS = 1_000_000


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def dates(years):
    if (
        len(years) != 3
        or any(type(y) is not int or not 1900 <= y <= 2100 for y in years)
        or not years[0] < years[1] < years[2]
    ):
        raise ValueError("Provide three different years in increasing order.")
    return tuple(years)


def region(value):
    """GeoJSON uses lon,lat. A bbox is west,south,east,north."""
    if isinstance(value, (str, Path)):
        value = json.loads(Path(value).read_text(encoding="utf-8-sig"))
    if isinstance(value, (list, tuple)):
        west, south, east, north = value
        if not west < east or not south < north:
            raise ValueError("Reversed or empty bbox.")
        geo = box(*value)
    elif value.get("type") == "FeatureCollection":
        geo = unary_union([region(f) for f in value["features"]])
    elif value.get("type") == "Feature":
        return region(value["geometry"])
    else:
        geo = shape(value)
    if geo.is_empty or not geo.is_valid or geo.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError("Supply valid non-empty polygon geometry.")
    w, s, e, n = geo.bounds
    if not (-180 <= w < e <= 180 and -86 <= s < n <= 86 and e - w < 180):
        raise ValueError("Expected WGS84 longitude, latitude without a dateline crossing.")
    return geo


@dataclass
class Scene:
    name: str
    years: tuple
    raw: np.ndarray
    tx: rio.Affine
    epsg: int
    targets: tuple
    allowed: tuple
    meta: dict
    rgb: list | None = None
    score: np.ndarray | None = None
    inside: np.ndarray | None = None

    def __post_init__(self):
        dates(self.years)
        if not self.name or len(self.name) > 80 or any(ord(c) < 32 for c in self.name):
            raise ValueError("Provide a short, single-line place name.")
        if self.epsg not in (5070, 6933, 3035, 3577, 8857):
            raise ValueError("Select a supported metre-based equal-area projection.")
        if (
            self.raw.ndim != 3
            or len(self.raw) != 3
            or self.raw.dtype != np.uint8
            or self.raw[0].size > MAX_CELLS
        ):
            raise ValueError("Expected three UInt8 maps of at most 1,000,000 pixels each.")
        if not (
            self.tx.a > 0
            and self.tx.e == -self.tx.a
            and not self.tx.b
            and not self.tx.d
            and np.isfinite(tuple(self.tx)).all()
        ):
            raise ValueError("Use square, north-up cells.")
        if (
            not self.targets
            or not set(self.targets) <= set(self.allowed)
            or any(type(x) is not int or not 0 <= x < 255 for x in self.allowed)
        ):
            raise ValueError("Unrecognized target class or reserved NoData code.")
        unknown = np.setdiff1d(np.unique(self.raw), tuple(self.allowed) + (255,))
        if unknown.size:
            raise ValueError(f"Unmapped values {unknown.tolist()}")
        if self.rgb is not None and len(self.rgb) != 3:
            raise ValueError("Expected three RGB images.")
        if self.inside is None:
            self.inside = np.ones(self.raw.shape[1:], bool)
        if self.inside.shape != self.raw.shape[1:] or not self.inside.any():
            raise ValueError("AOI contains no cell centres.")
        if self.score is not None and self.score.shape != self.inside.shape:
            raise ValueError("Score shape differs from the label grid.")

    def clip(self, aoi):
        if aoi is None:
            return self
        g = region(aoi)
        poly = transform_geom(4326, self.epsg, mapping(g))
        mask = geometry_mask([poly], self.inside.shape, self.tx, invert=True) & self.inside
        if not mask.any():
            raise ValueError("AOI does not contain a mapped pixel centre.")
        from dataclasses import replace

        return replace(
            self,
            inside=mask,
            meta={**self.meta, "aoi": mapping(g), "aoi_rule": "pixel centre"},
        )

    def binary(self, targets=None):
        result = np.isin(self.raw, self.targets if targets is None else targets).astype(
            np.uint8
        )
        result[self.raw == 255] = 255
        result[:, ~self.inside] = 255
        return result


def bundled(city="austin", years=(2022, 2023, 2024), open_space=False, model=DEFAULT):
    if city not in ("austin", "aurora"):
        raise ValueError("Unknown example.")
    folder = ROOT / "data" / city
    src = json.loads((folder / "sources.json").read_text(encoding="utf-8"))
    for name, checksum in src["checksums"].items():
        if Path(name).name != name or digest(folder / name) != checksum:
            raise ValueError("Checksum mismatch " + name)
    annual = {r["year"]: r for r in src["nlcd"]}
    images = {int(r["date"][:4]): r for r in src["imagery"]}
    dates(years)
    if any(year not in annual or year not in images for year in years):
        raise ValueError("Choose years contained in this example.")
    raw = []
    rgb = []
    masks = []
    warped = []
    grid = None
    for year in years:
        with rio.open(folder / annual[year]["file"]) as ds:
            g = (ds.transform, ds.crs, ds.shape)
            if grid and grid != g:
                raise ValueError("Misaligned NLCD rasters.")
            grid = g
            original = ds.read(1, masked=True).filled(255)
            dest = np.empty_like(original)
            reproject(
                original,
                dest,
                src_transform=ds.transform,
                src_crs=ds.crs,
                dst_transform=ds.transform,
                dst_crs=5070,
                src_nodata=255,
                dst_nodata=255,
                resampling=Resampling.nearest,
            )
            warped.append(int((original != dest).sum()))
            raw.append(dest)
        rgb.append(read_rgb(folder / images[year]["file"]))
        masks.append(np.array(Image.open(folder / images[year]["mask"])))
        if (
            masks[-1].shape != tuple(3 * k for k in dest.shape)
            or rgb[-1].shape[:2] != masks[-1].shape
        ):
            raise ValueError("Unexpected scene size.")
    score = None
    meta = dict(
        kind="NLCD",
        source=src,
        dates=[images[y]["date"][:10] for y in years],
        source_crs=grid[1].to_wkt(),
        nearest_warp_changed_px=warped,
        credit=src["citation"] + ". " + src["sentinel"],
        versions=[annual[y]["name"].split("_")[-1] for y in years],
    )
    if model is not None and tuple(years) == (2022, 2023, 2024) and not open_space:
        score = predict(*rgb[:2], model)
        score[~clear_cells(masks[:2])] = np.nan
        meta["model"] = {
            "sha256": digest(model),
            "training": "Austin 2021 to 2022",
            "use": "Experimental RGB ranking. See model card. No thresholding or area edits.",
        }
    return Scene(
        city.title(),
        tuple(years),
        np.stack(raw),
        grid[0],
        5070,
        (21, 22, 23, 24) if open_space else (22, 23, 24),
        NLCD,
        meta,
        rgb,
        score,
    )


def local(paths, years, targets=(1,), allowed=(0, 1), name="Local survey"):
    if len(paths) != 3:
        raise ValueError("Pass three files.")
    dates(years)
    src = []
    grid = None
    synthetic = False
    for path in paths:
        with rio.open(path) as ds:
            g = (ds.transform, ds.crs, ds.shape)
            if grid and grid != g:
                raise ValueError("Rasters must be exactly aligned.")
            if (
                ds.count != 1
                or ds.dtypes[0] != "uint8"
                or ds.width * ds.height > MAX_CELLS
                or not ds.crs
            ):
                raise ValueError("Expected small one-band UInt8 GeoTIFFs with a CRS.")
            if ds.nodata is not None and ds.nodata in allowed:
                raise ValueError("NoData overlaps a valid class.")
            grid = g
            synthetic = synthetic or ("SYNTHETIC" in ds.tags().get("NOTICE", ""))
            src.append(ds.read(1, masked=True).filled(255))
    meta = dict(
        kind="Synthetic" if synthetic else "Local",
        credit="Synthetic fixture at arbitrary coordinates. No real land change."
        if synthetic
        else "User-supplied classifications. Confirm usage permissions before sharing.",
        hashes=[digest(p) for p in paths],
    )
    return Scene(
        name,
        tuple(years),
        np.stack(src),
        grid[0],
        grid[1].to_epsg(),
        tuple(targets),
        tuple(allowed),
        meta,
    )
