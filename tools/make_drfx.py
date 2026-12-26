#!/usr/bin/env python3
"""テンプレートを .drfx にまとめる。

    python3 tools/make_drfx.py
    python3 tools/make_drfx.py --no-thumbs   # サムネイルを作り直さない

.drfx は DaVinci Resolve のテンプレート配布形式で、正体は無圧縮の ZIP。
マニフェストも署名もなく、フォルダ構造だけで成立している。

    Edit/Titles/<カテゴリ>/<名前>.setting     ノードグラフ本体
    Edit/Titles/<カテゴリ>/<名前>.wide.png     一覧に出る絵 52x29
    Edit/Titles/<カテゴリ>/<名前>.wide@2x.png  同 Retina 用 104x58

ダブルクリックすると Resolve が開き、
~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Templates/
へ展開される。渡す相手にパスを辿らせずに済むので、配布はこの形にする。

サムネイルは Resolve に 1 フレームだけ書き出させて縮小する。Resolve を
起動したまま実行すること。--no-thumbs なら Resolve は要らない。
"""

from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from render_previews import (  # noqa: E402
    all_jobs, connect, open_work_project,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATEGORY = "Elegant Dance"
PACKAGE = "Elegant Dance"

#: 書き出す書体の組。main が --fonts から設定する。
#:
#: --fonts win でサムネイルを撮ると、その書体が手元の Mac に無い場合は
#: その行だけ写らない。Fusion は無いフォントを代替表示しないため。
#: Windows の実機では正しく出るので、サムネイルの見栄えだけの問題。
#: 気になるなら --no-thumbs で作って、Windows 機で撮り直す。
FONT_SET = "mac"
WIDE = (52, 29)
WIDE2X = (104, 58)

#: サムネイルに使うフレーム（クリップ 120 フレームのうち）。
#: 装飾が開ききって、まだ消え始めていないあたり。
THUMB_FRAME = 60
#: テンプレートごとの、見栄えのするモチーフ
THUMB_MOTIF = {
    "01 Sprig": 2,
    "02 Sprig Lower Third": 2,
    "03 Vine Divider": 1,
    "04 Vine Divider Corner": 3,
    "05 Wreath": 2,
}
#: Generators は Titles と入れ方の API が違う
GENERATORS = {"10", "20", "21", "22", "23", "30", "31", "32",
              "35", "36", "40", "41", "60"}


def build_settings(stage: str):
    """build.py を走らせて .setting を stage に出す。

    build.py が Titles / Generators に振り分けるので、こちらは
    Edit/ 相当のディレクトリを渡すだけでよい。
    """
    dest = os.path.join(stage, "Edit")
    os.makedirs(dest, exist_ok=True)
    subprocess.run(
        [sys.executable, os.path.join(ROOT, "build.py"), "--out", dest,
         "--fonts", FONT_SET],
        check=True, cwd=ROOT,
    )
    # ロゴのテンプレートは setting:/Images/... で仮ロゴを参照する。
    # .setting と同じ階層の Images/ に置かないと、差し替える前が真っ黒になる。
    for kind in ("Titles", "Generators"):
        folder = os.path.join(dest, kind, CATEGORY)
        if not os.path.isdir(folder):
            continue
        img = os.path.join(folder, "Images")
        os.makedirs(img, exist_ok=True)
        shutil.copy2(os.path.join(ROOT, "assets", "logo_placeholder.png"), img)
    # 使い方を同梱する。入れたあとテンプレート置き場を開けば読める
    guide = os.path.join(ROOT, "GUIDE.md")
    if os.path.exists(guide):
        for kind in ("Titles",):
            folder = os.path.join(dest, kind, CATEGORY)
            if os.path.isdir(folder):
                shutil.copy2(guide, os.path.join(folder, "使い方.md"))
    return dest


def kind_of(folder: str) -> str:
    """置き場所から種類を決める。

    番号の一覧を手で持つと、テンプレートを足したときに必ず入れ忘れる。
    実際にどのフォルダへ書かれたかで判断する。
    """
    parts = os.path.normpath(folder).split(os.sep)
    for k in ("Titles", "Generators", "Transitions"):
        if k in parts:
            return k
    return "Titles"


def grab_thumb(proj, template, motif, workdir, kind="Titles"):
    """テンプレートの 1 フレームを PNG で書き出して、そのパスを返す。"""
    mp = proj.GetMediaPool()
    for i in range(proj.GetTimelineCount(), 0, -1):
        tl = proj.GetTimelineByIndex(i)
        if tl:
            mp.DeleteTimelines([tl])
    tl = mp.CreateEmptyTimeline("THUMB")
    if kind == "Transitions":
        # トランジションは単体では置けない。クリップを 2 本並べて、
        # そのあいだに挟む。切り替わりの途中を 1 枚撮る。
        tl.InsertFusionGeneratorIntoTimeline("25 Backdrop")
        tl.InsertFusionTitleIntoTimeline("70 Cinematic Center")
        first = tl.GetItemListInTrack("video", 1)[0]
        item = first.AddTransition({"type": template, "category": "fusion",
                                    "position": "end", "alignment": "center",
                                    "duration": 24})
    elif kind == "Generators":
        item = tl.InsertFusionGeneratorIntoTimeline(template)
    else:
        item = tl.InsertFusionTitleIntoTimeline(template)
    if item is None:
        return None
    if motif is not None:
        comp = item.GetFusionCompByIndex(1)
        tools = {v.GetAttrs().get("TOOLS_Name"): v for v in comp.GetToolList().values()}
        ctrl = tools.get("Ctrl")
        if ctrl is not None and ctrl.GetInput("Motif") is not None:
            ctrl.SetInput("Motif", motif)

    start = tl.GetStartFrame()
    # トランジションは継ぎ目（120 フレーム目）の真ん中を撮る。
    # 頭を撮っても切り替わる前の絵しか写らない。
    frame = start + (120 if kind == "Transitions" else THUMB_FRAME)
    proj.SetCurrentTimeline(tl)
    proj.DeleteAllRenderJobs()
    proj.SetCurrentRenderFormatAndCodec("png", "RGB16")
    proj.SetRenderSettings({
        "TargetDir": workdir,
        "CustomName": "thumb",
        "FormatWidth": 1920,
        "FormatHeight": 1080,
        "SelectAllFrames": False,
        "MarkIn": frame,
        "MarkOut": frame,
    })
    proj.AddRenderJob()
    proj.StartRendering()
    t0 = time.time()
    while proj.IsRenderingInProgress() and time.time() - t0 < 300:
        time.sleep(2)
    hits = sorted(glob.glob(os.path.join(workdir, "thumb*.png")))
    return hits[0] if hits else None


def write_thumbs(src_png, dest_dir, name):
    from PIL import Image

    im = Image.open(src_png).convert("RGBA")
    # 透過素材なので、一覧で見えるように暗い地に乗せる
    bg = Image.new("RGBA", im.size, (16, 16, 18, 255))
    bg.alpha_composite(im)
    for size, suffix in ((WIDE, "wide"), (WIDE2X, "wide@2x")):
        bg.resize(size, Image.LANCZOS).save(
            os.path.join(dest_dir, f"{name}.{suffix}.png")
        )


def pack(stage: str, out_path: str):
    """無圧縮 ZIP に詰める。Resolve 同梱の .drfx と同じ方式。"""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    if os.path.exists(out_path):
        os.remove(out_path)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_STORED) as z:
        for root, _dirs, files in os.walk(stage):
            for f in sorted(files):
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, stage))
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-thumbs", action="store_true")
    ap.add_argument("--fonts", default="mac", choices=("mac", "win"),
                    help="書体の組。win なら Windows 標準の書体で組む")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    global FONT_SET
    FONT_SET = args.fonts
    if args.out is None:
        suffix = "" if args.fonts == "mac" else " (Windows)"
        args.out = os.path.join(ROOT, "dist", f"{PACKAGE}{suffix}.drfx")

    stage = tempfile.mkdtemp(prefix="drfx-")
    try:
        edit = build_settings(stage)
        found = sorted(glob.glob(os.path.join(edit, "*", CATEGORY, "*.setting")))
        items = [(os.path.splitext(os.path.basename(p))[0], os.path.dirname(p))
                 for p in found]
        print(f"{len(items)} 本のテンプレート: "
              + ", ".join(n for n, _ in items))

        if not args.no_thumbs:
            app = connect()
            proj = open_work_project(app)
            work = tempfile.mkdtemp(prefix="thumb-")
            try:
                for name, folder in items:
                    # 撮影前に名前を出す。Resolve が落ちたとき、
                    # どのテンプレートで落ちたかはログの最後の行でしか
                    # 分からない。撮影後に出していると特定できない。
                    print(f"  撮影中: {name}", flush=True)
                    for f in glob.glob(os.path.join(work, "*.png")):
                        os.remove(f)
                    png = grab_thumb(proj, name, THUMB_MOTIF.get(name), work,
                                     kind_of(folder))
                    if png:
                        write_thumbs(png, folder, name)
                        print(f"  サムネイル: {name}")
                    else:
                        print(f"  サムネイル取得に失敗: {name}")
            finally:
                shutil.rmtree(work, ignore_errors=True)

        out = pack(stage, args.out)
        size = os.path.getsize(out) / 1024
        print(f"\n書き出した: {out}  ({size:.0f} KiB)")
        print("ダブルクリックすると Resolve がインストールする。")
    finally:
        shutil.rmtree(stage, ignore_errors=True)


if __name__ == "__main__":
    main()
