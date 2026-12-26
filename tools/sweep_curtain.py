#!/usr/bin/env python3
"""幕の見た目のパラメータを振って、参考の階調にいちばん近いものを選ぶ。

    python3 tools/sweep_curtain.py --frame 14

目で見て「なんとなく違う」と言い合っていると終わらないので、参考素材から
取った階調を目標値にして、レンダーを測って比べる。

参考（ムビデコのレッドカーテン素材、幕の本体部分を切り出して計測）:
    明暗比 p95/p05 = 6.7 / 輝度 30 未満が面積の 83% / 明部 (168,0,20)

実写に重ねて使うので、参考のような平面的なベクター画には寄せない。
取るのは階調だけで、面の陰影と布の厚みは 3D のまま残す。
"""

from __future__ import annotations

import argparse
import itertools
import os
import shutil
import subprocess
import sys

from PIL import Image

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "blender", "curtain.py")

#: 参考から取った目標。完全一致は狙わない（あちらは平面のイラスト）。
TARGET = {"contrast": 6.7, "dark_pct": 83.0, "median": 15.0}


def measure(path: str, box=None):
    im = Image.open(path).convert("RGBA")
    if box:
        im = im.crop(box)
    px = im.load()
    w, h = im.size
    lum, cols = [], []
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            r, g, b, a = px[x, y]
            if a > 250:
                lum.append(0.2126 * r + 0.7152 * g + 0.0722 * b)
                cols.append((r, g, b))
    if not lum:
        return None
    order = sorted(range(len(lum)), key=lambda i: lum[i])
    lum_s = [lum[i] for i in order]
    n = len(lum_s)
    p05, p50, p95 = lum_s[int(n * 0.05)], lum_s[n // 2], lum_s[int(n * 0.95)]
    return {
        "p05": p05,
        "median": p50,
        "p95": p95,
        "contrast": p95 / max(p05, 0.5),
        "dark_pct": sum(1 for v in lum_s if v < 30) / n * 100,
        "hi": cols[order[int(n * 0.95)]],
        "lo": cols[order[int(n * 0.05)]],
    }


def score(m):
    """目標からの外れ具合。小さいほど良い。"""
    if not m:
        return 1e9
    return (
        abs(m["contrast"] - TARGET["contrast"]) / TARGET["contrast"]
        + abs(m["dark_pct"] - TARGET["dark_pct"]) / TARGET["dark_pct"]
        + abs(m["median"] - TARGET["median"]) / TARGET["median"]
    )


def render(tag, frame, opts, width, height, samples):
    out = os.path.join(ROOT, "media", "sweep", tag)
    shutil.rmtree(out, ignore_errors=True)
    cmd = [
        BLENDER, "-b", "-P", SCRIPT, "--",
        "--out", out, "--still", str(frame),
        "--width", str(width), "--height", str(height),
        "--samples", str(samples), "--subdiv-x", "72", "--subdiv-z", "48",
        "--pleat-amp", "0.28", "--fill", "30",
    ]
    for k, v in opts.items():
        cmd += [f"--{k.replace('_', '-')}", str(v)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    path = os.path.join(out, f"still_{frame:04d}.png")
    if not os.path.exists(path):
        print(r.stdout[-800:], r.stderr[-800:])
        return None
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", type=int, default=14)
    ap.add_argument("--width", type=int, default=800)
    ap.add_argument("--height", type=int, default=450)
    ap.add_argument("--samples", type=int, default=32)
    args = ap.parse_args()

    grid = {
        "key_size": (4.0, 0.9),
        "exposure": (-1.9, -2.5),
        "key": (2340, 4200),
        "rake": (520, 1400),
    }
    keys = list(grid)
    combos = list(itertools.product(*(grid[k] for k in keys)))
    print(f"{len(combos)} 通りを試す（frame {args.frame}）\n")

    results = []
    for i, values in enumerate(combos, start=1):
        opts = dict(zip(keys, values))
        tag = f"s{i:02d}"
        path = render(tag, args.frame, opts, args.width, args.height, args.samples)
        m = measure(path) if path else None
        sc = score(m)
        results.append((sc, opts, m, path))
        if m:
            print(
                f"{tag} " + " ".join(f"{k}={v}" for k, v in opts.items())
                + f"\n     明暗比 {m['contrast']:5.2f}  暗部 {m['dark_pct']:5.1f}%"
                f"  中央 {m['median']:5.1f}  明部 {m['hi']}  スコア {sc:.3f}"
            )
        else:
            print(f"{tag} 失敗")

    results.sort(key=lambda r: r[0])
    print("\n=== 目標に近い順 ===")
    for sc, opts, m, path in results[:4]:
        print(f"{sc:.3f}  {opts}\n       {path}")


if __name__ == "__main__":
    main()
