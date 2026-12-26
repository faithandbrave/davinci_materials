"""劇場の赤い幕が開くアニメーションを、布シミュレーションで作る。

    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/curtain.py -- \
        --out media/curtain --frames 108 --width 1920 --height 1080 --samples 32

市販の幕素材と同じ作り方にしてある。平面を左右にずらすだけでは布が寄らないので、
実際に布を吊って、吊り元を外へ動かし、残りをシミュレーションに任せる。

* 幕は 1 枚ずつ、ひだを付けた板ポリゴンとして作る
* 上端だけをピン留めし、その行をシェイプキーで外側へ寄せる
* 残りの頂点は布シミュレーションが引きずられて畳まれる
* 背景は透明にして PNG の RGBA 連番で書き出す

出力はアルファ付きなので、DaVinci Resolve に読み込んで下のクリップに重ねられる。
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys

import bpy

# ------------------------------------------------------------------ 引数


def parse_args(argv):
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="media/curtain")
    # 尺。動きが終わったあと、収まった状態を 1 秒ほど残す。
    # 編集側でフリーズや延長ができるように、尻は静止させておく。
    p.add_argument("--frames", type=int, default=136)
    p.add_argument("--settle", type=int, default=10, help="開き始めるまでの静止フレーム")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--samples", type=int, default=32)
    p.add_argument("--subdiv-x", type=int, default=84)
    p.add_argument("--subdiv-z", type=int, default=60)
    p.add_argument("--pleats", type=int, default=9)
    p.add_argument("--still", type=int, default=0, help="この 1 フレームだけ書き出す")
    p.add_argument("--smooth", type=float, default=16.0,
                   help="揺れをならす強さ（フレーム）。0 でシミュレーションのまま。"
                        "16 以上は横揺れの数値が頭打ちになる")
    p.add_argument("--panel-h", type=float, default=None,
                   help="幕の丈。裾が画面に入ると振れて目立つので長めに取る")
    p.add_argument("--air-damp", type=float, default=7.0,
                   help="空気抵抗。横揺れを止めるのはここ")
    p.add_argument("--bend-damp", type=float, default=0.5,
                   help="曲げの減衰。裾の波打ちを止めるのはここ（既定 0.5 では効かない）")
    p.add_argument("--bend-stiff", type=float, default=5.4,
                   help="曲げの硬さ。上げると波の数が減るが、上げすぎると板になる")
    p.add_argument("--hem-stiff", type=float, default=4.0,
                   help="裾だけの曲げの硬さ。重い縁取りがある想定")
    p.add_argument("--pleat-amp", type=float, default=None, help="ひだの深さを上書き")
    p.add_argument("--exposure", type=float, default=None)
    p.add_argument("--key", type=float, default=None)
    p.add_argument("--fill", type=float, default=None)
    p.add_argument("--foot", type=float, default=None)
    p.add_argument("--rake", type=float, default=None)
    p.add_argument("--key-size", type=float, default=None, help="主光源の大きさ。小さいほど影が硬い")
    p.add_argument("--pleat-face", type=float, default=None, help="ひだのうち手前を向いた面の割合")
    p.add_argument("--bounces", type=int, default=None, help="拡散反射の回数")
    p.add_argument("--sheen-gb", type=float, default=None, help="sheen tint の緑と青")
    p.add_argument("--no-valance", action="store_true")
    p.add_argument("--no-trim", action="store_true", help="金の装飾を省く")
    p.add_argument("--tassels", action="store_true", help="波形の谷に房を下げる")
    p.add_argument("--save-blend", default="")
    return p.parse_args(argv)


# ------------------------------------------------------------ 寸法の定義

PANEL_W = 3.9  # 1 枚の幅
PANEL_H = 6.7  # 丈（--panel-h で上書き）
VIEW_H = 5.3  # 画面に写る高さ。丈とは別にする
# 丈は余裕を持って長く取る。短いと自由な裾が画面の下側に入ってきて、
# 開くときにスカートのように振れる。これが「下がバタバタする」の正体で、
# 布を硬くしても減衰を上げても直らない（どちらも実測して悪化した）。
# 裾を画面の外に置けば、画面に映るのは上下を布に挟まれた部分だけになる。
TOP_Z = 5.05  # 吊り元の高さ。画面上端より上に出して、吊り元を見せない
OVERLAP = 0.12  # 左右が中央で重なる量
PLEAT_AMP = 0.56  # 吊った状態のひだの深さ（--pleat-amp で上書き）
GATHER = 0.15  # 開ききったとき、幅が何倍まで縮むか
PULL_OUT = 0.27  # 寄せた束を外へ逃がす量。市販の幕素材は左右に脚を残す
HEM = 0.11  # 裾の折り返し。重りの代わりに生地を二重にする
#: 右の幕を手前に重ねる量と、その効く幅。
#: ひだを深くしたぶん、左右の折りが中央で互いを突き抜けていた。
#: 実物も合わせ目では片方が手前に重なるので、内側の端だけ手前へ出す。
#: 急に出すと中央に段差の線ができる。ロゴを載せる場所なので、
#: 浅く・広くかけて、どこが境か分からないようにする。
LAP_DEPTH = 0.30
LAP_SPAN = 0.42
#: 見た目の既定値。--pleat-amp などで上書きできる。
#: 参考にした素材は谷がほぼ黒まで落ちていて、輝度 30 未満が面積の 83%、
#: 明暗比 (p95/p05) が 6.7 あった。ここを外すとペラペラに見える。
#: 到達した値（frame 14 で計測）: 明暗比 6.5 / 暗部 71% / 中央 17.5
#: 明部 (145,22,26)。参考素材は 6.7 / 83% / 15 / (168,0,20)。
LOOK = {
    "exposure": -2.6,
    "key": 4200.0,
    "fill": 30.0,
    "foot": 836.0,
    "rake": 1800.0,
    "key_size": 0.9,
    "bounces": 0,
    "sheen_gb": 0.035,
}


def apply_overrides(args):
    global PLEAT_AMP, PLEAT_FACE, PANEL_H
    if args.panel_h is not None:
        PANEL_H = args.panel_h
    if args.pleat_amp is not None:
        PLEAT_AMP = args.pleat_amp
    if args.pleat_face is not None:
        PLEAT_FACE = args.pleat_face
    for k in ("exposure", "key", "fill", "foot", "rake", "key_size", "bounces"):
        v = getattr(args, k)
        if v is not None:
            LOOK[k] = v
    if args.sheen_gb is not None:
        LOOK["sheen_gb"] = args.sheen_gb


#: ピン留めする行と重み。1 行だけ固定すると、レール直下で布が折れる。
PIN_ROWS = ((1.0, 0), (0.55, 1), (0.22, 2))
#: シェイプキーで動かすときの、行ごとの追従量
PIN_OPEN_SCALE = {0: 1.0, 1: 0.92, 2: 0.78}

#: 前端（内側の縁）を引く範囲と強さ。
#: 上端だけを引くと裾が引きずられて遅れ、下側が遅れて開いて見える。
#: 実際の引き割り幕は前端に引き綱が通っていて、縁全体が一緒に動く。
#: 高さの中ほどをいちばん強く引き、上下がそれに付いてくるようにする。
EDGE_SPAN = 0.085  # 幅のうち、前端として引く割合
EDGE_PULL = 1.00  # 高さ中央での引きの強さ
EDGE_TOP = 0.80  # 上端での強さ
EDGE_BOTTOM = 0.88  # 裾での強さ。弱いと裾だけ 遅れる
EDGE_PEAK = 0.46  # いちばん強く引く高さ (0=レール, 1=裾)


def edge_weight(u: float, v: float) -> float:
    """前端をどれだけ引くか。u=0 が内側の縁、v=0 がレール。"""
    if u >= EDGE_SPAN:
        return 0.0
    across = 1.0 - u / EDGE_SPAN
    across = across * across * (3.0 - 2.0 * across)
    if v <= EDGE_PEAK:
        t = v / EDGE_PEAK
        along = EDGE_TOP + (EDGE_PULL - EDGE_TOP) * t
    else:
        t = (v - EDGE_PEAK) / (1.0 - EDGE_PEAK)
        along = EDGE_PULL + (EDGE_BOTTOM - EDGE_PULL) * t
    return across * along

#: 寄せたときのひだの深さの倍率は固定値にせず、上端の弧長が変わらない値を解く。
#: ここを決め打ちにすると、ピン留めした上端が布を引き伸ばして帆のように張る。

# 上部の飾り幕
VAL_H = 1.30  # 丈
VAL_DEPTH = 0.34  # 裾の波の深さ
VAL_SCALLOPS = 7  # 波の数
VAL_PLEATS = 14  # ひだの数。スカラップの 2 倍にして、山と谷にひだを登録させる
VAL_PLEAT_AMP = 0.115
#: 飾り幕を手前へ出す量。幕のひだは最大 0.85m ほど手前へ張り出すので、
#: 0.46 では幕の折りが飾り幕の前に出て、房や縁取りを隠してしまう。
VAL_Y = -1.15
#: 手前へ出すと、その分だけ画面上で大きく写る。カメラ軸へ向かって
#: 縮めて、見かけの大きさを元に戻す。
#: 係数 = (カメラ距離 - 手前へ出した量) / カメラ距離
VAL_MARGIN = 0.40  # 左右に広げる量
#: カメラのレンズ。飾り幕の補正計算でも使う
CAM_LENS = 35.0

#: 開き方。(フレーム, シェイプキーの値, ハンドル)。
#: 正規化した進行で書くと、頭と尻の死んだ時間が見えなくなるのでフレームで書く。
#:
#: 溜めてから一気に開き、行き過ぎて戻る——というアニメ的な付け方も試したが、
#: 重いベロアでやると布が振り回されて、ばらけたように見えてしまう。
#: エレガントに見せるには、静かに動き出して一定の速さで滑り、長くかけて
#: 止まるほうがよい。行き過ぎも跳ね返りも入れない。
OPEN_KEYS = (
    (1, 0.000, "AUTO_CLAMPED"),
    (12, 0.000, "AUTO_CLAMPED"),
    (26, 0.110, "AUTO_CLAMPED"),  # 静かに動き出す
    (44, 0.360, "AUTO_CLAMPED"),
    (62, 0.640, "AUTO_CLAMPED"),  # 一定の速さで滑らせる
    (80, 0.855, "AUTO_CLAMPED"),
    (96, 0.970, "AUTO_CLAMPED"),  # 長くかけて止まる
    (108, 1.000, "AUTO_CLAMPED"),
)
#: 左右の時間差と締まりの差。
#: 左右は同時に動かす。ずらすと片側が遅れて見え、優雅さが損なわれる。
SIDE_DELAY = {-1: 0, 1: 0}
SIDE_GAIN = {-1: 1.0, 1: 1.0}



#: 左右のひだ。鏡像にすると CG っぽくなるという考え方もあるが、
#: 緞帳は左右対称に吊るものなので、揃えるほうが落ち着いて見える。
SIDE_PLEATS = {-1: 9, 1: 9}
SIDE_PHASE = {-1: 0.0, 1: 0.0}


#: ひだ 1 周期のうち、手前を向いた面が占める割合。
#: 正弦波だと山と谷の曲率が同じで、谷に光が回り込んで落ちない。
#: 実物のピンチプリーツは「平らな面」と「深く狭い折り」の繰り返しで、
#: この狭い折りが自己遮蔽して黒く沈む。それが厚みと重さに見える。
PLEAT_FACE = 0.54
#: 面のわずかなふくらみ。完全に平らだと板に見える。
PLEAT_BELLY = 0.14


def pleat_depth(u: float, v: float, pleats: int, phase0: float = 0.0) -> float:
    """ひだの奥行き。v=0 がレール、v=1 が裾。

    下へ行くほど深く、本数が減る。吊った布はレール側で摘まれて固定され、
    下ではゆとりが解放されて隣のひだと合流するので、実物はこの向きになる。
    """
    # 縫い縮めの不揃いさ。等間隔に割ると波板に見える。
    wobble = 1.0 + 0.34 * math.sin(2 * math.pi * 2.3 * u + 2.1 + phase0)
    wobble *= 1.0 + 0.16 * math.sin(2 * math.pi * 5.1 * u + phase0 * 0.7)

    p = u * pleats + phase0 * 0.16
    _, t = divmod(p, 1.0)
    if t < PLEAT_FACE:
        # 手前の面。ゆるく張り出させる
        f = t / PLEAT_FACE
        shape = PLEAT_BELLY * math.sin(math.pi * f)
    else:
        # 奥へ折り返す。狭く深い谷をつくる
        g = (t - PLEAT_FACE) / (1.0 - PLEAT_FACE)
        tri = 1.0 - abs(2.0 * g - 1.0)
        shape = -(tri * tri * (3.0 - 2.0 * tri))

    # 中央（内側の端）ほど浅くする。ここにロゴを載せるので、
    # ひだが立て込んでいると文字が読めない。外側へ行くほど深くして、
    # 画面の端で布の重さを見せ、中央は静かな面として空ける。
    calm = 0.42 + 0.58 * min(1.0, u / 0.46) ** 1.4

    # 裾ほど深く、本数は減る（低い周波数を混ぜる）
    depth = (0.78 + 0.62 * v) * calm
    if v > 0.0:
        lo = math.sin(2 * math.pi * (pleats * 0.62) * u + phase0 * 0.7 + 0.4)
        shape = (1.0 - v * v) * shape + (v * v) * (lo * 0.72)
    return PLEAT_AMP * wobble * depth * shape


def _arclen(points) -> float:
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def _top_row(mult, x_inner, x_outer, side, pleats, phase0, gather=None, n=2000):
    """上端の (x, y) 列。gather を渡すと寄せたあとの形になる。"""
    pts = []
    for i in range(n + 1):
        u = i / n
        x = x_inner + (x_outer - x_inner) * u
        y = mult * pleat_depth(u, 0.0, pleats, phase0)
        if gather is not None:
            anchor = x_outer + side * PULL_OUT
            x = anchor + (x - x_outer) * gather
        pts.append((x, y))
    return pts


def solve_gather_amp(x_inner, x_outer, side, pleats, phase0) -> float:
    """寄せたあとの上端の弧長が、吊った状態と一致する振幅倍率を二分法で解く。

    ここを決め打ちの定数にすると弧長が保存されない。上端は pin_stiffness 1.0
    で問答無用にその位置へ行くため、足りないぶんは下の布が伸びて帆になる。
    """
    target = _arclen(_top_row(1.0, x_inner, x_outer, side, pleats, phase0))
    lo, hi = 0.05, 6.0
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        got = _arclen(
            _top_row(mid, x_inner, x_outer, side, pleats, phase0, gather=GATHER)
        )
        if got < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def action_fcurves(action):
    """Blender 4.4 以降はアクションがスロット構造になり fcurves が直接生えていない。"""
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                curves.extend(bag.fcurves)
    return curves


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_panel(name: str, side: int, args) -> bpy.types.Object:
    """幕を 1 枚作る。side は -1 が左、+1 が右。"""
    nx, nz = args.subdiv_x, args.subdiv_z
    pleats = SIDE_PLEATS[side]
    phase0 = SIDE_PHASE[side]
    # 内側の端が中央（x=0）を OVERLAP ぶん越える位置に来るようにする
    x_inner = -side * OVERLAP
    x_outer = side * PANEL_W - side * OVERLAP
    top_z = TOP_Z

    # 生地の長さで刻む。最後の HEM ぶんは裏へ折り返して二重にする。
    # Blender の布は頂点ごとの質量を持てないので、重りを入れるには
    # 実物と同じく裾を折り返して面積を倍にするのが筋。折り返しが無いと
    # 裾が紙のように薄く切れ、振られたときに巻き上がる。
    rows = []
    step = (PANEL_H + HEM) / nz
    travelled = 0.0
    while travelled <= PANEL_H + HEM + 1e-9 and len(rows) <= nz:
        if travelled <= PANEL_H:
            rows.append((top_z - travelled, 0.0, min(travelled / PANEL_H, 1.0)))
        else:
            back = travelled - PANEL_H
            rows.append((top_z - PANEL_H + back, 0.016, 1.0))
        travelled += step
    nz = len(rows) - 1

    verts, faces = [], []
    for z, y_off, v in rows:
        for ix in range(nx + 1):
            u = ix / nx
            x = x_inner + (x_outer - x_inner) * u
            lap = 0.0
            if side > 0 and u < LAP_SPAN:
                t = 1.0 - u / LAP_SPAN
                lap = -LAP_DEPTH * t * t * (3.0 - 2.0 * t)
            verts.append((x, pleat_depth(u, v, pleats, phase0) + y_off + lap, z))
    for iz in range(nz):
        for ix in range(nx):
            a = iz * (nx + 1) + ix
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    # ピン留め。レールの 3 行に加えて、前端の縦一列も引く。
    # レールだけだと裾が引きずられるだけになり、下側が遅れて開く。
    group = obj.vertex_groups.new(name="pin")
    weights = {}
    for weight, row in PIN_ROWS:
        for ix in range(nx + 1):
            weights[row * (nx + 1) + ix] = weight
    for iz, (_z, _y, v) in enumerate(rows):
        for ix in range(nx + 1):
            w = edge_weight(ix / nx, v)
            if w > 0.004:
                idx = iz * (nx + 1) + ix
                weights[idx] = max(weights.get(idx, 0.0), w)
    for idx, w in weights.items():
        group.add([idx], w, "REPLACE")

    # 折り返した裾は曲げだけ硬くする。芯地を入れた裾の代わり。
    hem_rows = [i for i, (_, y_off, _) in enumerate(rows) if y_off > 0.0]
    hem_group = obj.vertex_groups.new(name="hem")
    if hem_rows:
        hem_group.add(
            [r * (nx + 1) + i for r in hem_rows for i in range(nx + 1)], 1.0, "REPLACE"
        )

    # 開いた状態をシェイプキーで作る。引いた頂点だけが動き、
    # 残りはシミュレーションが引きずってくれる。
    obj.shape_key_add(name="Basis", from_mix=False)
    key = obj.shape_key_add(name="Open", from_mix=False)
    amp = solve_gather_amp(x_inner, x_outer, side, pleats, phase0)
    print(f"[curtain] {name}: gather amp = {amp:.3f}")
    anchor = x_outer + side * PULL_OUT
    for idx, w in weights.items():
        iz, ix = divmod(idx, nx + 1)
        u = ix / nx
        v = rows[iz][2]
        bx, by, bz = verts[idx]
        x = x_inner + (x_outer - x_inner) * u
        gx = anchor + (x - x_outer) * GATHER
        gy = amp * pleat_depth(u, v, pleats, phase0)
        scale = w
        if iz in PIN_OPEN_SCALE and iz * (nx + 1) + ix in weights and u >= EDGE_SPAN:
            scale = PIN_OPEN_SCALE[iz]
        key.data[idx].co = (bx + (gx - x) * scale, by + (gy - by) * scale, bz)

    delay = SIDE_DELAY[side]
    gain = SIDE_GAIN[side]
    handles = {}
    for frame, value, handle in OPEN_KEYS:
        key.value = value * gain
        key.keyframe_insert("value", frame=frame + delay)
        handles[frame + delay] = handle
    for fc in action_fcurves(obj.data.shape_keys.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            # 速い区間のキーまで AUTO_CLAMPED にすると、キーごとに速度が
            # 平らになって全体が直線に均される。そこだけ VECTOR にする。
            h = handles.get(round(kp.co[0]), "AUTO_CLAMPED")
            kp.handle_left_type = h
            kp.handle_right_type = h

    mod = obj.modifiers.new("Cloth", "CLOTH")
    s = mod.settings
    s.quality = 11
    s.mass = 0.38  # 重すぎると引かれたときに裾が振り子のように暴れる
    # 伸びと縮みは非対称にする。布は伸びないが、縮むときは座屈する。
    # 同じ値にすると、寄せたときに座屈せず引き伸ばされて帆になる。
    s.tension_stiffness = 40.0
    s.compression_stiffness = 3.0
    s.shear_stiffness = 5.0
    s.bending_stiffness = args.bend_stiff  # 低いと裾が巻き上がって旗のように暴れる
    s.air_damping = args.air_damp  # 高くして、布が塊として静かに動くようにする
    # 減衰。既定の bending_damping 0.5 は布にはほぼ効いておらず、
    # これが裾の波打ちの正体だった。硬さだけ上げても波の数が減るだけで
    # 止まらない。揺れを止めるのは減衰のほう。
    # 減衰を上げると波打ちが止まる、と考えて 0.5 / 8 / 16 を実測したが
    # 逆だった。上げるほど布がひだを作れずに皺だらけになり、見た目が
    # 悪化する。揺れを減らす手は減衰ではなく、裾を画面の外に出すこと。
    s.bending_damping = args.bend_damp
    s.tension_damping = max(5.0, args.bend_damp * 1.6)
    s.compression_damping = max(5.0, args.bend_damp * 1.6)
    s.shear_damping = max(5.0, args.bend_damp * 1.8)
    s.vertex_group_mass = "pin"
    s.pin_stiffness = 1.0
    if hem_rows:
        # 裾は重い縁取りがある想定。全体より硬くして、ここだけ波打つのを防ぐ
        s.vertex_group_bending = "hem"
        s.bending_stiffness_max = args.hem_stiff
    col = mod.collision_settings
    # 判定距離は辺長 (約 0.046 m) の 1/3 に取る。1/8 では折り返しが
    # 触れ合う前に貫通してしまい、計算時間だけ使って何も効かない。
    col.use_self_collision = True
    col.self_distance_min = 0.015
    col.self_friction = 6.0
    col.collision_quality = 4
    # コライダーを 1 つも置いていないので、毎フレームの探索は無駄
    col.use_collision = False
    mod.point_cache.frame_start = 1
    mod.point_cache.frame_end = args.frames

    obj.modifiers.new("Smooth", "SUBSURF").levels = 0
    obj.modifiers["Smooth"].render_levels = 1

    for poly in mesh.polygons:
        poly.use_smooth = True
    return obj


def make_gold() -> bpy.types.Material:
    """金のモール。糸が撚ってあるので、横方向に細かく光る。"""
    mat = bpy.data.materials.new("Gold")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    S = {x.identifier: x for x in bsdf.inputs}
    # 明るい金は中央に置く映像より目立ってしまう。古美金まで落とす。
    S["Base Color"].default_value = (0.40, 0.28, 0.12, 1.0)
    S["Metallic"].default_value = 1.0
    S["Roughness"].default_value = 0.52  # 艶を抑える
    if "Anisotropic" in S:
        S["Anisotropic"].default_value = 0.55
    return mat


def val_shrink(x: float, z: float):
    """飾り幕を手前へ出したぶん、見かけの大きさが変わらないよう縮める。"""
    cam_z = TOP_Z - VIEW_H * 0.52
    dist = (PANEL_W - OVERLAP) / (18.0 / CAM_LENS)
    k = (dist + VAL_Y) / dist
    return x * k, cam_z + (z - cam_z) * k


def valance_hem(u: float, half: float, base: float):
    """飾り幕の裾の 1 点。make_valance と同じ式を使う。"""
    x = -half + 2 * half * u
    frac = (u * VAL_SCALLOPS) % 1.0
    z = base - VAL_DEPTH * math.sin(math.pi * frac) ** 0.72
    y = VAL_Y + VAL_PLEAT_AMP * math.sin(2 * math.pi * VAL_PLEATS * u)
    sx, sz = val_shrink(x, z)
    return sx, y, sz


#: 裾の金モールの太さと、房を下げる位置の数。
BRAID_R = 0.025
BRAID_SEGMENTS = 420


def make_braid(valance, args):
    """飾り幕の裾に沿って通す、金の撚り紐（モール）。

    三角のタブに金の玉を乗せる作りも試したが、平らな面と球が並ぶだけで
    布にも飾りにも見えなかった。裾の曲線に沿って 1 本の紐を通すほうが、
    形が素直で、縁取りとして読める。

    紐は断面を 6 角形にした管として作る。帯（板）にすると見る角度で
    消えたり、継ぎ目で割れたりする。
    """
    half = PANEL_W - OVERLAP + VAL_MARGIN
    base = TOP_Z + 0.32 - VAL_H
    n = BRAID_SEGMENTS

    centers = [valance_hem(i / n, half, base) for i in range(n + 1)]
    verts, faces = [], []
    sides = 6
    for i, (x, y, z) in enumerate(centers):
        # 裾に沿う方向
        a = centers[max(0, i - 1)]
        b = centers[min(n, i + 1)]
        tx, tz = b[0] - a[0], b[2] - a[2]
        tl = math.hypot(tx, tz) or 1.0
        tx, tz = tx / tl, tz / tl
        for k in range(sides):
            ang = 2 * math.pi * k / sides
            # 断面は接線に直交する面内。Y は奥行き方向
            nx, nz = -tz * math.cos(ang), tx * math.cos(ang)
            verts.append((x + BRAID_R * nx,
                          y - 0.008 + BRAID_R * math.sin(ang),
                          z + BRAID_R * nz))
    for i in range(n):
        for k in range(sides):
            a0 = i * sides + k
            a1 = i * sides + (k + 1) % sides
            faces.append((a0, a1, a1 + sides, a0 + sides))

    mesh = bpy.data.meshes.new("Braid")
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new("Braid", mesh)
    bpy.context.collection.objects.link(obj)
    mod = obj.modifiers.new("Follow", "SURFACE_DEFORM")
    mod.target = valance
    try:
        with bpy.context.temp_override(object=obj, active_object=obj,
                                       selected_objects=[obj]):
            bpy.ops.object.surfacedeform_bind(modifier="Follow")
    except Exception as exc:
        print(f"[curtain] braid bind 失敗: {exc}")

    # 房を下げる位置は、波形の谷だけ
    drops = []
    for k in range(1, VAL_SCALLOPS):
        u = k / VAL_SCALLOPS
        drops.append(valance_hem(u, half, base))
    return obj, drops


def make_tassels(valance, args, points=None, length=0.27, head_r=0.032):
    """波形の谷に下がる房。

    球を置くと玉に見えてしまう。上が細く下が太い釣鐘形の頭に、
    下へ流れるスカートを付けると房として読める。
    """
    rnd = random.Random(99)
    verts, faces = [], []
    for (x, y, z) in points or []:
        head_h = head_r * 2.4
        n0 = len(verts)
        # 釣鐘形の頭。上から下へ 4 段、だんだん太くしてから締める
        rings = ((0.30, 0.0), (0.72, -head_h * 0.30),
                 (1.00, -head_h * 0.66), (0.80, -head_h))
        for rr, dz in rings:
            for k in range(10):
                a = 2 * math.pi * k / 10
                verts.append((x + head_r * rr * math.cos(a),
                              y + head_r * rr * math.sin(a), z + dz))
        for r in range(len(rings) - 1):
            for k in range(10):
                a0 = n0 + r * 10 + k
                a1 = n0 + r * 10 + (k + 1) % 10
                faces.append((a0, a1, a1 + 10, a0 + 10))
        # 下へ流れるスカート。先をすぼめる
        skirt_top = z - head_h
        for j in range(16):
            a = 2 * math.pi * j / 16
            rr = head_r * 0.78
            sx, sy = x + rr * math.cos(a), y + rr * math.sin(a)
            drop = length * rnd.uniform(0.86, 1.0)
            m = len(verts)
            verts.append((sx, sy, skirt_top))
            verts.append((x + rr * 1.05 * math.cos(a), y + rr * 1.05 * math.sin(a),
                          skirt_top - drop * 0.5))
            verts.append((x + rr * 0.45 * math.cos(a), y + rr * 0.45 * math.sin(a),
                          skirt_top - drop))
            faces.append((m, m + 1, m + 2, m))

    mesh = bpy.data.meshes.new("Tassels")
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new("Tassels", mesh)
    bpy.context.collection.objects.link(obj)
    mod = obj.modifiers.new("Follow", "SURFACE_DEFORM")
    mod.target = valance
    try:
        with bpy.context.temp_override(object=obj, active_object=obj,
                                       selected_objects=[obj]):
            bpy.ops.object.surfacedeform_bind(modifier="Follow")
    except Exception as exc:
        print(f"[curtain] tassel bind 失敗: {exc}")
    return obj


def make_valance(args) -> bpy.types.Object:
    """上部の飾り幕。裾が波打ち、幕より手前に垂れる。

    参考にした劇場の幕は、左右の幕のほかに上にも幕がかかっている。
    こちらは開かないので、吊ってなじませるだけ。
    """
    nx, nz = 150, 26
    half = PANEL_W - OVERLAP + VAL_MARGIN
    top = TOP_Z + 0.32
    base = top - VAL_H

    verts, faces = [], []
    for iz in range(nz + 1):
        v = iz / nz
        for ix in range(nx + 1):
            u = ix / nx
            x = -half + 2 * half * u
            frac = (u * VAL_SCALLOPS) % 1.0
            # 素の sin だと谷の継ぎ目が尖って、布のスワッグではなく
            # 三角の切り欠きに見える。指数を下げて懸垂線寄りに丸める。
            bottom = base - VAL_DEPTH * math.sin(math.pi * frac) ** 0.72
            z = top + (bottom - top) * v
            y = VAL_Y + VAL_PLEAT_AMP * math.sin(2 * math.pi * VAL_PLEATS * u) * (
                0.3 + 0.7 * v
            )
            sx, sz = val_shrink(x, z)
            verts.append((sx, y, sz))
    for iz in range(nz):
        for ix in range(nx):
            a = iz * (nx + 1) + ix
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))

    mesh = bpy.data.meshes.new("Valance")
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new("Valance", mesh)
    bpy.context.collection.objects.link(obj)

    obj.vertex_groups.new(name="pin").add(list(range(nx + 1)), 1.0, "REPLACE")
    mod = obj.modifiers.new("Cloth", "CLOTH")
    s = mod.settings
    s.quality = 6
    s.mass = 0.35
    s.tension_stiffness = 18
    s.compression_stiffness = 18
    s.shear_stiffness = 8
    s.bending_stiffness = 3.0
    s.air_damping = 1.2  # 強く効かせると、見える前に揺れが止まる
    s.vertex_group_mass = "pin"
    s.pin_stiffness = 1.0
    mod.collision_settings.use_self_collision = False
    mod.point_cache.frame_start = 1
    mod.point_cache.frame_end = args.frames

    # 幕が引かれるときの連れ揺れ。吊り元ごとわずかに動かすと、
    # 裾が遅れて振れる。動かないと上部だけ描き割りに見える。
    for frame, loc in (
        (16, (0.0, 0.0, 0.0)),
        (26, (0.0, -0.045, 0.022)),
        (42, (0.0, 0.015, -0.008)),
        (62, (0.0, 0.0, 0.0)),
    ):
        obj.location = loc
        obj.keyframe_insert("location", frame=frame)

    for poly in mesh.polygons:
        poly.use_smooth = True
    return obj


def _o(node, ident):
    """出力ソケットの名前も UI 言語で訳される。identifier で引く。"""
    return next(s for s in node.outputs if s.identifier == ident)

def make_velvet(dim_x=PANEL_W, dim_z=PANEL_H, name="Velvet"):
    """ビロード。毛羽（nap）とクラッシュ斑を手続き的に作る。

    一様な地色に sheen を 1 枚かけただけだと、しわがどれも解析的な階調に
    なり、成形したビニールにしか見えない。実物の切りパイルは毛羽の向きが
    不揃いなので、数 cm 単位の斑と 1 cm 単位の粒が常に出ている。

    dim_x / dim_z は貼る先のバウンディングボックス寸法。Generated 座標は
    軸ごとに 0..1 へ正規化されるため、渡さないと物体ごとに柄の大きさが
    変わる（幕と飾り幕で縦横比が 3 倍違う）。

    メッシュは from_pydata で作っていて UV が無いので Generated を使う。
    これは消去法ではなく、Generated は元メッシュに頂点ごとに保持されるため、
    布が変形しても柄が泳がないという利点がある。Object 座標では泳ぐ。
    """
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree; N = nt.nodes; L = nt.links
    bsdf = next(n for n in N if n.bl_idname == "ShaderNodeBsdfPrincipled")
    S = {s.identifier: s for s in bsdf.inputs}

    NAP_MM = 11.5                       # 毛羽の見かけの粒の大きさ
    sx = dim_x / (NAP_MM * 0.001)
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mi = {s.identifier: s for s in mp.inputs}
    mi["Scale"].default_value = (1.0, 1.0, dim_z / dim_x)
    L.new(tc.outputs["Generated"], mi["Vector"])

    def noise(scale, detail, rough, dist=0.0, lac=2.0):
        n = N.new("ShaderNodeTexNoise"); i = {s.identifier: s for s in n.inputs}
        i["Scale"].default_value = scale; i["Detail"].default_value = detail
        i["Roughness"].default_value = rough; i["Distortion"].default_value = dist
        i["Lacunarity"].default_value = lac
        L.new(mp.outputs["Vector"], i["Vector"]); return n

    nap   = noise(sx,         9.0, 0.62, 0.25, 2.1)
    weave = noise(sx * 0.28,  2.0, 0.40, 0.0,  3.4)
    crush = noise(sx * 0.076, 5.0, 0.52, 0.35)

    mix = N.new("ShaderNodeMix"); mix.data_type = "FLOAT"
    mxi = {s.identifier: s for s in mix.inputs}
    mxi["Factor_Float"].default_value = 0.35
    L.new(nap.outputs["Fac"], mxi["A_Float"]); L.new(weave.outputs["Fac"], mxi["B_Float"])
    bump = N.new("ShaderNodeBump"); bi = {s.identifier: s for s in bump.inputs}
    bi["Strength"].default_value = 0.30; bi["Distance"].default_value = 0.006
    L.new(_o(mix, "Result_Float"), bi["Height"])
    L.new(bump.outputs["Normal"], S["Normal"])

    mr = N.new("ShaderNodeMapRange"); ri = {s.identifier: s for s in mr.inputs}
    ri["From Min"].default_value = 0.30; ri["From Max"].default_value = 0.72
    ri["To Min"].default_value = 0.62;  ri["To Max"].default_value = 1.00
    L.new(crush.outputs["Fac"], ri["Value"]); L.new(mr.outputs["Result"], S["Sheen Weight"])

    ramp = N.new("ShaderNodeValToRGB"); e = ramp.color_ramp.elements
    e[0].position = 0.30; e[0].color = (0.01820, 0.00112, 0.00154, 1.0)
    e[1].position = 0.76; e[1].color = (0.05040, 0.00294, 0.00364, 1.0)
    L.new(crush.outputs["Fac"], {s.identifier: s for s in ramp.inputs}["Fac"])

    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Generated"], {s.identifier: s for s in sep.inputs}["Vector"])
    g = N.new("ShaderNodeMapRange"); gi = {s.identifier: s for s in g.inputs}
    g.clamp = True
    gi["From Min"].default_value = 0.0;  gi["From Max"].default_value = 0.45
    gi["To Min"].default_value = 0.62;   gi["To Max"].default_value = 1.00
    L.new(sep.outputs["Z"], gi["Value"])
    cc = N.new("ShaderNodeCombineColor"); ci = {s.identifier: s for s in cc.inputs}
    for k in ("Red", "Green", "Blue"):
        L.new(g.outputs["Result"], ci[k])
    dark = N.new("ShaderNodeMix"); dark.data_type = "RGBA"; dark.blend_type = "MULTIPLY"
    di = {s.identifier: s for s in dark.inputs}
    di["Factor_Float"].default_value = 1.0
    L.new(ramp.outputs["Color"], di["A_Color"]); L.new(cc.outputs["Color"], di["B_Color"])
    L.new(_o(dark, "Result_Color"), S["Base Color"])

    S["Roughness"].default_value = 0.95
    if "Diffuse Roughness" in S:
        S["Diffuse Roughness"].default_value = 0.60
    S["Specular IOR Level"].default_value = 0.06
    S["Sheen Weight"].default_value = 1.0
    S["Sheen Roughness"].default_value = 0.80
    S["Sheen Tint"].default_value = (1.0, LOOK["sheen_gb"] * 0.74, LOOK["sheen_gb"], 1.0)
    return mat


def _aim(obj, target):
    """オブジェクトを target の方へ向ける。"""
    import mathutils

    d = mathutils.Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def add_area(name, loc, target, energy, color, size):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = color
    data.size = size
    obj = bpy.data.objects.new(name, data)
    obj.location = loc
    bpy.context.collection.objects.link(obj)
    _aim(obj, target)
    return obj


def add_spot(name, loc, target, energy, color, angle, blend=0.9, soft=0.6):
    """スポット。面光源と違って光だまりと落ち込みができる。

    舞台の幕は一様に照らされない。前方上からの地明かりで上が明るく、
    足元はフットライトで下から舐められ、その間が落ちる。均一な面光源だけ
    だと、この落差が出ないので書き割りに見える。
    """
    data = bpy.data.lights.new(name, "SPOT")
    data.energy = energy
    data.color = color
    data.spot_size = math.radians(angle)
    data.spot_blend = blend
    data.shadow_soft_size = soft
    obj = bpy.data.objects.new(name, data)
    obj.location = loc
    bpy.context.collection.objects.link(obj)
    _aim(obj, target)
    return obj


def setup_scene(args):
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = args.frames
    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    # 既定の AgX はハイライトを白へ寄せて脱色する。実写の肌には正しいが、
    # 彩度の高いグラフィック素材には合わない。緋色が頂点でサーモンピンクに
    # なってしまい、あとから Resolve で彩度を戻すこともできない。
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    # Standard は飛ぶ。光源を足すたびに赤チャンネルが飽和して、
    # しわの陰影がまるごと潰れるので、露出でまとめて合わせる。
    # 目安: 不透明部の中央値が (135, 24, 24) あたり、R の飽和が 0%。
    scene.view_settings.exposure = LOOK["exposure"]

    # EEVEE だとしわの谷に遮蔽が出ず、折り重なった部分が沈まない。
    # ワールド が黒でフィルムも透明なので、スクリーン空間の反射も拾うものがない。
    # Cycles なら谷が沈み、ひだ同士の跳ね返りも出る。実測 3.3 秒/フレームで、
    # 120 フレームでも 7 分程度に収まる。輪郭に出る明るいフリンジも消える。
    scene.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = dev.type == "METAL"
        scene.cycles.device = "GPU"
    except Exception as exc:
        print(f"[curtain] GPU 設定に失敗、CPU で続行: {exc}")
    scene.cycles.samples = args.samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 4
    # ひだ同士の跳ね返りが谷を起こしてしまう。赤い布は反射率が高いので、
    # 既定の回数のままだと谷が沈まず、厚みが出ない。
    scene.cycles.diffuse_bounces = LOOK["bounces"]
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 1

    # ワールドの環境光を消す。既定の灰色のままだと、ひだの谷まで
    # 均一に照らされて、布が波板のように平たく見える。
    world = bpy.data.worlds.new("Dark")
    world.use_nodes = True
    for node in world.node_tree.nodes:
        if node.bl_idname == "ShaderNodeBackground":
            sockets = {sk.identifier: sk for sk in node.inputs}
            sockets["Color"].default_value = (0, 0, 0, 1)
            sockets["Strength"].default_value = 0.0
    scene.world = world

    # ピーク時の画面速度が 1920 換算で 37 px/frame 出る。素のままだと
    # 24fps でストロボを起こす。アルファ側も一緒にぼけるので透過は保たれる。
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    if hasattr(scene.render, "motion_blur_position"):
        scene.render.motion_blur_position = "CENTER"
    if hasattr(scene, "cycles") and hasattr(scene.cycles, "motion_blur_position"):
        scene.cycles.motion_blur_position = "CENTER"

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "16"

    cam_data = bpy.data.cameras.new("Camera")
    # 55mm だとほぼ平行投影で、幕が切り抜きに見える。35mm まで寄せると
    # 飾り幕とひだの山谷に奥行きが出る。カメラは水平・正面のままなので
    # 垂直線は倒れない。
    cam_data.lens = CAM_LENS
    cam = bpy.data.objects.new("Camera", cam_data)
    # 幕の全幅 (PANEL_W*2 - OVERLAP*2) が 16:9 の横幅に収まる距離に引く
    half_w = PANEL_W - OVERLAP
    dist = half_w / math.tan(math.atan(18.0 / cam_data.lens))
    # 画角は丈ではなく VIEW_H で決める。ここを丈に紐づけると、
    # 裾を画面の外に出すために丈を伸ばしたときにカメラまで下がって、
    # 上の飾り幕が画面から外れてしまう。
    cam.location = (0.0, -dist, TOP_Z - VIEW_H * 0.52)
    cam.rotation_euler = (math.radians(90), 0, 0)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    # 前上方からの主光源
    # 主光源。斜め上から当てて、しわに陰を付ける。
    # ここは明るさを測って決めた値。Standard のビュー変換では
    # これ以上上げると赤チャンネルが飽和して階調が潰れる。
    add_area(
        "Key", (-5.2, -6.0, 7.4), (-0.6, 0.0, 2.6),
        LOOK["key"], (1.00, 0.97, 0.95), LOOK["key_size"],
    )
    add_area(
        "Fill", (5.6, -5.4, 3.2), (0.8, 0.0, 2.2),
        LOOK["fill"], (1.00, 0.90, 0.88), 5.0,
    )
    add_area(
        "Foot", (0.0, -2.6, -1.2), (0.0, 0.0, 1.6),
        LOOK["foot"], (1.00, 0.44, 0.34), 8.0,
    )
    # 横から浅く舐めるスポット。ひだの肩でパイルが照る。
    # 面光源だけだと velvet がただの赤い面になるので、これだけ足す。
    add_spot(
        "RakeL", (-7.8, -1.6, 3.0), (-0.3, 0.0, 2.4),
        LOOK["rake"], (1.00, 0.84, 0.80), 30, blend=0.75, soft=0.10,
    )
    add_spot(
        "RakeR", (7.8, -1.6, 2.4), (0.3, 0.0, 2.0),
        LOOK["rake"] * 0.83, (1.00, 0.84, 0.80), 30, blend=0.75, soft=0.10,
    )
    return scene



def freeze_flutter(objs, frames, sigma):
    """布の動きを時間方向にならして、細かい揺れを消す。

    布シミュレーションはひだの形を作るのには要るが、そのぶん必ず
    細かい揺れが乗る。減衰を上げても硬さを上げても、揺れより先に
    ひだが壊れる（どちらも実測した）。

    そこで、焼いた結果を頂点ごとに時間方向でならす。ひだの形は
    フレーム間でほとんど変わらないので残り、速く振れている成分だけが
    消える。sigma を上げるほど静かになり、0 でシミュレーションのまま。

    戻り値は {オブジェクト: フレームごとの座標} で、描画の前に
    フレームごとに書き戻して使う。
    """
    import math as _m

    if sigma <= 0:
        return {}

    tracks = {obj: [] for obj in objs}
    for f in range(1, frames + 1):
        bpy.context.scene.frame_set(f)
        # デプスグラフはフレームごとに取り直す。外で 1 回取ったものを
        # 使い回すと布が進まず、どのフレームも同じ形になる。
        dg = bpy.context.evaluated_depsgraph_get()
        for obj in objs:
            ev = obj.evaluated_get(dg)
            me = ev.to_mesh()
            if len(me.vertices) != len(obj.data.vertices):
                raise RuntimeError(
                    f"{obj.name}: 評価後の頂点数が元と違う "
                    f"({len(me.vertices)} != {len(obj.data.vertices)})。"
                    "面を増やす修飾子があると書き戻せない")
            co = [0.0] * (len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            tracks[obj].append(co)
            ev.to_mesh_clear()

    # 重みは片側 2.5σ まで取れば十分。端はフレーム数で打ち切る。
    half = max(1, int(_m.ceil(sigma * 2.5)))
    w = [_m.exp(-0.5 * (d / sigma) ** 2) for d in range(-half, half + 1)]

    out = {}
    for obj, series in tracks.items():
        n = len(series)
        size = len(series[0])
        smoothed = []
        for i in range(n):
            acc = [0.0] * size
            tot = 0.0
            for k, weight in enumerate(w):
                j = i + k - half
                if j < 0 or j >= n:
                    continue
                src = series[j]
                tot += weight
                for v in range(size):
                    acc[v] += src[v] * weight
            smoothed.append([a / tot for a in acc])
        out[obj] = smoothed
    return out


def apply_frozen(frozen, frame):
    """ならした座標をその フレーム の形としてメッシュに書き戻す。

    開く動きはシェイプキーで作っているので、基本メッシュの頂点に
    書いても表示には出ない。シェイプキーのほうに書く必要がある。
    """
    for obj, series in frozen.items():
        idx = min(max(frame - 1, 0), len(series) - 1)
        co = series[idx]
        keys = obj.data.shape_keys
        if keys:
            for kb in keys.key_blocks:
                kb.data.foreach_set("co", co)
        obj.data.vertices.foreach_set("co", co)
        obj.data.update()


def main():
    args = parse_args(sys.argv)
    apply_overrides(args)
    clear_scene()
    scene = setup_scene(args)

    panel_mat = make_velvet(PANEL_W, PANEL_H, "VelvetPanel")
    for name, side in (("CurtainL", -1), ("CurtainR", 1)):
        make_panel(name, side, args).data.materials.append(panel_mat)
    if not args.no_valance:
        val_mat = make_velvet(
            2 * (PANEL_W - OVERLAP + VAL_MARGIN), VAL_H + VAL_DEPTH, "VelvetValance"
        )
        valance = make_valance(args)
        valance.data.materials.append(val_mat)
        if not args.no_trim:
            gold = make_gold()
            braid, drops = make_braid(valance, args)
            braid.data.materials.append(gold)
            # 房は既定で付けない。この寸法では粒にしか見えず、
            # 「金の玉を置いた」ようにしか読めない。縁取りだけのほうが
            # 布の飾りとして素直に見える。
            if args.tassels:
                make_tassels(valance, args, drops).data.materials.append(gold)

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    scene.render.filepath = os.path.join(out, "curtain_")

    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save_blend))

    # モーションブラーはサブフレームで評価されるため、ベイクしていないと
    # 布がフレームごとにずれて結果が再現しなくなる。
    bpy.context.view_layer.update()
    try:
        with bpy.context.temp_override(scene=scene):
            bpy.ops.ptcache.bake_all(bake=True)
    except Exception as exc:  # 失敗しても逐次評価で描けるので止めない
        print(f"[curtain] bake skipped: {exc}")

    # 揺れを消す。焼いた結果を時間方向にならして、布の修飾子を外す。
    cloth_objs = [o for o in bpy.data.objects
                  if any(m.type == "CLOTH" for m in o.modifiers)]
    frozen = freeze_flutter(cloth_objs, args.frames, args.smooth)
    if frozen:
        for o in cloth_objs:
            for m in [m for m in o.modifiers if m.type == "CLOTH"]:
                o.modifiers.remove(m)
            # シェイプキーのアニメーションも外す。ならした座標には
            # 開いた形がもう入っているので、重ねると二重に動く。
            if o.data.shape_keys:
                o.data.shape_keys.animation_data_clear()
                for kb in o.data.shape_keys.key_blocks:
                    kb.value = 0.0
        print(f"[curtain] 揺れをならした: {len(frozen)} 体, sigma={args.smooth}")

    if args.still:
        # 1 枚だけ見るときも、布の状態はその手前まで進めないと出ない
        for f in range(1, args.still + 1):
            scene.frame_set(f)
        apply_frozen(frozen, args.still)
        scene.render.filepath = os.path.join(out, f"still_{args.still:04d}")
        bpy.ops.render.render(write_still=True)
    elif frozen:
        # ならした形はフレームごとに書き戻すので、1 枚ずつ描く
        for f in range(1, args.frames + 1):
            scene.frame_set(f)
            apply_frozen(frozen, f)
            scene.render.filepath = os.path.join(out, f"curtain_{f:04d}")
            bpy.ops.render.render(write_still=True)
    else:
        bpy.ops.render.render(animation=True)

    print(f"[curtain] done -> {out}")


if __name__ == "__main__":
    main()
