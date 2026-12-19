# Built-up Change Review

**Which apparent land-cover changes need a second look before a client signs off?**

Compare three annual land-cover maps with dated Sentinel-2 images. Prioritize conflicting labels, record decisions and export a GeoJSON layer, review table and English brief. The bilingual viewer runs offline.

In the Austin example, excluding single-pixel patches reduces the queue from **98 to 18** and hides **7.20 ha** of candidate change. Try it before choosing a minimum mapping unit.

**[Try the live demo](https://mzwdnmd.github.io/builtup-change-review/)** · [Download v1.0.0 (ZIP)](https://github.com/mzwdnmd/builtup-change-review/archive/refs/tags/v1.0.0.zip) · [Open in Colab](https://colab.research.google.com/github/mzwdnmd/builtup-change-review/blob/main/notebooks/Builtup_Review_1.0.ipynb) · [63-second demo](docs/Builtup_Review_1.0.mp4) · [English field briefs](docs/Field_Briefs_1.0.pdf) · [Colab notebook](notebooks/Builtup_Review_1.0.ipynb) · [中文上手](docs/zh.md)

![Reviewing an ambiguous two-cell patch with three dated image chips](docs/preview.png)

## Try it without an account

Open the [live viewer](https://mzwdnmd.github.io/builtup-change-review/) in a browser. For offline use, extract the [release ZIP](https://github.com/mzwdnmd/builtup-change-review/archive/refs/tags/v1.0.0.zip) and open `demo/index.html`.

1. Inspect Austin **P070**. Both cells switched from pasture/hay to low-intensity development in 2023. Only one retained the label in 2024. Switch between NLCD and Sentinel-2. Record which dated observation would resolve the uncertainty.
2. Choose Aurora. Compare exceptions-first ordering with CNN ranking. A score helps set inspection order. It carries no calibrated probability or construction verdict.
3. Save progress for the active dataset and reload it by run ID. Export a CSV, geographic features and a client brief with your notes. The browser keeps edits in memory until the tab closes. Filters change the queue, while exports retain the complete active run.
4. Choose **Draw a new AOI**, drag a rectangle and download the boundary. Rerun using the notebook or CLI to clip the cell mask and rebuild connected components.

| Frozen study area | Window | Target codes | Patches | Gross entries | Mixed or fully reversed |
|---|---|---|---:|---:|---:|
| Austin, Texas · 144 km² | 2022–24 | 22–24 | 98 | 12.87 ha | 1 |
| Aurora, Colorado · 36 km² | 2022–24 | 22–24 | 192 | 77.76 ha | 3 |
| Austin | 2022–24 | 21–24 | 225 | 38.25 ha | 4 |
| Aurora | 2022–24 | 21–24 | 199 | 126.27 ha | 3 |
| Austin | 2021–23 | 22–24 | 236 | 66.87 ha | 1 |

**Scope.** This tool screens annual land-cover maps for human review. It cannot verify individual buildings or provide live alerts. These are sampled squares, with no citywide inference. A transition into the chosen class set may reflect a label error or a change in intensity. The third year shares the product lineage. Time savings and ground-truth accuracy remain unmeasured.

## Run a case

Upload [the notebook](notebooks/Builtup_Review_1.0.ipynb) to [Colab](https://colab.research.google.com/) and choose **Run all** on CPU. For a local run, use Python 3.11–3.12 and a virtual environment. Output directories must be new.

```sh
python -m pip install -r requirements.txt
python -m bcr austin --out run-austin
python -m bcr aurora --open-space --out run-aurora
python -m bcr austin --aoi examples/austin-subset.geojson --out run-subset
python -m unittest discover -s tests -v
```

The included 6 km Austin subset has 40,000 cells and 20 patches covering 2.43 ha. The [Austin](examples/austin) and [Aurora](examples/aurora) folders include ready-to-load GIS outputs. Join a review CSV to candidates.geojson by patch_id after matching the run_id. A GeoJSON feature uses WGS84 coordinates. All area calculations use the projected grid.

## Analyze a different region

**Local rasters.** Supply three exactly aligned single-band UInt8 GeoTIFFs, north up, with square metre-based cells. Supported equal-area CRS codes are 5070, 6933, 3035, 3577 and 8857. Reserve 255 for gaps. Values outside the declared legend are rejected. The binary defaults are 0 for other and 1 for target.

```sh
python -m bcr local --maps t0.tif t1.tif t2.tif --years 2021 2022 2023 --classes 0 1 --targets 1 --name "Pilot" --out run-local
```

**Earth Engine.** Use a registered project with access to Earth Engine. Set a small longitude/latitude bounding box in west, south, east, north order or pass a local GeoJSON Polygon/MultiPolygon with `--aoi`. Choose three complete calendar years from 2016 onward. Omit `--login` if already authenticated.

```sh
python -m pip install -r requirements-earth.txt
python -m bcr earth --login --project YOUR_PROJECT_ID --bbox -97.58 30.19 -97.52 30.25 --years 2022 2023 2024 --name "Pilot" --out run-earth
```

The optional adapter uses annual Dynamic World built-class votes and Sentinel-2 surface reflectance medians at 10 m. Definitions differ from the NLCD examples. The Earth Engine graph and response contract were tested offline. Live access and quota depend on the configured project. See [input and processing notes](docs/methods.md).

## Reproduce the model experiment

```sh
python -m pip install -r requirements-train.txt
python -m bcr.train --out run-training --device auto
```

The self-contained notebook can also retrain on CPU or available CUDA hardware. Its inference path uses NumPy. Read the [model card](docs/model-card.md) before interpreting rankings. The optional CNN is limited to the bundled 2022–24 examples with classes 22–24.

## Validation and data

Run `python scripts/release.py run-five` to recreate all five examples. With a Python installation that provides PyQGIS and GDAL, run `python scripts/qgis_check.py run-five`. The [QGIS check](docs/geometry.json) rebuilt 950 footprints across five overlapping runs. The independent check verifies geometry and counts. It does not establish land-cover accuracy. Rebuild the notebook with `python scripts/build_notebook.py`.

U.S. Geological Survey, 2024, [Annual NLCD Collection 1 Science Products](https://doi.org/10.5066/P94UXNTS), U.S. Geological Survey data release. Contains modified Copernicus Sentinel data (2021–2024). [Attribution and licenses](DATA.md) · [Version history](CHANGELOG.md) · [Contributing](CONTRIBUTING.md).

## License

The original software is provided under the [MIT License](LICENSE). Source imagery, derived geospatial data and third-party components retain their own terms. See [DATA.md](DATA.md) for credits.
