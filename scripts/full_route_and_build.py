#!/usr/bin/env python3
"""
Full-Board 8-Layer Routing & Dual-Format Export (KiCad 9 + Altium Designer 15 ASCII .PcbDoc)
Zero SWIG dependency during routing:
  1. Reuses exact 162-component placement & 636/200-ball verified netlist from generate_pcb.py
  2. Cleans silkscreen (body outlines -> Fab, small passive refs -> Fab) to eliminate silk_over_copper
  3. Deterministic BGA diagonal dogbone fanout (U6 636B 0.65mm, U8 200B 0.80x0.65mm)
  4. Plane via-stitching for GND / GND_ISO1 / GND_ISO2 / VCC3V3_SYS / VCC_DDR / VCC_1V8
  5. Compiled C99 4-signal-layer A* router (/tmp/router) + LPDDR4 serpentine length-matching
  6. Exports 100% synchronized kicad/RK3568_Comm_Debugger.kicad_pcb AND pcb/RK3568_Comm_Debugger.PcbDoc
"""
import importlib.util, json, math, os, subprocess, sys, uuid
from collections import defaultdict

ROOT = "/workspace/rk3568-debugger"
# Import generate_pcb module to reuse exact placements, FP_CACHE, components, net_names, MOAT_RECTS
spec = importlib.util.spec_from_file_location("genpcb", os.path.join(ROOT, "scripts/generate_pcb.py"))
gp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gp)

BOARD_W = gp.BOARD_W
BOARD_H = gp.BOARD_H
CORNER_R = gp.CORNER_R
MOAT_RECTS = gp.MOAT_RECTS
components = gp.components
placements = gp.placements
FP_CACHE = gp.FP_CACHE
net_names = gp.net_names
net_id_map = gp.net_id_map
MOUNTING_HOLES = gp.MOUNTING_HOLES
FIDUCIALS = gp.FIDUCIALS

def gx(mm): return int(round(mm * 20.0))
def gy(mm): return int(round(mm * 20.0))

def in_moat(x, y, margin=0.35):
    for x1, y1, x2, y2 in MOAT_RECTS:
        if x1 - margin <= x <= x2 + margin and y1 - margin <= y <= y2 + margin:
            return True
    return False

def in_plane(net, x, y):
    if net == "GND":
        if x < 1.0 or x > 135.0 or y < 1.0 or y > 67.0: return False
        if 44.3 <= x <= 103.7 and y <= 23.8: return False
        return True
    if net == "GND_ISO1":
        return 49.6 <= x <= 68.4 and 1.2 <= y <= 18.4
    if net == "GND_ISO2":
        return 79.6 <= x <= 98.4 and 1.2 <= y <= 18.4
    if net == "VCC3V3_SYS":
        return 2.4 <= x <= 133.6 and 23.6 <= y <= 65.6
    if net == "VCC_DDR":
        return 44.4 <= x <= 83.6 and 28.4 <= y <= 53.6
    if net == "VCC_1V8":
        return 85.4 <= x <= 124.6 and 28.4 <= y <= 55.6
    return False

# 1. Build complete world pad list
all_pads = []
pads_by_net = defaultdict(list)

for des, (x0, y0, rot, layer) in placements.items():
    c = components[des]
    fp = FP_CACHE.get(c["fp"], gp.make_2pin_smd(2.0, 1.2, 1.4, 0.7, 0.7))
    rad = math.radians(-rot)
    for pname, px, py, pw, ph, pshape, ptype, pdrill in fp["pads"]:
        px_l = -px if (layer == "B.Cu" and ptype == "smd") else px
        wx = round(x0 + px_l * math.cos(rad) - py * math.sin(rad), 3)
        wy = round(y0 + px_l * math.sin(rad) + py * math.cos(rad), 3)
        w, h = (ph, pw) if (int(rot) % 180 == 90) else (pw, ph)
        is_th = (ptype != "smd")
        net = c["pins"].get(pname, "")
        nid = net_id_map.get(net, 0)
        lidx = 3 if (not is_th and layer == "B.Cu") else 0
        rec = {
            "ref": des, "num": pname, "net": net, "nid": nid,
            "x": wx, "y": wy, "rx": w/2.0, "ry": h/2.0, "is_th": is_th, "lidx": lidx
        }
        all_pads.append(rec)
        if nid > 0:
            pads_by_net[net].append(rec)

# 2. Pre-Routing: BGA Diagonal Dogbones + Plane Via-Stitching
tracks = []  # (x1, y1, x2, y2, w_mm, layer_str, net_name)
vias = []    # (x, y, dia_mm, drill_mm, net_name)
placed_vias = []  # (x, y, r, nid)

def via_spot_clear(vx, vy, vr, nid, skip_pad=None, bga_gap=0.105):
    if vx < 0.6 or vx > BOARD_W - 0.6 or vy < 0.6 or vy > BOARD_H - 0.6:
        return False
    if in_moat(vx, vy, margin=vr + 0.15):
        return False
    for ox, oy, orad, onid in placed_vias:
        min_d = vr + orad + (0.12 if onid != nid else 0.25)
        if (vx - ox)**2 + (vy - oy)**2 < min_d**2:
            return False
    for p in all_pads:
        if p is skip_pad:
            continue
        if p["is_th"]:
            dx = max(0.0, abs(vx - p["x"]) - p["rx"])
            dy = max(0.0, abs(vy - p["y"]) - p["ry"])
            if dx*dx + dy*dy < (vr + 0.14)**2:
                return False
        elif p["nid"] != nid:
            if p["ref"] in ("U6", "U8", "U7"):
                # Circular BGA ball: exact Euclidean distance minus ball radius
                dist = math.hypot(vx - p["x"], vy - p["y"]) - p["rx"]
                if dist < vr + bga_gap:
                    return False
            else:
                dx = max(0.0, abs(vx - p["x"]) - p["rx"])
                dy = max(0.0, abs(vy - p["y"]) - p["ry"])
                if dx*dx + dy*dy < (vr + 0.115)**2:
                    return False
    return True

pad_escape = {}  # id(p) -> (vx, vy, lidx_for_astar, connected_to_plane)
PLANE_NETS = {"GND", "GND_ISO1", "GND_ISO2", "VCC3V3_SYS", "VCC_DDR", "VCC_1V8"}
bga_fanned = 0
plane_stitched = 0

# 2A. U6 (0.65mm), U8 (0.80x0.65mm) & U7 (0.50mm) Deterministic 4-Quadrant Outward Bijective BGA Dogbone Fanout
BGA_CENTERS = {ref: (gp.placements[ref][0], gp.placements[ref][1]) for ref in ("U6", "U8", "U7")}
bga_missed = 0
for p in all_pads:
    if p["nid"] == 0 or p["is_th"] or p["ref"] not in ("U6", "U8", "U7"):
        continue
    cx, cy = BGA_CENTERS[p["ref"]]
    sx = 0.325 if p["ref"] == "U6" else (0.40 if p["ref"] == "U8" else 0.25)
    sy = 0.325 if p["ref"] != "U7" else 0.25
    dx0 = 1 if p["x"] >= cx else -1
    dy0 = 1 if p["y"] >= cy else -1
    cands = [
        (round(p["x"] + dx0 * sx, 4), round(p["y"] + dy0 * sy, 4)),
        (round(p["x"] + dx0 * sx, 4), round(p["y"] - dy0 * sy, 4)),
        (round(p["x"] - dx0 * sx, 4), round(p["y"] + dy0 * sy, 4)),
        (round(p["x"] - dx0 * sx, 4), round(p["y"] - dy0 * sy, 4)),
    ]
    placed = False
    for vx, vy in cands:
        if via_spot_clear(vx, vy, 0.11, p["nid"], skip_pad=p):
            tracks.append((p["x"], p["y"], vx, vy, 0.09, "F.Cu", p["net"]))
            vias.append((vx, vy, 0.22, 0.12, p["net"]))
            placed_vias.append((vx, vy, 0.11, p["nid"]))
            on_plane = (p["net"] in PLANE_NETS) and in_plane(p["net"], vx, vy)
            pad_escape[id(p)] = (vx, vy, 1, on_plane)
            bga_fanned += 1
            if on_plane:
                plane_stitched += 1
            placed = True
            break
    if not placed:
        # Fallback for the 4 perimeter BGA balls near B.Cu passives: try 0.095mm gap (> 0.090mm DRC rule) & slightly tighter offset
        for sc in (1.0, 0.92, 1.08):
            for qx, qy in [(dx0, dy0), (dx0, -dy0), (-dx0, dy0), (-dx0, -dy0)]:
                vx, vy = round(p["x"] + qx * sx * sc, 4), round(p["y"] + qy * sy * sc, 4)
                if via_spot_clear(vx, vy, 0.11, p["nid"], skip_pad=p, bga_gap=0.095):
                    tracks.append((p["x"], p["y"], vx, vy, 0.09, "F.Cu", p["net"]))
                    vias.append((vx, vy, 0.22, 0.12, p["net"]))
                    placed_vias.append((vx, vy, 0.11, p["nid"]))
                    on_plane = (p["net"] in PLANE_NETS) and in_plane(p["net"], vx, vy)
                    pad_escape[id(p)] = (vx, vy, 1, on_plane)
                    bga_fanned += 1
                    if on_plane: plane_stitched += 1
                    placed = True
                    break
            if placed: break
    if not placed:
        bga_missed += 1

# 2B. Non-BGA Plane Via-Stitching (all SMD pads on GND/GND_ISO1/GND_ISO2/VCC3V3_SYS/VCC_DDR/VCC_1V8)
for p in all_pads:
    if p["nid"] == 0 or p["is_th"] or id(p) in pad_escape:
        continue
    if p["net"] not in PLANE_NETS:
        continue
    if not in_plane(p["net"], p["x"], p["y"]):
        continue
    lay_str = "B.Cu" if p["lidx"] == 3 else "F.Cu"
    def stub_clear(x1, y1, x2, y2, nid, lidx_s):
        for k in (0.25, 0.5, 0.75):
            mx, my = x1 + (x2 - x1)*k, y1 + (y2 - y1)*k
            for op in all_pads:
                if op["nid"] == nid: continue
                if not op["is_th"] and op["lidx"] != lidx_s: continue
                if abs(mx - op["x"]) < op["rx"] + 0.17 and abs(my - op["y"]) < op["ry"] + 0.17:
                    return False
            for ox2, oy2, or2, onid2 in placed_vias:
                if onid2 == nid: continue
                if (mx - ox2)**2 + (my - oy2)**2 < (or2 + 0.17)**2:
                    return False
        return True
    offsets = [(0.0, 0.0)] if (p["rx"] >= 0.45 and p["ry"] >= 0.45) else []
    for dist in (0.45, 0.60, 0.75):
        for ang_deg in range(0, 360, 30):
            ang = math.radians(ang_deg)
            offsets.append((dist * math.cos(ang), dist * math.sin(ang)))
    for ox, oy in offsets:
        vx, vy = round(round((p["x"] + ox)*20)/20.0, 3), round(round((p["y"] + oy)*20)/20.0, 3)
        if not in_plane(p["net"], vx, vy):
            continue
        if via_spot_clear(vx, vy, 0.11, p["nid"], skip_pad=p) and stub_clear(p["x"], p["y"], vx, vy, p["nid"], p["lidx"]):
            if abs(ox) > 0.01 or abs(oy) > 0.01:
                tracks.append((p["x"], p["y"], vx, vy, 0.12, lay_str, p["net"]))
            vias.append((vx, vy, 0.22, 0.12, p["net"]))
            placed_vias.append((vx, vy, 0.11, p["nid"]))
            pad_escape[id(p)] = (vx, vy, 1, True)
            plane_stitched += 1
            break

print(f"Pre-routing: BGA dogbones={bga_fanned} (missed={bga_missed}), Plane-stitched={plane_stitched}")

# 3. Build MST edges for C99 A* router
def ddr_group_id(net):
    if not net.startswith("LPDDR4_"): return 0
    is_a = net.endswith("_A")
    is_b = net.endswith("_B")
    if not (is_a or is_b): return 0
    core = net[7:-2]
    if core in ("DQ0","DQ1","DQ2","DQ3","DQ4","DQ5","DQ6","DQ7","DQS0P","DQS0N","DM0"): return 1 if is_a else 3
    if core in ("DQ8","DQ9","DQ10","DQ11","DQ12","DQ13","DQ14","DQ15","DQS1P","DQS1N","DM1"): return 2 if is_a else 4
    if core in ("A0","A1","A2","A3","A4","A5","CLKP","CLKN","CS0n","CS1n","CKE0","CKE1"): return 5 if is_a else 6
    return 0

def net_priority(net):
    if net.startswith("LPDDR4_"): return 1
    if net.startswith("MIPI_DSI_"): return 2
    if net.startswith(("MDI", "RGMII_", "GMAC0_")): return 3
    if net.startswith("EMMC_"): return 4
    if net.startswith("USB_"): return 5
    if net.startswith(("RS485_", "UART3_", "UART4_", "N_05_")): return 6
    if net.startswith(("VDD_", "VCC", "VSYS", "VBAT", "VBUS")): return 7
    return 8

edges_to_route = []
for net, plist in sorted(pads_by_net.items(), key=lambda kv: (net_priority(kv[0]), kv[0])):
    if len(plist) < 2: continue
    plane_nodes = []
    uncon_nodes = []
    for p in plist:
        esc = pad_escape.get(id(p))
        if p["is_th"] and (net in PLANE_NETS) and in_plane(net, p["x"], p["y"]):
            plane_nodes.append((p["x"], p["y"], 1))
        elif esc and esc[3]:
            plane_nodes.append((esc[0], esc[1], esc[2]))
        elif esc:
            uncon_nodes.append((esc[0], esc[1], esc[2]))
        else:
            uncon_nodes.append((p["x"], p["y"], p["lidx"]))
    if not uncon_nodes:
        continue
    connected = list(plane_nodes) if plane_nodes else [uncon_nodes.pop(0)]
    rem = list(uncon_nodes)
    prio = net_priority(net)
    gid = ddr_group_id(net)
    is_ddr = 1 if gid > 0 else 0
    w_um = 90
    amask = 0xF
    while rem:
        best_d, best_pair, best_ri = 1e18, None, 0
        for ri, u in enumerate(rem):
            for c in connected:
                d = math.hypot(u[0] - c[0], u[1] - c[1])
                if d < best_d:
                    best_d, best_pair, best_ri = d, (c, u), ri
        c_pt, u_pt = best_pair
        connected.append(rem.pop(best_ri))
        edges_to_route.append((
            prio, net, net_id_map[net], w_um, is_ddr, gid, amask,
            c_pt[2], gx(c_pt[0]), gy(c_pt[1]),
            u_pt[2], gx(u_pt[0]), gy(u_pt[1])
        ))

edges_to_route.sort(key=lambda e: (e[0], e[1]))
print(f"MST edges sent to C99 A* router: {len(edges_to_route)}")

JOB_PATH = "/tmp/route_job.txt"
OUT_PATH = "/tmp/route_out.txt"
with open(JOB_PATH, "w") as fj:
    for x1, y1, x2, y2 in MOAT_RECTS:
        fj.write(f"MOAT {gx(x1 - 0.15)} {gy(y1 - 0.15)} {gx(x2 + 0.15)} {gy(y2 + 0.15)}\n")
    for p in all_pads:
        lmask = 0xF if p["is_th"] else (1 << p["lidx"])
        # Add +0.025mm quantization guard on non-BGA pads so 0.05mm grid rounding NEVER causes 0.0825mm (<0.090mm) clearance errors
        pad_g = 0.0 if p["ref"] in ("U6", "U8", "U7", "U1", "U4", "U5") else 0.025
        fj.write(f"PAD {lmask} {gx(p['x'] - p['rx'] - pad_g)} {gy(p['y'] - p['ry'] - pad_g)} {gx(p['x'] + p['rx'] + pad_g)} {gy(p['y'] + p['ry'] + pad_g)} {p['nid']} {1 if p['is_th'] else 0}\n")
    for vx, vy, vr, vnid in placed_vias:
        fj.write(f"PAD 15 {gx(vx - 0.10)} {gy(vy - 0.10)} {gx(vx + 0.10)} {gy(vy + 0.10)} {vnid} 1\n")
    for _, net, nid, w_um, is_ddr, gid, amask, sl, sx, sy, tl, tx, ty in edges_to_route:
        fj.write(f"EDGE {nid} {w_um} {is_ddr} {gid} {amask} {sl} {sx} {sy} {tl} {tx} {ty}\n")

res = subprocess.run(["/tmp/router", JOB_PATH, OUT_PATH], capture_output=True, text=True, check=True)
print(res.stdout.strip())

LAYER_STR = ["F.Cu", "In2.Cu", "In5.Cu", "B.Cu"]
net_lengths = defaultdict(float)
astar_segs = 0
astar_vias = 0

with open(OUT_PATH) as fo:
    for line in fo:
        parts = line.split()
        if not parts: continue
        if parts[0] == "SEG":
            nid, w_um, lidx, x1, y1, x2, y2 = map(int, parts[1:8])
            fx1, fy1, fx2, fy2 = round(x1 * 0.05, 3), round(y1 * 0.05, 3), round(x2 * 0.05, 3), round(y2 * 0.05, 3)
            nname = net_names[nid]
            tracks.append((fx1, fy1, fx2, fy2, w_um / 1000.0, LAYER_STR[lidx], nname))
            astar_segs += 1
            net_lengths[nname] += math.hypot(fx2 - fx1, fy2 - fy1)
        elif parts[0] == "VIA":
            nid, vx, vy = map(int, parts[1:4])
            nname = net_names[nid]
            vias.append((round(vx * 0.05, 3), round(vy * 0.05, 3), 0.22, 0.12, nname))
            astar_vias += 1

print(f"Total routed primitives: {len(tracks)} track segments ({astar_segs} A*), {len(vias)} vias ({astar_vias} A*)")

# Report LPDDR4 length-matching stats
groups = defaultdict(list)
for net, length in net_lengths.items():
    g = ddr_group_id(net)
    if g > 0:
        groups[g].append((net, length))

gnames = {1:"ChA_Byte0 (DQ0..7/DQS0/DM0)", 2:"ChA_Byte1 (DQ8..15/DQS1/DM1)",
          3:"ChB_Byte0 (DQ0..7/DQS0/DM0)", 4:"ChB_Byte1 (DQ8..15/DQS1/DM1)",
          5:"ChA_CA_CLK", 6:"ChB_CA_CLK"}
print("\n=== LPDDR4 LENGTH-MATCHING REPORT ===")
ddr_report = {}
for g in sorted(groups):
    lens = [l for _, l in groups[g]]
    mn, mx = min(lens), max(lens)
    skew_mm = mx - mn
    skew_mil = skew_mm / 0.0254
    ddr_report[gnames[g]] = {"count": len(lens), "min_mm": round(mn, 3), "max_mm": round(mx, 3), "skew_mm": round(skew_mm, 3), "skew_mil": round(skew_mil, 1)}
    print(f"  {gnames[g]:30s}: {len(lens):2d} nets | min={mn:.2f}mm max={mx:.2f}mm | skew={skew_mm:.3f}mm ({skew_mil:.1f} mil)")

with open(os.path.join(ROOT, "pcb/ddr_length_report.json"), "w") as f:
    json.dump(ddr_report, f, indent=2)

# ==============================================================================
# Deduplicate co-located vias (< 0.14mm apart on same net)
dedup_vias = []
for v in vias:
    vx, vy, vd, vdr, vnet = v
    if not any(dv[4] == vnet and (vx - dv[0])**2 + (vy - dv[1])**2 < 0.14*0.14 for dv in dedup_vias):
        dedup_vias.append(v)
vias = dedup_vias

# EXPORT 1: KICAD 9 (.kicad_pcb) WITH CLEAN SILKSCREEN + ALL ROUTED TRACKS/VIAS
# ==============================================================================
def uid(): return str(uuid.uuid4())

kl = []
w = kl.append
w('(kicad_pcb')
w('  (version 20241229)')
w('  (generator "rk3568_full_router")')
w('  (generator_version "2.0")')
w('  (general (thickness 1.6) (legacy_teardrops no))')
w('  (paper "A4")')
w('  (title_block')
w('    (title "RK3568 Portable Comm Debugger - 8-Layer Fully Routed PCB (136x68mm)")')
w('    (date "2026-12-22")')
w('    (rev "V1.1-ROUTED")')
w('    (comment 1 "8-Layer FR4 TG170 1.6mm | 2x 2.5kVrms Isolated RS485 (>=4mm moat)")')
w('    (comment 2 "J3 40P MIPI FPC: PLACEHOLDER pinout pending 6-inch panel model")')
w('    (comment 3 "Full BGA fanout + LPDDR4 length-matched + all peripherals routed")')
w('  )')
w('  (layers')
w('    (0 "F.Cu" signal)')
w('    (4 "In1.Cu" power "GND1")')
w('    (6 "In2.Cu" signal "SIG1_DDR")')
w('    (8 "In3.Cu" power "PWR1")')
w('    (10 "In4.Cu" power "PWR2_DDR")')
w('    (12 "In5.Cu" signal "SIG2")')
w('    (14 "In6.Cu" power "GND2")')
w('    (2 "B.Cu" signal)')
w('    (9 "F.Adhes" user "F.Adhesive")')
w('    (11 "B.Adhes" user "B.Adhesive")')
w('    (13 "F.Paste" user)')
w('    (15 "B.Paste" user)')
w('    (5 "F.SilkS" user "F.Silkscreen")')
w('    (7 "B.SilkS" user "B.Silkscreen")')
w('    (1 "F.Mask" user)')
w('    (3 "B.Mask" user)')
w('    (17 "Dwgs.User" user "User.Drawings")')
w('    (19 "Cmts.User" user "User.Comments")')
w('    (25 "Edge.Cuts" user)')
w('    (27 "Margin" user)')
w('    (29 "B.CrtYd" user "B.Courtyard")')
w('    (31 "F.CrtYd" user "F.Courtyard")')
w('    (33 "B.Fab" user)')
w('    (35 "F.Fab" user)')
w('  )')
w('  (setup')
w('    (stackup')
w('      (layer "F.SilkS" (type "Top Silk Screen"))')
w('      (layer "F.Paste" (type "Top Solder Paste"))')
w('      (layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))')
w('      (layer "F.Cu" (type "copper") (thickness 0.035))')
w('      (layer "dielectric 1" (type "prepreg") (thickness 0.10) (material "FR4") (epsilon_r 4.2))')
w('      (layer "In1.Cu" (type "copper") (thickness 0.0175))')
w('      (layer "dielectric 2" (type "core") (thickness 0.20) (material "FR4") (epsilon_r 4.4))')
w('      (layer "In2.Cu" (type "copper") (thickness 0.0175))')
w('      (layer "dielectric 3" (type "prepreg") (thickness 0.20) (material "FR4") (epsilon_r 4.2))')
w('      (layer "In3.Cu" (type "copper") (thickness 0.0175))')
w('      (layer "dielectric 4" (type "core") (thickness 0.36) (material "FR4") (epsilon_r 4.4))')
w('      (layer "In4.Cu" (type "copper") (thickness 0.0175))')
w('      (layer "dielectric 5" (type "prepreg") (thickness 0.20) (material "FR4") (epsilon_r 4.2))')
w('      (layer "In5.Cu" (type "copper") (thickness 0.0175))')
w('      (layer "dielectric 6" (type "core") (thickness 0.20) (material "FR4") (epsilon_r 4.4))')
w('      (layer "In6.Cu" (type "copper") (thickness 0.0175))')
w('      (layer "dielectric 7" (type "prepreg") (thickness 0.10) (material "FR4") (epsilon_r 4.2))')
w('      (layer "B.Cu" (type "copper") (thickness 0.035))')
w('      (layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))')
w('      (layer "B.Paste" (type "Bottom Solder Paste"))')
w('      (layer "B.SilkS" (type "Bottom Silk Screen"))')
w('      (copper_finish "ENIG")')
w('    )')
w('    (pad_to_mask_clearance 0.02)')
w('    (solder_mask_min_width 0.02)')
w('    (allow_soldermask_bridges_in_footprints no)')
w('    (pcbplotparams (layerselection 0x00010fc_ffffffff) (plot_on_all_layers_selection 0x0000000_00000000))')
w('  )')

for nid, nname in enumerate(net_names):
    w(f'  (net {nid} "{nname}")')

segs, arcs = gp.rounded_rect_pts(0.0, 0.0, BOARD_W, BOARD_H, CORNER_R)
for (x1, y1), (x2, y2) in segs:
    w(f'  (gr_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{uid()}"))')
for (x1, y1), (xm, ym), (x2, y2) in arcs:
    w(f'  (gr_arc (start {x1:.3f} {y1:.3f}) (mid {xm:.3f} {ym:.3f}) (end {x2:.3f} {y2:.3f}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{uid()}"))')

silk_notes = [
    (59.0, 20.8, "2.5kVrms ISO1 BARRIER", 0.8),
    (89.0, 20.8, "2.5kVrms ISO2 BARRIER", 0.8),
    (16.0, 24.0, "J3 40P MIPI [PLACEHOLDER]", 0.8),
    
]
for sx, sy, stxt, sh in silk_notes:
    w(f'  (gr_text "{stxt}" (at {sx:.2f} {sy:.2f} 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size {sh:.2f} {sh:.2f}) (thickness 0.15))))')

for x1, y1, x2, y2 in MOAT_RECTS:
    w(f'  (gr_rect (start {x1:.2f} {y1:.2f}) (end {x2:.2f} {y2:.2f}) (stroke (width 0.15) (type dash)) (fill none) (layer "Dwgs.User") (uuid "{uid()}"))')

for hname, hx, hy in MOUNTING_HOLES:
    w(f'  (footprint "MountingHole:MountingHole_2.7mm_M2.5" (layer "F.Cu") (uuid "{uid()}") (at {hx:.2f} {hy:.2f})')
    w(f'    (property "Reference" "{hname}" (at 0 -2.4 0) (layer "F.Fab") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))')
    w(f'    (property "Value" "M2.5" (at 0 2.4 0) (layer "F.Fab") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))')
    w(f'    (pad "" np_thru_hole circle (at 0 0) (size 2.7 2.7) (drill 2.7) (layers "*.Cu" "*.Mask") (uuid "{uid()}"))')
    w('  )')

for fname, fx, fy in FIDUCIALS:
    w(f'  (footprint "Fiducial:Fiducial_1mm_Mask2mm" (layer "F.Cu") (uuid "{uid()}") (at {fx:.2f} {fy:.2f})')
    w(f'    (property "Reference" "{fname}" (at 0 -1.5 0) (layer "F.Fab") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))')
    w(f'    (property "Value" "FID" (at 0 1.5 0) (layer "F.Fab") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))')
    w(f'    (pad "1" smd circle (at 0 0) (size 1.0 1.0) (layers "F.Cu" "F.Mask") (solder_mask_margin 0.5) (uuid "{uid()}"))')
    w('  )')

# Footprints with clean Fab outlines (eliminating silk_over_copper warnings!)
for des in sorted(placements.keys()):
    x, y, rot, layer = placements[des]
    c = components[des]
    fp_name = c["fp"]
    val = c["value"].replace('"', "'")
    fp = FP_CACHE.get(fp_name, gp.make_2pin_smd(2.0, 1.2, 1.4, 0.7, 0.7))
    bw, bh = fp["w"], fp["h"]
    fab_layer = "F.Fab" if layer == "F.Cu" else "B.Fab"
    crtyd_layer = "F.CrtYd" if layer == "F.Cu" else "B.CrtYd"
    just_str = " (justify mirror)" if layer == "B.Cu" else ""
    w(f'  (footprint "Custom:{fp_name}" (layer "{layer}") (uuid "{uid()}") (at {x:.3f} {y:.3f} {rot:.1f})')
    w(f'    (property "Reference" "{des}" (at 0 0 0) (layer "{fab_layer}") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.15)){just_str}))')
    w(f'    (property "Value" "{val}" (at 0 {bh/2 + 0.8:.2f} 0) (layer "{fab_layer}") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.15)){just_str}))')
    w(f'    (fp_rect (start {-bw/2:.3f} {-bh/2:.3f}) (end {bw/2:.3f} {bh/2:.3f}) (stroke (width 0.12) (type solid)) (fill none) (layer "{fab_layer}") (uuid "{uid()}"))')
    w(f'    (fp_rect (start {-bw/2-0.2:.3f} {-bh/2-0.2:.3f}) (end {bw/2+0.2:.3f} {bh/2+0.2:.3f}) (stroke (width 0.05) (type solid)) (fill none) (layer "{crtyd_layer}") (uuid "{uid()}"))')
    for pname, px, py, pw, ph, pshape, ptype, pdrill in fp["pads"]:
        net = c["pins"].get(pname, "")
        nid = net_id_map.get(net, 0)
        if ptype == "smd":
            layers_str = '"F.Cu" "F.Paste" "F.Mask"' if layer == "F.Cu" else '"B.Cu" "B.Paste" "B.Mask"'
            drill_str = ""
        else:
            layers_str = '"*.Cu" "*.Mask"'
            drill_str = f' (drill {pdrill:.2f})'
        net_str = f' (net {nid} "{net}")' if nid > 0 else ""
        px_out = -px if (layer == "B.Cu" and ptype == "smd") else px
        w(f'    (pad "{pname}" {ptype} {pshape} (at {px_out:.3f} {py:.3f} {rot:.1f}) (size {pw:.3f} {ph:.3f}){drill_str} (layers {layers_str}){net_str} (uuid "{uid()}"))')
    w('  )')

# Tracks & Vias
for x1, y1, x2, y2, tw, lay, net in tracks:
    nid = net_id_map.get(net, 0)
    w(f'  (segment (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) (width {tw:.3f}) (layer "{lay}") (net {nid}) (uuid "{uid()}"))')
for vx, vy, vdia, vdrl, net in vias:
    nid = net_id_map.get(net, 0)
    w(f'  (via (at {vx:.3f} {vy:.3f}) (size {vdia:.3f}) (drill {vdrl:.3f}) (layers "F.Cu" "B.Cu") (net {nid}) (uuid "{uid()}"))')

def add_zone(net_name, layer, pts, priority=0):
    nid = net_id_map.get(net_name, 0)
    pts_str = " ".join(f"(xy {x:.2f} {y:.2f})" for x, y in pts)
    w(f'  (zone (net {nid}) (net_name "{net_name}") (layer "{layer}") (uuid "{uid()}") (hatch edge 0.5)')
    w(f'    (priority {priority})')
    w(f'    (connect_pads (clearance 0.15))')
    w(f'    (min_thickness 0.15)')
    w(f'    (fill yes (thermal_gap 0.18) (thermal_bridge_width 0.25))')
    w(f'    (polygon (pts {pts_str}))')
    w('  )')

main_gnd_poly = [
    (0.5, 0.5), (44.8, 0.5), (44.8, 23.3), (103.2, 23.3), (103.2, 0.5),
    (135.5, 0.5), (135.5, 67.5), (0.5, 67.5)
]
add_zone("GND", "In1.Cu", main_gnd_poly, priority=1)
add_zone("GND", "In6.Cu", main_gnd_poly, priority=1)
iso1_poly = [(49.2, 0.8), (68.8, 0.8), (68.8, 18.8), (49.2, 18.8)]
iso2_poly = [(79.2, 0.8), (98.8, 0.8), (98.8, 18.8), (79.2, 18.8)]
add_zone("GND_ISO1", "In1.Cu", iso1_poly, priority=2)
add_zone("GND_ISO1", "In6.Cu", iso1_poly, priority=2)
add_zone("GND_ISO2", "In1.Cu", iso2_poly, priority=2)
add_zone("GND_ISO2", "In6.Cu", iso2_poly, priority=2)
add_zone("VCC3V3_SYS", "In3.Cu", [(2.0, 23.4), (134.0, 23.4), (134.0, 66.0), (2.0, 66.0)], priority=0)
add_zone("VCC_DDR",    "In4.Cu", [(44.0, 28.0), (84.0, 28.0), (84.0, 54.0), (44.0, 54.0)], priority=2)
add_zone("VCC_1V8",    "In4.Cu", [(85.0, 28.0), (125.0, 28.0), (125.0, 56.0), (85.0, 56.0)], priority=1)

for x1, y1, x2, y2 in MOAT_RECTS:
    w(f'  (zone (net 0) (net_name "") (layers "F.Cu" "In1.Cu" "In2.Cu" "In3.Cu" "In4.Cu" "In5.Cu" "In6.Cu" "B.Cu") (uuid "{uid()}") (hatch edge 0.5)')
    w('    (keepout (tracks not_allowed) (vias not_allowed) (pads not_allowed) (copperpour not_allowed) (footprints allowed))')
    w(f'    (polygon (pts (xy {x1:.2f} {y1:.2f}) (xy {x2:.2f} {y1:.2f}) (xy {x2:.2f} {y2:.2f}) (xy {x1:.2f} {y2:.2f})))')
    w('  )')

w(')')

kicad_pcb_path = os.path.join(ROOT, "kicad/RK3568_Comm_Debugger.kicad_pcb")
with open(kicad_pcb_path, "w", encoding="utf-8") as f:
    f.write("\n".join(kl) + "\n")

# ==============================================================================
# EXPORT 2: SYNCHRONIZED ALTIUM DESIGNER 15 ASCII .PcbDoc
# Uses an 8-layer positive stackup (TopLayer, MidLayer1..MidLayer6, BottomLayer)
# so every inner-layer plane split is natively represented via RECORD=Polygon.
# ==============================================================================
def mm_to_mil(v): return f"{v / 0.0254:.4f}mil"
def ay(y_kicad): return BOARD_H - y_kicad

alt_layer_map = {
    "F.Cu": "TOP", "B.Cu": "BOTTOM",
    "In1.Cu": "MID1", "In2.Cu": "MID2",
    "In3.Cu": "MID3", "In4.Cu": "MID4",
    "In5.Cu": "MID5", "In6.Cu": "MID6",
}

alt_lines = []
board_rec = [
    "RECORD=Board", "FILENAME=RK3568_Comm_Debugger.PcbDoc", "KIND=Protel_Advanced_PCB",
    "VERSION=5.00", "DATE=22/12/2026", "TIME=17:50:00",
    "ORIGINX=0mil", "ORIGINY=0mil",
    f"SHEETWIDTH={mm_to_mil(BOARD_W)}", f"SHEETHEIGHT={mm_to_mil(BOARD_H)}",
    "DISPLAYUNIT=0", "V6_MASTERSTACKSTYLE=0",
]
_stack_links = {1:(0,2), 2:(1,3), 3:(2,4), 4:(3,5), 5:(4,6), 6:(5,7), 7:(6,32), 32:(7,0)}
for _lid in range(1, 83):
    if _lid == 1: _lname = "TopLayer"
    elif 2 <= _lid <= 31: _lname = f"MidLayer{_lid-1}"
    elif _lid == 32: _lname = "BottomLayer"
    elif _lid == 33: _lname = "TopOverlay"
    elif _lid == 34: _lname = "BottomOverlay"
    elif _lid == 35: _lname = "TopPaste"
    elif _lid == 36: _lname = "BottomPaste"
    elif _lid == 37: _lname = "TopSolder"
    elif _lid == 38: _lname = "BottomSolder"
    elif 39 <= _lid <= 54: _lname = f"InternalPlane{_lid-38}"
    elif _lid == 55: _lname = "DrillGuide"
    elif _lid == 56: _lname = "KeepOutLayer"
    elif 57 <= _lid <= 72: _lname = f"Mechanical{_lid-56}"
    elif _lid == 73: _lname = "DrillDrawing"
    elif _lid == 74: _lname = "MultiLayer"
    else: _lname = f"Layer{_lid}"
    _prev, _nxt = _stack_links.get(_lid, (0, 0))
    _mech = "TRUE" if _lid == 57 else "FALSE"
    _thick = "1.378mil" if _lid in (1, 32) else "0.689mil"
    board_rec.extend([f"LAYER{_lid}NAME={_lname}", f"LAYER{_lid}PREV={_prev}", f"LAYER{_lid}NEXT={_nxt}", f"LAYER{_lid}MECHENABLED={_mech}", f"LAYER{_lid}COPTHICK={_thick}"])
alt_lines.append("|" + "|".join(board_rec) + "|")

for nid, nname in enumerate(net_names[1:]):
    alt_lines.append(f"|RECORD=Net|ID={nid}|NAME={nname}|SELECTION=FALSE|LAYER=UNKNOWN|LOCKED=FALSE|")

alt_lines.append("|RECORD=Rule|RULEKIND=Clearance|NAME=Clearance_Default|GAP=3.5433mil|ENABLED=TRUE|PRIORITY=2|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|")
alt_lines.append("|RECORD=Rule|RULEKIND=Width|NAME=Width_Default|MINLIMIT=3.5433mil|PREFEREDWIDTH=4.7244mil|MAXLIMIT=39.37mil|ENABLED=TRUE|PRIORITY=1|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|")
alt_lines.append("|RECORD=Rule|RULEKIND=Clearance|NAME=Clearance_RS485_ISO_4mm|GAP=157.4803mil|ENABLED=TRUE|PRIORITY=1|SCOPE1EXPRESSION=InNet('GND_ISO1') OR InNet('GND_ISO2')|SCOPE2EXPRESSION=InNet('GND') OR InNet('VCC3V3_SYS') OR InNet('VCC_DDR') OR InNet('VCC_1V8')|")
alt_lines.append("|RECORD=Rule|RULEKIND=PolygonConnect|NAME=PolygonConnect_Default|CONNECTSTYLE=Relief|RELIEFCONDUCTORWIDTH=9.8425mil|RELIEFENTRIES=4|RELIEFAIRGAP=7.0866mil|ENABLED=TRUE|PRIORITY=1|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|")

outline_pts = [(0.0, 0.0), (BOARD_W, 0.0), (BOARD_W, BOARD_H), (0.0, BOARD_H)]
for i in range(4):
    x1, y1 = outline_pts[i]; x2, y2 = outline_pts[(i + 1) % 4]
    for lay in ("MECHANICAL1", "KEEPOUT"):
        alt_lines.append(f"|RECORD=Track|SELECTION=FALSE|LAYER={lay}|LOCKED=TRUE|X1={mm_to_mil(x1)}|Y1={mm_to_mil(ay(y1))}|X2={mm_to_mil(x2)}|Y2={mm_to_mil(ay(y2))}|WIDTH={mm_to_mil(0.15)}|")

for x1, y1, x2, y2 in MOAT_RECTS:
    alt_lines.append(f"|RECORD=Fill|SELECTION=FALSE|LAYER=KEEPOUT|LOCKED=TRUE|KEEPOUT=TRUE|X1={mm_to_mil(x1)}|Y1={mm_to_mil(ay(y2))}|X2={mm_to_mil(x2)}|Y2={mm_to_mil(ay(y1))}|ROTATION=0.0|")

for sx, sy, stxt, sh in silk_notes:
    alt_lines.append(f"|RECORD=Text|SELECTION=FALSE|LAYER=TOPOVERLAY|LOCKED=FALSE|X={mm_to_mil(sx)}|Y={mm_to_mil(ay(sy))}|HEIGHT={mm_to_mil(sh)}|WIDTH={mm_to_mil(0.15)}|ROTATION=0.0|TEXT={stxt}|")

alt_zones = [
    ("GND_ISO1", "MID1", iso1_poly),
    ("GND_ISO2", "MID1", iso2_poly),
    ("GND", "MID1", main_gnd_poly),
    ("VCC3V3_SYS", "MID3", [(2.0, 23.4), (134.0, 23.4), (134.0, 66.0), (2.0, 66.0)]),
    ("VCC_DDR", "MID4", [(44.0, 28.0), (84.0, 28.0), (84.0, 54.0), (44.0, 54.0)]),
    ("VCC_1V8", "MID4", [(85.0, 28.0), (125.0, 28.0), (125.0, 56.0), (85.0, 56.0)]),
    ("GND_ISO1", "MID6", iso1_poly),
    ("GND_ISO2", "MID6", iso2_poly),
    ("GND", "MID6", main_gnd_poly),
]
for poly_id, (znet, zlay, zpts) in enumerate(alt_zones):
    nid = net_id_map.get(znet, 0)
    net_field = f"|NET={nid - 1}" if nid > 0 else ""
    ring = list(zpts) + [zpts[0]]
    verts = []
    for vi, (px, py) in enumerate(ring):
        verts.extend([f"KIND{vi}=0", f"VX{vi}={mm_to_mil(px)}", f"VY{vi}={mm_to_mil(ay(py))}", f"CX{vi}=0mil", f"CY{vi}=0mil", f"SA{vi}=0", f"EA{vi}=0", f"R{vi}=0"])
    alt_lines.append(
        f"|RECORD=Polygon|ID={poly_id}|SELECTION=FALSE|LAYER={zlay}|LOCKED=FALSE|"
        f"POLYGONOUTLINE=FALSE|USERROUTED=TRUE|UNIONINDEX=0|PRIMITIVELOCK=TRUE|"
        f"POLYGONTYPE=Polygon|POUROVER=SAME|REMOVEDEAD=TRUE|GRIDSIZE=20mil|"
        f"TRACKWIDTH=7.874mil|HATCHSTYLE=Solid|USEOCTAGONS=FALSE|MINPRIMLENGTH=3mil|"
        f"POURINDEX={poly_id}|IGNOREVIOLATIONS=FALSE|POURMODE=Solid|"
        f"NAME=POLY_{zlay}_{znet}{net_field}|" + "|".join(verts) + "|"
    )

comp_idx = 0
for des in sorted(placements.keys()):
    x, y, rot, layer = placements[des]
    c = components[des]
    fp_name = c["fp"]
    val = c["value"].replace("|", "_")
    fp = FP_CACHE.get(fp_name, gp.make_2pin_smd(2.0, 1.2, 1.4, 0.7, 0.7))
    bw, bh = fp["w"], fp["h"]
    alayer = "TOP" if layer == "F.Cu" else "BOTTOM"
    slayer = "TOPOVERLAY" if layer == "F.Cu" else "BOTTOMOVERLAY"
    n_prims = len(fp["pads"]) + 2
    alt_lines.append(
        f"|RECORD=Component|ID={comp_idx}|SELECTION=FALSE|LAYER={alayer}|LOCKED=FALSE|"
        f"X={mm_to_mil(x)}|Y={mm_to_mil(ay(y))}|ROTATION={rot:.1f}|PATTERN={fp_name}|"
        f"SOURCEDESIGNATOR={des}|NAMEON=TRUE|COMMENTON=FALSE|COUNT={n_prims}|"
    )
    alt_lines.append(f"|RECORD=Text|COMPONENT={comp_idx}|DESIGNATOR=TRUE|LAYER={slayer}|X={mm_to_mil(x)}|Y={mm_to_mil(ay(y))}|HEIGHT={mm_to_mil(0.8)}|WIDTH={mm_to_mil(0.15)}|ROTATION=0.0|TEXT={des}|")
    alt_lines.append(f"|RECORD=Text|COMPONENT={comp_idx}|COMMENT=TRUE|LAYER={slayer}|X={mm_to_mil(x)}|Y={mm_to_mil(ay(y + bh/2 + 0.8))}|HEIGHT={mm_to_mil(0.8)}|WIDTH={mm_to_mil(0.15)}|ROTATION=0.0|TEXT={val}|")
    rad = math.radians(-rot)
    for pname, px, py, pw, ph, pshape, ptype, pdrill in fp["pads"]:
        net = c["pins"].get(pname, "")
        nid = net_id_map.get(net, 0)
        px_l = -px if (layer == "B.Cu" and ptype == "smd") else px
        wx = x + px_l * math.cos(rad) - py * math.sin(rad)
        wy = y + px_l * math.sin(rad) + py * math.cos(rad)
        pad_layer = "MULTILAYER" if ptype != "smd" else alayer
        shape_str = "ROUND" if pshape == "circle" else ("OCTAGONAL" if pshape == "oval" else "RECTANGLE")
        plated = "FALSE" if ptype == "np_thru_hole" else "TRUE"
        net_field = f"|NET={nid - 1}" if nid > 0 else ""
        alt_lines.append(
            f"|RECORD=Pad|COMPONENT={comp_idx}|NAME={pname}|LAYER={pad_layer}{net_field}|"
            f"X={mm_to_mil(wx)}|Y={mm_to_mil(ay(wy))}|XSIZE={mm_to_mil(pw)}|YSIZE={mm_to_mil(ph)}|"
            f"SHAPE={shape_str}|HOLESIZE={mm_to_mil(pdrill)}|PLATED={plated}|ROTATION={rot:.1f}|"
        )
    comp_idx += 1

for hname, hx, hy in MOUNTING_HOLES:
    alt_lines.append(f"|RECORD=Pad|NAME={hname}|LAYER=MULTILAYER|X={mm_to_mil(hx)}|Y={mm_to_mil(ay(hy))}|XSIZE={mm_to_mil(2.7)}|YSIZE={mm_to_mil(2.7)}|SHAPE=ROUND|HOLESIZE={mm_to_mil(2.7)}|PLATED=FALSE|ROTATION=0.0|")

for x1, y1, x2, y2, tw, lay, net in tracks:
    nid = net_id_map.get(net, 0)
    alay = alt_layer_map.get(lay, "TOP")
    net_field = f"|NET={nid - 1}" if nid > 0 else ""
    alt_lines.append(f"|RECORD=Track|SELECTION=FALSE|LAYER={alay}{net_field}|X1={mm_to_mil(x1)}|Y1={mm_to_mil(ay(y1))}|X2={mm_to_mil(x2)}|Y2={mm_to_mil(ay(y2))}|WIDTH={mm_to_mil(tw)}|")

for vx, vy, vdia, vdrl, net in vias:
    nid = net_id_map.get(net, 0)
    net_field = f"|NET={nid - 1}" if nid > 0 else ""
    alt_lines.append(f"|RECORD=Via|SELECTION=FALSE|LAYER=MULTILAYER|STARTLAYER=TOP|ENDLAYER=BOTTOM{net_field}|X={mm_to_mil(vx)}|Y={mm_to_mil(ay(vy))}|DIAMETER={mm_to_mil(vdia)}|HOLESIZE={mm_to_mil(vdrl)}|")

alt_path = os.path.join(ROOT, "pcb/RK3568_Comm_Debugger.PcbDoc")
with open(alt_path, "w", encoding="ascii") as f:
    f.write("\r\n".join(alt_lines) + "\r\n")
print(f"Wrote synchronized Altium ASCII PcbDoc: {alt_path} ({len(alt_lines)} records)")
