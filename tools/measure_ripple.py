#!/usr/bin/env python3
"""裾のバタつきを数値で測る。

素朴に「フレーム間の差」を測ると、布を硬くしたときにひだの輪郭が
鮮明になるぶん高周波成分が増え、揺れが減っているのに悪化と出る。
測りたいのは見た目の細かさではなく動きなので、裾の輪郭そのものを
追いかける。

各フレームでアルファから裾の輪郭 y(x) を取り、時間方向の 2 階差分
（加速度）の大きさを平均する。一定の速さで開いていくだけなら
2 階差分は 0 に近い。布がバタつくと大きくなる。
"""
import glob
import sys

from PIL import Image


def hem_line(path, cols=64, top=0.55):
    """アルファの下端を列ごとに拾う。見つからない列は None。"""
    im = Image.open(path)
    im = im.getchannel("A") if im.mode in ("RGBA", "LA") else im.convert("L")
    w, h = im.size
    y0 = int(h * top)
    im = im.crop((0, y0, w, h)).resize((cols, (h - y0) // 4))
    px = im.load()
    cw, ch = im.size
    out = []
    for x in range(cw):
        y = None
        for yy in range(ch - 1, -1, -1):
            if px[x, yy] > 128:
                y = yy / ch
                break
        out.append(y)
    return out


def main(pattern, step=2):
    frames = sorted(glob.glob(pattern))[::step]
    if len(frames) < 3:
        sys.exit(f"フレームが足りない: {pattern}")
    lines = [hem_line(f) for f in frames]
    acc, n = 0.0, 0
    peak = 0.0
    for i in range(2, len(lines)):
        a, b, c = lines[i - 2], lines[i - 1], lines[i]
        vals = [abs(c[x] - 2 * b[x] + a[x])
                for x in range(len(c))
                if a[x] is not None and b[x] is not None and c[x] is not None]
        if not vals:
            continue
        m = sum(vals) / len(vals)
        acc += m
        peak = max(peak, m)
        n += 1
    avg = acc / max(1, n)
    print(f"  裾のバタつき  平均 {avg * 1000:6.2f}  最大 {peak * 1000:6.2f}  "
          f"(×10^-3 画面高, {len(frames)} フレーム)")
    return avg


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "media/curtain_hd/curtain_*.png")
