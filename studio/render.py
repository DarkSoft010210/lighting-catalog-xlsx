"""Original fixture geometry and product photographs. Optional Blender 5.3 script.

Run with Python 3.13 and bpy installed. The website itself needs no Blender install.
"""

import argparse
import math
from math import cos, sin, tau
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]


def linear(hex_color):
    channels = [int(hex_color[n : n + 2], 16) / 255 for n in (0, 2, 4)]
    return tuple(x / 12.92 if x < 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in channels) + (1,)


def finish(name, rgb, rough=0.42, metal=0, glow=0, grain=0):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = linear(rgb)
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    if glow:
        shader.inputs["Emission Color"].default_value = linear("ffdfaa")
        shader.inputs["Emission Strength"].default_value = glow
    if grain:
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = grain
        noise.inputs["Detail"].default_value = 2.0
        bump = tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.18
        bump.inputs["Distance"].default_value = 0.009
        tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return material


def obj(name, data, at):
    shape = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(shape)
    shape.location = at
    return shape


def coat(shape, material):
    shape.data.materials.append(material)
    for polygon in shape.data.polygons:
        polygon.use_smooth = True
    return shape


def lathe(profile, material, at=(0, 0, 0), folds=0, depth=0.02):
    """Sweep (radius, height) pairs counterclockwise about the vertical axis."""
    n = 2 * folds if folds else 128
    vertices, faces = [], []
    for row, (radius, z) in enumerate(profile):
        for i in range(n):
            angle = i * tau / n
            r = radius + (depth if i % 2 else -depth) if folds else radius
            vertices.append((r * cos(angle), r * sin(angle), z))
            if row:
                a = (row - 1) * n + i
                b = (row - 1) * n + (i + 1) % n
                faces.append((a, b, b + n, a + n))
    mesh = bpy.data.meshes.new("Turned form")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    shape = obj("Turned form", mesh, at)
    coat(shape, material)
    if folds:
        for polygon in mesh.polygons:
            polygon.use_smooth = False
    return shape


def disk(radius, height, bottom, mat, x=0, y=0, bevel=0.008):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=radius, depth=height, location=(x, y, bottom + height / 2))
    shape = bpy.context.object
    coat(shape, mat)
    if bevel:
        edge = shape.modifiers.new("Soft edge", "BEVEL")
        edge.width, edge.segments = min(bevel, radius * 0.55, height * 0.42), 4
        shape.modifiers.new("Normals", "WEIGHTED_NORMAL")
    return shape


def rod(p, q, radius, mat):
    p, q = Vector(p), Vector(q)
    axis = q - p
    part = disk(radius, axis.length, 0, mat, bevel=0.003)
    part.location = (p + q) / 2
    part.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()
    return part


def globe(radius, z, mat, x=0, y=0, scale=1):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=80, ring_count=48, radius=radius, location=(x, y, z))
    shape = coat(bpy.context.object, mat)
    shape.scale.z = scale
    return shape


def ring(radius, tube, z, material, vertical=False, x=0):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=radius, minor_radius=tube, major_segments=96, minor_segments=12, location=(x, 0, z)
    )
    part = coat(bpy.context.object, material)
    if vertical:
        part.rotation_euler.x = math.pi / 2
    return part


def area(at, aim, power, size, tint="fff8ed", height=None):
    data = bpy.data.lights.new("Softbox", type="AREA")
    data.energy = power
    data.shape = "RECTANGLE"
    data.size, data.size_y = size, height or size
    data.color = linear(tint)[:3]
    light = obj("Softbox", data, at)
    light.rotation_euler = (Vector(aim) - light.location).to_track_quat("-Z", "Y").to_euler()


def studio(wall, framing, focus, camera_height=2.1, angle=0.23):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.max_bounces = 5
    scene.cycles.use_denoising = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "WEBP"
    scene.render.image_settings.quality = 90
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    world = bpy.data.worlds.new("Daylight")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.86, 0.9, 1, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.29
    scene.world = world
    camera = obj("Camera", bpy.data.cameras.new("Portrait"), (7 * sin(angle), -7 * cos(angle), camera_height))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = framing
    camera.rotation_euler = (Vector((0, 0, focus)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera

    # A paper sweep catches the real shadows cast by each lamp.
    contour = [(-10, 0), (1.3, 0)]
    contour += [(1.3 + 2.4 * sin(i * tau / 128), 2.4 - 2.4 * cos(i * tau / 128)) for i in range(1, 33)]
    contour.append((3.7, 12))
    points = [(x, y, z) for y, z in contour for x in (-12, 12)]
    quads = [(i, i + 1, i + 3, i + 2) for i in range(0, len(points) - 2, 2)]
    mesh = bpy.data.meshes.new("Cyclorama")
    mesh.from_pydata(points, [], quads)
    mesh.update()
    floor = -4 if camera_height < focus else 0
    coat(obj("Cyclorama", mesh, (0, 0, floor)), finish("Backdrop", wall, 0.85))
    area((-3.2, -3.2, 4.7), (0, 0, 1), 560, 2.15, height=3.4)
    area((3.6, -1.6, 3.9), (0, 0, 1.2), 145, 2.1, "e3ecff", 3.4)
    area((1.1, 1.55, 4.3), (0, 0, 1.1), 245, 1.8, "ffefd8", 2.1)
    return scene


def common():
    return (
        finish("Brushed brass", "c79a5e", 0.27, 0.88, grain=175),
        finish("Blackened steel", "32312e", 0.28, 0.52, grain=140),
        finish("Opal glass", "fcf4e3", 0.26, glow=0.52),
        finish("Cable", "232320", 0.69),
    )


def plisse():
    scene = studio("ddd5c7", 2.85, 0.99, 2.55)
    brass, _, glass, cord = common()
    orange = finish("Paprika enamel", "cb461c", 0.19, 0.23)
    paper = finish("Pleated ivory", "ffebc5", 0.65, glow=0.095, grain=180)
    disk(0.308, 0.037, 0.002, cord)
    lathe(
        [
            (0.008, 0.025),
            (0.31, 0.025),
            (0.343, 0.029),
            (0.358, 0.04),
            (0.363, 0.068),
            (0.359, 0.105),
            (0.339, 0.253),
            (0.295, 0.434),
            (0.24, 0.57),
            (0.202, 0.663),
            (0.186, 0.738),
            (0.184, 0.799),
            (0.174, 0.814),
            (0.16, 0.827),
            (0.015, 0.83),
        ],
        orange,
    )
    disk(0.121, 0.045, 0.825, brass)
    disk(0.048, 0.43, 0.856, brass)
    globe(0.173, 1.32, glass)
    lathe(
        [(0.923, 1.077), (0.923, 1.095), (0.454, 1.976), (0.45, 1.986), (0.437, 1.983), (0.906, 1.09), (0.923, 1.077)],
        paper,
        folds=76,
        depth=0.024,
    )
    ring(0.922, 0.012, 1.081, paper)
    ring(0.453, 0.011, 1.982, paper)
    disk(0.021, 0.055, 0.745, brass, 0.028, -0.184)
    return scene


def orbit():
    scene = studio("ccd3cd", 3.34, 2.0, 0.64, 0.25)
    brass, steel, glass, cord = common()
    dark = finish("Graphite lacquer", "343c40", 0.24, 0.45, grain=130)
    disk(0.014, 3, 2.6, cord)
    disk(0.06, 0.23, 2.42, brass)
    disk(0.18, 0.2, 2.266, dark, bevel=0.038)
    lathe(
        [
            (0.065, 2.025),
            (0.85, 1.976),
            (1.13, 1.952),
            (1.192, 1.953),
            (1.205, 1.97),
            (1.198, 1.998),
            (1.164, 2.022),
            (0.78, 2.169),
            (0.51, 2.262),
            (0.281, 2.333),
            (0.155, 2.346),
            (0.052, 2.34),
        ],
        dark,
    )
    lathe(
        [(0.17, 1.996), (0.82, 1.958), (1.147, 1.949), (1.172, 1.956), (1.15, 1.972), (0.35, 2.042), (0.14, 2.049)],
        brass,
    )
    disk(0.34, 0.135, 1.862, steel, bevel=0.035)
    globe(0.356, 1.78, glass, scale=0.91)
    return scene


def loop():
    scene = studio("d9d3c7", 3.6, 1.36, 2.47, 0.44)
    brass, steel, glass, _ = common()
    olive = finish("Olive stone", "6d7354", 0.36, 0.12, grain=100)
    disk(0.355, 0.045, 0.002, steel)
    disk(0.367, 0.123, 0.04, olive, bevel=0.025)
    disk(0.072, 0.065, 0.154, brass)
    disk(0.027, 1.49, 0.19, brass)
    ring(0.61, 0.024, 2.17, brass, vertical=True)
    disk(0.05, 0.19, 1.55, olive)
    globe(0.308, 1.99, glass)
    return scene


def dome():
    scene = studio("d9d4c9", 2.94, 0.94, 2.81, 0.10)
    brass, _, glass, cord = common()
    cobalt = finish("Cobalt enamel", "204790", 0.22, 0.21)
    disk(0.487, 0.05, 0, cord)
    lathe(
        [
            (0.02, 0.034),
            (0.487, 0.034),
            (0.521, 0.045),
            (0.525, 0.08),
            (0.505, 0.111),
            (0.395, 0.143),
            (0.352, 0.18),
            (0.317, 0.244),
            (0.277, 0.455),
            (0.222, 0.845),
            (0.207, 1.175),
            (0.192, 1.205),
            (0.01, 1.211),
        ],
        cobalt,
    )
    disk(0.214, 0.03, 1.055, brass)
    globe(0.26, 1.235, glass)
    profile = [(0.982, 1.016), (0.996, 1.018), (1, 1.041)]
    profile.extend((cos(i * tau / 120), 1.04 + 0.808 * sin(i * tau / 120)) for i in range(1, 31))
    lathe(profile, cobalt)
    ring(0.991, 0.012, 1.025, cobalt)
    disk(0.31, 0.035, 1.827, cobalt)
    # Pull chain and toggle at the edge of the shade.
    rod((0.49, -0.366, 0.614), (0.49, -0.366, 1.163), 0.006, brass)
    globe(0.037, 0.616, brass, 0.49, -0.366)
    return scene


def rice():
    scene = studio("c1c6be", 3.2, 1.97, 1.57, 0.04)
    _, steel, _, cord = common()
    parchment = finish("Rice paper", "f9edda", 0.71, glow=0.24, grain=120)
    rib = finish("Rattan", "bd9869", 0.56)
    disk(0.012, 3.0, 2.55, cord)
    disk(0.104, 0.145, 2.685, steel)
    profile = []
    for i in range(65):
        x = i / 64
        z = 1.117 + 1.62 * x
        r = 0.176 + 0.845 * (sin(x * math.pi) ** 0.68) * (1.085 - 0.19 * x)
        profile.append((r, z))
        if i % 4 == 0:
            ring(r, 0.006, z, rib)
    lathe(profile, parchment)
    disk(0.183, 0.022, 1.099, steel)
    disk(0.19, 0.035, 2.723, steel)
    return scene


def torch():
    scene = studio("d0cfc9", 3.73, 1.407, 2.69, 0.18)
    brass, steel, glass, _ = common()
    burgundy = finish("Lacquered oxblood", "77282d", 0.24, 0.26)
    cream = finish("Oyster white", "ffe5bb", 0.38, 0.08, 0.045)
    disk(0.38, 0.026, 0.004, steel)
    disk(0.398, 0.066, 0.029, burgundy, bevel=0.014)
    disk(0.055, 0.085, 0.09, brass)
    disk(0.025, 2.526, 0.15, burgundy)
    disk(0.097, 0.096, 2.416, brass)
    globe(0.242, 2.61, glass)
    lathe(
        [
            (0.065, 2.415),
            (0.133, 2.432),
            (0.22, 2.485),
            (0.665, 2.847),
            (0.686, 2.88),
            (0.686, 2.896),
            (0.655, 2.896),
            (0.615, 2.869),
            (0.145, 2.497),
            (0.055, 2.48),
        ],
        cream,
    )
    ring(0.685, 0.009, 2.894, brass)
    rod((-0.146, 0, 2.132), (0.15, 0, 2.132), 0.012, brass)
    return scene


def tiers():
    scene = studio("d7d0c9", 3.12, 1.98, 1.38, 0.46)
    brass, _, glass, cord = common()
    red = finish("Oxide red", "ad3923", 0.32, 0.25, grain=115)
    saffron = finish("Apricot", "e78343", 0.29, 0.14)
    disk(0.015, 3, 2.64, cord)
    disk(0.055, 1.38, 1.373, brass)
    for size, base, material in [(0.575, 1.405, red), (0.84, 1.768, saffron), (1.064, 2.126, red)]:
        lathe(
            [
                (0.11, base + 0.194),
                (size - 0.03, base - 0.009),
                (size, base),
                (size, base + 0.027),
                (size - 0.046, base + 0.071),
                (0.261, base + 0.288),
                (0.181, base + 0.305),
                (0.057, base + 0.302),
            ],
            material,
        )
    disk(0.178, 0.185, 2.406, red)
    disk(0.053, 0.133, 2.58, brass)
    globe(0.228, 1.317, glass)
    return scene


def pair():
    scene = studio("cacbca", 3.705, 1.44, 2.76, 0.46)
    brass, steel, glass, _ = common()
    disk(0.416, 0.075, 0, steel, bevel=0.016)
    disk(0.089, 0.035, 0.068, brass)
    disk(0.031, 2.492, 0.095, steel)
    for sign, z in ((1, 1.867), (-1, 2.527)):
        rod((0, 0, z), (0.411 * sign, 0, z), 0.023, steel)
        rod((0.146 * sign, 0, z), (0.263 * sign, 0, z), 0.069, brass)
        globe(0.329, z, glass, 0.497 * sign)
    globe(0.033, 2.582, brass)
    return scene


def task():
    scene = studio("d6d2c4", 3.08, 1.1, 2.641, -0.34)
    brass, steel, glass, cord = common()
    moss = finish("Sage enamel", "71816a", 0.265, 0.28)
    disk(0.44, 0.043, 0.005, cord, -0.184)
    disk(0.463, 0.085, 0.04, moss, -0.184, bevel=0.022)
    disk(0.077, 0.127, 0.106, brass, -0.39)
    rod((-0.39, 0, 0.209), (-0.643, 0, 1.346), 0.041, moss)
    rod((-0.643, 0, 1.346), (0.284, 0, 1.893), 0.038, moss)
    for x, z in ((-0.643, 1.346), (-0.39, 0.202), (0.284, 1.896)):
        rod((x, -0.072, z), (x, 0.074, z), 0.07, brass)
        rod((x, -0.077, z), (x, -0.059, z), 0.031, steel)
    joint = Vector((0.284, 0, 1.896))
    normal = Vector((-0.525, 0.19, 0.853)).normalized()
    rod(joint, joint + normal * 0.21, 0.089, moss)
    head = lathe(
        [
            (0.443, -0.608),
            (0.453, -0.606),
            (0.458, -0.591),
            (0.454, -0.55),
            (0.224, -0.113),
            (0.18, -0.045),
            (0.133, -0.008),
            (0.09, 0.005),
            (0.047, 0.005),
        ],
        moss,
    )
    head.location = joint
    head.rotation_euler = normal.to_track_quat("Z", "Y").to_euler()
    center = joint - 0.45 * normal
    globe(0.215, center.z, glass, center.x, center.y)
    return scene


MODELS = {
    "T01": plisse,
    "P02": orbit,
    "F03": loop,
    "T04": dome,
    "P05": rice,
    "F06": torch,
    "P07": tiers,
    "F08": pair,
    "T09": task,
}


def render(name, width, samples, destination):
    scene = MODELS[name]()
    scene.cycles.samples = samples
    scene.render.resolution_x = width
    scene.render.resolution_y = round(width * 1.1)
    destination.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str((destination / (name + ".webp")).resolve())
    bpy.ops.render.render(write_still=True)
    print("Rendered", name, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--models", nargs="+", choices=list(MODELS), default=list(MODELS))
    cli.add_argument("--width", type=int, default=960)
    cli.add_argument("--samples", type=int, default=30)
    cli.add_argument("--out", type=Path, default=ROOT / "docs" / "images")
    args = cli.parse_args()
    for model in args.models:
        render(model, args.width, args.samples, args.out)
