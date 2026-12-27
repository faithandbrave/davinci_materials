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
    fuid,
    uc_check,
    uc_label,
    uc_slider,
    uc_slider_clamped,
)
import transitions
from lyrics import (
    add_lyric_text,
    finish_lyric,
    lyric_controls,
)
from credits import (
    add_badge,
    add_chapter_text,
    add_credit_roll,
    add_roll_fade,
    chapter_controls,
    credit_controls,
)
from cinematic import (
    add_contact_text,
    add_cine_bars,
    add_cine_rule,
    add_cine_text,
    cine_controls,
    finish_cine,
)
from lowerthirds import (
    add_couple_divider,
    add_lt_plate,
    add_lt_rule,
    add_lt_text,
    finish_lt,
    lt_controls,
)
from logos import (
    add_cinematic,
    add_logo_loader,
    add_logo_shadow,
    add_logo_bug,
    bug_controls,
    add_photo_frame,
    add_sweep_reveal,
    add_disc,
    add_grain,
    add_light_leak,
    add_beat_pulse,
    add_neon,
    add_push,
    add_slice_reveal,
    street_controls,
    photo_controls,
    add_rays,
    add_rule_pair,
    add_shine,
    add_split,
    add_under_bar,
    add_veil,
    finish_logo,
    logo_controls,
)
from overlays import (
    add_gradient_bg,
    bg_controls,
    add_bokeh,
    add_bubbles,
    add_petals,
    add_sparkle_field,
    finish_overlay,
    overlay_controls,
)
from parts import (
    SOFT_GOLD,
    font,
    use_fonts,
    WARM_WHITE,
    add_canvas,
    add_curtain_halves,
    add_motif_ornament,
    add_output,
    add_rule,
    add_sparkle,
    add_sprig,
    add_motif_wreath,
    add_two_line_text,
    add_valance,
    add_velvet,
    expose_text_controls,
    laurel_pair_placer,
    motif_controls,
    ornament_controls,
    place_shape,
    render_shapes,
    stack,
)

DEFAULT_ROOT = (
    Path.home()
    / "Library/Application Support/Blackmagic Design/DaVinci Resolve"
    / "Fusion/Templates/Edit"
)
#: Effects ライブラリでのカテゴリ名
CATEGORY = "Elegant Dance"


def _headers(*pairs):
    """見出し (LabelControl) の UserControl と初期値をまとめて作る。"""
    controls, inputs = Ordered(), {}
    for key, label, count in pairs:
        controls[key] = uc_label(label, count)
        inputs[key] = I(1)
    return controls, inputs


STD_HEADERS = (
    ("HdrText", "Text", 13),
    ("HdrOrn", "Ornament", 7),
    ("HdrLayout", "Layout", 2),
    ("HdrAnim", "Animation", 4),
)


def make_ctrl(t, *, spread=0.235, scale=1.0, motif=False,
              extra_controls=None, extra_inputs=None,
              in_pct=25, out_pct=25):
    """Ctrl ツールを作って登録する（タイミング + 装飾 + 見出し）。"""
    c, i = ornament_controls(spread=spread, scale=scale)
    if motif:
        m_c, m_i = motif_controls()
        c.update(m_c)
        i.update(m_i)
    h_c, h_i = _headers(*STD_HEADERS)
    c.update(h_c)
    i.update(h_i)
    if extra_controls:
        c.update(extra_controls)
    if extra_inputs:
        i.update(extra_inputs)
    t.add("Ctrl", ctrl_tool(c, i, in_pct=in_pct, out_pct=out_pct))
    return "Ctrl"


def expose_ornament(t, ctrl="Ctrl", *, label="Ornament", spread=0.235, scale=1.0,
                    motif=False, show_spread=True):
    t.expose(ctrl, "HdrOrn", label)
    if motif:
        t.expose(ctrl, "Motif", "Motif", default=0)
    t.expose(ctrl, "OrnOpacity", "Ornament Opacity", default=1)
    # 配置の仕方によっては OrnSpread を見ないものがある。
    # 動かないスライダーを Inspector に出すのは不親切なので、
    # 使うテンプレートだけに出す。
    if show_spread:
        t.expose(ctrl, "OrnSpread", "Ornament Spread", default=spread)
    t.expose(ctrl, "OrnScale", "Ornament Scale", default=scale)
    t.expose(ctrl, "OrnRed", "Ornament Color", group=21, default=SOFT_GOLD[0])
    t.expose(ctrl, "OrnGreen", group=21, default=SOFT_GOLD[1])
    t.expose(ctrl, "OrnBlue", group=21, default=SOFT_GOLD[2])


def expose_layout_and_anim(t, ctrl="Ctrl", out="OutXf", *,
                           in_pct=25, out_pct=25):
    t.expose(ctrl, "HdrLayout", "Layout")
    t.expose(out, "Center", "Position")
    t.expose(out, "Size", "Scale")
    t.expose(ctrl, "HdrAnim", "Animation")
    t.expose(ctrl, "InEnable", "In Animation", default=1)
    t.expose(ctrl, "InPct", "In Duration (%)", default=in_pct)
    t.expose(ctrl, "OutEnable", "Out Animation", default=1)
    t.expose(ctrl, "OutPct", "Out Duration (%)", default=out_pct)


def finish(t, layers, *, spread=0.235, scale=1.0, motif=False,
           show_spread=True, in_pct=25, out_pct=25):
    """レイヤーを重ねて出口をつくり、Inspector への公開をまとめて行う。"""
    top = stack(t, layers)
    add_output(t, top)
    expose_text_controls(t, "Ctrl")
    expose_ornament(t, spread=spread, scale=scale, motif=motif,
                    show_spread=show_spread)
    expose_layout_and_anim(t, in_pct=in_pct, out_pct=out_pct)


# ------------------------------------------------------------- 01 Laurel


def sprig_large():
    """中央 2 行 + 左右に小枝。Motif で月桂樹・チューリップ・桜・バラを選べる。"""
    t = Template("ElegantSprig")
    make_ctrl(t, motif=True)
    add_canvas(t)
    main, script = add_two_line_text(t, color=WARM_WHITE)
    orn = add_motif_ornament(t, laurel_pair_placer(y=0.468))
    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
        motif=True,
    )
    return "01 Sprig", t.render()


# -------------------------------------------------- 02 Sprig Lower Third


SMALL_SPRIG = dict(length=0.050, rise=0.011, taper=0.55, stem_width=0.0006)
TINY_SPRIG = dict(length=0.040, rise=0.009, taper=0.52, stem_width=0.00055)
MID_SPRIG = dict(length=0.044, rise=0.010, taper=0.50, stem_width=0.0007)


def _rule_placer(*, x, y, rule_len, rule_width, sprig_x, mirrored, scale):
    """細い罫線と、その端に置く小枝。モチーフごとに 1 組ずつ作る。"""

    def place(t, k, label, shapes):
        rule = add_rule(
            t, f"Rule{label}", stage=2, length=rule_len, width=rule_width,
            pos=(-1500, 400 + 700 * k),
        )
        rule_xf = place_shape(
            t, f"Rule{label}Xf", rule, x=x, y=y, scale_expr="1",
            pos=(-900, 400 + 700 * k),
        )
        sprig_xf = place_shape(
            t, f"Sprig{label}Xf", shapes, x=sprig_x, y=y,
            rot=180 if mirrored else 0,
            scale_expr=f"Ctrl.OrnScale*{scale}",
            pos=(-900, 460 + 700 * k),
        )
        return [rule_xf, sprig_xf]

    return place


def sprig_lower_third():
    """画面左下に置く小さいタイトル。細い罫線が引かれ、端に小枝が開く。"""
    t = Template("ElegantSprigLower")
    make_ctrl(t, spread=0.0, scale=0.62, motif=True)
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
    orn = add_motif_ornament(
        t,
        _rule_placer(
            x=0.088 - 0.5, y=0.124, rule_len=rule_len, rule_width=0.00075,
            sprig_x=0.088 - 0.5 + rule_len + 0.002, mirrored=False, scale=1.0,
        ),
        sprig_kw=SMALL_SPRIG,
    )
    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
        spread=0.0,
        show_spread=False,
        scale=0.62,
        motif=True,
    )
    return "02 Sprig Lower Third", t.render()


# ------------------------------------------------------- 03 Vine Divider


def vine_divider():
    """2 行の間に細い罫線を引き、中央から花が左右へ開く大タイトル。"""
    t = Template("ElegantVineDivider")
    make_ctrl(t, spread=0.052, scale=0.78, motif=True)
    add_canvas(t)
    main, script = add_two_line_text(
        t, color=WARM_WHITE, script_y=0.648, main_y=0.432, main_size=0.082
    )
    y = 0.556
    rule_len = 0.145

    def place(t_, k, label, shapes):
        rule = add_rule(
            t_, f"Rule{label}", stage=2, delay=0.10, length=rule_len,
            pos=(-1500, 400 + 700 * k),
        )
        r = place_shape(
            t_, f"Rule{label}R", rule, x_expr="Ctrl.OrnSpread+0.010", y=y,
            scale_expr="1", pos=(-900, 400 + 700 * k),
        )
        l = place_shape(
            t_, f"Rule{label}L", rule, x_expr="-(Ctrl.OrnSpread+0.010)", y=y,
            rot=180, scale_expr="1", pos=(-900, 460 + 700 * k),
        )
        sr = place_shape(
            t_, f"Sprig{label}R", shapes, x_expr="Ctrl.OrnSpread*0.16", y=y,
            pos=(-900, 520 + 700 * k),
        )
        sl = place_shape(
            t_, f"Sprig{label}L", shapes, x_expr="-Ctrl.OrnSpread*0.16", y=y,
            rot=180, pos=(-900, 580 + 700 * k),
        )
        return [l, r, sl, sr]

    orn = add_motif_ornament(t, place, sprig_kw=MID_SPRIG)
    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
        spread=0.052,
        scale=0.78,
        motif=True,
    )
    return "03 Vine Divider", t.render()


# ------------------------------------------------- 04 Vine Divider Corner


def vine_divider_corner():
    """画面右下に置く小さいタイトル。細い罫線と小さな花を添える。"""
    t = Template("ElegantVineCorner")
    make_ctrl(t, spread=0.0, scale=0.52, motif=True)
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
    orn = add_motif_ornament(
        t,
        _rule_placer(
            x=x - 0.5 - rule_len, y=0.124, rule_len=rule_len, rule_width=0.0007,
            sprig_x=x - 0.5 - rule_len - 0.002, mirrored=True, scale=1.0,
        ),
        sprig_kw=TINY_SPRIG,
    )
    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
        spread=0.0,
        show_spread=False,
        scale=0.52,
        motif=True,
    )
    return "04 Vine Divider Corner", t.render()


# ------------------------------------------------------------- 05 Wreath


def wreath_large():
    """冠の中に 2 行を収める大タイトル。葉は下から上へ順に開く。"""
    t = Template("ElegantWreath")
    make_ctrl(t, spread=0.0, scale=1.0, motif=True)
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
    orn = add_motif_wreath(t, y=0.5, radius=0.172)
    finish(
        t,
        [(main, "Ctrl.E0"), (script, "Ctrl.E1"), (orn, "Ctrl.E2*Ctrl.OrnOpacity")],
        spread=0.0,
        show_spread=False,
        scale=1.0,
        motif=True,
    )
    return "05 Wreath", t.render()


# ----------------------------------------------------- 10 Curtain Reveal


def curtain_reveal():
    """映画館の赤い幕が左右に開く。文字も出せるが、主は幕のほう。

    映像やロゴの上に重ねて使うものなので、Titles ではなく Generators に置く。
    文字は Show Title のチェックで消せる。背景は色と不透明度を指定でき、
    不透明度 0 にすれば下のクリップがそのまま見えるので、エンディングで
    映像の上から幕を閉じる使い方もできる。
    """
    t = Template("CurtainReveal", category="Generators")
    extra_c = Ordered(
        {
            "ShowTitle": uc_check("Show Title", 1),
            "BgRed": uc_slider_clamped("Background Color", 0.0, 0, 1),
            "BgGreen": uc_slider_clamped("", 0.0, 0, 1),
            "BgBlue": uc_slider_clamped("", 0.0, 0, 1),
            "BgAlpha": uc_slider_clamped("Background Opacity", 1.0, 0, 1),
            "CurtainRed": uc_slider_clamped("Curtain Color", 0.62, 0, 1),
            "CurtainGreen": uc_slider_clamped("", 0.052, 0, 1),
            "CurtainBlue": uc_slider_clamped("", 0.060, 0, 1),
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
        "CurtainRed": I(0.62),
        "CurtainGreen": I(0.052),
        "CurtainBlue": I(0.060),
        "FoldScale": I(15),
        "ShowValance": I(1),
        "SparkAmount": I(0.85),
        "SparkSize": I(1.0),
    }
    # 幕は時間をかけて開ける。25% だと 5 秒のクリップで 1.25 秒しかなく、
    # 重い緞帳には急ぎすぎる。残りが文字だけの静止画になってしまう。
    make_ctrl(t, spread=0.0, scale=1.0, extra_controls=extra_c,
              extra_inputs=extra_i, in_pct=45, out_pct=30)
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
    t.expose("Ctrl", "CurtainRed", "Curtain Color", group=31, default=0.62)
    t.expose("Ctrl", "CurtainGreen", group=31, default=0.052)
    t.expose("Ctrl", "CurtainBlue", group=31, default=0.060)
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
    expose_layout_and_anim(t, in_pct=45, out_pct=30)
    return "10 Curtain Reveal", t.render(), "Generators"



# ------------------------------------------------- 20番台: 重ねるエフェクト


def _overlay_ctrl(t, **kw):
    """重ねもの用の Ctrl。装飾まわりの代わりに Amount/Size/Speed を持つ。"""
    c, i = overlay_controls(**kw)
    h_c, h_i = _headers(("HdrOrn", "Overlay", 6), ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-2600, -200),
                            in_pct=15, out_pct=15))
    return "Ctrl"


def gold_sparkle():
    """金のきらきら。式で瞬かせるので、尺を変えても同じ速さに見える。"""
    t = Template("ElegantGoldSparkle", category="Generators")
    _overlay_ctrl(t, color=(1.0, 0.88, 0.55))
    src = add_sparkle_field(t)
    finish_overlay(t, src, "Ctrl.E0*Ctrl.Amount", label="Sparkle")
    return "20 Gold Sparkle", t.render(), "Generators"


def white_bubbles():
    """白いシャボン玉。下から上へゆっくり上がる。"""
    t = Template("ElegantBubbles", category="Generators")
    _overlay_ctrl(t, amount=0.9, size=1.0, speed=1.0, color=(1.0, 1.0, 1.0))
    src = add_bubbles(t)
    finish_overlay(t, src, "Ctrl.E0*Ctrl.Amount", label="Bubbles",
                   amount=0.9)
    return "21 White Bubbles", t.render(), "Generators"


def gold_bokeh():
    """玉ボケ。ピントの外れた光が流れる。"""
    t = Template("ElegantBokeh", category="Generators")
    _overlay_ctrl(t, amount=0.85, size=1.0, speed=1.0)
    src = add_bokeh(t)
    finish_overlay(t, src, "Ctrl.E0*Ctrl.Amount", label="Bokeh",
                   amount=0.85)
    return "22 Gold Bokeh", t.render(), "Generators"


def falling_petals():
    """舞い落ちる花びら。横に揺れながら降りてくる。"""
    t = Template("ElegantPetals", category="Generators")
    _overlay_ctrl(t, amount=0.95, size=1.0, speed=1.0, color=(1.0, 0.86, 0.90))
    src = add_petals(t)
    finish_overlay(t, src, "Ctrl.E0*Ctrl.Amount", label="Petals",
                   amount=0.95)
    return "23 Falling Petals", t.render(), "Generators"


# ------------------------------------------ 30番台: ロゴアニメーション


def place_logo_flank(t, index, label, shapes):
    """モチーフの枝をロゴの左右に 1 本ずつ置く。

    ロゴを載せる前提なので、中央は必ず空ける。枝は外向きに寝かせて、
    視線が中央へ戻るようにする。
    """
    out = []
    for side, sign in (("R", 1), ("L", -1)):
        nm = f"{label}{side}"
        # sTransform の入力は XOffset/YOffset/XSize/YSize/ZRotation。
        # Center/Size/Angle は別のツールの名前で、ここでは通らない。
        #
        # 左右を ±90 度の回転で作ってはいけない。枝は根元から先へ
        # 細くなり、花にも向きのばらつきが焼き込まれているので点対称では
        # なく、+90 と -90 は鏡像ではなく 180 度回転の関係になる。
        # 右と同じ向きに回したうえで、左だけ横を反転する。
        t.tool(
            nm,
            "sTransform",
            {
                "Input": I(op=shapes),
                # ロゴの端からの隙間で置く。絶対位置にすると、
                # 横長のロゴを入れたときに枝が重なる。
                "XOffset": I(
                    expr=f"{sign}*(0.31*Ctrl.LogoSize+Ctrl.OrnSpread)"
                ),
                # 枝は根元から先へ伸びるので、回すと重心が下へずれる。
                # 伸びたぶんの半分を戻してロゴと高さを揃える。
                "YOffset": I(expr="0.043*Ctrl.OrnScale"),
                "XSize": I(expr=("-1*" if sign < 0 else "") + "Ctrl.OrnScale"),
                "YSize": I(expr="Ctrl.OrnScale"),
                # X を反転すると回転の向きも反転する。
                # 右と同じ -90 を左にも与えると、鏡像ではなく
                # 180 度ずれた形（片方が上、片方が下）になる。
                "ZRotation": I(90 if sign < 0 else -90),
            },
            pos=(-2000 + 140 * index, 120 + 70 * sign),
        )
        out.append(nm)
    return out


def _logo_ctrl(t, *, motif=False, spread=0.06, in_pct=30, out_pct=20, **kw):
    c, i = logo_controls(**kw)
    if motif:
        # モチーフの出し分けは Ctrl.M0〜M3 でやる。これを入れずに
        # add_motif_ornament を呼ぶと、ゲートの式が解けずに Blend が 0 に
        # なって、枝が 1 本も出ない（しかもエラーにはならない）。
        m_c, m_i = motif_controls()
        c.update(m_c)
        i.update(m_i)
        o_c, o_i = ornament_controls(spread=spread, scale=1.5)
        c.update(o_c)
        i.update(o_i)
    # LabelControl は「次に続く N 本」を畳む。数が多いと次の見出し自体を
    # 巻き込み、Inspector の入れ子が狂う。公開する本数と必ず一致させる。
    # Logo: Logo Image / Logo Size / Offset X / Offset Y / Shadow = 5
    # Accent: Show Accent / Accent Color の R,G,B = 4
    #   （Laurel だけ Motif / Spread / Scale が増えて 7）
    h_c, h_i = _headers(("HdrText", "Logo", 5),
                        ("HdrOrn", "Accent", 4 if motif else 4),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-3200, -220),
                            in_pct=in_pct, out_pct=out_pct))
    return "Ctrl"


def _logo_base(group, *, motif=False, **kw):
    t = Template(group, category="Generators")
    _logo_ctrl(t, motif=motif, **kw)
    xf = add_logo_loader(t)
    # 影はどの型にも敷く。実写の上でロゴが読めるかはここで決まる
    shadow = add_logo_shadow(t, xf)
    return t, xf, shadow


def logo_veil():
    """霞の向こうから像を結ぶ。下に細い金の罫線が左右へ伸びる。"""
    t, xf, sh = _logo_base("ElegantLogoVeil")
    soft = add_veil(t, xf)
    rule = add_rule_pair(t)
    finish_logo(t, [(sh, "Ctrl.E0*Ctrl.Shadow"), (soft, "Ctrl.E0"),
                    (rule, "Ctrl.E2*Ctrl.ShowAccent")], label="Logo")
    return "30 Logo Veil", t.render(), "Generators"


def logo_shine():
    """ロゴの内側だけを金の光が横切る。"""
    t, xf, sh = _logo_base("ElegantLogoShine")
    shine = add_shine(t, xf)
    # 光の筋の色はグラデーションに焼いてあるので、Accent Color は効かない
    finish_logo(t, [(sh, "Ctrl.E0*Ctrl.Shadow"), (xf, "Ctrl.E0"),
                    (shine, "Ctrl.E0*Ctrl.ShowAccent", "Screen")], label="Logo",
                accent_color=False)
    return "31 Logo Shine", t.render(), "Generators"


def logo_laurel():
    """ロゴの左右にモチーフの小枝が開く。教室・サークル向け。"""
    t, xf, sh = _logo_base("ElegantLogoLaurel", motif=True, size=0.46,
                           spread=0.17)
    orn = add_motif_ornament(t, place_logo_flank, stage=2)
    finish_logo(t, [(sh, "Ctrl.E0*Ctrl.Shadow"), (xf, "Ctrl.E0"),
                    (orn, "Ctrl.ShowAccent*Ctrl.OrnOpacity")], label="Logo",
                size=0.46, accent_color=False)
    t.expose("Ctrl", "Motif", "Motif", default=0)
    # 小枝の位置は 0.31*LogoSize+OrnSpread で決まる。LogoSize は
    # ロゴの高さに対する倍率なので、横長のロゴでは枝が内側に入り込む。
    # 仮ロゴ（ほぼ正方形）では問題なかったが、実際のロゴ
    # （Arthur Murray は横長）を入れたら枝が文字に重なった。
    # 横長のロゴのほうが多いので、既定を広げる。
    t.expose("Ctrl", "OrnSpread", "Accent Gap", default=0.17)
    t.expose("Ctrl", "OrnScale", "Accent Scale", default=1.5)
    return "32 Logo Laurel", t.render(), "Generators"


def logo_pop():
    """キレよく拡大して着地。光条が一瞬走る。"""
    t, xf, sh = _logo_base("ElegantLogoPop")
    # 行き過ぎて戻る。戻り幅は小さくしないと、素材として落ち着かない
    # 行き過ぎて戻る。以前の式は A0=1 で 1.03 になり、3% 大きいまま
    # 止まっていた（しかも sin の項は行き過ぎではなく途中のへこみ）。
    # イージング前の生の進行 PI0 を使うと、厳密に等倍で止められる。
    t.tool("PopXf", "Transform", {
        "Input": I(op=xf),
        "Size": I(expr="1-0.20*(1-Ctrl.A0)"
                       "+0.055*max(0,sin((Ctrl.PI0-0.55)*6.9813))"),
        # 動いているあいだだけブレる。止まれば速度 0 なので消える
        "MotionBlur": I(1), "Quality": I(4), "ShutterAngle": I(180),
    }, pos=(-560, 0))
    rays = add_rays(t)
    finish_logo(t, [(sh, "Ctrl.E0*Ctrl.Shadow"), ("PopXf", "Ctrl.E0"),
                    (rays, "Ctrl.ShowAccent")], label="Logo")
    return "35 Logo Pop", t.render(), "Generators"


def logo_slide():
    """横からすべって止まり、下を帯が走る。"""
    t, xf, sh = _logo_base("ElegantLogoSlide")
    t.tool("SlideXf", "Transform", {
        "Input": I(op=xf),
        "Center": I(expr="Point(0.5-0.085*(1-Ctrl.A0), 0.5)"),
        "MotionBlur": I(1), "Quality": I(4), "ShutterAngle": I(180),
    }, pos=(-560, 0))
    bar = add_under_bar(t)
    finish_logo(t, [(sh, "Ctrl.E0*Ctrl.Shadow"), ("SlideXf", "Ctrl.E0"),
                    (bar, "Ctrl.E2*Ctrl.ShowAccent")], label="Logo")
    return "36 Logo Slide", t.render(), "Generators"


def logo_cinematic():
    """暗がりから像が立ち上がり、ゆっくり寄って止まる。"""
    t, xf, sh = _logo_base("ElegantLogoCinematic", color=(1.0, 0.97, 0.92))
    cine = add_cinematic(t, xf)
    finish_logo(t, [(sh, "Ctrl.E0*Ctrl.Shadow"), (cine, "Ctrl.E0")], label="Logo", accent=False)
    return "40 Logo Cinematic", t.render(), "Generators"


def logo_street():
    """色収差のずれが寄り集まって像が合う。ストリート寄り。"""
    t, xf, sh = _logo_base("ElegantLogoStreet", color=(1.0, 0.97, 0.92))
    sp = add_split(t, xf)
    finish_logo(t, [(sh, "Ctrl.E0*Ctrl.Shadow"), (sp, "Ctrl.E0")], label="Logo", accent=False)
    return "41 Logo Street", t.render(), "Generators"


# ------------------------------------------- 50番台: 名前テロップ


def _lt_ctrl(t, *, plate=False, couple=False, **kw):
    c, i = lt_controls(plate=0.45 if plate else 0.0, **kw)
    # LBLC_NumInputs は ControlGroup でまとめた行数ではなく生の入力本数。
    # 宣言が実際より多いと、次の見出しを巻き込んで入れ子が狂う。
    h_c, h_i = _headers(("HdrText", "Name", 9),
                        ("HdrOrn", "Layout",
                         7 + (1 if plate else 0) + (1 if couple else 0)),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-1800, -220),
                            in_pct=22, out_pct=18))
    return "Ctrl"


def name_simple():
    """細い罫線と 2 行。いちばん使う型。"""
    t = Template("ElegantNameSimple")
    _lt_ctrl(t)
    nm, sb = add_lt_text(t)
    rule = add_lt_rule(t)
    finish_lt(t, [(nm, None), (sb, None),
                  (rule, "Ctrl.ShowAccent")])
    return "50 Name Simple", t.render()


def name_couple():
    """カップル 2 名を 1 枚で出す。社交ダンスでは 2 人 1 組が基本。

    1 人ずつ出すと切り替えが忙しく、本編の邪魔になる。
    """
    t = Template("ElegantNameCouple")
    _lt_ctrl(t, width=0.42, couple=True)
    # 区切りは文字で置かない。セリフ体に ◆ がなく豆腐になる。
    # フォントを替えてもユーザーが差し替えたときに同じ問題が出るので、
    # 図形で描く。
    nm, sb = add_lt_text(t, name="Akira            Seiko", sub="Waltz")
    rule = add_lt_rule(t)
    div = add_couple_divider(t)
    finish_lt(t, [(nm, None), (sb, None),
                  (div, "Ctrl.ShowAccent"),
                  (rule, "Ctrl.ShowAccent")], width=0.42, couple=True)
    return "51 Name Couple", t.render()


def name_plate():
    """半透明の帯を敷く型。明るい会場で罫線だけだと読めないとき用。"""
    t = Template("ElegantNamePlate")
    _lt_ctrl(t, plate=True)
    nm, sb = add_lt_text(t)
    plate = add_lt_plate(t)
    rule = add_lt_rule(t)
    finish_lt(t, [(plate, "Ctrl.A2*Ctrl.B2"), (nm, None), (sb, None),
                  (rule, "Ctrl.ShowAccent")], plate=True)
    return "52 Name Plate", t.render()


def name_script():
    """氏名を筆記体で。ウェディング寄り。"""
    t = Template("ElegantNameScript")
    _lt_ctrl(t)
    nm, sb = add_lt_text(t, name_size=0.062)
    t.tools["NameText"].fields["Inputs"]["Font"] = I(font("script")[0])
    rule = add_lt_rule(t)
    finish_lt(t, [(nm, None), (sb, None),
                  (rule, "Ctrl.ShowAccent")])
    return "53 Name Script", t.render()


# --------------------------------------- 70番台: シネマ系タイトル


def _cine_ctrl(t, *, bars=False, **kw):
    c, i = cine_controls(**kw)
    h_c, h_i = _headers(("HdrText", "Title", 10),
                        ("HdrOrn", "Look", 7 if bars else 6),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-1800, -220),
                            in_pct=28, out_pct=20))
    return "Ctrl"


def cine_center():
    """中央に 2 行。下にヘアライン。字面だけで見せる型。"""
    t = Template("ElegantCineCenter")
    _cine_ctrl(t)
    txt = add_cine_text(t)
    rule = add_cine_rule(t)
    finish_cine(t, [(txt, None), (rule, "Ctrl.E2*Ctrl.ShowRule")])
    return "70 Cinematic Center", t.render()


def cine_subtitle():
    """主題を大きく、下に小さく日付と会場。記録映像の冒頭向け。"""
    t = Template("ElegantCineSubtitle")
    _cine_ctrl(t, tracking=2.2)  # expose 側も cine_controls から導く
    txt = add_cine_text(t, title_size=0.090, sub_size=0.021,
                        title_y=0.555, sub_y=0.405)
    rule = add_cine_rule(t, y=0.472)
    finish_cine(t, [(txt, None), (rule, "Ctrl.E2*Ctrl.ShowRule")],
                tracking=2.2)
    return "71 Cinematic Subtitle", t.render()


def cine_contact():
    """教室名・誘い文句・連絡先の 3 行。PV の締めに。"""
    t = Template("ElegantCineContact")
    _cine_ctrl(t, tracking=2.0)
    txt = add_contact_text(t)
    rule = add_cine_rule(t, y=0.548)
    finish_cine(t, [(txt, None), (rule, "Ctrl.E2*Ctrl.ShowRule")],
                tracking=2.0)
    return "73 Contact Card", t.render()


def cine_bars():
    """上下の黒帯が入り、そのなかに文字。帯は高さ 0 で消せる。"""
    t = Template("ElegantCineBars")
    _cine_ctrl(t, bars=True, scale_in=1.045, bars_h=0.09)
    txt = add_cine_text(t)
    rule = add_cine_rule(t)
    bars = add_cine_bars(t)
    finish_cine(t, [(bars, "Ctrl.B0"), (txt, None),
                    (rule, "Ctrl.E2*Ctrl.ShowRule")], bars=True,
                scale_in=1.045)
    return "72 Cinematic Bars", t.render()


# ------------------------- 80/90番台: エンドロール・章扉・バッジ


def credit_roll():
    """下から上へ等速で上がるエンドロール。速さは尺に追従する。"""
    t = Template("ElegantCreditRoll")
    c, i = credit_controls()
    h_c, h_i = _headers(("HdrText", "Credits", 4),
                        ("HdrOrn", "Look", 1),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-1800, -220), in_pct=6, out_pct=6))
    roll = add_credit_roll(t)
    cut = add_roll_fade(t, roll)
    add_canvas(t)
    add_output(t, stack(t, [(cut, "Ctrl.E0")]))
    t.expose("Ctrl", "HdrText", "Credits")
    t.expose("CreditText", "StyledText", "Credits")
    t.expose("CreditText", "Size", "Font Size")
    t.expose("Ctrl", "LineHeight", "Line Height", default=1.35)
    t.expose("Ctrl", "RollSpeed", "Speed", default=1.0)
    t.expose("Ctrl", "HdrOrn", "Look")
    t.expose("Ctrl", "FadeHeight", "Fade Height", default=0.14)
    t.expose("Ctrl", "HdrAnim", "Animation")
    t.expose("Ctrl", "InEnable", "In Animation", default=1)
    t.expose("Ctrl", "InPct", "In Duration (%)", default=6)
    t.expose("Ctrl", "OutEnable", "Out Animation", default=1)
    t.expose("Ctrl", "OutPct", "Out Duration (%)", default=6)
    return "80 Credit Roll", t.render()


def chapter_divider():
    """章扉。「第 2 部」のような区切り。"""
    t = Template("ElegantChapter")
    c, i = chapter_controls()
    h_c, h_i = _headers(("HdrText", "Chapter", 4),
                        ("HdrOrn", "Look", 5),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-1800, -220), in_pct=26, out_pct=20))
    txt = add_chapter_text(t)
    rule = add_cine_rule(t, y=0.462)
    add_canvas(t)
    add_output(t, stack(t, [(txt, None), (rule, "Ctrl.E2*Ctrl.ShowRule")]))
    t.expose("Ctrl", "HdrText", "Chapter")
    t.expose("ChapMain", "StyledText", "Chapter")
    t.expose("ChapMain", "Font", "Chapter Font", group=11)
    # Font と Style は対で出す。Style を出さないと、フォントを替えたとき
    # Hiragino 用の "W6" が残って Inspector から直せなくなる。
    t.expose("ChapMain", "Style", group=11)
    t.expose("ChapSub", "StyledText", "Sub Label")
    t.expose("Ctrl", "HdrOrn", "Look")
    t.expose("Ctrl", "ShowRule", "Show Rule", default=1)
    t.expose("Ctrl", "RuleWidth", "Rule Width", default=0.19)
    t.expose("Ctrl", "AccentRed", "Accent Color", group=51)
    t.expose("Ctrl", "AccentGreen", group=51)
    t.expose("Ctrl", "AccentBlue", group=51)
    t.expose("Ctrl", "HdrAnim", "Animation")
    t.expose("Ctrl", "InEnable", "In Animation", default=1)
    t.expose("Ctrl", "InPct", "In Duration (%)", default=26)
    t.expose("Ctrl", "OutEnable", "Out Animation", default=1)
    t.expose("Ctrl", "OutPct", "Out Duration (%)", default=20)
    return "90 Chapter Divider", t.render()


def dance_badge():
    """画面隅に小さく出す種目のバッジ。デモの切り替わりで使う。"""
    t = Template("ElegantDanceBadge")
    c, i = chapter_controls(rule_width=0.075)
    h_c, h_i = _headers(("HdrText", "Badge", 3),
                        ("HdrOrn", "Look", 5),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-1800, -220), in_pct=18, out_pct=18))
    txt, rule = add_badge(t)
    add_canvas(t)
    add_output(t, stack(t, [(txt, None), (rule, "Ctrl.E1*Ctrl.ShowRule")]))
    t.expose("Ctrl", "HdrText", "Badge")
    t.expose("BadgeText", "StyledText", "Label")
    t.expose("Ctrl", "BadgeSize", "Badge Size", default=1.0)
    t.expose("Ctrl", "Corner", "Corner (0=TL 1=TR 2=BL 3=BR)", default=3)
    t.expose("Ctrl", "HdrOrn", "Look")
    t.expose("Ctrl", "ShowRule", "Show Rule", default=1)
    t.expose("Ctrl", "AccentRed", "Accent Color", group=51)
    t.expose("Ctrl", "AccentGreen", group=51)
    t.expose("Ctrl", "AccentBlue", group=51)
    t.expose("Ctrl", "RuleWidth", "Rule Width", default=0.075)
    t.expose("Ctrl", "HdrAnim", "Animation")
    t.expose("Ctrl", "InEnable", "In Animation", default=1)
    t.expose("Ctrl", "InPct", "In Duration (%)", default=18)
    t.expose("Ctrl", "OutEnable", "Out Animation", default=1)
    t.expose("Ctrl", "OutPct", "Out Duration (%)", default=18)
    return "91 Dance Badge", t.render()


# ------------------------------------- 60番台: 写真スライドショー枠


def photo_slide():
    """写真を 1 枚読んで、ゆっくり寄る（または引く）。

    教室の PV では「過去の写真を数枚」が定番。Resolve 側で Transform に
    キーを打つより、寄り量と向きを Inspector で選べるほうが速い。
    """
    t = Template("ElegantPhotoSlide", category="Generators")
    c, i = photo_controls()
    h_c, h_i = _headers(("HdrText", "Photo", 6),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-1800, -220), in_pct=12, out_pct=12))
    xf = add_photo_frame(t)
    add_canvas(t)
    add_output(t, stack(t, [(xf, "Ctrl.E0")]))
    t.expose("Ctrl", "HdrText", "Photo")
    t.expose("Photo", "Clip", "Photo")
    t.expose("Ctrl", "PhotoSize", "Photo Size", default=1.0)
    t.expose("Ctrl", "Zoom", "Zoom Amount", default=0.05)
    t.expose("Ctrl", "Direction", "Direction (0=In 1=Out)", default=0)
    t.expose("Ctrl", "PanX", "Pan X", default=0.0)
    t.expose("Ctrl", "PanY", "Pan Y", default=0.0)
    t.expose("Ctrl", "HdrAnim", "Animation")
    t.expose("Ctrl", "InEnable", "In Animation", default=1)
    t.expose("Ctrl", "InPct", "In Duration (%)", default=12)
    t.expose("Ctrl", "OutEnable", "Out Animation", default=1)
    t.expose("Ctrl", "OutPct", "Out Duration (%)", default=12)
    return "60 Photo Slide", t.render(), "Generators"


# ------------------------------------------- 25: 不透明な背景


def gradient_background():
    """中央が明るい、不透明な地。タイトルやエンドロールの下に敷く。

    いまの重ねる素材はすべて透過で、下に敷く絵がない。
    タイトル単体のカット、エンドロールの地、PV の冒頭で毎回要る。
    """
    t = Template("ElegantBackdrop", category="Generators")
    c, i = bg_controls()
    h_c, h_i = _headers(("HdrOrn", "Backdrop", 6),
                        ("HdrText", "Particles", 6),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-3200, -220), in_pct=10, out_pct=10))
    bg = add_gradient_bg(t)
    spark = add_sparkle_field(t, count=34)
    add_canvas(t)
    add_output(t, stack(t, [(bg, "Ctrl.E0"),
                            (spark, "Ctrl.E0*Ctrl.Amount", "Screen")]))
    t.expose("Ctrl", "HdrOrn", "Backdrop")
    t.expose("Ctrl", "InnerRed", "Center Color", group=41)
    t.expose("Ctrl", "InnerGreen", group=41)
    t.expose("Ctrl", "InnerBlue", group=41)
    t.expose("Ctrl", "OuterRed", "Edge Color", group=42)
    t.expose("Ctrl", "OuterGreen", group=42)
    t.expose("Ctrl", "OuterBlue", group=42)
    t.expose("Ctrl", "HdrText", "Particles")
    t.expose("Ctrl", "Amount", "Particles", default=0.5)
    t.expose("Ctrl", "Size", "Size", default=1.0)
    t.expose("Ctrl", "Speed", "Speed", default=1.0)
    t.expose("Ctrl", "TintRed", "Particle Color", group=43)
    t.expose("Ctrl", "TintGreen", group=43)
    t.expose("Ctrl", "TintBlue", group=43)
    t.expose("Ctrl", "HdrAnim", "Animation")
    t.expose("Ctrl", "InEnable", "In Animation", default=1)
    t.expose("Ctrl", "InPct", "In Duration (%)", default=10)
    t.expose("Ctrl", "OutEnable", "Out Animation", default=1)
    t.expose("Ctrl", "OutPct", "Out Duration (%)", default=10)
    return "25 Backdrop", t.render(), "Generators"


def logo_reveal():
    """光が横切り、その光がロゴを現していく。

    ほかの 6 種がロゴを「出す」のに対し、これは覆いを外して「現す」。
    画面に何も飛び込んでこないので、本映像の上ではいちばん邪魔にならない。
    エンディングのロゴカードに向く。
    """
    t, xf, sh = _logo_base("ElegantLogoReveal", color=(1.0, 0.97, 0.92))
    rev = add_sweep_reveal(t, xf)
    finish_logo(t, [(sh, "Ctrl.E0*Ctrl.Shadow"), (rev, "Ctrl.B0")],
                label="Logo", accent=False)
    return "42 Logo Reveal", t.render(), "Generators"


# ---------------------------- 45/46: ストリート・ディスコ系のロゴ


def stack_street(t, layers, prefix="SMrg"):
    """ストリート系の中間合成。

    いちばん下から順に重ねる。Canvas を下敷きにしないのは、
    グレインや寄りを「絵ができたあと」に掛けたいから。
    """
    below = None
    for i, layer in enumerate(layers, start=1):
        fg, blend = layer[0], layer[1]
        mode = layer[2] if len(layer) > 2 else None
        if below is None:
            below = fg
            continue
        name = f"{prefix}{i}"
        inputs = {"Background": I(op=below), "Foreground": I(op=fg)}
        if mode:
            inputs["ApplyMode"] = I(fuid(mode))
        if blend and blend != "1":
            inputs["Blend"] = I(expr=blend)
        t.tool(name, "Merge", inputs, pos=(-100, 40 * i))
        below = name
    return below


def _street_ctrl(t, **kw):
    c, i = street_controls(**kw)
    h_c, h_i = _headers(("HdrText", "Logo", 3),
                        ("HdrOrn", "Look", 7),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-2600, -220),
                            in_pct=18, out_pct=14))
    return "Ctrl"


def _expose_street(t, *, disc=False, leak=False, beat=False,
                   push=True, size=0.6):
    t.expose("Ctrl", "HdrText", "Logo")
    t.expose("Logo", "Clip", "Logo Image")
    t.expose("Ctrl", "LogoSize", "Logo Size", default=size)
    t.expose("Ctrl", "HdrOrn", "Look")
    t.expose("Ctrl", "NeonRed", "Neon Color", group=61, default=1.0)
    t.expose("Ctrl", "NeonGreen", group=61, default=0.56)
    t.expose("Ctrl", "NeonBlue", group=61, default=0.18)
    t.expose("Ctrl", "Flicker", "Flicker", default=1.0)
    t.expose("Ctrl", "Grain", "Film Grain", default=1.0)
    if push:
        t.expose("Ctrl", "Push", "Push In", default=1.0)
    if beat:
        t.expose("Ctrl", "BPM", "BPM", default=112)
        t.expose("Ctrl", "Beat", "Beat Pulse", default=1.0)
        t.expose("Ctrl", "BeatOffset", "Beat Offset (frames)", default=0)
    if disc:
        t.expose("Ctrl", "DiscSize", "Disc Size", default=1.0)
    if leak:
        t.expose("Ctrl", "Leak", "Light Leak", default=1.0)
    t.expose("Ctrl", "HdrAnim", "Animation")
    t.expose("Ctrl", "InEnable", "In Animation", default=1)
    t.expose("Ctrl", "InPct", "In Duration (%)", default=18)
    t.expose("Ctrl", "OutEnable", "Out Animation", default=1)
    t.expose("Ctrl", "OutPct", "Out Duration (%)", default=14)


def logo_neon():
    """ロゴのアルファから暖かいネオンの縁を作る。70 年代ディスコ。

    ロゴの PNG にネオンを焼き込む手もあるが、それだと差し替えたロゴに
    効かない。アルファから作れば、どんなロゴでも同じ質感になる。
    """
    t = Template("ElegantLogoNeon", category="Generators")
    _street_ctrl(t, disc=0.0, leak=0.0)
    xf = add_logo_loader(t)
    neon = add_neon(t, xf)
    # ネオンを下、素のロゴを上に重ねる。上を Screen にすると
    # 滲みと足し合わさって白く飛ぶ。
    body = stack_street(t, [(neon, "1"), (xf, "1")])
    pushed = add_push(t, body)
    out = add_grain(t, pushed)
    add_canvas(t)
    add_output(t, stack(t, [(out, "Ctrl.E0")]))
    _expose_street(t)
    return "45 Logo Neon", t.render(), "Generators"


def logo_disco():
    """紫の円盤を背に、虹色の光漏れが斜めに流れる。

    Hustle の発表会向け。ネオンのロゴが円盤の上に乗る。
    """
    t = Template("ElegantLogoDisco", category="Generators")
    _street_ctrl(t, size=0.46)
    xf = add_logo_loader(t)
    neon = add_neon(t, xf)
    disc = add_disc(t)
    leak = add_light_leak(t)
    # 光漏れは薄く。前に出すほど画面を覆ってしまう。
    #
    # 素のロゴを最前面に置くと、せっかくのネオンが背後に隠れて
    # ただの白いロゴに見える。参考映像（hustle_tussle_logo_movie3.mp4）と
    # 並べて気づいた。向こうはロゴそのものがネオン管として光っている。
    # 素のロゴは形を保つために薄く残すだけにして、ネオンを主役にする。
    body = stack_street(t, [
        (disc, "1"),
        (leak, "Ctrl.Leak*0.20", "Screen"),
        # 素のロゴを 0.35 まで落としていた。仮ロゴは細い線なので
        # ネオンだけで形が読めたが、塗りのある実ロゴ（Arthur Murray）を
        # 入れたらロゴが紫の円盤に沈んで読めなくなった。
        # ロゴは不透明に戻し、ネオンは縁の光として足す。
        (xf, "1"),
        (neon, "0.8", "Screen"),
    ])
    pushed = add_push(t, body)
    out = add_grain(t, pushed)
    add_canvas(t)
    add_output(t, stack(t, [(out, "Ctrl.E0")]))
    _expose_street(t, disc=True, leak=True, size=0.46)
    return "46 Logo Disco", t.render(), "Generators"


# ------------------------------- 75: キネティックタイポ（歌詞）


def lyric_line():
    """文字が順に現れる 1 行。歌詞やひとことに使う。

    ここだけは尺で正規化しない。Follower は 1 文字あたりの速さで
    動く仕組みなので、歌詞ではそのほうが自然になる。
    """
    t = Template("ElegantLyricLine")
    c, i = lyric_controls()
    h_c, h_i = _headers(("HdrText", "Lyric", 8),
                        ("HdrOrn", "Motion", 2),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-1800, -220), in_pct=20, out_pct=16))
    txt = add_lyric_text(t)
    finish_lyric(t, [(txt, "Ctrl.B0")])
    return "75 Lyric Line", t.render()


def logo_beat():
    """拍に合わせてロゴが脈打つ。BPM を数値で入れる。

    ダンスの映像では曲の拍が明瞭なので、BPM を入れられると手でキーを
    打たずに合わせられる。振れ幅は 2.2% と小さい。大きく跳ねると
    ロゴが踊っているように見えて、本編より目立ってしまう。
    """
    t = Template("ElegantLogoBeat", category="Generators")
    _street_ctrl(t, disc=0.0, leak=0.0)
    xf = add_logo_loader(t)
    neon = add_neon(t, xf)
    body = stack_street(t, [(neon, "1"), (xf, "1")])
    beat = add_beat_pulse(t, body)
    out = add_grain(t, beat)
    add_canvas(t)
    add_output(t, stack(t, [(out, "Ctrl.E0")]))
    # 拍で脈打つので、寄りは入れない。両方あると落ち着かない
    _expose_street(t, beat=True, push=False)
    return "47 Logo Beat", t.render(), "Generators"


def logo_slice():
    """ロゴを横に数段へ切り、ずれた状態から揃って像が合う。

    ストリート寄りの出し方。段ごとに別の向きへずらしておき、
    進行につれて 0 へ戻す。揃ったあとは継ぎ目が見えない。
    """
    t = Template("ElegantLogoSlice", category="Generators")
    _street_ctrl(t, disc=0.0, leak=0.0)
    xf = add_logo_loader(t)
    sl = add_slice_reveal(t, xf)
    neon = add_neon(t, sl)
    body = stack_street(t, [(neon, "1"), (sl, "1")])
    out = add_grain(t, body)
    add_canvas(t)
    add_output(t, stack(t, [(out, "Ctrl.E0")]))
    _expose_street(t, push=False)
    return "48 Logo Slice", t.render(), "Generators"


def logo_bug():
    """画面の隅に小さく出し続けるロゴ。

    ほかの 12 種はどれも中央に大きく出すので、本編を流しながら
    ずっと出しておく用途には使えない（実写に重ねて測ると中央を
    8〜31% 覆う）。記録映像で実際にいちばん使うのはこの形。
    """
    t = Template("ElegantLogoBug", category="Generators")
    c, i = bug_controls()
    h_c, h_i = _headers(("HdrText", "Logo", 7),
                        ("HdrAnim", "Animation", 4))
    c.update(h_c)
    i.update(h_i)
    t.add("Ctrl", ctrl_tool(c, i, pos=(-1800, -220), in_pct=8, out_pct=8))
    xf, sh = add_logo_bug(t)
    add_canvas(t)
    add_output(t, stack(t, [(sh, "Ctrl.E0*Ctrl.Shadow*Ctrl.Opacity"),
                            (xf, "Ctrl.E0*Ctrl.Opacity")]))
    t.expose("Ctrl", "HdrText", "Logo")
    t.expose("Logo", "Clip", "Logo Image")
    t.expose("Ctrl", "LogoSize", "Logo Size", default=0.18)
    t.expose("Ctrl", "Corner", "Corner (0=TL 1=TR 2=BL 3=BR)", default=3)
    t.expose("Ctrl", "Margin", "Margin", default=0.075)
    t.expose("Ctrl", "OffsetX", "Offset X", default=0.0)
    t.expose("Ctrl", "OffsetY", "Offset Y", default=0.0)
    t.expose("Ctrl", "Opacity", "Opacity", default=0.85)
    t.expose("Ctrl", "Shadow", "Shadow", default=0.45)
    t.expose("Ctrl", "HdrAnim", "Animation")
    t.expose("Ctrl", "InEnable", "In Animation", default=1)
    t.expose("Ctrl", "InPct", "In Duration (%)", default=8)
    t.expose("Ctrl", "OutEnable", "Out Animation", default=1)
    t.expose("Ctrl", "OutPct", "Out Duration (%)", default=8)
    return "49 Logo Bug", t.render(), "Generators"


BUILDERS = [
    sprig_large,
    sprig_lower_third,
    vine_divider,
    vine_divider_corner,
    wreath_large,
    curtain_reveal,
    gold_sparkle,
    white_bubbles,
    gold_bokeh,
    falling_petals,
    logo_veil,
    logo_shine,
    logo_laurel,
    logo_pop,
    logo_slide,
    logo_cinematic,
    logo_street,
    logo_reveal,
    logo_neon,
    logo_disco,
    logo_beat,
    logo_slice,
    logo_bug,
    name_simple,
    name_couple,
    name_plate,
    name_script,
    cine_center,
    cine_subtitle,
    cine_contact,
    cine_bars,
    credit_roll,
    chapter_divider,
    dance_badge,
    lyric_line,
    photo_slide,
    gradient_background,
    *transitions.BUILDERS,
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=None,
                    help="Edit/ 相当のディレクトリ。省略すると Resolve の置き場所")
    ap.add_argument("--fonts", default="mac", choices=("mac", "win"),
                    help="書体の組。Fusion は無いフォントを代替表示せず "
                         "何も描かないので、配る相手の環境に合わせる")
    args = ap.parse_args()
    use_fonts(args.fonts)
    root = args.out or DEFAULT_ROOT

    for build in BUILDERS:
        result = build()
        if len(result) == 3:
            name, text, kind = result
        else:
            name, text = result
            kind = "Titles"
        dest = root / kind / CATEGORY
        dest.mkdir(parents=True, exist_ok=True)
        (dest / f"{name}.setting").write_text(text, encoding="utf-8")
        print(f"wrote {kind}/{CATEGORY}/{name}.setting")


if __name__ == "__main__":
    main()
