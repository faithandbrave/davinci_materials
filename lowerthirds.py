"""名前テロップ（Fusion Titles）。

社交ダンスの記録映像では、踊る人の名前を出す場面がいちばん多い。
過去プロジェクトでも mWedding Lower3rd を 4 種類使っていた。

設計の方針
----------
* 画面の下 1/4 に収め、セーフエリアの内側に置く。本編の邪魔をしない
* 拡大も回転も付けない。出るのは不透明度と、ごく短い上方向の移動だけ
* 罫線は片側を固定して幅を取る。両端から伸ばすと視線が散る
* カップルを 1 枚で出せる型を用意する。社交ダンスでは 2 人 1 組が基本で、
  1 人ずつ出すと切り替えが忙しい
"""

from __future__ import annotations

from engine import I, Ordered, uc_check, uc_slider, uc_slider_clamped
from parts import (
    ASPECT,
    text_shadow,
    font,
    SOFT_GOLD,
    WARM_WHITE,
    add_canvas,
    add_output,
    fy,
    generator_image_tab,
    render_shapes,
    shape_polyline,
    stack,
)

#: 既定のサンプル文字列。社交ダンスの発表を想定した並び。
SAMPLE_NAME = "Akira & Seiko"
SAMPLE_SUB = "Waltz"


def lt_controls(*, side=0, pos_y=0.175, width=0.30, plate=0.0,
                color=SOFT_GOLD):
    r, g, b = color
    controls = Ordered(
        {
            "Side": uc_slider_clamped("Side (0=Left 1=Right)", side, 0, 1),
            "PosY": uc_slider("Position Y", pos_y, 0.05, 0.5),
            "RuleWidth": uc_slider("Accent Width", width, 0.05, 0.8),
            "PlateOpacity": uc_slider_clamped("Plate Opacity", plate, 0, 1),
            "AccentRed": uc_slider_clamped("Accent Color", r, 0, 1),
            "AccentGreen": uc_slider_clamped("", g, 0, 1),
            "AccentBlue": uc_slider_clamped("", b, 0, 1),
            "ShowAccent": uc_check("Show Accent", 1),
            "DividerX": uc_slider("Divider Position", 0.22, 0.0, 0.7),
        }
    )
    inputs = {
        "Side": I(side),
        "PosY": I(pos_y),
        "RuleWidth": I(width),
        "PlateOpacity": I(plate),
        "AccentRed": I(r),
        "AccentGreen": I(g),
        "AccentBlue": I(b),
        "ShowAccent": I(1),
        "DividerX": I(0.22),
    }
    return controls, inputs


def _accent(ctrl):
    return {
        "Red": I(expr=f"{ctrl}.AccentRed"),
        "Green": I(expr=f"{ctrl}.AccentGreen"),
        "Blue": I(expr=f"{ctrl}.AccentBlue"),
        "Alpha": I(1),
    }


def side_x(ctrl, left: float, right: float) -> str:
    """Side（0=左 1=右）で左右を行き来する X の式。

    `left + (right-left)*Side` を素直に文字列にすると、left が負のとき
    `0.415--0.415` のような二重符号ができる。Fusion の式はこれを
    受け付けず、入力ごと無効になってシェイプが描かれなくなる。
    差分は Python 側で計算しておく。
    """
    # 先頭に + を付けてはいけない。`(+0.085+...)` のような単項プラスも
    # Fusion の式は受け付けず、やはり入力ごと無効になる。
    return f"({left:.5f}{right - left:+.5f}*{ctrl}.Side)"


def add_lt_text(t, *, ctrl="Ctrl", name=SAMPLE_NAME, sub=SAMPLE_SUB,
                name_size=0.052, sub_size=0.028, pos=(-1200, 0)):
    """氏名（大）と副行（小）。副行はワンテンポ遅れて出る。"""
    r, g, b = WARM_WHITE
    x = side_x(ctrl, 0.085, 0.915)
    # 文字は罫線のすぐ上。PosY は罫線の高さなので、そこから積み上げる
    y_name = f"({ctrl}.PosY+0.052)"
    y_sub = f"({ctrl}.PosY-0.034)"

    def text(nm, body, size, font, style, ypos, stage, place):
        t.tool(
            nm,
            "TextPlus",
            {
                **generator_image_tab(),
                "StyledText": I(body),
                "Font": I(font),
                "Style": I(style),
                "Size": I(size),
                # Side で左右を入れ替えるので、揃えも合わせる。
                # -1 が左、0 が中央、1 が右。入力名は
                # HorizontalLeftCenterRight（HorizontalJustification ではない）。
                "HorizontalLeftCenterRight": I(expr=f"{ctrl}.Side*2-1"),
                "Red1": I(r), "Green1": I(g), "Blue1": I(b),
                "Alpha1": I(expr=f"{ctrl}.A{stage}*{ctrl}.B{stage}"),
                **text_shadow(),
                "Center": I(expr=f"Point({x}, {ypos})"),
            },
            pos=place,
        )
        return nm

    nm = text("NameText", name, name_size, *font("serif"),
              y_name, 0, pos)
    sb = text("SubText", sub, sub_size, *font("serif"),
              y_sub, 1, (pos[0], pos[1] + 120))

    # 出るときだけ、ごく短く上へ。止まったあとは完全に静止させる
    for src, stage, dy in ((nm, 0, 0.010), (sb, 1, 0.008)):
        t.tool(
            f"{src}Xf",
            "Transform",
            {
                "Input": I(op=src),
                "Center": I(expr=f"Point(0.5, 0.5-{dy}*(1-{ctrl}.A{stage}))"),
            },
            pos=(pos[0] + 130, pos[1] + (0 if stage == 0 else 120)),
        )
    return f"{nm}Xf", f"{sb}Xf"


def add_lt_rule(t, *, ctrl="Ctrl", stage=2, thick=0.0016, pos=(-1200, 300)):
    """氏名の下に引く細い罫線。片側を固定して幅を取る。"""
    g = f"{ctrl}.A{stage}*{ctrl}.B{stage}"
    # 左寄せなら左端を、右寄せなら右端を固定したい。
    # sRectangle は中央指定なので、伸びるぶんの半分だけ中心をずらす。
    half = f"({ctrl}.RuleWidth/2)"
    x0 = side_x(ctrl, -0.415, 0.415)
    t.tool(
        "Rule",
        "sRectangle",
        {
            "Width": I(expr=f"{ctrl}.RuleWidth*{g}"),
            "Height": I(thick),
            "Translate.X": I(
                expr=f"{x0}+({half}*{g})*(1-2*{ctrl}.Side)"
            ),
            "Translate.Y": I(expr=f"({ctrl}.PosY-0.5)/{ctrl}.FrameAspect"),
            "Solid": I(1),
            "AllowCombining": I(0),
            **_accent(ctrl),
        },
        pos=pos,
    )
    return render_shapes(t, ["Rule"], name="RuleRender", merge="RuleShapes",
                         pos=(pos[0] + 130, pos[1]))


def add_lt_plate(t, *, ctrl="Ctrl", stage=2, pos=(-1200, 460)):
    """明るい会場で読めるように敷く、半透明の細い帯。

    既定は不透明度 0 で見えない。要るときだけ上げる。
    """
    g = f"{ctrl}.A{stage}*{ctrl}.B{stage}"
    t.tool(
        "Plate",
        "sRectangle",
        {
            "Width": I(expr=f"({ctrl}.RuleWidth+0.10)*{g}"),
            "Height": I(0.115),
            "Translate.X": I(
                expr=side_x(ctrl, -0.385, 0.385)
                + f"+(({ctrl}.RuleWidth+0.10)/2*{g})*(1-2*{ctrl}.Side)"
            ),
            "Translate.Y": I(expr=f"({ctrl}.PosY+0.012-0.5)/{ctrl}.FrameAspect"),
            "Solid": I(1),
            "AllowCombining": I(0),
            "Red": I(0.03), "Green": I(0.03), "Blue": I(0.04),
            "Alpha": I(expr=f"{ctrl}.PlateOpacity"),
        },
        pos=pos,
    )
    return render_shapes(t, ["Plate"], name="PlateRender",
                         merge="PlateShapes", pos=(pos[0] + 130, pos[1]))


def add_couple_divider(t, *, ctrl="Ctrl", stage=2, pos=(-1200, 620)):
    """カップル 2 名のあいだに置く、小さな菱形の区切り。"""
    g = f"{ctrl}.A{stage}*{ctrl}.B{stage}"
    # シェイプ座標はフレーム幅が基準。フレーム正規化の Y 差分を
    # シェイプ Y に直すときは ASPECT で割る（parts.fy と同じ規約）。
    # 掛けると縦に 3 倍近く伸びて、針のような形になる。
    r = 0.022
    t.tool(
        "Div",
        "sPolygon",
        {
            "Polyline": I(
                op=shape_polyline(
                    t, "Div",
                    [{"X": 0.0, "Y": r / ASPECT, "Linear": True},
                     {"X": r * 0.6, "Y": 0.0, "Linear": True},
                     {"X": 0.0, "Y": -r / ASPECT, "Linear": True},
                     {"X": -r * 0.6, "Y": 0.0, "Linear": True}],
                    closed=True,
                ),
                src="Value",
            ),
            "Solid": I(0),
            "BorderWidth": I(0.0020),
            "Size": I(expr=g),
            # sPolygon の Center はシェイプ座標（画面中央が原点）。
            # 0〜1 のフレーム座標を渡すと画面の外に飛ぶ。
            # 2 つの名前の切れ目に置く。切れ目の位置は名前の長さで
            # 変わるので、決め打ちにせず Inspector から動かせるようにする。
            # X を 0 にすると画面のど真ん中に残ってしまう。
            "Center": I(
                expr=f"Point({side_x(ctrl, -0.5, 0.5)}"
                     f"+{ctrl}.DividerX*(1-2*{ctrl}.Side),"
                     f" ({ctrl}.PosY+0.047-0.5)/{ctrl}.FrameAspect)"
            ),
            **_accent(ctrl),
        },
        pos=pos,
        DrawMode="ModifyOnly",
    )
    return render_shapes(t, ["Div"], name="DivRender", merge="DivShapes",
                         pos=(pos[0] + 130, pos[1]))


def expose_lt(t, ctrl="Ctrl", *, plate=False, couple=False, width=0.30,
              plate_opacity=0.45, in_pct=22, out_pct=18):
    t.expose(ctrl, "HdrText", "Name")
    t.expose("NameText", "StyledText", "Name")
    t.expose("NameText", "Font", "Name Font", group=11)
    t.expose("NameText", "Style", group=11)
    t.expose("NameText", "Size", "Name Size")
    t.expose("SubText", "StyledText", "Subtitle")
    t.expose("SubText", "Size", "Subtitle Size")
    t.expose("NameText", "Red1", "Text Color", group=13)
    t.expose("NameText", "Green1", group=13)
    t.expose("NameText", "Blue1", group=13)
    t.expose(ctrl, "HdrOrn", "Layout")
    t.expose(ctrl, "Side", "Side (0=Left 1=Right)", default=0)
    t.expose(ctrl, "PosY", "Position Y", default=0.175)
    t.expose(ctrl, "RuleWidth", "Accent Width", default=width)
    if couple:
        t.expose(ctrl, "DividerX", "Divider Position", default=0.22)
    if plate:
        t.expose(ctrl, "PlateOpacity", "Plate Opacity", default=plate_opacity)
    t.expose(ctrl, "ShowAccent", "Show Accent", default=1)
    t.expose(ctrl, "AccentRed", "Accent Color", group=51, default=SOFT_GOLD[0])
    t.expose(ctrl, "AccentGreen", group=51, default=SOFT_GOLD[1])
    t.expose(ctrl, "AccentBlue", group=51, default=SOFT_GOLD[2])
    t.expose(ctrl, "HdrAnim", "Animation")
    t.expose(ctrl, "InEnable", "In Animation", default=1)
    t.expose(ctrl, "InPct", "In Duration (%)", default=in_pct)
    t.expose(ctrl, "OutEnable", "Out Animation", default=1)
    t.expose(ctrl, "OutPct", "Out Duration (%)", default=out_pct)


def finish_lt(t, layers, *, plate=False, couple=False, **kw):
    add_canvas(t)
    add_output(t, stack(t, layers))
    expose_lt(t, plate=plate, couple=couple, **kw)
