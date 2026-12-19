# Model card · RGB change ranking 1.0

## Intended use

The model ranks candidate locations for human inspection in the two 2022–2024 NLCD examples. It takes two dated RGB crops. The third-year label does not enter the CNN. The score is a model response, with no calibration to a probability or validated construction label. A failed quality mask leaves a missing score. The mean over usable cells supplies the patch score, with scored and total cell counts shown together. Nothing in the score changes mapped area or polygon geometry.

## Training and evaluation

Training uses only Austin 2021 → 2022 map entry labels. Every eligible 30 m centre cell needs nine usable RGB samples at 10 m on both dates, with SCL in 4, 5 or 6. Neighbourhood edges may still include poor observations. The inputs are before, after and absolute RGB differences. Three convolutions process a 9 × 9 pixel neighbourhood. Positive weighting offsets the sampled 731 entries and 5,848 other cells. Training used AdamW, seed 17 and 15 epochs. The trained weights are a NumPy archive loaded with pickle disabled.

The evaluation compares the 2022 → 2023 ranking with a mean absolute RGB difference baseline. Each ranks all eligible initially non-target cells, including negatives. This diagnostic differs from the viewer, which ranks existing candidate patches. The table counts matched NLCD entries among the top 1% of eligible cells. Higher average precision is better.

| Site | Eligible | Entry labels | Top 1% cells | CNN matches | RGB matches | CNN AP | RGB AP |
|---|---:|---:|---:|---:|---:|---:|---:|
| Austin | 140,506 | 141 | 1,406 | 51 | 17 | 0.0320 | 0.0069 |
| Aurora | 30,337 | 864 | 304 | 104 | 13 | 0.1858 | 0.0287 |

Austin shares both geography and 2022 with training. Aurora uses different geography. Neither site supplies independent building-construction labels. Austin loses two mapped entries to the image-quality rule. In Aurora, 200 of the 304 highest-ranked cells do not match an NLCD entry. These limitations make unreviewed decisions inappropriate. No generalization is claimed for other countries, imagery products, minimum mapping units or years.

## Reproduction

The notebook can retrain using RETRAIN. The local command is `python -m bcr.train --out run-training --device auto`. With PyTorch 2.16.0 CPU on Linux, a separate notebook run reproduced the stored weights byte for byte. The maximum observed difference between native training inference and exported NumPy scores was 3.28 × 10⁻⁷. GPU results may differ. See [measured results](../models/metrics.json).
