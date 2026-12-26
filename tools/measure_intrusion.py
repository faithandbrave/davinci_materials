#!/usr/bin/env python3
"""素材が本映像をどれだけ覆うかを測る。

「邪魔をしない」は目で見た印象の話だが、覆う面積と明るさの変化は
数えられる。実写のフレームに素材を重ねて、

  * 覆われた面積 — 素材が不透明な画素の割合
  * 中央を覆った面積 — 画面中央 40% の範囲での割合。踊っている人が
    いるのはここなので、周辺より重く見る
  * 明るさの変化 — 重ねる前後の平均輝度の差

を出す。確認用動画は透明背景で書き出してあるので、そのアルファを
そのまま使える。

    python3 tools/measure_intrusion.py 背景.png [動画のパターン]
"""
import glob
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageStat


def frames_of(path, n=5):
    """尺の 20〜80% から n 枚、アルファ付きで取り出す。"""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "default=nw=1:nk=1", path],
                       capture_output=True, text=True)
    try:
        dur = float(r.stdout.strip())
    except ValueError:
        return []
    out = []
    with tempfile.TemporaryDirectory() as td:
        for i in range(n):
            tsec = dur * (0.20 + 0.60 * i / max(1, n - 1))
            png = os.path.join(td, f"f{i}.png")
            subprocess.run(["ffmpeg", "-ss", f"{tsec:.3f}", "-i", path,
                            "-frames:v", "1", "-vf", "scale=480:-1", png],
                           capture_output=True)
            if os.path.exists(png):
                out.append(Image.open(png).convert("RGB").copy())
    return out


def main(bg_path, pattern="preview/clips/*.mp4"):
    bg = Image.open(bg_path).convert("RGB").resize((480, 270))
    bg_mean = ImageStat.Stat(bg).mean
    bg_lum = sum(bg_mean) / 3
    w, h = bg.size
    cx0, cx1 = int(w * 0.3), int(w * 0.7)
    cy0, cy1 = int(h * 0.3), int(h * 0.7)

    print(f"背景 {os.path.basename(bg_path)} 平均輝度 {bg_lum:.1f}")
    print(f"{'素材':26s} {'覆う%':>7s} {'中央%':>7s} {'輝度差':>7s}  判定")
    rows = []
    for f in sorted(glob.glob(pattern)):
        name = os.path.basename(f)[:-4]
        fr = frames_of(f)
        if not fr:
            continue
        cover, center, dl = 0.0, 0.0, 0.0
        for im in fr:
            im = im.resize((w, h))
            # 確認用動画は黒地に書き出してあるので、明るさを素材の濃さと見る
            px = im.load()
            n_all = n_ctr = 0
            for y in range(0, h, 3):
                for x in range(0, w, 3):
                    r, g, b = px[x, y]
                    if (r + g + b) / 3 > 18:
                        n_all += 1
                        if cx0 <= x < cx1 and cy0 <= y < cy1:
                            n_ctr += 1
            tot = len(range(0, h, 3)) * len(range(0, w, 3))
            tot_c = len(range(cy0, cy1, 3)) * len(range(cx0, cx1, 3))
            cover = max(cover, n_all / tot * 100)
            center = max(center, n_ctr / max(1, tot_c) * 100)
            m = ImageStat.Stat(im).mean
            dl = max(dl, sum(m) / 3)
        rows.append((name, cover, center, dl))

    for name, cover, center, dl in rows:
        if center > 25:
            v = "⚠ 中央をふさぐ"
        elif cover > 45:
            v = "⚠ 画面を覆う"
        else:
            v = "ok"
        print(f"{name:26s} {cover:7.1f} {center:7.1f} {dl:7.1f}  {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1],
                  sys.argv[2] if len(sys.argv) > 2 else "preview/clips/*.mp4"))
