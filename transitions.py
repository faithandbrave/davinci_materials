"""トランジション（Fusion Transitions）。

タイトルや重ねものと違って、入口が 2 つ要る。下のクリップを
`MainInput1`、上のクリップを `MainInput2` として公開すると、
Resolve がその 2 本をつないでくれる。

進行は `LUTLookup` が出す。出荷テンプレートの Cross Dissolve を見ると、

    Dissolve1 = Dissolve {
            Inputs = { Mix = Input { SourceOp = "AnimCurves1", Source = "Value" } },
    },
    AnimCurves1 = LUTLookup { }

と、入力を何も持たない `LUTLookup` を 1 つ置いて、その `Value` を読んで
いるだけ。Resolve がトランジションの長さに合わせてここを 0 から 1 まで
動かす。こちらの In/Out のような式は要らないし、書いても効かない。

設計の方針
----------
* 既定は控えめにする。トランジションは本映像そのものを触るので、
  素材の中でいちばん邪魔になりやすい
* 寄りや回転を既定で強くしない。強めたい人はスライダーを上げる
"""

from __future__ import annotations

from engine import I, Node, Ordered, Template, fuid, uc_slider, uc_slider_clamped
from fusionfmt import Raw
from parts import generator_image_tab

#: 進行を出すツールの名前。Resolve がここを 0→1 で動かす。
PROGRESS = "AnimCurves1"


def soft_dissolve():
    """クロスディゾルブの中間で、ごく弱い滲みを 1 回通す。

    画が動かないので、いちばん日常的に使える。カットの境が
    少し柔らかくなるだけで、本映像の邪魔をしない。
    """
    t = Template("ElegantSoftDissolve", category="Transitions",
                 main_inputs=[("Dsv", "Background"), ("Dsv", "Foreground")])
    t.add(PROGRESS, Node("LUTLookup", {"CtrlWZoom": False}))
    t.tool(
        "Dsv",
        "Dissolve",
        {"Mix": I(op=PROGRESS, src="Value")},
        pos=(0, 0),
        Transitions={0: "DFTDissolve"},
    )
    # 設定値の置き場所。Ctrl ツールと同じ要領で Background に持たせる
    t.tool(
        "Ctl",
        "Background",
        {**generator_image_tab(), "GlobalOut": I(20000), "Amount": I(0.35)},
        pos=(-300, 200),
        UserControls=Ordered({"Amount": uc_slider_clamped("Bloom", 0.35, 0, 1)}),
    )
    # 中間でいちばん強く、両端では 0。sin で山をひとつ作る。
    t.tool(
        "Bloom",
        "SoftGlow",
        {
            "Input": I(op="Dsv"),
            "XGlowSize": I(expr="14*(Canvas.Width/1920)"),
            "Gain": I(expr=f"Ctl.Amount*max(0,sin({PROGRESS}.Value*3.1416))^1.2"),
        },
        pos=(120, 0),
    )
    t.output_op = "Bloom"
    t.expose("Ctl", "Amount", "Bloom", default=0.35)
    return "65 Soft Dissolve", t.render(), "Transitions"


def cross_zoom():
    """わずかに寄りながら切り替わる。

    実績のある mMusic Video Camera Zoom In の置き換え。
    既定の寄りは 1.06 倍と控えめにする。強い寄りを既定にすると、
    使うたびに本映像が振り回される。
    """
    t = Template("ElegantCrossZoom", category="Transitions",
                 main_inputs=[("BgXf", "Input"), ("FgXf", "Input")])
    t.add(PROGRESS, Node("LUTLookup", {"CtrlWZoom": False}))
    t.tool(
        "Ctl",
        "Background",
        {**generator_image_tab(), "GlobalOut": I(20000), "Zoom": I(0.06)},
        pos=(-600, 200),
        UserControls=Ordered({"Zoom": uc_slider("Zoom Amount", 0.06, 0, 0.5)}),
    )
    # 下のクリップは寄りながら退場、上のクリップは引きながら登場
    t.tool(
        "BgXf",
        "Transform",
        {"Size": I(expr=f"1+Ctl.Zoom*{PROGRESS}.Value"),
         "MotionBlur": I(1), "Quality": I(4), "ShutterAngle": I(180)},
        pos=(-300, -60),
    )
    t.tool(
        "FgXf",
        "Transform",
        {"Size": I(expr=f"1+Ctl.Zoom*(1-{PROGRESS}.Value)"),
         "MotionBlur": I(1), "Quality": I(4), "ShutterAngle": I(180)},
        pos=(-300, 60),
    )
    t.tool(
        "Dsv",
        "Dissolve",
        {
            "Background": I(op="BgXf"),
            "Foreground": I(op="FgXf"),
            "Mix": I(op=PROGRESS, src="Value"),
        },
        pos=(0, 0),
        Transitions={0: "DFTDissolve"},
    )
    t.output_op = "Dsv"
    t.expose("Ctl", "Zoom", "Zoom Amount", default=0.06)
    return "66 Cross Zoom", t.render(), "Transitions"


def light_sweep():
    """光の帯が横切るあいだに切り替わる。

    ディゾルブだけだと味気ないが、画を動かしたくない場面向け。
    帯は金色で、幕やタイトルの装飾と色がそろう。
    """
    t = Template("ElegantLightSweep", category="Transitions",
                 main_inputs=[("Dsv", "Background"), ("Dsv", "Foreground")])
    t.add(PROGRESS, Node("LUTLookup", {"CtrlWZoom": False}))
    t.tool(
        "Ctl",
        "Background",
        {**generator_image_tab(), "GlobalOut": I(20000), "Amount": I(0.5)},
        pos=(-600, 260),
        UserControls=Ordered({"Amount": uc_slider_clamped("Sweep", 0.5, 0, 1)}),
    )
    t.tool(
        "Dsv",
        "Dissolve",
        {"Mix": I(op=PROGRESS, src="Value")},
        pos=(0, 0),
        Transitions={0: "DFTDissolve"},
    )
    # 線形グラデーションの縞は軸と直交する。縦帯を横に走らせたいので
    # 軸はほぼ水平に取る（ロゴの Shine と同じ考え方）。
    t.tool(
        "Band",
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "Type": I(fuid("Gradient")),
            "GradientType": I(fuid("Linear")),
            "Start": I(expr=f"Point(-0.80+2.0*{PROGRESS}.Value, 0.62)"),
            "End": I(expr=f"Point(0.42+2.0*{PROGRESS}.Value, 0.38)"),
            "Gradient": I(
                Raw(
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.36] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.46] = { 1.1, 1.0, 0.78, 0.5 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.5] = { 1.9, 1.75, 1.35, 1 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.54] = { 1.1, 1.0, 0.78, 0.5 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.64] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[1] = { 0, 0, 0, 0 }\n"
                    "\t\t\t\t\t\t\t\t}\n"
                    "\t\t\t\t\t\t\t}"
                )
            ),
        },
        pos=(-300, 160),
    )
    t.tool(
        "Out",
        "Merge",
        {
            "Background": I(op="Dsv"),
            "Foreground": I(op="Band"),
            "ApplyMode": I(fuid("Screen")),
            "Blend": I(expr="Ctl.Amount"),
        },
        pos=(180, 0),
    )
    t.output_op = "Out"
    t.expose("Ctl", "Amount", "Sweep", default=0.5)
    return "67 Light Sweep", t.render(), "Transitions"


BUILDERS = (soft_dissolve, cross_zoom, light_sweep)
