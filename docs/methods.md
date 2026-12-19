# Methods and limits

## What enters a candidate

Given three ordered maps of a common legend, code each cell as other, target or unknown. The first two dates must be valid. A move from other to target qualifies for review. Exit counts use the opposite transition on the same valid pair. Group cells by shared edges. Diagonal contacts remain separate. A missing third observation leaves the original footprint intact. Set REPEATED, REVERSED or NO_FOLLOWUP when all cells have the corresponding state. Use MIXED for every other combination.

Areas are the pixel count multiplied by the square of the cell width in metres and divided by 10,000. Net mapped change subtracts the area of all valid exits. Ratios of repeated labels measure temporal agreement within a product. Accuracy requires independent reference labels.

## Grid and site selection

Austin covers −154995 to −142995 m east and 789015 to 801015 m north. Aurora covers −738855 to −732855 m east and 1896555 to 1902555 m north. The native NLCD service uses WGS84 Albers. All annual categorical arrays were reprojected onto EPSG:5070 with nearest-neighbour sampling, preserving identical numeric bounds. The number of changed values was zero in each bundled grid.

The 2021–23 maps use C1V0 and 2024 uses C1V1. The [USGS dictionary](https://www.usgs.gov/centers/eros/science/annual-nlcd-product-suites-data-dictionary) discusses comparability within a collection. A change of minor version affects the follow-up map. Moving the analysis to 2021–23 changes both the time window and version composition. This sensitivity run cannot isolate the version effect. Including class 21 also changes the eligible initial population. Avoid matching IDs across different runs.

The Sentinel-2 RGBs show one October acquisition per year. Austin uses tile 14RPU on 2021-10-31, 2022-10-01, 2023-10-16 and 2024-10-10. Aurora uses tile 13TEE on 2022-10-08, 2023-10-08 and 2024-10-07. True-colour data use bilinear resampling to the common 10 m display grid. The original 20 m scene classifications use nearest-neighbour resampling. A crop may include mixed cells, registration offsets, shadows and seasonal changes. A single day cannot document the full year.

## Custom regions and scale

- The browser exports a grid-aligned rectangle as a densified WGS84 boundary with interpolated coordinates. The Python run transforms the polygon and selects pixel centres. The notebook and CLI rebuild connectivity after clipping. Polygons can split. Edge flags indicate a clip or coverage boundary. An AOI wider than an input grid yields only the overlapping cells.
- In the Earth Engine branch, use [a registered project and authentication](https://developers.google.com/earth-engine/guides/auth). The notebook loads maps for the drawing step only when requested. The EPSG:6933 grid uses square 10 m pixels. Choose at most 1,000,000 cells, 3,000 pixels per side for a remote request, and at most 1,000 patches per run. Use a smaller AOI for larger or highly fragmented landscapes. Antimeridian crossings and polar data outside ±86° are unsupported.
- For each calendar year, use the share of valid Dynamic World labels equal to 6. At least three observations and ≥60% votes are required for built, ≤40% for other. The middle band and missing data are unknown. An annual Sentinel-2 median uses SCL values 4, 5 and 6. Black areas in Earth Engine imagery indicate unavailable samples. Compare like-for-like products only.
- Local files must have the same CRS, transform and dimensions. Use 255 or a source mask for missing data and specify the entire valid class list. Source paths and credentials stay outside the manifest. Files with user-supplied geography contain coordinates and may require private handling.

## Audit trail

The manifest records class rules, computing versions, source data, grid and run ID. Every polygon must match its pixel area. WGS84 output is projected back and rasterized to check every candidate ID. GeoJSON coordinates are longitude then latitude. Reviewed CSV and GeoJSON include action and note fields. The browser rejects decisions associated with other runs. A downloaded HTML report includes a separate ledger for entered notes.

The independent PyQGIS script uses the frozen source cells and a separate component grouping routine, then compares per-feature symmetric difference and area with a 0.5 m² tolerance. Maximum observed symmetric difference across five runs was 0.277 m². The runs reuse study sites and measure numerical consistency.
