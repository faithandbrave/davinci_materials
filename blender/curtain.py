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
    p.add_argument("--frames", type=int, default=120)
    p.add_argument("--settle", type=int, default=10, help="開き始めるまでの静止フレーム")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--samples", type=int, default=32)
    p.add_argument("--subdiv-x", type=int, default=84)
    p.add_argument("--subdiv-z", type=int, default=60)
    p.add_argument("--pleats", type=int, default=9)
    p.add_argument("--still", type=int, default=0, help="この 1 フレームだけ書き出す")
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
    p.add_argument("--save-blend", default="")
    return p.parse_args(argv)


# ------------------------------------------------------------ 寸法の定義

PANEL_W = 3.9  # 1 枚の幅
PANEL_H = 5.3  # 丈。画面下端より下まで垂らす
TOP_Z = 5.05  # 吊り元の高さ。画面上端より上に出して、吊り元を見せない
OVERLAP = 0.12  # 左右が中央で重なる量
PLEAT_AMP = 0.56  # 吊った状態のひだの深さ（--pleat-amp で上書き）
GATHER = 0.21  # 開ききったとき、幅が何倍まで縮むか
PULL_OUT = 0.14  # 寄せた束を外へ逃がす量。市販の幕素材は左右に脚を残す
HEM = 0.11  # 裾の折り返し。重りの代わりに生地を二重にする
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
    global PLEAT_AMP, PLEAT_FACE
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

#: 寄せたときのひだの深さの倍率は固定値にせず、上端の弧長が変わらない値を解く。
#: ここを決め打ちにすると、ピン留めした上端が布を引き伸ばして帆のように張る。

# 上部の飾り幕
VAL_H = 1.30  # 丈
VAL_DEPTH = 0.46  # 裾の波の深さ
VAL_SCALLOPS = 7  # 波の数
VAL_PLEATS = 14  # ひだの数。スカラップの 2 倍にして、山と谷にひだを登録させる
VAL_PLEAT_AMP = 0.115
VAL_Y = -0.46  # 幕より手前に出す（カメラは -Y 側）
VAL_MARGIN = 0.40  # 左右に広げる量

#: 開き方の抑揚。(フレーム, シェイプキーの値, ハンドル)。
#: 正規化した進行で書くと、頭と尻の死んだ時間が見えなくなるのでフレームで書く。
#: 値 0.165 を下回る区間は画面上まったく変化しないので、溜めのあとは
#: いきなりそこへ飛ばす。そうしないと冒頭 1 秒以上が静止画になる。
OPEN_KEYS = (
    (1, 0.000, "AUTO_CLAMPED"),
    (6, 0.000, "AUTO_CLAMPED"),
    (11, -0.060, "AUTO_CLAMPED"),  # 溜め。いったん内へ引き締める
    # 画面が動き出すのはシェイプキー 0.3 付近から。そこまでを長く取ると
    # 冒頭が静止画になるので、溜めの直後に一気に飛ばす。
    (17, 0.300, "VECTOR"),
    (26, 0.470, "VECTOR"),
    (36, 0.730, "VECTOR"),  # 加速
    (47, 0.960, "VECTOR"),
    (55, 1.050, "AUTO_CLAMPED"),  # 行き過ぎ。大きくすると布が振り回される
    (65, 0.978, "AUTO_CLAMPED"),  # 戻り
    (75, 1.006, "AUTO_CLAMPED"),  # 小さく二度目
    (88, 1.000, "AUTO_CLAMPED"),  # 収まり
)
#: 右の幕は少し遅れて、締まりもわずかに緩い。完全に同時だと機械に見える。
SIDE_DELAY = {-1: 0, 1: 3}
SIDE_GAIN = {-1: 1.0, 1: 0.97}



#: 左右で本数と位相を変える。完全な鏡像だと一目で CG に見える。
SIDE_PLEATS = {-1: 10, 1: 9}
SIDE_PHASE = {-1: 0.0, 1: 1.37}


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

    # 裾ほど深く、本数は減る（低い周波数を混ぜる）
    depth = 0.78 + 0.62 * v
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
    # 吊り込みの個体差。左右の高さをわずかに変える
    top_z = TOP_Z - (0.015 if side < 0 else 0.0)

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
            verts.append((x, pleat_depth(u, v, pleats, phase0) + y_off, z))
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

    # 上端をピン留めする。1 行だけ固定して次の行をいきなり自由にすると、
    # レール直下で布が裂けたように折れるので、3 行かけて羽根付けする。
    group = obj.vertex_groups.new(name="pin")
    for weight, row in PIN_ROWS:
        group.add([row * (nx + 1) + i for i in range(nx + 1)], weight, "REPLACE")

    # 折り返した裾は曲げだけ硬くする。芯地を入れた裾の代わり。
    hem_rows = [i for i, (_, y_off, _) in enumerate(rows) if y_off > 0.0]
    hem_group = obj.vertex_groups.new(name="hem")
    if hem_rows:
        hem_group.add(
            [r * (nx + 1) + i for r in hem_rows for i in range(nx + 1)], 1.0, "REPLACE"
        )

    # 開いた状態をシェイプキーで作る。動かすのはピン留めした行だけで、
    # 残りはシミュレーションが引きずってくれる。
    obj.shape_key_add(name="Basis", from_mix=False)
    key = obj.shape_key_add(name="Open", from_mix=False)
    amp = solve_gather_amp(x_inner, x_outer, side, pleats, phase0)
    print(f"[curtain] {name}: gather amp = {amp:.3f}")
    anchor = x_outer + side * PULL_OUT
    for ix in range(nx + 1):
        u = ix / nx
        x = x_inner + (x_outer - x_inner) * u
        gx = anchor + (x - x_outer) * GATHER
        gy = amp * pleat_depth(u, 0.0, pleats, phase0)
        dx, dy = gx - x, gy - pleat_depth(u, 0.0, pleats, phase0)
        for weight, row in PIN_ROWS:
            idx = row * (nx + 1) + ix
            bx, by, bz = verts[idx]
            scale = PIN_OPEN_SCALE[row]
            key.data[idx].co = (bx + dx * scale, by + dy * scale, bz)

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
    s.mass = 0.55  # 重いベルベット。質量と剛性の比が垂れ方を決める
    # 伸びと縮みは非対称にする。布は伸びないが、縮むときは座屈する。
    # 同じ値にすると、寄せたときに座屈せず引き伸ばされて帆になる。
    s.tension_stiffness = 40.0
    s.compression_stiffness = 3.0
    s.shear_stiffness = 5.0
    s.bending_stiffness = 1.5  # 低すぎると裾が巻き上がって旗のように暴れる
    s.air_damping = 2.6  # 速い動きで布が振り回されるのを抑える
    s.vertex_group_mass = "pin"
    s.pin_stiffness = 1.0
    if hem_rows:
        s.vertex_group_bending = "hem"
        s.bending_stiffness_max = 9.0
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
    S["Base Color"].default_value = (0.95, 0.70, 0.28, 1.0)
    S["Metallic"].default_value = 1.0
    S["Roughness"].default_value = 0.28
    if "Anisotropic" in S:
        S["Anisotropic"].default_value = 0.55
    return mat


def valance_hem(u: float, half: float, base: float):
    """飾り幕の裾の 1 点。make_valance と同じ式を使う。"""
    x = -half + 2 * half * u
    frac = (u * VAL_SCALLOPS) % 1.0
    z = base - VAL_DEPTH * math.sin(math.pi * frac) ** 0.72
    y = VAL_Y + VAL_PLEAT_AMP * math.sin(2 * math.pi * VAL_PLEATS * u)
    return x, y, z


def make_fringe(valance, args, cords=900, length=0.235):
    """飾り幕の裾に下がる金のブリオンフリンジ。

    劇場の緞帳で、誰が見ても高級だと分かる唯一の記号がこれ。全フレームに
    写り続けるうえ、波形の谷の継ぎ目も隠してくれる。

    1 本ずつ物理計算すると重いので、静的な房として作って
    Surface Deform で飾り幕に貼り付け、布と一緒に動かす。
    """
    half = PANEL_W - OVERLAP + VAL_MARGIN
    base = TOP_Z + 0.32 - VAL_H
    rnd = random.Random(4517)

    verts, faces = [], []
    radius = 0.0082
    for i in range(cords):
        u = (i + 0.5) / cords
        x, y, z = valance_hem(u, half, base)
        drop = length * rnd.uniform(0.86, 1.14)
        tilt = math.radians(rnd.uniform(-7.0, 7.0))
        sway = math.radians(rnd.uniform(2.0, 9.0))
        tipx = x + drop * math.sin(tilt)
        tipy = y + drop * math.sin(sway)
        tipz = z - drop * math.cos(tilt)
        n = len(verts)
        for k in range(5):
            a = 2 * math.pi * k / 5
            verts.append((x + radius * math.cos(a), y + radius * math.sin(a), z))
        verts.append((tipx, tipy, tipz))
        for k in range(5):
            faces.append((n + k, n + (k + 1) % 5, n + 5))

    mesh = bpy.data.meshes.new("Fringe")
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new("Fringe", mesh)
    bpy.context.collection.objects.link(obj)

    mod = obj.modifiers.new("Follow", "SURFACE_DEFORM")
    mod.target = valance
    try:
        with bpy.context.temp_override(object=obj, active_object=obj,
                                       selected_objects=[obj]):
            bpy.ops.object.surfacedeform_bind(modifier="Follow")
    except Exception as exc:
        print(f"[curtain] fringe bind 失敗、静止のまま続行: {exc}")
    return obj


def make_tassels(valance, args, length=0.40):
    """波形の谷ごとに下がる房飾り。

    谷の継ぎ目は sin の折り返しで微分が不連続になり、どうしても角が出る。
    実物はそこに必ず房を下げて隠してある。
    """
    half = PANEL_W - OVERLAP + VAL_MARGIN
    base = TOP_Z + 0.32 - VAL_H
    rnd = random.Random(99)
    verts, faces = [], []

    for s_i in range(VAL_SCALLOPS + 1):
        u = s_i / VAL_SCALLOPS
        u = min(max(u, 0.002), 0.998)
        x, y, z = valance_hem(u, half, base)
        head_r, head_h = 0.058, 0.095
        n0 = len(verts)
        # 房の頭。潰した球の代わりに、輪を 3 段積む
        rings = ((0.55, 0.0), (1.0, -head_h * 0.45), (0.42, -head_h))
        for rr, dz in rings:
            for k in range(10):
                a = 2 * math.pi * k / 10
                verts.append(
                    (x + head_r * rr * math.cos(a),
                     y + head_r * rr * math.sin(a), z + dz)
                )
        for r in range(2):
            for k in range(10):
                a0 = n0 + r * 10 + k
                a1 = n0 + r * 10 + (k + 1) % 10
                faces.append((a0, a1, a1 + 10, a0 + 10))
        # 房のスカート
        skirt_top = z - head_h
        for j in range(26):
            a = 2 * math.pi * j / 26
            rr = head_r * 0.80
            sx = x + rr * math.cos(a)
            sy = y + rr * math.sin(a)
            drop = length * rnd.uniform(0.82, 1.0)
            m = len(verts)
            verts.append((sx, sy, skirt_top))
            verts.append((sx * 1.02, sy * 1.02, skirt_top - drop * 0.55))
            verts.append((sx * 0.96, sy * 0.96, skirt_top - drop))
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
        print(f"[curtain] tassel bind 失敗、静止のまま続行: {exc}")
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
            verts.append((x, y, z))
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
    cam_data.lens = 35
    cam = bpy.data.objects.new("Camera", cam_data)
    # 幕の全幅 (PANEL_W*2 - OVERLAP*2) が 16:9 の横幅に収まる距離に引く
    half_w = PANEL_W - OVERLAP
    dist = half_w / math.tan(math.atan(18.0 / cam_data.lens))
    # 画面の上端が吊り元より下、下端が裾より上に来る高さに置く
    cam.location = (0.0, -dist, TOP_Z - PANEL_H * 0.52)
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
            make_fringe(valance, args).data.materials.append(gold)
            make_tassels(valance, args).data.materials.append(gold)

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

    if args.still:
        # 1 枚だけ見るときも、布の状態はその手前まで進めないと出ない
        for f in range(1, args.still + 1):
            scene.frame_set(f)
        scene.render.filepath = os.path.join(out, f"still_{args.still:04d}")
        bpy.ops.render.render(write_still=True)
    else:
        bpy.ops.render.render(animation=True)

    print(f"[curtain] done -> {out}")


if __name__ == "__main__":
    main()
