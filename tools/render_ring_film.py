"""Ray-trace the two short films of the web app's opening page with Blender (free, no AI service).

The ring is our HALO-01 design: one centre stone and twelve accents at the design's own proportions.
  loop   the finished ring sways in front of the camera and ends where it began
  story  the stones fly in, seat H05 stays empty, a ring of light finds it, the last stone lands

Blender is only needed to make the films, not to run the app, so it is not in requirements.txt:
  python3.11 -m venv blender-env, then in it: pip install bpy==5.0.1
  python tools/render_ring_film.py loop --out <folder> [--frames 0 47] [--width 1280] [--samples 40]
Then make the files in web/public/film/ with ffmpeg (every frame of `story` is a key frame, so scrolling can jump):
  ffmpeg -framerate 24 -i loop/%04d.png -c:v libvpx-vp9 -b:v 0 -crf 30 -pix_fmt yuv420p loop.webm
  ffmpeg -framerate 24 -i story/%04d.png -c:v libvpx-vp9 -b:v 0 -crf 34 -g 1 -pix_fmt yuv420p story.webm
  ffmpeg -i loop/0000.png -q:v 3 loop.jpg   (story-start.jpg: story/0000.png, story.jpg: story/0092.png)
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import bpy  # isort: skip  (bpy must come first: it brings bmesh and mathutils along)
import bmesh
from mathutils import Vector

FRAMES = {"loop": 120, "story": 120}
TAU = math.tau
# HALO-01 in units of the centre stone's radius (from data/designs/HALO-01/spec.json)
ACCENTS, ACCENT_R, ACCENT_AT, HEAD_R = 12, 0.236, 1.396, 1.75
EMPTY = 4  # index of H05, clockwise from the top


def ease(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# --- geometry ------------------------------------------------------------------------------------------------
def brilliant() -> bpy.types.Mesh:
    """A round brilliant cut with radius 1: a cylinder cut by the 57 planes of the real cut."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=1, radius2=1, depth=4)
    g, h = 0.02, 0.33  # half girdle, crown height
    main, star, upper, pav, lower = (math.radians(a) for a in (34.5, 22, 41, 40.8, 42.3))
    d_main = math.sin(main) + math.cos(main) * g
    table = (d_main - math.cos(main) * h) / math.sin(main)
    cuts = [((0, 0, 1), h)]

    def add(angle: float, count: int, offset: float, d: float, down: bool = False) -> None:
        for i in range(count):
            a = TAU * (i + offset) / count
            z = -math.cos(angle) if down else math.cos(angle)
            cuts.append(((math.sin(angle) * math.cos(a), math.sin(angle) * math.sin(a), z), d))

    add(main, 8, 0, d_main)
    add(star, 8, 0.5, math.sin(star) * table * math.cos(TAU / 16) + math.cos(star) * h)
    add(upper, 16, 0.5, math.sin(upper) * math.cos(TAU / 32) + math.cos(upper) * g)
    add(pav, 8, 0, math.sin(pav) + math.cos(pav) * g, down=True)
    add(lower, 16, 0.5, math.sin(lower) * math.cos(TAU / 32) + math.cos(lower) * g, down=True)
    for normal, d in cuts:
        n = Vector(normal)
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        cut = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=n * d, plane_no=n, clear_outer=True)
        edges = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if edges:
            bmesh.ops.contextual_create(bm, geom=edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("brilliant")
    bm.to_mesh(mesh)
    return mesh


def add_object(name: str, mesh, material, parent=None):
    ob = bpy.data.objects.new(name, mesh)
    ob.data.materials.clear()
    ob.data.materials.append(material)
    bpy.context.collection.objects.link(ob)
    ob.parent = parent
    return ob


def lathe(name: str, profile: list[tuple[float, float]], material, parent, steps: int = 160):
    """Turn a closed (radius, height) outline around the z axis."""
    n = len(profile)
    verts = [(r * math.cos(TAU * s / steps), r * math.sin(TAU * s / steps), z) for s in range(steps) for r, z in profile]
    faces = [(s * n + i, s * n + (i + 1) % n, ((s + 1) % steps) * n + (i + 1) % n, ((s + 1) % steps) * n + i)
             for s in range(steps) for i in range(n)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    ob = add_object(name, mesh, material, parent)
    bevel = ob.modifiers.new("bevel", "BEVEL")
    bevel.width, bevel.segments, bevel.limit_method = 0.02, 3, "ANGLE"
    for p in mesh.polygons:
        p.use_smooth = True
    ob.modifiers.new("normals", "WEIGHTED_NORMAL")
    return ob


def ball(r: float, at, material, parent, squash: float = 1.0):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=32, ring_count=16, location=at)
    ob = bpy.context.object
    ob.scale.z = squash
    bpy.ops.object.shade_smooth()
    ob.data.materials.append(material)
    ob.parent = parent
    return ob


# --- look ----------------------------------------------------------------------------------------------------
def node_material(name: str):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, m.node_tree.nodes, m.node_tree.links


def diamond():
    """Three glasses, one per colour, that bend light a little differently: this gives the coloured fire."""
    m, nodes, links = node_material("diamond")
    out = nodes.new("ShaderNodeOutputMaterial")
    total = None
    for colour, ior in (((1, 0, 0, 1), 2.38), ((0, 1, 0, 1), 2.42), ((0, 0, 1, 1), 2.475)):
        glass = nodes.new("ShaderNodeBsdfGlass")
        glass.inputs["Color"].default_value, glass.inputs["IOR"].default_value = colour, ior
        glass.inputs["Roughness"].default_value = 0
        if total is None:
            total = glass
        else:
            add = nodes.new("ShaderNodeAddShader")
            links.new(total.outputs[0], add.inputs[0])
            links.new(glass.outputs[0], add.inputs[1])
            total = add
    links.new(total.outputs[0], out.inputs["Surface"])
    return m


def platinum():
    m, nodes, links = node_material("platinum")
    out, metal = nodes.new("ShaderNodeOutputMaterial"), nodes.new("ShaderNodeBsdfPrincipled")
    metal.inputs["Base Color"].default_value = (0.86, 0.87, 0.9, 1)
    metal.inputs["Metallic"].default_value, metal.inputs["Roughness"].default_value = 1, 0.2
    links.new(metal.outputs[0], out.inputs["Surface"])
    return m


def light_material(name: str, colour, strength: float):
    m, nodes, links = node_material(name)
    out, emit = nodes.new("ShaderNodeOutputMaterial"), nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value, emit.inputs["Strength"].default_value = (*colour, 1), strength
    links.new(emit.outputs[0], out.inputs["Surface"])
    return m, emit


def world() -> None:
    """The camera sees a deep blue backdrop; the stones and the metal see a studio with bright panels."""
    w = bpy.data.worlds.new("studio")
    bpy.context.scene.world = w
    w.use_nodes = True
    n, link = w.node_tree.nodes, w.node_tree.links
    n.clear()
    out, mix, path = n.new("ShaderNodeOutputWorld"), n.new("ShaderNodeMixShader"), n.new("ShaderNodeLightPath")
    seen, lit = n.new("ShaderNodeBackground"), n.new("ShaderNodeBackground")
    screen, ramp, sub, length = (n.new(x) for x in ("ShaderNodeTexCoord", "ShaderNodeValToRGB", "ShaderNodeVectorMath", "ShaderNodeVectorMath"))
    sub.operation, length.operation = "SUBTRACT", "LENGTH"
    sub.inputs[1].default_value = (0.66, 0.5, 0)  # the glow sits behind the ring
    link.new(screen.outputs["Window"], sub.inputs[0])
    link.new(sub.outputs[0], length.inputs[0])
    link.new(length.outputs["Value"], ramp.inputs[0])
    ramp.color_ramp.interpolation = "EASE"
    a, b = ramp.color_ramp.elements
    a.position, a.color = 0.0, (0.035, 0.11, 0.95, 1)
    b.position, b.color = 0.75, (0.004, 0.010, 0.16, 1)
    link.new(ramp.outputs[0], seen.inputs["Color"])
    # a patchwork of dark and bright cells: a diamond only sparkles if its facets reflect different things
    cells, bright = n.new("ShaderNodeTexVoronoi"), n.new("ShaderNodeValToRGB")
    cells.inputs["Scale"].default_value = 3.6
    link.new(screen.outputs["Generated"], cells.inputs["Vector"])
    link.new(cells.outputs["Color"], bright.inputs[0])
    bright.color_ramp.interpolation = "CONSTANT"
    bright.color_ramp.elements[0].color = (0.02, 0.05, 0.30, 1)
    bright.color_ramp.elements[1].position, bright.color_ramp.elements[1].color = 0.46, (0.30, 0.42, 0.85, 1)
    bright.color_ramp.elements.new(0.62).color = (2.2, 2.3, 2.6, 1)
    link.new(bright.outputs[0], lit.inputs["Color"])
    link.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    link.new(lit.outputs[0], mix.inputs[1])
    link.new(seen.outputs[0], mix.inputs[2])
    link.new(mix.outputs[0], out.inputs["Surface"])


def panels():
    """Light panels around the ring, invisible to the camera. Turning them makes the facets flash."""
    rig = bpy.data.objects.new("lights", None)
    bpy.context.collection.objects.link(rig)
    white, warm, sky = (1, 1, 1), (1, 0.42, 0.25), (0.35, 0.6, 1)
    spec = [((2.5, 1.5, 9), 1.1, 12, white), ((-3, 2.5, 8.5), 0.9, 10, sky), ((7, -3, 6), 1.6, 14, white), ((-7, -4, 4), 1.8, 11, warm), ((4, 7, 4), 1.6, 12, sky),
            ((-5, 6, 7), 1.2, 16, white), ((0, -9, 1.5), 1.5, 8, white), ((8, 3, -1), 1.6, 9, warm), ((-8, 2, 0), 1.6, 9, sky)]
    spec += [((6 * math.cos(a), 6 * math.sin(a), 7.5), 0.35, 60, white) for a in (0.4, 1.5, 2.7, 3.8, 5.1)]
    for i, (at, size, strength, colour) in enumerate(spec):
        mat, _ = light_material(f"panel{i}", colour, strength)
        bpy.ops.mesh.primitive_plane_add(size=size * 2, location=at)
        ob = bpy.context.object
        ob.rotation_euler = Vector(at).to_track_quat("Z", "Y").to_euler()
        ob.data.materials.append(mat)
        ob.visible_camera = False
        ob.parent = rig
    return rig


# --- scene ---------------------------------------------------------------------------------------------------
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    world()
    metal, stone = platinum(), diamond()
    ring = bpy.data.objects.new("ring", None)
    bpy.context.collection.objects.link(ring)
    # the head: a dished plate with a hole under the centre stone and a rim
    plate = lathe("plate", [(0.80, -0.42), (HEAD_R, -0.24), (HEAD_R, 0.02), (HEAD_R - 0.09, 0.05), (HEAD_R - 0.12, -0.08), (1.05, -0.08), (0.97, -0.02), (0.90, -0.10)], metal, ring)
    band_r = 2.35
    band = lathe("band", [(band_r - 0.13, -0.27), (band_r + 0.10, -0.24), (band_r + 0.14, 0), (band_r + 0.10, 0.24), (band_r - 0.13, 0.27)], metal, ring)
    band.rotation_euler = (math.radians(90), 0, 0)
    band.location = (0, 0, -band_r - 1.10)
    # the basket holds the centre stone above the band; its point must not touch metal, or it would look like glass
    lathe("basket", [(0.86, -0.36), (0.93, -0.36), (0.66, -1.10), (0.0, -1.16), (0.0, -1.08), (0.58, -1.02)], metal, ring)
    for i in range(4):  # prongs of the centre stone
        a = TAU * (i + 0.5) / 4
        ball(0.15, (0.95 * math.cos(a), 0.95 * math.sin(a), 0.10), metal, ring, 0.8)
    for i in range(ACCENTS):  # shared beads between the accents
        a = TAU / 4 - TAU * (i + 0.5) / ACCENTS
        for r in (ACCENT_AT - 0.17, ACCENT_AT + 0.17):
            ball(0.05, (r * math.cos(a), r * math.sin(a), 0.0), metal, ring)
    cut = brilliant()
    dark, _ = light_material("seat", (0.004, 0.006, 0.02), 1)
    stones = [add_object("C01", cut, stone, ring)]
    homes = [Vector((0, 0, 0.06))]
    for i in range(ACCENTS):
        a = TAU / 4 - TAU * i / ACCENTS
        at = Vector((ACCENT_AT * math.cos(a), ACCENT_AT * math.sin(a), -0.02))
        ob = add_object(f"H{i + 1:02d}", cut, stone, ring)
        ob.scale = (ACCENT_R,) * 3
        ob.rotation_euler.z = a
        stones.append(ob)
        homes.append(at)
        bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=ACCENT_R * 0.62, radius2=ACCENT_R * 1.0, depth=0.34, location=(at.x, at.y, -0.19))
        hole = bpy.context.object  # drilled out of the plate, so an empty seat is a real hole
        hole.hide_render = True
        drill = plate.modifiers.new("seat", "BOOLEAN")
        drill.operation, drill.object = "DIFFERENCE", hole
        hole.parent = ring
        bpy.ops.mesh.primitive_circle_add(radius=ACCENT_R * 0.9, fill_type="NGON", location=(at.x, at.y, -0.355))
        floor = bpy.context.object
        floor.data.materials.append(dark)
        floor.parent = ring
    for ob in stones:
        ob.visible_shadow = False  # real diamonds pass the light on; without caustics they would cast a black shadow
    rig = panels()
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    bpy.context.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    cam.data.lens, cam.data.sensor_width = 70, 36
    glow, emit = light_material("scan", (0.55, 0.85, 1), 0)
    bpy.ops.mesh.primitive_torus_add(major_radius=1, minor_radius=0.012, major_segments=160, minor_segments=12)
    scan = bpy.context.object
    scan.data.materials.append(glow)
    scan.parent = ring
    return ring, stones, homes, rig, cam, scan, emit


def look(cam, at: Vector, target: Vector, shift: float) -> None:
    cam.location = at
    cam.rotation_euler = (target - at).to_track_quat("-Z", "Y").to_euler()
    cam.data.shift_x = shift  # the ring stands right of the middle, the text left


def orbit(distance: float, azimuth: float, height: float) -> Vector:
    a, h = math.radians(azimuth), math.radians(height)
    return Vector((distance * math.cos(h) * math.sin(a), -distance * math.cos(h) * math.cos(a), distance * math.sin(h)))


def pose_loop(t: float, ring, stones, homes, rig, cam, scan, emit) -> None:
    ring.rotation_euler = (math.radians(4) * math.sin(TAU * t), math.radians(5) * math.cos(TAU * t), math.radians(16) * math.sin(TAU * t))
    rig.rotation_euler.z = math.radians(40) * math.sin(TAU * t + 0.8)
    for ob, home in zip(stones, homes, strict=True):
        ob.location = home
    scan.hide_render = True
    look(cam, orbit(18, 24, 33), Vector((0, 0, -2.05)), -0.19)


def pose_story(t: float, ring, stones, homes, rig, cam, scan, emit) -> None:
    ring.rotation_euler = (0, 0, 0)
    rig.rotation_euler.z = math.radians(-60 + 130 * t)
    for i, (ob, home) in enumerate(zip(stones, homes, strict=True)):
        # arrival: the centre first, then the accents one after another; H05 only at the very end
        start = 0.0 if i == 0 else 0.03 + 0.018 * i
        k = ease((t - 0.86) / 0.12) if i == EMPTY + 1 else ease((t - start) / 0.22)
        side = home.normalized() if i else Vector((0, 0, 0))
        away = side * (2.6 + 0.7 * math.sin(i * 2.4)) + Vector((0, 0, 3.0 + 1.1 * math.cos(i * 1.9)))
        if i == EMPTY + 1:
            away = side * 0.7 + Vector((0, 0, 7))
        ob.location = home + away * (1 - k)
        spin = (1 - k) * (2.2 + 0.4 * i)
        ob.rotation_euler = (spin, spin * 0.7, math.atan2(home.y, home.x) if i else 0)
    s = ease((t - 0.50) / 0.22)  # the scan opens from the centre until it reaches the accents
    on = min(1.0, max(0.0, (t - 0.48) / 0.04)) * min(1.0, max(0.0, (0.80 - t) / 0.05))
    scan.hide_render = on <= 0
    scan.scale = (0.3 + 1.45 * s,) * 2 + (1,)
    scan.location = (0, 0, 0.42)
    emit.inputs["Strength"].default_value = 22 * on
    turn = ease(t / 0.55)  # from the side to straight above, the view of the inspection photo
    look(cam, orbit(18.5 - 6.3 * turn, 34 * (1 - turn), 24 + 65.5 * turn), Vector((0, 0, -1.8 + 1.8 * turn)), -0.19)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("film", choices=FRAMES)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--frames", type=int, nargs="+", help="first last [step]")
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--samples", type=int, default=40)
    p.add_argument("--threads", type=int, default=0)
    a = p.parse_args()
    parts = build()
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device, s.cycles.samples, s.cycles.use_adaptive_sampling = "CPU", a.samples, True
    s.cycles.adaptive_threshold = 0.03
    s.cycles.use_denoising, s.cycles.denoiser = True, "OPENIMAGEDENOISE"
    s.cycles.max_bounces, s.cycles.transmission_bounces, s.cycles.glossy_bounces, s.cycles.diffuse_bounces = 12, 12, 5, 1
    s.cycles.caustics_reflective = s.cycles.caustics_refractive = False
    s.cycles.sample_clamp_indirect = 12
    s.render.use_persistent_data = True
    s.render.resolution_x, s.render.resolution_y = a.width, a.width * 9 // 16
    s.render.image_settings.file_format = "PNG"
    if a.threads:
        s.render.threads_mode, s.render.threads = "FIXED", a.threads
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    n = FRAMES[a.film]
    first, last, step = [*(a.frames or [0, n - 1]), 1][:3]
    pose = pose_loop if a.film == "loop" else pose_story
    a.out.mkdir(parents=True, exist_ok=True)
    for f in range(first, last + 1, step):
        path = a.out / f"{f:04d}.png"
        if path.exists():
            continue  # an interrupted run goes on where it stopped
        pose(f / n if a.film == "loop" else f / (n - 1), *parts)
        bpy.context.view_layer.update()
        s.render.filepath = str(path.resolve())
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
