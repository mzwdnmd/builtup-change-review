"""Four-neighbour change and follow-up logic shared by the two examples."""

from collections import deque

import numpy as np

MAX_PATCHES = 1000


def components(mask):
    """Yield four-connected patches in row-major seed order."""
    left = mask.copy()
    h, w = left.shape
    for sy, sx in zip(*np.nonzero(mask), strict=False):
        if not left[sy, sx]:
            continue
        left[sy, sx] = False
        q = deque([(int(sy), int(sx))])
        pixels = []
        while q:
            y, x = q.popleft()
            pixels.append((y, x))
            for r, c in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= r < h and 0 <= c < w and left[r, c]:
                    left[r, c] = False
                    q.append((r, c))
        yield pixels


def analyze(a, pixel_ha):
    # Delineate on the valid T0/T1 pair. Keep T2 gaps inside the candidate.
    labels = np.zeros(a.shape[1:], dtype=np.int32)
    rows = []
    for i, px in enumerate(components((a[0] == 0) & (a[1] == 1)), 1):
        if i > MAX_PATCHES:
            raise ValueError("Over 1,000 candidates. Use a smaller area.")
        ys, xs = zip(*px, strict=False)
        labels[ys, xs] = i
        v = a[2, ys, xs]
        k, r, u = [int(np.count_nonzero(v == val)) for val in (1, 0, 255)]
        n = len(px)
        if u == n:
            flag = "NO_FOLLOWUP"
        elif k == n:
            flag = "REPEATED"
        elif r == n:
            flag = "REVERSED"
        else:
            flag = "MIXED"
        rows.append(
            dict(
                patch_id=f"P{i:03d}",
                flag=flag,
                pixels=n,
                area_ha=round(pixel_ha * n, 8),
                repeated_px=k,
                reversed_px=r,
                unknown_px=u,
                t2_valid_pct=round(100 * (k + r) / n, 3),
            )
        )
    return labels, rows
