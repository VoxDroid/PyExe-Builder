"""Headless Blender Cycles iconography pipeline for PyExe-Builder v2.0.0.

Renders the architectural isometric project emblem and matching light/dark
in-app icons using a unified neutral graphite + precision copper palette.
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Euler, Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
ICONS_DIR = REPO_ROOT / "src" / "pyexe_builder" / "assets" / "icons"
DOCS_ASSETS_DIR = REPO_ROOT / "docs" / "assets"


def hex_to_linear_rgba(hex_color: str) -> tuple[float, float, float, float]:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def srgb_to_lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (srgb_to_lin(r), srgb_to_lin(g), srgb_to_lin(b), 1.0)


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_material(
    name: str,
    hex_color: str,
    metallic: float = 0.2,
    roughness: float = 0.35,
    coat: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = hex_to_linear_rgba(hex_color)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        for coat_key in ("Coat Weight", "Clearcoat"):
            if coat_key in bsdf.inputs:
                bsdf.inputs[coat_key].default_value = coat
                break
    return mat


def configure_render(res: int, samples: int = 36) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"


def setup_studio_lighting(is_isometric: bool = True) -> None:
    world = bpy.data.worlds.new("StudioWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs["Color"].default_value = (0.28, 0.27, 0.26, 1.0)
        bg.inputs["Strength"].default_value = 0.7

    def add_area(
        name: str,
        loc: tuple[float, float, float],
        rot: tuple[float, float, float],
        energy: float,
        size: float,
        color: tuple[float, float, float],
    ) -> None:
        data = bpy.data.lights.new(name=name, type="AREA")
        data.energy = energy
        data.size = size
        data.color = color
        obj = bpy.data.objects.new(name=name, object_data=data)
        obj.location = loc
        obj.rotation_euler = tuple(math.radians(a) for a in rot)
        bpy.context.collection.objects.link(obj)

    if is_isometric:
        add_area("KeyLight", (4.5, -3.5, 5.5), (42, 0, 52), 260.0, 4.0, (1.0, 0.98, 0.95))
        add_area("FillLight", (-4.8, -2.0, 3.2), (55, 0, -65), 110.0, 5.0, (0.94, 0.96, 1.0))
        add_area("RimLight", (-1.5, 5.0, 4.2), (125, 0, -15), 150.0, 3.5, (1.0, 0.92, 0.84))
    else:
        add_area("TopKey", (2.2, -2.5, 5.5), (25, 0, 35), 220.0, 5.0, (1.0, 0.99, 0.97))
        add_area("SideFill", (-3.5, 1.0, 4.0), (35, 0, -70), 120.0, 5.0, (0.96, 0.97, 1.0))


def setup_camera(is_isometric: bool = True, ortho_scale: float = 3.2) -> None:
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ortho_scale
    cam_obj = bpy.data.objects.new("Camera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    if is_isometric:
        cam_obj.location = (5.0, -5.0, 4.2)
        direction = Vector((0.0, 0.0, 0.0)) - cam_obj.location
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    else:
        cam_obj.location = (0.0, 0.0, 6.0)
        cam_obj.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")


def add_beveled_box(
    name: str,
    size: tuple[float, float, float],
    loc: tuple[float, float, float],
    mat: bpy.types.Material,
    bevel: float = 0.06,
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 3
        mod.limit_method = "ANGLE"
    obj.data.materials.append(mat)
    return obj


def add_cylinder(
    name: str,
    radius: float,
    depth: float,
    loc: tuple[float, float, float],
    mat: bpy.types.Material,
    vertices: int = 32,
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel: float = 0.03,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    obj.data.materials.append(mat)
    return obj


def render_app_emblem(out_path: Path, res: int, samples: int) -> None:
    """Architectural isometric forge cube: graphite chassis + copper core."""
    clear_scene()
    configure_render(res=res, samples=samples)
    setup_studio_lighting(is_isometric=True)
    setup_camera(is_isometric=True, ortho_scale=3.15)

    m_graphite = make_material("Graphite", "#1C1C1A", metallic=0.25, roughness=0.36, coat=0.1)
    m_slate = make_material("Slate", "#2E2D2A", metallic=0.35, roughness=0.32)
    m_copper = make_material("Copper", "#D45A28", metallic=0.68, roughness=0.26, coat=0.15)
    m_bone = make_material("Bone", "#EFECE4", metallic=0.05, roughness=0.30)

    # Outer machined base slab
    add_beveled_box("BaseChassis", (1.85, 1.85, 0.42), (0.0, 0.0, -0.58), m_graphite, bevel=0.08)
    # Recessed mid collar
    add_beveled_box("MidCollar", (1.62, 1.62, 0.34), (0.0, 0.0, -0.22), m_slate, bevel=0.05)
    # Upper split housing (left & right forged blocks leaving central copper channel)
    add_beveled_box("UpperLeft", (0.72, 1.78, 0.72), (-0.52, 0.0, 0.30), m_graphite, bevel=0.07)
    add_beveled_box("UpperRight", (0.72, 1.78, 0.72), (0.52, 0.0, 0.30), m_graphite, bevel=0.07)
    # Central copper executable core bar + vertical compile prism
    add_beveled_box("CopperCore", (0.36, 1.56, 0.62), (0.0, 0.0, 0.34), m_copper, bevel=0.05)
    add_beveled_box(
        "CopperCrown",
        (0.52, 0.52, 0.24),
        (0.0, 0.0, 0.76),
        m_copper,
        bevel=0.04,
        rot_deg=(0, 0, 45),
    )
    # Precision bone-white index bars (binary compile ticks) on front-right and top faces
    add_beveled_box("Tick1", (0.42, 0.10, 0.10), (-0.52, -0.89, 0.44), m_bone, bevel=0.015)
    add_beveled_box("Tick2", (0.28, 0.10, 0.10), (-0.59, -0.89, 0.24), m_bone, bevel=0.015)
    add_beveled_box("Tick3", (0.42, 0.10, 0.10), (0.52, -0.89, 0.34), m_bone, bevel=0.015)
    # Corner alignment pins on base
    for sx in (-0.72, 0.72):
        for sy in (-0.72, 0.72):
            add_cylinder(
                f"Pin_{sx}_{sy}", 0.065, 0.12, (sx, sy, -0.35), m_copper, vertices=16, bevel=0.01
            )

    bpy.context.scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_ui_icon(name: str, variant: str, out_path: Path) -> None:
    """Render minimalist 2.5D orthographic UI icon in light or dark theme variant."""
    clear_scene()
    configure_render(res=96, samples=24)
    setup_studio_lighting(is_isometric=False)
    setup_camera(is_isometric=False, ortho_scale=2.6)

    if variant == "light":
        primary_hex = "#23221F"
        secondary_hex = "#57544C"
        accent_hex = "#B84A1E"
    else:
        primary_hex = "#ECEAE4"
        secondary_hex = "#9E9B90"
        accent_hex = "#E06B3B"

    m_pri = make_material("Pri", primary_hex, metallic=0.18, roughness=0.35)
    m_sec = make_material("Sec", secondary_hex, metallic=0.22, roughness=0.40)
    m_acc = make_material("Acc", accent_hex, metallic=0.55, roughness=0.28)

    if name == "tab_main":
        # Architectural package frame + copper core
        add_beveled_box("Outer", (1.65, 1.65, 0.28), (0, 0, -0.1), m_sec, bevel=0.07)
        add_beveled_box("InnerCut", (1.15, 1.15, 0.34), (0, 0, 0.02), m_pri, bevel=0.06)
        add_beveled_box(
            "Core", (0.52, 0.52, 0.44), (0, 0, 0.12), m_acc, bevel=0.05, rot_deg=(0, 0, 45)
        )
    elif name == "tab_metadata":
        # Manifest plate + 3 engraved lines + copper stud
        add_beveled_box("Plate", (1.55, 1.85, 0.20), (0, 0, -0.1), m_sec, bevel=0.06)
        add_beveled_box("Line1", (0.95, 0.18, 0.28), (-0.08, 0.42, 0.04), m_pri, bevel=0.03)
        add_beveled_box("Line2", (1.10, 0.16, 0.28), (0.0, 0.0, 0.04), m_pri, bevel=0.03)
        add_beveled_box("Line3", (0.72, 0.16, 0.28), (-0.19, -0.42, 0.04), m_pri, bevel=0.03)
        add_cylinder("Stud", 0.16, 0.34, (0.48, 0.58, 0.08), m_acc, vertices=24, bevel=0.02)
    elif name == "tab_dependencies":
        # 3 precision nodes connected by bars
        add_beveled_box(
            "LinkA", (1.05, 0.16, 0.18), (-0.28, 0.05, -0.05), m_sec, bevel=0.02, rot_deg=(0, 0, 56)
        )
        add_beveled_box(
            "LinkB", (1.05, 0.16, 0.18), (0.28, 0.05, -0.05), m_sec, bevel=0.02, rot_deg=(0, 0, -56)
        )
        add_beveled_box("LinkC", (1.15, 0.16, 0.18), (0.0, -0.52, -0.05), m_sec, bevel=0.02)
        add_cylinder("NodeTop", 0.34, 0.34, (0.0, 0.62, 0.08), m_acc, vertices=6, bevel=0.03)
        add_cylinder("NodeBL", 0.32, 0.30, (-0.58, -0.52, 0.05), m_pri, vertices=6, bevel=0.03)
        add_cylinder("NodeBR", 0.32, 0.30, (0.58, -0.52, 0.05), m_pri, vertices=6, bevel=0.03)
    elif name == "tab_advanced":
        # 3 vertical caliper sliders with copper detents
        for idx, (x, knob_y) in enumerate([(-0.56, 0.36), (0.0, -0.28), (0.56, 0.18)]):
            add_beveled_box(f"Track{idx}", (0.16, 1.65, 0.18), (x, 0.0, -0.05), m_sec, bevel=0.02)
            mat = m_acc if idx == 1 else m_pri
            add_beveled_box(f"Knob{idx}", (0.42, 0.28, 0.32), (x, knob_y, 0.10), mat, bevel=0.04)
    elif name == "tab_settings":
        # Machined 8-tooth gear
        add_cylinder("Ring", 0.68, 0.26, (0, 0, 0.0), m_pri, vertices=32, bevel=0.03)
        for i in range(8):
            angle = i * 45.0
            rad = math.radians(angle)
            add_beveled_box(
                f"Tooth{i}",
                (0.26, 0.34, 0.26),
                (math.cos(rad) * 0.78, math.sin(rad) * 0.78, 0.0),
                m_pri,
                bevel=0.03,
                rot_deg=(0, 0, angle + 90),
            )
        add_cylinder("Bore", 0.30, 0.36, (0, 0, 0.06), m_acc, vertices=24, bevel=0.02)
    elif name == "action_build":
        # Machined compile play prism (3-sided cylinder rotated)
        play_mat = (
            make_material("PlayWhite", "#FFFFFF", metallic=0.05, roughness=0.25)
            if variant == "dark"
            else m_acc
        )
        add_cylinder(
            "PlayPrism",
            0.88,
            0.34,
            (-0.06, 0.0, 0.05),
            play_mat,
            vertices=3,
            rot_deg=(0, 0, -90),
            bevel=0.05,
        )
    elif name == "action_cancel":
        # Octagonal stop block
        add_cylinder(
            "StopOct", 0.76, 0.34, (0, 0, 0.05), m_acc, vertices=8, rot_deg=(0, 0, 22.5), bevel=0.05
        )
    elif name == "action_browse":
        # Architectural folder tray
        add_beveled_box("Tab", (0.72, 0.34, 0.22), (-0.42, 0.56, -0.04), m_acc, bevel=0.04)
        add_beveled_box("Body", (1.72, 1.18, 0.26), (0.0, -0.10, 0.04), m_pri, bevel=0.06)
    elif name == "action_copy":
        # Twin stacked plates
        add_beveled_box("Back", (1.15, 1.38, 0.20), (-0.22, 0.18, -0.06), m_sec, bevel=0.05)
        add_beveled_box("Front", (1.15, 1.38, 0.24), (0.22, -0.18, 0.08), m_pri, bevel=0.05)
        add_beveled_box("Stripe", (0.64, 0.14, 0.28), (0.22, -0.18, 0.12), m_acc, bevel=0.02)
    elif name == "action_clear":
        # Clean machined X cross-bar
        add_beveled_box(
            "Bar1", (1.58, 0.28, 0.28), (0, 0, 0.04), m_pri, bevel=0.04, rot_deg=(0, 0, 45)
        )
        add_beveled_box(
            "Bar2", (1.58, 0.28, 0.28), (0, 0, 0.04), m_pri, bevel=0.04, rot_deg=(0, 0, -45)
        )
        add_cylinder("CenterPin", 0.16, 0.34, (0, 0, 0.08), m_acc, vertices=16, bevel=0.02)

    bpy.context.scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def main() -> None:
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    (ICONS_DIR / "light").mkdir(parents=True, exist_ok=True)
    (ICONS_DIR / "dark").mkdir(parents=True, exist_ok=True)
    DOCS_ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    render_app_emblem(ICONS_DIR / "app_icon.png", res=512, samples=48)
    render_app_emblem(DOCS_ASSETS_DIR / "hero_mark.png", res=768, samples=64)

    ui_icons = [
        "tab_main",
        "tab_metadata",
        "tab_dependencies",
        "tab_advanced",
        "tab_settings",
        "action_build",
        "action_cancel",
        "action_browse",
        "action_copy",
        "action_clear",
    ]
    for variant in ("light", "dark"):
        for name in ui_icons:
            render_ui_icon(name, variant, ICONS_DIR / variant / f"{name}.png")

    print("Blender iconography pipeline completed successfully.")

    # Export multi-size Windows .ico and 256x256 docs favicon from app_icon.png
    try:
        from PIL import Image

        src_img = Image.open(ICONS_DIR / "app_icon.png").convert("RGBA")
        src_img.save(
            ICONS_DIR / "app_icon.ico",
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
        docs_icon = Path(__file__).resolve().parents[1] / "docs" / "assets" / "app_icon.png"
        src_img.resize((256, 256), Image.Resampling.LANCZOS).save(docs_icon)
    except ImportError:
        pass


if __name__ == "__main__":
    main()
