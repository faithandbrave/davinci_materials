#!/usr/bin/env python3
"""モチーフの形だけを PNG に描いて確かめる。

    python3 tools/preview_motifs.py -o /tmp/motifs.png

Fusion に入れて Resolve で描かせると 1 往復が重いので、同じポリラインを
こちらでラスタライズして形だけ先に詰める。Fusion と同じベジェの解釈
（各点の RX/RY が次の点への制御点、LX/LY が前の点からの制御点）に合わせてある。
"""

from __future__ import annotations

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw  # noqa: E402

import parts  # noqa: E402


def flatten(points, closed, steps=24):
    """ベジェのポリラインを折れ線に落とす。"""
    pts = list(points)
    if not pts:
        return []
    pairs = list(zip(pts, pts[1:] + ([pts[0]] if closed else [])))
    out = [(pts[0]["X"], pts[0]["Y"])]
    for a, b in pairs:
        ax, ay = a["X"], a["Y"]
        bx, by = b["X"], b["Y"]
        if a.get("Linear") and b.get("Linear"):
            out.append((bx, by))
            continue
        c1 = (ax + a.get("RX", 0.0), ay + a.get("RY", 0.0))
        c2 = (bx + b.get("LX", 0.0), by + b.get("LY", 0.0))
        for i in range(1, steps + 1):
            t = i / steps
            u = 1 - t
            x = u**3 * ax + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t**3 * bx
            y = u**3 * ay + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t**3 * by
            out.append((x, y))
    return out


def draw_motif(draw, fn, cx, cy, scale, px_per_unit, label_angle=0.0):
    gold = (216, 187, 128, 255)
    for points, closed, stroke in fn(scale, label_angle):
        flat = flatten(points, closed)
        screen = [(cx + x * px_per_unit, cy - y * px_per_unit) for x, y in flat]
        if len(screen) < 2:
            continue
        if stroke is None:
            draw.polygon(screen, fill=gold)
        else:
            w = max(1, int(stroke * px_per_unit))
            draw.line(screen, fill=gold, width=w, joint="curve")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", default="/tmp/motifs.png")
    ap.add_argument("--px", type=int, default=9000, help="1 シェイプ単位あたりの画素数")
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()

    cols = len(parts.MOTIFS)
    cell = 420
    img = Image.new("RGBA", (cell * cols, cell + 46), (18, 18, 20, 255))
    draw = ImageDraw.Draw(img)

    for i, (name, fn, count, fscale) in enumerate(parts.MOTIFS):
        cx = cell * i + cell // 2
        cy = cell // 2 + 40
        draw_motif(draw, fn, cx, cy, args.scale * fscale, args.px)
        draw.text((cell * i + 14, 14), f"{name}  (x{count})", fill=(230, 230, 230, 255))
        draw.line([(cell * (i + 1), 0), (cell * (i + 1), img.height)],
                  fill=(60, 60, 64, 255))

    img.save(args.out)
    print(f"wrote {args.out}  {img.size[0]}x{img.size[1]}")


if __name__ == "__main__":
    main()
