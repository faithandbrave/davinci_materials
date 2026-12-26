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
    p.add_argument("--save-blend", default="")
    return p.parse_args(argv)


# ------------------------------------------------------------ 寸法の定義

PANEL_W = 3.9  # 1 枚の幅
PANEL_H = 5.3  # 丈。画面下端より下まで垂らす
TOP_Z = 5.05  # 吊り元の高さ。画面上端より上に出して、吊り元を見せない
OVERLAP = 0.12  # 左右が中央で重なる量
PLEAT_AMP = 0.105  # 吊った状態のひだの深さ
GATHER = 0.16  # 開ききったとき、幅が何倍まで縮むか
PULL_OUT = 0.55  # 寄せた束を画面の外へさらに逃がす量
GATHER_AMP = 3.4  # 寄せたときのひだの深さの倍率


def pleat_depth(u: float, v: float, pleats: int) -> float:
    """ひだの深さ。位相と振幅をゆっくり揺らして、不揃いな布に見せる。"""
    phase = 0.55 * math.sin(2 * math.pi * 1.7 * u + 0.9)
    amp = 1.0 + 0.42 * math.sin(2 * math.pi * 2.3 * u + 2.1)
    amp *= 1.0 + 0.18 * math.sin(2 * math.pi * 5.1 * u)
    return PLEAT_AMP * amp * math.sin(2 * math.pi * pleats * u + phase) * (1.0 - 0.32 * v)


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
    # 内側の端が中央（x=0）を OVERLAP ぶん越える位置に来るようにする
    x_inner = -side * OVERLAP
    x_outer = side * PANEL_W - side * OVERLAP

    verts, faces = [], []
    for iz in range(nz + 1):
        v = iz / nz
        z = TOP_Z - PANEL_H * v
        for ix in range(nx + 1):
            u = ix / nx
            x = x_inner + (x_outer - x_inner) * u
            # 吊った状態のひだ。下にいくほど浅くなる。
            # きれいな正弦波のままだと波板にしか見えないので、
            # 周期と深さを低い周波数で揺らして不揃いにする。
            y = pleat_depth(u, v, args.pleats)
            verts.append((x, y, z))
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

    # 上端だけをピン留めする
    group = obj.vertex_groups.new(name="pin")
    group.add(list(range(nx + 1)), 1.0, "REPLACE")

    # 開いた状態を シェイプキーで作る。動かすのは上端だけで、
    # 残りはシミュレーションが引きずってくれる。
    obj.shape_key_add(name="Basis", from_mix=False)
    key = obj.shape_key_add(name="Open", from_mix=False)
    for ix in range(nx + 1):
        u = ix / nx
        x = x_inner + (x_outer - x_inner) * u
        # 外端を支点に幅を縮めたうえで、束ごと画面の外へ逃がす。
        # 縮めるだけだと、垂れた裾が振り子のように中央へ残ってしまう。
        anchor = x_outer + side * PULL_OUT
        nx_pos = anchor + (x - x_outer) * GATHER
        ny = GATHER_AMP * pleat_depth(u, 0.0, args.pleats)
        key.data[ix].co = (nx_pos, ny, TOP_Z)

    start = args.settle
    end = args.frames - 22
    key.value = 0.0
    key.keyframe_insert("value", frame=start)
    key.value = 1.0
    key.keyframe_insert("value", frame=end)
    for fc in action_fcurves(obj.data.shape_keys.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.easing = "EASE_IN_OUT"

    mod = obj.modifiers.new("Cloth", "CLOTH")
    s = mod.settings
    s.quality = 8
    s.mass = 0.30
    s.tension_stiffness = 14
    s.compression_stiffness = 14
    s.shear_stiffness = 6
    s.bending_stiffness = 2.2
    s.air_damping = 1.3
    s.vertex_group_mass = "pin"
    s.pin_stiffness = 1.0
    col = mod.collision_settings
    col.use_self_collision = True
    col.self_distance_min = 0.006
    col.self_friction = 4.0
    col.collision_quality = 3
    mod.point_cache.frame_start = 1
    mod.point_cache.frame_end = args.frames

    obj.modifiers.new("Smooth", "SUBSURF").levels = 0
    obj.modifiers["Smooth"].render_levels = 1

    for poly in mesh.polygons:
        poly.use_smooth = True
    return obj


def make_velvet() -> bpy.types.Material:
    """ビロード。拡散は暗く、斜めから見たときだけ赤く照る。"""
    mat = bpy.data.materials.new("Velvet")
    mat.use_nodes = True
    # Blender の UI 言語によってノード名もソケット名も訳される。
    # 変わらないのは bl_idname と identifier なので、そちらで引く。
    bsdf = next(
        n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    sockets = {s.identifier: s for s in bsdf.inputs}

    def put(name, value):
        if name in sockets:
            sockets[name].default_value = value

    # ビロードは拡散をほとんど返さない。見えている赤はほぼ sheen の反射。
    put("Base Color", (0.042, 0.0022, 0.0030, 1.0))
    put("Roughness", 0.95)
    put("Specular IOR Level", 0.18)
    put("Sheen Weight", 1.0)
    put("Sheen Roughness", 0.22)
    put("Sheen Tint", (1.0, 0.16, 0.14, 1.0))
    return mat


def add_light(name, loc, rot, energy, color, size):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = color
    data.size = size
    obj = bpy.data.objects.new(name, data)
    obj.location = loc
    obj.rotation_euler = rot
    bpy.context.collection.objects.link(obj)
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

    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = args.samples
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = True

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"

    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens = 55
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
    add_light(
        "Key", (-1.8, -6.5, 6.2), (math.radians(52), 0, math.radians(-14)),
        1500, (1.0, 0.93, 0.86), 4.5,
    )
    # 反対側からの弱い補助光
    add_light(
        "Fill", (3.4, -6.0, 3.4), (math.radians(74), 0, math.radians(26)),
        380, (1.0, 0.88, 0.82), 6.0,
    )
    # フットライト。足元から暖かく照らす
    add_light(
        "Foot", (0.0, -2.6, -1.2), (math.radians(-58), 0, 0),
        950, (1.0, 0.62, 0.34), 8.0,
    )
    return scene


def main():
    args = parse_args(sys.argv)
    clear_scene()
    scene = setup_scene(args)

    velvet = make_velvet()
    for name, side in (("CurtainL", -1), ("CurtainR", 1)):
        obj = make_panel(name, side, args)
        obj.data.materials.append(velvet)

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    scene.render.filepath = os.path.join(out, "curtain_")

    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save_blend))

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
