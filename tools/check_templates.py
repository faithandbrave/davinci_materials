#!/usr/bin/env python3
"""生成した .setting を、Resolve に入れる前に検査する。

Resolve は誤った指定に対して親切ではない。ログに 1 行残して落ちるか、
何も言わずに固まる。原因の切り分けには毎回 Resolve の再起動が要るので、
入れる前に弾けるものは弾いておきたい。

判定の基準は「出荷テンプレートに前例があるか」にする。Fusion の入力名は
公開された一覧がなく、ツールごとに癖がある（sPolygon は Center、
sRectangle は Translate.X というように)。出荷テンプレート 400 本あまりが
事実上の仕様書になる。

    python3 tools/check_templates.py [検査するディレクトリ]
"""
import collections
import glob
import os
import re
import subprocess
import sys
import tempfile
import zipfile

SHIPPED = ("/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents"
           "/Resources/Fusion/Templates/Templates.drfx")

# ツールの開始行。ctor は小文字始まりもある（sPolygon, sMerge など）
TOOL_RE = re.compile(r'^(\t+)([A-Za-z0-9_]+) = ([A-Za-z][A-Za-z0-9_]*) \{\s*$')
INPUT_RE = re.compile(r'^(\t+)\[?"?([A-Za-z0-9_.]+)"?\]? = Input \{')
INPUTS_RE = re.compile(r'^(\t+)Inputs = \{')
UC_RE = re.compile(r'^(\t+)UserControls = ordered\(\) \{')
UCNAME_RE = re.compile(r'^(\t+)\[?"?([A-Za-z0-9_.]+)"?\]? = (?:ordered\(\) )?\{')
#: ツールではなく値の入れ物。ツール定義と同じ形をしているので除く。
NOT_TOOLS = {"Input", "InstanceInput", "OperatorInfo", "Point", "FuID",
             "Gradient", "Clip", "ordered"}

#: 連番の入力（sMerge の Input1, Input2 ...）は 1 つにまとめて数える。
#: 何本つなげるかは使う側の自由で、前例の本数とは関係がない。
SERIAL_RE = re.compile(r"^(Input|Foreground|Background)\d+$")

#: 形が同じツールは入力も共通なので、語彙をまとめて見る。
#: 出荷テンプレートは sPolygon をほとんど使っておらず、単体で見ると
#: 正しい入力まで「前例なし」になってしまう。
FAMILIES = {
    "sPolygon": "shape", "sEllipse": "shape", "sRectangle": "shape",
    "sStar": "shape", "sNGon": "shape", "sText": "shape",
    # Glow と SoftGlow をまとめようとしたが、まとめた結果
    # Glow.YGlowSize の警告が消え、実際にそれでツールが出力しなくなった。
    # 名前が似ていても入力は別。まとめてはいけない。
}

#: どの道具にもある共通の入力。個別の前例を求めない。
COMMON = {
    "Input", "Blend", "Comments", "EffectMask", "ApplyMaskInverted",
    "MultiplyByMask", "Red", "Green", "Blue", "Alpha", "Opacity",
    "AllowCombining", "Solid", "Angle", "Size", "Center", "ZRotation",
    "Translate.X", "Translate.Y", "Pivot.X", "Pivot.Y",
    "WriteStart", "WriteEnd", "WriteLength", "WritePosition",
    "StartRenderScripts", "EndRenderScripts", "FrameRenderScriptNest",
    "CommentsNest", "SettingsNest",
}


def normalise(key):
    """連番を 1 つにまとめる。"""
    m = SERIAL_RE.match(key)
    return m.group(1) if m else key


def scan(path):
    """ファイルから (使っている入力, 自分で宣言した入力) を取り出す。

    Inputs ブロックの字下げを覚えておいて、その 1 段内側の行だけを
    入力として数える。Input の中に入れ子になった行を拾うと、
    "Input" というツールがあることになってしまう。
    """
    found = collections.defaultdict(set)
    declared = collections.defaultdict(set)   # そのツールが自分で宣言した入力
    stack = []          # (字下げ, ツール名)
    inputs_at = None    # Inputs ブロックの字下げ
    uc_at = None        # UserControls ブロックの字下げ
    for line in open(path, encoding="utf-8", errors="ignore"):
        # 入力の行を先に見る。`Polyline = Input {` はツール定義と同じ形を
        # しているので、ツールの判定を先にすると入れ子を誤認して、
        # そこから先の入力を 1 つも拾えなくなる。
        m = INPUT_RE.match(line)
        if m and stack and inputs_at is not None \
                and len(m.group(1)) == inputs_at + 1:
            found[stack[-1][1]].add(m.group(2))
            continue
        m = UC_RE.match(line)
        if m and stack:
            uc_at = len(m.group(1))
            inputs_at = None
            continue
        if uc_at is not None and stack:
            m = UCNAME_RE.match(line)
            if m and len(m.group(1)) == uc_at + 1:
                declared[stack[-1][1]].add(m.group(2))
                continue
        m = INPUTS_RE.match(line)
        if m and stack:
            inputs_at = len(m.group(1))
            uc_at = None
            continue
        m = TOOL_RE.match(line)
        if m and m.group(3) not in NOT_TOOLS:
            depth = len(m.group(1))
            while stack and stack[-1][0] >= depth:
                stack.pop()
            stack.append((depth, m.group(3)))
            inputs_at = None
            uc_at = None
    return found, declared


def shipped_vocabulary():
    """出荷テンプレートを展開して、ツールごとの入力名を集める。"""
    if not os.path.exists(SHIPPED):
        sys.exit(f"出荷テンプレートが見つからない: {SHIPPED}")
    vocab = collections.defaultdict(set)
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(SHIPPED) as z:
            z.extractall(tmp)
        for p in glob.glob(f"{tmp}/**/*.setting", recursive=True):
            used, _dec = scan(p)
            for tool, keys in used.items():
                vocab[tool] |= {normalise(k) for k in keys}
    return vocab


# EffectMask に画像をつなぐのは正当（MaskChannel で使うチャンネルを選べる）。
# 一度ここで弾こうとしたが、動いている箇所まで引っかかるのでやめた。
# 以下は切り分けに使えるよう残してある。
MASK_TOOLS = ("Rectangle", "Ellipse", "Polygon", "BSpline", "Bitmap",
              "Triangle", "Wand", "RectangleMask", "EllipseMask")
MASKCONN_RE = re.compile(r'^\t+EffectMask = Input \{')
SOURCEOP_RE = re.compile(r'^\t+SourceOp = "([^"]+)"')
SOURCE_RE = re.compile(r'^\t+Source = "([^"]+)"')


def mask_connections(path):
    """EffectMask につないでいる相手を (名前, つないだ出力) で返す。

    `Source = "Mask"` につないでいるならマスクなので問題ない。
    `Output` につないでいると、Fusion は黙って無視する。
    """
    out, pending, cur = [], False, None
    for line in open(path, encoding="utf-8", errors="ignore"):
        if MASKCONN_RE.match(line):
            pending, cur = True, None
            continue
        if pending:
            m = SOURCEOP_RE.match(line)
            if m:
                cur = m.group(1)
                continue
            m = SOURCE_RE.match(line)
            if m:
                out.append((cur, m.group(1)))
                pending, cur = False, None
                continue
            if "}" in line:
                if cur:
                    out.append((cur, "Output"))
                pending, cur = False, None
    return out


EXPR_RE = re.compile(r'^\t+Expression = "(.*)"\s*$')

#: Fusion の式が受け付けない書き方。どれも入力ごと無効になり、
#: エラーは出ずにツールが描かれなくなるだけなので気づきにくい。
#: この 2 つは実測で確かめた。`0.415--0.415` を含む罫線だけが描かれず、
#: 同じテンプレートの `0.085+(0.915-0.085)*...` を使う文字は出ていた。
#: `(+0.085...` に変えたら今度は全部消えた。
#: 一方 `+-` は動いている式（シャボン玉）で使われているので入れない。
BAD_EXPR = (
    ("--", "二重の負号"),
    ("(+", "単項プラス"),
)


def bad_expressions(path):
    """怪しい式を (式, 理由) で返す。"""
    out = []
    for line in open(path, encoding="utf-8", errors="ignore"):
        m = EXPR_RE.match(line)
        if not m:
            continue
        e = m.group(1).replace(" ", "")
        for token, why in BAD_EXPR:
            if token in e:
                out.append((m.group(1), why))
                break
    return out


def main(target):
    vocab = shipped_vocabulary()
    print(f"出荷テンプレートから {len(vocab)} 種のツールを把握した")
    files = sorted(glob.glob(f"{target}/**/*.setting", recursive=True))
    if not files:
        sys.exit(f"検査対象がない: {target}")
    problems = 0
    for p in files:
        rows = []
        used, declared = scan(p)
        for tool, keys in sorted(used.items()):
            fam = FAMILIES.get(tool)
            if tool not in vocab and not fam:
                rows.append(f"  ツールに前例がない: {tool}")
                continue
            allowed = set(vocab.get(tool, ()))
            if fam:
                for other, f in FAMILIES.items():
                    if f == fam:
                        allowed |= vocab.get(other, set())
            # そのツールが UserControls で自分から足した入力は正当
            allowed |= declared.get(tool, set())
            allowed |= COMMON
            for k in sorted({normalise(x) for x in keys} - allowed):
                # 形式ごとの入力（Clip1.PNGFormat.* など）は出荷側に
                # 揃っていないことがあるので数えない
                if "." in k and k.split(".")[0] not in ("Translate", "Pivot"):
                    continue
                rows.append(f"  {tool}.{k} に前例がない")
        for expr, why in bad_expressions(p):
            rows.append(f"  式に{why}がある: {expr}")
        if rows:
            problems += len(rows)
            print(f"\n{os.path.basename(p)}")
            print("\n".join(rows))
    print(f"\n{len(files)} 本を検査して、前例のない指定 {problems} 件")
    return 1 if problems else 0


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
        "~/Library/Application Support/Blackmagic Design/DaVinci Resolve"
        "/Fusion/Templates/Edit")
    sys.exit(main(d))
