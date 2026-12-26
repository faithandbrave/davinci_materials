#!/usr/bin/env python3
"""配布する .drfx が、買った人の手元で成立しているかを見る。

テンプレートを作る側では動いていても、配る形で欠けがあると
相手の手元で初めて壊れる。中身だけを頼りに次を確かめる。

  * 置き場所ごとのテンプレート数
  * すべてに Resolve の一覧用サムネイルが付いているか
  * ロゴが参照する仮画像が、参照するパスに実在するか
  * 使い方が入っているか
  * 外部への絶対パスが残っていないか（手元でしか開けない参照）

    python3 tools/check_package.py [dist/Elegant Dance.drfx]
"""
import os
import re
import sys
import zipfile

ABS_RE = re.compile(rb'Filename = "(/[^"]+)"')


def main(path):
    if not os.path.exists(path):
        sys.exit(f"ない: {path}")
    bad = 0
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        settings = [n for n in names if n.endswith(".setting")]
        by_kind = {}
        for n in settings:
            parts = n.split("/")
            if len(parts) > 1:
                by_kind[parts[1]] = by_kind.get(parts[1], 0) + 1
        print(f"{os.path.basename(path)}  "
              f"{os.path.getsize(path) / 1024:.0f} KiB")
        for k, v in sorted(by_kind.items()):
            print(f"  {k}: {v} 本")

        # サムネイル
        missing = [n for n in settings
                   if n[:-len(".setting")] + ".wide.png" not in names]
        if missing:
            bad += len(missing)
            print(f"  ⚠ サムネイルがない: {len(missing)} 本")
            for n in missing[:5]:
                print(f"      {os.path.basename(n)}")
        else:
            print(f"  サムネイル: 全 {len(settings)} 本に付いている")

        # 仮画像の参照が実在するか
        refs = set()
        for n in settings:
            body = z.read(n)
            for m in re.finditer(rb'Filename = "setting:/([^"]+)"', body):
                rel = m.group(1).decode().replace("\\", "/")
                refs.add((os.path.dirname(n) + "/" + rel, os.path.basename(n)))
        lost = [(p, s) for p, s in refs if p not in names]
        if lost:
            bad += len(lost)
            print(f"  ⚠ 参照先がない画像: {len(lost)} 件")
            for p, s in lost[:5]:
                print(f"      {s} → {p}")
        elif refs:
            print(f"  同梱画像の参照: {len(refs)} 件すべて実在")

        # 手元でしか開けない絶対パス
        abs_refs = []
        for n in settings:
            for m in ABS_RE.finditer(z.read(n)):
                abs_refs.append((os.path.basename(n), m.group(1).decode()))
        if abs_refs:
            bad += len(abs_refs)
            print(f"  ⚠ 絶対パスが残っている: {len(abs_refs)} 件"
                  "（相手の手元では開けない）")
            for s, p in abs_refs[:5]:
                print(f"      {s} → {p}")
        else:
            print("  絶対パス: なし")

        # 使い方
        guides = [n for n in names if n.endswith(".md")]
        if guides:
            print(f"  使い方: {', '.join(os.path.basename(g) for g in guides)}")
        else:
            bad += 1
            print("  ⚠ 使い方が入っていない")

    print(f"\n気になるもの {bad} 件")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1
                  else "dist/Elegant Dance.drfx"))
