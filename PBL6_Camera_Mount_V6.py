import bpy
import math
from mathutils import Vector

# ============================================================
# PBL6 CAMERA MOUNT V6
# Raspberry Pi Camera Module 3 - downward-facing
# Three synchronized mechanical parts
# Units: mm
#
# PART 1:
#   Camera plastic outline: 25 x 24 mm
#   Square lens assembly: 11 x 11 mm
#   Margins: left/right 7 mm, top 9 mm, bottom 4 mm
#   Lens protrusion below mounting face: 4 mm
#   FPC exits from the bottom edge (orange direction)
#   Two mounting ears: M3, centers 46 mm apart
#
# PART 2:
#   Vertical post: 120 mm high, 40 mm wide
#   Two vertical slots: 20 mm center spacing
#   Compact base: 52 x 50 x 5 mm
#   Two base M3 holes: 41 mm center spacing
#   Two triangular support gussets
#
# PART 3:
#   L bracket with two horizontal rails
#   Rail center spacing: 46 mm to match Part 1 ears
#   Clear gap between rails: 38 mm
#   Two horizontal slots: 70 mm long
#   Raised flange holes: 20 mm center spacing
#   End crossbar and triangular corner gussets
#
# NOTE:
#   This is a parametric visual/mechanical model, not an official
#   Raspberry Pi CAD file. Verify the physical camera and FPC
#   dimensions before printing.
# ============================================================

# -------------------- USER SETTINGS --------------------

T = 5.0
M3_CLEARANCE = 3.3
SLOT_WIDTH = 3.4

SHOW_FASTENERS = True
SHOW_CAMERA_REFERENCE = True
EXPLODED_VIEW = False
CREATE_GROUND = True

# -------------------- DIMENSIONS -----------------------

# Part 1: camera module / housing
CAMERA_BODY_W = 25.0
CAMERA_BODY_D = 24.0
CAMERA_BODY_THICKNESS = 5.0

LENS_SQUARE = 11.0
LENS_PROTRUSION = 4.0
LENS_TOP_MARGIN = 9.0
LENS_BOTTOM_MARGIN = 4.0
LENS_SIDE_MARGIN = 7.0

CAMERA_EAR_SPACING = 46.0
CAMERA_EAR_WIDTH = 24.0
CAMERA_EAR_DEPTH = 14.0
CAMERA_EAR_HOLE = M3_CLEARANCE

FPC_SLOT_WIDTH = 15.0
FPC_SLOT_HEIGHT = 3.0
FPC_RIBBON_WIDTH = 14.0
FPC_RIBBON_LENGTH = 16.0
FPC_RIBBON_THICKNESS = 0.3

# Part 2: vertical post
P2_HEIGHT = 120.0
P2_BODY_WIDTH = 40.0
P2_PLATE_THICKNESS = T
P2_BASE_WIDTH = 52.0
P2_BASE_DEPTH = 50.0
P2_BASE_THICKNESS = T
P2_SLOT_LENGTH = 90.0
P2_SLOT_SPACING = 20.0
P2_BASE_HOLE_SPACING = 41.0

# Part 3: L bracket
P3_FLANGE_WIDTH = 30.0
P3_FLANGE_HEIGHT = 70.0
P3_FLANGE_THICKNESS = T
P3_FLANGE_HOLE_SPACING = 20.0
P3_FLANGE_HOLE_Z = 85.0

P3_RAIL_WIDTH = 8.0
P3_RAIL_CENTER_SPACING = 46.0
P3_RAIL_LENGTH = 92.0
P3_SLOT_LENGTH = 70.0

P3_CROSSBAR_WIDTH = 54.0
P3_CROSSBAR_DEPTH = 6.0

# Assembly datum
P2_CENTER_Z = 64.5
P3_FLANGE_CENTER_Z = 80.0
PLATFORM_TOP_Z = 60.0
PLATFORM_CENTER_Y = -53.0

# -------------------- SCENE RESET ----------------------

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

for collection in list(bpy.data.collections):
    if collection.name != "Collection":
        bpy.data.collections.remove(collection)

scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'

def new_collection(name):
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col

COL_P1 = new_collection("01_PART1_CAMERA_HOUSING")
COL_P2 = new_collection("02_PART2_VERTICAL_POST")
COL_P3 = new_collection("03_PART3_L_BRACKET")
COL_REF = new_collection("04_CAMERA_MODULE_REFERENCE")
COL_BOLTS = new_collection("05_M3_FASTENERS_VISUAL")
COL_SCENE = new_collection("06_PRESENTATION")

# -------------------- MATERIALS ------------------------

def make_material(name, color, metallic=0.0, roughness=0.4):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
    return mat

MAT_CAMERA = make_material("Camera_Housing_Blue", (0.035, 0.16, 0.38))
MAT_P2 = make_material("Part2_Dark_Graphite", (0.075, 0.085, 0.10))
MAT_P3 = make_material("Part3_Orange", (0.95, 0.30, 0.035))
MAT_PCB = make_material("PCB_Green", (0.02, 0.30, 0.07))
MAT_STEEL = make_material("Fastener_Steel", (0.62, 0.65, 0.69), 0.8, 0.25)
MAT_GLASS = make_material("Lens_Glass", (0.015, 0.045, 0.12), 0.35, 0.12)
MAT_FPC = make_material("FPC_Amber", (0.90, 0.48, 0.08), 0.25, 0.3)
MAT_GROUND = make_material("Ground_Matte", (0.24, 0.26, 0.29))

# -------------------- GENERAL HELPERS ------------------

def move_to_collection(obj, collection):
    for old_collection in list(obj.users_collection):
        old_collection.objects.unlink(obj)
    collection.objects.link(obj)
    return obj

def deselect_all():
    bpy.ops.object.select_all(action='DESELECT')

def cube(name, location, dimensions, material, collection, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(
        location=False, rotation=False, scale=True
    )
    if material:
        obj.data.materials.append(material)
    move_to_collection(obj, collection)
    if bevel > 0:
        add_bevel(obj, name + "_BEVEL", bevel, 4)
    return obj

def cylinder(name, location, diameter, depth, material, collection, axis='Z'):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=64,
        radius=diameter / 2.0,
        depth=depth,
        location=location
    )
    obj = bpy.context.object
    obj.name = name
    if axis == 'X':
        obj.rotation_euler[1] = math.radians(90)
    elif axis == 'Y':
        obj.rotation_euler[0] = math.radians(90)
    if material:
        obj.data.materials.append(material)
    move_to_collection(obj, collection)
    return obj

def add_bevel(obj, name, width, segments=4):
    mod = obj.modifiers.new(name, 'BEVEL')
    mod.width = width
    mod.segments = segments
    mod.profile = 0.5
    if not any(m.type == 'WEIGHTED_NORMAL' for m in obj.modifiers):
        obj.modifiers.new(name + "_WEIGHTED_NORMAL", 'WEIGHTED_NORMAL')
    return mod

def apply_boolean(target, cutter, operation='DIFFERENCE'):
    deselect_all()
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    mod = target.modifiers.new("TEMP_BOOLEAN", 'BOOLEAN')
    mod.operation = operation
    mod.solver = 'EXACT'
    mod.object = cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    return target

def union(target, other):
    return apply_boolean(target, other, 'UNION')

def cut_box(target, name, location, dimensions):
    cutter = cube(name, location, dimensions, None, COL_SCENE)
    return apply_boolean(target, cutter, 'DIFFERENCE')

def cut_hole_y(target, x, y, z, diameter):
    cutter = cylinder(
        "TEMP_HOLE_Y", (x, y, z), diameter, 30.0,
        None, COL_SCENE, 'Y'
    )
    return apply_boolean(target, cutter, 'DIFFERENCE')

def cut_hole_z(target, x, y, z, diameter):
    cutter = cylinder(
        "TEMP_HOLE_Z", (x, y, z), diameter, 30.0,
        None, COL_SCENE, 'Z'
    )
    return apply_boolean(target, cutter, 'DIFFERENCE')

def cut_vertical_slot(target, x, y, center_z, length, width):
    straight = length - width
    for z in (center_z - straight / 2.0, center_z + straight / 2.0):
        cut_hole_y(target, x, y, z, width)
    cut_box(
        target, "TEMP_VERTICAL_SLOT",
        (x, y, center_z),
        (width, 30.0, straight)
    )

def cut_horizontal_slot(target, x, center_y, z, length, width):
    straight = length - width
    for y in (center_y - straight / 2.0, center_y + straight / 2.0):
        cut_hole_z(target, x, y, z, width)
    cut_box(
        target, "TEMP_HORIZONTAL_SLOT",
        (x, center_y, z),
        (width, straight, 30.0)
    )

def make_prism(name, vertices, faces, material, collection):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj

def add_text(name, body, location, size=2.0):
    bpy.ops.object.text_add(location=location)
    obj = bpy.context.object
    obj.name = name
    obj.data.body = body
    obj.data.size = size
    obj.data.extrude = 0.025
    obj.data.materials.append(MAT_STEEL)
    return move_to_collection(obj, COL_SCENE)

# ============================================================
# PART 2 - VERTICAL POST
# ============================================================

# Main vertical plate: width 40, thickness 5, height 120.
p2 = cube(
    "PART2_VERTICAL_BODY",
    (0, 0, P2_CENTER_Z),
    (P2_BODY_WIDTH, P2_PLATE_THICKNESS, P2_HEIGHT),
    MAT_P2, COL_P2
)

# Compact base: 52 x 50 x 5.
p2_base = cube(
    "PART2_BASE",
    (0, 15, P2_BASE_THICKNESS / 2.0),
    (P2_BASE_WIDTH, P2_BASE_DEPTH, P2_BASE_THICKNESS),
    MAT_P2, COL_P2
)
union(p2, p2_base)

# Two vertical mounting slots, centers 20 mm apart.
for x in (-P2_SLOT_SPACING / 2.0, P2_SLOT_SPACING / 2.0):
    cut_vertical_slot(
        p2, x, 0,
        P2_CENTER_Z,
        P2_SLOT_LENGTH,
        SLOT_WIDTH
    )

# Two M3 base holes, centers 41 mm apart.
for x in (-P2_BASE_HOLE_SPACING / 2.0, P2_BASE_HOLE_SPACING / 2.0):
    cut_hole_z(p2, x, 15, P2_BASE_THICKNESS / 2.0, M3_CLEARANCE)

# Two triangular gussets, placed behind the post.
# Their X positions avoid the two vertical slots.
for side in (-1, 1):
    x1 = side * 13.0
    x2 = side * 18.0
    verts = [
        (x1, 2.5, 5.0),
        (x1, 28.0, 5.0),
        (x1, 2.5, 38.0),
        (x2, 2.5, 5.0),
        (x2, 28.0, 5.0),
        (x2, 2.5, 38.0),
    ]
    faces = [
        (0, 1, 2),
        (3, 5, 4),
        (0, 3, 4, 1),
        (0, 2, 5, 3),
        (1, 4, 5, 2),
    ]
    gusset = make_prism(
        "PART2_TRIANGULAR_GUSSET",
        verts, faces, MAT_P2, COL_P2
    )
    union(p2, gusset)

add_bevel(p2, "PART2_ROUNDED_EDGES", 0.65, 5)
p2.name = "PART2_COMPLETE_VERTICAL_POST"

# ============================================================
# PART 3 - L BRACKET WITH TWO RAILS
# ============================================================

# Vertical flange: 30 x 5 x 70, center Z=80.
p3 = cube(
    "PART3_VERTICAL_FLANGE",
    (0, -5, P3_FLANGE_CENTER_Z),
    (P3_FLANGE_WIDTH, P3_FLANGE_THICKNESS, P3_FLANGE_HEIGHT),
    MAT_P3, COL_P3
)

# Two flange holes, 20 mm center spacing, raised to Z=85.
for x in (-P3_FLANGE_HOLE_SPACING / 2.0, P3_FLANGE_HOLE_SPACING / 2.0):
    cut_hole_y(p3, x, -5, P3_FLANGE_HOLE_Z, M3_CLEARANCE)

# Two rails at X = +/-23 mm.
# Rail width 8 mm -> inner clear gap 38 mm.
rail_x_positions = (
    -P3_RAIL_CENTER_SPACING / 2.0,
    P3_RAIL_CENTER_SPACING / 2.0
)

for x in rail_x_positions:
    rail = cube(
        "PART3_HORIZONTAL_RAIL",
        (x, PLATFORM_CENTER_Y, PLATFORM_TOP_Z - T / 2.0),
        (P3_RAIL_WIDTH, P3_RAIL_LENGTH, T),
        MAT_P3, COL_P3
    )
    union(p3, rail)

# Crossbar at the far end of the rails.
# Slot travel ends before this crossbar.
crossbar = cube(
    "PART3_END_CROSSBAR",
    (0, -96, PLATFORM_TOP_Z - T / 2.0),
    (P3_CROSSBAR_WIDTH, P3_CROSSBAR_DEPTH, T),
    MAT_P3, COL_P3
)
union(p3, crossbar)

# Horizontal slots in both rails, center spacing 46 mm.
for x in rail_x_positions:
    cut_horizontal_slot(
        p3, x, PLATFORM_CENTER_Y,
        PLATFORM_TOP_Z - T / 2.0,
        P3_SLOT_LENGTH,
        SLOT_WIDTH
    )

# Two triangular corner gussets connect flange to rail region.
for side in (-1, 1):
    x1 = side * 17.0
    x2 = side * 20.0
    verts = [
        (x1, -7.5, 38.0),
        (x1, -7.5, 55.0),
        (x1, -40.0, 55.0),
        (x2, -7.5, 38.0),
        (x2, -7.5, 55.0),
        (x2, -40.0, 55.0),
    ]
    faces = [
        (0, 1, 2),
        (3, 5, 4),
        (0, 3, 4, 1),
        (0, 2, 5, 3),
        (1, 4, 5, 2),
    ]
    gusset = make_prism(
        "PART3_CORNER_GUSSET",
        verts, faces, MAT_P3, COL_P3
    )
    union(p3, gusset)

add_bevel(p3, "PART3_ROUNDED_EDGES", 0.45, 4)
p3.name = "PART3_COMPLETE_L_BRACKET"

# ============================================================
# PART 1 - CAMERA MODULE HOUSING / MOUNT
# ============================================================

CAM_X = 0.0
CAM_Y = PLATFORM_CENTER_Y
BODY_BOTTOM_Z = PLATFORM_TOP_Z
BODY_TOP_Z = BODY_BOTTOM_Z + CAMERA_BODY_THICKNESS
BODY_CENTER_Z = (BODY_BOTTOM_Z + BODY_TOP_Z) / 2.0

# Lens offset derived from the drawing:
# Outer plastic height = 24 mm.
# Top margin = 9 mm, bottom margin = 4 mm.
# With +Y as the top edge, lens center offset = -2.5 mm.
lens_offset_y = (LENS_BOTTOM_MARGIN - LENS_TOP_MARGIN) / 2.0
LENS_CENTER_Y = CAM_Y + lens_offset_y

# Verify drawing margins are internally consistent.
assert abs(
    CAMERA_BODY_D - LENS_SQUARE - LENS_TOP_MARGIN - LENS_BOTTOM_MARGIN
) < 0.001, "Lens top/bottom margins do not match camera body height."

assert abs(
    CAMERA_BODY_W - LENS_SQUARE - 2.0 * LENS_SIDE_MARGIN
) < 0.001, "Lens side margins do not match camera body width."

# Main camera plastic body: 25 x 24 x 5.
p1 = cube(
    "PART1_CAMERA_PLASTIC_BODY_25x24",
    (CAM_X, CAM_Y, BODY_CENTER_Z),
    (CAMERA_BODY_W, CAMERA_BODY_D, CAMERA_BODY_THICKNESS),
    MAT_CAMERA, COL_P1
)

# Two mounting ears, center spacing 46 mm.
# Ear width is selected to overlap the 25 mm body and cover the rail.
for x in (
    -CAMERA_EAR_SPACING / 2.0,
    CAMERA_EAR_SPACING / 2.0
):
    ear = cube(
        "PART1_M3_MOUNTING_EAR",
        (x, CAM_Y, BODY_CENTER_Z),
        (CAMERA_EAR_WIDTH, CAMERA_EAR_DEPTH, CAMERA_BODY_THICKNESS),
        MAT_CAMERA, COL_P1
    )
    union(p1, ear)

# M3 holes in the ears.
for x in (
    -CAMERA_EAR_SPACING / 2.0,
    CAMERA_EAR_SPACING / 2.0
):
    cut_hole_z(
        p1, x, CAM_Y, BODY_CENTER_Z,
        CAMERA_EAR_HOLE
    )

# Square opening through the plastic body for the 11 x 11 lens unit.
# 0.3 mm clearance on each side for a physical assembly.
cut_box(
    p1,
    "TEMP_SQUARE_LENS_OPENING",
    (CAM_X, LENS_CENTER_Y, BODY_CENTER_Z),
    (LENS_SQUARE + 0.6, LENS_SQUARE + 0.6, CAMERA_BODY_THICKNESS + 2.0)
)

# FPC exit notch on the bottom edge (-Y direction).
# The cable exits in the same direction as the orange arrow.
# The notch is centered across X and opens through the body edge.
fpc_notch_depth = 4.0
cut_box(
    p1,
    "TEMP_FPC_EXIT_NOTCH",
    (
        CAM_X,
        CAM_Y - CAMERA_BODY_D / 2.0 + fpc_notch_depth / 2.0,
        BODY_CENTER_Z
    ),
    (
        FPC_SLOT_WIDTH,
        fpc_notch_depth + 1.0,
        CAMERA_BODY_THICKNESS + 2.0
    )
)

add_bevel(p1, "PART1_CAMERA_BODY_ROUNDING", 0.35, 4)
p1.name = "PART1_COMPLETE_CAMERA_HOUSING"

# Lens square module protrudes 4 mm below the plastic mounting face.
# Its top face meets the body bottom at Z=60 mm.
lens = cube(
    "PART1_SQUARE_LENS_ASSEMBLY_11x11",
    (
        CAM_X,
        LENS_CENTER_Y,
        BODY_BOTTOM_Z - LENS_PROTRUSION / 2.0
    ),
    (LENS_SQUARE, LENS_SQUARE, LENS_PROTRUSION),
    MAT_STEEL, COL_P1, 0.35
)

# Small circular glass element on the downward-facing lens assembly.
cylinder(
    "PART1_OPTICAL_GLASS",
    (
        CAM_X,
        LENS_CENTER_Y,
        BODY_BOTTOM_Z - LENS_PROTRUSION - 0.15
    ),
    5.8, 0.3,
    MAT_GLASS, COL_P1, 'Z'
)

# FPC ribbon visual: exits toward -Y from the bottom edge.
# It is a separate visual object so it can be hidden for printing.
fpc = cube(
    "PART1_FPC_RIBBON_VISUAL",
    (
        CAM_X,
        CAM_Y - CAMERA_BODY_D / 2.0 - FPC_RIBBON_LENGTH / 2.0 + 1.0,
        BODY_CENTER_Z
    ),
    (FPC_RIBBON_WIDTH, FPC_RIBBON_LENGTH, FPC_RIBBON_THICKNESS),
    MAT_FPC, COL_P1, 0.1
)

# ============================================================
# CAMERA PCB REFERENCE
# Simplified reference geometry; not an official CAD model.
# ============================================================

if SHOW_CAMERA_REFERENCE:
    pcb_z = BODY_TOP_Z + 10.0
    pcb = cube(
        "CAMERA_MODULE3_PCB_REFERENCE",
        (CAM_X, CAM_Y, pcb_z),
        (25.0, 23.862, 1.12),
        MAT_PCB, COL_REF, 0.2
    )

    # FPC connector at the bottom (-Y) edge.
    cube(
        "CAMERA_MODULE3_FPC_CONNECTOR_REFERENCE",
        (
            CAM_X,
            CAM_Y - CAMERA_BODY_D / 2.0 + 1.5,
            pcb_z
        ),
        (15.0, 3.0, 2.0),
        MAT_FPC, COL_REF, 0.15
    )

# ============================================================
# M3 FASTENERS - VISUAL ONLY
# ============================================================

def add_screw_z(name, x, y, z):
    cylinder(
        name + "_SHAFT",
        (x, y, z),
        3.0, 10.0,
        MAT_STEEL, COL_BOLTS, 'Z'
    )
    cylinder(
        name + "_HEAD",
        (x, y, z + 5.5),
        5.5, 2.0,
        MAT_STEEL, COL_BOLTS, 'Z'
    )

def add_screw_y(name, x, y, z):
    cylinder(
        name + "_SHAFT",
        (x, y, z),
        3.0, 12.0,
        MAT_STEEL, COL_BOLTS, 'Y'
    )
    cylinder(
        name + "_HEAD",
        (x, y - 7.0, z),
        5.5, 2.0,
        MAT_STEEL, COL_BOLTS, 'Y'
    )

if SHOW_FASTENERS:
    # Part 2 to Part 3 flange (visual positioning).
    for x in (-10.0, 10.0):
        add_screw_y("M3_PART2_TO_PART3", x, -5.0, P3_FLANGE_HOLE_Z)

    # Part 1 ears to Part 3 rails.
    for x in (
        -CAMERA_EAR_SPACING / 2.0,
        CAMERA_EAR_SPACING / 2.0
    ):
        add_screw_z("M3_PART1_TO_PART3", x, CAM_Y, PLATFORM_TOP_Z)

    # Part 2 base mounting screws.
    for x in (
        -P2_BASE_HOLE_SPACING / 2.0,
        P2_BASE_HOLE_SPACING / 2.0
    ):
        add_screw_z("M3_PART2_BASE", x, 15.0, 0.0)

# ============================================================
# OPTIONAL EXPLODED VIEW
# ============================================================

if EXPLODED_VIEW:
    for obj in list(COL_P1.objects) + list(COL_REF.objects):
        obj.location.z += 30.0
    for obj in list(COL_P3.objects):
        obj.location.y -= 35.0
    for obj in list(COL_BOLTS.objects):
        obj.location.y -= 20.0

# ============================================================
# LABELS AND PRESENTATION
# ============================================================

add_text(
    "LABEL_PART2",
    "PART 2 - VERTICAL POST",
    (-38, 20, 130), 2.0
)
add_text(
    "LABEL_PART3",
    "PART 3 - L BRACKET",
    (-42, -115, 65), 2.0
)
add_text(
    "LABEL_PART1",
    "PART 1 - CAMERA / FPC EXIT",
    (-25, -80, 105), 2.0
)

if CREATE_GROUND:
    cube(
        "GROUND_REFERENCE",
        (0, -20, -4),
        (150, 180, 1),
        MAT_GROUND, COL_SCENE
    )

# Preview camera
bpy.ops.object.camera_add(location=(180, -230, 180))
preview_camera = bpy.context.object
preview_camera.name = "ASSEMBLY_PREVIEW_CAMERA"
direction = Vector((0, -35, 60)) - preview_camera.location
preview_camera.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
preview_camera.data.lens = 55
scene.camera = preview_camera
move_to_collection(preview_camera, COL_SCENE)

# Area light
bpy.ops.object.light_add(type='AREA', location=(0, -100, 180))
light = bpy.context.object
light.name = "STUDIO_AREA_LIGHT"
light.data.energy = 18000
light.data.shape = 'DISK'
light.data.size = 120
move_to_collection(light, COL_SCENE)

# Set viewport
for area in bpy.context.screen.areas:
    if area.type == 'VIEW_3D':
        area.spaces.active.region_3d.view_distance = 250
        area.spaces.active.region_3d.view_location = (0, -30, 60)
        area.spaces.active.shading.type = 'MATERIAL'

# Select Part 1 as the active object.
deselect_all()
p1.select_set(True)
bpy.context.view_layer.objects.active = p1

# ============================================================
# DESIGN REPORT
# ============================================================

print("")
print("======================================================")
print(" PBL6 CAMERA MOUNT V6 - BUILD COMPLETE")
print("======================================================")
print("PART 1 - CAMERA")
print(f"Plastic body: {CAMERA_BODY_W:.1f} x {CAMERA_BODY_D:.1f} mm")
print(f"Square lens assembly: {LENS_SQUARE:.1f} x {LENS_SQUARE:.1f} mm")
print(f"Lens margins: L/R={LENS_SIDE_MARGIN:.1f}, "
      f"top={LENS_TOP_MARGIN:.1f}, bottom={LENS_BOTTOM_MARGIN:.1f} mm")
print(f"Lens protrusion below body: {LENS_PROTRUSION:.1f} mm")
print(f"Mounting ear spacing: {CAMERA_EAR_SPACING:.1f} mm")
print(f"FPC exits toward -Y; notch width={FPC_SLOT_WIDTH:.1f} mm")
print("")
print("PART 2 - VERTICAL POST")
print(f"Height={P2_HEIGHT:.1f} mm, body width={P2_BODY_WIDTH:.1f} mm")
print(f"Base={P2_BASE_WIDTH:.1f} x {P2_BASE_DEPTH:.1f} x {T:.1f} mm")
print(f"Vertical slot spacing={P2_SLOT_SPACING:.1f} mm")
print(f"Base hole spacing={P2_BASE_HOLE_SPACING:.1f} mm")
print("Two triangular support gussets")
print("")
print("PART 3 - L BRACKET")
print(f"Rail center spacing={P3_RAIL_CENTER_SPACING:.1f} mm")
print(f"Rail inner clearance={P3_RAIL_CENTER_SPACING-P3_RAIL_WIDTH:.1f} mm")
print(f"Horizontal slot length={P3_SLOT_LENGTH:.1f} mm")
print(f"Flange hole spacing={P3_FLANGE_HOLE_SPACING:.1f} mm")
print("End crossbar and two corner gussets")
print("")
print("M3 clearance holes=3.3 mm; slot width=3.4 mm")
print("Camera reference PCB is simplified, not official CAD.")
print("Check real camera/FPC dimensions and mesh before printing.")
print("======================================================")
