# Contributing

Start with a reproducible example. Please include a small synthetic or redistributable input, dates, legend, map projection, expected output and observed discrepancy. Remove client coordinates, secrets and authentication output.

Run `python -m unittest discover -s tests -v` at the project root. Earth Engine graph testing uses the optional SDK with a local registry. The legacy tests run in the legacy directory with the GDAL Python bindings. Use `python scripts/build_notebook.py` after updating packaged code or assets. Rebuild the demo with `python scripts/release.py run-five` and review the five outputs before replacing demo/index.html.

Priority contributions include dated independent reference observations, uncertainty communication, Windows testing and usability evidence. A small reviewer pilot should compare the same evidence, similar case difficulty and equal time budgets. Counterbalance assigned sites, record unresolved cases and report disagreements alongside elapsed time.
