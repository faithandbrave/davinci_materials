"""映像の上に重ねて使うエフェクト（Fusion Generators）。

タイトルや赤い幕の上に、さらに重ねる想定の素材。いずれも背景は透明で、
Resolve では上のトラックに置いて合成モードを Screen か Add にする。

共通の考え方
------------
* 粒は 1 つずつシェイプとして置き、位置と明るさを式で動かす。
  パーティクルは種を変えるたびに結果が変わり、尺を変えると破綻するが、
  式で書けばクリップの尺に追従し、何度レンダーしても同じ絵になる。
* 動きはクリップの尺で正規化する。`comp.RenderEnd` を見るので、
  タイムライン上で尺を変えても速さの印象が変わらない。
* 乱数は決まった種から引く。レンダーのたびに配置が変わると、
  やり直しのたびに見え方が変わって比べられない。
"""

from __future__ import annotations

import math
import random

from engine import I, Ordered, uc_slider, uc_slider_clamped
from parts import (
    SOFT_GOLD,
    add_canvas,
    add_output,
    ellipse_points,
    generator_image_tab,
    petal_points,
    shape_polyline,
    stack,
)

#: クリップの尺で正規化した進行（0→1）。尺を変えても速さの印象が変わらない。
PROGRESS = "(time-comp.RenderStart)/max(1,comp.RenderEnd-comp.RenderStart)"


def overlay_controls(*, amount=1.0, size=1.0, speed=1.0, color=SOFT_GOLD):
    """重ねもの共通の UserControl。"""
    r, g, b = color
    controls = Ordered(
        {
            "Amount": uc_slider_clamped("Amount", amount, 0, 1),
            "Size": uc_slider("Size", size, 0.1, 4),
            "Speed": uc_slider("Speed", speed, 0.1, 4),
            "TintRed": uc_slider_clamped("Color", r, 0, 1),
            "TintGreen": uc_slider_clamped("", g, 0, 1),
            "TintBlue": uc_slider_clamped("", b, 0, 1),
        }
    )
    inputs = {
        "Amount": I(amount),
        "Size": I(size),
        "Speed": I(speed),
        "TintRed": I(r),
        "TintGreen": I(g),
        "TintBlue": I(b),
    }
    return controls, inputs


def expose_overlay(t, ctrl="Ctrl", *, label="Overlay", amount=1.0,
                   size=1.0, speed=1.0, in_pct=15, out_pct=15):
    t.expose(ctrl, "HdrOrn", label)
    t.expose(ctrl, "Amount", "Amount", default=amount)
    t.expose(ctrl, "Size", "Size", default=size)
    t.expose(ctrl, "Speed", "Speed", default=speed)
    t.expose(ctrl, "TintRed", "Color", group=41)
    t.expose(ctrl, "TintGreen", group=41)
    t.expose(ctrl, "TintBlue", group=41)
    t.expose(ctrl, "HdrAnim", "Animation")
    t.expose(ctrl, "InEnable", "In Animation", default=1)
    t.expose(ctrl, "InPct", "In Duration (%)", default=in_pct)
    t.expose(ctrl, "OutEnable", "Out Animation", default=1)
    t.expose(ctrl, "OutPct", "Out Duration (%)", default=out_pct)


def _tint(ctrl):
    return {
        "Red": I(expr=f"{ctrl}.TintRed"),
        "Green": I(expr=f"{ctrl}.TintGreen"),
        "Blue": I(expr=f"{ctrl}.TintBlue"),
        "Alpha": I(1),
    }


# ------------------------------------------------------- 金のきらきら


def add_sparkle_field(t, *, ctrl="Ctrl", count=58, seed=20261227,
                      spread_x=0.48, spread_y=0.28, pos=(-2000, 0)):
    """4 条の光を持つ星をばらまき、各自の周期で瞬かせる。

    ノイズを閾値で抜く作り方だと、峰の広がりがそのまま出て金色の絨毯に
    なる。星を個別に置くほうが、形も密度も狙いどおりになる。
    """
    rnd = random.Random(seed)
    stars = []
    for i in range(count):
        x = rnd.uniform(-spread_x, spread_x)
        y = rnd.uniform(-spread_y, spread_y)
        size = rnd.uniform(0.013, 0.040)
        speed = rnd.uniform(0.09, 0.24)
        phase = rnd.uniform(0, 6.283)
        name = f"Star{i}"
        t.tool(
            name,
            "sStar",
            {
                "Points": I(4),
                "Depth": I(0.075),
                "Width": I(expr=f"{size:.5f}*{ctrl}.Size"),
                "Height": I(expr=f"{size:.5f}*{ctrl}.Size"),
                "Translate.X": I(x),
                "Translate.Y": I(y),
                "Angle": I(rnd.uniform(0, 90)),
                "Solid": I(1),
                "AllowCombining": I(0),
                "Opacity": I(
                    expr=f"max(0,sin(time*{speed:.4f}*{ctrl}.Speed+{phase:.4f}))^3"
                ),
                **_tint(ctrl),
            },
            pos=(pos[0] + 42 * i, pos[1]),
        )
        stars.append(name)

    t.tool(
        "SparkShapes",
        "sMerge",
        {f"Input{i}": I(op=s) for i, s in enumerate(stars, start=1)},
        pos=(pos[0] + 42 * (count + 1), pos[1]),
    )
    t.tool(
        "SparkRender",
        "sRender",
        {"Input": I(op="SparkShapes"), **generator_image_tab()},
        pos=(pos[0] + 42 * (count + 2), pos[1]),
    )
    t.tool(
        "SparkGlow",
        "Glow",
        {
            "Input": I(op="SparkRender"),
            # 強くかけると 4 条の形が潰れて、ただの丸い点になる
            "XGlowSize": I(expr="6*(Canvas.Width/1920)"),
            "Glow": I(0.55),
            "GreenScale": I(0.88),
            "BlueScale": I(0.58),
            "BlendClone": I(1.0),
        },
        pos=(pos[0] + 42 * (count + 3), pos[1]),
    )
    return "SparkGlow"


# ------------------------------------------------------- 白いシャボン玉


def add_bubbles(t, *, ctrl="Ctrl", count=26, seed=7781, pos=(-2000, 0)):
    """下から上へゆっくり上がる、白いシャボン玉。

    膜は薄いので、輪郭の環がいちばん強く、中は淡く抜ける。
    塗りつぶした丸だと玉にしか見えないので、淡い塗りと細い環を重ねる。
    """
    rnd = random.Random(seed)
    shapes = []
    for i in range(count):
        x = rnd.uniform(-0.48, 0.48)
        r = rnd.uniform(0.010, 0.040)
        # 画面の下から上へ 1 往復ぶん流す。開始位置をずらして切れ目をなくす
        start = -0.42 - rnd.uniform(0.0, 1.05)
        rise = rnd.uniform(0.95, 1.35)
        drift = rnd.uniform(-0.05, 0.05)
        wob = rnd.uniform(1.4, 3.1)
        ph = rnd.uniform(0, 6.283)
        ty = (
            f"{start:.4f}+{rise:.4f}*{ctrl}.Speed*{PROGRESS}"
        )
        tx = f"{x:.4f}+{drift:.4f}*sin({wob:.3f}*6.283*{PROGRESS}+{ph:.3f})"
        # 画面の外にいるあいだは消しておく
        fade = f"min(1,max(0,(1.0-abs({ty})*1.9)))"

        body = f"Bub{i}"
        t.tool(
            body,
            "sEllipse",
            {
                "Width": I(expr=f"{r:.5f}*2*{ctrl}.Size"),
                "Height": I(expr=f"{r:.5f}*2*{ctrl}.Size"),
                "Translate.X": I(expr=tx),
                "Translate.Y": I(expr=ty),
                "Solid": I(1),
                "AllowCombining": I(0),
                "Opacity": I(expr=f"0.10*{fade}"),
                **_tint(ctrl),
            },
            pos=(pos[0] + 48 * i, pos[1]),
        )
        shapes.append(body)

        ring = f"BubRing{i}"
        t.tool(
            ring,
            "sEllipse",
            {
                "Width": I(expr=f"{r:.5f}*2*{ctrl}.Size"),
                "Height": I(expr=f"{r:.5f}*2*{ctrl}.Size"),
                "Translate.X": I(expr=tx),
                "Translate.Y": I(expr=ty),
                "Solid": I(0),
                # 輪が細すぎた。実写に重ねて素材のある画素だけで
                # 明度差を測ったら、明るい背景で 13.5。23 Falling Petals の
                # 45.2 と比べて、控えめを通り越して見えていない。
                # 白は明るい背景と差が付きにくいので、太さで稼ぐ。
                "BorderWidth": I(expr=f"{r * 0.20:.5f}*{ctrl}.Size"),
                "AllowCombining": I(0),
                "Opacity": I(expr=f"0.85*{fade}"),
                **_tint(ctrl),
            },
            pos=(pos[0] + 48 * i, pos[1] + 40),
        )
        shapes.append(ring)

        # 膜の照り返し。上寄りに小さな弧を 1 つ
        spec = f"BubSpec{i}"
        t.tool(
            spec,
            "sEllipse",
            {
                "Width": I(expr=f"{r * 0.46:.5f}*{ctrl}.Size"),
                "Height": I(expr=f"{r * 0.30:.5f}*{ctrl}.Size"),
                "Translate.X": I(expr=f"({tx})-{r * 0.34:.5f}"),
                "Translate.Y": I(expr=f"({ty})+{r * 0.42:.5f}"),
                "Solid": I(1),
                "AllowCombining": I(0),
                "Opacity": I(expr=f"0.55*{fade}"),
                **_tint(ctrl),
            },
            pos=(pos[0] + 48 * i, pos[1] + 80),
        )
        shapes.append(spec)

    t.tool(
        "BubShapes",
        "sMerge",
        {f"Input{i}": I(op=s) for i, s in enumerate(shapes, start=1)},
        pos=(pos[0] + 48 * (count + 1), pos[1]),
    )
    t.tool(
        "BubRender",
        "sRender",
        {"Input": I(op="BubShapes"), **generator_image_tab()},
        pos=(pos[0] + 48 * (count + 2), pos[1]),
    )
    t.tool(
        "BubSoft",
        "Blur",
        {"Input": I(op="BubRender"), "XBlurSize": I(expr="1.6*(Canvas.Width/1920)")},
        pos=(pos[0] + 48 * (count + 3), pos[1]),
    )
    return "BubSoft"


# --------------------------------------------------------- 玉ボケ


def add_bokeh(t, *, ctrl="Ctrl", count=34, seed=424242, pos=(-2000, 0)):
    """ピントの外れた光の玉。ゆっくり流れて明滅する。"""
    rnd = random.Random(seed)
    shapes = []
    for i in range(count):
        x = rnd.uniform(-0.50, 0.50)
        y0 = rnd.uniform(-0.30, 0.30)
        r = rnd.uniform(0.008, 0.030)
        dx = rnd.uniform(-0.07, 0.07)
        dy = rnd.uniform(0.02, 0.10)
        ph = rnd.uniform(0, 6.283)
        sp = rnd.uniform(0.05, 0.13)
        name = f"Bok{i}"
        t.tool(
            name,
            "sEllipse",
            {
                "Width": I(expr=f"{r:.5f}*2*{ctrl}.Size"),
                "Height": I(expr=f"{r:.5f}*2*{ctrl}.Size"),
                "Translate.X": I(expr=f"{x:.4f}+{dx:.4f}*{ctrl}.Speed*{PROGRESS}"),
                "Translate.Y": I(expr=f"{y0:.4f}+{dy:.4f}*{ctrl}.Speed*{PROGRESS}"),
                "Solid": I(1),
                "AllowCombining": I(0),
                "Opacity": I(
                    expr=f"0.22*(0.55+0.45*sin(time*{sp:.4f}*{ctrl}.Speed+{ph:.3f}))"
                ),
                **_tint(ctrl),
            },
            pos=(pos[0] + 46 * i, pos[1]),
        )
        shapes.append(name)

    t.tool(
        "BokShapes",
        "sMerge",
        {f"Input{i}": I(op=s) for i, s in enumerate(shapes, start=1)},
        pos=(pos[0] + 46 * (count + 1), pos[1]),
    )
    t.tool(
        "BokRender",
        "sRender",
        {"Input": I(op="BokShapes"), **generator_image_tab()},
        pos=(pos[0] + 46 * (count + 2), pos[1]),
    )
    # ピントが外れている体なので、強めにぼかす
    t.tool(
        "BokBlur",
        "Blur",
        {"Input": I(op="BokRender"), "XBlurSize": I(expr="11*(Canvas.Width/1920)")},
        pos=(pos[0] + 46 * (count + 3), pos[1]),
    )
    t.tool(
        "BokGlow",
        "Glow",
        {
            "Input": I(op="BokBlur"),
            "XGlowSize": I(expr="16*(Canvas.Width/1920)"),
            "Glow": I(0.45),
            "BlendClone": I(1.0),
        },
        pos=(pos[0] + 46 * (count + 4), pos[1]),
    )
    return "BokGlow"


# ------------------------------------------------------- 舞い落ちる花びら


def add_petals(t, *, ctrl="Ctrl", count=42, seed=31415, pos=(-2000, 0)):
    """上から下へ舞い落ちる花びら。

    まっすぐ落とすと紙吹雪になる。横に揺らしながら、落ちる速さも
    1 枚ずつ変えると、空気に乗って降りてくるように見える。
    """
    rnd = random.Random(seed)
    shapes = []
    for i in range(count):
        x = rnd.uniform(-0.50, 0.50)
        start = 0.40 + rnd.uniform(0.0, 1.10)
        fall = rnd.uniform(1.00, 1.55)
        sway = rnd.uniform(0.03, 0.10)
        wob = rnd.uniform(1.2, 2.8)
        ph = rnd.uniform(0, 6.283)
        size = rnd.uniform(0.020, 0.046)
        spin = rnd.uniform(-180, 180)
        tilt = rnd.uniform(0, 360)

        ty = f"{start:.4f}-{fall:.4f}*{ctrl}.Speed*{PROGRESS}"
        tx = f"{x:.4f}+{sway:.4f}*sin({wob:.3f}*6.283*{PROGRESS}+{ph:.3f})"
        fade = f"min(1,max(0,(1.0-abs({ty})*1.85)))"

        name = f"Petal{i}"
        sp = shape_polyline(
            t, name, petal_points(size, size * 0.86, 0.0, notch=0.2), closed=True
        )
        t.tool(
            name,
            "sPolygon",
            {
                "Polyline": I(op=sp, src="Value"),
                "Solid": I(1),
                "AllowCombining": I(0),
                "Size": I(expr=f"{ctrl}.Size"),
                "Center": I(expr=f"Point({tx}, {ty})"),
                "ZRotation": I(expr=f"{tilt:.1f}+{spin:.1f}*{PROGRESS}"),
                "Opacity": I(expr=f"0.9*{fade}"),
                **_tint(ctrl),
            },
            pos=(pos[0] + 46 * i, pos[1]),
            DrawMode="ModifyOnly",
        )
        shapes.append(name)

    t.tool(
        "PetalShapes",
        "sMerge",
        {f"Input{i}": I(op=s) for i, s in enumerate(shapes, start=1)},
        pos=(pos[0] + 46 * (count + 1), pos[1]),
    )
    t.tool(
        "PetalRender",
        "sRender",
        {"Input": I(op="PetalShapes"), **generator_image_tab()},
        pos=(pos[0] + 46 * (count + 2), pos[1]),
    )
    return "PetalRender"


def finish_overlay(t, src, blend, *, label="Overlay", **kw):
    """重ねものの出口。全体の不透明度と In/Out をかける。"""
    add_canvas(t)
    top = stack(t, [(src, blend)])
    add_output(t, top)
    expose_overlay(t, label=label, **kw)


# --------------------------------------------------- 不透明な背景

#: 背景の既定色。深い葡萄酒色から黒へ落とす。
#: 赤い幕と並べても喧嘩せず、金色の装飾が沈まない明度に取る。
BG_INNER = (0.145, 0.034, 0.055)
BG_OUTER = (0.012, 0.008, 0.013)


def bg_controls(*, inner=BG_INNER, outer=BG_OUTER, amount=0.5):
    ir, ig, ib = inner
    orr, og, ob = outer
    controls = Ordered(
        {
            "InnerRed": uc_slider_clamped("Center Color", ir, 0, 1),
            "InnerGreen": uc_slider_clamped("", ig, 0, 1),
            "InnerBlue": uc_slider_clamped("", ib, 0, 1),
            "OuterRed": uc_slider_clamped("Edge Color", orr, 0, 1),
            "OuterGreen": uc_slider_clamped("", og, 0, 1),
            "OuterBlue": uc_slider_clamped("", ob, 0, 1),
            "Amount": uc_slider_clamped("Particles", amount, 0, 1),
            "Speed": uc_slider("Speed", 1.0, 0.1, 4),
            "Size": uc_slider("Size", 1.0, 0.1, 4),
            "TintRed": uc_slider_clamped("Particle Color", SOFT_GOLD[0], 0, 1),
            "TintGreen": uc_slider_clamped("", SOFT_GOLD[1], 0, 1),
            "TintBlue": uc_slider_clamped("", SOFT_GOLD[2], 0, 1),
        }
    )
    inputs = {
        "InnerRed": I(ir), "InnerGreen": I(ig), "InnerBlue": I(ib),
        "OuterRed": I(orr), "OuterGreen": I(og), "OuterBlue": I(ob),
        "Amount": I(amount), "Speed": I(1.0), "Size": I(1.0),
        "TintRed": I(SOFT_GOLD[0]), "TintGreen": I(SOFT_GOLD[1]),
        "TintBlue": I(SOFT_GOLD[2]),
    }
    return controls, inputs


def add_gradient_bg(t, *, ctrl="Ctrl", pos=(-2600, -400)):
    """中央が明るい放射グラデーションの、不透明な地。

    いまの重ねる素材はすべて透過で、下に敷く絵がない。タイトル単体の
    カット、エンドロールの地、PV の冒頭で毎回これが要る。

    実写の上に重ねないので、少し動いても邪魔にはならない。
    """
    import fusionfmt

    t.tool(
        "BgBase",
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "Type": I(__import__("engine").fuid("Gradient")),
            "GradientType": I(__import__("engine").fuid("Radial")),
            "Start": I(expr="Point(0.5, 0.5)"),
            "End": I(expr="Point(1.02, 0.5)"),
            "Gradient": I(
                fusionfmt.Raw(
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { 1, 1, 1, 1 },\n"
                    "\t\t\t\t\t\t\t\t\t[1] = { 0, 0, 0, 1 }\n"
                    "\t\t\t\t\t\t\t\t}\n"
                    "\t\t\t\t\t\t\t}"
                )
            ),
        },
        pos=pos,
    )
    # 白黒のグラデーションを 2 色の間で読み替える。
    # グラデーションの色をそのまま式にできないので、
    # 外側の色を敷いて中央の色を白黒マスクで乗せる。
    t.tool(
        "BgOuter",
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "TopLeftRed": I(expr=f"{ctrl}.OuterRed"),
            "TopLeftGreen": I(expr=f"{ctrl}.OuterGreen"),
            "TopLeftBlue": I(expr=f"{ctrl}.OuterBlue"),
            "TopLeftAlpha": I(1),
        },
        pos=(pos[0], pos[1] + 80),
    )
    t.tool(
        "BgInner",
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "TopLeftRed": I(expr=f"{ctrl}.InnerRed"),
            "TopLeftGreen": I(expr=f"{ctrl}.InnerGreen"),
            "TopLeftBlue": I(expr=f"{ctrl}.InnerBlue"),
            "TopLeftAlpha": I(1),
        },
        pos=(pos[0], pos[1] + 160),
    )
    t.tool(
        "BgMix",
        "Merge",
        {
            "Background": I(op="BgOuter"),
            "Foreground": I(op="BgInner"),
            "EffectMask": I(op="BgBase"),
            # 白黒のグラデーションを輝度で読む
            "MaskChannel": I(5),
        },
        pos=(pos[0] + 120, pos[1] + 80),
    )
    return "BgMix"
