"""Reproducible, optional PyTorch training for the frozen RGB model."""

import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

from .model import ROOT, channels, clear_cells, predict, read_rgb


def pair(case, y):
    path = ROOT / "data" / case
    rgb = []
    masks = []
    maps = []
    for year in (y, y + 1):
        with rasterio.open(path / f"{year}.tif") as ds:
            maps.append(ds.read(1, masked=True).filled(255))
        rgb.append(read_rgb(path / f"{year}.jpg"))
        masks.append(np.asarray(Image.open(path / f"{year}_scl.png")))
    eligible = clear_cells(masks) & (~np.isin(maps[0], [22, 23, 24, 255])) & (maps[1] != 255)
    return rgb, eligible, np.isin(maps[1], [22, 23, 24])


def evaluate(path):
    from sklearn.metrics import average_precision_score

    scores = {}
    for city in ("austin", "aurora"):
        rgb, valid, y = pair(city, 2022)
        score = predict(*rgb, path)[valid]
        diff = np.abs(rgb[1].astype("float32") - rgb[0])
        h, w = y.shape
        base = diff.reshape(h, 3, w, 3, 3).mean(axis=(1, 3, 4))[valid]
        y = y[valid]
        k = int(np.ceil(len(y) * 0.01))

        def metrics(a, y=y, k=k):
            return {
                "average_precision": round(float(average_precision_score(y, a)), 6),
                "entry_cells_in_top_1pct": int(y[np.argsort(-a, kind="stable")[:k]].sum()),
            }

        scores[city] = dict(
            eligible=len(y),
            entries=int(y.sum()),
            top_k=k,
            cnn=metrics(score),
            rgb_difference=metrics(base),
        )
    return scores


def fit(dest, device="cpu", epochs=15):
    import torch
    from torch import nn

    rng = np.random.default_rng(17)
    torch.manual_seed(17)
    torch.set_num_threads(2)
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    rgb, valid, y = pair("austin", 2021)
    pos = np.flatnonzero(valid & y)
    neg = rng.choice(np.flatnonzero(valid & ~y), size=len(pos) * 8, replace=False)
    ids = np.concatenate((pos, neg))
    # Replicating 30 m cells here matches the inference network after its first layer.
    x = channels(*rgb)
    h, w = y.shape
    padded = np.pad(
        x.reshape(h, 3, w, 3, 9), ((1, 1), (0, 0), (1, 1), (0, 0), (0, 0)), mode="edge"
    ).reshape((h + 2) * 3, (w + 2) * 3, 9)
    regions = np.lib.stride_tricks.sliding_window_view(padded, (9, 9), axis=(0, 1))[::3, ::3]
    xx = torch.tensor(regions[np.unravel_index(ids, y.shape)], device=device)
    yy = torch.tensor(y.ravel()[ids].astype("float32"), device=device)
    net = nn.Sequential(
        nn.Conv2d(9, 16, 3, stride=3),
        nn.ReLU(),
        nn.Conv2d(16, 24, 3),
        nn.ReLU(),
        nn.Conv2d(24, 1, 1),
    ).to(device)
    loss = nn.BCEWithLogitsLoss(pos_weight=torch.tensor(8.0, device=device))
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.003)
    for _ in range(epochs):
        for ix in torch.randperm(len(yy), device=device).split(128):
            optimizer.zero_grad()
            err = loss(net(xx[ix]).flatten(), yy[ix])
            err.backward()
            optimizer.step()
    dest = Path(dest)
    dest.mkdir(exist_ok=False, parents=True)
    path = dest / "rgb-change-v1.npz"
    params = {}
    for i, j in enumerate((0, 2, 4)):
        params[f"w{i}"] = net[j].weight.detach().cpu().numpy()
        params[f"b{i}"] = net[j].bias.detach().cpu().numpy()
    np.savez(path, **params)
    with torch.no_grad():
        torch_score = torch.sigmoid(net(xx).flatten()).cpu().numpy()
    delta = float(np.abs(torch_score - predict(*rgb, path).ravel()[ids]).max())
    if delta > 0.00005:
        raise RuntimeError("CPU export drift")
    result = dict(
        train="Austin 2021-2022",
        seed=17,
        epochs=epochs,
        device=device,
        torch=torch.__version__,
        positive=len(pos),
        negative=len(neg),
        max_export_difference=delta,
        test="2022-2023",
        evaluation=evaluate(path),
    )
    (dest / "metrics.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--device", choices=["cpu", "auto", "cuda"], default="cpu")
    a = p.parse_args()
    print(json.dumps(fit(a.out, a.device), indent=2))
