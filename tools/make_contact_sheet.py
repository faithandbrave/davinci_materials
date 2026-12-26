#!/usr/bin/env python3
"""収録物の一覧シートを作る。

39 本もあると、名前の表だけでは何がどれか分からない。
確認用動画から 1 枚ずつ代表フレームを取って、番号と名前を添えて並べる。
買う人が最初に見るもの。

    python3 tools/make_contact_sheet.py [出力先.png]
"""
import glob
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

CELL_W, CELL_H = 420, 236
LABEL_H = 30
COLS = 4
BG = (14, 14, 16)


def best_frame(path, td, i):
    """動きが出きったあたりを 1 枚。"""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "default=nw=1:nk=1", path],
                       capture_output=True, text=True)
    try:
        dur = float(r.stdout.strip())
    except ValueError:
        return None
    png = os.path.join(td, f"c{i}.png")
    subprocess.run(["ffmpeg", "-ss", f"{dur * 0.55:.3f}", "-i", path,
                    "-frames:v", "1", "-vf", f"scale={CELL_W}:-1", png],
                   capture_output=True)
    return png if os.path.exists(png) else None


def main(out="preview/contact_sheet.png"):
    clips = sorted(glob.glob("preview/clips/*.mp4"))
    if not clips:
        sys.exit("確認用動画がない")
    rows = (len(clips) + COLS - 1) // COLS
    sheet = Image.new("RGB", (CELL_W * COLS, (CELL_H + LABEL_H) * rows), BG)
    d = ImageDraw.Draw(sheet)
    try:
        f = ImageFont.truetype(
            "/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc", 17)
    except Exception:
        f = ImageFont.load_default()

    with tempfile.TemporaryDirectory() as td:
        for i, c in enumerate(clips):
            name = os.path.basename(c)[:-4].replace("_", " ")
            png = best_frame(c, td, i)
            x = (i % COLS) * CELL_W
            y = (i // COLS) * (CELL_H + LABEL_H)
            if png:
                im = Image.open(png).convert("RGB").resize((CELL_W, CELL_H))
                sheet.paste(im, (x, y))
            d.text((x + 10, y + CELL_H + 6), name, fill=(224, 220, 210), font=f)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sheet.save(out)
    print(f"{out}  {sheet.size[0]}x{sheet.size[1]}  {len(clips)} 本")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1
                  else "preview/contact_sheet.png"))
