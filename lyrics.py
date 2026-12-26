"""キネティックタイポ（Fusion Titles）。

歌詞やひとことを、文字が順に現れる形で出す。過去のプロジェクトでは
mMusic Video Typography をダンスの PV で使っていた。

文字単位のアニメーションは `StyledTextFollower` で作る。TextPlus の
`StyledText` を Follower につなぐと、Follower が文字ごとに時間をずらして
変形や不透明度をかけてくれる。

ほかのテンプレートと違い、ここだけは尺で正規化しない。Follower の
アニメーションは `BezierSpline` のキーフレーム（0〜10 フレーム）で、
それを文字ごとにずらす仕組みになっている。歌詞では「1 文字あたりの
速さ」が一定であるほうが自然なので、これは都合がよい。クリップを
伸ばしても、文字が出る速さは変わらず、出きったあと長く残るだけになる。
"""

from __future__ import annotations

from engine import I, Node, Ordered, uc_slider, uc_slider_clamped
from fusionfmt import Table
from parts import (
    WARM_WHITE,
    font,
    text_shadow,
    add_canvas,
    add_output,
    generator_image_tab,
    stack,
)

SAMPLE_LYRIC = "SHALL WE DANCE"


def styled_text(value: str) -> Node:
    """TextPlus / Follower が受け取る文字列の形。

    ただの文字列ではなく `StyledText { Array = { }, Value = "..." }`
    という入れ物で渡す。
    """
    return Node("StyledText", Ordered({"Array": Ordered(), "Value": value}))


def ramp_spline(t, name, a=0.0, b=1.0, frames=10):
    """0 から frames までで a から b へ動く BezierSpline。

    Follower はこの曲線を文字ごとにずらして適用する。
    両端を Linear にしておくと、文字が出る速さが揃う。
    """
    t.add(
        name,
        Node(
            "BezierSpline",
            {
                "SplineColor": {"Red": 179, "Green": 28, "Blue": 244},
                "CtrlWZoom": False,
                "NameSet": True,
                "KeyFrames": {
                    0: Table([a], Flags={"Linear": True}),
                    frames: Table([b], Flags={"Linear": True}),
                },
            },
        ),
    )
    return name


def lyric_controls(*, size=0.080, delay=1.4, tracking=1.08):
    controls = Ordered(
        {
            "Delay": uc_slider("Character Delay", delay, 0.2, 6.0),
            "Tracking": uc_slider("Tracking", tracking, 0.8, 3.0),
            "Rise": uc_slider_clamped("Rise", 1.0, 0, 2),
        }
    )
    inputs = {"Delay": I(delay), "Tracking": I(tracking), "Rise": I(1.0)}
    return controls, inputs


def add_lyric_text(t, *, ctrl="Ctrl", text=SAMPLE_LYRIC, size=0.080,
                   y=0.5, pos=(-900, 0)):
    """文字が順に現れる 1 行。

    文字の中身は TextPlus ではなく Follower のほうに持たせる。
    TextPlus の StyledText を Follower につなぐと、Follower が
    文字ごとに時間をずらして不透明度と位置をかけてくれる。
    """
    r, g, b = WARM_WHITE
    op = ramp_spline(t, "LyricOpacity", 0.0, 1.0, 9)
    t.tool(
        "LyricFollower",
        "StyledTextFollower",
        {
            "Text": I(styled_text(text)),
            # 1 文字ずつ遅らせる。大きいほど 1 文字ずつ流れて見える
            "Delay": I(expr=f"{ctrl}.Delay"),
            # 0 は左から。歌詞は読む順に出したい
            "Order": I(0),
            "Transform1": I(1),
            "Opacity1": I(op=op, src="Value"),
        },
        pos=pos,
    )
    t.tool(
        "LyricText",
        "TextPlus",
        {
            **generator_image_tab(),
            "StyledText": I(op="LyricFollower", src="StyledText"),
            "Font": I(font("serif")[0]),
            "Style": I("Regular"),
            "Size": I(size),
            "CharacterSpacingClone": I(expr=f"{ctrl}.Tracking"),
            "Red1": I(r), "Green1": I(g), "Blue1": I(b),
            **text_shadow(),
            "Center": I(expr=f"Point(0.5, {y})"),
        },
        pos=(pos[0] + 140, pos[1]),
    )
    # 出るときだけ、ごく短く下から。止まったら完全に静止させる
    t.tool(
        "LyricXf",
        "Transform",
        {
            "Input": I(op="LyricText"),
            "Center": I(
                expr=f"Point(0.5, 0.5-0.012*{ctrl}.Rise*(1-{ctrl}.A0))"
            ),
        },
        pos=(pos[0] + 260, pos[1]),
    )
    return "LyricXf"


def expose_lyric(t, ctrl="Ctrl"):
    t.expose(ctrl, "HdrText", "Lyric")
    t.expose("LyricFollower", "Text", "Text")
    t.expose("LyricText", "Font", "Font", group=11)
    t.expose("LyricText", "Style", group=11)
    t.expose("LyricText", "Size", "Size")
    t.expose(ctrl, "Tracking", "Tracking", default=1.08)
    t.expose("LyricText", "Red1", "Text Color", group=13)
    t.expose("LyricText", "Green1", group=13)
    t.expose("LyricText", "Blue1", group=13)
    t.expose(ctrl, "HdrOrn", "Motion")
    t.expose(ctrl, "Delay", "Character Delay", default=1.4)
    t.expose(ctrl, "Rise", "Rise", default=1.0)
    t.expose(ctrl, "HdrAnim", "Animation")
    t.expose(ctrl, "InEnable", "In Animation", default=1)
    t.expose(ctrl, "InPct", "In Duration (%)", default=20)
    t.expose(ctrl, "OutEnable", "Out Animation", default=1)
    t.expose(ctrl, "OutPct", "Out Duration (%)", default=16)


def finish_lyric(t, layers):
    add_canvas(t)
    add_output(t, stack(t, layers))
    expose_lyric(t)
