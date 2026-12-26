#!/usr/bin/env python3
"""裾の横揺れを測る。

裾が開いていく動きは、下側の帯の重心が左右へ滑らかに移動する動き。
揺れは、その滑らかな動きからのずれとして出る。そこで帯ごとの
重心を追い、移動平均を引いた残差の大きさを見る。
輪郭を追う方法は、布の長さが変わると裾が画面に出入りして
測れなくなるので使えない。
"""
import glob
import sys

from PIL import Image


def centroid(path, top=0.62, cols=96):
    im = Image.open(path)
    a = im.getchannel("A") if im.mode in ("RGBA", "LA") else im.convert("L")
    w, h = a.size
    a = a.crop((0, int(h * top), w, h)).resize((cols, 48))
    px = a.load()
    out = []
    for y in range(48):
        s = n = 0.0
        for x in range(cols):
            v = px[x, y] / 255.0
            s += v * x
            n += v
        out.append(s / n / cols if n > 2 else None)
    return out


def main(pattern, step=1, win=5):
    frames = sorted(glob.glob(pattern))[::step]
    if len(frames) < win + 2:
        sys.exit(f"フレームが足りない: {pattern}")
    series = [centroid(f) for f in frames]
    rows = len(series[0])
    tot, n, peak = 0.0, 0, 0.0
    for r in range(rows):
        vals = [s[r] for s in series]
        for i in range(win, len(vals) - win):
            seg = [v for v in vals[i - win:i + win + 1] if v is not None]
            if vals[i] is None or len(seg) < win:
                continue
            resid = abs(vals[i] - sum(seg) / len(seg))
            tot += resid
            peak = max(peak, resid)
            n += 1
    avg = tot / max(1, n)
    print(f"  裾の横揺れ  平均 {avg * 1000:6.3f}  最大 {peak * 1000:6.3f}  "
          f"(×10^-3 画面幅, {len(frames)} フレーム)")
    return avg


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "media/curtain_hd/curtain_*.png")
