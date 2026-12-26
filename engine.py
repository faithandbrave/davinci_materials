"""Fusion タイトルテンプレート（Edit ページ用 Fusion Titles）を組み立てる共通部品。

すべてのテンプレートが共有するもの:

* `Ctrl` ツール … In / Out の オン・オフ と 長さ(%) を持ち、
  クリップ長に追従する 0→1 のアニメーション進行値を式で算出する。
* ステージ付きイージング … 要素ごとに少しずつ遅らせて動かすための A0..A3 / B0..B3 / E0..E3。
* テキストブロック、葉のベクター装飾などのビルダー。

Fusion の式では次が使える（検証済み）:
  time, comp.RenderStart, comp.RenderEnd, iif(c,a,b), min, max, ^, Point(x,y)
"""

from __future__ import annotations

from fusionfmt import Node, Ordered, Raw, dump_setting

# ---------------------------------------------------------------- 基本ヘルパ


def I(value=None, *, expr=None, op=None, src="Output"):
    """Input { ... } を作る。"""
    f: dict = {}
    if op is not None:
        f["SourceOp"] = op
        f["Source"] = src
    if value is not None:
        f["Value"] = value
    if expr is not None:
        f["Expression"] = expr
    return Node("Input", f)


def poly(points, closed=False):
    """Polyline の値を作る。points は dict のリスト。"""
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


# ------------------------------------------------------- UserControl 定義


def uc_slider(label, default, lo=0.0, hi=1.0, integer=False):
    return Ordered(
        {
            "LINKID_DataType": "Number",
            "INPID_InputControl": "SliderControl",
            "INP_Integer": integer,
            "INP_Default": default,
            "INP_MinScale": lo,
            "INP_MaxScale": hi,
            "LINKS_Name": label,
        }
    )


def uc_slider_clamped(label, default, lo, hi, integer=False):
    d = uc_slider(label, default, lo, hi, integer)
    d["INP_MinAllowed"] = lo
    d["INP_MaxAllowed"] = hi
    return d


def uc_check(label, default=1):
    return Ordered(
        {
            "LINKID_DataType": "Number",
            "INPID_InputControl": "CheckboxControl",
            "INP_Integer": True,
            "INP_Default": default,
            "LINKS_Name": label,
        }
    )


def uc_hidden(label):
    """内部計算専用（マクロでは公開しない）の数値コントロール。"""
    return Ordered(
        {
            "LINKID_DataType": "Number",
            "INPID_InputControl": "SliderControl",
            "INP_Default": 0,
            "LINKS_Name": label,
        }
    )


def uc_label(label, num_inputs):
    return Ordered(
        {
            "LINKID_DataType": "Number",
            "INPID_InputControl": "LabelControl",
            "INP_Integer": False,
            "INP_Default": 1,
            "LBLC_DropDownButton": True,
            "LBLC_NumInputs": num_inputs,
            "LINKS_Name": label,
        }
    )


# ------------------------------------------------------------- タイミング式

DUR = "(comp.RenderEnd-comp.RenderStart+1)"

_T_IN = (
    "iif(InEnable<0.5,1,"
    f"min(1,max(0,(time-comp.RenderStart)/max(1,InPct/100*{DUR}))))"
)
_T_OUT = (
    "iif(OutEnable<0.5,1,"
    f"min(1,max(0,(comp.RenderEnd-time)/max(1,OutPct/100*{DUR}))))"
)

#: 要素ごとの遅らせ量（In の進行 0..1 のうち、どこから動き始めるか）
STAGE_DELAYS = (0.0, 0.14, 0.30, 0.48)
#: イージングの強さ（ease-out の指数）。大きいほど最初が速く最後がゆっくり。
EASE_POWER = 3


def _staged(src: str, delay: float, power: int = EASE_POWER) -> str:
    if delay <= 0:
        s = src
    else:
        s = f"min(1,max(0,({src}-{delay})/{1 - delay:.4f}))"
    return f"(1-(1-{s})^{power})"


def ctrl_tool(extra_controls=None, extra_inputs=None, pos=(-330, -110)):
    """タイミング計算を持つ `Ctrl` ツール（Background）を作る。

    extra_controls / extra_inputs を渡すと、テンプレート固有のパラメータを
    同じツールに相乗りさせられる。
    """
    controls = Ordered(
        {
            "InEnable": uc_check("In Animation", 1),
            "InPct": uc_slider_clamped("In Duration (%)", 25, 0, 100),
            "OutEnable": uc_check("Out Animation", 1),
            "OutPct": uc_slider_clamped("Out Duration (%)", 25, 0, 100),
        }
    )
    inputs = {
        "InEnable": I(1),
        "InPct": I(25),
        "OutEnable": I(1),
        "OutPct": I(25),
        "TIn": I(expr=_T_IN),
        "TOut": I(expr=_T_OUT),
    }
    controls["TIn"] = uc_hidden("TIn")
    controls["TOut"] = uc_hidden("TOut")

    for i, d in enumerate(STAGE_DELAYS):
        controls[f"A{i}"] = uc_hidden(f"A{i}")
        controls[f"B{i}"] = uc_hidden(f"B{i}")
        controls[f"E{i}"] = uc_hidden(f"E{i}")
        inputs[f"A{i}"] = I(expr=_staged("TIn", d))
        inputs[f"B{i}"] = I(expr=_staged("TOut", d))
        inputs[f"E{i}"] = I(expr=f"A{i}*B{i}")

    if extra_controls:
        controls.update(extra_controls)
    if extra_inputs:
        inputs.update(extra_inputs)

    # 画には出さない。アルファ 0 の Background をパラメータ置き場として使う。
    inputs["TopLeftAlpha"] = I(0)
    inputs["GlobalOut"] = I(20000)

    return Node(
        "Background",
        {
            "NameSet": True,
            "UserControls": controls,
            "Inputs": inputs,
            "ViewInfo": Node("OperatorInfo", {"Pos": list(pos)}),
        },
    )


# --------------------------------------------------------------- ビルダー


class Template:
    """1 つの Fusion Title テンプレート（GroupOperator）を組み立てる。"""

    def __init__(self, group_id: str, output_op: str = None):
        self.group_id = group_id
        self.tools: Ordered = Ordered()
        self.inputs: Ordered = Ordered()
        self.output_op = output_op
        self._n = 0

    # -- ツール ---------------------------------------------------------
    def add(self, name: str, node: Node) -> str:
        self.tools[name] = node
        return name

    def tool(self, name, ctor, inputs=None, pos=(0, 0), **extra) -> str:
        fields = {"NameSet": True}
        fields.update(extra)
        if inputs:
            fields["Inputs"] = inputs
        fields["ViewInfo"] = Node("OperatorInfo", {"Pos": list(pos)})
        return self.add(name, Node(ctor, fields))

    # -- Inspector への公開 ---------------------------------------------
    def expose(self, op, source, name=None, default=None, group=None, page=None):
        self._n += 1
        f = {"SourceOp": op, "Source": source}
        if name is not None:
            f["Name"] = name
        if group is not None:
            f["ControlGroup"] = group
        if default is not None:
            f["Default"] = default
        if page is not None:
            f["Page"] = page
        self.inputs[f"Input{self._n}"] = Node("InstanceInput", f)

    def header(self, ctrl_op, key, label, count):
        """セクション見出し（LabelControl）を公開する。"""
        self.expose(ctrl_op, key, label)

    # -- 書き出し -------------------------------------------------------
    def render(self) -> str:
        group = Node(
            "GroupOperator",
            {
                "CtrlWZoom": False,
                "Inputs": self.inputs,
                "Outputs": {
                    "MainOutput1": Node(
                        "InstanceOutput",
                        {"SourceOp": self.output_op, "Source": "Output", "Name": "Output"},
                    )
                },
                "ViewInfo": Node(
                    "GroupInfo",
                    {
                        "Pos": [0, 0],
                        "Flags": {
                            "AllowPan": False,
                            "ConnectedSnap": True,
                            "AutoSnap": True,
                            "RemoveRouters": True,
                        },
                        "Size": [400, 160, 200, 24],
                        "Direction": "Horizontal",
                        "PipeStyle": "Direct",
                        "Scale": 1,
                        "Offset": [0, 0],
                    },
                ),
                "Tools": self.tools,
            },
        )
        return dump_setting(Ordered({self.group_id: group}))
