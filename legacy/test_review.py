from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
import unittest
import numpy as np
from osgeo import ogr
from make_fixture import write_tif, grids, ORIGIN
from review import analyze, read_stack, run

class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.files = [self.root / f"t{i}.tif" for i in range(3)]
        self.a = grids()
        for p, a in zip(self.files, self.a):
            write_tif(p, a)
        self.out = self.root / "results"

    def test_hand_count_and_exports(self):
        result = run(self.files, self.out)
        self.assertEqual([r["flag"] for r in result], ["REPEATED","REVERSED","NO_FOLLOWUP"])
        self.assertEqual([r["area_ha"] for r in result], [1.08]*3)
        self.assertEqual([r["t2_valid_pct"] for r in result], [100,100,0])
        self.assertEqual(sum(r["pixels"] for r in result),36)
        geo = json.loads((self.out/"candidates.geojson").read_text())
        with (self.out/"candidates.csv").open() as f:
            self.assertEqual({r["patch_id"] for r in csv.DictReader(f)},
                             {e["properties"]["patch_id"] for e in geo["features"]})
        self.assertEqual(len(geo["features"]),3)
        for f in geo["features"]:
            geom = ogr.CreateGeometryFromJson(json.dumps(f["geometry"]))
            self.assertTrue(geom.IsValid())
            lo, hi, south, north = geom.GetEnvelope()
            self.assertTrue(-97 < lo < hi < -95 and 35 < south < north < 38)
        self.assertTrue(json.loads((self.out/"manifest.json").read_text())["synthetic"])
        self.assertNotIn("__FIXTURE__", (self.out/"index.html").read_text())
        with self.assertRaises(FileExistsError):
            run(self.files, self.out)

    def test_complete_truth_table(self):
        from itertools import product
        for p in product((0,1,255),repeat=3):
            _, rows = analyze(np.array(p).reshape(3,1,1),.09)
            self.assertEqual(len(rows),int(p[:2]==(0,1)), p)
            if rows:
                self.assertEqual(rows[0]["flag"], {1:"REPEATED",0:"REVERSED",255:"NO_FOLLOWUP"}[p[2]])

    def test_mixed(self):
        a = np.array([[[0,0,0]],[[1,1,1]],[[1,0,255]]])
        row = analyze(a,.09)[1][0]
        self.assertEqual(row["flag"], "MIXED")
        self.assertEqual([row[v] for v in ["repeated_px","reversed_px","unknown_px"]],[1,1,1])
        self.assertAlmostEqual(row["t2_valid_pct"],66.667)

    def test_diagonal(self):
        a = np.array([[[0,0],[0,0]],[[1,0],[0,1]],[[1,0],[0,1]]])
        self.assertEqual(len(analyze(a,.09)[1]),2)

    def test_reject_shift(self):
        write_tif(self.files[1],self.a[1],(15,*ORIGIN[1:]))
        with self.assertRaisesRegex(ValueError,"Misaligned"):
            read_stack(self.files)

    def test_reject_lonlat(self):
        write_tif(self.files[0],self.a[0],epsg=4326)
        with self.assertRaisesRegex(ValueError,"5070"):
            read_stack(self.files)

    def test_unknown_class(self):
        self.a[0][0,0] = 99
        write_tif(self.files[0],self.a[0])
        with self.assertRaisesRegex(ValueError,"Remap"):
            read_stack(self.files)

    def test_empty(self):
        write_tif(self.files[1],self.a[0])
        self.assertEqual(run(self.files,self.out),[])
        self.assertEqual(json.loads((self.out/"candidates.geojson").read_text())["features"],[])

if __name__=="__main__":
    unittest.main()
