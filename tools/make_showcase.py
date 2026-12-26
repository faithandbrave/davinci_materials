#!/usr/bin/env python3
"""紹介用のショーケース動画を作る。

確認用動画を並べて 1 本にする。店頭に出すときや、人に見せるときに
「どんなものが入っているか」を動きで見せるためのもの。

実写は使わない。パーティの映像には参加者が写っているので、宣伝に
使うかは本人の判断が要る。ここでは素材だけを並べる。

各クリップの頭に名前を小さく焼く。見ている人が「これは何番か」を
追えないと、カタログとして機能しない。
"""
import argparse
import glob
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: 並べる順。見る人にとって意味のある並びにする。
#: 番号順だと重ねるエフェクトとタイトルが混ざって、何の一覧か伝わらない。
GROUPS = (
    ("タイトル", ("01_", "02_", "03_", "04_", "05_")),
    ("シネマ系・連絡先", ("70_", "71_", "72_", "73_")),
    ("名前テロップ", ("50_", "51_", "52_", "53_")),
    ("ロゴアニメーション", ("30_", "31_", "32_", "35_", "36_", "40_",
                            "41_", "42_", "45_", "46_", "47_", "48_", "49_")),
    ("重ねるエフェクト", ("20_", "21_", "22_", "23_")),
    ("章扉・歌詞・エンドロール", ("75_", "80_", "90_", "91_")),
    ("トランジション・その他", ("65_", "66_", "67_", "60_", "25_", "00_", "10_")),
)


def label_of(path: str) -> str:
    """"01_sprig_laurel.mp4" -> "01 Sprig Laurel"。"""
    stem = os.path.splitext(os.path.basename(path))[0]
    return " ".join(w.capitalize() if not w.isdigit() else w
                    for w in stem.split("_"))


def make_label(text: str, path: str) -> None:
    """左下に置くラベルを PNG で作る。"""
    for cand in ("/System/Library/Fonts/Supplemental/Arial.ttf",
                 "/System/Library/Fonts/Helvetica.ttc"):
        if os.path.exists(cand):
            fnt = ImageFont.truetype(cand, 28)
            break
    else:
        fnt = ImageFont.load_default()
    pad = 14
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    box = tmp.textbbox((0, 0), text, font=fnt)
    w, h = box[2] - box[0] + pad * 2, box[3] - box[1] + pad * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 90))
    ImageDraw.Draw(im).text((pad - box[0], pad - box[1]), text,
                            font=fnt, fill=(255, 255, 255, 200))
    im.save(path)


def ordered(clips):
    """GROUPS の順に並べ、どの組にも入らないものは最後に回す。"""
    out, used = [], set()
    for _title, prefixes in GROUPS:
        for p in prefixes:
            for c in sorted(clips):
                if os.path.basename(c).startswith(p) and c not in used:
                    out.append(c)
                    used.add(c)
    out += [c for c in sorted(clips) if c not in used]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", default=os.path.join(ROOT, "preview", "clips"))
    ap.add_argument("--out", default=os.path.join(ROOT, "preview",
                                                  "showcase.mp4"))
    ap.add_argument("--seconds", type=float, default=3.0,
                    help="1 本あたりの秒数。既定の確認用動画は 5 秒だが、"
                         "全部つなぐと長すぎるので頭を切り出す")
    args = ap.parse_args()

    clips = ordered(glob.glob(os.path.join(args.clips, "*.mp4")))
    if not clips:
        sys.exit(f"確認用動画が無い: {args.clips}")
    print(f"{len(clips)} 本をつなぐ")

    work = os.path.join(ROOT, "preview", ".showcase")
    os.makedirs(work, exist_ok=True)
    parts = []
    for i, c in enumerate(clips):
        dst = os.path.join(work, f"{i:03d}.mp4")
        # ffmpeg の drawtext は入っていないことがある（この Mac の
        # Homebrew 版には無い）。ラベルは PNG に描いて重ねる。
        tag = os.path.join(work, f"{i:03d}.png")
        make_label(label_of(c), tag)
        subprocess.run(
            ["ffmpeg", "-y", "-t", str(args.seconds), "-i", c, "-i", tag,
             "-filter_complex", "[0:v][1:v]overlay=48:main_h-h-48",
             "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-crf", "20", "-r", "24", "-an", dst],
            check=True, capture_output=True)
        parts.append(dst)
        print(f"  {i + 1}/{len(clips)} {label_of(c)}")

    lst = os.path.join(work, "list.txt")
    with open(lst, "w") as f:
        for p in parts:
            f.write(f"file '{os.path.basename(p)}'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0",
                    "-i", "list.txt", "-c", "copy",
                    os.path.abspath(args.out)],
                   check=True, cwd=work, capture_output=True)
    size = os.path.getsize(args.out) / 1024 / 1024
    dur = len(clips) * args.seconds
    print(f"\n書き出した: {args.out}  ({size:.0f} MB, {dur:.0f} 秒)")


if __name__ == "__main__":
    main()
