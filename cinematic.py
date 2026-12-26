"""シネマ系タイトル（Fusion Titles）。

過去プロジェクトでは mTitle Cinematic 2 を 4 種類使っていたのに対し、
こちらのタイトルは 01〜05 がすべてボタニカル系で、字面だけで見せる型が
1 本もなかった。

ボタニカル系との違い
--------------------
* 装飾を使わない。効かせるのは書体とトラッキングと間だけ
* オールキャップスのセリフ体をトラッキング広めで組む
* 出るのは不透明度と、ごく小さな寄りだけ。寄りは In のあいだで止める。
  止まったあとも動き続けると、記録映像の上では落ち着かない
* ヘアラインは中央から左右へ伸ばす。文字を囲わず、下に敷くだけ
"""

from __future__ import annotations

from engine import I, Ordered, uc_check, uc_slider, uc_slider_clamped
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

SAMPLE_TITLE = "THE DANCE PARTY"
SAMPLE_SUB = "2026.12.19   GRAND HALL"


def cine_controls(*, tracking=2.6, scale_in=1.03, bars_h=0.0,
                  color=SOFT_GOLD):
    r, g, b = color
    controls = Ordered(
        {
            "Tracking": uc_slider("Tracking", tracking, 0.8, 6.0),
            "ScaleIn": uc_slider("Scale In", scale_in, 1.0, 1.15),
            "RuleWidth": uc_slider("Rule Width", 0.26, 0.0, 0.7),
            "BarHeight": uc_slider_clamped("Letterbox Bars", bars_h, 0, 0.14),
            "AccentRed": uc_slider_clamped("Rule Color", r, 0, 1),
            "AccentGreen": uc_slider_clamped("", g, 0, 1),
            "AccentBlue": uc_slider_clamped("", b, 0, 1),
            "ShowRule": uc_check("Show Rule", 1),
        }
    )
    inputs = {
        "Tracking": I(tracking),
        "ScaleIn": I(scale_in),
        "RuleWidth": I(0.26),
        "BarHeight": I(bars_h),
        "AccentRed": I(r),
        "AccentGreen": I(g),
        "AccentBlue": I(b),
        "ShowRule": I(1),
    }
    return controls, inputs


def _accent(ctrl):
    return {
        "Red": I(expr=f"{ctrl}.AccentRed"),
        "Green": I(expr=f"{ctrl}.AccentGreen"),
        "Blue": I(expr=f"{ctrl}.AccentBlue"),
        "Alpha": I(1),
    }


def add_cine_text(t, *, ctrl="Ctrl", title=SAMPLE_TITLE, sub=SAMPLE_SUB,
                  title_size=0.072, sub_size=0.024,
                  title_y=0.545, sub_y=0.415, pos=(-1200, 0)):
    """主題（大・トラッキング広め）と副題（小）。"""
    r, g, b = WARM_WHITE
    for nm, body, size, ypos, stage, track, off in (
        ("CineTitle", title, title_size, title_y, 0, 1.0, 0),
        ("CineSub", sub, sub_size, sub_y, 1, 1.45, 120),
    ):
        t.tool(
            nm,
            "TextPlus",
            {
                **generator_image_tab(),
                "StyledText": I(body),
                "Font": I(font("serif")[0]),
                "Style": I("Regular"),
                "Size": I(size),
                "CharacterSpacingClone": I(expr=f"{ctrl}.Tracking*{track}"),
                "Red1": I(r), "Green1": I(g), "Blue1": I(b),
                "Alpha1": I(expr=f"{ctrl}.A{stage}*{ctrl}.B{stage}"),
                **text_shadow(),
                "Center": I(expr=f"Point(0.5, {ypos})"),
            },
            pos=(pos[0], pos[1] + off),
        )
    # 寄りは In のあいだだけ。止まったら完全に静止させる
    t.tool(
        "CineStack",
        "Merge",
        {"Background": I(op="CineTitle"), "Foreground": I(op="CineSub")},
        pos=(pos[0] + 130, pos[1]),
    )
    t.tool(
        "CineXf",
        "Transform",
        {
            "Input": I(op="CineStack"),
            "Size": I(expr=f"1+({ctrl}.ScaleIn-1)*(1-{ctrl}.A0)"),
        },
        pos=(pos[0] + 240, pos[1]),
    )
    return "CineXf"


def add_cine_rule(t, *, ctrl="Ctrl", y=0.487, stage=2, thick=0.0019,
                  pos=(-1200, 320)):
    """文字の下に、中央から左右へ伸びるヘアライン。"""
    g = f"{ctrl}.A{stage}"
    t.tool(
        "CineRule",
        "sRectangle",
        {
            "Width": I(expr=f"{ctrl}.RuleWidth*{g}"),
            "Height": I(thick),
            "Translate.X": I(0.0),
            "Translate.Y": I((y - 0.5) / ASPECT),
            "Solid": I(1),
            "AllowCombining": I(0),
            **_accent(ctrl),
        },
        pos=pos,
    )
    return render_shapes(t, ["CineRule"], name="CineRuleRender",
                         merge="CineRuleShapes", pos=(pos[0] + 130, pos[1]))


def add_cine_bars(t, *, ctrl="Ctrl", stage=0, pos=(-1200, 480)):
    """上下の黒帯。既定は高さ 0 で見えない。

    シネスコ風にしたいときだけ上げる。常用すると実写の構図を
    切ってしまうので、既定では入れない。
    """
    names = []
    for nm, sign in (("BarT", 1), ("BarB", -1)):
        t.tool(
            nm,
            "sRectangle",
            {
                "Width": I(1.2),
                "Height": I(expr=f"{ctrl}.BarHeight*2"),
                "Translate.X": I(0.0),
                "Translate.Y": I(
                    expr=f"{sign}*(0.5/{ctrl}.FrameAspect+{ctrl}.BarHeight"
                         f"-{ctrl}.BarHeight*{ctrl}.A{stage})"
                ),
                "Solid": I(1),
                "AllowCombining": I(0),
                "Red": I(0), "Green": I(0), "Blue": I(0), "Alpha": I(1),
            },
            pos=(pos[0], pos[1] + 60 * sign),
        )
        names.append(nm)
    return render_shapes(t, names, name="CineBarRender",
                         merge="CineBarShapes", pos=(pos[0] + 130, pos[1]))


def expose_cine(t, ctrl="Ctrl", *, bars=False, tracking=2.6,
                scale_in=1.03, rule_width=0.26, bars_h=0.09,
                in_pct=28, out_pct=20):
    t.expose(ctrl, "HdrText", "Title")
    t.expose("CineTitle", "StyledText", "Title")
    t.expose("CineTitle", "Font", "Font", group=11)
    t.expose("CineTitle", "Style", group=11)
    t.expose("CineTitle", "Size", "Title Size")
    t.expose("CineSub", "StyledText", "Subtitle")
    t.expose("CineSub", "Size", "Subtitle Size")
    t.expose(ctrl, "Tracking", "Tracking", default=tracking)
    t.expose("CineTitle", "Red1", "Text Color", group=13)
    t.expose("CineTitle", "Green1", group=13)
    t.expose("CineTitle", "Blue1", group=13)
    t.expose(ctrl, "HdrOrn", "Look")
    t.expose(ctrl, "ScaleIn", "Scale In", default=scale_in)
    t.expose(ctrl, "ShowRule", "Show Rule", default=1)
    t.expose(ctrl, "RuleWidth", "Rule Width", default=rule_width)
    if bars:
        t.expose(ctrl, "BarHeight", "Letterbox Bars", default=bars_h)
    t.expose(ctrl, "AccentRed", "Rule Color", group=51, default=SOFT_GOLD[0])
    t.expose(ctrl, "AccentGreen", group=51, default=SOFT_GOLD[1])
    t.expose(ctrl, "AccentBlue", group=51, default=SOFT_GOLD[2])
    t.expose(ctrl, "HdrAnim", "Animation")
    t.expose(ctrl, "InEnable", "In Animation", default=1)
    t.expose(ctrl, "InPct", "In Duration (%)", default=in_pct)
    t.expose(ctrl, "OutEnable", "Out Animation", default=1)
    t.expose(ctrl, "OutPct", "Out Duration (%)", default=out_pct)


def finish_cine(t, layers, *, bars=False, **kw):
    add_canvas(t)
    add_output(t, stack(t, layers))
    expose_cine(t, bars=bars, **kw)


SAMPLE_STUDIO = "ARTHUR MURRAY"
SAMPLE_CTA = "体験レッスン受付中"
SAMPLE_CONTACT = "arthurmurraytokyo.com   03-0000-0000"


def add_contact_text(t, *, ctrl="Ctrl", studio=SAMPLE_STUDIO,
                     cta=SAMPLE_CTA, contact=SAMPLE_CONTACT,
                     pos=(-1200, 0)):
    """3 行。教室名（大）、誘い文句（中・日本語）、連絡先（小）。

    70〜72 は 2 行しか入らず、連絡先を入れる型が無かった。教室の PV は
    最後に必ず連絡先が要るので、そこだけ別の素材を使うことになっていた。

    誘い文句は日本語になることが多いので、ここだけ明朝にする。
    セリフ体のままだと日本語が出ない。
    """
    r, g, b = WARM_WHITE
    rows = (
        ("ContactStudio", studio, 0.062, 0.600, 0, 1.0, font("serif"), 0),
        ("ContactCta", cta, 0.026, 0.480, 1, 1.15, font("jp"), 120),
        # 連絡先は実機で見たら小さすぎて読めなかった。PV を見た人が
        # 問い合わせるための行なので、読めないと意味がない
        ("ContactInfo", contact, 0.025, 0.390, 2, 1.20, font("serif"), 240),
    )
    for nm, body, size, ypos, stage, track, fnt, off in rows:
        t.tool(
            nm,
            "TextPlus",
            {
                **generator_image_tab(),
                "StyledText": I(body),
                "Font": I(fnt[0]),
                "Style": I(fnt[1]),
                "Size": I(size),
                "CharacterSpacingClone": I(expr=f"{ctrl}.Tracking*{track}"),
                "Red1": I(r), "Green1": I(g), "Blue1": I(b),
                "Alpha1": I(expr=f"{ctrl}.A{stage}*{ctrl}.B{stage}"),
                **text_shadow(),
                "Center": I(expr=f"Point(0.5, {ypos})"),
            },
            pos=(pos[0], pos[1] + off),
        )
    t.tool(
        "ContactStack1",
        "Merge",
        {"Background": I(op="ContactStudio"), "Foreground": I(op="ContactCta")},
        pos=(pos[0] + 130, pos[1]),
    )
    t.tool(
        "ContactStack2",
        "Merge",
        {"Background": I(op="ContactStack1"),
         "Foreground": I(op="ContactInfo")},
        pos=(pos[0] + 240, pos[1]),
    )
    t.tool(
        "ContactXf",
        "Transform",
        {
            "Input": I(op="ContactStack2"),
            "Size": I(expr=f"1+({ctrl}.ScaleIn-1)*(1-{ctrl}.A0)"),
        },
        pos=(pos[0] + 350, pos[1]),
    )
    return "ContactXf"
