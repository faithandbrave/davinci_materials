#!/usr/bin/env python3
"""確認用動画が「何かを描いているか」を機械的に見る。

38 本を目で全部見ると見落とすので、真っ黒のまま終わるものと、
逆に画面を覆い尽くすものを拾う。

時刻を指定してフレームを取り出すこと。`select` フィルタで間引くと、
うまく効かなかったときに先頭フレームだけが出てくる。素材はどれも
先頭が透明なので、全部「真っ黒」と報告されて意味がなくなる。
"""
import glob
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageStat


def probe_duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def sample(path, n=7):
    """尺の 15%〜85% を等間隔に取る。両端は出入りで暗い。"""
    dur = probe_duration(path)
    if dur <= 0:
        return []
    out = []
    with tempfile.TemporaryDirectory() as td:
        for i in range(n):
            tsec = dur * (0.15 + 0.70 * i / max(1, n - 1))
            png = os.path.join(td, f"f{i}.png")
            subprocess.run(["ffmpeg", "-ss", f"{tsec:.3f}", "-i", path,
                            "-frames:v", "1", "-vf", "scale=200:-1", png],
                           capture_output=True)
            if os.path.exists(png):
                st = ImageStat.Stat(Image.open(png).convert("L"))
                out.append((st.mean[0], st.extrema[0][1]))
    return out


def main(pattern="preview/clips/*.mp4"):
    bad = 0
    print(f"{'素材':26s} {'平均輝度':>8s} {'最大輝度':>8s}  判定")
    for f in sorted(glob.glob(pattern)):
        name = os.path.basename(f)[:-4]
        s = sample(f)
        if not s:
            print(f"{name:26s} {'-':>8s} {'-':>8s}  読めない")
            bad += 1
            continue
        m = max(x for x, _ in s)
        mx = max(y for _, y in s)
        if mx < 30:
            v, bad = "⚠ ほぼ真っ黒", bad + 1
        elif m > 170:
            v, bad = "⚠ 画面を覆っている", bad + 1
        else:
            v = "ok"
        print(f"{name:26s} {m:8.1f} {mx:8d}  {v}")
    print(f"\n気になるもの {bad} 件")
    return 1 if bad else 0


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "preview/clips/*.mp4"
    # ディレクトリを渡されたら、その中の mp4 を見る。
    # 以前はパターンとしてしか扱わず、ディレクトリを渡すと
    # 1 文字ずつ名前として扱って「読めない」と報告していた。
    # 気になるもの 1 件と出るので、本物の不具合と見分けがつかない。
    if os.path.isdir(arg):
        arg = os.path.join(arg, "*.mp4")
    sys.exit(main(arg))
