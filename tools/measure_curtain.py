#!/usr/bin/env python3
"""幕の連番 PNG を測って、見た目の印象を数字で裏取りする。

    python3 tools/measure_curtain.py media/curtain_hd

見るだけだと「なんとなく安い」で止まってしまうので、次の 4 つを測る。

coverage  フレームごとの不透明率。頭と尻に何も起きていない区間があるか。
          実際、ここで冒頭 30 フレームが完全な静止画だと分かった。
speed     中央の開き幅が 1 フレームあたり何 % 進むか。値が一定なら
          抑揚がない（＝ヌルヌル動いて見える）。
lag       内側の縁が画面を抜ける時刻を、高さ 22% / 50% / 88% で比べる。
          差が大きいほど裾が遅れて引きずられている。実物の緞帳は 4〜8 フレーム。
alpha     半透明画素の幅と、縁の画素値。アルファがストレートか乗算済みかを
          見分ける。Blender はストレートで書くので、Resolve 側の設定が要る。
"""

from __future__ import annotations

import argparse
import glob
import os
import sys

from PIL import Image

SMALL = (192, 108)
WIDE = (384, 216)


def frames(folder: str):
    paths = sorted(glob.glob(os.path.join(folder, "*.png")))
    if not paths:
        sys.exit(f"PNG が見つからない: {folder}")
    return paths


def coverage(paths, step=1):
    print("== coverage: 不透明率と中央の開き幅 ==")
    print("frame  opaque%   gap%")
    prev_gap = None
    flat_head = flat_tail = 0
    rows = []
    for i, path in enumerate(paths[::step], start=1):
        im = Image.open(path).convert("RGBA")
        a = im.getchannel("A").resize(SMALL)
        px = list(a.getdata())
        w, h = SMALL
        cov = sum(1 for p in px if p > 8) / len(px) * 100
        mid = h // 2
        row = [px[mid * w + x] for x in range(w)]
        gap = sum(1 for p in row if p <= 128) / w * 100
        rows.append((i * step, cov, gap))
        prev_gap = gap
    for n, cov, gap in rows:
        print(f"{n:5d}  {cov:7.2f}  {gap:5.1f}")
    # 動きが無い区間を数える
    for _, cov, gap in rows:
        if abs(gap - rows[0][2]) < 0.6:
            flat_head += 1
        else:
            break
    for _, cov, gap in reversed(rows):
        if abs(gap - rows[-1][2]) < 0.6:
            flat_tail += 1
        else:
            break
    print(f"\n動きのない頭 = {flat_head * step} フレーム, 尻 = {flat_tail * step} フレーム")
    return rows


def speed(rows):
    print("\n== speed: 開き幅の 1 フレームあたりの増分 ==")
    deltas = []
    for (n0, _, g0), (n1, _, g1) in zip(rows, rows[1:]):
        d = (g1 - g0) / max(1, n1 - n0)
        deltas.append((n1, d))
    moving = [d for _, d in deltas if d > 0.2]
    for n, d in deltas:
        if d > 0.2:
            print(f"{n:5d}  {d:+6.2f} %/frame")
    if moving:
        lo, hi = min(moving), max(moving)
        print(f"\n最小 {lo:.2f} / 最大 {hi:.2f} %/frame  比 = {hi / max(lo, 1e-6):.2f}")
        print("比が 2 倍に届かないと、抑揚は画面に出ていない")


def lag(paths, step=4):
    print("\n== lag: 内側の縁の位置（高さ別）==")
    print("frame   @22%   @50%   @88%")
    for i, path in enumerate(paths[::step], start=1):
        im = Image.open(path).convert("RGBA")
        a = im.getchannel("A").resize(WIDE)
        px = a.load()
        w, h = WIDE
        out = []
        for frac in (0.22, 0.50, 0.88):
            y = int(frac * (h - 1))
            x = 0
            while x < w and px[x, y] > 128:
                x += 1
            out.append(x / w * 100)
        print(f"{i * step:5d}  " + "  ".join(f"{v:5.1f}" for v in out))


def alpha_edge(path):
    print(f"\n== alpha: {os.path.basename(path)} の縁 ==")
    im = Image.open(path).convert("RGBA")
    px = im.load()
    w, h = im.size
    y = h // 2
    partial = [x for x in range(w) if 8 < px[x, y][3] < 248]
    print(f"中央行の半透明画素 = {len(partial)} px")
    if not partial:
        print("縁がすべて不透明か完全透明。モーションブラーが効いていない可能性")
        return
    x0 = partial[0]
    print("x, R, G, B, A:")
    for x in range(max(0, x0 - 2), min(w, x0 + 8)):
        r, g, b, a = px[x, y]
        print(f"  {x:5d}  {r:4d} {g:4d} {b:4d} {a:4d}")
    r, g, b, a = px[partial[len(partial) // 2], y]
    if a < 200 and max(r, g, b) > a + 40:
        print("\n→ ストレートアルファ（色が alpha で割られていない）。")
        print("  Resolve ではクリップ属性の Alpha Mode を Straight にすること。")
    else:
        print("\n→ 乗算済みアルファの可能性。Resolve では Premultiplied にすること。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--step", type=int, default=4)
    ap.add_argument("--only", choices=("coverage", "speed", "lag", "alpha"))
    args = ap.parse_args()

    paths = frames(args.folder)
    print(f"{len(paths)} フレーム: {args.folder}\n")

    if args.only in (None, "coverage", "speed"):
        rows = coverage(paths, args.step)
        if args.only in (None, "speed"):
            speed(rows)
    if args.only in (None, "lag"):
        lag(paths, args.step)
    if args.only in (None, "alpha"):
        alpha_edge(paths[len(paths) // 2])


if __name__ == "__main__":
    main()
