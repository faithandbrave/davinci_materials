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

#: 前例はないが、Resolve の API で実在を確かめたもの。
#: 出荷テンプレートは公開側（InstanceInput の Source）でしか使っていない、
#: あるいはそのツール自体をほとんど使っていないために前例が出ない。
VERIFIED = {
    # TextPlus に CharacterSpacing と CharacterSpacingClone は両方ある。
    # Clone に書くと CharacterSpacing にも反映される
    ("TextPlus", "CharacterSpacingClone"),
    ("Glow", "BlendClone"),
    ("Glow", "BlueScale"),
    ("Glow", "GreenScale"),
    ("FastNoise", "Color2Alpha"),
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
    # 剰余演算子も受け付けない。47 Logo Beat の拍がこれで効かなかった。
    # Lua の math は使えるので x/n-math.floor(x/n) と書く。
    ("%", "剰余演算子"),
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


INSTIN_RE = re.compile(r'^(\t+)(\w+) = InstanceInput \{')
FIELD_RE = re.compile(r'^\t+(\w+) = (.+?),?\s*$')
LABEL_RE = re.compile(r'^\t+(\w+) = \{')
NUMIN_RE = re.compile(r'LBLC_NumInputs = (\d+)')
CTRLREF_RE = re.compile(r'Ctrl\.([A-Za-z_]\w*)')


def instance_inputs(path):
    """グループが Inspector に出している入力を順に返す。

    (SourceOp, Source, Default) の並び。見出し（LabelControl）も
    SourceOp が Ctrl で Source が Hdr… として現れる。
    """
    out, cur = [], None
    for line in open(path, encoding="utf-8", errors="ignore"):
        if INSTIN_RE.match(line):
            cur = {}
            continue
        if cur is not None:
            m = FIELD_RE.match(line)
            if m and m.group(1) in ("SourceOp", "Source", "Default"):
                cur[m.group(1)] = m.group(2).strip().strip('"')
                continue
            if "}" in line:
                if cur.get("Source"):
                    out.append(cur)
                cur = None
    return out


def label_counts(path):
    """見出しの名前と、そこに宣言されている本数を返す。"""
    out, cur = {}, None
    for line in open(path, encoding="utf-8", errors="ignore"):
        m = LABEL_RE.match(line)
        if m and m.group(1).startswith("Hdr"):
            cur = m.group(1)
            continue
        if cur:
            m = NUMIN_RE.search(line)
            if m:
                out[cur] = int(m.group(1))
                cur = None
    return out


def input_values(path):
    """Ctrl ツールの Input 値と UserControl の既定値を拾う。"""
    vals, defaults = {}, {}
    in_ctrl = False
    pending = None
    uc = None
    for line in open(path, encoding="utf-8", errors="ignore"):
        if re.match(r'^\t+Ctrl = \w+ \{', line):
            in_ctrl = True
        elif in_ctrl and re.match(r'^\t\t\t\},', line):
            in_ctrl = False
        if not in_ctrl:
            continue
        m = re.match(r'^\t+(\w+) = Input \{', line)
        if m:
            pending = m.group(1)
            continue
        if pending:
            m = re.match(r'^\t+Value = ([-\d.]+)', line)
            if m:
                vals[pending] = float(m.group(1))
            if "}" in line:
                pending = None
        m = re.match(r'^\t+(\w+) = (?:ordered\(\) )?\{', line)
        if m and not line.strip().startswith("Input"):
            uc = m.group(1)
        if uc:
            m = re.search(r'INP_Default = ([-\d.]+)', line)
            if m:
                defaults[uc] = float(m.group(1))
                uc = None
    return vals, defaults


#: 式が参照しているツール名。Ctrl.A0 のような形を拾う。
TOOLREF_RE = re.compile(r'\b([A-Z][A-Za-z0-9_]*)\.[A-Za-z_]\w*')

#: 式の中の名前だが、ツールではないもの。
NOT_A_TOOL = {"Point", "Text", "Math", "Input"}


def dangling_refs(path):
    """式が、そのテンプレートに無いツールを参照していないか。

    Fusion は無い相手を指す式を黙って捨てる。入力が null になり、
    そのツールが働かなくなるだけでエラーは出ない。
    トランジションに Canvas はないのに Canvas.Width と書いて踏んだ。
    """
    text = open(path, encoding="utf-8", errors="ignore").read()
    present = set(re.findall(r'\n\t+(\w+) = [A-Za-z]\w* \{', text))
    rows = []
    seen = set()
    for m in re.finditer(r'Expression = "(.*?)"', text):
        for ref in TOOLREF_RE.findall(m.group(1)):
            if ref in NOT_A_TOOL or ref in present or ref in seen:
                continue
            seen.add(ref)
            rows.append(f"  式が {ref} を参照しているが、そのツールがない"
                        "（Fusion は黙って無視する）")

    # ツール名だけでなく入力名も見る。Ctrl は存在するので
    # Ctrl.NeonAmount のように無い入力を指しても、ツール名の検査は
    # 通ってしまう。実際 46 Logo Disco でこれを書いて、式ごと
    # 無視されていた（やはりエラーは出ない）。
    # Ctrl ブロックの終端を正規表現で取ろうとしたが、入れ子が深くて
    # 合わなかった。次のツール定義が始まるところまでを Ctrl の範囲とする。
    ctrl_inputs = set()
    m = re.search(r'\n(\t+)Ctrl = \w+ \{', text)
    if m:
        depth = m.group(1)
        rest = text[m.end():]
        nxt = re.search(r'\n' + depth + r'\w+ = [A-Za-z]\w* \{', rest)
        blob = rest[:nxt.start()] if nxt else rest
        ctrl_inputs |= set(re.findall(r'\n\t+(\w+) = Input \{', blob))
        ctrl_inputs |= set(re.findall(r'\n\t+(\w+) = ordered\(\) \{', blob))
        ctrl_inputs |= set(re.findall(r'INPS_Name\s*=\s*"([^"]+)"', blob))
    if ctrl_inputs:
        for m2 in re.finditer(r'Expression = "(.*?)"', text):
            for ref in re.findall(r'\bCtrl\.(\w+)', m2.group(1)):
                if ref in ctrl_inputs or ref in seen:
                    continue
                seen.add(ref)
                rows.append(f"  式が Ctrl.{ref} を参照しているが、"
                            "その入力がない（Fusion は黙って無視する）")
    return rows


def structural_problems(path):
    """見出しの本数、既定値のずれ、どこからも参照されない入力。"""
    rows = []
    ins = instance_inputs(path)
    labels = label_counts(path)

    # 見出しが「次に続く本数」を正しく宣言しているか。
    # 宣言が実際より多いと、次の見出しを巻き込んで入れ子が狂う。
    order = [x for x in ins]
    for idx, x in enumerate(order):
        src = x.get("Source", "")
        if not src.startswith("Hdr") or src not in labels:
            continue
        n = 0
        for y in order[idx + 1:]:
            if y.get("Source", "").startswith("Hdr"):
                break
            n += 1
        if labels[src] > n:
            rows.append(
                f"  見出し {src} が {labels[src]} 本と宣言しているが実際は {n} 本"
                "（多いと次の見出しを巻き込む）")

    # expose の Default と、実際の初期値が食い違っていないか
    vals, defaults = input_values(path)
    for x in ins:
        if x.get("SourceOp") != "Ctrl" or "Default" not in x:
            continue
        key = x["Source"]
        try:
            d = float(x["Default"])
        except ValueError:
            continue
        if key in vals and abs(vals[key] - d) > 1e-6:
            rows.append(
                f"  {key} の公開時の既定 {d} と実際の初期値 {vals[key]} が違う"
                "（リセットで動きが変わる）")

    # 公開しているのに、どの式からも参照されていない Ctrl の入力
    text = open(path, encoding="utf-8", errors="ignore").read()
    # 同じツールの中からは接頭辞なしで参照できる（M0 の式が書く
    # iif(abs(Motif-0)<0.5,1,0) など）ので、裸の名前も数える。
    exprs = " ".join(re.findall(r'Expression = "(.*?)"', text))
    referenced = set(CTRLREF_RE.findall(text))
    referenced |= set(re.findall(r"[A-Za-z_]\w*", exprs))
    for x in ins:
        if x.get("SourceOp") != "Ctrl":
            continue
        key = x["Source"]
        if key.startswith("Hdr") or key in ("InEnable", "InPct",
                                            "OutEnable", "OutPct"):
            continue
        if key not in referenced:
            rows.append(f"  {key} を公開しているが、どの式からも参照されていない")
    return rows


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
                if (tool, k) in VERIFIED:
                    continue
                rows.append(f"  {tool}.{k} に前例がない")
        rows.extend(structural_problems(p))
        rows.extend(dangling_refs(p))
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
