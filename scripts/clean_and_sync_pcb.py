#!/usr/bin/env python3
"""
Clean DRC warnings on kicad/RK3568_Comm_Debugger.kicad_pcb (18 dangling vias,
13 same-net close via pairs < 0.30 mm), re-fill zones, run KiCad 9 DRC, and
export a 100% synchronized Altium Designer 15 ASCII .PcbDoc with all 8 copper
layers as positive signal layers (TopLayer, MidLayer1..MidLayer6, BottomLayer)
carrying explicit RECORD=Polygon copper pours for every inner-layer plane split.

Reads ALL board geometry (footprints, pads, nets, tracks, vias, zones, keepouts)
directly from the verified KiCad PCB — never imports generate_pcb.py.
"""
import json
import math
import os
import re
import subprocess
import sys
import uuid
from collections import Counter

import pcbnew

ROOT = "/workspace/rk3568-debugger"
KICAD_PCB = os.path.join(ROOT, "kicad/RK3568_Comm_Debugger.kicad_pcb")
ALT_PCB = os.path.join(ROOT, "pcb/RK3568_Comm_Debugger.PcbDoc")
DRC_JSON = os.path.join(ROOT, "pcb/drc_report.json")

BOARD_W = 136.0
BOARD_H = 68.0


def clean_kicad_pcb(path):
    with open(path) as f:
        txt = f.read()

    net_id_to_name = {}
    net_name_to_id = {}
    for m in re.finditer(r'\(net (\d+) "([^"]*)"\)', txt):
        nid, nname = int(m.group(1)), m.group(2)
        net_id_to_name[nid] = nname
        net_name_to_id[nname] = nid

    via_pat = re.compile(r'\t\(via\s*\n(?:.*?\n)*?\t\)\n')
    seg_pat = re.compile(r'\t\(segment\s*\n(?:.*?\n)*?\t\)\n')

    vias = list(via_pat.finditer(txt))
    segs = list(seg_pat.finditer(txt))

    def parse_via(s):
        at = re.search(r'\(at ([0-9.-]+) ([0-9.-]+)\)', s)
        net = re.search(r'\(net (\d+)\)', s)
        return float(at.group(1)), float(at.group(2)), net_id_to_name.get(int(net.group(1)), "")

    def parse_seg(s):
        st = re.search(r'\(start ([0-9.-]+) ([0-9.-]+)\)', s)
        en = re.search(r'\(end ([0-9.-]+) ([0-9.-]+)\)', s)
        ly = re.search(r'\(layer "([^"]+)"\)', s)
        net = re.search(r'\(net (\d+)\)', s)
        return (
            float(st.group(1)), float(st.group(2)),
            float(en.group(1)), float(en.group(2)),
            ly.group(1), net_id_to_name.get(int(net.group(1)), ""),
        )

    remove_spans = []

    def mark_via(vx, vy, net):
        for m in vias:
            x, y, n = parse_via(m.group(0))
            if n == net and math.hypot(x - vx, y - vy) < 0.02:
                remove_spans.append(m.span())
                return True
        return False

    def mark_seg(x1, y1, x2, y2, lay, net):
        for m in segs:
            sx, sy, ex, ey, l, n = parse_seg(m.group(0))
            if l == lay and n == net and (
                (math.hypot(sx - x1, sy - y1) < 0.02 and math.hypot(ex - x2, ey - y2) < 0.02) or
                (math.hypot(sx - x2, sy - y2) < 0.02 and math.hypot(ex - x1, ey - y1) < 0.02)
            ):
                remove_spans.append(m.span())
                return True
        return False

    # 1. Remove 18 dangling vias (F.Cu-only BGA dogbone vias)
    single_pad_dangling = [
        (63.55, 35.15, "DDR_DQ_A[0:15]"),
        (66.80, 36.45, "DDR_RZQ"),
        (67.45, 40.35, "DDR_VREFOUT"),
        (50.40, 33.85, "DDR_ZQ0"),
        (53.60, 33.85, "DDR_ZQ1"),
        (76.55, 47.50, "LCD_BL_EN"),
        (48.00, 34.50, "LPDDR4_DQ0_A"),
        (66.80, 35.15, "LPDDR4_ODT1_CA_A"),
        (67.45, 35.15, "LPDDR4_ODT1_CA_B"),
    ]
    multi_pad_dangling = [
        (64.85, 35.15, "LPDDR4_CKE1_A"),
        (63.55, 31.90, "LPDDR4_CS0n_A"),
        (66.15, 38.40, "LPDDR4_DQ11_A"),
        (62.90, 33.85, "LPDDR4_DQ3_A"),
        (62.90, 35.80, "LPDDR4_DQS0P_A"),
        (62.90, 33.20, "LPDDR4_ODT0_CA_A"),
        (67.45, 31.90, "LPDDR4_ODT0_CA_B"),
        (70.70, 50.10, "MIPI_DSI_D3P"),
        (75.90, 39.05, "VCC_0V9"),
    ]

    rem_d = 0
    for vx, vy, net in single_pad_dangling:
        if mark_via(vx, vy, net):
            rem_d += 1
            for m in segs:
                sx, sy, ex, ey, l, n = parse_seg(m.group(0))
                if n == net and (math.hypot(sx - vx, sy - vy) < 0.03 or math.hypot(ex - vx, ey - vy) < 0.03):
                    remove_spans.append(m.span())

    for vx, vy, net in multi_pad_dangling:
        if mark_via(vx, vy, net):
            rem_d += 1

    # 2. Merge 13 same-net close via pairs (< 0.30 mm center distance, incl. all 7 pairs at 0.20 mm)
    merges = [
        ("EMMC_RSTn", (92.20, 42.50), [(92.20, 42.50, 92.00, 42.50, "In2.Cu")], [(92.20, 42.50, 92.00, 42.50, "In5.Cu", 0.10)]),
        ("N_05_1", (62.20, 16.60), [(62.20, 16.80, 62.20, 16.60, "F.Cu")], [(62.20, 16.60, 62.20, 16.80, "B.Cu", 0.15)]),
        ("N_05_2", (57.10, 17.10), [(57.10, 17.10, 57.10, 16.80, "F.Cu")], [(57.10, 16.90, 57.10, 17.10, "B.Cu", 0.15)]),
        ("N_05_4", (92.20, 16.60), [(92.20, 16.80, 92.20, 16.60, "F.Cu")], [(92.20, 16.60, 92.20, 16.80, "B.Cu", 0.15)]),
        ("N_05_5", (87.10, 17.10), [(87.10, 17.10, 87.10, 16.80, "F.Cu")], [(87.10, 16.90, 87.10, 17.10, "B.Cu", 0.15)]),
        ("USB_HOST_EN", (111.20, 24.50), [(111.20, 24.50, 111.00, 24.50, "F.Cu")], [(111.20, 24.50, 111.00, 24.50, "In5.Cu", 0.10)]),
        ("VSYS", (35.40, 51.90), [(37.15, 51.90, 35.40, 51.90, "B.Cu")], [(37.15, 51.90, 35.60, 51.90, "B.Cu", 0.15), (35.40, 51.90, 35.60, 51.90, "In5.Cu", 0.15)]),
        ("LCD_BL_PWM", (21.20, 29.80), [(21.20, 29.80, 20.95, 29.80, "F.Cu")], [(21.20, 29.80, 20.95, 29.80, "In5.Cu", 0.10)]),
        ("MDI1_N", (29.20, 12.80), [(29.20, 12.80, 29.45, 12.80, "F.Cu")], [(29.20, 12.80, 29.45, 12.80, "In5.Cu", 0.10)]),
        ("VCC3V3_SYS", (41.50, 20.50), [(41.50, 20.50, 41.75, 20.50, "F.Cu")], [(41.50, 20.50, 41.75, 20.50, "In5.Cu", 0.15)]),
        ("VCC_1V8", (77.60, 40.30), [(77.60, 40.30, 77.85, 40.30, "In2.Cu"), (77.85, 40.30, 77.85, 40.35, "In2.Cu")], [(77.60, 40.30, 77.85, 40.35, "In5.Cu", 0.12)]),
        ("VDD_LOGIC", (70.90, 39.90), [
            (70.90, 39.75, 70.90, 39.90, "F.Cu"),
            (70.75, 39.75, 70.90, 39.75, "F.Cu"),
            (70.75, 39.70, 70.75, 39.75, "F.Cu"),
            (70.70, 39.70, 70.75, 39.70, "F.Cu"),
        ], [(70.90, 39.90, 70.70, 39.70, "B.Cu", 0.12)]),
        ("RGMII_RXD1", (79.40, 36.30), [(79.15, 36.30, 79.15, 36.45, "In2.Cu"), (79.40, 36.30, 79.15, 36.30, "In2.Cu")], [(79.40, 36.30, 79.15, 36.45, "In5.Cu", 0.10)]),
    ]

    new_segs_txt = []
    merged = 0
    for net, (vx, vy), rsegs, asegs in merges:
        if mark_via(vx, vy, net):
            merged += 1
            for x1, y1, x2, y2, lay in rsegs:
                mark_seg(x1, y1, x2, y2, lay, net)
            nid = net_name_to_id[net]
            for x1, y1, x2, y2, lay, w in asegs:
                new_segs_txt.append(
                    f'\t(segment\n\t\t(start {x1:.3f} {y1:.3f})\n\t\t(end {x2:.3f} {y2:.3f})\n'
                    f'\t\t(width {w:.3f})\n\t\t(layer "{lay}")\n\t\t(net {nid})\n'
                    f'\t\t(uuid "{uuid.uuid4()}")\n\t)\n'
                )

    print(f"KiCad cleanup: removed {rem_d} dangling vias, merged {merged} close via pairs")

    if remove_spans or new_segs_txt:
        remove_spans = sorted(set(remove_spans))
        out = []
        pos = 0
        for s, e in remove_spans:
            if s >= pos:
                out.append(txt[pos:s])
                pos = e
        out.append(txt[pos:])
        new_txt = "".join(out)
        idx = new_txt.rfind(")")
        new_txt = new_txt[:idx] + "".join(new_segs_txt) + new_txt[idx:]
        with open(path, "w") as f:
            f.write(new_txt)

    board = pcbnew.LoadBoard(path)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    board.Save(path)
    return board


def export_altium_from_kicad(board, out_path):
    """Export synchronized Altium Designer 15 ASCII .PcbDoc directly from KiCad board.

    Uses an 8-layer positive stackup (TopLayer, MidLayer1..MidLayer6, BottomLayer)
    so that every inner-layer copper pour / plane split is natively represented as
    RECORD=Polygon on its corresponding MidLayer.
    """
    to_mm = pcbnew.ToMM

    def mm_to_mil(v):
        return f"{v / 0.0254:.4f}mil"

    def ay(y_kicad):
        return BOARD_H - y_kicad

    kicad_lid_to_alt = {
        pcbnew.F_Cu:   "TOP",
        pcbnew.In1_Cu: "MID1",   # GND1 (GND + GND_ISO1 + GND_ISO2 polygons)
        pcbnew.In2_Cu: "MID2",   # SIG1_DDR signal routing
        pcbnew.In3_Cu: "MID3",   # PWR1 (VCC3V3_SYS polygon)
        pcbnew.In4_Cu: "MID4",   # PWR2_DDR (VCC_DDR + VCC_1V8 polygons)
        pcbnew.In5_Cu: "MID5",   # SIG2 signal routing
        pcbnew.In6_Cu: "MID6",   # GND2 (GND + GND_ISO1 + GND_ISO2 polygons)
        pcbnew.B_Cu:   "BOTTOM",
    }

    nets_by_code = {}
    for code, netinfo in board.GetNetsByNetcode().items():
        if code > 0:
            nets_by_code[code] = netinfo.GetNetname()
    sorted_codes = sorted(nets_by_code.keys())
    code_to_alt_id = {code: idx for idx, code in enumerate(sorted_codes)}

    alt_lines = []
    board_rec = [
        "RECORD=Board", "FILENAME=RK3568_Comm_Debugger.PcbDoc", "KIND=Protel_Advanced_PCB",
        "VERSION=5.00", "DATE=22/12/2026", "TIME=17:50:00",
        "ORIGINX=0mil", "ORIGINY=0mil",
        f"SHEETWIDTH={mm_to_mil(BOARD_W)}", f"SHEETHEIGHT={mm_to_mil(BOARD_H)}",
        "DISPLAYUNIT=0", "V6_MASTERSTACKSTYLE=0",
    ]
    _stack_links = {
        1: (0, 2),
        2: (1, 3),
        3: (2, 4),
        4: (3, 5),
        5: (4, 6),
        6: (5, 7),
        7: (6, 32),
        32: (7, 0),
    }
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
        board_rec.extend([
            f"LAYER{_lid}NAME={_lname}",
            f"LAYER{_lid}PREV={_prev}",
            f"LAYER{_lid}NEXT={_nxt}",
            f"LAYER{_lid}MECHENABLED={_mech}",
            f"LAYER{_lid}COPTHICK={_thick}",
        ])
    alt_lines.append("|" + "|".join(board_rec) + "|")

    # Nets
    for code in sorted_codes:
        alt_id = code_to_alt_id[code]
        nname = nets_by_code[code]
        alt_lines.append(f"|RECORD=Net|ID={alt_id}|NAME={nname}|SELECTION=FALSE|LAYER=UNKNOWN|LOCKED=FALSE|")

    # Rules
    alt_lines.append("|RECORD=Rule|RULEKIND=Clearance|NAME=Clearance_Default|GAP=3.5433mil|ENABLED=TRUE|PRIORITY=2|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|")
    alt_lines.append("|RECORD=Rule|RULEKIND=Width|NAME=Width_Default|MINLIMIT=3.5433mil|PREFEREDWIDTH=4.7244mil|MAXLIMIT=39.37mil|ENABLED=TRUE|PRIORITY=1|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|")
    alt_lines.append("|RECORD=Rule|RULEKIND=Clearance|NAME=Clearance_RS485_ISO_4mm|GAP=157.4803mil|ENABLED=TRUE|PRIORITY=1|SCOPE1EXPRESSION=InNet('GND_ISO1') OR InNet('GND_ISO2')|SCOPE2EXPRESSION=InNet('GND') OR InNet('VCC3V3_SYS') OR InNet('VCC_DDR') OR InNet('VCC_1V8')|")
    alt_lines.append("|RECORD=Rule|RULEKIND=PolygonConnect|NAME=PolygonConnect_Default|CONNECTSTYLE=Relief|RELIEFCONDUCTORWIDTH=9.8425mil|RELIEFENTRIES=4|RELIEFAIRGAP=7.0866mil|ENABLED=TRUE|PRIORITY=1|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|")

    # Board outline
    outline_pts = [(0.0, 0.0), (BOARD_W, 0.0), (BOARD_W, BOARD_H), (0.0, BOARD_H)]
    for i in range(4):
        x1, y1 = outline_pts[i]
        x2, y2 = outline_pts[(i + 1) % 4]
        for lay in ("MECHANICAL1", "KEEPOUT"):
            alt_lines.append(
                f"|RECORD=Track|SELECTION=FALSE|LAYER={lay}|LOCKED=TRUE|"
                f"X1={mm_to_mil(x1)}|Y1={mm_to_mil(ay(y1))}|"
                f"X2={mm_to_mil(x2)}|Y2={mm_to_mil(ay(y2))}|WIDTH={mm_to_mil(0.15)}|"
            )

    # Isolation moat keepouts directly from KiCad rule-area zones
    for z in board.Zones():
        if not z.GetIsRuleArea():
            continue
        poly = z.Outline().Outline(0)
        xs = [to_mm(poly.CPoint(i).x) for i in range(poly.PointCount())]
        ys = [to_mm(poly.CPoint(i).y) for i in range(poly.PointCount())]
        x1, x2 = min(xs), max(xs)
        y1, y2 = min(ys), max(ys)
        alt_lines.append(
            f"|RECORD=Fill|SELECTION=FALSE|LAYER=KEEPOUT|LOCKED=TRUE|KEEPOUT=TRUE|"
            f"X1={mm_to_mil(x1)}|Y1={mm_to_mil(ay(y2))}|"
            f"X2={mm_to_mil(x2)}|Y2={mm_to_mil(ay(y1))}|ROTATION=0.0|"
        )

    # Silkscreen notes
    silk_notes = [
        (4.0, 1.8, "RK3568 Comm Debugger V1.1-ROUTED (8L)", 1.0),
        (59.0, 21.0, "ISO1 2.5kVrms >=4mm", 0.9),
        (89.0, 21.0, "ISO2 2.5kVrms >=4mm", 0.9),
        (10.0, 25.0, "J3: MIPI 40P [PLACEHOLDER]", 0.8),
    ]
    for sx, sy, stxt, sh in silk_notes:
        alt_lines.append(
            f"|RECORD=Text|SELECTION=FALSE|LAYER=TOPOVERLAY|LOCKED=FALSE|"
            f"X={mm_to_mil(sx)}|Y={mm_to_mil(ay(sy))}|HEIGHT={mm_to_mil(sh)}|"
            f"WIDTH={mm_to_mil(0.15)}|ROTATION=0.0|TEXT={stxt}|"
        )

    # Inner-layer copper pours (RECORD=Polygon) directly from KiCad copper zones
    copper_zones = [z for z in board.Zones() if not z.GetIsRuleArea()]
    copper_zones.sort(key=lambda z: (z.GetLayer(), -z.GetAssignedPriority(), z.GetNetname()))

    poly_id = 0
    for z in copper_zones:
        lid = z.GetLayer()
        alay = kicad_lid_to_alt.get(lid)
        if not alay:
            continue
        net_code = z.GetNetCode()
        net_name = z.GetNetname()
        alt_net = code_to_alt_id.get(net_code)
        outline = z.Outline()
        if outline.OutlineCount() == 0:
            continue
        poly = outline.Outline(0)
        pts = [(to_mm(poly.CPoint(i).x), to_mm(poly.CPoint(i).y)) for i in range(poly.PointCount())]
        if not pts:
            continue
        ring = pts + [pts[0]]
        verts = []
        for vi, (px, py) in enumerate(ring):
            verts.extend([
                f"KIND{vi}=0",
                f"VX{vi}={mm_to_mil(px)}",
                f"VY{vi}={mm_to_mil(ay(py))}",
                f"CX{vi}=0mil",
                f"CY{vi}=0mil",
                f"SA{vi}=0",
                f"EA{vi}=0",
                f"R{vi}=0",
            ])
        net_field = f"|NET={alt_net}" if alt_net is not None else ""
        pname = f"POLY_{alay}_{net_name}"
        alt_lines.append(
            f"|RECORD=Polygon|ID={poly_id}|SELECTION=FALSE|LAYER={alay}|LOCKED=FALSE|"
            f"POLYGONOUTLINE=FALSE|USERROUTED=TRUE|UNIONINDEX=0|PRIMITIVELOCK=TRUE|"
            f"POLYGONTYPE=Polygon|POUROVER=SAME|REMOVEDEAD=TRUE|GRIDSIZE=20mil|"
            f"TRACKWIDTH=7.874mil|HATCHSTYLE=Solid|USEOCTAGONS=FALSE|MINPRIMLENGTH=3mil|"
            f"POURINDEX={poly_id}|IGNOREVIOLATIONS=FALSE|POURMODE=Solid|"
            f"NAME={pname}{net_field}|" + "|".join(verts) + "|"
        )
        poly_id += 1

    # Components & Pads directly from KiCad footprints
    fps = sorted(board.GetFootprints(), key=lambda fp: fp.GetReference())
    comp_idx = 0
    for fp in fps:
        des = fp.GetReference()
        val = fp.GetValue().replace("|", "_")
        fp_name = str(fp.GetFPID().GetLibItemName())
        pos = fp.GetPosition()
        x, y = to_mm(pos.x), to_mm(pos.y)
        rot = fp.GetOrientationDegrees()
        is_bottom = (fp.GetLayer() == pcbnew.B_Cu)
        alayer = "BOTTOM" if is_bottom else "TOP"
        slayer = "BOTTOMOVERLAY" if is_bottom else "TOPOVERLAY"

        # Separate mounting holes / fiducials as free pads or components (keep MountingHole/Fiducial consistent)
        if des.startswith("MH") or des.startswith("FID"):
            for p in fp.Pads():
                ppos = p.GetPosition()
                px, py = to_mm(ppos.x), to_mm(ppos.y)
                psz = p.GetSize()
                pw, ph = to_mm(psz.x), to_mm(psz.y)
                pdrill = to_mm(p.GetDrillSize().x)
                is_th = (p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD)
                plated = "FALSE" if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH else "TRUE"
                pad_layer = "MULTILAYER" if is_th else alayer
                alt_lines.append(
                    f"|RECORD=Pad|NAME={des}|LAYER={pad_layer}|X={mm_to_mil(px)}|Y={mm_to_mil(ay(py))}|"
                    f"XSIZE={mm_to_mil(pw)}|YSIZE={mm_to_mil(ph)}|SHAPE=ROUND|HOLESIZE={mm_to_mil(pdrill)}|PLATED={plated}|ROTATION=0.0|"
                )
            continue

        pads = list(fp.Pads())
        n_prims = len(pads) + 2
        alt_lines.append(
            f"|RECORD=Component|ID={comp_idx}|SELECTION=FALSE|LAYER={alayer}|LOCKED=FALSE|"
            f"X={mm_to_mil(x)}|Y={mm_to_mil(ay(y))}|ROTATION={rot:.1f}|PATTERN={fp_name}|"
            f"SOURCEDESIGNATOR={des}|NAMEON=TRUE|COMMENTON=FALSE|COUNT={n_prims}|"
        )
        alt_lines.append(
            f"|RECORD=Text|COMPONENT={comp_idx}|DESIGNATOR=TRUE|LAYER={slayer}|"
            f"X={mm_to_mil(x)}|Y={mm_to_mil(ay(y))}|HEIGHT={mm_to_mil(0.8)}|"
            f"WIDTH={mm_to_mil(0.15)}|ROTATION=0.0|TEXT={des}|"
        )
        alt_lines.append(
            f"|RECORD=Text|COMPONENT={comp_idx}|COMMENT=TRUE|LAYER={slayer}|"
            f"X={mm_to_mil(x)}|Y={mm_to_mil(ay(y + 1.5))}|HEIGHT={mm_to_mil(0.8)}|"
            f"WIDTH={mm_to_mil(0.15)}|ROTATION=0.0|TEXT={val}|"
        )
        for p in pads:
            ppos = p.GetPosition()
            wx, wy = to_mm(ppos.x), to_mm(ppos.y)
            psz = p.GetSize()
            pw, ph = to_mm(psz.x), to_mm(psz.y)
            pdrill = to_mm(p.GetDrillSize().x)
            prot = p.GetOrientationDegrees()
            is_th = (p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD)
            plated = "FALSE" if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH else "TRUE"
            pad_layer = "MULTILAYER" if is_th else alayer
            ps = p.GetShape()
            if ps == pcbnew.PAD_SHAPE_CIRCLE:
                shape_str = "ROUND"
            elif ps == pcbnew.PAD_SHAPE_OVAL:
                shape_str = "OCTAGONAL"
            else:
                shape_str = "RECTANGLE"
            ncode = p.GetNetCode()
            alt_net = code_to_alt_id.get(ncode)
            net_field = f"|NET={alt_net}" if alt_net is not None else ""
            alt_lines.append(
                f"|RECORD=Pad|COMPONENT={comp_idx}|NAME={p.GetNumber()}|LAYER={pad_layer}{net_field}|"
                f"X={mm_to_mil(wx)}|Y={mm_to_mil(ay(wy))}|XSIZE={mm_to_mil(pw)}|YSIZE={mm_to_mil(ph)}|"
                f"SHAPE={shape_str}|HOLESIZE={mm_to_mil(pdrill)}|PLATED={plated}|ROTATION={prot:.1f}|"
            )
        comp_idx += 1

    # Tracks & Vias directly from verified KiCad board
    n_tracks = 0
    n_vias = 0
    for item in board.GetTracks():
        ncode = item.GetNetCode()
        alt_net = code_to_alt_id.get(ncode)
        net_field = f"|NET={alt_net}" if alt_net is not None else ""
        if isinstance(item, pcbnew.PCB_VIA):
            pos = item.GetPosition()
            vx, vy = to_mm(pos.x), to_mm(pos.y)
            vdia = to_mm(item.GetWidth(pcbnew.F_Cu))
            vdrl = to_mm(item.GetDrillValue())
            alt_lines.append(
                f"|RECORD=Via|SELECTION=FALSE|LAYER=MULTILAYER|STARTLAYER=TOP|ENDLAYER=BOTTOM{net_field}|"
                f"X={mm_to_mil(vx)}|Y={mm_to_mil(ay(vy))}|DIAMETER={mm_to_mil(vdia)}|HOLESIZE={mm_to_mil(vdrl)}|"
            )
            n_vias += 1
        else:
            s, e = item.GetStart(), item.GetEnd()
            x1, y1, x2, y2 = to_mm(s.x), to_mm(s.y), to_mm(e.x), to_mm(e.y)
            tw = to_mm(item.GetWidth())
            alay = kicad_lid_to_alt.get(item.GetLayer(), "TOP")
            alt_lines.append(
                f"|RECORD=Track|SELECTION=FALSE|LAYER={alay}{net_field}|"
                f"X1={mm_to_mil(x1)}|Y1={mm_to_mil(ay(y1))}|"
                f"X2={mm_to_mil(x2)}|Y2={mm_to_mil(ay(y2))}|WIDTH={mm_to_mil(tw)}|"
            )
            n_tracks += 1

    with open(out_path, "w", encoding="ascii") as f:
        f.write("\r\n".join(alt_lines) + "\r\n")
    print(f"Wrote Altium ASCII PcbDoc: {out_path} ({len(alt_lines)} records, {comp_idx} comps, {poly_id} polygons, {n_tracks} tracks, {n_vias} vias)")


def verify_with_protel2kicad(alt_path, board):
    sys.path.insert(0, "/tmp")
    import protel_pcb

    with open(alt_path, "rb") as f:
        pcb = protel_pcb.Board.from_protel_ascii(alt_path, f)

    print("\n=== protel2kicad Verification ===")
    print(f"Stack ({pcb.layers.num_copper_layers} copper layers): {[(l['protel'], l['kicad'], l['type']) for l in pcb.layers.stack]}")
    print(f"Components: {len(pcb.fps)}, Nets: {len(pcb.nets)}, Tracks: {len(pcb.tracks)}, Vias: {len(pcb.vias)}, Polygons: {len(pcb.polygons)}")

    track_layers = Counter(t["LAYER"] for t in pcb.tracks)
    print(f"Tracks by Altium layer: {dict(track_layers)}")

    to_mm = pcbnew.ToMM
    kicad_zones = []
    lid_to_alt = {
        pcbnew.In1_Cu: "MID1", pcbnew.In3_Cu: "MID3",
        pcbnew.In4_Cu: "MID4", pcbnew.In6_Cu: "MID6",
    }
    for z in board.Zones():
        if z.GetIsRuleArea():
            continue
        poly = z.Outline().Outline(0)
        pts = [(round(to_mm(poly.CPoint(i).x), 3), round(to_mm(poly.CPoint(i).y), 3)) for i in range(poly.PointCount())]
        kicad_zones.append((lid_to_alt[z.GetLayer()], z.GetNetname(), pts))

    parsed_polys = []
    for pid, p in sorted(pcb.polygons.items()):
        nid = int(p["NET"])
        netname = pcb.nets[nid + 1]["NAME"]
        lay = p["LAYER"]
        pts = []
        i = 0
        while f"VX{i}" in p and f"VY{i}" in p:
            xm = float(p[f"VX{i}"].replace("mil", "")) * 0.0254
            ym = BOARD_H - float(p[f"VY{i}"].replace("mil", "")) * 0.0254
            pts.append((round(xm, 3), round(ym, 3)))
            i += 1
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts = pts[:-1]
        parsed_polys.append((lay, netname, pts))
        print(f"  Polygon ID={pid}: LAYER={lay:4s} NET={netname:12s} NAME={p.get('NAME')} vertices={len(pts)} bbox=({min(x for x,_ in pts):.2f}..{max(x for x,_ in pts):.2f}, {min(y for _,y in pts):.2f}..{max(y for _,y in pts):.2f})")

    assert len(parsed_polys) == len(kicad_zones), f"Polygon count mismatch: {len(parsed_polys)} vs {len(kicad_zones)}"
    for lay, netname, pts in kicad_zones:
        matched = False
        for play, pnet, ppts in parsed_polys:
            if play == lay and pnet == netname and len(ppts) == len(pts):
                max_err = max(math.hypot(a[0]-b[0], a[1]-b[1]) for a, b in zip(pts, ppts))
                if max_err < 0.01:
                    matched = True
                    break
        assert matched, f"KiCad zone ({lay}, {netname}) did not match any parsed Altium polygon!"
    print("ALL 9 Altium RECORD=Polygon copper pours match KiCad zones 1:1 (< 0.01 mm error)!")


def main():
    board = clean_kicad_pcb(KICAD_PCB)

    subprocess.run([
        "kicad-cli", "pcb", "drc",
        "--format", "json",
        "--output", DRC_JSON,
        "--severity-all",
        KICAD_PCB,
    ], check=False)

    with open(DRC_JSON) as f:
        drc = json.load(f)
    unconn = len(drc.get("unconnected_items", []))
    counts = Counter((v["type"], v["severity"]) for v in drc.get("violations", []))
    errors = sum(v for (t, s), v in counts.items() if s == "error")
    print(f"\n=== KiCad 9 DRC Result ===")
    print(f"Unconnected: {unconn}, Errors: {errors}")
    for k, v in counts.most_common():
        print(f"  {k}: {v}")
    assert unconn == 0, f"Expected 0 unconnected, got {unconn}"
    assert errors == 0, f"Expected 0 errors, got {errors}"

    export_altium_from_kicad(board, ALT_PCB)
    verify_with_protel2kicad(ALT_PCB, board)


if __name__ == "__main__":
    main()
