#!/usr/bin/env python3
"""Fusion Title テンプレート (.setting) を生成して Resolve に配置する。

    python3 build.py            # 既定の配置先に書き出す
    python3 build.py --out DIR  # 任意のディレクトリに書き出す

配置先（既定）:
  ~/Library/Application Support/Blackmagic Design/DaVinci Resolve/
      Fusion/Templates/Edit/Titles/Elegant Dance/
"""

from __future__ import annotations

import argparse
from pathlib import Path

from engine import I, Ordered, Template, ctrl_tool, uc_label, uc_slider
from parts import (
    SOFT_GOLD,
    WARM_WHITE,
    add_canvas,
    add_laurel_pair,
    add_output,
    add_two_line_text,
    expose_text_controls,
    ornament_controls,
    stack,
)

DEFAULT_OUT = (
    Path.home()
    / "Library/Application Support/Blackmagic Design/DaVinci Resolve"
    / "Fusion/Templates/Edit/Titles/Elegant Dance"
)


def _headers(*pairs):
    """見出し (LabelControl) の UserControl と初期値をまとめて作る。"""
    controls, inputs = Ordered(), {}
    for key, label, count in pairs:
        controls[key] = uc_label(label, count)
        inputs[key] = I(1)
    return controls, inputs


def expose_layout_and_anim(t, ctrl="Ctrl", out="OutXf"):
    t.expose(ctrl, "HdrLayout", "Layout")
    t.expose(out, "Center", "Position")
    t.expose(out, "Size", "Scale")
    t.expose(ctrl, "HdrAnim", "Animation")
    t.expose(ctrl, "InEnable", "In Animation", default=1)
    t.expose(ctrl, "InPct", "In Duration (%)", default=25)
    t.expose(ctrl, "OutEnable", "Out Animation", default=1)
    t.expose(ctrl, "OutPct", "Out Duration (%)", default=25)


def expose_ornament(t, ctrl="Ctrl", label="Ornament"):
    t.expose(ctrl, "HdrOrn", label)
    t.expose(ctrl, "OrnOpacity", "Ornament Opacity", default=1)
    t.expose(ctrl, "OrnSpread", "Ornament Spread", default=0.235)
    t.expose(ctrl, "OrnScale", "Ornament Scale", default=1)
    t.expose(ctrl, "OrnRed", "Ornament Color", group=21, default=SOFT_GOLD[0])
    t.expose(ctrl, "OrnGreen", group=21, default=SOFT_GOLD[1])
    t.expose(ctrl, "OrnBlue", group=21, default=SOFT_GOLD[2])


# ------------------------------------------------------------- 01 Laurel


def laurel_large() -> tuple[str, str]:
    t = Template("ElegantLaurel")

    orn_c, orn_i = ornament_controls()
    hdr_c, hdr_i = _headers(
        ("HdrText", "Text", 13),
        ("HdrOrn", "Ornament", 6),
        ("HdrLayout", "Layout", 2),
        ("HdrAnim", "Animation", 4),
    )
    orn_c.update(hdr_c)
    orn_i.update(hdr_i)
    t.add("Ctrl", ctrl_tool(orn_c, orn_i))

    add_canvas(t)
    main_xf, script_xf = add_two_line_text(t, color=WARM_WHITE)
    orn = add_laurel_pair(t, y=0.468)

    top = stack(
        t,
        [
            (main_xf, "Ctrl.E0"),
            (script_xf, "Ctrl.E1"),
            (orn, "Ctrl.E2*Ctrl.OrnOpacity"),
        ],
    )
    add_output(t, top)

    expose_text_controls(t, "Ctrl")
    expose_ornament(t)
    expose_layout_and_anim(t)
    return "01 Laurel", t.render()


BUILDERS = [laurel_large]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    for build in BUILDERS:
        name, text = build()
        path = args.out / f"{name}.setting"
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
