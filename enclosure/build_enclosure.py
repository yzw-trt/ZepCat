
import bpy, bmesh, math, os, json
from mathutils import Vector, Matrix

OUT = '/workspace/zepcat-enclosure'
REN = os.path.join(OUT, 'renders')
os.makedirs(REN, exist_ok=True)

# ------------------------------------------------------------------ helpers
def new_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob

def rrect_pts(w, h, r, n=10, cx=0.0, cy=0.0):
    r = min(r, w/2 - 1e-4, h/2 - 1e-4)
    r = max(r, 0.01)
    pts = []
    corners = [(w/2 - r, h/2 - r, 0), (-(w/2 - r), h/2 - r, 90), (-(w/2 - r), -(h/2 - r), 180), (w/2 - r, -(h/2 - r), 270)]
    for (x, y, a0) in corners:
        for i in range(n + 1):
            a = math.radians(a0 + 90.0 * i / n)
            pts.append((cx + x + r * math.cos(a), cy + y + r * math.sin(a)))
    # dedupe consecutive
    out = []
    for p in pts:
        if not out or (abs(p[0]-out[-1][0]) > 1e-6 or abs(p[1]-out[-1][1]) > 1e-6):
            out.append(p)
    return out

def prism_z(name, pts, z0, z1):
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for x, y in pts]
    top = [bm.verts.new((x, y, z1)) for x, y in pts]
    bm.faces.new(bot); bm.faces.new(top)
    m = len(pts)
    for i in range(m):
        j = (i + 1) % m
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    return new_obj(name, bm)

def rbox(name, x0, x1, y0, y1, z0, z1, r=0.5):
    return prism_z(name, rrect_pts(x1 - x0, y1 - y0, r, cx=(x0 + x1) / 2, cy=(y0 + y1) / 2), z0, z1)

def box(name, x0, x1, y0, y1, z0, z1):
    return rbox(name, x0, x1, y0, y1, z0, z1, r=0.01)

def cyl(name, cx, cy, z0, z1, r, n=48, r2=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r if r2 is None else r2, depth=(z1 - z0))
    ob = new_obj(name, bm)
    ob.location = (cx, cy, (z0 + z1) / 2)
    return ob

def prism_axis(name, pts2d, a0, a1, axis, u0=0.0, v0=0.0):
    """pts2d in (u,v); extrude along axis from a0 to a1. axis 'X': u=Y,v=Z ; 'Y': u=X, v=Z."""
    bm = bmesh.new()
    def P(u, v, a):
        if axis == 'X': return (a, u + u0, v + v0)
        if axis == 'Y': return (u + u0, a, v + v0)
    lo = [bm.verts.new(P(u, v, a0)) for u, v in pts2d]
    hi = [bm.verts.new(P(u, v, a1)) for u, v in pts2d]
    bm.faces.new(lo); bm.faces.new(hi)
    m = len(pts2d)
    for i in range(m):
        j = (i + 1) % m
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    return new_obj(name, bm)

def rbox_axis(name, axis, a0, a1, u0, u1, v0, v1, r=0.5):
    pts = rrect_pts(u1 - u0, v1 - v0, r, cx=(u0 + u1) / 2, cy=(v0 + v1) / 2)
    return prism_axis(name, pts, a0, a1, axis)

def boolean(target, cutter, op='DIFFERENCE'):
    m = target.modifiers.new('bool', 'BOOLEAN')
    m.operation = op
    m.solver = 'EXACT'
    m.object = cutter
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=m.name)
    me = cutter.data
    bpy.data.objects.remove(cutter)
    bpy.data.meshes.remove(me)
    return target

def join(objs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    return ob

def apply_loc(ob):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# ------------------------------------------------------------------ parameters (mm), model coords: X = kicad_x + 3.5, Y = 70.5 - kicad_y, Z up from front face
def MX(kx): return kx + 3.5
def MY(ky): return 70.5 - ky

L, W = 143.0, 73.0
WALL = 2.0
ZF = 1.6                 # front wall thickness
# stack: screen 1.6..5.1, gap 0.5, two 110x60x8 cells stacked 5.6..21.6, gap 0.5, bottom parts 1.0, PCB 23.1..24.7
ZG0, ZG1 = 1.6, 2.3          # cover glass
ZL0, ZL1 = 2.3, 5.1          # LCD + backlight module
ZB0, ZB1 = 5.6, 21.6         # two 8 mm cells stacked
ZP0, ZP1 = 23.1, 24.7        # PCB bottom..top
ZPT = ZP1
RJ_TOP = ZPT + 13.3
HEADROOM = 4.4               # RJ45 top to back-cover inner face
TBACK = 2.0
ZSPLIT = RJ_TOP + HEADROOM   # parting plane = back cover inner face
ZBACK = ZSPLIT + TBACK
RO = 3.0                  # outer corner radius; inner cavity corner R1.0 clears the 138x68 screen module corners

# stack
ZG0, ZG1 = 1.6, 2.3          # cover glass
ZL0, ZL1 = 2.3, 5.1          # LCD + backlight module

OPEN = {}  # record openings for README

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ------------------------------------------------------------------ FRONT FRAME
front = rbox('Front_Frame', 0, L, 0, W, 0, ZSPLIT, RO)
cav = rbox('cav', WALL, L - WALL, WALL, W - WALL, ZF, ZSPLIT + 5, RO - WALL)
boolean(front, cav)
# screen window
win = rbox('win', MX(-0.3), MX(136.3), MY(66.7), MY(1.3), -1, ZF + 0.5, 1.5)
boolean(front, win)
# LCD retaining ribs: four small ledges? -> use a support ledge ring behind glass on long sides: skip, screen held by adhesive gasket

# connector openings on the two long sides. side y: 'bottom' = Y small (kicad y=0 edge), 'top' = Y large
def side_cut(name, side, kx0, kx1, z0, z1, r=0.6):
    if side == 'top':
        return rbox_axis(name, 'Y', -1, WALL + 1, MX(kx0), MX(kx1), z0, z1, r)
    else:
        return rbox_axis(name, 'Y', W - WALL - 1, W + 1, MX(kx0), MX(kx1), z0, z1, r)

openings = [
    # name, side, kx0, kx1, z0, z1, radius
    ('J5_RJ45',   'bottom', 9.1, 27.1, ZPT, ZPT + 13.9, 0.8),
    ('J6_RS485_CH1', 'bottom', 52.2, 65.9, ZPT - 0.3, ZPT + 12.3, 0.8),
    ('J7_RS485_CH2', 'bottom', 82.2, 95.9, ZPT - 0.3, ZPT + 12.3, 0.8),
    ('J8_USB_A',  'bottom', 111.2, 127.9, ZPT - 0.2, ZPT + 7.5, 0.8),
    ('J1_USB_C',  'top', 40.7, 51.4, ZPT - 0.2, ZPT + 3.8, 1.6),
    ('J9_MicroSD','top', 66.8, 81.3, ZPT - 0.1, ZPT + 2.7, 0.6),
]
for (nm, side, a, b_, z0, z1, r) in openings:
    boolean(front, side_cut('cut_' + nm, side, a, b_, z0, z1, r))
    OPEN[nm] = dict(side=side, kx=(a, b_), z=(z0, z1))

# right side buttons (kicad x = 136 edge -> model X = L side)
BTN_KY = {'SW1_PWR': 29.07, 'SW2_RST': 39.08, 'SW3_MASKROM': 49.08}
BTN_Z = ZPT + 1.3
for nm, ky in BTN_KY.items():
    c = rbox_axis('cut_' + nm, 'X', L - WALL - 1, L + 1, MY(ky) - 3.2, MY(ky) + 3.2, BTN_Z - 1.9, BTN_Z + 1.9, 1.2)
    boolean(front, c)

# PCB support posts at H1..H4 + ribs tying posts to side walls
HOLES = [(4.08, 4.08), (132.07, 4.08), (4.08, 64.08), (132.07, 64.08)]
ZR0, ZR1 = 5.6, ZP0   # post runs from behind the screen (corner, beside battery) up to PCB bottom
for i, (hx, hy) in enumerate(HOLES):
    px, py = MX(hx), MY(hy)
    shoulder = cyl('post%d' % i, px, py, ZR0, ZP0, 2.3)
    boolean(front, shoulder, 'UNION')
    # pilot hole is cut AFTER the ribs are unioned (ribs cross the post axis and would refill the hole)
    # ribs to the two nearest walls
    xwall = WALL if hx < 68 else L - WALL
    ywall = W - WALL if hy < 34 else WALL   # model Y = 70.5 - kicad_y: small kicad y -> large model Y
    rx0, rx1 = sorted([px, xwall + (-0.5 if hx < 68 else 0.5)])   # overlap the side wall by 0.5 so the post is fused to the shell
    ribx = box('ribx', rx0, rx1, py - 0.8, py + 0.8, ZR0, ZP0)
    boolean(front, ribx, 'UNION')
    ry0, ry1 = sorted([py, ywall + (0.5 if hy < 34 else -0.5)])   # overlap the side wall by 0.5
    riby = box('riby', px - 0.8, px + 0.8, ry0, ry1, ZR0, ZP0)
    boolean(front, riby, 'UNION')
# pilot holes for M2.5 self-tapping screws: dia 2.1, blind, from post top (ZP0) down to ZP0-7.0.
# Cut after ribs so the ribs cannot refill them.
for i, (hx, hy) in enumerate(HOLES):
    boolean(front, cyl('pilot%d' % i, MX(hx), MY(hy), ZP0 - 7.0, ZP0 + 0.5, 1.05, n=32))

# ------------------------------------------------------------------ BACK COVER
back = rbox('Back_Cover', 0, L, 0, W, ZSPLIT, ZBACK, RO)
lip = rbox('lip', WALL + 0.25, L - WALL - 0.25, WALL + 0.25, W - WALL - 0.25, ZSPLIT - 1.5, ZSPLIT + 0.01, RO - WALL - 0.25)
lipin = rbox('lipin', WALL + 1.75, L - WALL - 1.75, WALL + 1.75, W - WALL - 1.75, ZSPLIT - 2, ZSPLIT + 0.5, RO - WALL - 1.75)
boolean(lip, lipin)
boolean(back, lip, 'UNION')
for i, (hx, hy) in enumerate(HOLES):
    px, py = MX(hx), MY(hy)
    boss = cyl('boss', px, py, ZP1, ZSPLIT + 0.01, 2.3)
    boolean(boss, cyl('bh', px, py, ZP1 - 0.5, ZSPLIT + 0.5, 1.4))
    boolean(back, boss, 'UNION')
    boolean(back, cyl('sh', px, py, ZSPLIT - 2, ZBACK + 1, 1.4))
    boolean(back, cyl('cb', px, py, ZBACK - 1.0, ZBACK + 1, 2.45))
# LED light-pipe holes D3 red (126.08,29.07), D11 green (126.08,34.08), D12 blue (126.08,39.08)
LEDS = [('D3_CHG', 126.08, 29.07), ('D11_PWR', 126.08, 34.08), ('D12_SYS', 126.08, 39.08)]
for nm, lx, ly in LEDS:
    boolean(back, cyl('led', MX(lx), MY(ly), ZSPLIT - 2, ZBACK + 1, 1.25, n=40))

# ------------------------------------------------------------------ BUTTON CAPS (separate printed parts)
caps = []
for nm, ky in BTN_KY.items():
    cy = MY(ky)
    cap = rbox_axis('cap', 'X', L - 2.0, L + 0.6, cy - 2.95, cy + 2.95, BTN_Z - 1.65, BTN_Z + 1.65, 1.0)
    stem = rbox_axis('stem', 'X', 137.9, L - 2.0 + 0.01, cy - 1.8, cy + 1.8, BTN_Z - 1.2, BTN_Z + 1.2, 0.6)
    fl = rbox_axis('fl', 'X', L - WALL - 0.8, L - WALL, cy - 3.7, cy + 3.7, BTN_Z - 2.4, BTN_Z + 2.4, 1.2)
    boolean(cap, stem, 'UNION')
    boolean(cap, fl, 'UNION')
    cap.name = 'Button_' + nm
    caps.append(cap)

# ------------------------------------------------------------------ SCREWS & LIGHT PIPES
screws = []
for i, (hx, hy) in enumerate(HOLES):
    px, py = MX(hx), MY(hy)
    s = cyl('screw', px, py, ZP0 - 5.5, ZBACK - 1.0, 1.0)
    hd = cyl('head', px, py, ZBACK - 1.0, ZBACK - 0.05, 2.35)
    boolean(s, hd, 'UNION')
    s.name = 'Screw_M2.5_%d' % (i + 1)
    screws.append(s)
pipes = []
pipe_caps = []
for nm, lx, ly in LEDS:
    p = cyl('lp', MX(lx), MY(ly), ZPT + 0.7 + 0.3, ZBACK - 0.3, 1.15, n=40)
    p.name = 'LightPipe_' + nm
    pipes.append(p)
    c = cyl('lpc', MX(lx), MY(ly), ZBACK - 0.3, ZBACK - 0.02, 1.15, n=40)
    c.name = 'LightPipeCap_' + nm
    pipe_caps.append(c)

# ------------------------------------------------------------------ INTERNALS (for visualisation)
internals = []
glass = rbox('Screen_CoverGlass', MX(-1.0), MX(137.0), MY(68.0), MY(0.0), ZG0, ZG1, 0.8)
lcd = rbox('Screen_LCD_Module', MX(-0.8), MX(136.8), MY(67.8), MY(0.2), ZL0, ZL1, 0.6)
internals += [glass, lcd]
bats = []
# two 110 x 60 x 8 mm pouch cells stacked (README: ~110x60x8mm each); side-by-side cannot fit 136x68 board
BCX, BCY = MX(68.0), MY(34.0)
for k, (z0, z1) in enumerate([(ZB0, ZB0 + 8.0), (ZB0 + 8.0, ZB1)]):
    bt = rbox('Battery_%d' % (k + 1), BCX - 55.0, BCX + 55.0, BCY - 30.0, BCY + 30.0, z0, z1, 2.0)
    bats.append(bt)
internals += bats

# PCB outline with rounded corners and holes
pcbpts = rrect_pts(136.0, 68.0, 2.5, cx=MX(68.0), cy=MY(34.0))
pcb = prism_z('PCB', pcbpts, ZP0, ZP1)
for (hx, hy) in HOLES:
    boolean(pcb, cyl('h', MX(hx), MY(hy), ZP0 - 1, ZP1 + 1, 1.35, n=32))
internals.append(pcb)

comps = []
def comp(name, kx0, kx1, ky0, ky1, h, z0=None, r=0.3):
    z0 = ZPT if z0 is None else z0
    o = rbox(name, MX(kx0), MX(kx1), MY(ky1), MY(ky0), z0, z0 + h, r)
    comps.append(o); return o
# connectors: bodies start slightly inside; front faces at board edge
rj = comp('J5_RJ45_body', 9.82, 26.32, 0.1, 21.6, 13.3, r=0.4)
# RJ45 mouth recess (dark inset) on the front face
m = rbox_axis('rj_mouth', 'Y', MY(0.1) - 3.0, MY(0.1) + 1.2, MX(12.3), MX(23.9), ZPT + 0.6, ZPT + 12.4, 0.5)
usbA = comp('J8_USB_A_body', 112.3, 126.8, 0.3, 14.3, 6.8, r=0.3)
for nm, a, b_ in [('J6', 52.98, 65.17), ('J7', 82.98, 95.17)]:
    comp(nm + '_RS485_socket', a, b_, 0.3, 10.3, 10.2, r=0.3)
usbc = comp('J1_USB_C_body', 41.28, 50.88, 60.0, 68.0, 3.26, r=1.2)
tf = comp('J9_MicroSD_socket', 66.48, 81.67, 52.3, 67.9, 1.9, r=0.3)
for nm, ky in BTN_KY.items():
    comp(nm + '_switch', 129.57, 133.57, ky - 2.8, ky + 2.8, 2.5, r=0.3)
    # actuator nub toward the edge
    comp(nm + '_actuator', 133.57, 134.4, ky - 1.3, ky + 1.3, 1.8, z0=ZPT + 0.35, r=0.2)
for nm, lx, ly in LEDS:
    comp(nm + '_LED0603', lx - 1.05, lx + 1.05, ly - 0.6, ly + 0.6, 0.7, r=0.1)
# representative other top parts
comp('U8_RK3568', 58.0, 77.0, 31.0, 50.0, 1.0)
comp('U6_LPDDR4', 38.5, 50.5, 32.0, 49.0, 1.0)
comp('U7_eMMC', 88.0, 99.5, 34.0, 47.5, 1.0)
comp('U11_ADM2587E', 52.0, 66.0, 13.0, 23.0, 2.6)
comp('U12_ADM2587E', 82.0, 96.0, 13.0, 23.0, 2.6)
comp('U10_RTL8211F', 31.0, 37.0, 14.0, 20.0, 0.9)
comp('L_inductor1', 33.0, 39.0, 47.5, 53.5, 3.0)
comp('L_inductor2', 43.0, 48.5, 51.0, 56.5, 2.5)
comp('J2_BAT_conn', 16.18, 22.97, 61.18, 63.98, 4.5)
comp('J10_UART_dbg', 93.64, 102.51, 60.95, 64.2, 8.5)
comp('J3_FPC_LCD', 5.83, 11.32, 26.68, 51.48, 2.0)
comp('J4_FPC_CTP', 5.83, 11.32, 53.18, 60.98, 2.0)
for k, (cx, cy, sx, sy, h) in enumerate([(70, 30, 3, 3, 2.0), (110, 20, 4, 4, 1.6), (110, 55, 5, 3, 1.2),
                                        (30, 45, 2, 3, 1.0), (60, 58, 4, 2, 1.2), (100, 10, 3, 3, 1.5),
                                        (118, 45, 3, 3, 1.0), (75, 45, 2, 2, 0.8), (15, 50, 2, 4, 1.0)]):
    comp('misc_%d' % k, cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, h, r=0.15)
# bottom side small passives
for k, (cx, cy) in enumerate([(60.8, 29.8), (66, 41), (72, 52.3), (108, 42), (83, 32)]):
    o = rbox('bot_%d' % k, MX(cx - 1), MX(cx + 1), MY(cy + 0.6), MY(cy - 0.6), ZP0 - 1.0, ZP0, 0.1)
    comps.append(o)

for o in comps:
    apply_loc(o)
for o in internals + caps + screws + pipes + pipe_caps + [front, back]:
    apply_loc(o)

# RJ45 mouth cut
boolean(rj, m)
mouth = rbox_axis('usba_mouth', 'Y', MY(0.3) - 3.0, MY(0.3) + 1.0, MX(113.6), MX(125.6), ZPT + 0.9, ZPT + 6.0, 0.3)
boolean(usbA, mouth)
cm = rbox_axis('usbc_mouth', 'Y', MY(68.0) - 1.0, MY(68.0) + 2.5, MX(42.2), MX(49.9), ZPT + 0.5, ZPT + 2.8, 1.0)
boolean(usbc, cm)
tm = rbox_axis('tf_mouth', 'Y', MY(67.9) - 1.0, MY(67.9) + 2.5, MX(68.0), MX(80.0), ZPT + 0.4, ZPT + 1.6, 0.2)
boolean(tf, tm)

# dark socket interiors + plug tongues so RJ45 / USB-A / USB-C read as sockets
liners = []
def liner(name, axis_a0, axis_a1, u0, u1, v0, v1, r=0.3):
    o = rbox_axis(name, 'Y', axis_a0, axis_a1, u0, u1, v0, v1, r); liners.append(o); return o
# RJ45 (model Y = W side): mouth cut from Y 67.4 inward; dark back wall, tongue in middle
liner('Liner_RJ45_back', MY(0.1) - 3.0, MY(0.1) - 2.6, MX(12.3), MX(23.9), ZPT + 0.6, ZPT + 12.4, 0.4)
liner('Liner_RJ45_tongue', MY(0.1) - 2.6, MY(0.1) - 0.6, MX(14.6), MX(21.6), ZPT + 5.6, ZPT + 7.0, 0.2)
for i, kx in enumerate([13.3 + 1.02 * k for k in range(8)]):
    liner('Liner_RJ45_contact%d' % i, MY(0.1) - 2.2, MY(0.1) - 0.8, MX(kx), MX(kx + 0.35), ZPT + 6.9, ZPT + 8.6, 0.05)
# USB-A: mouth from Y ~67.2 ; tongue plate horizontal
liner('Liner_USBA_back', MY(0.3) - 3.0, MY(0.3) - 2.6, MX(113.6), MX(125.6), ZPT + 0.9, ZPT + 6.0, 0.2)
liner('Liner_USBA_tongue', MY(0.3) - 2.6, MY(0.3) - 0.3, MX(114.6), MX(124.6), ZPT + 3.6, ZPT + 5.0, 0.15)
# USB-C (model Y = 0 side): mouth cut inward to MY(68)+2.5 = 5.0
liner('Liner_USBC_back', MY(68.0) + 2.1, MY(68.0) + 2.5, MX(42.2), MX(49.9), ZPT + 0.5, ZPT + 2.8, 0.9)
liner('Liner_USBC_tongue', MY(68.0) + 0.4, MY(68.0) + 2.1, MX(43.4), MX(48.7), ZPT + 1.35, ZPT + 1.95, 0.25)

for o in liners: apply_loc(o)
print('BUILD OK', len(front.data.polygons), len(back.data.polygons))

# ------------------------------------------------------------------ materials
def mat(name, color, rough=0.5, metal=0.0, emit=None, estr=0.0, trans=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if emit is not None:
        b.inputs['Emission Color'].default_value = (*emit, 1)
        b.inputs['Emission Strength'].default_value = estr
    if trans:
        try: b.inputs['Transmission Weight'].default_value = trans
        except KeyError: pass
    return m

M = dict(
    shell=mat('Shell_DarkGrey', (0.012, 0.012, 0.013), 0.55),
    cap=mat('Button_Grey', (0.11, 0.115, 0.12), 0.42),
    glass=mat('Screen_Glass', (0.003, 0.003, 0.004), 0.06),
    lcd=mat('LCD_Module', (0.05, 0.05, 0.055), 0.5, 0.3),
    bat=mat('Battery_Pouch', (0.55, 0.56, 0.58), 0.35, 0.8),
    pcb=mat('PCB_Green', (0.01, 0.12, 0.04), 0.45),
    metal=mat('Connector_Metal', (0.6, 0.6, 0.62), 0.3, 1.0),
    tongue=mat('Socket_Tongue', (0.12, 0.12, 0.13), 0.5),
    socket=mat('Socket_Dark', (0.004, 0.004, 0.004), 0.7),
    contact=mat('Contact_Gold', (0.8, 0.6, 0.2), 0.3, 1.0),
    plastic=mat('Connector_Black', (0.02, 0.02, 0.02), 0.5),
    green=mat('Terminal_Green', (0.05, 0.3, 0.08), 0.5),
    ic=mat('IC_Black', (0.015, 0.015, 0.015), 0.4),
    screw=mat('Screw_Steel', (0.25, 0.25, 0.26), 0.35, 1.0),
    lp_milky=mat('LP_Milky', (0.80, 0.80, 0.78), 0.35, trans=0.5),
    lp_r=mat('LP_Red', (0.6, 0.02, 0.02), 0.2, trans=0.6, emit=(1.0, 0.05, 0.03), estr=1.5),
    lp_g=mat('LP_Green', (0.02, 0.6, 0.05), 0.2, trans=0.6, emit=(0.1, 1.0, 0.15), estr=1.5),
    lp_b=mat('LP_Blue', (0.02, 0.1, 0.7), 0.2, trans=0.6, emit=(0.1, 0.3, 1.0), estr=1.5),
    white=mat('Label_White', (0.75, 0.75, 0.75), 0.5),
)
def setmat(ob, m):
    ob.data.materials.clear(); ob.data.materials.append(m)

setmat(front, M['shell']); setmat(back, M['shell'])
for c in caps: setmat(c, M['cap'])
setmat(glass, M['glass']); setmat(lcd, M['lcd'])
for b_ in bats: setmat(b_, M['bat'])
setmat(pcb, M['pcb'])
for o in liners:
    setmat(o, M['contact'] if 'contact' in o.name else (M['tongue'] if 'tongue' in o.name else M['socket']))
for s in screws: setmat(s, M['screw'])
for p in pipes: setmat(p, M['lp_milky'])
for p, k in zip(pipe_caps, ['lp_r', 'lp_g', 'lp_b']): setmat(p, M[k])
for o in comps:
    n = o.name
    if n.startswith(('J5', 'J8', 'J1_')): setmat(o, M['metal'])
    elif n.startswith(('J6', 'J7')): setmat(o, M['green'])
    elif n.startswith(('D3', 'D11', 'D12')): setmat(o, M['white'])
    elif n.startswith('J'): setmat(o, M['plastic'])
    else: setmat(o, M['ic'])

# ------------------------------------------------------------------ labels (engraved-look inlays)
FONT = bpy.data.fonts.load('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc')
labels = []
def label(text, loc, rot, size, name, on_back=True):
    cu = bpy.data.curves.new(name, 'FONT')
    cu.body = text; cu.font = FONT; cu.size = size
    cu.align_x = 'CENTER'; cu.align_y = 'CENTER'
    cu.extrude = 0.12
    ob = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler = rot
    setmat(ob, M['white'])
    labels.append(ob)
    return ob

# side labels: text lies on side faces. We'll add small labels next to openings on the outer side walls.
# bottom side (Y=0 face) outward normal -Y: rotate X by +90deg
for txt, kx in [('LAN', 18.07), ('RS485-1', 59.08), ('RS485-2', 89.08), ('USB', 119.58)]:
    label(txt, (MX(kx), W + 0.02, 6.0), (math.radians(90), 0, math.radians(180)), 2.6, 'Lbl_' + txt)
# top side (Y=W) outward +Y
for txt, kx in [('USB-C 5V', 46.08), ('MicroSD', 74.08)]:
    label(txt, (MX(kx), -0.02, 6.3), (math.radians(90), 0, 0), 2.4, 'Lbl_' + txt)
# right side X=L: outward +X
for txt, ky in [('PWR', 29.07), ('RST', 39.08), ('MASK', 49.08)]:
    label(txt, (L + 0.02, MY(ky), 6.2), (math.radians(90), 0, math.radians(90)), 2.2, 'Lbl_' + txt)
# back labels
label('ZepCat', (L / 2, W / 2 + 12, ZBACK - 0.02), (0, 0, 0), 7.0, 'Lbl_ZepCat')
label('便携通讯调试器', (L / 2, W / 2 + 3.5, ZBACK - 0.02), (0, 0, 0), 3.6, 'Lbl_sub')
for txt, lx, ly in [('CHG', 126.08, 29.07), ('PWR', 126.08, 34.08), ('SYS', 126.08, 39.08)]:
    label(txt, (MX(lx) - 5.0, MY(ly), ZBACK - 0.02), (0, 0, 0), 2.2, 'Lbl_LED_' + txt)

# ------------------------------------------------------------------ save & export
all_parts = dict(front=front, back=back)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'ZepCat_Enclosure.blend'))

def export_stl(objs, path):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    try:
        bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True)
    except Exception as e:
        print('stl err', e)
        bpy.ops.export_mesh.stl(filepath=path, use_selection=True)

stl_dir = os.path.join(OUT, 'stl'); os.makedirs(stl_dir, exist_ok=True)
export_stl([front], os.path.join(stl_dir, 'ZepCat_Front_Frame.stl'))
export_stl([back], os.path.join(stl_dir, 'ZepCat_Back_Cover.stl'))
export_stl(caps, os.path.join(stl_dir, 'ZepCat_Button_Caps_x3.stl'))
print('EXPORT OK')
json.dump(dict(OPEN=OPEN), open(os.path.join(OUT, 'openings.json'), 'w'), indent=1)
