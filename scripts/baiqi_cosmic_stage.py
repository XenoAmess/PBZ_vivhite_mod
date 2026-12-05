"""Native 4K foreground and physical stage for the BaiQi dance film."""

from math import cos, pi, sin

import bpy
from mathutils import Vector


SIZE = (3840, 2160)
CROP = (288, 0, 2592, 2160)
PERFORMANCE_SIZE = (3360, 1890)
SHIFT_X = .111
FLOOR_RADIUS = .86


def material(name, color, roughness, metallic=0., emission=0.):
    surface = bpy.data.materials.new(name)
    surface.use_nodes = True
    shader = surface.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1.)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    if emission:
        shader.inputs["Emission Color"].default_value = (*color, 1.)
        shader.inputs["Emission Strength"].default_value = emission
    return surface


def ring(scene, name, parent, z, radius, width, surface, dashed=False):
    count = 192
    points = [(r * cos(2. * pi * k / count), r * sin(2. * pi * k / count), z)
              for k in range(count) for r in (radius - width, radius)]
    faces = [(2 * k, 2 * k + 1, (2 * k + 3) % (2 * count), (2 * k + 2) % (2 * count))
             for k in range(count) if not dashed or k % 8 < 3]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(surface)


def prepare(scene, camera, floor_z):
    stage = bpy.data.objects.new("Celestial stage", None)
    scene.collection.objects.link(stage)
    bpy.ops.mesh.primitive_cylinder_add(vertices=192, radius=FLOOR_RADIUS, depth=.036,
                                        location=(0., 0., floor_z - .018))
    floor = bpy.context.object
    floor.name = "Midnight stage platform"
    floor.parent = stage
    floor.data.materials.append(material("Indigo anodized stage", (.023, .036, .068), .42, .36))
    bevel = floor.modifiers.new("Soft stage rim", "BEVEL")
    bevel.width, bevel.segments = .008, 3
    floor.modifiers.new("Flat stage deck", "WEIGHTED_NORMAL")
    rim = material("Pale gold stage rim", (.40, .245, .12), .32, .45, .34)
    grid = material("Quiet orbital floor markings", (.10, .19, .32), .48, .25, .12)
    ring(scene, "Outer stage rim", stage, floor_z + .00025, .845, .0023, rim)
    ring(scene, "Stage rim graduations", stage, floor_z + .00035, .798, .0075, grid, dashed=True)
    ring(scene, "Inner floor orbit", stage, floor_z + .00028, .628, .00165, grid)
    ring(scene, "Inner reference orbit", stage, floor_z + .00028, .362, .0011, grid)

    existing = [item for item in scene.objects if item.type == "LIGHT"]
    existing[0].data.energy *= 1.07
    existing[1].data.energy *= 1.16
    existing[2].data.color = (.68, .78, 1.)
    light = bpy.data.lights.new("Violet stage rim light", "AREA")
    light.energy, light.color, light.size = 24., (.71, .44, 1.), 1.45
    accent = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(accent)
    accent.location = (-1.5, -.45, 1.72)
    accent.rotation_euler = (Vector((0., 0., 1.)) - accent.location).to_track_quat("-Z", "Y").to_euler()
    scene.view_settings.exposure = -.17

    render = scene.render
    render.film_transparent = True
    render.use_border = True
    render.use_crop_to_border = True
    render.border_min_x = CROP[0] / SIZE[0]
    render.border_min_y = CROP[1] / SIZE[1]
    render.border_max_x = CROP[2] / SIZE[0]
    render.border_max_y = CROP[3] / SIZE[1]
    render.image_settings.color_mode = "RGBA"
    render.image_settings.compression = 15
    camera.data.shift_x = SHIFT_X
    return stage, light


def raster_crop(width, height):
    assert (width, height) in (SIZE, PERFORMANCE_SIZE)
    return tuple(round(pixel * limit / original)
                 for pixel, limit, original in zip(CROP, (width, height) * 2, SIZE * 2, strict=True))


def animate(stage, light, hip, frame):
    stage.location.x, stage.location.y = hip.x, hip.y
    phase = frame / 30.
    light.energy = 26. + 7. * sin(phase * .33) + 3. * sin(phase * .91)
