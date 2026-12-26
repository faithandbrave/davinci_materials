#!/usr/bin/env python3
"""Fusion Title テンプレート (.setting) を生成して Resolve に配置する。

    python3 build.py            # 既定の配置先に書き出す
    python3 build.py --out DIR  # 任意のディレクトリに書き出す

配置先（既定）:
  ~/Library/Application Support/Blackmagic Design/DaVinci Resolve/
      Fusion/Templates/Edit/Titles/Elegant Dance/

Resolve はテンプレートの追加をホットリロードするので、書き出すだけで
Effects ライブラリの Titles > Elegant Dance に出る。再起動は要らない。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from engine import (
    I,
    Ordered,
    Template,
    ctrl_tool,
    uc_check,
    uc_label,
    uc_slider,
    uc_slider_clamped,
)
from parts import (
    SOFT_GOLD,
    WARM_WHITE,
    add_canvas,
    add_curtain_halves,
    add_laurel_pair,
    add_output,
    add_rule,
    add_sparkle,
    add_sprig,
    add_valance,
    add_two_line_text,
    add_velvet,
    add_wreath,
    expose_text_controls,
    ornament_controls,
    place_shape,
    render_shapes,
    stack,
)

DEFAULT_OUT = (
    Path.home()
    / "Library/Application Support/Blackmagic Design/DaVinci Resolve"
    / "Fusion/Templates/Edit/Titles/Elegant Dance"
)


def _headers(*pairs):
    """見出し (LabelControl) の UserControl と初期値をまとめて作る。"""
    controls, inputs = Ordered(), {}
    for key, label, count in pairs:
        controls[key] = uc_label(label, count)
        inputs[key] = I(1)
    return controls, inputs


STD_HEADERS = (
    ("HdrText", "Text", 13),
    ("HdrOrn", "Ornament", 6),
    ("HdrLayout", "Layout", 2),
    ("HdrAnim", "Animation", 4),
)


def make_ctrl(t, *, spread=0.235, scale=1.0, extra_controls=None, extra_inputs=None):
    """Ctrl ツールを作って登録する（タイミング + 装飾 + 見出し）。"""
    c, i = ornament_controls(spread=spread, scale=scale)
    h_c, h_i = _headers(*STD_HEADERS)
    c.update(h_c)
    i.update(h_i)
    if extra_controls:
        c.update(extra_controls)
    if extra_inputs:
        i.update(extra_inputs)
    t.add("Ctrl", ctrl_tool(c, i))
    return "Ctrl"


def expose_ornament(t, ctrl="Ctrl", *, label="Ornament", spread=0.235, scale=1.0):
    t.expose(ctrl, "HdrOrn", label)
    t.expose(ctrl, "OrnOpacity", "Ornament Opacity", default=1)
    t.expose(ctrl, "OrnSpread", "Ornament Spread", default=spread)
    t.expose(ctrl, "OrnScale", "Ornament Scale", default=scale)
    t.expose(ctrl, "OrnRed", "Ornament Color", group=21, default=SOFT_GOLD[0])
    t.expose(ctrl, "OrnGreen", group=21, default=SOFT_GOLD[1])
    t.expose(ctrl, "OrnBlue", group=21, default=SOFT_GOLD[2])


def expose_layout_and_anim(t, ctrl="Ctrl", out="OutXf"):
    t.expose(ctrl, "HdrLayout", "Layout")
    t.expose(out, "Center", "Position")
    t.expose(out, "Size", "Scale")
    t.expose(ctrl, "HdrAnim", "Animation")
    t.expose(ctrl, "InEnable", "In Animation", default=1)
    t.expose(ctrl, "InPct", "In Duration (%)", default=25)
    t.expose(ctrl, "OutEnable", "Out Animation", default=1)
    t.expose(ctrl, "OutPct", "Out Duration (%)", default=25)


def finish(t, layers, *, spread=0.235, scale=1.0):
    """レイヤーを重ねて出口をつくり、Inspector への公開をまとめて行う。"""
    top = stack(t, layers)
    add_output(t, top)
    expose_text_controls(t, "Ctrl")
    expose_ornament(t, spread=spread, scale=scale)
    expose_layout_and_anim(t)


# ------------------------------------------------------------- 01 Laurel


def laurel_large():
    """中央 2 行 + 左右に月桂樹の小枝。いちばん汎用的な大タイトル。"""
    t = Template("ElegantLaurel")
    make_ctrl(t)
    add_canvas(t)
    main, script = add_two_line_text(t, color=WARM_WHITE)
    orn = add_laurel_pair(t, y=0.468)
    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
    )
    return "01 Laurel", t.render()


# ------------------------------------------------- 02 Laurel Lower Third


def laurel_lower_third():
    """画面左下に置く小さいタイトル。細い罫線が引かれ、端に小枝が開く。"""
    t = Template("ElegantLaurelLower")
    make_ctrl(t, spread=0.0, scale=0.62)
    add_canvas(t)
    main, script = add_two_line_text(
        t,
        color=WARM_WHITE,
        center_x=0.088,
        h_anchor=-1,
        main_y=0.168,
        script_y=0.244,
        main_size=0.034,
        script_size=0.024,
        main_track=1.22,
        drift=0.010,
        pop=0.020,
    )

    rule_len = 0.205
    add_rule(t, "Rule", stage=2, length=rule_len, width=0.00075)
    place_shape(t, "RuleXf", "Rule", x=0.088 - 0.5, y=0.124, scale_expr="1",
                pos=(-200, 260))
    sprig = add_sprig(
        t,
        "Sprig",
        stage=2,
        length=0.050,
        rise=0.011,
        leaf_len=0.0118,
        leaf_wid=0.0036,
        pairs=5,
        taper=0.55,
        stem_width=0.0006,
        pos=(-760, 150),
    )
    place_shape(t, "SprigXf", sprig, x=0.088 - 0.5 + rule_len + 0.002, y=0.124,
                pos=(-200, 150))
    orn = render_shapes(t, ["RuleXf", "SprigXf"], pos=(-80, 200))

    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
        spread=0.0,
        scale=0.62,
    )
    return "02 Laurel Lower Third", t.render()


# ------------------------------------------------------- 03 Vine Divider


def vine_divider():
    """2 行の間に細い罫線を引き、中央から葉が左右へ開く大タイトル。"""
    t = Template("ElegantVineDivider")
    make_ctrl(t, spread=0.052, scale=0.78)
    add_canvas(t)
    main, script = add_two_line_text(
        t, color=WARM_WHITE, script_y=0.648, main_y=0.432, main_size=0.082
    )

    y = 0.556
    rule_len = 0.145
    add_rule(t, "RuleA", stage=2, delay=0.10, length=rule_len, pos=(-760, 300))
    place_shape(t, "RuleR", "RuleA", x_expr="Ctrl.OrnSpread+0.010", y=y,
                scale_expr="1", pos=(-200, 300))
    place_shape(t, "RuleL", "RuleA", x_expr="-(Ctrl.OrnSpread+0.010)", y=y,
                rot=180, scale_expr="1", pos=(-200, 350))

    sprig = add_sprig(
        t,
        "Sprig",
        stage=2,
        length=0.044,
        rise=0.010,
        leaf_len=0.0122,
        leaf_wid=0.0038,
        pairs=4,
        taper=0.50,
        stem_width=0.0007,
        pos=(-760, 150),
    )
    place_shape(t, "SprigR", sprig, x_expr="Ctrl.OrnSpread*0.16", y=y, pos=(-200, 150))
    place_shape(t, "SprigL", sprig, x_expr="-Ctrl.OrnSpread*0.16", y=y, rot=180,
                pos=(-200, 200))

    orn = render_shapes(t, ["RuleL", "RuleR", "SprigL", "SprigR"], pos=(-80, 250))
    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
        spread=0.052,
        scale=0.78,
    )
    return "03 Vine Divider", t.render()


# ------------------------------------------------- 04 Vine Divider Corner


def vine_divider_corner():
    """画面右下に置く小さいタイトル。縦の細い罫線と小さな葉を添える。"""
    t = Template("ElegantVineCorner")
    make_ctrl(t, spread=0.0, scale=0.52)
    add_canvas(t)
    x = 0.912
    main, script = add_two_line_text(
        t,
        color=WARM_WHITE,
        center_x=x,
        h_anchor=1,
        main_y=0.168,
        script_y=0.244,
        main_size=0.032,
        script_size=0.023,
        main_track=1.22,
        drift=0.010,
        pop=0.020,
    )

    rule_len = 0.185
    add_rule(t, "Rule", stage=2, length=rule_len, width=0.0007)
    place_shape(t, "RuleXf", "Rule", x=x - 0.5 - rule_len, y=0.124, scale_expr="1",
                pos=(-200, 260))
    sprig = add_sprig(
        t,
        "Sprig",
        stage=2,
        length=0.040,
        rise=0.009,
        leaf_len=0.0104,
        leaf_wid=0.0032,
        pairs=4,
        taper=0.52,
        stem_width=0.00055,
        pos=(-760, 150),
    )
    place_shape(t, "SprigXf", sprig, x=x - 0.5 - rule_len - 0.002, y=0.124, rot=180,
                pos=(-200, 150))
    orn = render_shapes(t, ["RuleXf", "SprigXf"], pos=(-80, 200))

    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
        spread=0.0,
        scale=0.52,
    )
    return "04 Vine Divider Corner", t.render()


# ------------------------------------------------------------- 05 Wreath


def wreath_large():
    """月桂冠の中に 2 行を収める大タイトル。葉は下から上へ順に開く。"""
    t = Template("ElegantWreath")
    make_ctrl(t, spread=0.0, scale=1.0)
    add_canvas(t)
    main, script = add_two_line_text(
        t,
        color=WARM_WHITE,
        script_y=0.556,
        main_y=0.462,
        main_size=0.052,
        script_size=0.032,
        main_track=1.20,
        drift=0.009,
        pop=0.022,
    )
    shapes = add_wreath(t, "Wreath", stage=2, radius=0.172)
    place_shape(t, "WreathXf", shapes, x=0.0, y=0.5, pos=(-40, 150))
    orn = render_shapes(t, ["WreathXf"], pos=(80, 150))

    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
        spread=0.0,
        scale=1.0,
    )
    return "05 Wreath", t.render()


# ----------------------------------------------------- 10 Curtain Reveal


def curtain_reveal():
    """映画館の赤い幕が左右に開き、金のきらきらと 2 行のタイトルが出る。

    タイトルは Show Title のチェックで消せる。背景は色と不透明度を指定でき、
    不透明度 0 にすれば下のクリップがそのまま見えるので、エンディングで
    映像の上から幕を閉じる使い方もできる。
    """
    t = Template("CurtainReveal")
    extra_c = Ordered(
        {
            "ShowTitle": uc_check("Show Title", 1),
            "BgRed": uc_slider_clamped("Background Color", 0.0, 0, 1),
            "BgGreen": uc_slider_clamped("", 0.0, 0, 1),
            "BgBlue": uc_slider_clamped("", 0.0, 0, 1),
            "BgAlpha": uc_slider_clamped("Background Opacity", 1.0, 0, 1),
            "CurtainRed": uc_slider_clamped("Curtain Color", 0.46, 0, 1),
            "CurtainGreen": uc_slider_clamped("", 0.035, 0, 1),
            "CurtainBlue": uc_slider_clamped("", 0.042, 0, 1),
            "FoldScale": uc_slider("Fold Density", 15, 2, 40),
            "ShowValance": uc_check("Show Valance", 1),
            "SparkAmount": uc_slider_clamped("Sparkle Amount", 0.85, 0, 1),
            "SparkSize": uc_slider("Sparkle Size", 1.0, 0.25, 4),
        }
    )
    extra_i = {
        "ShowTitle": I(1),
        "BgRed": I(0.0),
        "BgGreen": I(0.0),
        "BgBlue": I(0.0),
        "BgAlpha": I(1.0),
        "CurtainRed": I(0.46),
        "CurtainGreen": I(0.035),
        "CurtainBlue": I(0.042),
        "FoldScale": I(15),
        "ShowValance": I(1),
        "SparkAmount": I(0.85),
        "SparkSize": I(1.0),
    }
    make_ctrl(t, spread=0.0, scale=1.0, extra_controls=extra_c, extra_inputs=extra_i)
    add_canvas(
        t,
        color=("Ctrl.BgRed", "Ctrl.BgGreen", "Ctrl.BgBlue"),
        alpha="Ctrl.BgAlpha",
    )

    main, script = add_two_line_text(
        t,
        color=WARM_WHITE,
        stage_main=2,
        stage_script=3,
        main_y=0.462,
        script_y=0.602,
        main_size=0.078,
    )

    velvet = add_velvet(t)
    left, right = add_curtain_halves(t, velvet, open_expr="Ctrl.A0*Ctrl.B0")
    valance = add_valance(t, velvet)
    spark = add_sparkle(t)

    top = stack(
        t,
        [
            (main, "Ctrl.E2*Ctrl.ShowTitle"),
            (script, "Ctrl.E3*Ctrl.ShowTitle"),
            (spark, "Ctrl.E1*Ctrl.SparkAmount", "Screen"),
            (left, None),
            (right, None),
            (valance, "Ctrl.ShowValance"),
        ],
    )
    add_output(t, top)

    expose_text_controls(t, "Ctrl")
    t.expose("Ctrl", "ShowTitle", "Show Title", default=1)
    t.expose("Ctrl", "HdrOrn", "Curtain")
    t.expose("Ctrl", "CurtainRed", "Curtain Color", group=31, default=0.46)
    t.expose("Ctrl", "CurtainGreen", group=31, default=0.035)
    t.expose("Ctrl", "CurtainBlue", group=31, default=0.042)
    t.expose("Ctrl", "FoldScale", "Fold Density", default=15)
    t.expose("Ctrl", "ShowValance", "Show Valance", default=1)
    t.expose("Ctrl", "BgRed", "Background Color", group=33, default=0.0)
    t.expose("Ctrl", "BgGreen", group=33, default=0.0)
    t.expose("Ctrl", "BgBlue", group=33, default=0.0)
    t.expose("Ctrl", "BgAlpha", "Background Opacity", default=1.0)
    t.expose("Ctrl", "SparkAmount", "Sparkle Amount", default=0.85)
    t.expose("Ctrl", "SparkSize", "Sparkle Size", default=1.0)
    t.expose("Ctrl", "OrnRed", "Gold Color", group=32, default=SOFT_GOLD[0])
    t.expose("Ctrl", "OrnGreen", group=32, default=SOFT_GOLD[1])
    t.expose("Ctrl", "OrnBlue", group=32, default=SOFT_GOLD[2])
    expose_layout_and_anim(t)
    return "10 Curtain Reveal", t.render()


BUILDERS = [
    laurel_large,
    laurel_lower_third,
    vine_divider,
    vine_divider_corner,
    wreath_large,
    curtain_reveal,
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    for build in BUILDERS:
        name, text = build()
        path = args.out / f"{name}.setting"
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.name}")


if __name__ == "__main__":
    main()
