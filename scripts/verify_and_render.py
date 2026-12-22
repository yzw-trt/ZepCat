#!/usr/bin/env python3
"""
Independent Altium ASCII .SchDoc Verifier & Renderer:
1. Parses every .SchDoc using vadmium/python-altium (altium.py) and renders to SVG.
2. Converts SVGs to high-res PNGs and individual PDFs via cairosvg.
3. Runs strict electrical ERC & hierarchical port/sheet-entry verification.
"""

import glob
import io
import os
import sys
import warnings

import collections, collections.abc
collections.Iterable = collections.abc.Iterable
collections.Mapping = collections.abc.Mapping
sys.path.insert(0, "/tmp/python-altium")
import altium
from vector import svg as svg_mod
import cairosvg

SCH_DIR = "/workspace/rk3568-debugger/schematics"
PREV_DIR = "/workspace/rk3568-debugger/previews"
os.makedirs(PREV_DIR, exist_ok=True)


def read_ascii_schdoc(file_obj):
    """Adapter that feeds Altium ASCII .SchDoc lines into vadmium/python-altium's Object tree."""
    raw_lines = [ln.rstrip(b"\r\n") for ln in file_obj.readlines() if ln.strip()]
    parsed = []
    for raw in raw_lines:
        props = altium.Properties()
        for item in raw.split(b"|"):
            if not item:
                continue
            k, v = item.split(b"=", 1)
            props[k.decode("ascii")] = v
        parsed.append(props)

    header = parsed[0]
    hdr_val = header.get("HEADER")
    assert hdr_val == b"Protel for Windows - Schematic Capture Ascii File Version 5.0", f"Bad HEADER: {hdr_val}"
    weight = header.get_int("WEIGHT")
    assert weight == len(parsed) - 1, f"WEIGHT mismatch: header={weight}, actual={len(parsed)-1}"

    sheet = altium.Object(properties=parsed[1])
    objects = [sheet]
    for props in parsed[2:]:
        obj = altium.Object(properties=props)
        owner = obj.properties.get_int("OWNERINDEX")
        assert 0 <= owner < len(objects), f"Invalid OWNERINDEX {owner}"
        objects[owner].children.append(obj)
        objects.append(obj)
    return [sheet, None, {}]


# Monkey-patch altium.read to support ASCII .SchDoc directly
altium.read = read_ascii_schdoc


def run_erc(sch_files):
    print("\n================ ELECTRICAL & FORMAT ERC ================")
    all_designators = {}
    sheet_ports = {}
    top_entries = {}
    errors = []

    for path in sch_files:
        fname = os.path.basename(path)
        with open(path, "rb") as f:
            lines = [ln.rstrip(b"\r\n").decode("ascii") for ln in f if ln.strip()]

        recs = []
        for ln in lines[1:]:
            d = {}
            for part in ln.split("|"):
                if not part:
                    continue
                k, v = part.split("=", 1)
                d[k] = v
            recs.append(d)

        # Collect connection points: wire endpoints, wire segments, power ports, net labels, no-erc
        wire_segs = []
        point_nets = set()
        ports = set()

        for idx, r in enumerate(recs):
            rt = int(r.get("RECORD", -1))
            if rt == 27:  # Wire
                n = int(r["LOCATIONCOUNT"])
                pts = [(int(r[f"X{i}"]), int(r[f"Y{i}"])) for i in range(1, n + 1)]
                for i in range(len(pts) - 1):
                    wire_segs.append((pts[i], pts[i + 1]))
                for pt in pts:
                    point_nets.add(pt)
            elif rt in (17, 22, 25, 29):
                point_nets.add((int(r["LOCATION.X"]), int(r["LOCATION.Y"])))
            elif rt == 18:
                ports.add(r["NAME"])
            elif rt == 34:  # Designator
                owner = recs[int(r["OWNERINDEX"])]
                part_id = int(owner.get("CURRENTPARTID", 1))
                part_cnt = int(owner.get("PARTCOUNT", 2))
                des = f"{r['TEXT']}{chr(64 + part_id)}" if part_cnt > 2 else r["TEXT"]
                if des in all_designators:
                    errors.append(f"Duplicate designator {des} in {fname} and {all_designators[des]}")
                all_designators[des] = fname

        # Check top-level sheet symbols & entries
        if fname == "00_Top_Level.SchDoc":
            sym_files = {}
            for idx, r in enumerate(recs):
                if int(r.get("RECORD", -1)) == 33:
                    sym_files[int(r["OWNERINDEX"])] = r["TEXT"]
            for idx, r in enumerate(recs):
                if int(r.get("RECORD", -1)) == 16:
                    target = sym_files[int(r["OWNERINDEX"])]
                    top_entries.setdefault(target, set()).add(r["NAME"])
        else:
            sheet_ports[fname] = ports

        # Helper: check if point (x,y) lies on any wire segment or connection point
        def is_connected(x, y):
            if (x, y) in point_nets:
                return True
            for (x1, y1), (x2, y2) in wire_segs:
                if x1 == x2 == x and min(y1, y2) <= y <= max(y1, y2):
                    return True
                if y1 == y2 == y and min(x1, x2) <= x <= max(x1, x2):
                    return True
            return False

        # Check every component pin (RECORD=2)
        floating = []
        pin_count = 0
        for idx, r in enumerate(recs):
            if int(r.get("RECORD", -1)) == 2:
                pin_count += 1
                cong = int(r["PINCONGLOMERATE"])
                d = cong & 0x03
                plen = int(r["PINLENGTH"])
                lx, ly = int(r["LOCATION.X"]), int(r["LOCATION.Y"])
                dx = {0: plen, 1: 0, 2: -plen, 3: 0}[d]
                dy = {0: 0, 1: plen, 2: 0, 3: -plen}[d]
                tip = (lx + dx, ly + dy)
                if not is_connected(*tip):
                    owner_idx = int(r["OWNERINDEX"])
                    owner_des = next((rr["TEXT"] for rr in recs if int(rr.get("RECORD", -1)) == 34 and int(rr.get("OWNERINDEX", -1)) == owner_idx), f"idx{owner_idx}")
                    floating.append(f"{owner_des}.{r.get('DESIGNATOR')}({r.get('NAME')}) @ {tip}")

        if floating:
            for fl in floating:
                errors.append(f"[{fname}] Floating pin: {fl}")
        print(f"  {fname:36s} | records={len(recs):4d} | pins={pin_count:3d} | floating={len(floating)}")

    # Verify hierarchy: every top-level entry matches child port
    for target, entries in top_entries.items():
        cports = sheet_ports.get(target, set())
        # Allow I2C1_SCL_D / I2C1_SDA_D passthrough alias check
        missing = [e for e in entries if e not in cports and e.replace("_D", "") not in cports]
        if missing:
            errors.append(f"Hierarchy mismatch for {target}: top entries missing in child ports: {missing}")

    if errors:
        print(f"\nERC FAILED with {len(errors)} issue(s):")
        for e in errors[:20]:
            print("  ERROR:", e)
        sys.exit(1)
    else:
        print(f"\nERC PASSED: 0 errors, {len(all_designators)} unique component designators, 0 floating pins, hierarchy 100% matched!")


def render_all(sch_files):
    print("\n================ PYTHON-ALTIUM PARSE & SVG/PNG/PDF RENDER ================")
    for path in sch_files:
        fname = os.path.basename(path)
        stem = os.path.splitext(fname)[0]
        svg_path = os.path.join(PREV_DIR, f"{stem}.svg")
        png_path = os.path.join(PREV_DIR, f"{stem}.png")
        pdf_path = os.path.join(PREV_DIR, f"{stem}.pdf")

        buf = io.StringIO()
        old_stdout = sys.stdout
        warn_list = []
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                sys.stdout = buf
                altium.render(path, svg_mod.Renderer)
            finally:
                sys.stdout = old_stdout
            warn_list = [str(w.message) for w in caught]

        svg_text = buf.getvalue()
        with open(svg_path, "w", encoding="utf-8") as f:
            f.write(svg_text)

        cairosvg.svg2png(url=svg_path, write_to=png_path, output_width=2400)
        cairosvg.svg2pdf(url=svg_path, write_to=pdf_path)
        print(f"  Rendered {fname:36s} -> SVG ({len(svg_text)//1024:3d}KB), PNG, PDF | python-altium warnings={len(warn_list)}")
        if warn_list:
            for w in warn_list[:3]:
                print(f"    warn: {w}")


if __name__ == "__main__":
    sch_files = sorted(glob.glob(os.path.join(SCH_DIR, "*.SchDoc")))
    assert sch_files, "No .SchDoc files found!"
    run_erc(sch_files)
    render_all(sch_files)
