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
import random

from engine import (
    DUR,
    I,
    Node,
    Ordered,
    fuid,
    uc_check,
    uc_slider,
    uc_slider_clamped,
)
from fusionfmt import Raw
from parts import (
    SOFT_GOLD,
    add_canvas,
    add_output,
    generator_image_tab,
    stack,
)

#: 同梱する仮ロゴ。.drfx では Images/ に入れて相対参照する。
PLACEHOLDER = "setting:/Images/logo_placeholder.png"

#: ネオンの既定色。70 年代ディスコの暖かいオレンジ。
NEON_WARM = (1.0, 0.56, 0.18)
#: 背後の円盤の色。紫からマゼンタへ。
#: 円盤の色。参考映像（hustle_tussle_logo_movie3.mp4）と並べたら
#: 自作のほうが明らかに弱かった。向こうは紫〜ピンクが濃く飽和して
#: 画面を支配している。淡いままだと発表会の場で負ける。
DISC_INNER = (0.52, 0.13, 0.60)
DISC_MID = (0.42, 0.10, 0.34)
DISC_OUTER = (0.12, 0.03, 0.18)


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
            # 実寸は UseFrameFormatSettings に任せる。1920x1080 を
            # 直接書くと、4K のタイムラインではロゴが半分の大きさで出る。
            "UseFrameFormatSettings": I(1),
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


def add_logo_shadow(t, logo_xf, *, ctrl="Ctrl", pos=(-500, 300)):
    """ロゴの下に敷く、ぼかした影。

    7 種とも平板に合成していると、ロゴが映像の上に浮いて見える。
    明るいダンスフロアに白や金のロゴを置くと読めなくもなる。
    影を 1 枚敷くだけで「乗っている」ように見え、可読性も上がる。
    既定は薄めにして、要るときに Shadow で上げる。
    """
    t.tool(
        "ShadowXf",
        "Transform",
        {
            "Input": I(op=logo_xf),
            "Center": I(
                expr=f"Point(0.5+{ctrl}.OffsetX, 0.5+{ctrl}.OffsetY-0.0045)"
            ),
            "Size": I(expr=f"{ctrl}.LogoSize"),
        },
        pos=pos,
    )
    t.tool(
        "ShadowBlur",
        "Blur",
        {"Input": I(op="ShadowXf"), "XBlurSize": I(expr="9*(Canvas.Width/1920)")},
        pos=(pos[0] + 110, pos[1]),
    )
    t.tool(
        "ShadowDark",
        "ColorGain",
        {
            "Input": I(op="ShadowBlur"),
            "GainRed": I(0), "GainGreen": I(0), "GainBlue": I(0),
        },
        pos=(pos[0] + 220, pos[1]),
    )
    return "ShadowDark"


def street_controls(*, size=0.6, neon=NEON_WARM, grain=1.0, push=1.0,
                    disc=1.0, leak=1.0):
    """ストリート系の設定。エレガント系とは出すものが違う。"""
    nr, ng, nb = neon
    controls = Ordered(
        {
            "LogoSize": uc_slider("Logo Size", size, 0.05, 2.0),
            "OffsetX": uc_slider("Offset X", 0.0, -0.5, 0.5),
            "OffsetY": uc_slider("Offset Y", 0.0, -0.5, 0.5),
            "NeonRed": uc_slider_clamped("Neon Color", nr, 0, 1),
            "NeonGreen": uc_slider_clamped("", ng, 0, 1),
            "NeonBlue": uc_slider_clamped("", nb, 0, 1),
            "Flicker": uc_slider_clamped("Flicker", 1.0, 0, 1),
            "Grain": uc_slider_clamped("Film Grain", grain, 0, 2),
            "Push": uc_slider_clamped("Push In", push, 0, 2),
            "DiscSize": uc_slider("Disc Size", disc, 0.3, 2.0),
            "Leak": uc_slider_clamped("Light Leak", leak, 0, 2),
            "BPM": uc_slider("BPM", 112, 60, 200),
            "Beat": uc_slider_clamped("Beat Pulse", 1.0, 0, 2),
            "BeatOffset": uc_slider("Beat Offset (frames)", 0, 0, 48),
        }
    )
    inputs = {
        "LogoSize": I(size), "OffsetX": I(0.0), "OffsetY": I(0.0),
        "NeonRed": I(nr), "NeonGreen": I(ng), "NeonBlue": I(nb),
        "Flicker": I(1.0), "Grain": I(grain), "Push": I(push),
        "DiscSize": I(disc), "Leak": I(leak),
        "BPM": I(112), "Beat": I(1.0), "BeatOffset": I(0),
    }
    return controls, inputs


def add_push(t, src, *, ctrl="Ctrl", pos=(0, -200)):
    """ゆっくり寄って、終盤で少し速くなる。

    等速で寄ると時計の針のように見える。終盤だけ加速させると、
    引き込まれる感じが出る。参考にした素材もこの付け方だった。
    """
    t.tool(
        "PushXf",
        "Transform",
        {
            "Input": I(op=src),
            "Size": I(expr=f"1+0.14*{ctrl}.Push*{PROG}^1.7"),
            "MotionBlur": I(1), "Quality": I(4), "ShutterAngle": I(180),
        },
        pos=pos,
    )
    return "PushXf"


def logo_controls(*, size=0.6, color=SOFT_GOLD, shadow=0.35):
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
            "Shadow": uc_slider_clamped("Shadow", shadow, 0, 1),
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
        "Shadow": I(shadow),
    }
    return controls, inputs


def expose_logo(t, ctrl="Ctrl", *, label="Logo", accent=True,
                accent_color=True, size=0.6, shadow=0.35,
                in_pct=30, out_pct=20):
    t.expose(ctrl, "HdrText", label)
    t.expose("Logo", "Clip", "Logo Image")
    t.expose(ctrl, "LogoSize", "Logo Size", default=size)
    t.expose(ctrl, "OffsetX", "Offset X", default=0.0)
    t.expose(ctrl, "OffsetY", "Offset Y", default=0.0)
    t.expose(ctrl, "Shadow", "Shadow", default=shadow)
    if accent:
        t.expose(ctrl, "HdrOrn", "Accent")
        t.expose(ctrl, "ShowAccent", "Show Accent", default=1)
        # 色を使わないアクセント（光の筋、モチーフの小枝）もあるので、
        # 使うテンプレートだけに出す。動かないスライダーは出さない。
        if accent_color:
            t.expose(ctrl, "AccentRed", "Accent Color", group=51,
                     default=SOFT_GOLD[0])
            t.expose(ctrl, "AccentGreen", group=51, default=SOFT_GOLD[1])
            t.expose(ctrl, "AccentBlue", group=51, default=SOFT_GOLD[2])
    t.expose(ctrl, "HdrAnim", "Animation")
    t.expose(ctrl, "InEnable", "In Animation", default=1)
    t.expose(ctrl, "InPct", "In Duration (%)", default=in_pct)
    t.expose(ctrl, "OutEnable", "Out Animation", default=1)
    t.expose(ctrl, "OutPct", "Out Duration (%)", default=out_pct)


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
            "XBlurSize": I(expr=f"(34*(1-{ctrl}.A0)+18*(1-{ctrl}.B0))*(Canvas.Width/1920)"),
        },
        pos=pos,
    )
    glow = "LogoGlow"
    t.tool(
        glow,
        "SoftGlow",
        {
            "Input": I(op=soft),
            # 止まったら厳密に 0。残すと最後までロゴが滲む
            "XGlowSize": I(expr=f"(10+44*(1-{ctrl}.A0))*(Canvas.Width/1920)"),
            "Gain": I(expr=f"0.62*(1-{ctrl}.A0)^1.4"),
        },
        pos=(pos[0] + 110, pos[1]),
    )
    return glow


def add_rule_pair(t, *, ctrl="Ctrl", span=0.30, width=0.0019,
                  stage=2, pos=(-900, 300)):
    """ロゴの下で左右へ伸びる細い罫線。

    縦位置はロゴの大きさに追従させる。絶対位置にすると、ロゴを
    大きくしたときに絵柄の内側に線が引かれてしまう。
    太さは 1920 幅で 3.6px。2px 台にすると 720p に落としたときに
    アンチエイリアスでちらつく。
    """
    from parts import render_shapes, shape_polyline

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
                # 消えるときは Blend に任せる。WriteLength に B を掛けると
                # 線が中央へ巻き戻り、その動きに目が行く。
                "WriteLength": I(expr=f"{ctrl}.A{stage}"),
                # sPolygon の位置は Center。Translate.Y は効かず、
                # 線がロゴの中心を貫通したままになる。
                "Center": I(
                    expr=f"Point(0, -(0.285*{ctrl}.LogoSize+0.030))"
                ),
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
            "Type": I(fuid("Gradient")),
            "GradientType": I(fuid("Linear")),
            # 線形グラデーションの縞は軸と直交する。縦帯を横に走らせたい
            # なら、軸はほぼ水平でなければならない。ここを縦軸にすると
            # 水平の帯が斜めに流れる、まるで違うものになる。
            "Start": I(expr=f"Point(-0.70+1.80*{ctrl}.A{stage}, 0.68)"),
            "End": I(expr=f"Point(0.52+1.80*{ctrl}.A{stage}, 0.32)"),
            "Gradient": I(
                __import__("fusionfmt").Raw(
                    # 芯と裾の 2 段にする。1 段だと帯が細く、
                    # ロゴ上のある 1 点が光る時間が 3 フレームほどしかない。
                    # 芯を 1 より明るくしておくと、後段のグローで滲む。
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.34] = { 0, 0, 0, 0 },\n"
                    # 帯の強さ。確認用動画では帯の寄与が 255 中 33 しか
                    # ないが、これは仮ロゴが細い線画で、光を走らせる面積が
                    # ほとんど無いため。実際のロゴ（Arthur Murray のものは
                    # 不透明部分が 18.3%）なら十分に見える。
                    # 仮ロゴに合わせて強くすると、本物のロゴで白飛びする。
                    "\t\t\t\t\t\t\t\t\t[0.44] = { 1.3, 1.18, 0.92, 0.55 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.5] = { 2.4, 2.2, 1.7, 1 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.56] = { 1.3, 1.18, 0.92, 0.55 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.66] = { 0, 0, 0, 0 },\n"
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
            "Operator": I(fuid("In")),
        },
        pos=(pos[0] + 110, pos[1]),
    )
    return cut


# -------------------------------------------------------- 35 Logo Pop


def add_rays(t, *, ctrl="Ctrl", count=16, stage=1, radius=0.42, pos=(-900, 400)):
    """一瞬だけ走る放射状の光条。元気系の仕上げ。"""
    from parts import render_shapes, shape_polyline

    # 速く立ち上がって、尾を引いて消える。イージング後の A ではなく
    # 生の進行 PI を使う。A はピークがロゴの動いている最中に来る。
    g = f"{ctrl}.A{stage}"
    life = (f"min(1,max(0,({ctrl}.PI0-0.44)/0.08))"
            f"*max(0,1-({ctrl}.PI0-0.52)/0.48)^1.5")
    names = []
    for i in range(count):
        a = 2 * math.pi * i / count
        # シェイプ座標はフレーム幅基準なので、画面の半分の高さは
        # 0.5/(16/9) = 0.281 しかない。縦方向は短くしないと切れる。
        inner = 0.16
        outer = radius * (0.62 + 0.38 * abs(math.cos(a)))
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
                "Opacity": I(expr=f"0.9*{life}"),
                **_accent(ctrl),
            },
            pos=(pos[0] + 40 * i, pos[1]),
            DrawMode="ModifyOnly",
        )
        names.append(nm)
    r = render_shapes(t, names, name="RayRender", merge="RayShapes",
                      pos=(pos[0] + 40 * (count + 1), pos[1]))
    # 細い線は実写の上では読めない。滲ませて初めて光に見える
    t.tool(
        "RayGlow",
        "Glow",
        {"Input": I(op=r), "XGlowSize": I(expr="9*(Canvas.Width/1920)"), "Glow": I(0.4),
         "BlendClone": I(1.0)},
        pos=(pos[0] + 40 * (count + 2), pos[1]),
    )
    return "RayGlow"


def finish_logo(t, layers, *, label="Logo", accent=True, **kw):
    add_canvas(t)
    top = stack(t, layers)
    add_output(t, top)
    expose_logo(t, label=label, accent=accent, **kw)


# ------------------------------------------------------ 36 Logo Slide


def add_under_bar(t, *, ctrl="Ctrl", stage=2, span=0.26,
                  thick=0.0035, pos=(-900, 420)):
    """ロゴの下を左から右へ走る帯。元気系の区切り。"""
    from parts import render_shapes

    # 消えるときに縮んで戻らないよう、ここでも B を掛けない
    g = f"{ctrl}.A{stage}"
    t.tool(
        "Bar",
        "sRectangle",
        {
            "Width": I(expr=f"{span * 2:.4f}*{g}"),
            "Height": I(thick),
            # 左端を固定したまま伸ばす
            "Translate.X": I(expr=f"{-span:.4f}+{span:.4f}*{g}"),
            "Translate.Y": I(expr=f"-(0.285*{ctrl}.LogoSize+0.030)"),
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
    # 明るさを式で上げ下げして「暗がりから」を表そうとすると、
    # RGB だけが暗いまま不透明なロゴ＝実写の上では黒い塊になる。
    # 出入りは合成の不透明度に任せ、ここでは触らない。
    bloom = "LogoBloom"
    t.tool(
        bloom,
        "SoftGlow",
        {
            "Input": I(op=push),
            # 止まったら厳密に 0 にする。わずかでも残すと、
            # 細いセリフ体のロゴが最後まで滲んだままになる。
            "XGlowSize": I(expr=f"(10+44*(1-{ctrl}.A0))*(Canvas.Width/1920)"),
            "Gain": I(expr=f"0.62*(1-{ctrl}.A0)^1.4"),
        },
        pos=(pos[0] + 110, pos[1]),
    )
    # 横にだけ伸びる滲み。中央を塞がないまま、フィルムらしさが出る。
    # Glow に YGlowSize はない（検査器が警告していたのを無視して
    # 入れたら、ツールが何も出力しなくなり影だけが見えた）。
    # 横方向だけぼかすなら DirectionalBlur が正しい。
    streak = "LogoStreak"
    t.tool(
        streak,
        "DirectionalBlur",
        {
            "Input": I(op=bloom),
            "Type": I(0),
            "Length": I(expr=f"0.010*(1-{ctrl}.A0)^0.8"),
            "Angle": I(0),
        },
        pos=(pos[0] + 220, pos[1]),
    )
    mix = "LogoStreakMix"
    t.tool(
        mix,
        "Merge",
        {
            "Background": I(op=bloom),
            "Foreground": I(op=streak),
            "ApplyMode": I(fuid("Screen")),
            "Blend": I(expr=f"0.55*(1-{ctrl}.A0)^0.8"),
        },
        pos=(pos[0] + 330, pos[1]),
    )
    return mix


# ------------------------------------------------------- 41 Logo Street


def add_split(t, logo_xf, *, ctrl="Ctrl", amount=0.030, pos=(-600, 260)):
    """色収差のずれが寄り集まって像が合う。

    レンズのずれを模した赤と水色の分離。ストリート感を出しつつ、
    止まったあとはきれいに重なるので、上にロゴを置いても濁らない。
    """
    # ずれの量も不透明度も A0 に連動させていたので、ずれが大きいときは
    # ロゴがまだ透明で、ロゴが見えるころにはずれが消えていた。実測では
    # 0.05〜0.15 秒で輝度 0・ずれ 0、ずれ最大の 0.55 秒で輝度はまだ半分、
    # 輝度最大の 1.15 秒でずれはほぼ無し。効果が見えないのは当然だった。
    #
    # ずれを A0 の後半に寄せる。A0 が 0.35 を超えてから引き始め、
    # 0.95 で揃う。ロゴが十分見えている間にずれが残る。
    g = f"max(0,min(1,({ctrl}.A0-0.35)/0.60))"
    d = f"{amount}*(1-{g})"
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
            "ApplyMode": I(fuid("Screen")),
        },
        pos=(pos[0] + 220, pos[1]),
    )
    # 素のロゴを下に置き、分離ぶんを上から Screen で足して 0 まで抜く。
    # 逆（分離を下、素を上）にすると、止まったあとも下に
    # 「ロゴを Screen したロゴ」が残り、半透明の縁が明るく縁取られる。
    t.tool(
        "SplitOut",
        "Merge",
        {
            "Background": I(op=logo_xf),
            "Foreground": I(op="SplitMix"),
            "ApplyMode": I(fuid("Screen")),
            # ここも A0 直結だった。ずれの量だけ後ろにずらしても、
            # 合成のほうが先に抜けていては意味がない。ずれと同じ g を
            # 使う。片方だけ直して「効かない」と悩んだ。
            "Blend": I(expr=f"0.9*(1-{g})"),
        },
        pos=(pos[0] + 330, pos[1]),
    )
    return "SplitOut"


# --------------------------------------------- 写真スライドショー枠


def add_photo_frame(t, *, ctrl="Ctrl", pos=(-900, 0)):
    """写真を 1 枚読んで、ゆっくり寄る（または引く）枠。

    教室の PV では「過去の写真を数枚」が定番で、Resolve 側で Transform に
    キーを打つより、寄り量と向きを Inspector で選べるほうが速い。

    寄り量の既定は 1.00→1.05 と小さくする。長尺で強く寄ると酔う。
    """
    t.tool(
        "Photo",
        "Loader",
        {"Clip1.PNGFormat.PostMultiply": I(1)},
        pos=pos,
        Clips=logo_clip(),
    )
    # Loader の出力は画像そのものの大きさなので、画面の大きさに揃える。
    # Mode が取れるのは 0 と 1 だけ（0..1 で頭打ち）。出荷テンプレートで
    # 明示している 26 箇所はすべて 1 なので、ロゴ側と同じく 1 に揃える。
    t.tool(
        "PhotoFit",
        "Letterbox",
        {
            "Input": I(op="Photo"),
            # 実寸は UseFrameFormatSettings に任せる。1920x1080 を
            # 直接書くと、4K のタイムラインではロゴが半分の大きさで出る。
            "UseFrameFormatSettings": I(1),
            "Mode": I(1),
            "HiQOnly": I(0),
        },
        pos=(pos[0] + 110, pos[1]),
    )
    prog = f"(time-comp.RenderStart)/max(1,{DUR}-1)"
    t.tool(
        "PhotoXf",
        "Transform",
        {
            "Input": I(op="PhotoFit"),
            # Direction が 0 なら寄る、1 なら引く
            "Size": I(
                expr=f"{ctrl}.PhotoSize*(1+{ctrl}.Zoom*"
                     f"({prog}*(1-2*{ctrl}.Direction)+{ctrl}.Direction))"
            ),
            "Center": I(
                expr=f"Point(0.5+{ctrl}.PanX*({prog}-0.5),"
                     f" 0.5+{ctrl}.PanY*({prog}-0.5))"
            ),
        },
        pos=(pos[0] + 220, pos[1]),
    )
    return "PhotoXf"


def photo_controls(*, zoom=0.05, size=1.0):
    controls = Ordered(
        {
            "PhotoSize": uc_slider("Photo Size", size, 0.2, 3.0),
            "Zoom": uc_slider_clamped("Zoom Amount", zoom, 0, 0.4),
            "Direction": uc_slider_clamped("Direction (0=In 1=Out)", 0, 0, 1),
            "PanX": uc_slider("Pan X", 0.0, -0.3, 0.3),
            "PanY": uc_slider("Pan Y", 0.0, -0.3, 0.3),
        }
    )
    inputs = {
        "PhotoSize": I(size),
        "Zoom": I(zoom),
        "Direction": I(0),
        "PanX": I(0.0),
        "PanY": I(0.0),
    }
    return controls, inputs


# ------------------------------------------- 42 Logo Sweep Reveal


def add_sweep_reveal(t, logo_xf, *, ctrl="Ctrl", pos=(-600, 0)):
    """光が横切り、その光がロゴを現していく。

    ほかの 6 種はロゴを「出す」（不透明度・拡大・移動）のに対し、これは
    覆いを外して「現す」。画面に何も飛び込んでこないので、本映像の上では
    いちばん邪魔にならない。市販のロゴ素材でも定番の出し方。

    3 枚で組む。
      1. 進行に合わせて動く、柔らかい縁のワイプ（ロゴの見える範囲）
      2. その先端に乗る、細い光の帯
      3. 現れきったロゴ

    ワイプは縦ではなく少し傾ける。水平だと機械的に見える。
    """
    # 1. ワイプ。左の外から右の外まで、少し傾けて通す。
    #    縁をぼかしておかないと、まっすぐな線が横切るだけに見える。
    t.tool(
        "RevealWipe",
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "Type": I(fuid("Gradient")),
            "GradientType": I(fuid("Linear")),
            "Start": I(expr=f"Point(-0.42+1.70*{ctrl}.A0, 0.70)"),
            "End": I(expr=f"Point(-0.10+1.70*{ctrl}.A0, 0.30)"),
            "Gradient": I(
                Raw(
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { 1, 1, 1, 1 },\n"
                    "\t\t\t\t\t\t\t\t\t[1] = { 1, 1, 1, 0 }\n"
                    "\t\t\t\t\t\t\t\t}\n"
                    "\t\t\t\t\t\t\t}"
                )
            ),
        },
        pos=pos,
    )
    # ロゴをワイプのアルファで抜く。Mask は「背景を前景のアルファで抜く」。
    # In にすると出てくる色が前景＝ワイプの白になり、ロゴが消える。
    t.tool(
        "RevealCut",
        "Merge",
        {
            "Background": I(op=logo_xf),
            "Foreground": I(op="RevealWipe"),
            "Operator": I(fuid("Mask")),
        },
        pos=(pos[0] + 120, pos[1]),
    )

    # 2. ワイプの先端に乗る光の帯。ロゴの内側だけに出す。
    t.tool(
        "RevealBand",
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "Type": I(fuid("Gradient")),
            "GradientType": I(fuid("Linear")),
            "Start": I(expr=f"Point(-0.52+1.70*{ctrl}.A0, 0.70)"),
            "End": I(expr=f"Point(0.00+1.70*{ctrl}.A0, 0.30)"),
            "Gradient": I(
                Raw(
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.52] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.70] = { 1.0, 0.94, 0.78, 0.45 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.80] = { 2.2, 2.0, 1.55, 1 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.90] = { 1.0, 0.94, 0.78, 0.35 },\n"
                    "\t\t\t\t\t\t\t\t\t[1] = { 0, 0, 0, 0 }\n"
                    "\t\t\t\t\t\t\t\t}\n"
                    "\t\t\t\t\t\t\t}"
                )
            ),
        },
        pos=(pos[0], pos[1] + 140),
    )
    t.tool(
        "RevealBandCut",
        "Merge",
        {
            "Background": I(op=logo_xf),
            "Foreground": I(op="RevealBand"),
            "Operator": I(fuid("In")),
        },
        pos=(pos[0] + 120, pos[1] + 140),
    )
    t.tool(
        "RevealMix",
        "Merge",
        {
            "Background": I(op="RevealCut"),
            "Foreground": I(op="RevealBandCut"),
            "ApplyMode": I(fuid("Screen")),
            # 通りすぎたら消す。残すとロゴが白飛びしたままになる
            "Blend": I(expr=f"max(0,1-{ctrl}.A0)^0.5"),
        },
        pos=(pos[0] + 240, pos[1]),
    )
    return "RevealMix"


#: クリップの尺で正規化した進行。寄りや光漏れをこれで動かす。
PROG = "(time-comp.RenderStart)/max(1,comp.RenderEnd-comp.RenderStart)"


# ------------------------------- 45/46: ストリート・ディスコ系

def add_neon(t, logo_xf, *, ctrl="Ctrl", pos=(-600, 0)):
    """ロゴのアルファから、暖かいネオンの縁を作る。

    ロゴの PNG にネオンを焼き込んでおく手もあるが、それだと差し替えた
    ロゴには効かない。アルファから作れば、どんなロゴでも同じ質感になる。

    滲みを 2 段にする。近い滲みが管のふくらみ、遠い滲みが空気への
    広がりを作る。1 段だとただのぼけた影にしか見えない。
    """
    r, g, b = NEON_WARM
    t.tool(
        "NeonTint",
        "ColorGain",
        {
            "Input": I(op=logo_xf),
            # 色を乗せるだけ。明るさを足すと、塗りつぶしのロゴでは
            # 滲みが飽和して白い塊になり、ロゴの形が消える。
            "GainRed": I(expr=f"{ctrl}.NeonRed"),
            "GainGreen": I(expr=f"{ctrl}.NeonGreen"),
            "GainBlue": I(expr=f"{ctrl}.NeonBlue"),
        },
        pos=pos,
    )
    t.tool(
        "NeonNear",
        "Glow",
        {"Input": I(op="NeonTint"), "XGlowSize": I(expr="11*(Canvas.Width/1920)"), "Glow": I(0.30),
         "BlendClone": I(1.0)},
        pos=(pos[0] + 110, pos[1]),
    )
    t.tool(
        "NeonFar",
        "Glow",
        {"Input": I(op="NeonTint"), "XGlowSize": I(expr="52*(Canvas.Width/1920)"), "Glow": I(0.40),
         "BlendClone": I(1.0)},
        pos=(pos[0] + 110, pos[1] + 90),
    )
    t.tool(
        "NeonMix",
        "Merge",
        {
            "Background": I(op="NeonFar"),
            "Foreground": I(op="NeonNear"),
            "ApplyMode": I(fuid("Screen")),
        },
        pos=(pos[0] + 230, pos[1] + 45),
    )
    # ごくわずかな明滅。実物のネオン管は完全には安定しない。
    # 大きく振ると故障した看板に見えるので 4% にとどめる。
    t.tool(
        "NeonFlicker",
        "ColorGain",
        {
            "Input": I(op="NeonMix"),
            "GainRed": I(expr=f"(1+0.04*sin(time*0.9)*{ctrl}.Flicker)"),
            "GainGreen": I(expr=f"(1+0.04*sin(time*0.9)*{ctrl}.Flicker)"),
            "GainBlue": I(expr=f"(1+0.04*sin(time*0.9)*{ctrl}.Flicker)"),
        },
        pos=(pos[0] + 340, pos[1] + 45),
    )
    return "NeonFlicker"


def add_grain(t, src, *, ctrl="Ctrl", pos=(-200, 300)):
    """フィルムグレイン。素材の質感をアナログ寄りに寄せる。

    ネオンやグラデーションはデジタルだと帯状の段差が出やすい。
    粒を少し乗せると段差が散って、70 年代の映像に近づく。
    """
    t.tool(
        "GrainNoise",
        "FastNoise",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "Detail": I(10.0),
            "Contrast": I(1.0),
            "XScale": I(0.6),
            "SeetheRate": I(1.0),
            "Seethe": I(expr="time*0.5"),
        },
        pos=pos,
    )
    t.tool(
        "GrainMix",
        "Merge",
        {
            "Background": I(op=src),
            "Foreground": I(op="GrainNoise"),
            "ApplyMode": I(fuid("Overlay")),
            "Blend": I(expr=f"0.18*{ctrl}.Grain"),
        },
        pos=(pos[0] + 130, pos[1] - 150),
    )
    return "GrainMix"


def add_light_leak(t, *, ctrl="Ctrl", pos=(-900, 460)):
    """斜めに流れる虹色の光漏れ。

    フィルムの感光漏れを模したもの。背後に置くと、黒い背景が
    ただの黒でなくなって奥行きが出る。
    """
    t.tool(
        "Leak",
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "Type": I(fuid("Gradient")),
            "GradientType": I(fuid("Linear")),
            "Start": I(expr=f"Point(-0.35+0.9*{PROG}, 1.1)"),
            "End": I(expr=f"Point(0.65+0.9*{PROG}, -0.1)"),
            "Gradient": I(
                Raw(
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { 0, 0, 0, 0 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.18] = { 0.95, 0.30, 0.10, 0.55 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.36] = { 0.95, 0.70, 0.15, 0.75 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.54] = { 0.30, 0.75, 0.55, 0.60 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.72] = { 0.25, 0.35, 0.85, 0.55 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.88] = { 0.55, 0.20, 0.70, 0.35 },\n"
                    "\t\t\t\t\t\t\t\t\t[1] = { 0, 0, 0, 0 }\n"
                    "\t\t\t\t\t\t\t\t}\n"
                    "\t\t\t\t\t\t\t}"
                )
            ),
        },
        pos=pos,
    )
    # 帯のままだと紙を貼ったように見える。強くぼかして光にする
    t.tool(
        "LeakBlur",
        "Blur",
        {"Input": I(op="Leak"), "XBlurSize": I(expr="150*(Canvas.Width/1920)")},
        pos=(pos[0] + 120, pos[1]),
    )
    return "LeakBlur"


def add_disc(t, *, ctrl="Ctrl", pos=(-900, 620)):
    """ロゴの背後に置く、紫の円盤。レコード盤を思わせる地。"""
    ir, ig, ib = DISC_INNER
    mr, mg, mb = DISC_MID
    orr, og, ob = DISC_OUTER
    t.tool(
        "Disc",
        "Background",
        {
            **generator_image_tab(),
            "GlobalOut": I(20000),
            "Type": I(fuid("Gradient")),
            "GradientType": I(fuid("Radial")),
            "Start": I(expr=f"Point(0.5, 0.5)"),
            # 半径。16:9 では画面の半分の高さが 0.281 にあたるので、
            # 盤全体を画面に収めるにはこれを超えられない。0.34 にしたら
            # 上下がはみ出して「盤」に見えなくなった
            "End": I(expr=f"Point(0.5+0.26*{ctrl}.DiscSize, 0.5)"),
            "Gradient": I(
                Raw(
                    "Gradient {\n"
                    "\t\t\t\t\t\t\t\tColors = {\n"
                    "\t\t\t\t\t\t\t\t\t[0] = { %.3f, %.3f, %.3f, 1 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.70] = { %.3f, %.3f, %.3f, 1 },\n"
                    # 0.93 から 0.96 で一気に落として縁を立てる。
                    # なだらかだと「盤」ではなく光の玉に見える
                    "\t\t\t\t\t\t\t\t\t[0.93] = { %.3f, %.3f, %.3f, 1 },\n"
                    "\t\t\t\t\t\t\t\t\t[0.96] = { %.3f, %.3f, %.3f, 1 },\n"
                    "\t\t\t\t\t\t\t\t\t[1] = { 0, 0, 0, 0 }\n"
                    "\t\t\t\t\t\t\t\t}\n"
                    "\t\t\t\t\t\t\t}" % (ir, ig, ib, mr, mg, mb,
                                               orr, og, ob, orr, og, ob)
                )
            ),
        },
        pos=pos,
    )
    return "Disc"


def add_beat_pulse(t, src, *, ctrl="Ctrl", pos=(0, -340)):
    """拍に合わせてロゴがわずかに脈打つ。

    ダンスの映像では曲の拍が明瞭なので、BPM を数値で入れられると
    手でキーを打たずに合わせられる。

    振れ幅は小さく取る。大きく跳ねると、ロゴが踊っているように見えて
    本編より目立ってしまう。拍の立ち上がりだけ速く、あとは緩やかに
    戻す形にすると、叩いた感じが出る。
    """
    # 1 拍あたりのフレーム数
    beat = f"(60/{ctrl}.BPM*24)"
    # 拍の中での位置（0〜1）。
    # 剰余に % は使えない（式ごと無効になって入力が null になる）。
    # Lua の math 名前空間は使えるので、math.floor で自前に割る。
    el = f"(time-comp.RenderStart-{ctrl}.BeatOffset)"
    ph = f"(({el}/{beat})-math.floor({el}/{beat}))"
    # 立ち上がり 12% で 1 まで上がり、残りで戻る
    env = f"iif({ph}<0.12,{ph}/0.12,max(0,1-({ph}-0.12)/0.88)^1.8)"
    # 大きさだけ 2.2% 動かしていたが、45 Logo Neon と並べて輝度を
    # 測ったら振れ幅が 8.2% 対 8.1% で差が無かった。拍を感じさせる
    # つもりが、実質 45 と同じ素材になっていた。
    #
    # 大きさを 6% に上げ、明るさも一緒に脈打たせる。ネオンの素材では
    # 光の強弱のほうが拍として伝わる。
    t.tool(
        "BeatXf",
        "Transform",
        {
            "Input": I(op=src),
            "Size": I(expr=f"1+0.060*{ctrl}.Beat*{env}"),
        },
        pos=pos,
    )
    # ColorGain.Gain には出荷テンプレートに前例がなく、検査が警告した。
    # 今夜すでに同じ警告を握り潰して 40 Cinematic のロゴを消している
    # （Glow.YGlowSize）。素直に従い、前例のある
    # GainRed/GainGreen/GainBlue を同じ値で動かす。
    gain = f"1+0.55*{ctrl}.Beat*{env}"
    t.tool(
        "BeatGlow",
        "ColorGain",
        {
            "Input": I(op="BeatXf"),
            "GainRed": I(expr=gain),
            "GainGreen": I(expr=gain),
            "GainBlue": I(expr=gain),
        },
        pos=(pos[0] + 110, pos[1]),
    )
    return "BeatGlow"


def add_slice_reveal(t, logo_xf, *, ctrl="Ctrl", bands=7, pos=(-600, 0)):
    """ロゴを横に数段へ切り、ずれた状態から揃って像が合う。

    ストリート寄りの出し方。段ごとに別の向きへずらしておき、
    進行につれて 0 へ戻す。段の境目は水平なので、揃ったあとは
    継ぎ目が見えない。

    段は奇数にする。偶数だと中央に境目が来て、ロゴの真ん中が
    割れて見えることがある。

    帯は画面全体ではなく、ロゴの高さに合わせて張る。画面を等分すると
    ロゴが 1〜2 帯に収まってしまい、分割がまったく見えない。
    """
    import math as _m

    rnd = random.Random(90210)
    names = []
    # ロゴの高さの見当。Letterbox で画面高に正規化してあるので、
    # LogoSize がそのまま縦の占有率に近い。少し広めに取って外す。
    span = f"({ctrl}.LogoSize*1.15)"
    for i in range(bands):
        # その段だけを残すマスク。上下の縁をわずかにぼかして継ぎ目を隠す
        mk = f"SliceMask{i}"
        # マスクのツール名は RectangleMask。Rectangle という名前の
        # ツールは Fusion にない（出荷テンプレートにも前例がゼロ）。
        t.tool(
            mk,
            "RectangleMask",
            {
                "Width": I(2.0),
                "Height": I(expr=f"{span}/{bands}"),
                "Center": I(
                    expr=f"Point(0.5, 0.5-{span}/2+{span}*{(i + 0.5) / bands:.5f})"
                ),
                "SoftEdge": I(0.0008),
            },
            pos=(pos[0], pos[1] + 70 * i),
        )
        # 段ごとに別の向き・別の量でずらす
        dx = rnd.uniform(-1, 1)
        dx = (0.10 if dx >= 0 else -0.10) * (0.45 + abs(dx) * 0.55)
        nm = f"Slice{i}"
        t.tool(
            nm,
            "Transform",
            {
                "Input": I(op=logo_xf),
                "Center": I(expr=f"Point(0.5+{dx:.4f}*(1-{ctrl}.A0)^1.6, 0.5)"),
                "MotionBlur": I(1), "Quality": I(4), "ShutterAngle": I(180),
            },
            pos=(pos[0] + 120, pos[1] + 70 * i),
        )
        cut = f"SliceCut{i}"
        t.tool(
            cut,
            "Merge",
            {
                "Background": I(op=nm),
                "Foreground": I(op=mk, src="Mask"),
                "Operator": I(fuid("Mask")),
            },
            pos=(pos[0] + 240, pos[1] + 70 * i),
        )
        names.append(cut)

    below = names[0]
    for i, nm in enumerate(names[1:], start=1):
        mg = f"SliceMrg{i}"
        t.tool(
            mg,
            "Merge",
            {"Background": I(op=below), "Foreground": I(op=nm)},
            pos=(pos[0] + 360, pos[1] + 70 * i),
        )
        below = mg
    return below


# ------------------------------------------- 49 Logo Bug（隅置き）


def add_logo_bug(t, *, ctrl="Ctrl", pos=(-900, 0)):
    """画面の隅に小さく出し続けるロゴ。いわゆるロゴバグ。

    ほかの 12 種はどれも中央に大きく出す。実写に重ねて測ると中央を
    8〜31% 覆うので、本編を流しながらずっと出しておく用途には使えない。
    記録映像で実際にいちばん使うのは、たぶんこの形。

    位置はフレームの隅から一定の余白で決める。ロゴの大きさを変えても
    隅からの距離が変わらないようにしておかないと、使うたびに
    位置を合わせ直すことになる。
    """
    t.tool(
        "Logo",
        "Loader",
        {"Clip1.PNGFormat.PostMultiply": I(1)},
        pos=pos,
        Clips=logo_clip(),
    )
    t.tool(
        "LogoBox",
        "Letterbox",
        {"Input": I(op="Logo"), "UseFrameFormatSettings": I(1),
         "Mode": I(1), "HiQOnly": I(0)},
        pos=(pos[0] + 110, pos[1]),
    )
    # Corner: 0=左上 1=右上 2=左下 3=右下
    # 余白はロゴの大きさに連動させる。大きくすると隅に寄りすぎるため。
    m = f"({ctrl}.Margin+{ctrl}.LogoSize*0.5)"
    cx = (f"iif({ctrl}.Corner<0.5,{m},"
          f"iif({ctrl}.Corner<1.5,1-{m},"
          f"iif({ctrl}.Corner<2.5,{m},1-{m})))")
    cy = f"iif({ctrl}.Corner<1.5,1-{m}*0.5625,{m}*0.5625)"
    t.tool(
        "LogoXf",
        "Transform",
        {
            "Input": I(op="LogoBox"),
            "Center": I(expr=f"Point({cx}+{ctrl}.OffsetX, {cy}+{ctrl}.OffsetY)"),
            "Size": I(expr=f"{ctrl}.LogoSize"),
        },
        pos=(pos[0] + 220, pos[1]),
    )
    # 明るい床の上でも読めるよう、薄く影を敷く
    t.tool(
        "BugShadow",
        "Transform",
        {
            "Input": I(op="LogoBox"),
            "Center": I(
                expr=f"Point({cx}+{ctrl}.OffsetX, {cy}+{ctrl}.OffsetY-0.0035)"
            ),
            "Size": I(expr=f"{ctrl}.LogoSize"),
        },
        pos=(pos[0] + 220, pos[1] + 120),
    )
    t.tool(
        "BugShadowBlur",
        "Blur",
        {"Input": I(op="BugShadow"), "XBlurSize": I(expr="7*(Canvas.Width/1920)")},
        pos=(pos[0] + 330, pos[1] + 120),
    )
    t.tool(
        "BugShadowDark",
        "ColorGain",
        {"Input": I(op="BugShadowBlur"), "GainRed": I(0),
         "GainGreen": I(0), "GainBlue": I(0)},
        pos=(pos[0] + 440, pos[1] + 120),
    )
    return "LogoXf", "BugShadowDark"


def bug_controls(*, size=0.18, margin=0.075, corner=3, shadow=0.45):
    controls = Ordered(
        {
            "LogoSize": uc_slider("Logo Size", size, 0.03, 0.5),
            "Corner": uc_slider_clamped("Corner (0=TL 1=TR 2=BL 3=BR)",
                                        corner, 0, 3),
            "Margin": uc_slider("Margin", margin, 0.0, 0.25),
            "OffsetX": uc_slider("Offset X", 0.0, -0.3, 0.3),
            "OffsetY": uc_slider("Offset Y", 0.0, -0.3, 0.3),
            "Shadow": uc_slider_clamped("Shadow", shadow, 0, 1),
            "Opacity": uc_slider_clamped("Opacity", 0.85, 0, 1),
        }
    )
    inputs = {
        "LogoSize": I(size), "Corner": I(corner), "Margin": I(margin),
        "OffsetX": I(0.0), "OffsetY": I(0.0), "Shadow": I(shadow),
        "Opacity": I(0.85),
    }
    return controls, inputs
