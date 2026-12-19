import json
import tempfile
import unittest
from dataclasses import replace
from itertools import product
from pathlib import Path

import numpy as np
import rasterio as rio
from rasterio.features import rasterize
from rasterio.warp import transform_geom

from bcr.earth import classify, earth, make_grid
from bcr.model import ROOT
from bcr.patches import analyze
from bcr.pipeline import key, run
from bcr.sources import Scene, bundled, dates, local, region


class TestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.austin = bundled()
        cls.aurora = bundled("aurora")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "run"

    def test_repeat_and_geometry(self):
        for s, expected in ((self.austin, (98, 143, 1)), (self.aurora, (192, 864, 3))):
            out = self.dest / s.name
            result = run(s, out)
            v = result["m"]["summary"]
            self.assertEqual((v["patches"], v["candidate_px"], v["reversed_px"]), expected)
            self.assertEqual(
                v["repeated_px"] + v["reversed_px"] + v["unknown_px"], v["candidate_px"]
            )
            self.assertTrue((out / "cnn_score.tif").is_file())
            with rio.open(out / "patches.tif") as ds:
                features = json.loads((out / "candidates.geojson").read_text())["features"]
                grid = rasterize(
                    [
                        (
                            transform_geom(4326, s.epsg, f["geometry"]),
                            int(f["properties"]["patch_id"][1:]),
                        )
                        for f in features
                    ],
                    out_shape=ds.shape,
                    transform=ds.transform,
                )
                np.testing.assert_array_equal(grid, ds.read(1))
            self.assertTrue(all("cnn_score" in f["properties"] for f in features))
            self.assertNotIn("__BCR_DATA__", (out / "index.html").read_text(encoding="utf-8"))
            if s.name == "Austin":
                self.assertEqual(
                    result["rows"][69]["transitions"], "81>22>22 (1) | 81>22>81 (1)"
                )
                self.assertEqual(v["singles"], 80)
                self.assertEqual(v["area_ha"], 12.87)

    def test_open_and_prior(self):
        for s, n, count in (
            (bundled(open_space=True), 225, 425),
            (bundled("aurora", open_space=True), 199, 1403),
            (bundled(years=(2021, 2022, 2023)), 236, 743),
        ):
            labels, rows = analyze(s.binary(), 0.09)
            self.assertEqual((len(rows), int((labels > 0).sum())), (n, count))
            self.assertIsNone(s.score)

    def test_model_is_advisory(self):
        other = bundled(model=None)
        self.assertIsNone(other.score)
        self.assertNotEqual(key(other), key(self.austin))
        self.assertTrue(np.array_equal(self.austin.binary(), other.binary()))
        self.assertTrue(
            np.nanmin(self.austin.score) >= 0 and np.nanmax(self.austin.score) <= 1
        )

    def test_grid_and_rules(self):
        a = self.austin
        for bad in (
            dict(epsg=4326),
            dict(targets=(70,)),
            dict(allowed=(11,)),
            dict(tx=rio.Affine(10, 0, 0, 0, -20, 0)),
            dict(raw=a.raw.astype("float32")),
        ):
            with self.assertRaises(ValueError):
                replace(a, **bad)

    def test_dates(self):
        for ys in (
            [2021, 2021, 2023],
            [2022, 2021, 2023],
            [2023, 2024],
            [2022, 2023, "2024"],
        ):
            with self.assertRaises(ValueError):
                dates(ys)

    def test_cases(self):
        for pixel in product([0, 1, 255], repeat=3):
            _labels, rows = analyze(np.array(pixel).reshape(3, 1, 1), 0.09)
            self.assertEqual(len(rows), int(pixel[:2] == (0, 1)))
            if rows:
                self.assertEqual(
                    rows[0]["flag"],
                    {0: "REVERSED", 1: "REPEATED", 255: "NO_FOLLOWUP"}[pixel[2]],
                )

    def test_aoi(self):
        a = self.austin.clip(ROOT / "examples/austin-subset.geojson")
        self.assertEqual(a.inside.sum(), 40000)
        self.assertNotEqual(key(a), key(self.austin))
        out = run(a, self.dest)
        self.assertEqual(out["m"]["summary"]["patches"], 20)
        self.assertEqual(out["m"]["summary"]["area_ha"], 2.43)
        with rio.open(self.dest / "classes.tif") as ds:
            self.assertTrue((ds.read(1)[~a.inside] == 255).all())
        with self.assertRaises(ValueError):
            a.clip([0, 0, 1, 1])

    def test_malformed_regions(self):
        for v in (
            [5, 1, 2, 3],
            [-179, -5, 179, 5],
            {"type": "Point", "coordinates": [1, 2]},
            [45, 93, 46, 94],
        ):
            with self.assertRaises(ValueError):
                region(v)
        with self.assertRaises(ValueError):
            make_grid([0, 0, 1, 1])

    def test_local(self):
        files = [ROOT / "legacy" / "fixtures" / f"t{i}.tif" for i in range(3)]
        s = local(files, (2001, 2002, 2003), name="Synthetic fixture")
        c = run(s, self.dest)
        self.assertEqual(
            [r["flag"] for r in c["rows"]], ["REPEATED", "REVERSED", "NO_FOLLOWUP"]
        )
        self.assertEqual(c["photos"], [])
        with self.assertRaises(FileExistsError):
            run(s, self.dest)

    def test_empty(self):
        s = replace(self.austin, raw=np.full_like(self.austin.raw, 71), score=None)
        case = run(s, self.dest)
        self.assertEqual(case["rows"], [])
        self.assertIn("No candidate gains", case["report"])
        self.assertEqual(len((self.dest / "candidates.csv").read_text().splitlines()), 1)

    def test_polygon_hole(self):
        a = np.zeros((3, 5, 5), np.uint8)
        a[1:, 1:4, 1:4] = 1
        a[1:, 2, 2] = 0
        scene = Scene(
            "Hole",
            (2020, 2021, 2022),
            a,
            self.austin.tx,
            5070,
            (1,),
            (0, 1),
            dict(kind="Local", credit="Test"),
        )
        out = run(scene, self.dest)
        self.assertEqual(len(out["details"]["P001"]["rings"]), 2)
        self.assertEqual(out["rows"][0]["pixels"], 8)

    def test_injection(self):
        a = replace(self.aurora, name="</script><script>alert(123)</script>")
        c = run(a, self.dest)
        self.assertNotIn(a.name, c["report"])
        self.assertNotIn(a.name, (self.dest / "index.html").read_text(encoding="utf-8"))

    def test_earth_response(self):
        bbox = [-97.550, -0.002, -97.548, 0.001]
        _p, _tx, w, h = make_grid(bbox)

        def fetch(year):
            x = np.zeros((4, h, w), np.uint8)
            x[1:] = 90
            if year > 2020:
                x[0, 3:5, 4] = 1
            return x

        s = earth(bbox, (2020, 2021, 2022), "", fetch=fetch)
        c = run(s, self.dest)
        self.assertEqual(c["m"]["summary"]["area_ha"], 0.02)
        self.assertIsNone(s.score)
        with self.assertRaises(ValueError):
            earth(bbox, (2020, 2021, 2022), "", fetch=lambda y: np.zeros((1, 4, 5)))

    def test_earth_vote(self):
        f = np.array([0.4, 0.41, 0.59, 0.6, np.nan, 1.0])
        self.assertEqual(
            classify(f, np.array([3, 3, 3, 3, 5, 2])).tolist(),
            [0, 255, 255, 1, 255, 255],
        )
