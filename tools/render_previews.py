#!/usr/bin/env python3
"""確認用の動画を、テンプレートごとに 1 本ずつ書き出す。

    python3 tools/render_previews.py                 # 全部
    python3 tools/render_previews.py --only 01 05    # 名前の頭で絞る
    python3 tools/render_previews.py --list          # 何を書き出すか見るだけ

まとめて 1 本にすると、どこが何番か探すのに巻き戻すことになる。
1 本ずつ分けておけば、直したいものだけ見直せる。

DaVinci Resolve を起動したまま実行する。毎回タイムラインを作り直すので
残骸は残らない。書き出し先は preview/clips/（Git では追跡しない）。
"""

from __future__ import annotations

import argparse
import os
import sys
import time

RESOLVE_MODULES = (
    "/Library/Application Support/Blackmagic Design/DaVinci Resolve"
    "/Developer/Scripting/Modules"
)

#: (テンプレート名, モチーフ番号 or None, 書き出す名前)
JOBS = [
    ("01 Sprig", 0, "01_sprig_laurel"),
    ("01 Sprig", 1, "01_sprig_tulip"),
    ("01 Sprig", 2, "01_sprig_sakura"),
    ("01 Sprig", 3, "01_sprig_rose"),
    ("02 Sprig Lower Third", 2, "02_lower_third_sakura"),
    ("03 Vine Divider", 1, "03_vine_divider_tulip"),
    ("04 Vine Divider Corner", 3, "04_corner_rose"),
    ("05 Wreath", 0, "05_wreath_laurel"),
    ("05 Wreath", 2, "05_wreath_sakura"),
    ("10 Curtain Reveal", None, "10_curtain_fusion"),
    ("20 Gold Sparkle", None, "20_gold_sparkle"),
    ("21 White Bubbles", None, "21_white_bubbles"),
    ("22 Gold Bokeh", None, "22_gold_bokeh"),
    ("23 Falling Petals", None, "23_falling_petals"),
    ("30 Logo Veil", None, "30_logo_veil"),
    ("31 Logo Shine", None, "31_logo_shine"),
    ("32 Logo Laurel", None, "32_logo_laurel"),
    ("35 Logo Pop", None, "35_logo_pop"),
    ("36 Logo Slide", None, "36_logo_slide"),
    ("40 Logo Cinematic", None, "40_logo_cinematic"),
    ("41 Logo Street", None, "41_logo_street"),
    ("42 Logo Reveal", None, "42_logo_reveal"),
    ("45 Logo Neon", None, "45_logo_neon"),
    ("46 Logo Disco", None, "46_logo_disco"),
    ("50 Name Simple", None, "50_name_simple"),
    ("51 Name Couple", None, "51_name_couple"),
    ("52 Name Plate", None, "52_name_plate"),
    ("53 Name Script", None, "53_name_script"),
    ("60 Photo Slide", None, "60_photo_slide"),
    ("70 Cinematic Center", None, "70_cine_center"),
    ("71 Cinematic Subtitle", None, "71_cine_subtitle"),
    ("72 Cinematic Bars", None, "72_cine_bars"),
    ("80 Credit Roll", None, "80_credit_roll"),
    ("90 Chapter Divider", None, "90_chapter"),
    ("75 Lyric Line", None, "75_lyric_line"),
    ("91 Dance Badge", None, "91_badge"),
]

#: Generators は InsertFusionGeneratorIntoTimeline で入れる。
#: Titles と API が違うので、名前の頭で振り分ける。
GENERATORS = {"10", "20", "21", "22", "23", "30", "31", "32",
              "35", "36", "40", "41", "42", "45", "46", "60"}


def connect():
    sys.path.append(RESOLVE_MODULES)
    os.environ.setdefault(
        "RESOLVE_SCRIPT_API",
        "/Library/Application Support/Blackmagic Design/DaVinci Resolve"
        "/Developer/Scripting",
    )
    os.environ.setdefault(
        "RESOLVE_SCRIPT_LIB",
        "/Applications/DaVinci Resolve/DaVinci Resolve.app"
        "/Contents/Libraries/Fusion/fusionscript.so",
    )
    import DaVinciResolveScript as dvr  # noqa: E402

    app = dvr.scriptapp("Resolve")
    if app is None:
        sys.exit("DaVinci Resolve につながらない。起動しているか確認すること。")
    return app


def render_one(app, proj, template, motif, name, outdir, timeout=900):
    mp = proj.GetMediaPool()
    for i in range(proj.GetTimelineCount(), 0, -1):
        tl = proj.GetTimelineByIndex(i)
        if tl:
            mp.DeleteTimelines([tl])

    # テンプレートを入れると Resolve が Fusion ページへ移る。そのままだと
    # 次の CreateEmptyTimeline が None を返して、以降ぜんぶ失敗する。
    # 毎回 Edit ページに戻してから作る。
    try:
        app.OpenPage("edit")
    except Exception:
        pass
    tl = mp.CreateEmptyTimeline(f"PV {name}")
    if tl is None:
        return f"{name}: タイムラインを作れない"
    if template.split()[0] in GENERATORS:
        item = tl.InsertFusionGeneratorIntoTimeline(template)
    else:
        item = tl.InsertFusionTitleIntoTimeline(template)
    if item is None:
        return f"{name}: テンプレート {template} が見つからない"

    if motif is not None:
        comp = item.GetFusionCompByIndex(1)
        tools = {v.GetAttrs().get("TOOLS_Name"): v for v in comp.GetToolList().values()}
        ctrl = tools.get("Ctrl")
        if ctrl is not None and ctrl.GetInput("Motif") is not None:
            ctrl.SetInput("Motif", motif)

    proj.SetCurrentTimeline(tl)
    proj.DeleteAllRenderJobs()
    proj.SetCurrentRenderFormatAndCodec("mp4", "H264")
    proj.SetRenderSettings({
        "TargetDir": outdir,
        "CustomName": name,
        "FormatWidth": 1920,
        "FormatHeight": 1080,
        "SelectAllFrames": True,
    })
    proj.AddRenderJob()
    proj.StartRendering()

    t0 = time.time()
    while proj.IsRenderingInProgress() and time.time() - t0 < timeout:
        time.sleep(3)
    jobs = proj.GetRenderJobList()
    status = [proj.GetRenderJobStatus(j["JobId"]) for j in jobs]
    took = time.time() - t0
    state = status[0].get("JobStatus") if status else "不明"
    return f"{name}: {state} ({took:.0f} 秒)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    jobs = JOBS
    if args.only:
        jobs = [j for j in jobs if any(j[0].startswith(p) for p in args.only)]

    if args.list:
        for template, motif, name in jobs:
            print(f"{name:26s} <- {template}" + (f" (Motif {motif})" if motif is not None else ""))
        return

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    outdir = args.outdir or os.path.join(root, "preview", "clips")
    os.makedirs(outdir, exist_ok=True)

    app = connect()
    proj = app.GetProjectManager().GetCurrentProject()
    print(f"プロジェクト: {proj.GetName()}")
    print(f"{len(jobs)} 本を書き出す -> {outdir}\n")

    for template, motif, name in jobs:
        print(render_one(app, proj, template, motif, name, outdir), flush=True)


if __name__ == "__main__":
    main()
