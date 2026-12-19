"""Two-date CNN. Only read numerical arrays. No pickle, no model downloads."""

from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "models" / "rgb-change-v1.npz"


def read_rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def channels(one, two):
    if (
        one.shape != two.shape
        or one.ndim != 3
        or one.shape[2] != 3
        or any(k % 3 for k in one.shape[:2])
    ):
        raise ValueError("Expected equal 10 m RGB arrays on a 3:1 grid.")
    a = one.astype("float32") / 128 - 1
    b = two.astype("float32") / 128 - 1
    return np.concatenate([a, b, np.abs(b - a)], axis=2)


def clear_cells(masks):
    valid = np.logical_and.reduce([np.isin(m, [4, 5, 6]) for m in masks])
    h, w = valid.shape
    # The centre cell must have nine usable 10 m samples in both dates.
    return valid.reshape(h // 3, 3, w // 3, 3).all(axis=(1, 3))


def predict(one, two, path=DEFAULT):
    x = channels(one, two)
    h, w = x.shape[0] // 3, x.shape[1] // 3
    with np.load(path, allow_pickle=False) as weights:
        for i, stride in enumerate((3, 1, 1)):
            kernel, bias = weights[f"w{i}"], weights[f"b{i}"]
            k = kernel.shape[-1]
            if i == 1:
                x = np.pad(x, ((1, 1), (1, 1), (0, 0)), mode="edge")
            z = np.lib.stride_tricks.sliding_window_view(x, (k, k), axis=(0, 1))[
                ::stride, ::stride
            ]
            z = z.reshape(h * w, -1)
            x = (z @ kernel.reshape(len(bias), -1).T + bias).reshape(h, w, -1)
            if i < 2:
                np.maximum(x, 0, out=x)
    return 1 / (1 + np.exp(-np.clip(x[:, :, 0], -30, 30)))
