# Sources and attribution

## Frozen public examples

U.S. Geological Survey, 2024, Annual NLCD Collection 1 Science Products, U.S. Geological Survey data release, [doi:10.5066/P94UXNTS](https://doi.org/10.5066/P94UXNTS). The [USGS archive](https://www.usgs.gov/centers/eros/science/usgs-eros-archive-land-cover-annual-nlcd-collection-1-land-cover) provides the public-domain source and [MRLC](https://www.mrlc.gov/data/legends/annual-nlcd-land-cover-legend) documents its legend.

Contains modified Copernicus Sentinel data (2021–2024). Sentinel-2 Level-2A true-colour and scene classification layers were accessed via [Earth Search](https://earth-search.aws.element84.com/v1/) and cropped, resampled and compressed. Review the [Copernicus data terms](https://dataspace.copernicus.eu/terms-and-conditions).

- [Austin sources](data/austin/sources.json) record exact service exports, imagery product identifiers, STAC URLs, object IDs and SHA-256 hashes.
- [Aurora sources](data/aurora/sources.json) follow the same schema.
- The legacy example uses synthetic grids at arbitrary coordinates. Its labels do not describe the real landscape.
- Model parameters are experimental outputs trained on a subset of the Austin clips. Their [model card](docs/model-card.md) describes the intended use and limitations.

## Optional user-generated Earth Engine results

[Dynamic World V1](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1) is distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This dataset is produced for the Dynamic World Project by Google in partnership with National Geographic Society and the World Resources Institute. The adapter creates annual built-class vote masks, clips them to a supplied polygon and derives patch geometry. No Dynamic World imagery is bundled in the frozen example set.

[Sentinel-2 harmonized surface reflectance](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED) provides annual contextual medians. Retain the attribution in the generated report and manifest with the selected years when redistributing results.

The code license and third-party data terms are separate. No license is asserted over user-supplied inputs. Avoid publishing private locations, observations or credentials.
