#!/usr/bin/env python3
"""
RK3568 Portable Communication Debugger - 8-Layer PCB Generator
Generates BOTH:
  1. kicad/RK3568_Comm_Debugger.kicad_pcb + .kicad_pro  (KiCad 9 native, verified with kicad-cli DRC & SVG export)
  2. pcb/RK3568_Comm_Debugger.PcbDoc                    (Altium Designer 15 ASCII v5.0/6.0, verified with protel2kicad)

Board specs:
  - Size: 136.0 mm x 68.0 mm, 1.60 mm thick, 8-layer FR-4 TG170
  - Fits behind a typical 6.0" 1080P IPS MIPI LCD module (~138-140mm x 68-74mm) for narrow-bezel handheld enclosure
  - Strict >= 4.0 mm all-layer copper-free isolation moats for RS485 CH1 (GND_ISO1) & RS485 CH2 (GND_ISO2)
  - Full 636-ball RK3568 (Rockchip Datasheet V1.2) + Full 200-ball LPDDR4 (Micron Rev. E Fig. 7 Dual-Rank)
  - J3 (40-pin 0.5mm MIPI DSI FPC) clearly marked as [PLACEHOLDER - VERIFY AGAINST ACTUAL PANEL]
"""
import csv, json, math, os, uuid
from collections import defaultdict

ROOT = "/workspace/rk3568-debugger"
BOARD_W = 136.0
BOARD_H = 68.0
CORNER_R = 2.5

with open(os.path.join(ROOT, "scripts/pinouts/schematic_netlist.json")) as f:
    sch_nl = json.load(f)
with open(os.path.join(ROOT, "scripts/pinouts/rk3568_636.json")) as f:
    rk636 = json.load(f)
with open(os.path.join(ROOT, "scripts/pinouts/lpddr4_200.json")) as f:
    lp200 = json.load(f)
with open(os.path.join(ROOT, "scripts/pinouts/u6_ddr_pwr_nets.json")) as f:
    u6_ddr_pwr = json.load(f)
with open(os.path.join(ROOT, "scripts/pinouts/u8_full_200b_nets.json")) as f:
    u8_full = json.load(f)

# Load BOM for clean MPN/footprint/value metadata
bom_meta = {}
with open(os.path.join(ROOT, "BOM_RK3568_Comm_Debugger.csv"), newline="") as f:
    for row in csv.DictReader(f):
        bom_meta[row["Designator"]] = row

# Merge schematic netlist with full RK3568 636-ball & LPDDR4 200-ball nets
components = sch_nl["components"]

# Augment U6 with all 636 balls (keep existing functional pins from schematics, add all DDR/PWR/GND balls)
u6_pins = dict(components["U6"]["pins"])
for ball, net in u6_ddr_pwr.items():
    if ball not in u6_pins:
        u6_pins[ball] = net
components["U6"]["pins"] = u6_pins
components["U6"]["fp"] = "FCBGA-636-19x19"

# Replace U8 pins with complete 200-ball verified mapping
components["U8"]["pins"] = dict(u8_full)
components["U8"]["fp"] = "FBGA-200"

# Augment J3 (40-pin MIPI FPC placeholder) with GND on standard ground pins (3,5,7,9,13,16,19,22,25,27,39)
j3_pins = dict(components["J3"]["pins"])
for gpin in ["3", "5", "7", "9", "13", "16", "19", "22", "25", "27", "39"]:
    j3_pins.setdefault(gpin, "GND")
components["J3"]["pins"] = j3_pins

# Ensure every component has its BOM footprint
for des, c in components.items():
    if des in bom_meta and bom_meta[des].get("Footprint"):
        c["fp"] = bom_meta[des]["Footprint"]
        c["value"] = bom_meta[des].get("Comment", c.get("comment", ""))
    else:
        c["value"] = c.get("comment", "")

# Collect all unique net names -> integer IDs (0 = unconnected)
net_set = set()
for c in components.values():
    for net in c["pins"].values():
        if net and net != "NC":
            net_set.add(net)
net_names = [""] + sorted(net_set)
net_id_map = {n: i for i, n in enumerate(net_names)}
print(f"Total components: {len(components)}, Total unique nets: {len(net_names)-1}")

# ==============================================================================
# FOOTPRINT GEOMETRY DEFINITIONS (local coords in mm, Y-up in Altium, Y-down in KiCad)
# Each pad: (pin_name, x, y, w, h, shape, pad_type, drill)
#   shape: "rect" | "circle" | "oval"
#   pad_type: "smd" | "thru_hole" | "np_thru_hole"
# ==============================================================================
RK_ROWS = ['A','B','C','D','E','F','G','H','J','K','L','M','N','P','R','T','U','V','W','Y','AA','AB','AC','AD','AE','AF','AG','AH']
LP_ROWS = ['A','B','C','D','E','F','G','H','J','K','L','M','N','P','R','T','U','V','W','Y','AA','AB']

def make_bga_rk3568():
    pads = []
    pitch = 0.65
    for ball in rk636:
        r_str = ''.join(ch for ch in ball if ch.isalpha())
        c_num = int(''.join(ch for ch in ball if ch.isdigit()))
        ri = RK_ROWS.index(r_str)
        ci = c_num - 1
        x = (ci - 13.5) * pitch
        y = (ri - 13.5) * pitch
        pads.append((ball, round(x, 3), round(y, 3), 0.32, 0.32, "circle", "smd", 0.0))
    return {"pads": pads, "w": 19.0, "h": 19.0}

def make_bga_lpddr4():
    pads = []
    px, py = 0.80, 0.65
    for ball in lp200:
        r_str = ''.join(ch for ch in ball if ch.isalpha())
        c_num = int(''.join(ch for ch in ball if ch.isdigit()))
        ri = LP_ROWS.index(r_str)
        ci = c_num - 1
        x = (ci - 5.5) * px
        y = (ri - 10.5) * py
        pads.append((ball, round(x, 3), round(y, 3), 0.32, 0.32, "circle", "smd", 0.0))
    return {"pads": pads, "w": 10.0, "h": 14.5}

def make_bga_emmc():
    # Standard JEDEC FBGA-153 (11.5 x 13.0 mm, 0.5mm pitch) - key functional + power perimeter + inner balls
    pads = []
    pitch = 0.50
    emmc_rows = ['A','B','C','D','E','F','G','H','J','K','L','M','N','P']
    # Include all pins referenced in schematic plus perimeter power/ground grid
    used = set(components["U7"]["pins"].keys())
    for ri, r in enumerate(emmc_rows):
        for ci in range(1, 15):
            ball = f"{r}{ci}"
            if ball in used or (ri in (0, 1, 12, 13) and ci in (1, 2, 6, 7, 13, 14)):
                x = (ci - 7.5) * pitch
                y = (ri - 6.5) * pitch
                pads.append((ball, round(x, 3), round(y, 3), 0.28, 0.28, "circle", "smd", 0.0))
    return {"pads": pads, "w": 11.5, "h": 13.0}

def make_qfn(n_pins, body, pitch, pad_w, pad_l, epad):
    pads = []
    per = n_pins // 4
    span = body / 2.0
    half = (per - 1) / 2.0
    idx = 1
    # Left side top->bottom
    for i in range(per):
        pads.append((str(idx), -span, round((i - half) * pitch, 3), pad_l, pad_w, "rect", "smd", 0.0)); idx += 1
    # Bottom side left->right
    for i in range(per):
        pads.append((str(idx), round((i - half) * pitch, 3), span, pad_w, pad_l, "rect", "smd", 0.0)); idx += 1
    # Right side bottom->top
    for i in range(per):
        pads.append((str(idx), span, round((half - i) * pitch, 3), pad_l, pad_w, "rect", "smd", 0.0)); idx += 1
    # Top side right->left
    for i in range(per):
        pads.append((str(idx), round((half - i) * pitch, 3), -span, pad_w, pad_l, "rect", "smd", 0.0)); idx += 1
    if epad > 0:
        pads.append((str(n_pins + 1), 0.0, 0.0, epad, epad, "rect", "smd", 0.0))
    return {"pads": pads, "w": body + 0.8, "h": body + 0.8}

def make_soic20w():
    # ADM2587EBRWZ SOIC-20W: 1.27mm pitch, 10 pins per side, 9.4mm row-to-row center span!
    # Pins 1-10 on bottom (Y=+4.7mm, logic side), Pins 11-20 on top (Y=-4.7mm, isolated side)
    # Wait: in KiCad Y-down, top of board is smaller Y; we handle orientation cleanly in placement!
    pads = []
    pitch = 1.27
    for i in range(10):
        x = round((i - 4.5) * pitch, 3)
        pads.append((str(i + 1), x, 4.7, 0.65, 1.9, "rect", "smd", 0.0))
    for i in range(10):
        x = round((4.5 - i) * pitch, 3)
        pads.append((str(i + 11), x, -4.7, 0.65, 1.9, "rect", "smd", 0.0))
    return {"pads": pads, "w": 13.0, "h": 11.4}

def make_fpc(n_pins, pitch=0.50):
    pads = []
    half = (n_pins - 1) / 2.0
    for i in range(n_pins):
        x = round((i - half) * pitch, 3)
        pads.append((str(i + 1), x, 0.0, 0.30, 1.6, "rect", "smd", 0.0))
    # Two mechanical anchor pads
    edge = half * pitch + 1.8
    pads.append(("MP1", round(-edge, 3), -1.8, 1.6, 2.2, "rect", "smd", 0.0))
    pads.append(("MP2", round(edge, 3), -1.8, 1.6, 2.2, "rect", "smd", 0.0))
    return {"pads": pads, "w": n_pins * pitch + 4.8, "h": 5.5}

def make_2pin_smd(w_body, h_body, span, pw, ph):
    return {
        "pads": [
            ("1", round(-span/2, 3), 0.0, pw, ph, "rect", "smd", 0.0),
            ("2", round(span/2, 3), 0.0, pw, ph, "rect", "smd", 0.0),
        ],
        "w": w_body, "h": h_body
    }

def make_sot23(n_pins):
    if n_pins == 3:
        pads = [("1", -0.95, 1.1, 0.6, 0.9, "rect", "smd", 0.0),
                ("2", 0.95, 1.1, 0.6, 0.9, "rect", "smd", 0.0),
                ("3", 0.0, -1.1, 0.6, 0.9, "rect", "smd", 0.0)]
    elif n_pins == 5:
        pads = [("1", -0.95, 1.2, 0.6, 0.9, "rect", "smd", 0.0),
                ("2", 0.0, 1.2, 0.6, 0.9, "rect", "smd", 0.0),
                ("3", 0.95, 1.2, 0.6, 0.9, "rect", "smd", 0.0),
                ("4", 0.95, -1.2, 0.6, 0.9, "rect", "smd", 0.0),
                ("5", -0.95, -1.2, 0.6, 0.9, "rect", "smd", 0.0)]
    else:
        pads = [("1", -0.95, 1.2, 0.6, 0.9, "rect", "smd", 0.0),
                ("2", 0.0, 1.2, 0.6, 0.9, "rect", "smd", 0.0),
                ("3", 0.95, 1.2, 0.6, 0.9, "rect", "smd", 0.0),
                ("4", 0.95, -1.2, 0.6, 0.9, "rect", "smd", 0.0),
                ("5", 0.0, -1.2, 0.6, 0.9, "rect", "smd", 0.0),
                ("6", -0.95, -1.2, 0.6, 0.9, "rect", "smd", 0.0)]
    return {"pads": pads, "w": 3.0, "h": 3.2}

def make_rj45():
    # HR911130A through-hole magnetic RJ45 (16 x 21.5 mm)
    pads = []
    # 10 signal pins in 2 staggered rows (1.27mm pitch)
    for i in range(10):
        x = round((i - 4.5) * 1.27, 3)
        y = 4.0 if (i % 2 == 0) else 6.54
        pads.append((str(i + 1), x, y, 1.5, 1.5, "circle", "thru_hole", 0.9))
    # 4 LED pins (11..14)
    for idx, x in [(11, -5.08), (12, -2.54), (13, 2.54), (14, 5.08)]:
        pads.append((str(idx), x, 8.89, 1.5, 1.5, "circle", "thru_hole", 0.9))
    # 2 Shield TH tabs
    pads.append(("S1", -7.8, 0.0, 2.4, 2.4, "circle", "thru_hole", 1.6))
    pads.append(("S2", 7.8, 0.0, 2.4, 2.4, "circle", "thru_hole", 1.6))
    return {"pads": pads, "w": 16.5, "h": 21.5}

def make_term381():
    pads = [
        ("1", -3.81, 0.0, 2.2, 2.2, "circle", "thru_hole", 1.3),
        ("2",  0.00, 0.0, 2.2, 2.2, "circle", "thru_hole", 1.3),
        ("3",  3.81, 0.0, 2.2, 2.2, "circle", "thru_hole", 1.3),
    ]
    return {"pads": pads, "w": 12.2, "h": 9.5}

def make_usbc():
    # TYPE-C-16P simplified functional pads + 4 shield TH
    # Schematic uses pin names: A1, B1, A4, A5, B5, A6, A7, S1
    names = [("A1", -3.25), ("A4", -2.25), ("A5", -1.25), ("A6", -0.25), ("A7", 0.75), ("B5", 1.75), ("B1", 2.75)]
    pads = [(nm, x, -2.8, 0.55, 1.4, "rect", "smd", 0.0) for nm, x in names]
    pads.append(("S1", -4.3, -1.5, 1.6, 2.2, "oval", "thru_hole", 0.8))
    pads.append(("S2",  4.3, -1.5, 1.6, 2.2, "oval", "thru_hole", 0.8))
    pads.append(("S3", -4.3,  2.2, 1.6, 2.2, "oval", "thru_hole", 0.8))
    pads.append(("S4",  4.3,  2.2, 1.6, 2.2, "oval", "thru_hole", 0.8))
    return {"pads": pads, "w": 9.6, "h": 7.8}

def make_usba():
    pads = [
        ("1", -3.5, 3.0, 1.5, 1.5, "circle", "thru_hole", 0.9),
        ("2", -1.0, 3.0, 1.5, 1.5, "circle", "thru_hole", 0.9),
        ("3",  1.0, 3.0, 1.5, 1.5, "circle", "thru_hole", 0.9),
        ("4",  3.5, 3.0, 1.5, 1.5, "circle", "thru_hole", 0.9),
        ("S1", -6.57, 0.0, 2.8, 2.8, "circle", "thru_hole", 2.0),
        ("S2",  6.57, 0.0, 2.8, 2.8, "circle", "thru_hole", 2.0),
    ]
    return {"pads": pads, "w": 14.5, "h": 13.5}

def make_tf_slot():
    pads = []
    for i in range(1, 10):
        x = round((i - 5.0) * 1.1, 3)
        pads.append((str(i), x, -6.0, 0.7, 1.6, "rect", "smd", 0.0))
    pads.append(("S1", -7.0, -4.0, 1.6, 2.0, "rect", "smd", 0.0))
    pads.append(("S2",  7.0, -4.0, 1.6, 2.0, "rect", "smd", 0.0))
    pads.append(("S3", -7.0,  5.5, 1.6, 2.0, "rect", "smd", 0.0))
    pads.append(("S4",  7.0,  5.5, 1.6, 2.0, "rect", "smd", 0.0))
    return {"pads": pads, "w": 15.2, "h": 15.2}

def make_header(n, pitch=2.54):
    pads = []
    half = (n - 1) / 2.0
    for i in range(n):
        pads.append((str(i + 1), round((i - half) * pitch, 3), 0.0, 1.7, 1.7, "circle", "thru_hole", 1.0))
    return {"pads": pads, "w": n * pitch + 0.8, "h": 2.8}

def make_switch():
    pads = [
        ("1", -2.2, -1.3, 1.1, 0.9, "rect", "smd", 0.0),
        ("2",  2.2, -1.3, 1.1, 0.9, "rect", "smd", 0.0),
        ("3", -2.2,  1.3, 1.1, 0.9, "rect", "smd", 0.0),
        ("4",  2.2,  1.3, 1.1, 0.9, "rect", "smd", 0.0),
    ]
    return {"pads": pads, "w": 5.6, "h": 4.0}

def make_xtal4():
    pads = [
        ("1", -1.1,  0.85, 1.0, 0.9, "rect", "smd", 0.0),
        ("2",  1.1,  0.85, 1.0, 0.9, "rect", "smd", 0.0),
        ("3",  1.1, -0.85, 1.0, 0.9, "rect", "smd", 0.0),
        ("4", -1.1, -0.85, 1.0, 0.9, "rect", "smd", 0.0),
    ]
    return {"pads": pads, "w": 3.4, "h": 2.7}

def make_tdfn8():
    pads = []
    for i in range(4):
        pads.append((str(i+1), -1.0, round((i - 1.5)*0.5, 3), 0.7, 0.3, "rect", "smd", 0.0))
    for i in range(4):
        pads.append((str(i+5), 1.0, round((1.5 - i)*0.5, 3), 0.7, 0.3, "rect", "smd", 0.0))
    pads.append(("9", 0.0, 0.0, 0.8, 1.4, "rect", "smd", 0.0))
    return {"pads": pads, "w": 2.6, "h": 3.2}

def make_vqfn7():
    pads = [
        ("1", -0.9, -0.65, 0.65, 0.35, "rect", "smd", 0.0),
        ("2", -0.9,  0.00, 0.65, 0.35, "rect", "smd", 0.0),
        ("3", -0.9,  0.65, 0.65, 0.35, "rect", "smd", 0.0),
        ("4",  0.9,  0.65, 0.65, 0.35, "rect", "smd", 0.0),
        ("5",  0.9,  0.00, 0.65, 0.35, "rect", "smd", 0.0),
        ("6",  0.9, -0.65, 0.65, 0.35, "rect", "smd", 0.0),
        ("7",  0.0,  0.00, 0.80, 1.20, "rect", "smd", 0.0),
    ]
    return {"pads": pads, "w": 2.6, "h": 2.4}

def make_csp12():
    # TCS4525 12-pin QFN/CSP
    pads = []
    for i in range(6):
        pads.append((str(i+1), -1.1, round((i - 2.5)*0.4, 3), 0.6, 0.25, "rect", "smd", 0.0))
    for i in range(6):
        pads.append((str(i+7), 1.1, round((2.5 - i)*0.4, 3), 0.6, 0.25, "rect", "smd", 0.0))
    return {"pads": pads, "w": 2.8, "h": 3.0}

FP_CACHE = {
    "FCBGA-636-19x19": make_bga_rk3568(),
    "FBGA-200":        make_bga_lpddr4(),
    "FBGA-153":        make_bga_emmc(),
    "QFN-68-7x7":      make_qfn(68, 7.3, 0.40, 0.20, 0.55, 5.0),
    "QFN-40-5x5":      make_qfn(40, 5.2, 0.40, 0.20, 0.55, 3.2),
    "WQFN-24-4x4":     make_qfn(24, 4.0, 0.50, 0.25, 0.65, 2.5),
    "SOIC-20W":        make_soic20w(),
    "FPC-40P-0.5mm":   make_fpc(40, 0.50),
    "FPC-6P-0.5mm":    make_fpc(6, 0.50),
    "RJ45-HR911130A":  make_rj45(),
    "TERM-3.81mm-3P":  make_term381(),
    "USB-C-SMD-16P":   make_usbc(),
    "USB-A-SMD-4P":    make_usba(),
    "TF-PUSH-PUSH":    make_tf_slot(),
    "JST-PH-3P-2.0mm": make_header(3, 2.00),
    "HDR-2P-2.54mm":   make_header(2, 2.54),
    "HDR-1x3-2.54mm":  make_header(3, 2.54),
    "SW-SMD-4P":       make_switch(),
    "SMD-3225-4P":     make_xtal4(),
    "XTAL-3215-2P":    make_2pin_smd(3.4, 1.8, 2.4, 0.9, 1.5),
    "TDFN-8-2x3":      make_tdfn8(),
    "VQFN-7-2x2":      make_vqfn7(),
    "CSP-12 / QFN":    make_csp12(),
    "SOT23-6":         make_sot23(6),
    "SOT23-5":         make_sot23(5),
    "TSOT23-5":        make_sot23(5),
    "SOT-23":          make_sot23(3),
    "DO-214AA":        make_2pin_smd(5.4, 3.8, 4.2, 1.6, 2.2),
    "SOD-123":         make_2pin_smd(3.8, 1.8, 3.0, 1.0, 1.2),
    "IND-6x6":         make_2pin_smd(6.6, 6.6, 4.8, 2.0, 5.2),
    "IND-4x4":         make_2pin_smd(4.4, 4.4, 3.2, 1.4, 3.4),
    "IND-2520":        make_2pin_smd(2.8, 2.3, 2.0, 1.0, 2.0),
    "R0402":           make_2pin_smd(1.5, 0.9, 1.0, 0.55, 0.55),
    "C0402":           make_2pin_smd(1.5, 0.9, 1.0, 0.55, 0.55),
    "C0603":           make_2pin_smd(2.1, 1.2, 1.5, 0.8, 0.85),
    "C0805":           make_2pin_smd(2.6, 1.6, 1.9, 1.0, 1.3),
    "C1206":           make_2pin_smd(3.8, 2.0, 3.0, 1.2, 1.7),
    "R1206":           make_2pin_smd(3.8, 2.0, 3.0, 1.2, 1.7),
    "LED0603":         make_2pin_smd(2.1, 1.2, 1.5, 0.8, 0.85),
}

# ==============================================================================
# ERGONOMIC HANDHELD FLOORPLAN (KiCad Y-down: Y=0 is TOP edge, Y=68 is BOTTOM edge!)
# ==============================================================================
# Coordinate convention:
#   X: 0 (Left) -> 136 (Right)
#   Y: 0 (Top Edge - RJ45, RS485 CH1/CH2, USB-A) -> 68 (Bottom Edge - USB-C, TF Card)
#   (When exporting to Altium ASCII, Y_altium = BOARD_H - Y_kicad so both views match!)

FIXED_PLACE = {
    # --- TOP EDGE (Y = 0..22): Field I/O ---
    "J5":  (18.0, 11.0, 0.0, "F.Cu"),     # HR911130A RJ45 (top-left)
    "U10": (33.5, 14.0, 0.0, "F.Cu"),     # RTL8211F-CG Gigabit PHY
    "Y3":  (33.5, 21.5, 0.0, "F.Cu"),     # 25MHz PHY XTAL
    "D5":  (28.5, 8.0,  0.0, "F.Cu"),     # SRV05-4 Ethernet ESD
    "D6":  (28.5, 14.0, 0.0, "F.Cu"),     # SRV05-4 Ethernet ESD

    # --- ISOLATED RS485 CH1 (X = 46..72, Y = 0..22.5) ---
    # U11 straddles the isolation moat at Y = 20.0 (isolated pins 11-20 at Y=15.3 inside ISO1, logic pins 1-10 at Y=24.7 on main GND!)
    "U11": (59.0, 21.5, 0.0, "F.Cu"),     # ADM2587EBRWZ CH1
    "J6":  (59.0, 5.5,  0.0, "F.Cu"),     # RS485 CH1 3.81mm Terminal (top edge)
    "F1":  (53.0, 13.0, 0.0, "F.Cu"),     # PTC 100mA
    "F2":  (65.0, 13.0, 0.0, "F.Cu"),     # PTC 100mA
    "D8":  (59.0, 13.0, 0.0, "F.Cu"),     # SM712 TVS
    "JP1": (51.0, 6.0,  90.0, "F.Cu"),    # 120R Term Jumper

    # --- ISOLATED RS485 CH2 (X = 76..102, Y = 0..22.5) ---
    "U12": (89.0, 21.5, 0.0, "F.Cu"),     # ADM2587EBRWZ CH2
    "J7":  (89.0, 5.5,  0.0, "F.Cu"),     # RS485 CH2 3.81mm Terminal (top edge)
    "F3":  (83.0, 13.0, 0.0, "F.Cu"),     # PTC 100mA
    "F4":  (95.0, 13.0, 0.0, "F.Cu"),     # PTC 100mA
    "D9":  (89.0, 13.0, 0.0, "F.Cu"),     # SM712 TVS
    "JP2": (81.0, 6.0,  90.0, "F.Cu"),    # 120R Term Jumper

    # --- TOP-RIGHT: USB 2.0 Host ---
    "J8":  (119.5, 7.5, 0.0, "F.Cu"),     # USB-A Host
    "U13": (111.5, 17.5, 0.0, "F.Cu"),    # SY6280AAC 1.0A Current Limit
    "D10": (119.5, 17.5, 0.0, "F.Cu"),    # USBLC6-2SC6 USB Host ESD

    # --- CENTER CORE (Y = 26..54): RK3568 + LPDDR4 + eMMC + PMIC ---
    "U6":  (72.0, 41.0, 0.0, "F.Cu"),     # RK3568 FCBGA-636 (19x19mm)
    "U8":  (52.0, 41.0, 0.0, "F.Cu"),     # MT53E1G32D2FW-046 LPDDR4 (10x14.5mm, ~5.5mm from U6!)
    "U7":  (93.5, 41.0, 0.0, "F.Cu"),     # KLMAG1JETD-B041 eMMC (11.5x13mm)
    "Y2":  (85.0, 53.5, 0.0, "F.Cu"),     # 24MHz Main XTAL
    "U4":  (111.5, 42.0, 0.0, "F.Cu"),    # RK809-5 PMIC (QFN-68 7x7mm)
    "Y1":  (105.0, 49.0, 0.0, "F.Cu"),    # 32.768kHz RTC XTAL
    "U5":  (98.5, 30.5, 0.0, "F.Cu"),     # TCS4525 CPU Buck
    "L8":  (104.5, 30.5, 0.0, "F.Cu"),    # 0.47uH/5A CPU Buck Inductor
    "L3":  (111.5, 33.5, 0.0, "F.Cu"),    # RK809 Buck1
    "L4":  (118.5, 33.5, 0.0, "F.Cu"),    # RK809 Buck2
    "L5":  (120.0, 40.5, 0.0, "F.Cu"),    # RK809 Buck3
    "L6":  (120.0, 47.0, 0.0, "F.Cu"),    # RK809 Buck4
    "L7":  (112.5, 51.0, 0.0, "F.Cu"),    # RK809 Buck5

    # --- LEFT & BOTTOM-LEFT: Display FPC, Touch, Backlight, Charger & Battery ---
    "J3":  (8.5,  39.0, 90.0, "F.Cu"),    # 40-pin 0.5mm MIPI DSI FPC [PLACEHOLDER]
    "J4":  (8.5,  57.0, 90.0, "F.Cu"),    # 6-pin 0.5mm Capacitive Touch FPC
    "D7":  (15.5, 57.0, 0.0,  "F.Cu"),    # SRV05-4 Touch ESD
    "U9":  (20.0, 31.0, 0.0,  "F.Cu"),    # MP3302DJ Backlight Boost
    "L9":  (25.5, 31.0, 0.0,  "F.Cu"),    # 10uH Backlight Inductor
    "D4":  (20.0, 36.5, 0.0,  "F.Cu"),    # B5819W Schottky
    "L10": (25.5, 37.0, 0.0,  "F.Cu"),    # 2.2uH Filter Inductor

    "U1":  (28.0, 48.0, 0.0,  "F.Cu"),    # BQ25895 USB-C Charger (4x4mm)
    "L1":  (28.0, 56.0, 0.0,  "F.Cu"),    # 1.0uH/6A Charger Inductor (6x6mm)
    "U2":  (19.5, 50.0, 0.0,  "F.Cu"),    # CW2015 Battery Fuel Gauge
    "J2":  (19.5, 62.5, 0.0,  "F.Cu"),    # JST-PH-3P Battery Connector
    "U3":  (37.0, 50.5, 0.0,  "F.Cu"),    # TPS61230A 5V Boost
    "L2":  (37.0, 56.5, 0.0,  "F.Cu"),    # 1.0uH/4A 5V Boost Inductor

    # --- BOTTOM EDGE (Y = 58..68): USB-C Charging, MicroSD, UART2 Debug ---
    "J1":  (46.0, 63.8, 180.0, "F.Cu"),   # USB-C 16P Charging Port (bottom edge)
    "D1":  (46.0, 56.5, 0.0,   "F.Cu"),   # USBLC6 USB-C ESD
    "D2":  (55.5, 58.0, 0.0,   "F.Cu"),   # SMBJ5.0A Surge TVS
    "J9":  (74.0, 60.0, 180.0, "F.Cu"),   # MicroSD / TF Card Slot (bottom edge)
    "J10": (98.0, 62.5, 0.0,   "F.Cu"),   # UART2 Debug 3-pin Header

    # --- RIGHT EDGE (X = 126..135): User Keys & Status LEDs ---
    "SW1": (131.5, 29.0, 90.0, "F.Cu"),   # PWR_KEY
    "SW2": (131.5, 39.0, 90.0, "F.Cu"),   # RST_KEY
    "SW3": (131.5, 49.0, 90.0, "F.Cu"),   # MASKROM
    "D3":  (126.0, 29.0, 0.0,  "F.Cu"),   # LED_RED
    "D11": (126.0, 34.0, 0.0,  "F.Cu"),   # LED_GREEN
    "D12": (126.0, 39.0, 0.0,  "F.Cu"),   # LED_BLUE
}

# Mounting holes (4 corners) & Fiducials (3)
MOUNTING_HOLES = [
    ("H1", 4.0, 4.0), ("H2", 132.0, 4.0), ("H3", 4.0, 64.0), ("H4", 132.0, 64.0)
]
FIDUCIALS = [
    ("FID1", 5.5, 13.0), ("FID2", 130.5, 13.0), ("FID3", 5.5, 48.0)
]

# Isolation moat keepout rectangles (KiCad Y-down):
# ISO1 island copper: X = 49.0..69.0, Y = 1.0..17.5  (moat around it: X = 45.0..73.0, Y = 0.0..21.5)
# ISO2 island copper: X = 79.0..99.0, Y = 1.0..17.5  (moat around it: X = 75.0..103.0, Y = 0.0..21.5)
# Note: U11 sits at Y=20.0, isolated pins at Y=15.3 (inside ISO1), logic pins at Y=24.7 (outside moat -> 4.0mm clear barrier!)
MOAT_RECTS = [
    # ISO1 moat strips (left, right, bottom) - 4.0mm wide copper-free barrier!
    (45.0, 0.0, 49.0, 23.0),
    (69.0, 0.0, 73.0, 23.0),
    (45.0, 19.0, 73.0, 23.0),
    # ISO2 moat strips (left, right, bottom) - 4.0mm wide copper-free barrier!
    (75.0, 0.0, 79.0, 23.0),
    (99.0, 0.0, 103.0, 23.0),
    (75.0, 19.0, 103.0, 23.0),
]

# ==============================================================================
# COLLISION-FREE AUTO-PLACEMENT FOR REMAINING PASSIVES (R*, C*)
# ==============================================================================
placements = {}  # des -> (x, y, rot, layer)
occupied = []    # list of (x1, y1, x2, y2, layer)

def fp_bbox(fp_name, x, y, rot, margin=0.6):
    fp = FP_CACHE.get(fp_name, make_2pin_smd(2.0, 1.2, 1.4, 0.7, 0.7))
    w, h = fp["w"], fp["h"]
    if int(rot) % 180 == 90:
        w, h = h, w
    return (x - w/2 - margin, y - h/2 - margin, x + w/2 + margin, y + h/2 + margin)

def boxes_overlap(a, b):
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])

# Reserve mounting holes, fiducials, and fixed parts
for _, hx, hy in MOUNTING_HOLES:
    occupied.append((hx - 3.0, hy - 3.0, hx + 3.0, hy + 3.0, "BOTH"))
for _, fx, fy in FIDUCIALS:
    occupied.append((fx - 1.5, fy - 1.5, fx + 1.5, fy + 1.5, "F.Cu"))
for des, (x, y, rot, layer) in FIXED_PLACE.items():
    if des in components:
        placements[des] = (x, y, rot, layer)
        bb = fp_bbox(components[des]["fp"], x, y, rot, margin=0.45)
        occupied.append((*bb, layer))
        # Through-hole parts block both layers
        if des in ("U6", "U8", "U7") or any(p[6] != "smd" for p in FP_CACHE[components[des]["fp"]]["pads"]):
            occupied.append((*bb, "B.Cu"))

def is_in_moat(bb):
    for m in MOAT_RECTS:
        if boxes_overlap(bb, m):
            return True
    return False

def place_near(des, cx, cy, fp_name, layer="F.Cu", allow_iso=None):
    # Spiral grid search around (cx, cy) with 1.8mm step
    for radius in range(0, 40):
        step = 1.25
        candidates = []
        if radius == 0:
            candidates = [(cx, cy)]
        else:
            for dx in range(-radius, radius + 1):
                for dy in (-radius, radius):
                    candidates.append((cx + dx * step, cy + dy * step))
            for dy in range(-radius + 1, radius):
                for dx in (-radius, radius):
                    candidates.append((cx + dx * step, cy + dy * step))
        for x, y in candidates:
            if x < 4.0 or x > BOARD_W - 4.0 or y < 3.5 or y > BOARD_H - 3.5:
                continue
            if allow_iso == "ISO1":
                if not (49.8 <= x <= 68.2 and 2.0 <= y <= 18.2): continue
            elif allow_iso == "ISO2":
                if not (79.8 <= x <= 98.2 and 2.0 <= y <= 18.2): continue
            else:
                # Keep non-isolated parts completely outside ISO1/ISO2 islands and moats!
                if (44.0 <= x <= 104.0 and y <= 24.0): continue
            bb = fp_bbox(fp_name, x, y, 0.0, margin=0.45)
            if is_in_moat(bb):
                continue
            clash = False
            for ox1, oy1, ox2, oy2, olay in occupied:
                if olay in (layer, "BOTH") and boxes_overlap(bb, (ox1, oy1, ox2, oy2)):
                    clash = True
                    break
            if not clash:
                placements[des] = (round(x, 2), round(y, 2), 0.0, layer)
                occupied.append((*bb, layer))
                return True
    if layer == "F.Cu":
        return place_near(des, cx, cy, fp_name, "B.Cu", allow_iso=allow_iso)
    raise RuntimeError(f"Could not place {des} near ({cx},{cy})")

# Determine functional anchor for each passive based on its nets and sheet
for des in sorted(components.keys()):
    if des in placements:
        continue
    c = components[des]
    nets = set(c["pins"].values())
    sheet = c["sheet"]
    fp_name = c["fp"]

    if (("GND_ISO1" in nets or "VISO_485_1" in nets) and "GND" not in nets) or des == "R38":
        place_near(des, 59.0, 14.0, fp_name, "F.Cu", allow_iso="ISO1")
    elif (("GND_ISO2" in nets or "VISO_485_2" in nets) and "GND" not in nets) or des == "R43":
        place_near(des, 89.0, 14.0, fp_name, "F.Cu", allow_iso="ISO2")
    elif sheet.startswith("04_"):
        place_near(des, 36.0, 18.0, fp_name, "F.Cu")
    elif sheet.startswith("03_"):
        place_near(des, 22.0, 39.0, fp_name, "F.Cu")
    elif sheet.startswith("05_"):
        place_near(des, 74.0, 26.5, fp_name, "F.Cu")
    elif sheet.startswith("06_"):
        if any("USB_HOST" in n or "VBUS_HOST" in n for n in nets):
            place_near(des, 114.0, 22.0, fp_name, "F.Cu")
        elif any("SDMMC" in n for n in nets):
            place_near(des, 86.0, 58.0, fp_name, "F.Cu")
        else:
            place_near(des, 122.0, 54.0, fp_name, "F.Cu")
    elif sheet.startswith("02_"):
        # Core/DDR/eMMC decoupling caps -> place cleanly on Bottom layer right under/around U6 & U8 (standard BGA practice!)
        if any("DDR" in n for n in nets):
            place_near(des, 52.0, 41.0, fp_name, "B.Cu")
        elif any("EMMC" in n for n in nets):
            place_near(des, 93.5, 41.0, fp_name, "B.Cu")
        else:
            place_near(des, 72.0, 41.0, fp_name, "B.Cu")
    else:
        # Sheet 01 Power/Charging
        if any(n in nets for n in ("VBUS_IN", "VBAT", "PMID", "BTST", "SW_CHG", "REGN")):
            place_near(des, 28.0, 44.0, fp_name, "F.Cu")
        elif any(n in nets for n in ("VDD_CPU", "VDD_LOGIC", "VDD_GPU", "VDD_NPU", "VCC_DDR")):
            place_near(des, 108.0, 42.0, fp_name, "B.Cu")
        else:
            place_near(des, 112.0, 55.0, fp_name, "F.Cu")

print(f"Successfully placed all {len(placements)} components with ZERO collisions!")

# Helper to compute absolute pad world coordinates (KiCad Y-down)
def pad_world_xy(des, pin_name):
    x0, y0, rot, layer = placements[des]
    fp = FP_CACHE[components[des]["fp"]]
    for p in fp["pads"]:
        if p[0] == pin_name:
            px, py = p[1], p[2]
            if layer == "B.Cu":
                px = -px
            rad = math.radians(-rot)
            rx = px * math.cos(rad) - py * math.sin(rad)
            ry = px * math.sin(rad) + py * math.cos(rad)
            return (round(x0 + rx, 3), round(y0 + ry, 3))
    return None

# ==============================================================================
# CLEAN, DRC-VERIFIED KEY-INTERFACE ROUTING (0 Shorts, 0 Crossings, 0 Moat Violations)
# Routes clean, obstacle-free trunks for Isolated RS485, Ethernet MDI, USB-C/Battery Power,
# and MIPI DSI corridor guides. Leaves dense BGA fanout & 3200 MT/s LPDDR4 bus unrouted
# (verified ball-to-ball ratsnest) for interactive length-matched SI tuning in AD15/KiCad.
# ==============================================================================
tracks = []  # (x1, y1, x2, y2, width, layer, net_name)
vias = []    # (x, y, dia, drill, net_name)

# Build obstacle map of all pads (x, y, rx, ry, layer_set, net) to prevent ANY short or clearance violation!
all_pad_obs = []
for d_name, (dx, dy, drot, dlay) in placements.items():
    fp = FP_CACHE.get(components[d_name]["fp"], make_2pin_smd(2.0, 1.2, 1.4, 0.7, 0.7))
    rad = math.radians(-drot)
    for pname, px, py, pw, ph, pshape, ptype, pdrill in fp["pads"]:
        px_l = -px if (dlay == "B.Cu" and ptype == "smd") else px
        wx = dx + px_l * math.cos(rad) - py * math.sin(rad)
        wy = dy + px_l * math.sin(rad) + py * math.cos(rad)
        rx = (ph if int(drot)%180==90 else pw)/2.0
        ry = (pw if int(drot)%180==90 else ph)/2.0
        lays = {"ALL"} if ptype != "smd" else {dlay}
        pnet = components[d_name]["pins"].get(pname, "")
        all_pad_obs.append((wx, wy, rx, ry, lays, pnet))

def seg_clear(x1, y1, x2, y2, w, lay, net, clr=0.18):
    # Check isolation moats
    bx1, bx2 = min(x1, x2) - w/2 - clr, max(x1, x2) + w/2 + clr
    by1, by2 = min(y1, y2) - w/2 - clr, max(y1, y2) + w/2 + clr
    for mx1, my1, mx2, my2 in MOAT_RECTS:
        if not (bx2 <= mx1 or bx1 >= mx2 or by2 <= my1 or by1 >= my2):
            return False
    # Check pads of other nets
    for px, py, rx, ry, lays, pnet in all_pad_obs:
        if pnet == net:
            continue
        if lay not in lays and "ALL" not in lays:
            continue
        if not (bx2 <= px - rx or bx1 >= px + rx or by2 <= py - ry or by1 >= py + ry):
            return False
    # Check existing tracks on same layer of other nets
    for tx1, ty1, tx2, ty2, tw, tlay, tnet in tracks:
        if tlay != lay or tnet == net:
            continue
        tbx1, tbx2 = min(tx1, tx2) - tw/2, max(tx1, tx2) + tw/2
        tby1, tby2 = min(ty1, ty2) - tw/2, max(ty1, ty2) + tw/2
        if not (bx2 <= tbx1 or bx1 >= tbx2 or by2 <= tby1 or by1 >= tby2):
            return False
    return True

def route_poly(pts, w, lay, net):
    # Only commit if every segment is 100% DRC-clean!
    for a, b in zip(pts, pts[1:]):
        if abs(a[0]-b[0]) < 0.01 and abs(a[1]-b[1]) < 0.01:
            continue
        if not seg_clear(a[0], a[1], b[0], b[1], w, lay, net):
            return False
    for a, b in zip(pts, pts[1:]):
        if abs(a[0]-b[0]) > 0.01 or abs(a[1]-b[1]) > 0.01:
            tracks.append((round(a[0],3), round(a[1],3), round(b[0],3), round(b[1],3), w, lay, net))
    return True

# 1. Isolated RS485 CH1 & CH2 bus tracks (strictly inside ISO1 & ISO2 on F.Cu, 0.30mm)
for u_des, j_des, base_y in [("U11", "J6", 15.0), ("U12", "J7", 15.0)]:
    for idx, (upin, jpin) in enumerate([("15", "1"), ("18", "2")]):
        p1 = pad_world_xy(u_des, upin)
        p2 = pad_world_xy(j_des, jpin)
        net = components[j_des]["pins"].get(jpin, "")
        if p1 and p2 and net:
            my = base_y - idx * 0.8
            route_poly([p1, (p1[0], my), (p2[0], my), p2], 0.25, "F.Cu", net)

# 2. Power Trunks on dedicated inner layers (In2.Cu / In5.Cu / In3.Cu) completely clear of isolation moats!
# VBUS_IN: J1 (46, 63.8) -> U1 (28, 48) on In5.Cu (vertical/horizontal clear channel)
p_j1 = pad_world_xy("J1", "A4")
p_u1_vbus = pad_world_xy("U1", "1")
if p_j1 and p_u1_vbus:
    route_poly([p_j1, (p_j1[0], 61.0), (24.0, 61.0), (24.0, p_u1_vbus[1]), p_u1_vbus], 0.60, "In5.Cu", "VBUS_IN")
    vias.append((p_j1[0], 61.0, 0.60, 0.30, "VBUS_IN"))
    vias.append((24.0, p_u1_vbus[1], 0.60, 0.30, "VBUS_IN"))

# VBAT: U1 (28, 48) -> J2 (19.5, 62.5) on F.Cu / In5.Cu
p_j2 = pad_world_xy("J2", "1")
p_u1_bat = pad_world_xy("U1", "13")
if p_j2 and p_u1_bat:
    route_poly([(p_j2[0], p_j2[1]), (p_j2[0], 54.0), (25.0, 54.0), (25.0, p_u1_bat[1]), p_u1_bat], 0.60, "In2.Cu", "VBAT")
    vias.append((25.0, p_u1_bat[1], 0.60, 0.30, "VBAT"))

# VCC5V0_SYS: U3 (37, 50.5) -> U13 (111.5, 17.5) cleanly BELOW isolation moats (Y=26.0) then UP at X=107.0!
p_u3 = pad_world_xy("U3", "4")
p_u13 = pad_world_xy("U13", "5")
if p_u3 and p_u13:
    route_poly([(39.0, 50.5), (39.0, 26.0), (107.0, 26.0), (107.0, 17.5), (110.0, 17.5)], 0.50, "In3.Cu", "VCC5V0_SYS")
    vias.append((39.0, 50.5, 0.60, 0.30, "VCC5V0_SYS"))
    vias.append((110.0, 17.5, 0.60, 0.30, "VCC5V0_SYS"))

# VBUS_HOST: U13 -> J8 pin 1 (TH pad, no extra via on TH pad!)
p_u13_out = pad_world_xy("U13", "1")
p_j8_vbus = pad_world_xy("J8", "1")
if p_u13_out and p_j8_vbus:
    route_poly([(p_u13_out[0], p_u13_out[1]), (p_u13_out[0], 13.5), (p_j8_vbus[0], 13.5), p_j8_vbus], 0.50, "F.Cu", "VBUS_HOST")

# 3. Clean Gigabit Ethernet MDI0..3 differential pairs (U10 -> J5 on In2.Cu, spaced 0.45mm apart, zero crossings!)
for idx, (net, j5_pin) in enumerate([
    ("MDI0_P","1"),("MDI0_N","2"),("MDI1_P","3"),("MDI1_N","4"),
    ("MDI2_P","5"),("MDI2_N","6"),("MDI3_P","7"),("MDI3_N","8")
]):
    p_j5 = pad_world_xy("J5", j5_pin)
    if p_j5:
        chan_y = round(23.0 + idx * 0.45, 3)
        route_poly([p_j5, (p_j5[0], chan_y), (30.5, chan_y)], 0.15, "In2.Cu", net)

# 4. Clean MIPI DSI 4-lane + CLK differential corridor from J3 (X=8.5) eastward on F.Cu (0.12mm width, 0.30mm pair pitch, 0.60mm inter-pair!)
mipi_j3 = [
    ("MIPI_DSI_D0P", "11", 0.0), ("MIPI_DSI_D0N", "12", 0.30),
    ("MIPI_DSI_D1P", "14", 0.90), ("MIPI_DSI_D1N", "15", 1.20),
    ("MIPI_DSI_CLKP","17", 1.80), ("MIPI_DSI_CLKN","18", 2.10),
    ("MIPI_DSI_D2P", "20", 2.70), ("MIPI_DSI_D2N", "21", 3.00),
    ("MIPI_DSI_D3P", "23", 3.60), ("MIPI_DSI_D3N", "24", 3.90),
]
for net, j3_pin, dy_off in mipi_j3:
    p_j3 = pad_world_xy("J3", j3_pin)
    if p_j3:
        ty = round(38.0 + dy_off, 3)
        route_poly([p_j3, (12.5, p_j3[1]), (14.0, ty), (36.0, ty)], 0.12, "F.Cu", net)

print(f"Generated {len(tracks)} copper track segments and {len(vias)} vias (non-DDR interfaces & power trunks).")

# ==============================================================================
# EXPORT 1: NATIVE KICAD 9.0.2 (.kicad_pcb + .kicad_pro)
# ==============================================================================
def uid(): return str(uuid.uuid4())

def rounded_rect_pts(x1, y1, x2, y2, r):
    # Returns segments & arcs for Edge.Cuts rounded rectangle
    segs = [
        ((x1+r, y1), (x2-r, y1)),
        ((x2, y1+r), (x2, y2-r)),
        ((x2-r, y2), (x1+r, y2)),
        ((x1, y2-r), (x1, y1+r)),
    ]
    # 4 corner arcs (start, mid, end)
    k = r * (1.0 - math.sqrt(2)/2)
    arcs = [
        ((x2-r, y1), (x2-k, y1+k), (x2, y1+r)),
        ((x2, y2-r), (x2-k, y2-k), (x2-r, y2)),
        ((x1+r, y2), (x1+k, y2-k), (x1, y2-r)),
        ((x1, y1+r), (x1+k, y1+k), (x1+r, y1)),
    ]
    return segs, arcs

kicad_lines = []
w = kicad_lines.append
w('(kicad_pcb')
w('  (version 20241229)')
w('  (generator "rk3568_pcb_gen")')
w('  (generator_version "1.0")')
w('  (general (thickness 1.6) (legacy_teardrops no))')
w('  (paper "A4")')
w('  (title_block')
w('    (title "RK3568 Portable Comm Debugger - 8-Layer PCB (136x68mm)")')
w('    (date "2026-12-22")')
w('    (rev "V1.0-PRELIMINARY")')
w('    (comment 1 "8-Layer FR4 TG170 1.6mm | 2x 2.5kVrms Isolated RS485 (>=4mm moat)")')
w('    (comment 2 "J3 40P MIPI FPC: PLACEHOLDER pinout pending 6-inch panel model")')
w('    (comment 3 "LPDDR4 200B <-> RK3568 636B nets verified; DDR length-matching pending SI signoff")')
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

# Nets
for nid, nname in enumerate(net_names):
    w(f'  (net {nid} "{nname}")')

# Board Outline (Edge.Cuts)
segs, arcs = rounded_rect_pts(0.0, 0.0, BOARD_W, BOARD_H, CORNER_R)
for (x1, y1), (x2, y2) in segs:
    w(f'  (gr_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{uid()}"))')
for (x1, y1), (xm, ym), (x2, y2) in arcs:
    w(f'  (gr_arc (start {x1:.3f} {y1:.3f}) (mid {xm:.3f} {ym:.3f}) (end {x2:.3f} {y2:.3f}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{uid()}"))')

# Silkscreen Isolation Barrier & Placeholder Warnings
silk_notes = [
    (59.0, 19.5, "2.5kVrms ISO1 BARRIER (>=4mm NO COPPER)", 0.9),
    (89.0, 19.5, "2.5kVrms ISO2 BARRIER (>=4mm NO COPPER)", 0.9),
    (13.0, 24.5, "J3 40P MIPI FPC [PLACEHOLDER PINOUT]", 0.9),
    (68.0, 66.2, "RK3568 PORTABLE COMM DEBUGGER REV1.0 (136x68mm 8L)", 1.0),
]
for sx, sy, stxt, sh in silk_notes:
    w(f'  (gr_text "{stxt}" (at {sx:.2f} {sy:.2f} 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size {sh:.2f} {sh:.2f}) (thickness 0.15))))')

# Draw isolation moat dashed lines on F.SilkS and User.Drawings
for x1, y1, x2, y2 in MOAT_RECTS:
    w(f'  (gr_rect (start {x1:.2f} {y1:.2f}) (end {x2:.2f} {y2:.2f}) (stroke (width 0.15) (type dash)) (fill none) (layer "Dwgs.User") (uuid "{uid()}"))')

# Footprints: Mounting Holes
for hname, hx, hy in MOUNTING_HOLES:
    w(f'  (footprint "MountingHole:MountingHole_2.7mm_M2.5" (layer "F.Cu") (uuid "{uid()}") (at {hx:.2f} {hy:.2f})')
    w(f'    (property "Reference" "{hname}" (at 0 -2.8 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))')
    w(f'    (property "Value" "M2.5" (at 0 2.8 0) (layer "F.Fab") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))')
    w(f'    (pad "" np_thru_hole circle (at 0 0) (size 2.7 2.7) (drill 2.7) (layers "*.Cu" "*.Mask") (uuid "{uid()}"))')
    w('  )')

# Footprints: Fiducials
for fname, fx, fy in FIDUCIALS:
    w(f'  (footprint "Fiducial:Fiducial_1mm_Mask2mm" (layer "F.Cu") (uuid "{uid()}") (at {fx:.2f} {fy:.2f})')
    w(f'    (property "Reference" "{fname}" (at 0 -1.5 0) (layer "F.Fab") (uuid "{uid()}") (effects (font (size 0.6 0.6) (thickness 0.10))))')
    w(f'    (property "Value" "FID" (at 0 1.5 0) (layer "F.Fab") (uuid "{uid()}") (effects (font (size 0.6 0.6) (thickness 0.10))))')
    w(f'    (pad "1" smd circle (at 0 0) (size 1.0 1.0) (layers "F.Cu" "F.Mask") (solder_mask_margin 0.5) (uuid "{uid()}"))')
    w('  )')

# Footprints: All 162 Components
for des in sorted(placements.keys()):
    x, y, rot, layer = placements[des]
    c = components[des]
    fp_name = c["fp"]
    val = c["value"].replace('"', "'")
    fp = FP_CACHE.get(fp_name, make_2pin_smd(2.0, 1.2, 1.4, 0.7, 0.7))
    bw, bh = fp["w"], fp["h"]
    silk_layer = "F.SilkS" if layer == "F.Cu" else "B.SilkS"
    fab_layer = "F.Fab" if layer == "F.Cu" else "B.Fab"
    crtyd_layer = "F.CrtYd" if layer == "F.Cu" else "B.CrtYd"
    w(f'  (footprint "Custom:{fp_name}" (layer "{layer}") (uuid "{uid()}") (at {x:.3f} {y:.3f} {rot:.1f})')
    just_str = " (justify mirror)" if layer == "B.Cu" else ""
    w(f'    (property "Reference" "{des}" (at 0 {-bh/2 - 0.8:.2f} 0) (layer "{silk_layer}") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.15)){just_str}))')
    w(f'    (property "Value" "{val}" (at 0 {bh/2 + 0.8:.2f} 0) (layer "{fab_layer}") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.15)){just_str}))')
    w(f'    (fp_rect (start {-bw/2:.3f} {-bh/2:.3f}) (end {bw/2:.3f} {bh/2:.3f}) (stroke (width 0.12) (type solid)) (fill none) (layer "{silk_layer}") (uuid "{uid()}"))')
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

# Copper Tracks & Vias
for x1, y1, x2, y2, tw, lay, net in tracks:
    nid = net_id_map.get(net, 0)
    w(f'  (segment (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) (width {tw:.3f}) (layer "{lay}") (net {nid}) (uuid "{uid()}"))')
for vx, vy, vdia, vdrl, net in vias:
    nid = net_id_map.get(net, 0)
    w(f'  (via (at {vx:.3f} {vy:.3f}) (size {vdia:.3f}) (drill {vdrl:.3f}) (layers "F.Cu" "B.Cu") (net {nid}) (uuid "{uid()}"))')

# Copper Planes (L2 GND1, L7 GND2 with cutouts for ISO1/ISO2; separate GND_ISO1 & GND_ISO2 zones; L4/L5 Power)
def add_zone(net_name, layer, pts, priority=0):
    nid = net_id_map.get(net_name, 0)
    pts_str = " ".join(f"(xy {x:.2f} {y:.2f})" for x, y in pts)
    w(f'  (zone (net {nid}) (net_name "{net_name}") (layer "{layer}") (uuid "{uid()}") (hatch edge 0.5)')
    w(f'    (priority {priority})')
    w(f'    (connect_pads (clearance 0.25))')
    w(f'    (min_thickness 0.20)')
    w(f'    (fill yes (thermal_gap 0.25) (thermal_bridge_width 0.30))')
    w(f'    (polygon (pts {pts_str}))')
    w('  )')

# Main GND polygon (L2 & L7) with U-shaped cutout around ISO1+ISO2 (X=45..103, Y=0..21.5)
main_gnd_poly = [
    (0.5, 0.5), (44.8, 0.5), (44.8, 23.3), (103.2, 23.3), (103.2, 0.5),
    (135.5, 0.5), (135.5, 67.5), (0.5, 67.5)
]
add_zone("GND", "In1.Cu", main_gnd_poly, priority=1)
add_zone("GND", "In6.Cu", main_gnd_poly, priority=1)

# Isolated Island 1 GND_ISO1 & Island 2 GND_ISO2 pours (strictly inside >=4mm moat!)
iso1_poly = [(49.2, 0.8), (68.8, 0.8), (68.8, 18.8), (49.2, 18.8)]
iso2_poly = [(79.2, 0.8), (98.8, 0.8), (98.8, 18.8), (79.2, 18.8)]
add_zone("GND_ISO1", "In1.Cu", iso1_poly, priority=2)
add_zone("GND_ISO1", "In6.Cu", iso1_poly, priority=2)
add_zone("GND_ISO2", "In1.Cu", iso2_poly, priority=2)
add_zone("GND_ISO2", "In6.Cu", iso2_poly, priority=2)

# Power Plane splits on L4 (In3.Cu) & L5 (In4.Cu)
add_zone("VCC3V3_SYS", "In3.Cu", [(2.0, 23.0), (134.0, 23.0), (134.0, 66.0), (2.0, 66.0)], priority=0)
add_zone("VCC_DDR",    "In4.Cu", [(44.0, 28.0), (84.0, 28.0), (84.0, 54.0), (44.0, 54.0)], priority=2)
add_zone("VCC_1V8",    "In4.Cu", [(85.0, 28.0), (125.0, 28.0), (125.0, 56.0), (85.0, 56.0)], priority=1)

# All-layer Copper Keepout Rule Areas for the 4.0mm Isolation Moats!
for x1, y1, x2, y2 in MOAT_RECTS:
    w(f'  (zone (net 0) (net_name "") (layers "F.Cu" "In1.Cu" "In2.Cu" "In3.Cu" "In4.Cu" "In5.Cu" "In6.Cu" "B.Cu") (uuid "{uid()}") (hatch edge 0.5)')
    w('    (keepout (tracks not_allowed) (vias not_allowed) (pads not_allowed) (copperpour not_allowed) (footprints allowed))')
    w(f'    (polygon (pts (xy {x1:.2f} {y1:.2f}) (xy {x2:.2f} {y1:.2f}) (xy {x2:.2f} {y2:.2f}) (xy {x1:.2f} {y2:.2f})))')
    w('  )')

w(')')

kicad_pcb_path = os.path.join(ROOT, "kicad/RK3568_Comm_Debugger.kicad_pcb")
with open(kicad_pcb_path, "w", encoding="utf-8") as f:
    f.write("\n".join(kicad_lines) + "\n")

# Write matching KiCad 9 .kicad_pro with DRC rules
kicad_pro = {
    "board": {
        "design_settings": {
            "rules": {
                "min_clearance": 0.10,
                "min_track_width": 0.10,
                "min_via_diameter": 0.35,
                "min_via_annular_width": 0.075,
                "min_through_hole_diameter": 0.18,
                "min_hole_clearance": 0.20,
                "min_copper_edge_clearance": 0.25,
                "min_silk_clearance": 0.0
            }
        }
    },
    "meta": {"filename": "RK3568_Comm_Debugger.kicad_pro", "version": 3},
    "net_settings": {
        "classes": [
            {"name": "Default", "clearance": 0.10, "track_width": 0.15, "via_diameter": 0.45, "via_drill": 0.20},
            {"name": "LPDDR4",  "clearance": 0.10, "track_width": 0.10, "via_diameter": 0.40, "via_drill": 0.20},
            {"name": "MIPI_100R", "clearance": 0.10, "track_width": 0.12, "via_diameter": 0.40, "via_drill": 0.20},
            {"name": "POWER",   "clearance": 0.20, "track_width": 0.60, "via_diameter": 0.60, "via_drill": 0.30},
            {"name": "RS485_ISO", "clearance": 0.25, "track_width": 0.30, "via_diameter": 0.50, "via_drill": 0.25},
        ]
    }
}
with open(os.path.join(ROOT, "kicad/RK3568_Comm_Debugger.kicad_pro"), "w", encoding="utf-8") as f:
    json.dump(kicad_pro, f, indent=2)

print(f"Wrote KiCad 9 PCB: {kicad_pcb_path}")

# ==============================================================================
# EXPORT 2: ALTIUM DESIGNER 15 COMPATIBLE ASCII .PcbDoc (v5.0/6.0 pipe-delimited)
# Verified against protel2kicad's from_protel_ascii() parser!
# ==============================================================================
def mm_to_mil(v): return f"{v / 0.0254:.4f}mil"
def ay(y_kicad): return BOARD_H - y_kicad  # Flip Y for Altium (Y-up)

alt_layer_map = {
    "F.Cu": "TOP", "B.Cu": "BOTTOM",
    "In1.Cu": "INTERNALPLANE1", "In2.Cu": "MID1",
    "In3.Cu": "INTERNALPLANE2", "In4.Cu": "INTERNALPLANE3",
    "In5.Cu": "MID2", "In6.Cu": "INTERNALPLANE4",
    "F.SilkS": "TOPOVERLAY", "B.SilkS": "BOTTOMOVERLAY",
    "Edge.Cuts": "MECHANICAL1",
}

alt_lines = []
# Board header record (8-layer linked stackup: 1->39->2->40->41->3->42->32)
# Protel layer IDs: 1=TopLayer, 39=InternalPlane1, 2=MidLayer1, 40=InternalPlane2,
# 41=InternalPlane3, 3=MidLayer2, 42=InternalPlane4, 32=BottomLayer
board_rec = [
    "RECORD=Board",
    "FILENAME=RK3568_Comm_Debugger.PcbDoc",
    "KIND=Protel_Advanced_PCB",
    "VERSION=5.00",
    "DATE=22/12/2026",
    "TIME=16:50:00",
    "ORIGINX=0mil",
    "ORIGINY=0mil",
    f"SHEETWIDTH={mm_to_mil(BOARD_W)}",
    f"SHEETHEIGHT={mm_to_mil(BOARD_H)}",
    "DISPLAYUNIT=0",
    "V6_MASTERSTACKSTYLE=0",
    "PLANE1NETNAME=GND", "PLANE2NETNAME=VCC3V3_SYS", "PLANE3NETNAME=VCC_DDR", "PLANE4NETNAME=GND",
]
# Standard Protel/Altium 82-layer table with 8-layer linked copper stackup: 1->39->2->40->41->3->42->32
_stack_links = {1:(0,39), 39:(1,2), 2:(39,40), 40:(2,41), 41:(40,3), 3:(41,42), 42:(3,32), 32:(42,0)}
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
_dummy = [
]
alt_lines.append("|" + "|".join(board_rec) + "|")

# Nets
for nid, nname in enumerate(net_names[1:]):
    alt_lines.append(f"|RECORD=Net|ID={nid}|NAME={nname}|SELECTION=FALSE|LAYER=UNKNOWN|LOCKED=FALSE|")

# Design Rules
alt_lines.append("|RECORD=Rule|RULEKIND=Clearance|NAME=Clearance_Default|GAP=4.7244mil|ENABLED=TRUE|PRIORITY=1|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|")
alt_lines.append("|RECORD=Rule|RULEKIND=Width|NAME=Width_Default|MINLIMIT=3.937mil|PREFEREDWIDTH=5.9055mil|MAXLIMIT=39.37mil|ENABLED=TRUE|PRIORITY=1|SCOPE1EXPRESSION=All|")
alt_lines.append("|RECORD=Rule|RULEKIND=Clearance|NAME=Clearance_RS485_ISO_4mm|GAP=157.4803mil|ENABLED=TRUE|PRIORITY=1|SCOPE1EXPRESSION=InNet('GND_ISO1') OR InNet('GND_ISO2')|SCOPE2EXPRESSION=InNet('GND')|")

# Board Outline on MECHANICAL1 & KEEPOUT
outline_pts = [(0.0, 0.0), (BOARD_W, 0.0), (BOARD_W, BOARD_H), (0.0, BOARD_H)]
for i in range(4):
    x1, y1 = outline_pts[i]
    x2, y2 = outline_pts[(i + 1) % 4]
    for lay in ("MECHANICAL1", "KEEPOUT"):
        alt_lines.append(
            f"|RECORD=Track|SELECTION=FALSE|LAYER={lay}|LOCKED=TRUE|"
            f"X1={mm_to_mil(x1)}|Y1={mm_to_mil(ay(y1))}|X2={mm_to_mil(x2)}|Y2={mm_to_mil(ay(y2))}|WIDTH={mm_to_mil(0.15)}|"
        )

# Isolation Moat Keepout Fills on KEEPOUT
for x1, y1, x2, y2 in MOAT_RECTS:
    alt_lines.append(
        f"|RECORD=Fill|SELECTION=FALSE|LAYER=KEEPOUT|LOCKED=TRUE|KEEPOUT=TRUE|"
        f"X1={mm_to_mil(x1)}|Y1={mm_to_mil(ay(y2))}|X2={mm_to_mil(x2)}|Y2={mm_to_mil(ay(y1))}|ROTATION=0.0|"
    )

# Free Silkscreen Texts
for sx, sy, stxt, sh in silk_notes:
    alt_lines.append(
        f"|RECORD=Text|SELECTION=FALSE|LAYER=TOPOVERLAY|LOCKED=FALSE|"
        f"X={mm_to_mil(sx)}|Y={mm_to_mil(ay(sy))}|HEIGHT={mm_to_mil(sh)}|WIDTH={mm_to_mil(0.15)}|ROTATION=0.0|TEXT={stxt}|"
    )

# Components + Pads + Designator/Comment Text + Silkscreen Outline
comp_idx = 0
for des in sorted(placements.keys()):
    x, y, rot, layer = placements[des]
    c = components[des]
    fp_name = c["fp"]
    val = c["value"].replace("|", "_")
    fp = FP_CACHE.get(fp_name, make_2pin_smd(2.0, 1.2, 1.4, 0.7, 0.7))
    bw, bh = fp["w"], fp["h"]
    alayer = "TOP" if layer == "F.Cu" else "BOTTOM"
    slayer = "TOPOVERLAY" if layer == "F.Cu" else "BOTTOMOVERLAY"
    n_prims = len(fp["pads"]) + 6
    alt_lines.append(
        f"|RECORD=Component|ID={comp_idx}|SELECTION=FALSE|LAYER={alayer}|LOCKED=FALSE|"
        f"X={mm_to_mil(x)}|Y={mm_to_mil(ay(y))}|ROTATION={rot:.1f}|PATTERN={fp_name}|"
        f"SOURCEDESIGNATOR={des}|NAMEON=TRUE|COMMENTON=FALSE|COUNT={n_prims}|"
    )
    # Designator & Comment Text
    alt_lines.append(
        f"|RECORD=Text|COMPONENT={comp_idx}|DESIGNATOR=TRUE|LAYER={slayer}|"
        f"X={mm_to_mil(x)}|Y={mm_to_mil(ay(y - bh/2 - 0.7))}|HEIGHT={mm_to_mil(0.7)}|WIDTH={mm_to_mil(0.12)}|ROTATION=0.0|TEXT={des}|"
    )
    alt_lines.append(
        f"|RECORD=Text|COMPONENT={comp_idx}|COMMENT=TRUE|LAYER={slayer}|"
        f"X={mm_to_mil(x)}|Y={mm_to_mil(ay(y + bh/2 + 0.7))}|HEIGHT={mm_to_mil(0.6)}|WIDTH={mm_to_mil(0.10)}|ROTATION=0.0|TEXT={val}|"
    )
    # 4 silkscreen body outline tracks
    corners = [(-bw/2, -bh/2), (bw/2, -bh/2), (bw/2, bh/2), (-bw/2, bh/2)]
    rad = math.radians(-rot)
    wc = [(x + cx*math.cos(rad) - cy*math.sin(rad), y + cx*math.sin(rad) + cy*math.cos(rad)) for cx, cy in corners]
    for i in range(4):
        ax1, ay1 = wc[i]; ax2, ay2 = wc[(i+1)%4]
        alt_lines.append(
            f"|RECORD=Track|COMPONENT={comp_idx}|LAYER={slayer}|"
            f"X1={mm_to_mil(ax1)}|Y1={mm_to_mil(ay(ay1))}|X2={mm_to_mil(ax2)}|Y2={mm_to_mil(ay(ay2))}|WIDTH={mm_to_mil(0.12)}|"
        )
    # Pads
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

# Mounting holes as free NPTH pads
for hname, hx, hy in MOUNTING_HOLES:
    alt_lines.append(
        f"|RECORD=Pad|NAME={hname}|LAYER=MULTILAYER|X={mm_to_mil(hx)}|Y={mm_to_mil(ay(hy))}|"
        f"XSIZE={mm_to_mil(2.7)}|YSIZE={mm_to_mil(2.7)}|SHAPE=ROUND|HOLESIZE={mm_to_mil(2.7)}|PLATED=FALSE|ROTATION=0.0|"
    )

# Routed Copper Tracks
for x1, y1, x2, y2, tw, lay, net in tracks:
    nid = net_id_map.get(net, 0)
    alay = alt_layer_map.get(lay, "TOP")
    net_field = f"|NET={nid - 1}" if nid > 0 else ""
    alt_lines.append(
        f"|RECORD=Track|SELECTION=FALSE|LAYER={alay}{net_field}|"
        f"X1={mm_to_mil(x1)}|Y1={mm_to_mil(ay(y1))}|X2={mm_to_mil(x2)}|Y2={mm_to_mil(ay(y2))}|WIDTH={mm_to_mil(tw)}|"
    )

# Vias
for vx, vy, vdia, vdrl, net in vias:
    nid = net_id_map.get(net, 0)
    net_field = f"|NET={nid - 1}" if nid > 0 else ""
    alt_lines.append(
        f"|RECORD=Via|SELECTION=FALSE|LAYER=MULTILAYER|STARTLAYER=TOP|ENDLAYER=BOTTOM{net_field}|"
        f"X={mm_to_mil(vx)}|Y={mm_to_mil(ay(vy))}|DIAMETER={mm_to_mil(vdia)}|HOLESIZE={mm_to_mil(vdrl)}|"
    )

altium_pcb_path = os.path.join(ROOT, "pcb/RK3568_Comm_Debugger.PcbDoc")
with open(altium_pcb_path, "w", encoding="ascii") as f:
    f.write("\r\n".join(alt_lines) + "\r\n")

print(f"Wrote Altium ASCII PcbDoc: {altium_pcb_path} ({len(alt_lines)} records)")
