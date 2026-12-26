"""テンプレートを組み立てるためのパーツ（テキスト2行、葉のベクター装飾など）。

座標系のメモ
------------
* Text+ / Transform / マスクの Center は「フレーム正規化」座標。(0.5, 0.5) が中央、
  Y は上が正。
* Shape ツール (sPolygon, sTransform など) は「フレーム幅基準」の正方座標。原点が中央。
  フレーム正規化の Y 差分 dy を Shape の Y 差分に直すには dy / ASPECT を使う。
"""

from __future__ import annotations

import math

from engine import I, Node, Ordered, poly, uc_check, uc_slider, uc_slider_clamped

#: テンプレートを設計したときの画面アスペクト（16:9）。
ASPECT = 16 / 9

#: 既定の文字色。温かみのあるオフホワイト（シャンパン寄り）。
WARM_WHITE = (0.961, 0.937, 0.890)
#: 既定の装飾色。やや沈ませた金。
SOFT_GOLD = (0.847, 0.733, 0.502)


def fy(dy: float) -> float:
    """フレーム正規化の Y 差分を Shape 座標の Y 差分に変換する。"""
    return dy / ASPECT


# ------------------------------------------------------------- 葉のかたち


def _rot(x, y, a):
    c, s = math.cos(a), math.sin(a)
    return x * c - y * s, x * s + y * c


def leaf_points(length: float, width: float, angle_deg: float = 0.0,
                bow: float = 0.35):
    """先の尖った葉（レンズ形）の閉じたポリラインを作る。

    原点が葉の付け根、+X 方向が葉先。angle_deg だけ原点まわりに回す。
    """
    a = math.radians(angle_deg)
    hw = width / 2.0
    bx = bow * length

    def pt(x, y, lx, ly, rx, ry):
        px, py = _rot(x, y, a)
        lxr, lyr = _rot(lx, ly, a)
        rxr, ryr = _rot(rx, ry, a)
        return {"X": px, "Y": py, "LX": lxr, "LY": lyr, "RX": rxr, "RY": ryr}

    return [
        pt(0.0, 0.0, bx, -hw, bx, hw),
        pt(length, 0.0, -bx, hw, -bx, -hw),
    ]


def stem_points(length: float, rise: float):
    """付け根 (0,0) から +X 方向へ、ゆるく上に反る茎の開いたパス。"""
    return [
        {"X": 0.0, "Y": 0.0, "RX": length * 0.38, "RY": rise * 0.10},
        {"X": length, "Y": rise, "LX": -length * 0.34, "LY": -rise * 0.45},
    ]


# --------------------------------------------------------- テキスト 2 行


def add_two_line_text(
    t,
    *,
    ctrl="Ctrl",
    script_text="Shall We Dance?",
    main_text="The Dance Party",
    script_font="Snell Roundhand",
    script_style="Regular",
    main_font="Playfair Display",
    main_style="Regular",
    script_size=0.050,
    main_size=0.085,
    main_track=1.16,
    script_y=0.615,
    main_y=0.468,
    center_x=0.5,
    h_anchor=0,
    stage_main=0,
    stage_script=1,
    prefix="",
    color=WARM_WHITE,
    drift=0.014,
    pop=0.035,
):
    """上に筆記体の小さい行、下にメインタイトルの 2 行を組む。

    戻り値は (メインの出口ツール名, 筆記体の出口ツール名)。
    """
    p = prefix
    main = f"{p}MainText"
    script = f"{p}ScriptText"
    wipe = f"{p}ScriptWipe"
    main_xf = f"{p}MainXf"
    script_xf = f"{p}ScriptXf"

    a_m, b_m = f"{ctrl}.A{stage_main}", f"{ctrl}.B{stage_main}"
    a_s, b_s = f"{ctrl}.A{stage_script}", f"{ctrl}.B{stage_script}"

    r, g, b = color

    t.tool(
        main,
        "TextPlus",
        {
            "GlobalOut": I(20000),
            "Width": I(1920),
            "Height": I(1080),
            "UseFrameFormatSettings": I(1),
            "StyledText": I(main_text),
            "Font": I(main_font),
            "Style": I(main_style),
            "Size": I(main_size),
            "CharacterSpacingClone": I(main_track),
            "Center": I([center_x, main_y]),
            "HorizontalLeftCenterRight": I(h_anchor),
            "VerticalTopCenterBottom": I(0),
            "Red1": I(r),
            "Green1": I(g),
            "Blue1": I(b),
            "Alpha1": I(1),
        },
        pos=(-220, 0),
    )

    t.tool(
        main_xf,
        "Transform",
        {
            "Input": I(op=main),
            "Size": I(expr=f"1+{pop}*(1-{a_m})+{pop * 0.6:.4f}*(1-{b_m})"),
            "Center": I(
                expr=f"Point(0.5, 0.5+{drift}*(1-{a_m})-{drift * 0.6:.4f}*(1-{b_m}))"
            ),
        },
        pos=(-110, 0),
    )

    # 筆記体の行は、左から右へのやわらかいワイプで現れる。
    t.tool(
        wipe,
        "RectangleMask",
        {
            "Height": I(0.4),
            "SoftEdge": I(0.035),
            "Width": I(expr=f"1.1*{a_s}"),
            "Center": I(
                expr=f"Point({center_x - 0.55:.4f}+0.55*{a_s}, {script_y})"
            ),
        },
        pos=(-330, 60),
    )

    t.tool(
        script,
        "TextPlus",
        {
            "GlobalOut": I(20000),
            "Width": I(1920),
            "Height": I(1080),
            "UseFrameFormatSettings": I(1),
            "EffectMask": I(op=wipe, src="Mask"),
            "StyledText": I(script_text),
            "Font": I(script_font),
            "Style": I(script_style),
            "Size": I(script_size),
            "CharacterSpacingClone": I(1.0),
            "Center": I([center_x, script_y]),
            "HorizontalLeftCenterRight": I(h_anchor),
            "VerticalTopCenterBottom": I(0),
            "Red1": I(expr=f"{main}.Red1"),
            "Green1": I(expr=f"{main}.Green1"),
            "Blue1": I(expr=f"{main}.Blue1"),
            "Alpha1": I(1),
        },
        pos=(-220, 60),
    )

    t.tool(
        script_xf,
        "Transform",
        {
            "Input": I(op=script),
            "Center": I(
                expr=f"Point(0.5, 0.5+{drift * 0.5:.4f}*(1-{a_s})"
                f"-{drift * 0.4:.4f}*(1-{b_s}))"
            ),
        },
        pos=(-110, 60),
    )

    return main_xf, script_xf


def expose_text_controls(t, ctrl, prefix="", *, label="Text"):
    """2 行テキストの各種パラメータを Inspector に出す。"""
    p = prefix
    main, script = f"{p}MainText", f"{p}ScriptText"
    t.expose(ctrl, "HdrText", label)
    t.expose(main, "StyledText", "Main Title")
    t.expose(main, "Font", "Main Font", group=11)
    t.expose(main, "Style", group=11)
    t.expose(main, "Size", "Main Size")
    t.expose(main, "CharacterSpacingClone", "Main Tracking")
    t.expose(main, "Center", "Main Position")
    t.expose(script, "StyledText", "Script Line")
    t.expose(script, "Font", "Script Font", group=12)
    t.expose(script, "Style", group=12)
    t.expose(script, "Size", "Script Size")
    t.expose(script, "Center", "Script Position")
    t.expose(main, "Red1", "Text Color", group=13)
    t.expose(main, "Green1", group=13)
    t.expose(main, "Blue1", group=13)
    t.expose(main, "Alpha1", group=13)


# --------------------------------------------------------- 葉の小枝（laurel）


def add_sprig(
    t,
    name,
    *,
    ctrl="Ctrl",
    stage=2,
    length=0.195,
    rise=0.042,
    leaf_len=0.042,
    leaf_wid=0.015,
    leaf_angle=34.0,
    copies=5,
    taper=0.87,
    stem_width=0.0017,
    color=SOFT_GOLD,
    pos=(-330, 150),
):
    """葉が左右対になって並ぶ小枝を 1 つ作り、ShapeTree の出口名を返す。"""
    r, g, b = color
    stem = f"{name}Stem"
    up = f"{name}LeafUp"
    dn = f"{name}LeafDn"
    dup_up = f"{name}DupUp"
    dup_dn = f"{name}DupDn"
    merged = f"{name}Shapes"

    path = stem_points(length, rise)
    write = f"{ctrl}.A{stage}*{ctrl}.B{stage}"

    style = {
        "Red": I(expr=f"{ctrl}.OrnRed"),
        "Green": I(expr=f"{ctrl}.OrnGreen"),
        "Blue": I(expr=f"{ctrl}.OrnBlue"),
        "Alpha": I(1),
    }

    t.tool(
        stem,
        "sPolygon",
        {
            "Polyline": I(poly(path)),
            "Solid": I(0),
            "BorderWidth": I(stem_width),
            "CapStyle": I(1),
            "WriteLength": I(expr=write),
            **style,
        },
        pos=pos,
    )

    for leaf_name, dup_name, ang, dy in (
        (up, dup_up, leaf_angle, 1),
        (dn, dup_dn, -leaf_angle, -1),
    ):
        t.tool(
            leaf_name,
            "sPolygon",
            {
                "Polyline": I(poly(leaf_points(leaf_len, leaf_wid, ang), closed=True)),
                "Solid": I(1),
                **style,
            },
            pos=(pos[0], pos[1] + 40 * dy),
        )
        t.tool(
            dup_name,
            "sDuplicate",
            {
                "Input": I(op=leaf_name),
                "Copies": I(copies),
                "UsePath": I(1),
                "PathAlignRotation": I(1),
                "Polyline": I(poly(path)),
                "XSize": I(taper),
                "YSize": I(taper),
            },
            pos=(pos[0] + 110, pos[1] + 40 * dy),
        )

    t.tool(
        merged,
        "sMerge",
        {
            "Input1": I(op=stem),
            "Input2": I(op=dup_up),
            "Input3": I(op=dup_dn),
        },
        pos=(pos[0] + 220, pos[1]),
    )
    return merged


def add_laurel_pair(t, *, ctrl="Ctrl", stage=2, y=0.468, pos=(-330, 150), **kw):
    """小枝を左右対称に 2 つ置いて 1 枚の画像にする。sRender の名前を返す。"""
    sprig = add_sprig(t, "Sprig", ctrl=ctrl, stage=stage, pos=pos, **kw)
    dy = fy(y - 0.5)

    t.tool(
        "SprigR",
        "sTransform",
        {
            "Input": I(op=sprig),
            "XOffset": I(expr=f"{ctrl}.OrnSpread"),
            "YOffset": I(dy),
            "XSize": I(expr=f"{ctrl}.OrnScale"),
            "YSize": I(expr=f"{ctrl}.OrnScale"),
        },
        pos=(pos[0] + 330, pos[1] - 40),
    )
    t.tool(
        "SprigL",
        "sTransform",
        {
            "Input": I(op=sprig),
            "XOffset": I(expr=f"-{ctrl}.OrnSpread"),
            "YOffset": I(dy),
            "ZRotation": I(180),
            "XSize": I(expr=f"{ctrl}.OrnScale"),
            "YSize": I(expr=f"{ctrl}.OrnScale"),
        },
        pos=(pos[0] + 330, pos[1] + 40),
    )
    t.tool(
        "OrnShapes",
        "sMerge",
        {"Input1": I(op="SprigL"), "Input2": I(op="SprigR")},
        pos=(pos[0] + 440, pos[1]),
    )
    t.tool(
        "OrnRender",
        "sRender",
        {"Input": I(op="OrnShapes"), "GlobalOut": I(20000)},
        pos=(pos[0] + 550, pos[1]),
    )
    return "OrnRender"


def ornament_controls(color=SOFT_GOLD):
    """装飾まわりの UserControl と初期値。"""
    r, g, b = color
    controls = Ordered(
        {
            "OrnOpacity": uc_slider_clamped("Ornament Opacity", 1, 0, 1),
            "OrnSpread": uc_slider("Ornament Spread", 0.33, 0, 1),
            "OrnScale": uc_slider("Ornament Scale", 1, 0, 3),
            "OrnRed": uc_slider_clamped("Ornament Color", r, 0, 1),
            "OrnGreen": uc_slider_clamped("", g, 0, 1),
            "OrnBlue": uc_slider_clamped("", b, 0, 1),
        }
    )
    inputs = {
        "OrnOpacity": I(1),
        "OrnSpread": I(0.33),
        "OrnScale": I(1),
        "OrnRed": I(r),
        "OrnGreen": I(g),
        "OrnBlue": I(b),
    }
    return controls, inputs


# ------------------------------------------------------------ 合成と出口


def add_canvas(t, name="Canvas", pos=(-440, -40)):
    t.tool(
        name,
        "Background",
        {
            "GlobalOut": I(20000),
            "Width": I(1920),
            "Height": I(1080),
            "UseFrameFormatSettings": I(1),
            "TopLeftAlpha": I(0),
        },
        pos=pos,
    )
    return name


def stack(t, layers, *, start="Canvas", prefix="Mrg", pos=(60, 0)):
    """[(ツール名, 不透明度の式), ...] を順に Merge で重ねる。"""
    below = start
    for i, (fg, blend) in enumerate(layers, start=1):
        name = f"{prefix}{i}"
        inputs = {"Background": I(op=below), "Foreground": I(op=fg)}
        if blend is not None:
            inputs["Blend"] = I(expr=blend)
        t.tool(name, "Merge", inputs, pos=(pos[0], pos[1] + 40 * i))
        below = name
    return below


def add_output(t, src, *, ctrl="Ctrl", pos=(220, 0), name="OutXf"):
    """全体の位置とスケールを持つ最終 Transform。"""
    t.tool(
        name,
        "Transform",
        {"Input": I(op=src), "Center": I([0.5, 0.5]), "Size": I(1)},
        pos=pos,
    )
    t.output_op = name
    return name
