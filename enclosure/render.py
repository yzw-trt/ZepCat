# Render ZepCat enclosure views from ZepCat_Enclosure.blend
# usage: blender -b -P render.py -- [view names...]
import bpy, math, os, sys, bmesh
from mathutils import Vector
OUT = '/workspace/zepcat-enclosure'
REN = os.path.join(OUT, 'renders')
REN = os.environ.get('ZEPCAT_REN', REN)
os.makedirs(REN, exist_ok=True)
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
views = argv or ['front', 'back', 'iso_front', 'iso_back', 'ports_rj45', 'ports_usbc', 'buttons', 'exploded', 'section']
RES = (1920, 1200)

bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, 'ZepCat_Enclosure.blend'))
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 96
scene.cycles.use_denoising = True
scene.cycles.device = 'CPU'
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.film_transparent = False
scene.view_settings.view_transform = 'AgX'
try:
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception as e:
    print(e)

world = bpy.data.worlds.new('W'); scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs[0].default_value = (0.80, 0.81, 0.83, 1)
bg.inputs[1].default_value = 0.6

def area(name, loc, energy, size, target):
    ld = bpy.data.lights.new(name, 'AREA'); ld.energy = energy; ld.size = size
    ob = bpy.data.objects.new(name, ld); scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return ob

C = Vector((71.5, 36.5, 22.0))
# lights on both sides of Z so front (screen, -Z) and back (+Z) are lit
for nm, loc, e, s in [
    ('Kp', (71.5 - 150, 36.5 - 160, 240), 1.2e6, 180),
    ('Fp', (71.5 + 200, 36.5 - 60, 140), 4.0e5, 220),
    ('Rp', (71.5 + 40, 36.5 + 220, 180), 6.0e5, 160),
    ('Kn', (71.5 - 150, 36.5 - 160, -200), 1.2e6, 180),
    ('Fn', (71.5 + 200, 36.5 - 60, -120), 4.0e5, 220),
    ('Rn', (71.5 + 40, 36.5 + 220, -150), 6.0e5, 160),
    ('Sx1', (71.5 + 300, 36.5, 22), 4.0e5, 200),
    ('Sx0', (71.5 - 300, 36.5, 22), 3.0e5, 200),
    ('Sy1', (71.5, 36.5 + 320, 22), 4.0e5, 200),
    ('Sy0', (71.5, 36.5 - 320, 22), 4.0e5, 200),
]:
    area(nm, loc, e, s, C)

# ground plane (shadow catcher-like light grey)
bpy.ops.mesh.primitive_plane_add(size=3000, location=(71.5, 36.5, 0))
ground = bpy.context.active_object; ground.name = 'Ground'
gm = bpy.data.materials.new('Ground'); gm.use_nodes = True
b = gm.node_tree.nodes['Principled BSDF']
b.inputs['Base Color'].default_value = (0.70, 0.71, 0.73, 1); b.inputs['Roughness'].default_value = 0.85
ground.data.materials.append(gm)

cam_d = bpy.data.cameras.new('Cam'); cam = bpy.data.objects.new('Cam', cam_d); scene.collection.objects.link(cam)
scene.camera = cam
cam_d.clip_start = 1.0; cam_d.clip_end = 5000

def look(cam_loc, target, ortho=None, lens=70, up='Y'):
    cam.location = cam_loc
    d = (Vector(target) - Vector(cam_loc)).normalized()
    if up == 'Y':
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    else:
        # explicit up vector
        z = -d
        u = Vector(up)
        x = u.cross(z).normalized()
        y = z.cross(x).normalized()
        from mathutils import Matrix
        cam.rotation_euler = Matrix((x, y, z)).transposed().to_euler()
    if ortho:
        cam_d.type = 'ORTHO'; cam_d.ortho_scale = ortho
    else:
        cam_d.type = 'PERSP'; cam_d.lens = lens

def set_ground_z(z, visible=True):
    ground.location = (71.5, 36.5, z)
    ground.rotation_euler = (0, 0, 0)
    ground.hide_render = not visible

# ---- render-only detail: RS485 pluggable terminal faces (3 poles: wire entry + cage + screw) ----
# Added only in the render scene; the .blend / STL geometry is not modified.
def _mat(name, col, rough=0.5, metal=0.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    return m

def _rbox(name, x0, x1, y0, y1, z0, z1, mat, bev=0.08):
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    ob = bpy.context.active_object; ob.name = name
    ob.scale = (x1 - x0, y1 - y0, z1 - z0)
    bpy.ops.object.transform_apply(scale=True)
    if bev:
        md = ob.modifiers.new('bev', 'BEVEL'); md.width = bev; md.segments = 2
    ob.data.materials.append(mat)
    return ob

def _cyl_y(name, cx, cy, cz, r, depth, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=r, depth=depth, location=(cx, cy, cz), rotation=(math.pi / 2, 0, 0))
    ob = bpy.context.active_object; ob.name = name
    ob.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    return ob

def add_rs485_detail():
    green = bpy.data.materials['Terminal_Green']
    gd = _mat('RS485_GreenDark', (0.025, 0.16, 0.04), 0.55)
    hole = _mat('RS485_HoleDark', (0.006, 0.006, 0.006), 0.8)
    cage = _mat('RS485_Cage', (0.55, 0.45, 0.20), 0.35, 1.0)
    steel = _mat('RS485_Screw', (0.62, 0.62, 0.64), 0.28, 1.0)
    slot = _mat('RS485_Slot', (0.05, 0.05, 0.05), 0.6)
    FY = 70.2   # socket front face (model Y)
    for tag, sx0, sx1 in [('J6', 56.48, 68.67), ('J7', 86.48, 98.67)]:
        pitch = (sx1 - sx0) / 3.0
        _rbox('RSD_%s_plate' % tag, sx0 + 0.3, sx1 - 0.3, FY - 0.05, FY + 0.35, 25.0, 34.6, green, 0.15)
        _rbox('RSD_%s_panel' % tag, sx0 + 1.0, sx1 - 1.0, FY + 0.30, FY + 0.36, 25.5, 34.1, gd, 0.05)
        for i in range(3):
            px = sx0 + pitch * (i + 0.5)
            _rbox('RSD_%s_entry%d' % (tag, i), px - 1.35, px + 1.35, FY + 0.30, FY + 0.62, 26.3, 29.1, hole, 0.12)
            _rbox('RSD_%s_cage%d' % (tag, i), px - 0.95, px + 0.95, FY + 0.40, FY + 0.46, 26.6, 27.5, cage, 0.03)
            _cyl_y('RSD_%s_screw%d' % (tag, i), px, FY + 0.50, 31.9, 1.25, 0.30, steel)
            _rbox('RSD_%s_slot%d' % (tag, i), px - 1.0, px + 1.0, FY + 0.64, FY + 0.67, 31.78, 32.02, slot, 0.0)
            if i < 2:
                dx = sx0 + pitch * (i + 1)
                _rbox('RSD_%s_div%d' % (tag, i), dx - 0.22, dx + 0.22, FY + 0.34, FY + 0.75, 25.6, 34.0, green, 0.05)
add_rs485_detail()

objs = {o.name: o for o in bpy.data.objects}
original = {o.name: o.location.copy() for o in bpy.data.objects}
orig_rot = {o.name: o.rotation_euler.copy() for o in bpy.data.objects}
orig_quat = {o.name: o.rotation_quaternion.copy() for o in bpy.data.objects}

def reset():
    for o in list(bpy.data.objects):
        if o.name.startswith('SEC_'):
            bpy.data.objects.remove(o, do_unlink=True)
    for n, l in original.items():
        o = bpy.data.objects.get(n)
        if o:
            o.location = l.copy(); o.hide_render = False
            if n in orig_rot:
                o.rotation_euler = orig_rot[n]
                o.rotation_quaternion = orig_quat[n]
    ground.hide_render = False

def render(name):
    scene.render.filepath = os.path.join(REN, name)
    bpy.ops.render.render(write_still=True)
    print('RENDERED', name)

def group(o):
    n = o.name
    if n == 'Ground' or n.startswith('SEC_'): return None
    if o.type not in ('MESH', 'FONT'): return None
    if n == 'Front_Frame' or n.startswith('Button_') or n.startswith('RSD_'): return 'front'
    # side labels are printed on the front-frame side walls: keep them on the front frame in the exploded view
    if n.startswith('Lbl_') and n not in ('Lbl_ZepCat', 'Lbl_sub') and not n.startswith('Lbl_LED'): return 'front'
    if n == 'Back_Cover' or n.startswith('LightPipe') or n in ('Lbl_ZepCat', 'Lbl_sub') or n.startswith('Lbl_LED'): return 'back'
    if n.startswith('Screw'): return 'screw'
    if n.startswith('Screen'): return 'screen'
    if n.startswith('Battery'): return 'battery'
    return 'pcb'

def move_group(g, dz):
    for o in bpy.data.objects:
        if group(o) == g:
            o.location.z += dz

# orientation for display: rotate whole product 180deg about X so the screen (-Z) faces up (+Z).
# Use a root empty.
root = bpy.data.objects.new('ROOT', None); scene.collection.objects.link(root)
for o in list(bpy.data.objects):
    if o is root or o is ground or o.type in ('LIGHT', 'CAMERA'): continue
    if o.parent is None:
        o.parent = root

def orient(mode):
    # 'screen_up': rotate 180 about X through centre -> screen faces +Z, +X stays +X? rotation about X maps +X->+X, +Y->-Y, +Z->-Z
    if mode == 'screen_up':
        root.rotation_euler = (math.pi, 0, 0)
        root.location = (0, 73.0, 44.4)
    elif mode == 'back_up':
        root.rotation_euler = (0, 0, 0)
        root.location = (0, 0, 0)
    elif mode == 'stand':
        # +90deg about X: model +Y (RJ45 side) -> +Z (up), model +Z (back) -> -Y (towards camera).
        # (x, y, z) -> (x, 44.4 - z, y); product rests on its Y=0 long side. Back text up (+Y local) -> +Z.
        root.rotation_euler = (math.pi / 2, 0, 0)
        root.location = (0, 44.4, 0)
    bpy.context.view_layer.update()
    bpy.context.view_layer.update()

ZTOP = 44.4

def _spin_label(nm, ang, axis):
    o = bpy.data.objects.get(nm)
    if not o: return
    from mathutils import Matrix
    piv = o.matrix_world.translation.copy()
    o.matrix_world = Matrix.Translation(piv) @ Matrix.Rotation(ang, 4, axis) @ Matrix.Translation(-piv) @ o.matrix_world

for v in views:
    reset()
    if v == 'front':
        orient('screen_up'); set_ground_z(0, False)
        # looking down -Z; up = +Y so image right = +X (buttons on right), no mirror
        look((71.5, 36.5, 400), (71.5, 36.5, 0), ortho=180, up=(0, 1, 0))
        render('01_front.png')
    elif v == 'back':
        orient('back_up'); set_ground_z(0, False)
        look((71.5, 36.5, 440), (71.5, 36.5, ZTOP), ortho=180, up=(0, 1, 0))
        render('02_back.png')
    elif v == 'iso_front':
        orient('screen_up'); set_ground_z(-0.0, True)
        look((71.5 + 150, 36.5 - 210, 190), (71.5, 36.5, 20), lens=70, up=(0, 0, 1))
        render('03_iso45_front.png')
    elif v == 'iso_back':
        orient('back_up'); set_ground_z(0.0, True)
        look((71.5 + 160, 36.5 - 200, 44.4 + 170), (71.5, 36.5, 22), lens=70, up=(0, 0, 1))
        render('04_iso_back.png')
    elif v == 'ports_rj45':
        # stands on USB-C long side: RJ45/RS485/USB-A side faces up, back cover faces camera
        orient('stand'); set_ground_z(0.0, True)
        # standing views: RJ45-side labels (text up = model +Z -> world -Y) would read upside down on the
        # top face; turn them 180deg about the face normal (world Z) so they read upright. Render-only.
        for nm in ('Lbl_LAN', 'Lbl_RS485-1', 'Lbl_RS485-2', 'Lbl_USB'):
            _spin_label(nm, math.pi, 'Z')
        bpy.context.view_layer.update()
        # standing views: RJ45-side labels (text up = model +Z -> world -Y) would read upside down on the
        # top face; turn them 180deg about the face normal (world Z) so they read upright. Render-only.
        for nm in ('Lbl_LAN', 'Lbl_RS485-1', 'Lbl_RS485-2', 'Lbl_USB'):
            _spin_label(nm, math.pi, 'Z')
        bpy.context.view_layer.update()
        look((71.5 + 80, -250, 73 + 160), (71.5, 8, 36.5), lens=75, up=(0, 0, 1))
        render('05_side_ports_RJ45_RS485_USBA.png')
    elif v == 'ports_usbc':
        orient('back_up'); set_ground_z(0.0, True)
        look((71.5 - 90, -260, 120), (71.5, 12, 22), lens=75, up=(0, 0, 1))
        render('06_side_ports_USBC_MicroSD.png')
    elif v == 'buttons':
        # stands on USB-C long side; camera from +X/-Y shows button end and back cover
        orient('stand'); set_ground_z(0.0, True)
        # button labels are authored with text up = model +Z; when standing, rotate them 90deg about the
        # face normal so text up = model +Y (= world +Z, upright). Render-only, reset per view.
        from mathutils import Matrix
        for nm in ('Lbl_PWR', 'Lbl_RST', 'Lbl_MASK'):
            o = bpy.data.objects.get(nm)
            if o:
                piv = o.matrix_world.translation.copy()
                rot = Matrix.Rotation(-math.pi / 2, 4, 'X')
                o.matrix_world = Matrix.Translation(piv) @ rot @ Matrix.Translation(-piv) @ o.matrix_world
        bpy.context.view_layer.update()
        look((143 + 250, -110, 36.5 + 80), (110, 8, 36.5), lens=70, up=(0, 0, 1))
        render('07_side_buttons.png')
    elif v == 'exploded':
        orient('back_up'); set_ground_z(0.0, True)
        move_group('screen', 20)
        move_group('battery', 45)
        move_group('pcb', 85)
        move_group('back', 120)
        move_group('screw', 150)
        _t = Vector((71.5, 36.5, 81)); _c = Vector((71.5 + 190, 36.5 - 260, 150))
        look(tuple(_t + (_c - _t) * 2.15), tuple(_t), lens=62, up=(0, 0, 1))
        render('08_exploded.png')
    elif v == 'section':
        orient('back_up'); set_ground_z(0, False)
        # cut plane X = 21.6 (through RJ45 centre kx=18.1 and screw column kx=4.08 -> X=7.58 is not; choose through RJ45 centre)
        XC = 21.57
        dg = bpy.context.evaluated_depsgraph_get()
        for o in list(bpy.data.objects):
            if o.type not in ('MESH', 'FONT') or o.name == 'Ground' or o.name.startswith('SEC_'):
                continue
            if o.type == 'FONT':
                me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
            else:
                me = o.data.copy()
            cp = bpy.data.objects.new('SEC_' + o.name, me)
            scene.collection.objects.link(cp)
            cp.matrix_world = o.matrix_world.copy()
            for m_ in o.data.materials:
                if o.type == 'FONT' and len(me.materials) == 0:
                    me.materials.append(m_)
            # apply transform
            bpy.context.view_layer.update()
            mw = cp.matrix_world.copy()
            me.transform(mw); cp.matrix_world.identity()
            bm = bmesh.new(); bm.from_mesh(me)
            geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=(XC, 0, 0), plane_no=(-1, 0, 0), clear_outer=True, clear_inner=False)
            bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(me); bm.free()
            o.hide_render = True
            cp.parent = root
            cp.matrix_parent_inverse = root.matrix_world.inverted()
        # stand on USB-C long side so the back-cover text is upright; cut face (X = XC) seen from -X
        orient('stand')
        # standing views: RJ45-side labels (text up = model +Z -> world -Y) would read upside down on the
        # top face; turn them 180deg about the face normal (world Z) so they read upright. Render-only.
        for nm in ('Lbl_LAN', 'Lbl_RS485-1', 'Lbl_RS485-2', 'Lbl_USB'):
            _spin_label(nm, math.pi, 'Z')
        bpy.context.view_layer.update()
        _t = Vector((XC, 22, 36.5)); _c = Vector((XC - 170, 36.5 - 150, 73 + 120))
        look(tuple(_t + (_c - _t) * 1.35), tuple(_t), lens=60, up=(0, 0, 1))
        render('09_section.png')
print('DONE')
