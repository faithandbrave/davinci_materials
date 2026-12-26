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


def fuid(name: str):
    """ID コンボ / ID マルチボタン用の値。`FuID { "Name" }` と書かれる。"""
    return Raw('FuID { "%s" }' % name)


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
STAGE_DELAYS = (0.0, 0.16, 0.34, 0.52)


def ease(var: str) -> str:
    """smootherstep。両端がなめらかに止まるので、上品な動きになる。

    ease-out 系（1-(1-t)^n）は出だしが速すぎて、短い In では一瞬で出きって
    しまう。t^3(6t^2-15t+10) は始まりも終わりも速度 0 から入る。
    """
    return f"({var}^3*(6*{var}^2-15*{var}+10))"


def _ramp(src: str, delay: float) -> str:
    """delay を過ぎてから 0→1 に上がる、イージング前の生の進行値。"""
    if delay <= 0:
        return f"min(1,max(0,{src}))"
    return f"min(1,max(0,({src}-{delay})/{1 - delay:.4f}))"


def ctrl_tool(extra_controls=None, extra_inputs=None, pos=(-330, -110),
              in_pct=25, out_pct=25):
    """タイミング計算を持つ `Ctrl` ツール（Background）を作る。

    extra_controls / extra_inputs を渡すと、テンプレート固有のパラメータを
    同じツールに相乗りさせられる。

    in_pct / out_pct はここ 1 か所から Input の値とスライダーの既定値の
    両方に入れる。別々に書くと、Inspector のリセットを押した瞬間に
    動きが変わるテンプレートができる。`expose()` の `default=` にも
    同じ値を渡すこと。
    """
    controls = Ordered(
        {
            "InEnable": uc_check("In Animation", 1),
            "InPct": uc_slider_clamped("In Duration (%)", in_pct, 0, 100),
            "OutEnable": uc_check("Out Animation", 1),
            "OutPct": uc_slider_clamped("Out Duration (%)", out_pct, 0, 100),
        }
    )
    inputs = {
        "InEnable": I(1),
        "InPct": I(in_pct),
        "OutEnable": I(1),
        "OutPct": I(out_pct),
        "TIn": I(expr=_T_IN),
        "TOut": I(expr=_T_OUT),
    }
    controls["TIn"] = uc_hidden("TIn")
    controls["TOut"] = uc_hidden("TOut")
    # 実際のフレームの縦横比。Canvas は UseFrameFormatSettings を立てて
    # あるので、Width/Height はコンプの実寸を返す（16:9 なら 1.778、
    # 9:16 なら 0.5625）。シェイプ座標はフレーム幅が基準なので、
    # 縦位置をここで割れば縦フレームでも同じ場所に出る。
    controls["FrameAspect"] = uc_hidden("FrameAspect")
    inputs["FrameAspect"] = I(expr="Canvas.Width/Canvas.Height")

    # 生の進行値 (PI/PO) を先に出してから、イージングを別の入力でかける。
    # 1 つの式に押し込むと smootherstep で 4 回展開されて式が長くなるため。
    for i, d in enumerate(STAGE_DELAYS):
        for key in (f"PI{i}", f"PO{i}", f"A{i}", f"B{i}", f"E{i}"):
            controls[key] = uc_hidden(key)
        inputs[f"PI{i}"] = I(expr=_ramp("TIn", d))
        inputs[f"PO{i}"] = I(expr=_ramp("TOut", d))
        inputs[f"A{i}"] = I(expr=ease(f"PI{i}"))
        inputs[f"B{i}"] = I(expr=ease(f"PO{i}"))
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
    """1 つの Fusion テンプレート（GroupOperator）を組み立てる。

    category は Resolve の Effects ライブラリでの置き場所。
    "Titles" はタイムラインに置くタイトル、"Generators" は映像の上に
    重ねる素材、"Transitions" はクリップの継ぎ目に置くもの。

    トランジションだけは入口が 2 つ要る。下のクリップを MainInput1、
    上のクリップを MainInput2 として公開すると、Resolve がその 2 本を
    つないでくれる。main_inputs に (ツール名, 入力名) を 2 つ渡す。
    """

    def __init__(self, group_id: str, output_op: str = None,
                 category: str = "Titles", main_inputs=None):
        self.category = category
        self.group_id = group_id
        self.tools: Ordered = Ordered()
        self.inputs: Ordered = Ordered()
        self.output_op = output_op
        self.main_inputs = main_inputs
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
    def _all_inputs(self):
        """MainInput を先頭に置いた入力の並び。

        トランジションは MainInput1 / MainInput2 が先に来ていないと、
        Resolve が下と上のクリップをつなげられない。
        """
        if not self.main_inputs:
            return self.inputs
        out = Ordered()
        for i, (op, src) in enumerate(self.main_inputs, start=1):
            out[f"MainInput{i}"] = Node("InstanceInput",
                                        {"SourceOp": op, "Source": src})
        out.update(self.inputs)
        return out

    def render(self) -> str:
        group = Node(
            "GroupOperator",
            {
                "CtrlWZoom": False,
                "Inputs": self._all_inputs(),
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
