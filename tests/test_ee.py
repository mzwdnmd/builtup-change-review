"""Build the real EE graph against its offline algorithm registry. No network calls."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless

from shapely.geometry import mapping

from bcr.earth import graph, make_grid


@skipUnless(find_spec("ee"), "Optional Earth Engine SDK not installed")
class EarthGraph(TestCase):
    def test_graph_and_download(self):
        import ee
        from ee.apitestcase import ApiTestCase

        mock = ApiTestCase()
        mock.setUp()
        self.addCleanup(mock.tearDown)
        p, tx, w, h = make_grid([-97.57, 30.18, -97.56, 30.19])
        geom = ee.Geometry(mapping(p), proj="EPSG:4326", geodesic=False)
        img = graph(ee, geom, 2023)
        serialized = img.serialize()
        self.assertIn("GOOGLE/DYNAMICWORLD/V1", serialized)
        self.assertIn("COPERNICUS/S2_SR_HARMONIZED", serialized)
        img.getDownloadURL(
            {
                "format": "GEO_TIFF",
                "crs": "EPSG:6933",
                "crs_transform": list(tx)[:6],
                "dimensions": [w, h],
                "filePerBand": False,
            }
        )
        self.assertIsNotNone(mock.last_download_call)
