"""エンドロールと章扉（Fusion Titles）。

使用実績の表には出てこないが、パーティの記録映像では毎回要るもの。
Text+ の手組みでやるといちばんつらいところなので、自作の価値が高い。

* 80 Credit Roll  — 下から上へ等速で上がる。上下はフェードで抜く
* 81 Credit Board — スクロールせず 1 画面に収める。短い記録映像向け
* 90 Chapter      — 「第 2 部」のような章扉
* 91 Dance Badge  — 画面隅に小さく種目名を出すバッジ
"""

from __future__ import annotations

from engine import (
    DUR,
    I,
    Ordered,
    fuid,
    uc_check,
    uc_slider,
    uc_slider_clamped,
)
from fusionfmt import Raw
from parts import (
    ASPECT,
    font,
    text_shadow,
    SOFT_GOLD,
    WARM_WHITE,
    add_canvas,
    add_output,
    generator_image_tab,
    render_shapes,
    stack,
)

SAMPLE_CREDITS = (
    "Produced by\nAkira Takahashi\n\n"
    "Dancers\nAkira & Seiko\nKenji & Mika\nTaro & Hanako\n\n"
    "Music\nThe Dance Party Orchestra\n\n"
    "Venue\nGrand Hall Tokyo"
)


def credit_controls(*, size=0.030, speed=1.0, fade=0.14, color=SOFT_GOLD):
    r, g, b = color
    controls = Ordered(
        {
            "RollSpeed": uc_slider("Speed", speed, 0.2, 3.0),
            "LineHeight": uc_slider("Line Height", 1.35, 0.8, 2.5),
            "FadeHeight": uc_slider_clamped("Fade Height", fade, 0, 0.4),
            "AccentRed": uc_slider_clamped("Accent Color", r, 0, 1),
            "AccentGreen": uc_slider_clamped("", g, 0, 1),
            "AccentBlue": uc_slider_clamped("", b, 0, 1),
        }
    )
    inputs = {
        "RollSpeed": I(speed),
        "LineHeight": I(1.35),
        "FadeHeight": I(fade),
        "AccentRed": I(r),
        "AccentGreen": I(g),
        "AccentBlue": I(b),
    }
    return controls, inputs


def add_credit_roll(t, *, ctrl="Ctrl", body=SAMPLE_CREDITS, size=0.030,
                    pos=(-1200, 0)):
    """下から上へ等速で上がる文字。

    速さはクリップの尺に追従させる。フレーム数で決め打ちにすると、
    尺を変えるたびに最後まで流れなかったり早く終わったりする。
    画面外から湧いて画面外へ抜けるよう、始点と終点に余裕を取る。
    """
    r, g, b = WARM_WHITE
    t.tool(
        "CreditText",
        "TextPlus",
        {
            **generator_image_tab(),
            "StyledText": I(body),
            "Font": I(font("serif")[0]),
            "Style": I("Regular"),
            "Size": I(size),
            "LineSpacing": I(expr=f"{ctrl}.LineHeight"),
            "VerticalJustificationNew": I(3),
            "Red1": I(r), "Green1": I(g), "Blue1": I(b),
            **text_shadow(),
            "Center": I(expr="Point(0.5, 0.5)"),
        },
        pos=pos,
    )
    # 進行は尺で正規化する。-0.75 から 1.75 まで動かせば、
    # どんな長さの文章でも画面の外から外へ抜ける。
    prog = f"(time-comp.RenderStart)/max(1,{DUR}-1)"
    t.tool(
        "CreditXf",
        "Transform",
        {
            "Input": I(op="CreditText"),
            "Center": I(
                expr=f"Point(0.5, -0.75+2.5*{prog}*{ctrl}.RollSpeed)"
            ),
        },
        pos=(pos[0] + 130, pos[1]),
    )
    return "CreditXf"


def add_roll_fade(t, src, *, ctrl="Ctrl", pos=(-900, 160)):
    """上下の端をフェードで抜く。

    端を切りっぱなしにすると、文字が画面の縁で突然現れて消える。
    上下に薄いグラデーションのマスクを掛けると、湧いて抜けるように見える。
    """
    t.tool(
        "RollFadeTop",
        "Background",
        {
            **generator_image_tab(),
            "Type": I(fuid("Gradient")),
            "GradientType": I(fuid("Linear")),
            "Start": I(expr=f"Point(0.5, 1.0)"),
            "End": I(expr=f"Point(0.5, 1.0-{ctrl}.FadeHeight)"),
            "Gradient": I(
                Raw(
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { 1, 1, 1, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[1] = { 1, 1, 1, 1 }\n"
                    "\t\t\t\t\t\t\t\t}\n"
                    "\t\t\t\t\t\t\t}"
                )
            ),
        },
        pos=pos,
    )
    t.tool(
        "RollFadeBottom",
        "Background",
        {
            **generator_image_tab(),
            "Type": I(fuid("Gradient")),
            "GradientType": I(fuid("Linear")),
            "Start": I(expr=f"Point(0.5, 0.0)"),
            "End": I(expr=f"Point(0.5, {ctrl}.FadeHeight)"),
            "Gradient": I(
                Raw(
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { 1, 1, 1, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[1] = { 1, 1, 1, 1 }\n"
                    "\t\t\t\t\t\t\t\t}\n"
                    "\t\t\t\t\t\t\t}"
                )
            ),
        },
        pos=(pos[0], pos[1] + 70),
    )
    # 2 枚のグラデーションの重なりだけを残す。
    # アルファの合成を決めるのは Operator であって ApplyMode ではない。
    # ApplyMode = Multiply は色だけに効き、アルファは既定の Over のまま
    # 和集合になるので、上下のフェードが消えて全面が不透明になる。
    t.tool(
        "RollMask",
        "Merge",
        {
            "Background": I(op="RollFadeTop"),
            "Foreground": I(op="RollFadeBottom"),
            "Operator": I(fuid("In")),
        },
        pos=(pos[0] + 130, pos[1] + 35),
    )
    # 文字をマスクで抜く。In は「前景を背景のアルファの内側に出す」なので
    # 出てくる色は前景＝マスクの白になり、文字が消える。
    # 背景を前景のアルファで抜くのは Mask のほう。
    t.tool(
        "RollCut",
        "Merge",
        {
            "Background": I(op=src),
            "Foreground": I(op="RollMask"),
            "Operator": I(fuid("Mask")),
        },
        pos=(pos[0] + 240, pos[1]),
    )
    return "RollCut"


# ------------------------------------------------------- 90番台


def chapter_controls(*, rule_width=0.19, color=SOFT_GOLD):
    r, g, b = color
    controls = Ordered(
        {
            "RuleWidth": uc_slider("Rule Width", rule_width, 0.0, 0.6),
            "Corner": uc_slider_clamped("Corner (0=TL 1=TR 2=BL 3=BR)",
                                        3, 0, 3),
            "BadgeSize": uc_slider("Badge Size", 1.0, 0.4, 2.5),
            "AccentRed": uc_slider_clamped("Accent Color", r, 0, 1),
            "AccentGreen": uc_slider_clamped("", g, 0, 1),
            "AccentBlue": uc_slider_clamped("", b, 0, 1),
            "ShowRule": uc_check("Show Rule", 1),
        }
    )
    inputs = {
        "RuleWidth": I(rule_width),
        "Corner": I(3),
        "BadgeSize": I(1.0),
        "AccentRed": I(r),
        "AccentGreen": I(g),
        "AccentBlue": I(b),
        "ShowRule": I(1),
    }
    return controls, inputs


def add_chapter_text(t, *, ctrl="Ctrl", main="第 2 部", sub="PART TWO",
                     pos=(-1200, 0)):
    """章扉。日本語の大きい行と、小さな英字。"""
    r, g, b = WARM_WHITE
    for nm, body, size, ypos, stage, fnt, track in (
        ("ChapMain", main, 0.068, 0.530, 0, font("jp"), 1.4),
        ("ChapSub", sub, 0.020, 0.432, 1, font("serif"), 1.6),
    ):
        t.tool(
            nm,
            "TextPlus",
            {
                **generator_image_tab(),
                "StyledText": I(body),
                "Font": I(fnt[0]),
                "Style": I(fnt[1]),
                "Size": I(size),
                "CharacterSpacingClone": I(track),
                "Red1": I(r), "Green1": I(g), "Blue1": I(b),
                "Alpha1": I(expr=f"{ctrl}.A{stage}*{ctrl}.B{stage}"),
                **text_shadow(),
                "Center": I(expr=f"Point(0.5, {ypos})"),
            },
            pos=(pos[0], pos[1] + 120 * stage),
        )
    t.tool(
        "ChapStack",
        "Merge",
        {"Background": I(op="ChapMain"), "Foreground": I(op="ChapSub")},
        pos=(pos[0] + 130, pos[1]),
    )
    return "ChapStack"


def add_badge(t, *, ctrl="Ctrl", label="WALTZ", pos=(-1200, 0)):
    """画面隅に小さく出す種目のバッジ。

    デモの切り替わりで 3 秒ほど出して消す使い方を想定している。
    隅に置くので、本編の邪魔にならない。
    """
    r, g, b = WARM_WHITE
    # Corner: 0=左上 1=右上 2=左下 3=右下
    cx = (f"iif({ctrl}.Corner<0.5,0.11,"
          f"iif({ctrl}.Corner<1.5,0.89,"
          f"iif({ctrl}.Corner<2.5,0.11,0.89)))")
    cy = (f"iif({ctrl}.Corner<1.5,0.885,0.115)")
    t.tool(
        "BadgeText",
        "TextPlus",
        {
            **generator_image_tab(),
            "StyledText": I(label),
            "Font": I(font("serif")[0]),
            "Style": I("Regular"),
            "Size": I(expr=f"0.022*{ctrl}.BadgeSize"),
            # 隅に置くので、左寄せ・右寄せを Corner に合わせる。
            # 中央揃えのままだと QUICKSTEP のような長い名前が画面外へ出る。
            "HorizontalLeftCenterRight": I(
                expr=f"iif({ctrl}.Corner<0.5,-1,"
                     f"iif({ctrl}.Corner<1.5,1,"
                     f"iif({ctrl}.Corner<2.5,-1,1)))"
            ),
            "CharacterSpacingClone": I(1.45),
            "Red1": I(r), "Green1": I(g), "Blue1": I(b),
            "Alpha1": I(expr=f"{ctrl}.E0"),
            **text_shadow(),
            "Center": I(expr=f"Point({cx}, {cy})"),
        },
        pos=pos,
    )
    # 文字の下に短い線を 1 本。囲みにすると隅で重くなる
    g_ = f"{ctrl}.A1"
    t.tool(
        "BadgeRule",
        "sRectangle",
        {
            "Width": I(expr=f"{ctrl}.RuleWidth*{ctrl}.BadgeSize*{g_}"),
            "Height": I(0.0016),
            "Translate.X": I(expr=f"({cx})-0.5"),
            "Translate.Y": I(
                expr=f"(({cy})-0.021*{ctrl}.BadgeSize-0.5)/{ctrl}.FrameAspect"
            ),
            "Solid": I(1),
            "AllowCombining": I(0),
            "Red": I(expr=f"{ctrl}.AccentRed"),
            "Green": I(expr=f"{ctrl}.AccentGreen"),
            "Blue": I(expr=f"{ctrl}.AccentBlue"),
            "Alpha": I(1),
        },
        pos=(pos[0], pos[1] + 140),
    )
    rule = render_shapes(t, ["BadgeRule"], name="BadgeRuleRender",
                         merge="BadgeRuleShapes", pos=(pos[0] + 130, pos[1] + 140))
    return "BadgeText", rule
