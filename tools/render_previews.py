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
    ("47 Logo Beat", None, "47_logo_beat"),
    ("48 Logo Slice", None, "48_logo_slice"),
    ("49 Logo Bug", None, "49_logo_bug"),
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


def _slug(name: str) -> str:
    """"73 Contact Card" -> "73_contact_card"。"""
    return name.lower().replace(" ", "_")


def all_jobs(root=None):
    """置き場所にある .setting から書き出す一覧を作る。

    JOBS は手書きなので、テンプレートを足すたびに追加し忘れる。
    実際 73 Contact Card を足したとき書き忘れ、「0 本を書き出す」と
    出た。サムネイルの一覧でも同じ取りこぼしをしている。

    置き場所を正とし、JOBS はモチーフ違いを撮りたいときの上書きだけに
    使う。これで新しいテンプレートは黙って拾われる。
    """
    import glob as _glob
    root = root or os.path.join(
        os.path.expanduser("~"),
        "Library/Application Support/Blackmagic Design/DaVinci Resolve"
        "/Fusion/Templates/Edit")
    found = []
    for p in _glob.glob(os.path.join(root, "*", "Elegant Dance", "*.setting")):
        found.append(os.path.splitext(os.path.basename(p))[0])
    covered = {j[0] for j in JOBS}
    jobs = list(JOBS)
    for name in sorted(set(found) - covered):
        jobs.append((name, None, _slug(name)))
    return jobs


#: テンプレートの種類は、実際に書き出された置き場所で決める。
#: 番号の一覧を手で持つと、足したときに必ず入れ忘れて黙って失敗する。
#: （.drfx の生成で実際に 4 本取りこぼした）
TEMPLATE_ROOT = os.path.expanduser(
    "~/Library/Application Support/Blackmagic Design/DaVinci Resolve"
    "/Fusion/Templates/Edit")
CATEGORY = "Elegant Dance"


#: アルファ付きで書き出すか。--alpha で立てる。
ALPHA = False


def kind_of(template: str) -> str:
    """その名前の .setting がどのフォルダにあるかを見る。"""
    for k in ("Titles", "Generators", "Transitions"):
        if os.path.exists(os.path.join(TEMPLATE_ROOT, k, CATEGORY,
                                       template + ".setting")):
            return k
    return "Titles"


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


#: 作業用プロジェクトの名前。
WORK_PROJECT = "Material Build Scratch"


def open_work_project(app):
    """書き出し用の使い捨てプロジェクトを開く。

    ひとつのプロジェクトを使い続けると、テンプレートを何百回も
    差し替えるうちに壊れることがある。実際に「Elegant Dance Titles」が
    壊れ、開いた瞬間に Resolve が落ちるようになった。LoadProject は
    成功を返すのに GetName() が None になる。

    使い捨てにしておけば、壊れても作り直せばよい。
    """
    pm = app.GetProjectManager()
    proj = pm.GetCurrentProject()
    if proj is not None and proj.GetName() == WORK_PROJECT:
        return proj
    # 残っていれば消してから作り直す
    try:
        pm.DeleteProject(WORK_PROJECT)
    except Exception:
        pass
    proj = pm.CreateProject(WORK_PROJECT)
    if proj is None:
        # 消せなかったときは開くだけ試す
        pm.LoadProject(WORK_PROJECT)
        proj = pm.GetCurrentProject()
    if proj is None or proj.GetName() is None:
        sys.exit("作業用プロジェクトを用意できない。")
    return proj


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
    kind = kind_of(template)
    if kind == "Transitions":
        # トランジションは単体では置けないので、確認用動画も作らない
        return f"{name}: トランジションは個別に書き出せない"
    if kind == "Generators":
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
    if ALPHA:
        # 本編に重ねて確かめたいときは、アルファ付きで書き出す。
        # 黒地の mp4 では「素材だけ」を合成できない。
        # GetRenderCodecs("mov") はキーが表示名、値が指定用の短縮名。
        # 渡すのは値のほう。表示名や思いつきの名前を渡すと、
        # エラーにならずに連番 PNG で書き出される。
        codecs = proj.GetRenderCodecs("mov")
        codec = codecs.get("Apple ProRes 4444", "ProRes4444")
        proj.SetCurrentRenderFormatAndCodec("mov", codec)
        proj.SetRenderSettings({
            "TargetDir": outdir,
            "CustomName": name,
            "FormatWidth": 1920,
            "FormatHeight": 1080,
            "SelectAllFrames": True,
            "ExportAlpha": True,
        })
    else:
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
    ap.add_argument("--alpha", action="store_true",
                    help="アルファ付きの mov で書き出す（本編に重ねて確かめる用）")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    jobs = all_jobs()
    if args.only:
        jobs = [j for j in jobs if any(j[0].startswith(p) for p in args.only)]

    if args.list:
        for template, motif, name in jobs:
            print(f"{name:26s} <- {template}" + (f" (Motif {motif})" if motif is not None else ""))
        return

    global ALPHA
    ALPHA = args.alpha
    # Resolve は相対パスの出力先を解決できない。エラーを返さず、
    # 「レンダーパスにアクセスできません」のダイアログを出して止まる。
    # スクリプト側からはただ応答が無くなったように見える。
    args.outdir = os.path.abspath(args.outdir)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    outdir = args.outdir or os.path.join(root, "preview", "clips")
    os.makedirs(outdir, exist_ok=True)

    app = connect()
    proj = open_work_project(app)
    print(f"プロジェクト: {proj.GetName()}")
    print(f"{len(jobs)} 本を書き出す -> {outdir}\n")

    for template, motif, name in jobs:
        print(render_one(app, proj, template, motif, name, outdir), flush=True)


if __name__ == "__main__":
    main()
