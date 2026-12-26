"""テンプレートを組み立てるためのパーツ（テキスト2行、葉のベクター装飾など）。

座標系のメモ
------------
* Text+ / Transform / マスクの Center は「フレーム正規化」座標。(0.5, 0.5) が中央、
  Y は上が正。
* Shape ツール (sPolygon, sTransform など) は「フレーム幅基準」の正方座標。原点が中央。
  フレーム正規化の Y 差分 dy を Shape の Y 差分に直すには dy / ASPECT を使う。

Shape まわりの注意（Resolve 21.2.2 で実際にクラッシュを踏んだ結果）
-----------------------------------------------------------------
* `sPolygon` の `Polyline` に静的な値を直接入れると Fusion のレンダースレッドが
  SIGSEGV で落ちる。出荷テンプレートと同じく、キーフレームを 1 つだけ持つ
  `BezierSpline` を経由させること（`shape_polyline` が面倒を見る）。
* `sDuplicate` の `UsePath` は出荷テンプレートで一例も使われていない。
  葉の配置は Python 側でベジェ曲線を評価して焼き込む。
* `sRender` を .setting から作ると Auto Resolution が切れた状態 (320x240) で
  生成される。ドキュメントの既定値 (オン) とは違うので、ジェネレータには必ず
  `GENERATOR_IMAGE_TAB` を明示的に入れること。入れ忘れるとシェイプが
  1/12 の大きさで描かれる。
"""

from __future__ import annotations

import math
import random

from engine import I, Node, Ordered, fuid, uc_slider, uc_slider_clamped
from fusionfmt import Table

#: テンプレートを設計したときの画面アスペクト（16:9）。
ASPECT = 16 / 9

#: 既定の文字色。温かみのあるオフホワイト（シャンパン寄り）。
WARM_WHITE = (0.961, 0.937, 0.890)
#: 既定の装飾色。やや沈ませた金。
SOFT_GOLD = (0.847, 0.733, 0.502)


def generator_image_tab():
    """ジェネレータ系ツールの Image タブ。コンプのフレームフォーマットに合わせる。"""
    return {
        "UseFrameFormatSettings": I(1),
        "Width": I(1920),
        "Height": I(1080),
    }


def fy(dy: float) -> float:
    """フレーム正規化の Y 差分を Shape 座標の Y 差分に変換する。"""
    return dy / ASPECT


# --------------------------------------------------------- ポリライン生成


def polyline_value(points, closed=False):
    pts = []
    for p in points:
        d = {}
        for k in ("Linear", "LockY", "X", "Y", "LX", "LY", "RX", "RY"):
            if k in p:
                d[k] = p[k]
        pts.append(d)
    body = {"Points": pts}
    if closed:
        body["Closed"] = True
    return Node("Polyline", body)


def shape_polyline(t, owner: str, points, closed=False) -> str:
    """Polyline を保持する BezierSpline ツールを作り、その名前を返す。

    Shape ツールの Polyline は本来アニメーション入力なので、静的な値を
    直接入れずにこのスプライン経由でつなぐ。
    """
    name = f"{owner}Polyline"
    t.add(
        name,
        Node(
            "BezierSpline",
            {
                "SplineColor": {"Red": 173, "Green": 255, "Blue": 47},
                "CtrlWZoom": False,
                "KeyFrames": {
                    0: Table(
                        [0],
                        Flags={"Linear": True, "LockedY": True},
                        Value=polyline_value(points, closed),
                    )
                },
            },
        ),
    )
    return name


# ------------------------------------------------------------- 葉のかたち


def _rot(x, y, a):
    c, s = math.cos(a), math.sin(a)
    return x * c - y * s, x * s + y * c


def leaf_points(length, width, angle_deg=0.0, origin=(0.0, 0.0), bow=0.36):
    """先の尖った葉（レンズ形）の閉じたポリラインを作る。

    原点が葉の付け根、+X 方向が葉先。angle_deg だけ回し、origin へ移す。
    """
    a = math.radians(angle_deg)
    hw = width / 2.0
    bx = bow * length
    ox, oy = origin

    def pt(x, y, lx, ly, rx, ry):
        px, py = _rot(x, y, a)
        lxr, lyr = _rot(lx, ly, a)
        rxr, ryr = _rot(rx, ry, a)
        return {
            "X": px + ox,
            "Y": py + oy,
            "LX": lxr,
            "LY": lyr,
            "RX": rxr,
            "RY": ryr,
        }

    return [
        pt(0.0, 0.0, bx, -hw, bx, hw),
        pt(length, 0.0, -bx, hw, -bx, -hw),
    ]


# ------------------------------------------------------------- 茎の曲線


class Stem:
    """付け根 (0,0) から +X 方向へゆるく反る 3 次ベジェ曲線。"""

    def __init__(self, length: float, rise: float, bow: float = 0.42):
        self.p0 = (0.0, 0.0)
        self.p1 = (length * bow, rise * 0.06)
        self.p2 = (length * (1 - bow * 0.8), rise * 0.58)
        self.p3 = (length, rise)

    def points(self):
        """sPolygon に渡す 2 点のポリライン（ハンドルで曲線を表す）。"""
        return [
            {
                "X": self.p0[0],
                "Y": self.p0[1],
                "RX": self.p1[0] - self.p0[0],
                "RY": self.p1[1] - self.p0[1],
            },
            {
                "X": self.p3[0],
                "Y": self.p3[1],
                "LX": self.p2[0] - self.p3[0],
                "LY": self.p2[1] - self.p3[1],
            },
        ]

    def at(self, t: float):
        u = 1 - t
        bx = (
            u**3 * self.p0[0]
            + 3 * u * u * t * self.p1[0]
            + 3 * u * t * t * self.p2[0]
            + t**3 * self.p3[0]
        )
        by = (
            u**3 * self.p0[1]
            + 3 * u * u * t * self.p1[1]
            + 3 * u * t * t * self.p2[1]
            + t**3 * self.p3[1]
        )
        return bx, by

    def angle_at(self, t: float) -> float:
        u = 1 - t
        dx = (
            3 * u * u * (self.p1[0] - self.p0[0])
            + 6 * u * t * (self.p2[0] - self.p1[0])
            + 3 * t * t * (self.p3[0] - self.p2[0])
        )
        dy = (
            3 * u * u * (self.p1[1] - self.p0[1])
            + 6 * u * t * (self.p2[1] - self.p1[1])
            + 3 * t * t * (self.p3[1] - self.p2[1])
        )
        return math.degrees(math.atan2(dy, dx))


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
            "Center": I(expr=f"Point({center_x - 0.55:.4f}+0.55*{a_s}, {script_y})"),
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


def _shape_style(ctrl):
    return {
        "Red": I(expr=f"{ctrl}.OrnRed"),
        "Green": I(expr=f"{ctrl}.OrnGreen"),
        "Blue": I(expr=f"{ctrl}.OrnBlue"),
        "Alpha": I(1),
    }


def _staged_opacity(ctrl, stage, delay):
    """装飾の進行 (A*B) のうち delay を過ぎてから 0→1 になる式。"""
    g = f"{ctrl}.A{stage}*{ctrl}.B{stage}"
    if delay <= 0:
        s = f"min(1,max(0,{g}))"
    else:
        s = f"min(1,max(0,({g}-{delay:.4f})/{1 - delay:.4f}))"
    return f"(1-(1-{s})^2)"


def add_sprig(
    t,
    name,
    *,
    ctrl="Ctrl",
    stage=2,
    length=0.085,
    rise=0.018,
    leaf_len=0.019,
    leaf_wid=0.0058,
    leaf_angle=38.0,
    pairs=7,
    t_from=0.12,
    t_to=0.99,
    taper=0.58,
    stem_width=0.00085,
    pos=(-760, 150),
):
    """葉が左右対になって並ぶ小枝を作り、ShapeTree の出口名を返す。

    葉の位置・角度・大きさは Python 側でベジェ曲線から計算して焼き込む。
    各葉は茎の描画に合わせて順に現れる。
    """
    stem = Stem(length, rise)
    style = _shape_style(ctrl)

    stem_tool = f"{name}Stem"
    spline = shape_polyline(t, stem_tool, stem.points())
    t.tool(
        stem_tool,
        "sPolygon",
        {
            "Polyline": I(op=spline, src="Value"),
            "Solid": I(0),
            "BorderWidth": I(stem_width),
            "CapStyle": I(1),
            "WriteLength": I(expr=f"{ctrl}.A{stage}*{ctrl}.B{stage}"),
            **style,
        },
        pos=pos,
        DrawMode="ModifyOnly",
    )

    leaves = []
    for i in range(pairs):
        u = i / max(1, pairs - 1)
        tt = t_from + (t_to - t_from) * u
        px, py = stem.at(tt)
        base = stem.angle_at(tt)
        scale = 1.0 - taper * u
        # 茎が描かれていく進行に合わせて、根元の葉から順に現れる。
        delay = 0.10 + 0.72 * tt
        for side, sign in (("U", 1), ("D", -1)):
            leaf = f"{name}Leaf{i}{side}"
            pts = leaf_points(
                leaf_len * scale,
                leaf_wid * scale,
                base + sign * leaf_angle,
                origin=(px, py),
            )
            sp = shape_polyline(t, leaf, pts, closed=True)
            t.tool(
                leaf,
                "sPolygon",
                {
                    "Polyline": I(op=sp, src="Value"),
                    "Solid": I(1),
                    "Opacity": I(expr=_staged_opacity(ctrl, stage, delay)),
                    **style,
                },
                pos=(pos[0] + 60 * (i + 1), pos[1] + 45 * sign),
                DrawMode="ModifyOnly",
            )
            leaves.append(leaf)

    merged = f"{name}Shapes"
    inputs = {"Input1": I(op=stem_tool)}
    for n, leaf in enumerate(leaves, start=2):
        inputs[f"Input{n}"] = I(op=leaf)
    t.tool(merged, "sMerge", inputs, pos=(pos[0] + 60 * (pairs + 2), pos[1]))
    return merged


def place_shape(
    t,
    name,
    src,
    *,
    ctrl="Ctrl",
    x=0.0,
    y=0.5,
    x_expr=None,
    rot=0,
    scale_expr=None,
    pos=(0, 0),
):
    """シェイプツリーを frame 正規化の位置へ置く sTransform。

    x は中央からの左右方向の差分（frame 幅基準）、y は frame 正規化の縦位置。
    """
    scale = scale_expr if scale_expr is not None else f"{ctrl}.OrnScale"
    inputs = {
        "Input": I(op=src),
        "XOffset": I(expr=x_expr) if x_expr else I(x),
        "YOffset": I(fy(y - 0.5)),
        "XSize": I(expr=scale),
        "YSize": I(expr=scale),
    }
    if rot:
        inputs["ZRotation"] = I(rot)
    t.tool(name, "sTransform", inputs, pos=pos)
    return name


def render_shapes(t, srcs, *, name="OrnRender", merge="OrnShapes", pos=(-40, 150)):
    """複数のシェイプツリーをまとめて 1 枚の画像にする。"""
    if len(srcs) == 1:
        src = srcs[0]
    else:
        t.tool(
            merge,
            "sMerge",
            {f"Input{i}": I(op=s) for i, s in enumerate(srcs, start=1)},
            pos=pos,
        )
        src = merge
    t.tool(
        name,
        "sRender",
        {"Input": I(op=src), **generator_image_tab()},
        pos=(pos[0] + 110, pos[1]),
    )
    return name


def add_laurel_pair(t, *, ctrl="Ctrl", stage=2, y=0.468, pos=(-760, 150), **kw):
    """小枝を左右対称に 2 つ置いて 1 枚の画像にする。sRender の名前を返す。"""
    sprig = add_sprig(t, "Sprig", ctrl=ctrl, stage=stage, pos=pos, **kw)
    x = pos[0] + 660
    place_shape(t, "SprigR", sprig, ctrl=ctrl, x_expr=f"{ctrl}.OrnSpread", y=y,
                pos=(x, pos[1] - 45))
    place_shape(t, "SprigL", sprig, ctrl=ctrl, x_expr=f"-{ctrl}.OrnSpread", y=y,
                rot=180, pos=(x, pos[1] + 45))
    return render_shapes(t, ["SprigL", "SprigR"], pos=(x + 110, pos[1]))


def add_rule(
    t,
    name,
    *,
    ctrl="Ctrl",
    stage=2,
    delay=0.0,
    length=0.16,
    width=0.0009,
    pos=(-760, 260),
):
    """左端 (0,0) から +X へ伸びる細い罫線。描き出しアニメーション付き。"""
    pts = [{"X": 0.0, "Y": 0.0, "Linear": True}, {"X": length, "Y": 0.0, "Linear": True}]
    sp = shape_polyline(t, name, pts)
    g = f"{ctrl}.A{stage}*{ctrl}.B{stage}"
    write = g if delay <= 0 else f"min(1,max(0,({g}-{delay:.4f})/{1 - delay:.4f}))"
    t.tool(
        name,
        "sPolygon",
        {
            "Polyline": I(op=sp, src="Value"),
            "Solid": I(0),
            "BorderWidth": I(width),
            "CapStyle": I(0),
            "WriteLength": I(expr=write),
            **_shape_style(ctrl),
        },
        pos=pos,
        DrawMode="ModifyOnly",
    )
    return name


def arc_points(radius, deg_from, deg_to, segments=28):
    """原点中心の円弧を、直線セグメントの開いたポリラインで近似する。"""
    pts = []
    for i in range(segments + 1):
        a = math.radians(deg_from + (deg_to - deg_from) * i / segments)
        pts.append(
            {"X": radius * math.cos(a), "Y": radius * math.sin(a), "Linear": True}
        )
    return pts


def add_wreath(
    t,
    name="Wreath",
    *,
    ctrl="Ctrl",
    stage=2,
    radius=0.162,
    leaves=22,
    arc=162.0,
    leaf_len=0.040,
    leaf_wid=0.0125,
    tilt=32.0,
    taper=0.42,
    stem_width=0.0008,
    pos=(-900, 150),
):
    """円周に沿って葉を並べた月桂冠。左右 1 対の弧でできている。

    下（6 時の位置）から上へ向かって、茎が描かれながら葉が順に開く。
    """
    shapes = []
    for side, sign in (("L", -1), ("R", 1)):
        stem = f"{name}Stem{side}"
        sp = shape_polyline(t, stem, arc_points(radius, 270, 270 + sign * arc))
        t.tool(
            stem,
            "sPolygon",
            {
                "Polyline": I(op=sp, src="Value"),
                "Solid": I(0),
                "BorderWidth": I(stem_width),
                "CapStyle": I(1),
                "WriteLength": I(expr=f"{ctrl}.A{stage}*{ctrl}.B{stage}"),
                **_shape_style(ctrl),
            },
            pos=(pos[0], pos[1] + 90 * sign),
            DrawMode="ModifyOnly",
        )
        shapes.append(stem)

        for i in range(leaves):
            u = i / (leaves - 1)
            # 真下 (270 度) から弧の分だけ上に向かって回る
            deg = 270 + sign * arc * u
            a = math.radians(deg)
            px, py = radius * math.cos(a), radius * math.sin(a)
            # 接線方向から外へ少し倒す。葉先が進行方向を向く
            lean = deg + 90 * sign + sign * tilt
            scale = 1.0 - taper * u
            leaf = f"{name}{side}{i}"
            lp = shape_polyline(
                t,
                leaf,
                leaf_points(leaf_len * scale, leaf_wid * scale, lean, origin=(px, py)),
                closed=True,
            )
            t.tool(
                leaf,
                "sPolygon",
                {
                    "Polyline": I(op=lp, src="Value"),
                    "Solid": I(1),
                    "Opacity": I(expr=_staged_opacity(ctrl, stage, 0.06 + 0.82 * u)),
                    **_shape_style(ctrl),
                },
                pos=(pos[0] + 45 * i, pos[1] + 45 * sign),
                DrawMode="ModifyOnly",
            )
            shapes.append(leaf)

    merged = f"{name}Shapes"
    t.tool(
        merged,
        "sMerge",
        {f"Input{i}": I(op=s) for i, s in enumerate(shapes, start=1)},
        pos=(pos[0] + 45 * (leaves + 2), pos[1]),
    )
    return merged


def ornament_controls(color=SOFT_GOLD, spread=0.235, scale=1.0):
    """装飾まわりの UserControl と初期値。"""
    r, g, b = color
    controls = Ordered(
        {
            "OrnOpacity": uc_slider_clamped("Ornament Opacity", 1, 0, 1),
            "OrnSpread": uc_slider("Ornament Spread", spread, 0, 1),
            "OrnScale": uc_slider("Ornament Scale", scale, 0, 3),
            "OrnRed": uc_slider_clamped("Ornament Color", r, 0, 1),
            "OrnGreen": uc_slider_clamped("", g, 0, 1),
            "OrnBlue": uc_slider_clamped("", b, 0, 1),
        }
    )
    inputs = {
        "OrnOpacity": I(1),
        "OrnSpread": I(spread),
        "OrnScale": I(scale),
        "OrnRed": I(r),
        "OrnGreen": I(g),
        "OrnBlue": I(b),
    }
    return controls, inputs


# ------------------------------------------------------------ 合成と出口


def add_canvas(t, name="Canvas", *, color=None, alpha=0, pos=(-440, -60)):
    """いちばん下の面。既定は透明で、下のクリップがそのまま見える。

    color に式か数値の (R, G, B) を渡し、alpha を上げると背景を塗りつぶせる。
    """

    def v(x):
        return I(expr=x) if isinstance(x, str) else I(x)

    r, g, b = color if color else (0, 0, 0)
    t.tool(
        name,
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "TopLeftRed": v(r),
            "TopLeftGreen": v(g),
            "TopLeftBlue": v(b),
            "TopLeftAlpha": v(alpha),
        },
        pos=pos,
    )
    return name


def stack(t, layers, *, start="Canvas", prefix="Mrg", pos=(60, 0)):
    """レイヤーを順に Merge で重ねる。

    各要素は (ツール名, 不透明度の式) か (ツール名, 不透明度の式, ApplyMode)。
    """
    below = start
    for i, layer in enumerate(layers, start=1):
        fg, blend = layer[0], layer[1]
        mode = layer[2] if len(layer) > 2 else None
        name = f"{prefix}{i}"
        inputs = {"Background": I(op=below), "Foreground": I(op=fg)}
        if mode:
            inputs["ApplyMode"] = I(fuid(mode))
        if blend is not None:
            inputs["Blend"] = I(expr=blend)
        t.tool(name, "Merge", inputs, pos=(pos[0], pos[1] + 40 * i))
        below = name
    return below


# ------------------------------------------------------------ 赤い幕


def _solid(t, name, rgb_expr, *, alpha=1.0, pos=(0, 0)):
    """単色の Background。rgb_expr は (R, G, B) の式または数値。"""
    r, g, b = rgb_expr
    def v(x):
        return I(expr=x) if isinstance(x, str) else I(x)
    t.tool(
        name,
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "TopLeftRed": v(r),
            "TopLeftGreen": v(g),
            "TopLeftBlue": v(b),
            "TopLeftAlpha": v(alpha),
        },
        pos=pos,
    )
    return name


def add_velvet(t, name="Velvet", *, ctrl="Ctrl", pos=(-1500, -260)):
    """劇場のビロード幕の布地。

    縦じわを大小 2 枚のノイズで作り、その明るさで「影の赤」と「照りの赤」を
    混ぜる。1 枚のノイズを 2 色に割り当てるだけだと、布というより縞模様に
    見えてしまう。そのうえで上を暗く、足元を暖かく、合わせ目を暗く落とす。
    """
    x, y = pos
    grey = {
        "Color1Red": I(0), "Color1Green": I(0), "Color1Blue": I(0),
        "Color1Alpha": I(1),
        "Color2Red": I(1), "Color2Green": I(1), "Color2Blue": I(1),
        "Color2Alpha": I(1),
    }

    broad = f"{name}FoldBroad"
    t.tool(
        broad,
        "FastNoise",
        {
            **generator_image_tab(), "GlobalOut": I(20000),
            "LockXY": I(0),
            "XScale": I(expr=f"{ctrl}.FoldScale"),
            "YScale": I(0.07),
            "Detail": I(1.0),
            "Contrast": I(2.10),
            "Brightness": I(0.02),
            "Type": I(0),
            **grey,
        },
        pos=(x, y),
    )
    fine = f"{name}FoldFine"
    t.tool(
        fine,
        "FastNoise",
        {
            **generator_image_tab(), "GlobalOut": I(20000),
            "LockXY": I(0),
            "XScale": I(expr=f"{ctrl}.FoldScale*4.2"),
            "YScale": I(0.85),
            "Detail": I(3.0),
            "Contrast": I(0.75),
            "Brightness": I(0.10),
            "Type": I(0),
            **grey,
        },
        pos=(x, y + 60),
    )
    folds = f"{name}Folds"
    t.tool(
        folds,
        "Merge",
        {
            "Background": I(op=broad),
            "Foreground": I(op=fine),
            "ApplyMode": I(fuid("Overlay")),
            "Blend": I(0.22),
        },
        pos=(x + 120, y + 30),
    )

    dark = _solid(
        t, f"{name}Dark",
        (f"{ctrl}.CurtainRed*0.15", f"{ctrl}.CurtainGreen*0.15",
         f"{ctrl}.CurtainBlue*0.15"),
        pos=(x, y + 120),
    )
    lite = _solid(
        t, f"{name}Lite",
        (f"min(1,{ctrl}.CurtainRed*1.25)", f"min(1,{ctrl}.CurtainGreen*1.25+0.03)",
         f"min(1,{ctrl}.CurtainBlue*1.25+0.03)"),
        pos=(x, y + 180),
    )
    # しわの明るさ (輝度) で 2 色を混ぜる
    cloth = f"{name}Cloth"
    t.tool(
        cloth,
        "Merge",
        {
            "Background": I(op=dark),
            "Foreground": I(op=lite),
            "EffectMask": I(op=folds),
            "MaskChannel": I(5),
        },
        pos=(x + 240, y + 60),
    )

    # 上を暗く、下を明るく。舞台の幕は足元から照らされる
    vgrad = f"{name}VGrad"
    t.tool(
        vgrad,
        "Background",
        {
            **generator_image_tab(), "GlobalOut": I(20000),
            "Type": I(fuid("Vertical")),
            "TopLeftRed": I(0.60), "TopLeftGreen": I(0.56),
            "TopLeftBlue": I(0.56), "TopLeftAlpha": I(1),
            "BottomLeftRed": I(1.0), "BottomLeftGreen": I(0.98),
            "BottomLeftBlue": I(0.96), "BottomLeftAlpha": I(1),
        },
        pos=(x + 240, y + 120),
    )
    lit = f"{name}Lit"
    t.tool(
        lit,
        "Merge",
        {
            "Background": I(op=cloth),
            "Foreground": I(op=vgrad),
            "ApplyMode": I(fuid("Multiply")),
            "Blend": I(1.0),
        },
        pos=(x + 360, y + 60),
    )

    # フットライト。下中央からの暖かいにじみ
    foot_mask = f"{name}FootMask"
    t.tool(
        foot_mask,
        "EllipseMask",
        {
            "Center": I([0.5, -0.06]),
            "Width": I(1.30),
            "Height": I(0.62),
            "SoftEdge": I(0.16),
        },
        pos=(x + 360, y + 180),
    )
    foot = _solid(t, f"{name}Foot", (1.0, 0.74, 0.48), pos=(x + 360, y + 240))
    t.tools[foot].fields["Inputs"]["EffectMask"] = I(op=foot_mask, src="Mask")
    t.tools[foot].fields["Inputs"]["MultiplyByMask"] = I(1)
    footlit = f"{name}FootLit"
    t.tool(
        footlit,
        "Merge",
        {
            "Background": I(op=lit),
            "Foreground": I(op=foot),
            "ApplyMode": I(fuid("Screen")),
            "Blend": I(0.11),
        },
        pos=(x + 480, y + 60),
    )

    # 左右が合わさるところを落とす。開いたあとは内側の縁の影になる
    edge_mask = f"{name}EdgeMask"
    t.tool(
        edge_mask,
        "RectangleMask",
        {
            "Center": I([0.5, 0.5]),
            "Width": I(0.16),
            "Height": I(1.08),
            "SoftEdge": I(0.055),
        },
        pos=(x + 480, y + 180),
    )
    edge = _solid(t, f"{name}Edge", (0, 0, 0), pos=(x + 480, y + 240))
    t.tools[edge].fields["Inputs"]["EffectMask"] = I(op=edge_mask, src="Mask")
    t.tools[edge].fields["Inputs"]["MultiplyByMask"] = I(1)
    out = f"{name}Final"
    t.tool(
        out,
        "Merge",
        {"Background": I(op=footlit), "Foreground": I(op=edge), "Blend": I(0.78)},
        pos=(x + 600, y + 60),
    )
    return out


def add_curtain_halves(
    t, velvet, *, ctrl="Ctrl", open_expr, pos=(-680, -200), travel=0.56, gather=0.42
):
    """ビロードを左右に切り分け、外側へ引いて開く。

    マスクは幕と一緒に動かないといけないので、先にマスクで切ってから
    Transform でずらす。順序を逆にするとマスクが画面に固定されて幕が動かない。

    外端を支点にして横方向だけ縮める。布が寄ってしわが詰まるので、
    平行移動だけのときより実物らしく見える。
    """
    names = []
    for side, cx, sign, pivot_x in (("L", 0.25, -1, 0.0), ("R", 0.75, 1, 1.0)):
        mask = f"Curt{side}Mask"
        t.tool(
            mask,
            "RectangleMask",
            {"Center": I([cx, 0.5]), "Width": I(0.52), "Height": I(1.06)},
            pos=(pos[0], pos[1] + 80 * sign),
        )
        half = f"Curt{side}"
        t.tool(
            half,
            "BrightnessContrast",
            {
                "Input": I(op=velvet),
                "EffectMask": I(op=mask, src="Mask"),
                "MultiplyByMask": I(1),
            },
            pos=(pos[0] + 110, pos[1] + 80 * sign),
        )
        xf = f"Curt{side}Xf"
        op = "+" if sign > 0 else "-"
        t.tool(
            xf,
            "Transform",
            {
                "Input": I(op=half),
                "Center": I(expr=f"Point(0.5{op}{travel}*({open_expr}), 0.5)"),
                "Pivot": I([pivot_x, 0.5]),
                "UseSizeAndAspect": I(0),
                "XSize": I(expr=f"1-{gather}*({open_expr})"),
                "YSize": I(1),
            },
            pos=(pos[0] + 220, pos[1] + 80 * sign),
        )
        names.append(xf)
    return names


def scallop_edge(x0, x1, y, count, depth, seg=9):
    """x0 から x1 へ、下に膨らむ半円を count 個つないだ波形の点列。"""
    pts = []
    w = (x1 - x0) / count
    for k in range(count):
        for i in range(seg + 1):
            if k and i == 0:
                continue
            u = i / seg
            pts.append(
                {
                    "X": x0 + w * (k + u),
                    "Y": y - depth * math.sin(math.pi * u),
                    "Linear": True,
                }
            )
    return pts


def add_valance(
    t,
    velvet,
    name="Valance",
    *,
    ctrl="Ctrl",
    top=0.34,
    bottom=0.196,
    scallops=7,
    depth=0.062,
    half_width=0.54,
    shadow_drop=0.034,
    pos=(-1500, 420),
):
    """上部の飾り幕。裾が波打ち、縁に金のモールが入る。

    座標は Shape 単位（フレーム幅が 1.0）。16:9 ならフレーム高は 0.5625 なので、
    上端は 0.28125。少し外へはみ出させて、端に隙間が出ないようにする。
    """
    x, y = pos
    edge = scallop_edge(-half_width, half_width, bottom, scallops, depth)

    body_pts = (
        [{"X": -half_width, "Y": top, "Linear": True}]
        + [{"X": half_width, "Y": top, "Linear": True}]
        + list(reversed(edge))
    )
    body = f"{name}Body"
    sp = shape_polyline(t, body, body_pts, closed=True)
    t.tool(
        body,
        "sPolygon",
        {
            "Polyline": I(op=sp, src="Value"),
            "Solid": I(1),
            "Red": I(1), "Green": I(1), "Blue": I(1), "Alpha": I(1),
        },
        pos=(x, y),
        DrawMode="ModifyOnly",
    )
    body_r = f"{name}BodyRender"
    t.tool(
        body_r,
        "sRender",
        {"Input": I(op=body), **generator_image_tab()},
        pos=(x + 120, y),
    )

    trim = f"{name}Trim"
    tp = shape_polyline(t, trim, edge)
    t.tool(
        trim,
        "sPolygon",
        {
            "Polyline": I(op=tp, src="Value"),
            "Solid": I(0),
            "BorderWidth": I(0.0022),
            "CapStyle": I(1),
            "Red": I(expr=f"{ctrl}.OrnRed"),
            "Green": I(expr=f"{ctrl}.OrnGreen"),
            "Blue": I(expr=f"{ctrl}.OrnBlue"),
            "Alpha": I(1),
        },
        pos=(x, y + 60),
        DrawMode="ModifyOnly",
    )
    trim_r = f"{name}TrimRender"
    t.tool(
        trim_r,
        "sRender",
        {"Input": I(op=trim), **generator_image_tab()},
        pos=(x + 120, y + 60),
    )

    # 飾り幕が後ろの幕に落とす影。同じ形を少し下げてぼかす
    shadow = f"{name}Shadow"
    shp = shape_polyline(
        t,
        shadow,
        [{**p, "Y": p["Y"] - shadow_drop} for p in body_pts],
        closed=True,
    )
    t.tool(
        shadow,
        "sPolygon",
        {
            "Polyline": I(op=shp, src="Value"),
            "Solid": I(1),
            "Red": I(1), "Green": I(1), "Blue": I(1), "Alpha": I(1),
        },
        pos=(x, y + 120),
        DrawMode="ModifyOnly",
    )
    shadow_r = f"{name}ShadowRender"
    t.tool(
        shadow_r,
        "sRender",
        {"Input": I(op=shadow), **generator_image_tab()},
        pos=(x + 120, y + 120),
    )
    shadow_d = _solid(t, f"{name}ShadowDark", (0, 0, 0), alpha=0.62,
                      pos=(x + 240, y + 120))
    t.tools[shadow_d].fields["Inputs"]["EffectMask"] = I(op=shadow_r)
    t.tools[shadow_d].fields["Inputs"]["MultiplyByMask"] = I(1)
    shadow_b = f"{name}ShadowBlur"
    t.tool(
        shadow_b,
        "Blur",
        {"Input": I(op=shadow_d), "XBlurSize": I(26)},
        pos=(x + 360, y + 120),
    )

    cut = f"{name}Cut"
    t.tool(
        cut,
        "BrightnessContrast",
        {
            "Input": I(op=velvet),
            "EffectMask": I(op=body_r),
            "MultiplyByMask": I(1),
            "Gain": I(1.3),
        },
        pos=(x + 240, y),
    )
    over = f"{name}Over"
    t.tool(
        over,
        "Merge",
        {"Background": I(op=shadow_b), "Foreground": I(op=cut)},
        pos=(x + 480, y),
    )
    out = f"{name}Out"
    t.tool(
        out,
        "Merge",
        {"Background": I(op=over), "Foreground": I(op=trim_r)},
        pos=(x + 600, y),
    )
    return out


def add_sparkle(
    t,
    name="Spark",
    *,
    ctrl="Ctrl",
    count=36,
    seed=20261226,
    spread_x=0.46,
    spread_y=0.27,
    size_min=0.006,
    size_max=0.021,
    pos=(-900, 420),
):
    """金色のきらきら。4 条の光を持つ星をばらまき、各自の周期で瞬かせる。

    ノイズを閾値で抜く方法だと、峰の広がりがそのまま出て絨毯のようになる。
    星を個別に置くほうが形も密度も狙いどおりになり、速度も読みやすい。
    """
    rnd = random.Random(seed)
    stars = []
    for i in range(count):
        x = rnd.uniform(-spread_x, spread_x)
        y = rnd.uniform(-spread_y, spread_y)
        size = rnd.uniform(size_min, size_max)
        angle = rnd.uniform(0, 90)
        # 瞬きの速さと位相を星ごとにずらす。sin の山だけを使い、
        # 3 乗して「ふっと光る」感じにする。
        speed = rnd.uniform(0.09, 0.22)
        phase = rnd.uniform(0, 6.283)
        star = f"{name}{i}"
        t.tool(
            star,
            "sStar",
            {
                "Points": I(4),
                "Depth": I(0.075),
                "Width": I(expr=f"{size:.5f}*{ctrl}.SparkSize"),
                "Height": I(expr=f"{size:.5f}*{ctrl}.SparkSize"),
                "Translate.X": I(x),
                "Translate.Y": I(y),
                "Angle": I(angle),
                "Solid": I(1),
                "Opacity": I(
                    expr=f"max(0,sin(time*{speed:.4f}+{phase:.4f}))^3"
                ),
                "Red": I(expr=f"{ctrl}.OrnRed"),
                "Green": I(expr=f"{ctrl}.OrnGreen"),
                "Blue": I(expr=f"{ctrl}.OrnBlue"),
                "Alpha": I(1),
            },
            pos=(pos[0] + 45 * i, pos[1]),
        )
        stars.append(star)

    merged = f"{name}Shapes"
    t.tool(
        merged,
        "sMerge",
        {f"Input{i}": I(op=s) for i, s in enumerate(stars, start=1)},
        pos=(pos[0] + 45 * (count + 1), pos[1]),
    )
    render = f"{name}Render"
    t.tool(
        render,
        "sRender",
        {"Input": I(op=merged), **generator_image_tab()},
        pos=(pos[0] + 45 * (count + 2), pos[1]),
    )
    glow = f"{name}Glow"
    t.tool(
        glow,
        "Glow",
        {
            "Input": I(op=render),
            "XGlowSize": I(7),
            "Glow": I(0.62),
            "GreenScale": I(0.86),
            "BlueScale": I(0.52),
            # Glow の Blend は既定が 0.2 なので明示する
            "BlendClone": I(1.0),
        },
        pos=(pos[0] + 45 * (count + 3), pos[1]),
    )
    return glow


def add_output(t, src, *, pos=(240, 0), name="OutXf"):
    """全体の位置とスケールを持つ最終 Transform。"""
    t.tool(
        name,
        "Transform",
        {"Input": I(op=src), "Center": I([0.5, 0.5]), "Size": I(1)},
        pos=pos,
    )
    t.output_op = name
    return name
