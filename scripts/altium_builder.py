#!/usr/bin/env python3
"""
Altium Designer 15 ASCII .SchDoc Builder
Generates Protel for Windows - Schematic Capture Ascii File Version 5.0 files
compatible with Altium Designer 15+ and verified with vadmium/python-altium.
"""

import hashlib

# Delphi TColor values (0xBBGGRR)
COLOR_NAVY    = 8388608   # #000080 (wires, labels, designators)
COLOR_MAROON  = 128       # #800000 (component outlines, pins)
COLOR_BLACK   = 0         # #000000
COLOR_RED     = 255       # #FF0000 (power ports)
COLOR_GREEN   = 32768     # #008000
COLOR_BLUE    = 16711680  # #0000FF
COLOR_CREAM   = 11599871  # #FFFFB0 (IC fill)
COLOR_YELLOW  = 8454143   # #FFFF80 (port / sheet entry fill)
COLOR_SH_FILL = 12639424  # #C0DCC0 (sheet symbol fill)
COLOR_BG      = 16317695  # #FFFCF8 (sheet background)
COLOR_WHITE   = 16777215  # #FFFFFF
COLOR_NOTE_BG = 15793151  # #FFFFF0 (note box fill)
COLOR_GRAY    = 8421504   # #808080


def make_uid(seed: str) -> str:
    h = hashlib.md5(seed.encode("utf-8")).hexdigest().upper()
    # Altium UNIQUEID is 8 uppercase letters A-Z
    letters = []
    for i in range(8):
        val = int(h[i * 2 : i * 2 + 2], 16) % 26
        letters.append(chr(ord("A") + val))
    return "".join(letters)


def fmt_record(fields: dict) -> str:
    parts = []
    for k, v in fields.items():
        if v is None:
            continue
        if isinstance(v, bool):
            v = "T" if v else "F"
        parts.append(f"{k}={v}")
    return "|" + "|".join(parts)


class SchDoc:
    """Represents one Altium Designer ASCII .SchDoc sheet (A3 Landscape: 1550 x 1110)."""

    def __init__(self, filename: str, title: str, sheet_num: int, total_sheets: int, rev: str = "V1.0"):
        self.filename = filename
        self.title = title
        self.sheet_num = sheet_num
        self.total_sheets = total_sheets
        self.rev = rev
        self.records: list[dict] = []
        self.bom_items: list[dict] = []
        self._uid_counter = 0

        # Index 0: Sheet object (RECORD=31), A3 Landscape (1550 x 1110, 10-mil units)
        self.records.append({
            "RECORD": 31,
            "FONTIDCOUNT": 4,
            "SIZE1": 10, "FONTNAME1": "Times New Roman",
            "SIZE2": 10, "BOLD2": "T", "FONTNAME2": "Times New Roman",
            "SIZE3": 14, "BOLD3": "T", "FONTNAME3": "Arial",
            "SIZE4": 8,  "FONTNAME4": "Arial",
            "USEMBCS": "T",
            "ISBOC": "T",
            "HOTSPOTGRIDON": "T",
            "HOTSPOTGRIDSIZE": 4,
            "SHEETSTYLE": 1,  # A3: 1550 x 1110
            "SYSTEMFONT": 1,
            "BORDERON": "T",
            "TITLEBLOCKON": "T",
            "SHEETNUMBERSPACESIZE": 4,
            "AREACOLOR": COLOR_BG,
            "SNAPGRIDON": "T",
            "SNAPGRIDSIZE": 10,
            "VISIBLEGRIDON": "T",
            "VISIBLEGRIDSIZE": 10,
            "CUSTOMX": 1550,
            "CUSTOMY": 1110,
            "CUSTOMXZONES": 6,
            "CUSTOMYZONES": 4,
            "CUSTOMMARGINWIDTH": 20,
            "WORKSPACEORIENTATION": 0,
            "DISPLAY_UNIT": 4,
            "REFERENCEZONESON": "T",
        })

        # Add sheet title block parameters (owner=0)
        sheet_params = [
            ("Title", title, 1230, 62),
            ("DocumentNumber", f"RK3568-DBG-{sheet_num:02d}", 1230, 42),
            ("Revision", rev, 1450, 42),
            ("SheetNumber", str(sheet_num), 1370, 22),
            ("SheetTotal", str(total_sheets), 1450, 22),
            ("Author", "Hardware Design", 1230, 22),
        ]
        for name, val, px, py in sheet_params:
            self._add({
                "RECORD": 41,
                "OWNERINDEX": 0,
                "OWNERPARTID": -1,
                "LOCATION.X": px,
                "LOCATION.Y": py,
                "COLOR": COLOR_BLACK,
                "FONTID": 4,
                "ISHIDDEN": "T",
                "TEXT": val,
                "NAME": name,
                "READONLYSTATE": 1,
            })

        # Draw clean custom title block banner at bottom-right (visible in both AD15 and SVG)
        self._draw_title_block()

    def _next_uid(self, tag: str) -> str:
        self._uid_counter += 1
        return make_uid(f"{self.filename}:{tag}:{self._uid_counter}")

    def _add(self, rec: dict) -> int:
        idx = len(self.records)
        self.records.append(rec)
        return idx

    def _draw_title_block(self):
        # Bottom-right title box inside A3 border (1120..1530, 20..100)
        self.add_rect(1120, 20, 1530, 100, color=COLOR_BLACK, fill=COLOR_WHITE, solid=True, width=1)
        self.add_polyline([(1120, 72), (1530, 72)], color=COLOR_BLACK, width=1)
        self.add_polyline([(1120, 46), (1530, 46)], color=COLOR_BLACK, width=1)
        self.add_polyline([(1360, 20), (1360, 72)], color=COLOR_BLACK, width=1)
        self.add_label(1130, 80, "RK3568 Portable Comm Debugger", font_id=2, color=COLOR_NAVY)
        self.add_label(1130, 54, self.title, font_id=4, color=COLOR_BLACK)
        self.add_label(1370, 54, f"Rev: {self.rev}", font_id=4, color=COLOR_BLACK)
        self.add_label(1130, 28, f"File: {self.filename}", font_id=4, color=COLOR_GRAY)
        self.add_label(1370, 28, f"Sheet {self.sheet_num} of {self.total_sheets}", font_id=4, color=COLOR_BLACK)

    # ---------- Primitives ----------
    def add_label(self, x: int, y: int, text: str, font_id: int = 1, color: int = COLOR_NAVY, orientation: int = 0):
        return self._add({
            "RECORD": 4,
            "OWNERINDEX": 0,
            "OWNERPARTID": -1,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y),
            "ORIENTATION": orientation,
            "COLOR": color,
            "FONTID": font_id,
            "TEXT": text,
        })

    def add_rect(self, x1: int, y1: int, x2: int, y2: int, color: int = COLOR_MAROON, fill: int = COLOR_CREAM, solid: bool = True, width: int = 1, owner: int = 0, owner_part: int = -1):
        rec = {
            "RECORD": 14,
            "OWNERINDEX": owner,
            "OWNERPARTID": owner_part,
            "LOCATION.X": int(min(x1, x2)),
            "LOCATION.Y": int(min(y1, y2)),
            "CORNER.X": int(max(x1, x2)),
            "CORNER.Y": int(max(y1, y2)),
            "LINEWIDTH": width,
            "COLOR": color,
            "AREACOLOR": fill,
            "ISSOLID": "T" if solid else "F",
        }
        if owner != 0:
            rec["ISNOTACCESIBLE"] = "T"
        return self._add(rec)

    def add_polyline(self, pts: list[tuple[int, int]], color: int = COLOR_MAROON, width: int = 1, owner: int = 0, owner_part: int = -1):
        rec = {
            "RECORD": 6,
            "OWNERINDEX": owner,
            "OWNERPARTID": owner_part,
            "LINEWIDTH": width,
            "COLOR": color,
            "LOCATIONCOUNT": len(pts),
        }
        if owner != 0:
            rec["ISNOTACCESIBLE"] = "T"
        for i, (px, py) in enumerate(pts, 1):
            rec[f"X{i}"] = int(px)
            rec[f"Y{i}"] = int(py)
        return self._add(rec)

    def add_note_box(self, x1: int, y1: int, x2: int, y2: int, title: str, lines: list[str]):
        self.add_rect(x1, y1, x2, y2, color=COLOR_GRAY, fill=COLOR_NOTE_BG, solid=True, width=1)
        self.add_label(x1 + 10, y2 - 18, title, font_id=2, color=COLOR_NAVY)
        cy = y2 - 34
        for ln in lines:
            if cy < y1 + 8:
                break
            self.add_label(x1 + 10, cy, ln, font_id=4, color=COLOR_BLACK)
            cy -= 14

    def add_section_box(self, x1: int, y1: int, x2: int, y2: int, title: str):
        self.add_rect(x1, y1, x2, y2, color=COLOR_GRAY, fill=COLOR_BG, solid=False, width=1)
        self.add_label(x1 + 8, y2 - 18, title, font_id=2, color=COLOR_BLUE)

    def add_wire(self, pts: list[tuple[int, int]], color: int = COLOR_BLUE, width: int = 1):
        rec = {
            "RECORD": 27,
            "OWNERINDEX": 0,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LINEWIDTH": width,
            "COLOR": color,
            "LOCATIONCOUNT": len(pts),
            "UNIQUEID": self._next_uid("W"),
        }
        for i, (px, py) in enumerate(pts, 1):
            rec[f"X{i}"] = int(px)
            rec[f"Y{i}"] = int(py)
        return self._add(rec)

    def add_junction(self, x: int, y: int):
        return self._add({
            "RECORD": 29,
            "OWNERINDEX": 0,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y),
            "COLOR": COLOR_NAVY,
        })

    def add_net_label(self, x: int, y: int, name: str, orientation: int = 0):
        return self._add({
            "RECORD": 25,
            "OWNERINDEX": 0,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y),
            "ORIENTATION": orientation,
            "COLOR": COLOR_RED,
            "FONTID": 4,
            "TEXT": name,
            "UNIQUEID": self._next_uid("NL"),
        })

    def add_power_port(self, x: int, y: int, name: str, style: int = 2, orientation: int = 1):
        """
        style=2: Bar (power rail, points up with orientation=1)
        style=4: Power Ground (points down with orientation=3)
        """
        return self._add({
            "RECORD": 17,
            "OWNERINDEX": 0,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "STYLE": style,
            "SHOWNETNAME": "T",
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y),
            "ORIENTATION": orientation,
            "COLOR": COLOR_RED if style != 4 else COLOR_NAVY,
            "FONTID": 4,
            "TEXT": name,
            "UNIQUEID": self._next_uid("PP"),
        })

    def add_gnd(self, x: int, y: int, name: str = "GND"):
        return self.add_power_port(x, y, name, style=4, orientation=3)

    def add_pwr(self, x: int, y: int, name: str):
        return self.add_power_port(x, y, name, style=2, orientation=1)

    def add_no_erc(self, x: int, y: int):
        return self._add({
            "RECORD": 22,
            "OWNERINDEX": 0,
            "OWNERPARTID": -1,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y),
            "COLOR": COLOR_RED,
            "ISACTIVE": "T",
            "SYMBOL": "Thin Cross",
            "UNIQUEID": self._next_uid("NC"),
        })

    def add_port(self, x: int, y: int, name: str, io_type: int = 3, width: int = 90, align_right: bool = False):
        """
        RECORD=18 Sheet Port.
        Connection point is (x, y) if extending right (style=3), or (x+width, y) if on left edge.
        We standardize:
          - Left-side sheet port: wire connects at (x + width, y), port body is [x, x+width]
          - Right-side sheet port: wire connects at (x, y), port body is [x, x+width]
        """
        return self._add({
            "RECORD": 18,
            "OWNERINDEX": 0,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "STYLE": 3,
            "IOTYPE": io_type,
            "ALIGNMENT": 1 if align_right else 2,
            "WIDTH": width,
            "HEIGHT": 10,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y),
            "COLOR": COLOR_MAROON,
            "AREACOLOR": COLOR_YELLOW,
            "TEXTCOLOR": COLOR_MAROON,
            "FONTID": 4,
            "NAME": name,
            "UNIQUEID": self._next_uid("PT"),
        })

    # ---------- Hierarchical Sheet Symbols (Top-Level) ----------
    def add_sheet_symbol(self, x: int, y_top: int, w: int, h: int, name: str, filename: str, entries: list[tuple[str, int, int, int]]):
        """
        RECORD=15 Sheet Symbol.
        Note: In Altium, RECORD=15 LOCATION.X, LOCATION.Y is TOP-LEFT corner!
        entries: list of (entry_name, side, dist_from_top_10mil, io_type)
          side: 0=Left, 1=Right
          dist_from_top_10mil: in 10-mil units; Altium DISTANCEFROMTOP is in 100-mil (x10) units!
            e.g. dist_from_top_10mil=20 -> DISTANCEFROMTOP=2, y_actual = y_top - 20.
        Returns dict of entry_name -> (conn_x, conn_y).
        """
        sym_idx = self._add({
            "RECORD": 15,
            "OWNERINDEX": 0,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y_top),
            "XSIZE": int(w),
            "YSIZE": int(h),
            "COLOR": COLOR_MAROON,
            "AREACOLOR": COLOR_SH_FILL,
            "ISSOLID": "T",
            "SYMBOLTYPE": "Normal",
            "UNIQUEID": self._next_uid("SS"),
        })
        self._add({
            "RECORD": 32,
            "OWNERINDEX": sym_idx,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y_top + 6),
            "COLOR": COLOR_NAVY,
            "FONTID": 2,
            "TEXT": name,
        })
        self._add({
            "RECORD": 33,
            "OWNERINDEX": sym_idx,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y_top - h - 14),
            "COLOR": COLOR_GRAY,
            "FONTID": 4,
            "TEXT": filename,
        })
        coords = {}
        for ename, side, dist_10mil, io_type in entries:
            assert dist_10mil % 10 == 0, "dist_10mil must be multiple of 10"
            self._add({
                "RECORD": 16,
                "OWNERINDEX": sym_idx,
                "INDEXINSHEET": -1,
                "OWNERPARTID": -1,
                "SIDE": side,
                "DISTANCEFROMTOP": dist_10mil // 10,
                "STYLE": 3,
                "IOTYPE": io_type,
                "COLOR": COLOR_MAROON,
                "AREACOLOR": COLOR_YELLOW,
                "TEXTCOLOR": COLOR_MAROON,
                "TEXTFONTID": 4,
                "TEXTSTYLE": "Full",
                "ARROWKIND": "Block & Triangle",
                "NAME": ename,
            })
            ex = x if side == 0 else x + w
            ey = y_top - dist_10mil
            coords[ename] = (ex, ey)
        return coords

    # ---------- Components ----------
    def _add_component_base(
        self,
        designator: str,
        value: str,
        lib_ref: str,
        footprint: str,
        x: int,
        y: int,
        des_pos: tuple[int, int],
        val_pos: tuple[int, int],
        part_count: int = 2,
        current_part: int = 1,
        description: str = "",
        bom_record: bool = True,
        mpn: str = "",
    ) -> int:
        comp_idx = self._add({
            "RECORD": 1,
            "OWNERINDEX": 0,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LIBREFERENCE": lib_ref,
            "COMPONENTDESCRIPTION": description or value,
            "PARTCOUNT": part_count,
            "DISPLAYMODECOUNT": 1,
            "DISPLAYMODE": 0,
            "CURRENTPARTID": current_part,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y),
            "ORIENTATION": 0,
            "LIBRARYPATH": "*",
            "SOURCELIBRARYNAME": "RK3568_Debugger.SchLib",
            "TARGETFILENAME": "*",
            "AREACOLOR": COLOR_CREAM,
            "COLOR": COLOR_MAROON,
            "PARTIDLOCKED": "F",
            "DESIGNATORLOCKED": "F",
            "PINSMOVEABLE": "F",
            "DESIGNITEMID": lib_ref,
            "UNIQUEID": self._next_uid(f"C_{designator}"),
        })
        # Designator (RECORD=34)
        self._add({
            "RECORD": 34,
            "OWNERINDEX": comp_idx,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LOCATION.X": int(des_pos[0]),
            "LOCATION.Y": int(des_pos[1]),
            "COLOR": COLOR_NAVY,
            "FONTID": 2,
            "TEXT": designator,
            "NAME": "Designator",
            "READONLYSTATE": 1,
            "UNIQUEID": self._next_uid(f"D_{designator}"),
        })
        # Value / Comment (RECORD=41)
        self._add({
            "RECORD": 41,
            "OWNERINDEX": comp_idx,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LOCATION.X": int(val_pos[0]),
            "LOCATION.Y": int(val_pos[1]),
            "COLOR": COLOR_NAVY,
            "FONTID": 4,
            "TEXT": value,
            "NAME": "Comment",
            "UNIQUEID": self._next_uid(f"V_{designator}"),
        })
        # Hidden Footprint & MPN parameters
        self._add({
            "RECORD": 41,
            "OWNERINDEX": comp_idx,
            "INDEXINSHEET": -1,
            "OWNERPARTID": -1,
            "LOCATION.X": int(val_pos[0]),
            "LOCATION.Y": int(val_pos[1] - 10),
            "COLOR": COLOR_GRAY,
            "FONTID": 4,
            "ISHIDDEN": "T",
            "TEXT": footprint,
            "NAME": "Footprint",
        })
        if mpn:
            self._add({
                "RECORD": 41,
                "OWNERINDEX": comp_idx,
                "INDEXINSHEET": -1,
                "OWNERPARTID": -1,
                "LOCATION.X": int(val_pos[0]),
                "LOCATION.Y": int(val_pos[1] - 20),
                "COLOR": COLOR_GRAY,
                "FONTID": 4,
                "ISHIDDEN": "T",
                "TEXT": mpn,
                "NAME": "MPN",
            })
        if bom_record:
            self.bom_items.append({
                "Designator": designator,
                "Comment": value,
                "MPN": mpn or value,
                "Footprint": footprint,
                "Description": description or value,
                "Sheet": self.filename,
            })
        return comp_idx

    def _add_pin(
        self,
        owner: int,
        x: int,
        y: int,
        pin_num: str,
        pin_name: str,
        direction: int,
        length: int = 20,
        electrical: int = 4,
        show_name: bool = True,
        show_num: bool = True,
        owner_part: int = 1,
    ) -> tuple[int, int]:
        """
        direction: 0=Right (extends +x), 1=Up (+y), 2=Left (-x), 3=Down (-y)
        (x, y) is where pin touches the component body; returned (ex, ey) is the wire connection tip!
        """
        cong = direction & 0x03
        if show_name:
            cong |= 0x08
        if show_num:
            cong |= 0x10
        self._add({
            "RECORD": 2,
            "OWNERINDEX": owner,
            "OWNERPARTID": owner_part,
            "FORMALTYPE": 1,
            "ELECTRICAL": electrical,
            "PINCONGLOMERATE": cong,
            "PINLENGTH": length,
            "LOCATION.X": int(x),
            "LOCATION.Y": int(y),
            "NAME": pin_name,
            "DESIGNATOR": str(pin_num),
        })
        dx = {0: length, 1: 0, 2: -length, 3: 0}[direction]
        dy = {0: 0, 1: length, 2: 0, 3: -length}[direction]
        return (int(x + dx), int(y + dy))

    def add_ic(
        self,
        designator: str,
        value: str,
        footprint: str,
        x: int,
        y_top: int,
        width: int,
        left_pins: list[tuple[str, str]],
        right_pins: list[tuple[str, str]],
        pin_pitch: int = 20,
        pin_len: int = 20,
        description: str = "",
        mpn: str = "",
        bom_record: bool = True,
        current_part: int = 1,
        part_count: int = 2,
    ) -> dict[str, tuple[int, int]]:
        """
        Draws a clean rectangular IC box with pins on left and right sides.
        left_pins / right_pins: list of (pin_num, pin_name). Use ("", "") for a visual spacer gap.
        Returns dict mapping pin_num -> (wire_tip_x, wire_tip_y) AND pin_name -> (wire_tip_x, wire_tip_y).
        """
        n_rows = max(len(left_pins), len(right_pins), 1)
        height = (n_rows + 1) * pin_pitch
        y_bot = y_top - height
        comp_idx = self._add_component_base(
            designator=designator,
            value=value,
            lib_ref=mpn or value,
            footprint=footprint,
            x=x,
            y=y_bot,
            des_pos=(x, y_top + 6),
            val_pos=(x, y_bot - 14),
            part_count=part_count,
            current_part=current_part,
            description=description,
            bom_record=bom_record,
            mpn=mpn or value,
        )
        self.add_rect(x, y_bot, x + width, y_top, color=COLOR_MAROON, fill=COLOR_CREAM, solid=True, width=1, owner=comp_idx, owner_part=current_part)
        tips = {}
        for i, (pnum, pname) in enumerate(left_pins):
            if not pnum:
                continue
            py = y_top - (i + 1) * pin_pitch
            tip = self._add_pin(comp_idx, x, py, pnum, pname, direction=2, length=pin_len, owner_part=current_part)
            tips[str(pnum)] = tip
            tips[pname] = tip
        for i, (pnum, pname) in enumerate(right_pins):
            if not pnum:
                continue
            py = y_top - (i + 1) * pin_pitch
            tip = self._add_pin(comp_idx, x + width, py, pnum, pname, direction=0, length=pin_len, owner_part=current_part)
            tips[str(pnum)] = tip
            tips[pname] = tip
        return tips

    def add_resistor(self, designator: str, value: str, x: int, y: int, vertical: bool = False, footprint: str = "R0402", description: str = "Resistor"):
        """
        Horizontal: pin 1 at (x-20, y), pin 2 at (x+20, y).
        Vertical:   pin 1 at (x, y+20), pin 2 at (x, y-20).
        """
        if vertical:
            comp_idx = self._add_component_base(designator, value, "RES", footprint, x, y, (x + 10, y + 2), (x + 10, y - 10), description=description)
            self.add_rect(x - 5, y - 10, x + 5, y + 10, color=COLOR_MAROON, fill=COLOR_WHITE, solid=True, width=1, owner=comp_idx, owner_part=1)
            p1 = self._add_pin(comp_idx, x, y + 10, "1", "1", direction=1, length=10, show_name=False, show_num=False)
            p2 = self._add_pin(comp_idx, x, y - 10, "2", "2", direction=3, length=10, show_name=False, show_num=False)
        else:
            comp_idx = self._add_component_base(designator, value, "RES", footprint, x, y, (x - 10, y + 8), (x - 10, y - 16), description=description)
            self.add_rect(x - 10, y - 5, x + 10, y + 5, color=COLOR_MAROON, fill=COLOR_WHITE, solid=True, width=1, owner=comp_idx, owner_part=1)
            p1 = self._add_pin(comp_idx, x - 10, y, "1", "1", direction=2, length=10, show_name=False, show_num=False)
            p2 = self._add_pin(comp_idx, x + 10, y, "2", "2", direction=0, length=10, show_name=False, show_num=False)
        return {"1": p1, "2": p2}

    def add_capacitor(self, designator: str, value: str, x: int, y: int, vertical: bool = True, footprint: str = "C0402", description: str = "Capacitor"):
        if vertical:
            comp_idx = self._add_component_base(designator, value, "CAP", footprint, x, y, (x + 10, y + 2), (x + 10, y - 10), description=description)
            self.add_polyline([(x - 8, y + 3), (x + 8, y + 3)], color=COLOR_MAROON, width=2, owner=comp_idx, owner_part=1)
            self.add_polyline([(x - 8, y - 3), (x + 8, y - 3)], color=COLOR_MAROON, width=2, owner=comp_idx, owner_part=1)
            p1 = self._add_pin(comp_idx, x, y + 3, "1", "1", direction=1, length=17, show_name=False, show_num=False)
            p2 = self._add_pin(comp_idx, x, y - 3, "2", "2", direction=3, length=17, show_name=False, show_num=False)
        else:
            comp_idx = self._add_component_base(designator, value, "CAP", footprint, x, y, (x - 10, y + 10), (x - 10, y - 18), description=description)
            self.add_polyline([(x - 3, y - 8), (x - 3, y + 8)], color=COLOR_MAROON, width=2, owner=comp_idx, owner_part=1)
            self.add_polyline([(x + 3, y - 8), (x + 3, y + 8)], color=COLOR_MAROON, width=2, owner=comp_idx, owner_part=1)
            p1 = self._add_pin(comp_idx, x - 3, y, "1", "1", direction=2, length=17, show_name=False, show_num=False)
            p2 = self._add_pin(comp_idx, x + 3, y, "2", "2", direction=0, length=17, show_name=False, show_num=False)
        return {"1": p1, "2": p2}

    def add_inductor(self, designator: str, value: str, x: int, y: int, footprint: str = "IND-4x4", description: str = "Power Inductor"):
        comp_idx = self._add_component_base(designator, value, "IND", footprint, x, y, (x - 14, y + 10), (x - 14, y - 16), description=description)
        self.add_rect(x - 10, y - 5, x + 10, y + 5, color=COLOR_MAROON, fill=COLOR_CREAM, solid=True, width=1, owner=comp_idx, owner_part=1)
        self.add_polyline([(x - 10, y), (x - 5, y + 4), (x, y), (x + 5, y + 4), (x + 10, y)], color=COLOR_MAROON, width=1, owner=comp_idx, owner_part=1)
        p1 = self._add_pin(comp_idx, x - 10, y, "1", "1", direction=2, length=10, show_name=False, show_num=False)
        p2 = self._add_pin(comp_idx, x + 10, y, "2", "2", direction=0, length=10, show_name=False, show_num=False)
        return {"1": p1, "2": p2}

    def add_diode(self, designator: str, value: str, x: int, y: int, vertical: bool = False, footprint: str = "SOD-123", description: str = "Diode", is_led: bool = False):
        lib = "LED" if is_led else "DIODE"
        if vertical:
            comp_idx = self._add_component_base(designator, value, lib, footprint, x, y, (x + 10, y + 2), (x + 10, y - 10), description=description)
            # Anode top (1), Cathode bottom (2)
            self.add_polyline([(x - 7, y + 7), (x + 7, y + 7), (x, y - 5), (x - 7, y + 7)], color=COLOR_MAROON, width=1, owner=comp_idx, owner_part=1)
            self.add_polyline([(x - 7, y - 5), (x + 7, y - 5)], color=COLOR_MAROON, width=2, owner=comp_idx, owner_part=1)
            p1 = self._add_pin(comp_idx, x, y + 7, "1", "A", direction=1, length=13, show_name=False, show_num=False)
            p2 = self._add_pin(comp_idx, x, y - 5, "2", "K", direction=3, length=15, show_name=False, show_num=False)
        else:
            comp_idx = self._add_component_base(designator, value, lib, footprint, x, y, (x - 10, y + 10), (x - 10, y - 18), description=description)
            # Anode left (1), Cathode right (2)
            self.add_polyline([(x - 7, y - 7), (x - 7, y + 7), (x + 5, y), (x - 7, y - 7)], color=COLOR_MAROON, width=1, owner=comp_idx, owner_part=1)
            self.add_polyline([(x + 5, y - 7), (x + 5, y + 7)], color=COLOR_MAROON, width=2, owner=comp_idx, owner_part=1)
            p1 = self._add_pin(comp_idx, x - 7, y, "1", "A", direction=2, length=13, show_name=False, show_num=False)
            p2 = self._add_pin(comp_idx, x + 5, y, "2", "K", direction=0, length=15, show_name=False, show_num=False)
        return {"1": p1, "2": p2}

    def add_crystal(self, designator: str, value: str, x: int, y: int, footprint: str = "SMD-3225-4P", description: str = "Crystal"):
        comp_idx = self._add_component_base(designator, value, "XTAL", footprint, x, y, (x - 14, y + 12), (x - 14, y - 18), description=description)
        self.add_rect(x - 6, y - 8, x + 6, y + 8, color=COLOR_MAROON, fill=COLOR_WHITE, solid=True, width=1, owner=comp_idx, owner_part=1)
        self.add_polyline([(x - 10, y - 6), (x - 10, y + 6)], color=COLOR_MAROON, width=2, owner=comp_idx, owner_part=1)
        self.add_polyline([(x + 10, y - 6), (x + 10, y + 6)], color=COLOR_MAROON, width=2, owner=comp_idx, owner_part=1)
        p1 = self._add_pin(comp_idx, x - 10, y, "1", "X1", direction=2, length=10, show_name=False, show_num=True)
        p2 = self._add_pin(comp_idx, x + 10, y, "3", "X2", direction=0, length=10, show_name=False, show_num=True)
        return {"1": p1, "3": p2}

    def add_switch(self, designator: str, value: str, x: int, y: int, footprint: str = "SW-SMD-4P", description: str = "Tactile Switch"):
        comp_idx = self._add_component_base(designator, value, "SW_PUSH", footprint, x, y, (x - 12, y + 12), (x - 12, y - 16), description=description)
        self.add_polyline([(x - 10, y), (x + 8, y + 8)], color=COLOR_MAROON, width=2, owner=comp_idx, owner_part=1)
        p1 = self._add_pin(comp_idx, x - 10, y, "1", "1", direction=2, length=10, show_name=False, show_num=False)
        p2 = self._add_pin(comp_idx, x + 10, y, "2", "2", direction=0, length=10, show_name=False, show_num=False)
        return {"1": p1, "2": p2}

    def add_connector(
        self,
        designator: str,
        value: str,
        footprint: str,
        x: int,
        y_top: int,
        pins: list[tuple[str, str]],
        pins_on_left: bool = True,
        width: int = 80,
        pin_pitch: int = 20,
        description: str = "",
        mpn: str = "",
    ) -> dict[str, tuple[int, int]]:
        if pins_on_left:
            return self.add_ic(designator, value, footprint, x, y_top, width, pins, [], pin_pitch=pin_pitch, description=description, mpn=mpn)
        else:
            return self.add_ic(designator, value, footprint, x, y_top, width, [], pins, pin_pitch=pin_pitch, description=description, mpn=mpn)

    # ---------- Helpers for clean stub + net label ----------
    def wire_net(self, tip: tuple[int, int], net_name: str, dx: int = 30):
        """Draws a horizontal stub wire from pin tip and places a net label."""
        x1, y1 = tip
        x2 = x1 + dx
        self.add_wire([(x1, y1), (x2, y1)])
        lx = x1 + 16 if dx > 0 else x2 + 2
        self.add_net_label(lx, y1, net_name)
        return (x2, y1)

    def wire_gnd(self, tip: tuple[int, int], dx: int = 0, dy: int = -10, name: str = "GND"):
        x1, y1 = tip
        pts = [(x1, y1)]
        cx, cy = x1, y1
        if dx != 0:
            cx += dx
            pts.append((cx, cy))
        if dy != 0:
            cy += dy
            pts.append((cx, cy))
        if len(pts) > 1:
            self.add_wire(pts)
        self.add_gnd(cx, cy, name=name)

    def wire_pwr(self, tip: tuple[int, int], name: str, dx: int = 0, dy: int = 10):
        x1, y1 = tip
        pts = [(x1, y1)]
        cx, cy = x1, y1
        if dx != 0:
            cx += dx
            pts.append((cx, cy))
        if dy != 0:
            cy += dy
            pts.append((cx, cy))
        if len(pts) > 1:
            self.add_wire(pts)
        self.add_pwr(cx, cy, name)

    # ---------- Export ----------
    def to_ascii(self) -> str:
        header = fmt_record({
            "HEADER": "Protel for Windows - Schematic Capture Ascii File Version 5.0",
            "WEIGHT": len(self.records),
            "MINORVERSION": 2,
            "UNIQUEID": make_uid(f"HDR:{self.filename}"),
        })
        lines = [header]
        for rec in self.records:
            lines.append(fmt_record(rec))
        return "\r\n".join(lines) + "\r\n"

    def save(self, path: str):
        with open(path, "w", encoding="ascii", errors="replace", newline="") as f:
            f.write(self.to_ascii())
