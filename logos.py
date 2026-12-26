"""ロゴアニメーション（Fusion Generators）。

ロゴ画像は Loader で読む。落とし穴が 2 つある。

1 つめ。Loader の `Clip` は Input ではない。出荷テンプレートの 3DLogo Left Right を見ると、

    Loader1 = Loader {
            Clips = { Clip { ID = "Clip1", Filename = "setting:/Images/...", ... } },
            Inputs = { ["Clip1.PNGFormat.PostMultiply"] = Input { Value = 1 } },
    }

と、ファイル名は `Clips` という別のテーブルに入っている。これを
`Inputs = { Clip = Input { Value = "..." } }` と書くと Resolve は
「attempt to set incorrect data type Parameter」とだけ記録して落ちる。
スクリプト API の `GetInput("Clip")` はファイル名を返すので紛らわしいが、
ファイル形式の上では Input ではない。

Inspector への公開は `InstanceInput { SourceOp, Source = "Clip" }` でよい。

2 つめ。静止画 1 枚を読んだ Loader は、既定では有効範囲が 0〜1 フレーム
しかなく、2 フレーム目から先が真っ黒になる。伸ばすには Clips テーブルの
`GlobalEnd` と `ExtendLast` を使う。`Inputs` に `GlobalOut` や
`HoldLastFrame` を書く手もあるように見えて、実際スクリプトから実行時に
設定すると効くのだが、.setting に書くと Resolve が落ちる。出荷テンプレート
417 本にその例は 1 つもない。実行時に通ることと、ファイルに書いてよいことは
別だった。
`setting:/` はその .setting からの相対パスで、.drfx に同梱した仮ロゴを
既定値にできる。

Loader の出力は画像そのものの大きさなので、そのまま使うと配置が狂う。
出荷テンプレートと同じく、直後に Letterbox を置いて画面の大きさに揃える。
"""

from __future__ import annotations

import math

from engine import I, Node, Ordered, uc_check, uc_slider, uc_slider_clamped
from parts import (
    SOFT_GOLD,
    add_canvas,
    add_output,
    generator_image_tab,
    stack,
)

#: 同梱する仮ロゴ。.drfx では Images/ に入れて相対参照する。
PLACEHOLDER = "setting:/Images/logo_placeholder.png"


def logo_clip(filename=PLACEHOLDER, fmt="PNGFormat"):
    """Loader の Clips テーブル。Input ではないので別扱いになる。"""
    return [
        Node(
            "Clip",
            Ordered(
                {
                    "ID": "Clip1",
                    "Filename": filename,
                    "FormatID": fmt,
                    "StartFrame": -1,
                    "LengthSetManually": True,
                    "TrimIn": 0,
                    "TrimOut": 0,
                    "ExtendFirst": 0,
                    # 静止画 1 枚でも尺いっぱい保たせる。範囲の指定は
                    # Clips 側でやる。Loader の Inputs に GlobalOut などを
                    # 書く例は出荷テンプレート 417 本に 1 つもなく、
                    # 書くと Resolve が落ちる。
                    "ExtendLast": 1200,
                    "Loop": 1,
                    "AspectMode": 0,
                    "Depth": 0,
                    "TimeCode": 0,
                    "GlobalStart": 0,
                    "GlobalEnd": 1200,
                }
            ),
        )
    ]


def add_logo_loader(t, name="Logo", *, ctrl="Ctrl", pos=(-900, 0)):
    """ロゴ画像を読む Loader、画面サイズへの正規化、位置と大きさ。"""
    t.tool(
        name,
        "Loader",
        # PNG はアルファが乗算済みなので、ここで戻さないと縁が暗くなる
        {"Clip1.PNGFormat.PostMultiply": I(1)},
        pos=pos,
        Clips=logo_clip(),
    )
    # Loader の出力は画像そのものの大きさ。画面の大きさに揃えないと
    # このあとの Transform の数値が画像ごとに違う意味になってしまう。
    box = f"{name}Box"
    t.tool(
        box,
        "Letterbox",
        {
            "Input": I(op=name),
            "Width": I(1920),
            "Height": I(1080),
            "Mode": I(1),
            "HiQOnly": I(0),
        },
        pos=(pos[0] + 110, pos[1]),
    )
    xf = f"{name}Xf"
    t.tool(
        xf,
        "Transform",
        {
            "Input": I(op=box),
            "Center": I(expr=f"Point(0.5+{ctrl}.OffsetX, 0.5+{ctrl}.OffsetY)"),
            "Size": I(expr=f"{ctrl}.LogoSize"),
        },
        pos=(pos[0] + 220, pos[1]),
    )
    return xf


def logo_controls(*, size=0.6, color=SOFT_GOLD):
    r, g, b = color
    controls = Ordered(
        {
            "LogoSize": uc_slider("Logo Size", size, 0.05, 2.0),
            "OffsetX": uc_slider("Offset X", 0.0, -0.5, 0.5),
            "OffsetY": uc_slider("Offset Y", 0.0, -0.5, 0.5),
            "AccentRed": uc_slider_clamped("Accent Color", r, 0, 1),
            "AccentGreen": uc_slider_clamped("", g, 0, 1),
            "AccentBlue": uc_slider_clamped("", b, 0, 1),
            "ShowAccent": uc_check("Show Accent", 1),
        }
    )
    inputs = {
        "LogoSize": I(size),
        "OffsetX": I(0.0),
        "OffsetY": I(0.0),
        "AccentRed": I(r),
        "AccentGreen": I(g),
        "AccentBlue": I(b),
        "ShowAccent": I(1),
    }
    return controls, inputs


def expose_logo(t, ctrl="Ctrl", *, label="Logo", accent=True):
    t.expose(ctrl, "HdrText", label)
    t.expose("Logo", "Clip", "Logo Image")
    t.expose(ctrl, "LogoSize", "Logo Size", default=0.6)
    t.expose(ctrl, "OffsetX", "Offset X", default=0.0)
    t.expose(ctrl, "OffsetY", "Offset Y", default=0.0)
    if accent:
        t.expose(ctrl, "HdrOrn", "Accent")
        t.expose(ctrl, "ShowAccent", "Show Accent", default=1)
        t.expose(ctrl, "AccentRed", "Accent Color", group=51, default=SOFT_GOLD[0])
        t.expose(ctrl, "AccentGreen", group=51, default=SOFT_GOLD[1])
        t.expose(ctrl, "AccentBlue", group=51, default=SOFT_GOLD[2])
    t.expose(ctrl, "HdrAnim", "Animation")
    t.expose(ctrl, "InEnable", "In Animation", default=1)
    t.expose(ctrl, "InPct", "In Duration (%)", default=30)
    t.expose(ctrl, "OutEnable", "Out Animation", default=1)
    t.expose(ctrl, "OutPct", "Out Duration (%)", default=20)


def _accent(ctrl):
    return {
        "Red": I(expr=f"{ctrl}.AccentRed"),
        "Green": I(expr=f"{ctrl}.AccentGreen"),
        "Blue": I(expr=f"{ctrl}.AccentBlue"),
        "Alpha": I(1),
    }


# ------------------------------------------------------- 30 Logo Veil


def add_veil(t, logo_xf, *, ctrl="Ctrl", pos=(-600, 0)):
    """霞の向こうから像を結ぶ。わずかに縮みながら、ぼけが引いていく。

    拡大しながら出すと近づいてくる印象になって落ち着かない。
    わずかに縮めながら出すと、像が定まっていく感じになる。
    """
    soft = "LogoSoft"
    t.tool(
        soft,
        "Blur",
        {
            "Input": I(op=logo_xf),
            "XBlurSize": I(expr=f"34*(1-{ctrl}.A0)+18*(1-{ctrl}.B0)"),
        },
        pos=pos,
    )
    glow = "LogoGlow"
    t.tool(
        glow,
        "SoftGlow",
        {
            "Input": I(op=soft),
            "XGlowSize": I(expr=f"6+40*(1-{ctrl}.A0)"),
            "Gain": I(expr=f"0.25+0.55*(1-{ctrl}.A0)"),
        },
        pos=(pos[0] + 110, pos[1]),
    )
    return glow


def add_rule_pair(t, *, ctrl="Ctrl", y=0.30, span=0.30, width=0.0012,
                  stage=2, pos=(-900, 300)):
    """ロゴの下で左右へ伸びる細い罫線。"""
    from parts import render_shapes, shape_polyline

    g = f"{ctrl}.A{stage}*{ctrl}.B{stage}"
    names = []
    for side, sign in (("R", 1), ("L", -1)):
        nm = f"Rule{side}"
        sp = shape_polyline(
            t, nm,
            [{"X": 0.0, "Y": 0.0, "Linear": True},
             {"X": sign * span, "Y": 0.0, "Linear": True}],
        )
        t.tool(
            nm,
            "sPolygon",
            {
                "Polyline": I(op=sp, src="Value"),
                "Solid": I(0),
                "BorderWidth": I(width),
                "CapStyle": I(0),
                "WriteLength": I(expr=g),
                "Translate.Y": I((y - 0.5) / (16 / 9)),
                **_accent(ctrl),
            },
            pos=(pos[0], pos[1] + 60 * sign),
            DrawMode="ModifyOnly",
        )
        names.append(nm)
    return render_shapes(t, names, name="RuleRender", merge="RuleShapes",
                         pos=(pos[0] + 140, pos[1]))


# ------------------------------------------------------ 31 Logo Shine


def add_shine(t, logo_xf, *, ctrl="Ctrl", stage=1, pos=(-600, 200)):
    """ロゴの上を金の光が横切る。

    ロゴのアルファで切り抜くので、光は必ずロゴの内側だけを走る。
    背景に帯が見えると安っぽくなる。
    """
    band = "ShineBand"
    t.tool(
        band,
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "Type": I(__import__("engine").fuid("Gradient")),
            "GradientType": I(__import__("engine").fuid("Linear")),
            "Start": I(expr=f"Point(-0.35+1.7*{ctrl}.A{stage}, 0.1)"),
            "End": I(expr=f"Point(-0.12+1.7*{ctrl}.A{stage}, 0.9)"),
            "Gradient": I(
                __import__("fusionfmt").Raw(
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.42] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.5] = { 1, 0.92, 0.72, 1 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.58] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[1] = { 0, 0, 0, 0 }\n"
                    "\t\t\t\t\t\t\t\t}\n"
                    "\t\t\t\t\t\t\t}"
                )
            ),
        },
        pos=pos,
    )
    # ロゴの形で切り抜く。EffectMask に通常の画像をつなぐのは誤りで、
    # 出荷テンプレートでも EffectMask にはマスクツールしかつないでいない。
    # つないでも Fusion は黙って無視し、MultiplyByMask を立てていると
    # 何も出なくなる。Merge の Operator = "In" なら、背景のアルファが
    # ある所にだけ前景を残せる。
    cut = "ShineCut"
    t.tool(
        cut,
        "Merge",
        {
            "Background": I(op=logo_xf),
            "Foreground": I(op=band),
            "Operator": I(__import__("engine").fuid("In")),
        },
        pos=(pos[0] + 110, pos[1]),
    )
    return cut


# -------------------------------------------------------- 35 Logo Pop


def add_rays(t, *, ctrl="Ctrl", count=16, stage=1, radius=0.42, pos=(-900, 400)):
    """一瞬だけ走る放射状の光条。元気系の仕上げ。"""
    from parts import render_shapes, shape_polyline

    # 立ち上がりで一瞬だけ出て、すぐ消える
    g = f"{ctrl}.A{stage}"
    life = f"max(0,sin(min(1,{g})*3.1416))^1.6"
    names = []
    for i in range(count):
        a = 2 * math.pi * i / count
        inner, outer = 0.16, radius
        nm = f"Ray{i}"
        sp = shape_polyline(
            t, nm,
            [{"X": inner * math.cos(a), "Y": inner * math.sin(a), "Linear": True},
             {"X": outer * math.cos(a), "Y": outer * math.sin(a), "Linear": True}],
        )
        t.tool(
            nm,
            "sPolygon",
            {
                "Polyline": I(op=sp, src="Value"),
                "Solid": I(0),
                "BorderWidth": I(0.0022),
                "CapStyle": I(1),
                "Size": I(expr=f"0.75+0.45*{g}"),
                "Opacity": I(expr=f"0.7*{life}"),
                **_accent(ctrl),
            },
            pos=(pos[0] + 40 * i, pos[1]),
            DrawMode="ModifyOnly",
        )
        names.append(nm)
    return render_shapes(t, names, name="RayRender", merge="RayShapes",
                         pos=(pos[0] + 40 * (count + 1), pos[1]))


def finish_logo(t, layers, *, label="Logo", accent=True):
    add_canvas(t)
    top = stack(t, layers)
    add_output(t, top)
    expose_logo(t, label=label, accent=accent)


# ------------------------------------------------------ 36 Logo Slide


def add_under_bar(t, *, ctrl="Ctrl", stage=2, y=0.355, span=0.34,
                  thick=0.010, pos=(-900, 420)):
    """ロゴの下を左から右へ走る帯。元気系の区切り。"""
    from parts import render_shapes

    g = f"{ctrl}.A{stage}*{ctrl}.B{stage}"
    t.tool(
        "Bar",
        "sRectangle",
        {
            "Width": I(expr=f"{span * 2:.4f}*{g}"),
            "Height": I(thick),
            # 左端を固定したまま伸ばす
            "Translate.X": I(expr=f"{-span:.4f}+{span:.4f}*{g}"),
            "Translate.Y": I((y - 0.5) / ASPECT_R),
            "Solid": I(1),
            "AllowCombining": I(0),
            **_accent(ctrl),
        },
        pos=pos,
    )
    return render_shapes(t, ["Bar"], name="BarRender", merge="BarShapes",
                         pos=(pos[0] + 120, pos[1]))


ASPECT_R = 16 / 9


# ---------------------------------------------------- 40 Logo Cinematic


def add_cinematic(t, logo_xf, *, ctrl="Ctrl", pos=(-600, 0)):
    """暗がりから像が立ち上がり、ゆっくり寄る。映画のタイトル。

    拡大から始めて等倍で止める。止まったあとも動き続けると
    上に重ねた文字が読みにくいので、寄りは In のあいだだけにする。
    """
    push = "LogoPush"
    t.tool(
        push,
        "Transform",
        {
            "Input": I(op=logo_xf),
            # 1.055 倍から等倍へ。寄りすぎると素材として使いにくい
            "Size": I(expr=f"1.055-0.055*{ctrl}.A0"),
        },
        pos=pos,
    )
    lift = "LogoLift"
    t.tool(
        lift,
        "BrightnessContrast",
        {
            "Input": I(op=push),
            # 暗がりから持ち上げる。アルファは触らない
            "Gain": I(expr=f"0.12+0.88*{ctrl}.A0"),
            "Lift": I(0),
        },
        pos=(pos[0] + 110, pos[1]),
    )
    bloom = "LogoBloom"
    t.tool(
        bloom,
        "SoftGlow",
        {
            "Input": I(op=lift),
            "XGlowSize": I(expr=f"8+46*(1-{ctrl}.A0)"),
            "Gain": I(expr=f"0.18+0.5*(1-{ctrl}.A0)"),
        },
        pos=(pos[0] + 220, pos[1]),
    )
    return bloom


# ------------------------------------------------------- 41 Logo Street


def add_split(t, logo_xf, *, ctrl="Ctrl", amount=0.022, pos=(-600, 260)):
    """色収差のずれが寄り集まって像が合う。

    レンズのずれを模した赤と水色の分離。ストリート感を出しつつ、
    止まったあとはきれいに重なるので、上にロゴを置いても濁らない。
    """
    d = f"{amount}*(1-{ctrl}.A0)"
    for nm, col, sign in (("SplitR", (1.0, 0.18, 0.22), 1),
                          ("SplitC", (0.18, 0.85, 1.0), -1)):
        t.tool(
            nm,
            "Transform",
            {"Input": I(op=logo_xf), "Center": I(expr=f"Point(0.5+{sign}*{d}, 0.5)")},
            pos=(pos[0], pos[1] + 70 * sign),
        )
        # 色をかけるのは ColorGain。ColorCorrector の Tint 系は入力名が
        # 違っていて、出荷テンプレートにも前例がない。
        # 1 に近づけるほど素の色に戻るので、寄り集まるにつれ色が抜ける。
        mix = f"(1-{ctrl}.A0)"
        t.tool(
            f"{nm}Col",
            "ColorGain",
            {
                "Input": I(op=nm),
                "LockRGB": I(0),
                "GainRed": I(expr=f"1-{1 - col[0]:.4f}*{mix}"),
                "GainGreen": I(expr=f"1-{1 - col[1]:.4f}*{mix}"),
                "GainBlue": I(expr=f"1-{1 - col[2]:.4f}*{mix}"),
            },
            pos=(pos[0] + 110, pos[1] + 70 * sign),
        )
    t.tool(
        "SplitMix",
        "Merge",
        {
            "Background": I(op="SplitRCol"),
            "Foreground": I(op="SplitCCol"),
            "ApplyMode": I(__import__("engine").fuid("Screen")),
        },
        pos=(pos[0] + 220, pos[1]),
    )
    # 寄り集まったあとは素のロゴに戻す（色が残ると使いにくい）
    t.tool(
        "SplitOut",
        "Merge",
        {
            "Background": I(op="SplitMix"),
            "Foreground": I(op=logo_xf),
            "Blend": I(expr=f"{ctrl}.A0"),
        },
        pos=(pos[0] + 330, pos[1]),
    )
    return "SplitOut"
