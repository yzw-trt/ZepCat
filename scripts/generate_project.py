#!/usr/bin/env python3
"""
Generates the complete RK3568 Portable Communication Debugger Altium Designer 15
ASCII Schematic Project (.PrjPcb + 7x .SchDoc) and synchronized BOM (.csv).
"""

import csv
import os
from collections import defaultdict
from altium_builder import SchDoc, COLOR_MAROON, COLOR_GRAY, COLOR_BLUE, COLOR_RED, COLOR_NAVY

OUT_DIR = "/workspace/rk3568-debugger"
SCH_DIR = os.path.join(OUT_DIR, "schematics")
os.makedirs(SCH_DIR, exist_ok=True)


# ==============================================================================
# SHEET 0: Top-Level Hierarchical Architecture
# ==============================================================================
def build_sheet0() -> SchDoc:
    s = SchDoc("00_Top_Level.SchDoc", "Top-Level System Architecture", 1, 7)

    # S1: Power / Battery / Charging
    s1 = s.add_sheet_symbol(
        80, 1010, 320, 330,
        "POWER_BATTERY_CHARGING", "01_Power_Battery_Charging.SchDoc",
        [
            ("I2C0_SCL",     1, 40, 3),
            ("I2C0_SDA",     1, 70, 3),
            ("I2C1_SCL",     1, 100, 3),
            ("I2C1_SDA",     1, 130, 3),
            ("NPOR",         1, 160, 1),
            ("CLK32K_IN",    1, 190, 1),
            ("PMIC_INT",     1, 220, 1),
            ("PMIC_SLEEP",   1, 250, 2),
            ("KEY_PWRON",    1, 280, 2),
            ("CHG_INT",      1, 310, 1),
        ],
    )

    # S2: RK3568 Core / DDR / eMMC
    s2 = s.add_sheet_symbol(
        560, 1010, 340, 330,
        "RK3568_CORE_DDR_EMMC", "02_RK3568_Core_DDR_eMMC.SchDoc",
        [
            ("I2C0_SCL",     0, 40, 3),
            ("I2C0_SDA",     0, 70, 3),
            ("I2C1_SCL",     0, 100, 3),
            ("I2C1_SDA",     0, 130, 3),
            ("NPOR",         0, 160, 2),
            ("CLK32K_IN",    0, 190, 2),
            ("PMIC_INT",     0, 220, 2),
            ("PMIC_SLEEP",   0, 250, 1),
            ("CHG_INT",      0, 280, 2),
            ("RECOVERY_KEY", 0, 310, 2),
            ("I2C1_SCL_D",   1, 60, 3),
            ("I2C1_SDA_D",   1, 90, 3),
        ],
    )

    # S3: Display & Touch
    s3 = s.add_sheet_symbol(
        1060, 1010, 340, 330,
        "DISPLAY_MIPI_TOUCH", "03_Display_MIPI_Touch.SchDoc",
        [
            ("I2C1_SCL",     0, 60, 3),
            ("I2C1_SDA",     0, 90, 3),
            ("LCD_BL_PWM",   0, 140, 2),
            ("LCD_RST",      0, 180, 2),
            ("LCD_BL_EN",    0, 220, 2),
            ("TP_INT",       0, 260, 1),
            ("TP_RST",       0, 300, 2),
        ],
    )

    # Connect S1 <-> S2 directly where aligned
    for sig in ["I2C0_SCL", "I2C0_SDA", "I2C1_SCL", "I2C1_SDA", "NPOR", "CLK32K_IN", "PMIC_INT", "PMIC_SLEEP"]:
        p1, p2 = s1[sig], s2[sig]
        s.add_wire([p1, p2])
        s.add_net_label((p1[0] + p2[0]) // 2 - 20, p1[1], sig)
    s.wire_net(s1["KEY_PWRON"], "KEY_PWRON", 50)
    s.wire_net(s1["CHG_INT"], "CHG_INT", 50)
    s.wire_net(s2["CHG_INT"], "CHG_INT", -50)
    s.wire_net(s2["RECOVERY_KEY"], "RECOVERY_KEY", -60)

    # Connect S2 <-> S3 I2C1
    s.add_wire([s2["I2C1_SCL_D"], s3["I2C1_SCL"]])
    s.add_net_label(950, s3["I2C1_SCL"][1], "I2C1_SCL")
    s.add_wire([s2["I2C1_SDA_D"], s3["I2C1_SDA"]])
    s.add_net_label(950, s3["I2C1_SDA"][1], "I2C1_SDA")
    for sig in ["LCD_BL_PWM", "LCD_RST", "LCD_BL_EN", "TP_INT", "TP_RST"]:
        s.wire_net(s3[sig], sig, -60)

    # S4: Gigabit Ethernet
    s4 = s.add_sheet_symbol(
        80, 560, 320, 290,
        "GIGABIT_ETHERNET", "04_Gigabit_Ethernet.SchDoc",
        [
            ("GMAC0_TX_BUS", 1, 50, 2),
            ("GMAC0_RX_BUS", 1, 90, 1),
            ("GMAC0_MDC",    1, 130, 2),
            ("GMAC0_MDIO",   1, 170, 3),
            ("PHY_RSTn",     1, 210, 2),
            ("PHY_INTn",     1, 250, 1),
        ],
    )
    for sig in ["GMAC0_TX_BUS", "GMAC0_RX_BUS", "GMAC0_MDC", "GMAC0_MDIO", "PHY_RSTn", "PHY_INTn"]:
        s.wire_net(s4[sig], sig, 60)

    # S5: Dual Isolated RS485
    s5 = s.add_sheet_symbol(
        560, 560, 340, 290,
        "ISOLATED_RS485_DUAL", "05_Isolated_RS485.SchDoc",
        [
            ("UART3_TX",     0, 50, 2),
            ("UART3_RX",     0, 90, 1),
            ("RS485_1_DE",   0, 130, 2),
            ("UART4_TX",     0, 180, 2),
            ("UART4_RX",     0, 220, 1),
            ("RS485_2_DE",   0, 260, 2),
        ],
    )
    for sig in ["UART3_TX", "UART3_RX", "RS485_1_DE", "UART4_TX", "UART4_RX", "RS485_2_DE"]:
        s.wire_net(s5[sig], sig, -60)

    # S6: USB Host, MicroSD, Debug & User Keys
    s6 = s.add_sheet_symbol(
        1060, 560, 340, 290,
        "USB_DEBUG_MISC", "06_USB_Debug_Misc.SchDoc",
        [
            ("USB_HOST_EN",  0, 50, 2),
            ("UART2_TX_DBG", 0, 90, 1),
            ("UART2_RX_DBG", 0, 130, 2),
            ("KEY_PWRON",    0, 170, 1),
            ("NPOR",         0, 210, 3),
            ("RECOVERY_KEY", 0, 250, 1),
        ],
    )
    for sig in ["USB_HOST_EN", "UART2_TX_DBG", "UART2_RX_DBG", "KEY_PWRON", "NPOR", "RECOVERY_KEY"]:
        s.wire_net(s6[sig], sig, -60)

    # System Overview Note Box (bottom-left, clear of title block at x>=1120)
    s.add_note_box(
        80, 30, 1060, 210,
        "RK3568 PORTABLE COMMUNICATION DEBUGGER - ARCHITECTURE & POWER SUMMARY",
        [
            "1. Main SoC: Rockchip RK3568 (Quad Cortex-A55, Linux + Qt) + 4GB LPDDR4 + 32GB eMMC 5.1 + RK809-5 PMIC.",
            "2. Display: 6.0-inch 1080x1920 MIPI DSI 4-lane IPS LCD + MP3302 WLED Backlight + I2C1 Capacitive Touch.",
            "3. Networking: 1000BASE-T Gigabit Ethernet (RK3568 GMAC0 RGMII + Realtek RTL8211F-CG + HR911130A RJ45).",
            "4. Isolated RS485: 2x Independent Channels (ADI ADM2587E, 2.5kVrms Signal+Power Isolation, 120R Switchable Term, SM712 TVS).",
            "5. USB & Debug: 1x USB 2.0 Type-A Host (SY6280AAC 1A Limit), MicroSD Boot/Log Slot, UART2 Console, PWR/RST/MaskROM Keys.",
            "6. Battery & Charging: USB-C 5V/3A (or 9V/2A) via TI BQ25895 + CW2015 Fuel Gauge; 3.7V 8000mAh (29.6Wh) Li-Po -> >=4.5h runtime.",
            "7. Global Power Rails (shared across sheets via Power Ports): VSYS, VCC5V0_SYS, VCC3V3_SYS, VCC_1V8, VDD_CPU, VDD_LOGIC, VDD_GPU, VCC_DDR, GND.",
            "8. Form Factor Target: ~142mm x 72mm PCB (matched to 6-inch narrow-bezel display footprint), Room-Temperature Operation (0-45C).",
        ],
    )
    return s


# ==============================================================================
# SHEET 1: Power, Battery, USB-C Charging & PMIC
# ==============================================================================
def build_sheet1() -> SchDoc:
    s = SchDoc("01_Power_Battery_Charging.SchDoc", "Power Tree, USB-C Charger, Battery & RK809-5 PMIC", 2, 7)

    # ---- Section 1: USB-C Input & BQ25895 Charger (Left: x=60..520) ----
    s.add_section_box(40, 290, 530, 1070, "1. USB-C Charging Input & TI BQ25895 5A Switch-Mode Charger")

    j1 = s.add_connector(
        "J1", "TYPE-C-16P", "USB-C-SMD-16P", 70, 1030,
        [
            ("A4", "VBUS"),
            ("A5", "CC1"),
            ("B5", "CC2"),
            ("A6", "DP1"),
            ("A7", "DN1"),
            ("A1", "GND"),
            ("S1", "SHIELD"),
        ],
        pins_on_left=False, width=80, pin_pitch=20,
        description="USB Type-C 16P Charging Receptacle", mpn="TYPE-C-31-M-12",
    )
    # VBUS + TVS D2
    s.add_wire([j1["A4"], (210, 1010)])
    s.add_net_label(180, 1010, "VBUS_IN")
    d2 = s.add_diode("D2", "SMBJ5.0A", 210, 970, vertical=True, footprint="DO-214AA", description="5V TVS Diode")
    s.add_wire([(210, 1010), d2["1"]])
    s.add_junction(210, 1010)
    s.wire_gnd(d2["2"], dy=-10)

    # CC1 / CC2 5.1k pull-downs
    r1 = s.add_resistor("R1", "5.1k", 260, 990, vertical=False, description="USB-C CC1 Rd 5.1k 1%")
    s.add_wire([j1["A5"], r1["1"]])
    s.wire_gnd(r1["2"], dx=10, dy=-10)
    r2 = s.add_resistor("R2", "5.1k", 260, 950, vertical=False, description="USB-C CC2 Rd 5.1k 1%")
    s.add_wire([j1["B5"], (220, 970), (220, 950), r2["1"]])
    s.wire_gnd(r2["2"], dx=10, dy=-10)

    # DP/DN to BQ25895 via net labels + ESD D1
    s.wire_net(j1["A6"], "CHG_DP", 40)
    s.wire_net(j1["A7"], "CHG_DN", 40)
    s.wire_gnd(j1["A1"], dx=10, dy=-10)
    s.wire_gnd(j1["S1"], dx=10, dy=-10)

    d1 = s.add_ic(
        "D1", "USBLC6-2SC6", "SOT23-6", 350, 1030, 90,
        [("1", "IO1"), ("2", "GND"), ("3", "IO2")],
        [("6", "IO1_B"), ("5", "VBUS"), ("4", "IO2_B")],
        pin_pitch=20, description="USB ESD Protection Array", mpn="USBLC6-2SC6",
    )
    s.wire_net(d1["1"], "CHG_DP", -20)
    s.wire_gnd(d1["2"], dx=-10, dy=-10)
    s.wire_net(d1["3"], "CHG_DN", -20)
    s.wire_net(d1["6"], "CHG_DP", 20)
    s.wire_net(d1["5"], "VBUS_IN", 20)
    s.wire_net(d1["4"], "CHG_DN", 20)

    # U1: TI BQ25895 (WQFN-24, verified pins 1-24 + EPAD 25)
    u1 = s.add_ic(
        "U1", "BQ25895", "WQFN-24-4x4", 180, 860, 160,
        [
            ("1",  "VBUS"),
            ("23", "PMID"),
            ("2",  "D+"),
            ("3",  "D-"),
            ("4",  "STAT"),
            ("5",  "SCL"),
            ("6",  "SDA"),
            ("7",  "INT"),
            ("8",  "OTG"),
            ("9",  "CE#"),
            ("10", "ILIM"),
            ("11", "TS"),
            ("12", "QON#"),
        ],
        [
            ("19", "SW1"),
            ("20", "SW2"),
            ("21", "BTST"),
            ("22", "REGN"),
            ("15", "SYS1"),
            ("16", "SYS2"),
            ("13", "BAT1"),
            ("14", "BAT2"),
            ("24", "DSEL"),
            ("17", "PGND1"),
            ("18", "PGND2"),
            ("25", "EPAD"),
        ],
        pin_pitch=20, description="5A Single-Cell Switch-Mode Li-Ion Charger w/ NVDC", mpn="BQ25895RTWR",
    )
    # Left side of BQ25895
    s.wire_net(u1["1"], "VBUS_IN", -40)
    c1 = s.add_capacitor("C1", "10uF/25V", 120, 820, vertical=True, footprint="C0805", description="VBUS Input Cap")
    s.add_wire([(120, 840), c1["1"]])
    s.add_junction(120, 840)
    s.wire_gnd(c1["2"], dy=-10)

    c2 = s.add_capacitor("C2", "10uF/25V", 90, 790, vertical=True, footprint="C0805", description="PMID Cap")
    s.add_wire([u1["23"], (90, 820), c2["1"]])
    s.wire_gnd(c2["2"], dy=-10)

    s.wire_net(u1["2"], "CHG_DP", -40)
    s.wire_net(u1["3"], "CHG_DN", -40)

    # STAT LED
    r3 = s.add_resistor("R3", "1k", 110, 760, vertical=False, description="Charge STAT LED Resistor")
    s.add_wire([u1["4"], r3["2"]])
    d3 = s.add_diode("D3", "LED_RED", 60, 760, vertical=False, footprint="LED0603", description="Charging Status LED", is_led=True)
    s.add_wire([d3["2"], r3["1"]])
    s.wire_pwr(d3["1"], "VSYS", dy=10)

    s.wire_net(u1["5"], "I2C1_SCL", -50)
    s.wire_net(u1["6"], "I2C1_SDA", -50)
    s.wire_net(u1["7"], "CHG_INT", -50)
    s.wire_gnd(u1["8"], dx=-10, dy=-10)   # OTG=GND
    s.wire_gnd(u1["9"], dx=-20, dy=-10)   # CE#=GND (charge enabled)

    # ILIM 150 ohm -> ~2.3A
    r4 = s.add_resistor("R4", "150R", 110, 640, vertical=False, description="BQ25895 ILIM (~2.3A)")
    s.add_wire([u1["10"], r4["2"]])
    s.wire_gnd(r4["1"], dx=-10, dy=-10)

    # TS NTC divider (10k to REGN + BAT_NTC)
    s.wire_net(u1["11"], "BAT_NTC", -50)
    s.wire_net(u1["12"], "KEY_PWRON", -50)

    # Right side of BQ25895: SW -> L1 (1uH) -> VSYS
    s.add_wire([u1["19"], (380, 840), (380, 820), u1["20"]])
    s.add_junction(380, 840)
    l1 = s.add_inductor("L1", "1.0uH/6A", 420, 840, footprint="IND-6x6", description="BQ25895 Buck Inductor")
    s.add_wire([(380, 840), l1["1"]])
    s.add_wire([l1["2"], (480, 840), (480, 760), u1["15"]])
    s.add_wire([(480, 760), (480, 740), u1["16"]])
    s.add_junction(480, 840)
    s.add_junction(480, 760)
    s.wire_pwr((480, 840), "VSYS", dy=20)
    c3 = s.add_capacitor("C3", "22uF/10V", 510, 800, vertical=True, footprint="C0805", description="VSYS Bulk Cap")
    s.add_wire([(480, 840), (510, 840), c3["1"]])
    s.wire_gnd(c3["2"], dy=-10)

    # BTST 47nF to SW
    c4 = s.add_capacitor("C4", "47nF", 410, 800, vertical=False, description="BQ25895 Bootstrap Cap")
    s.add_wire([u1["21"], c4["1"]])
    s.add_wire([c4["2"], (440, 800), (440, 820), (380, 820)])
    s.add_junction(380, 820)

    # REGN 4.7uF
    c5 = s.add_capacitor("C5", "4.7uF", 410, 760, vertical=True, footprint="C0603", description="BQ25895 REGN LDO Cap")
    s.add_wire([u1["22"], (410, 780), c5["1"]])
    s.wire_gnd(c5["2"], dy=-10)

    # BAT -> VBAT
    s.add_wire([u1["13"], (420, 720), (420, 700), u1["14"]])
    s.add_junction(420, 720)
    s.wire_pwr((420, 720), "VBAT", dx=30, dy=0)
    c6 = s.add_capacitor("C6", "22uF/10V", 450, 680, vertical=True, footprint="C0805", description="VBAT Bulk Cap")
    s.add_wire([(450, 720), c6["1"]])
    s.add_junction(450, 720)
    s.wire_gnd(c6["2"], dy=-10)

    # DSEL NC, PGND/EPAD -> GND
    s.add_no_erc(u1["24"][0], u1["24"][1])
    s.add_wire([u1["17"], (390, 660), (390, 620), u1["25"]])
    s.add_wire([u1["18"], (390, 640)])
    s.add_junction(390, 640)
    s.wire_gnd((390, 620), dy=-10)

    # ---- Section 2: Battery Connector & CW2015 Fuel Gauge (Bottom-Left: x=40..530, y=30..270) ----
    s.add_section_box(40, 30, 530, 270, "2. 3.7V 8000mAh Li-Po Battery & CW2015 Fuel Gauge")

    j2 = s.add_connector(
        "J2", "BAT_3.7V_8000mAh", "JST-PH-3P-2.0mm", 70, 230,
        [("1", "VBAT"), ("2", "NTC_10K"), ("3", "GND")],
        pins_on_left=False, width=100, pin_pitch=25,
        description="1S2P 3.7V 8000mAh Li-Po Battery Connector", mpn="S3B-PH-SM4-TB",
    )
    s.wire_pwr(j2["1"], "VBAT", dx=30, dy=10)
    s.wire_net(j2["2"], "BAT_NTC", 50)
    s.wire_gnd(j2["3"], dx=20, dy=-10)

    # TS bias resistor (10k pull-up to REGN/VSYS for NTC)
    r5 = s.add_resistor("R5", "10k", 240, 210, vertical=True, description="NTC Pull-up Resistor")
    s.wire_pwr(r5["1"], "VCC3V3_SYS", dy=10)
    s.add_wire([r5["2"], (240, 180), (220, 180)])
    s.add_net_label(220, 180, "BAT_NTC")

    u2 = s.add_ic(
        "U2", "CW2015", "TDFN-8-2x3", 340, 230, 100,
        [("1", "CTG"), ("2", "CELL"), ("3", "VDD"), ("4", "GND")],
        [("8", "SCL"), ("7", "SDA"), ("6", "ALRT"), ("5", "QSTRT")],
        pin_pitch=25, description="Li-Ion Battery Fuel Gauge IC", mpn="CW2015CHBD",
    )
    s.wire_gnd(u2["1"], dx=-10, dy=-10)
    s.wire_pwr(u2["2"], "VBAT", dx=-20, dy=10)
    s.wire_pwr(u2["3"], "VBAT", dx=-10, dy=0)
    s.wire_gnd(u2["4"], dx=-10, dy=-10)
    s.wire_net(u2["8"], "I2C1_SCL", 40)
    s.wire_net(u2["7"], "I2C1_SDA", 40)
    s.wire_net(u2["6"], "CHG_INT", 40)
    s.wire_gnd(u2["5"], dx=10, dy=-10)

    # ---- Section 3: 5V Boost (TPS61230A) & CPU Buck (TCS4525) (Middle: x=550..940) ----
    s.add_section_box(550, 560, 940, 1070, "3. 5V/2.4A Sync Boost (VSYS -> VCC5V0_SYS)")
    u3 = s.add_ic(
        "U3", "TPS61230A", "VQFN-7-2x2", 660, 990, 120,
        [("4", "VIN"), ("2", "EN"), ("5", "SW"), ("6", "GND")],
        [("7", "VOUT"), ("3", "FB"), ("1", "CBST")],
        pin_pitch=30, description="5V 2.4A Synchronous Boost Converter", mpn="TPS61230ARNSR",
    )
    s.wire_pwr(u3["4"], "VSYS", dx=-30, dy=10)
    s.wire_pwr(u3["2"], "VSYS", dx=-20, dy=0)
    l2 = s.add_inductor("L2", "1.0uH/4A", 600, 900, footprint="IND-4x4", description="5V Boost Inductor")
    s.add_wire([l2["2"], u3["5"]])
    s.wire_pwr(l2["1"], "VSYS", dy=20)
    c7 = s.add_capacitor("C7", "22uF/10V", 580, 840, vertical=True, footprint="C0805", description="Boost Input Cap")
    s.add_wire([(580, 900), c7["1"]])
    s.add_junction(580, 900)
    s.wire_gnd(c7["2"], dy=-10)
    s.wire_gnd(u3["6"], dx=-10, dy=-10)

    # VOUT -> VCC5V0_SYS + FB divider (402k / 100k -> 5.02V)
    s.add_wire([u3["7"], (860, 960)])
    s.wire_pwr((860, 960), "VCC5V0_SYS", dy=20)
    r6 = s.add_resistor("R6", "402k", 840, 910, vertical=True, description="TPS61230A FB Upper (1%)")
    s.add_wire([(840, 960), r6["1"]])
    s.add_junction(840, 960)
    s.add_wire([r6["2"], (840, 880), (820, 880), (820, 930), u3["3"]])
    r7 = s.add_resistor("R7", "100k", 840, 850, vertical=True, description="TPS61230A FB Lower (1%)")
    s.add_wire([(840, 880), r7["1"]])
    s.add_junction(840, 880)
    s.wire_gnd(r7["2"], dy=-10)

    c8 = s.add_capacitor("C8", "22uF/10V", 890, 910, vertical=True, footprint="C0805", description="VCC5V0_SYS Output Cap")
    s.add_wire([(860, 960), (890, 960), c8["1"]])
    s.add_junction(860, 960)
    s.wire_gnd(c8["2"], dy=-10)

    c9 = s.add_capacitor("C9", "10nF", 840, 770, vertical=True, description="TPS61230A CBST Cap")
    # Keep CBST clean: label SW_5V on C9
    s.wire_net(u3["1"], "BST_5V", 20)
    s.wire_net(c9["1"], "BST_5V", -10)
    s.wire_gnd(c9["2"], dy=-10)

    # ---- Section 4: VDD_CPU External I2C Buck (TCS4525) (Middle-Bottom: x=550..940, y=30..540) ----
    s.add_section_box(550, 30, 940, 540, "4. VDD_CPU 3A I2C Buck (TCS4525)")
    u5 = s.add_ic(
        "U5", "TCS4525", "CSP-12 / QFN", 660, 470, 120,
        [("1", "VIN"), ("2", "EN"), ("3", "SCL"), ("4", "SDA"), ("5", "GND")],
        [("6", "SW"), ("7", "VOUT_FB"), ("8", "VSEL")],
        pin_pitch=25, description="3A I2C Programmable Buck for RK3568 VDD_CPU", mpn="TCS4525",
    )
    s.wire_pwr(u5["1"], "VSYS", dx=-30, dy=10)
    c10 = s.add_capacitor("C10", "22uF/10V", 575, 480, vertical=True, footprint="C0805", description="VDD_CPU Buck Input Cap")
    s.wire_pwr(c10["1"], "VSYS", dy=15)
    s.wire_gnd(c10["2"], dy=-10)
    s.wire_net(u5["2"], "PMIC_EXT_EN", -50)
    s.wire_net(u5["3"], "I2C0_SCL", -50)
    s.wire_net(u5["4"], "I2C0_SDA", -50)
    s.wire_gnd(u5["5"], dx=-10, dy=-10)

    l8 = s.add_inductor("L8", "0.47uH/5A", 830, 445, footprint="IND-4x4", description="VDD_CPU Buck Inductor")
    s.add_wire([u5["6"], l8["1"]])
    s.add_wire([l8["2"], (890, 445), (890, 420), u5["7"]])
    s.add_junction(890, 445)
    s.wire_pwr((890, 445), "VDD_CPU", dy=20)
    c11 = s.add_capacitor("C11", "22uF/6.3V", 910, 390, vertical=True, footprint="C0805", description="VDD_CPU Bulk Cap")
    s.add_wire([(890, 445), (910, 445), c11["1"]])
    s.wire_gnd(c11["2"], dy=-10)
    s.wire_gnd(u5["8"], dx=10, dy=-10)

    # Sheet Ports for Sheet 1 (placed cleanly in middle-bottom x=570..920, y=60..240)
    port_list = [
        ("I2C0_SCL", 3), ("I2C0_SDA", 3), ("I2C1_SCL", 3), ("I2C1_SDA", 3), ("NPOR", 1),
        ("CLK32K_IN", 1), ("PMIC_INT", 1), ("PMIC_SLEEP", 2), ("KEY_PWRON", 2), ("CHG_INT", 1),
    ]
    for i, (pname, iotype) in enumerate(port_list):
        col = i // 5
        row = i % 5
        px = 570 + col * 180
        py = 220 - row * 32
        s.add_port(px, py, pname, io_type=iotype, width=90)
        s.wire_net((px + 90, py), pname, 20)

    # ---- Section 5: Rockchip RK809-5 PMIC (Right: x=960..1520) ----
    s.add_section_box(960, 120, 1520, 1070, "5. Rockchip RK809-5 PMIC (QFN-68, Core Rails & RTC)")
    u4 = s.add_ic(
        "U4", "RK809-5", "QFN-68-7x7", 1110, 1030, 180,
        [
            ("11", "VCC1"),
            ("10", "VCC2"),
            ("24", "VCC3"),
            ("66", "VCC4"),
            ("54", "VCC9"),
            ("22", "VCC5"),
            ("30", "VCC6"),
            ("4",  "VCC7"),
            ("",   ""),
            ("1",  "SCL"),
            ("2",  "SDA"),
            ("7",  "INT"),
            ("49", "SLEEP"),
            ("52", "PWRON"),
            ("67", "RESETB"),
            ("68", "CLK32K"),
            ("60", "EXT_EN"),
            ("50", "XIN"),
            ("51", "XOUT"),
            ("45", "VCC_RTC"),
            ("47", "GNDREF"),
            ("69", "EPAD_GND"),
        ],
        [
            ("12", "SW1_LOG"),
            ("13", "FB1"),
            ("9",  "SW2_GPU"),
            ("8",  "FB2"),
            ("25", "SW3_DDR"),
            ("27", "FB3"),
            ("65", "SW4_3V3"),
            ("64", "FB4"),
            ("53", "SW5_1V8"),
            ("59", "FB5"),
            ("",   ""),
            ("23", "LDO1_1V8P"),
            ("21", "LDO2_0V9P"),
            ("20", "LDO3_1V8A"),
            ("28", "LDO4_3V3SD"),
            ("29", "LDO5_3V3"),
            ("31", "LDO6_1V8M"),
            ("3",  "LDO7_0V9M"),
            ("5",  "LDO8_1V8"),
            ("6",  "LDO9_3V3L"),
            ("44", "VCC_1P8A"),
            ("48", "VCC_1P8D"),
        ],
        pin_pitch=20, description="Rockchip RK809-5 PMIC (5 Bucks + 9 LDOs + RTC)", mpn="RK809-5",
    )

    # Power inputs VCC1..7,9 -> single clean VSYS vertical bus
    vcc_pins = ["11", "10", "24", "66", "54", "22", "30", "4"]
    s.add_wire([(1050, u4["11"][1]), (1050, u4["4"][1])])
    for p in vcc_pins:
        s.add_wire([u4[p], (1050, u4[p][1])])
        s.add_junction(1050, u4[p][1])
    s.wire_pwr((1050, u4["11"][1]), "VSYS", dy=20)
    c12 = s.add_capacitor("C12", "10uF/10V", 1005, 960, vertical=True, footprint="C0603", description="RK809 VSYS Decoupling")
    s.wire_pwr(c12["1"], "VSYS", dy=15)
    s.wire_gnd(c12["2"], dy=-10)

    # Control signals on left of RK809-5
    s.wire_net(u4["1"], "I2C0_SCL", -60)
    s.wire_net(u4["2"], "I2C0_SDA", -60)
    s.wire_net(u4["7"], "PMIC_INT", -60)
    s.wire_net(u4["49"], "PMIC_SLEEP", -60)
    s.wire_net(u4["52"], "KEY_PWRON", -60)
    s.wire_net(u4["67"], "NPOR", -60)
    s.wire_net(u4["68"], "CLK32K_IN", -60)
    s.wire_net(u4["60"], "PMIC_EXT_EN", -60)

    # 32.768kHz RTC crystal
    y1 = s.add_crystal("Y1", "32.768kHz", 1020, 640, footprint="XTAL-3215-2P", description="32.768kHz RTC Crystal")
    s.add_wire([u4["50"], (1050, 670), (1050, 640), y1["3"]])
    s.add_wire([u4["51"], (1000, 650), (1000, 640), y1["1"]])
    c13 = s.add_capacitor("C13", "12pF", 1000, 590, vertical=True, description="RTC XTAL Load Cap")
    s.add_wire([(1000, 640), c13["1"]])
    s.add_junction(1000, 640)
    s.wire_gnd(c13["2"], dy=-10)
    c14 = s.add_capacitor("C14", "12pF", 1050, 590, vertical=True, description="RTC XTAL Load Cap")
    s.add_wire([(1050, 640), c14["1"]])
    s.add_junction(1050, 640)
    s.wire_gnd(c14["2"], dy=-10)

    c15 = s.add_capacitor("C15", "1uF", 1075, 560, vertical=True, description="VCC_RTC Filter Cap")
    s.add_wire([u4["45"], (1075, u4["45"][1]), c15["1"]])
    s.wire_gnd(c15["2"], dy=-10)
    s.wire_gnd(u4["47"], dx=-20, dy=-10)
    s.wire_gnd(u4["69"], dx=-20, dy=-10)

    # 5 Buck outputs on right of RK809-5
    bucks = [
        ("L3", "0.47uH/4A", "12", "13", "VDD_LOGIC", "C16"),
        ("L4", "0.47uH/4A", "9",  "8",  "VDD_GPU",   "C17"),
        ("L5", "1.0uH/3A",  "25", "27", "VCC_DDR",   "C18"),
        ("L6", "1.0uH/3A",  "65", "64", "VCC3V3_SYS","C19"),
        ("L7", "1.0uH/3A",  "53", "59", "VCC_1V8",   "C20"),
    ]
    for ldes, lval, swp, fbp, rail, cdes in bucks:
        swx, swy = u4[swp]
        fbx, fby = u4[fbp]
        ind = s.add_inductor(ldes, lval, swx + 40, swy, footprint="IND-4x4", description=f"RK809 {rail} Inductor")
        s.add_wire([(swx, swy), ind["1"]])
        outx = swx + 90
        s.add_wire([ind["2"], (outx, swy), (outx, fby), (fbx, fby)])
        s.add_junction(outx, swy)
        s.wire_pwr((outx, swy), rail, dx=40, dy=0)

    # Key LDO outputs
    ldos = [
        ("23", "VCC_1V8_PMU"),
        ("21", "VCC_0V9_PMU"),
        ("20", "VCC_1V8"),
        ("28", "VCC3V3_SD"),
        ("29", "VCC3V3_SYS"),
        ("31", "VCC1V8_MIPI"),
        ("3",  "VCC0V9_MIPI"),
        ("5",  "VCC_1V8"),
        ("6",  "VCC3V3_LCD"),
    ]
    for pin, rail in ldos:
        s.wire_pwr(u4[pin], rail, dx=50, dy=0)
    s.wire_pwr(u4["44"], "VCC_1V8_PMU", dx=30, dy=0)
    s.wire_pwr(u4["48"], "VCC_1V8_PMU", dx=30, dy=0)

    return s


# ==============================================================================
# SHEET 2: RK3568 Minimal System (Core, Clock, Reset, eMMC 5.1, LPDDR4)
# ==============================================================================
def build_sheet2() -> SchDoc:
    s = SchDoc("02_RK3568_Core_DDR_eMMC.SchDoc", "RK3568 Core, Clock/Reset, eMMC 5.1 (32GB) & LPDDR4 (4GB)", 3, 7)

    # ---- Section 1: RK3568 System, Clock, Reset, I2C, Power (Left: x=40..500) ----
    s.add_section_box(40, 120, 500, 1070, "1. RK3568 Core, Clock, Reset, I2C & Power Domains")

    u6a = s.add_ic(
        "U6", "RK3568", "FCBGA-636-19x19", 180, 1030, 170,
        [
            ("AF28", "XIN24M"),
            ("AF27", "XOUT24M"),
            ("AH27", "nPOR"),
            ("AD23", "CLK32K_IN"),
            ("AG28", "PMIC_SLEEP"),
            ("AA22", "PMIC_INT/G0A3"),
            ("AF24", "I2C0_SCL"),
            ("AB21", "I2C0_SDA"),
            ("AG24", "I2C1_SCL"),
            ("AB20", "I2C1_SDA"),
            ("B27",  "SARADC_VIN0"),
            ("",     ""),
            ("Y20",  "PMUIO1_3V3"),
            ("W19",  "PMUIO2_3V3"),
            ("H17",  "VCCIO1_1V8"),
            ("H18",  "VCCIO2_1V8"),
            ("L22",  "VCCIO3_3V3"),
            ("J21",  "VCCIO4_3V3"),
            ("V10",  "VCCIO5_3V3"),
            ("R9",   "VCCIO6_3V3"),
        ],
        [
            ("J15",  "VDD_CPU_1"),
            ("K15",  "VDD_CPU_2"),
            ("L15",  "VDD_CPU_3"),
            ("M15",  "VDD_CPU_4"),
            ("L12",  "VDD_LOGIC_1"),
            ("M12",  "VDD_LOGIC_2"),
            ("N13",  "VDD_LOGIC_3"),
            ("P13",  "VDD_LOGIC_4"),
            ("R13",  "VDD_GPU_1"),
            ("T13",  "VDD_GPU_2"),
            ("U11",  "VDD_GPU_3"),
            ("",     ""),
            ("A6",   "VSS_1"),
            ("N17",  "VSS_2"),
            ("R17",  "VSS_3"),
            ("V8",   "VSS_4"),
            ("N28",  "AVSS_1"),
            ("R26",  "AVSS_2"),
        ],
        pin_pitch=20, description="Rockchip RK3568 Quad-Core Cortex-A55 SoC (Part A: Sys/Pwr)",
        mpn="RK3568", bom_record=True, current_part=1, part_count=8,
    )

    # 24MHz Crystal on AF28 / AF27
    y2 = s.add_crystal("Y2", "24MHz/12pF", 90, 1000, footprint="SMD-3225-4P", description="24MHz Main System Crystal")
    s.add_wire([u6a["AF28"], (130, 1010), (130, 1000), y2["3"]])
    s.add_wire([u6a["AF27"], (120, 990), (60, 990), (60, 1000), y2["1"]])
    c21 = s.add_capacitor("C21", "12pF", 60, 950, vertical=True, description="24MHz Load Cap")
    s.add_wire([(60, 990), c21["1"]])
    s.add_junction(60, 990)
    s.wire_gnd(c21["2"], dy=-10)
    c22 = s.add_capacitor("C22", "12pF", 130, 950, vertical=True, description="24MHz Load Cap")
    s.add_wire([(130, 1000), c22["1"]])
    s.add_junction(130, 1000)
    s.wire_gnd(c22["2"], dy=-10)

    # Control / I2C nets
    s.wire_net(u6a["AH27"], "NPOR", -60)
    s.wire_net(u6a["AD23"], "CLK32K_IN", -60)
    s.wire_net(u6a["AG28"], "PMIC_SLEEP", -60)
    s.wire_net(u6a["AA22"], "PMIC_INT", -60)
    s.wire_net(u6a["AF24"], "I2C0_SCL", -60)
    s.wire_net(u6a["AB21"], "I2C0_SDA", -60)
    s.wire_net(u6a["AG24"], "I2C1_SCL", -60)
    s.wire_net(u6a["AB20"], "I2C1_SDA", -60)
    s.wire_net(u6a["B27"],  "RECOVERY_KEY", -60)

    # I2C0 (1.8V) & I2C1 (3.3V) Pull-up resistors (placed cleanly below U6A)
    for idx, (rdes, net, rail) in enumerate([
        ("R8", "I2C0_SCL", "VCC_1V8_PMU"),
        ("R9", "I2C0_SDA", "VCC_1V8_PMU"),
        ("R10", "I2C1_SCL", "VCC3V3_SYS"),
        ("R11", "I2C1_SDA", "VCC3V3_SYS"),
    ]):
        rx = 90 + idx * 95
        r = s.add_resistor(rdes, "2.2k", rx, 510, vertical=True, description=f"{net} Pull-up")
        s.wire_pwr(r["1"], rail, dy=15)
        s.wire_net(r["2"], net, 20)

    # Power domain rails on left
    for p, rail in [
        ("Y20", "VCC3V3_SYS"), ("W19", "VCC3V3_SYS"), ("H17", "VCC_1V8"),
        ("H18", "VCC_1V8"), ("L22", "VCC3V3_SYS"), ("J21", "VCC3V3_SYS"),
        ("V10", "VCC3V3_SYS"), ("R9",  "VCC3V3_SYS"),
    ]:
        s.wire_pwr(u6a[p], rail, dx=-40, dy=0)

    # Core rails on right + GND
    for p in ["J15", "K15", "L15", "M15"]:
        s.wire_pwr(u6a[p], "VDD_CPU", dx=35, dy=0)
    for p in ["L12", "M12", "N13", "P13"]:
        s.wire_pwr(u6a[p], "VDD_LOGIC", dx=35, dy=0)
    for p in ["R13", "T13", "U11"]:
        s.wire_pwr(u6a[p], "VDD_GPU", dx=35, dy=0)
    for p in ["A6", "N17", "R17", "V8", "N28", "R26"]:
        s.wire_gnd(u6a[p], dx=20, dy=-10)

    # Decoupling caps bank for core rails (bottom of Section 1)
    for idx, (cdes, val, rail) in enumerate([
        ("C23", "10uF", "VDD_CPU"),
        ("C24", "100nF", "VDD_CPU"),
        ("C25", "10uF", "VDD_LOGIC"),
        ("C26", "100nF", "VDD_LOGIC"),
        ("C27", "10uF", "VDD_GPU"),
        ("C28", "100nF", "VCC3V3_SYS"),
    ]):
        cx = 70 + idx * 72
        c = s.add_capacitor(cdes, val, cx, 380, vertical=True, description=f"{rail} Decoupling")
        s.wire_pwr(c["1"], rail, dy=15)
        s.wire_gnd(c["2"], dy=-10)

    # Sheet Ports for Sheet 2 (x=60..480, y=140..300)
    s2_ports = [
        ("I2C0_SCL", 3), ("I2C0_SDA", 3), ("I2C1_SCL", 3), ("I2C1_SDA", 3), ("NPOR", 2),
        ("CLK32K_IN", 2), ("PMIC_INT", 2), ("PMIC_SLEEP", 1), ("CHG_INT", 2), ("RECOVERY_KEY", 2),
    ]
    for i, (pname, iotype) in enumerate(s2_ports):
        col = i // 5
        row = i % 5
        px = 60 + col * 210
        py = 290 - row * 32
        s.add_port(px, py, pname, io_type=iotype, width=90)
        s.wire_net((px + 90, py), pname, 25)

    # ---- Section 2: eMMC 5.1 32GB (Center: x=520..980) ----
    s.add_section_box(520, 120, 980, 1070, "2. eMMC 5.1 Storage (32GB, HS400, 1.8V VCCQ)")

    u6b = s.add_ic(
        "U6", "RK3568 (eMMC)", "FCBGA-636-19x19", 550, 1010, 120,
        [],
        [
            ("A24", "EMMC_D0"),
            ("C21", "EMMC_D1"),
            ("B24", "EMMC_D2"),
            ("D21", "EMMC_D3"),
            ("A25", "EMMC_D4"),
            ("E21", "EMMC_D5"),
            ("E22", "EMMC_D6"),
            ("B25", "EMMC_D7"),
            ("B22", "EMMC_CMD"),
            ("A23", "EMMC_CLK"),
            ("A26", "EMMC_DS"),
            ("F20", "EMMC_RSTn"),
        ],
        pin_pitch=25, description="RK3568 Part B: eMMC Interface",
        mpn="RK3568", bom_record=False, current_part=2, part_count=8,
    )

    u7 = s.add_ic(
        "U7", "KLMAG1JETD-B041", "FBGA-153", 810, 1010, 130,
        [
            ("H3", "DAT0"),
            ("H4", "DAT1"),
            ("H5", "DAT2"),
            ("J2", "DAT3"),
            ("J3", "DAT4"),
            ("J4", "DAT5"),
            ("J5", "DAT6"),
            ("J6", "DAT7"),
            ("W5", "CMD"),
            ("W6", "CLK"),
            ("R5", "DS"),
            ("K5", "RST_n"),
        ],
        [
            ("M6", "VCC_3V3"),
            ("C6", "VCCQ_1V8"),
            ("K2", "VDDI"),
            ("P5", "VSS"),
        ],
        pin_pitch=25, description="32GB eMMC 5.1 Flash Memory (FBGA-153)", mpn="KLMAG1JETD-B041",
    )

    # Direct wires D0..D7, CMD, RSTn
    for (p_soc, p_emmc, net) in [
        ("A24", "H3", "EMMC_D0"), ("C21", "H4", "EMMC_D1"), ("B24", "H5", "EMMC_D2"),
        ("D21", "J2", "EMMC_D3"), ("A25", "J3", "EMMC_D4"), ("E21", "J4", "EMMC_D5"),
        ("E22", "J5", "EMMC_D6"), ("B25", "J6", "EMMC_D7"), ("B22", "W5", "EMMC_CMD"),
        ("F20", "K5", "EMMC_RSTn"),
    ]:
        s.add_wire([u6b[p_soc], u7[p_emmc]])
        s.add_net_label(720, u6b[p_soc][1], net)

    # 22 ohm series damping on EMMC_CLK
    r12 = s.add_resistor("R12", "22R", 740, u6b["A23"][1], vertical=False, description="eMMC CLK Damping")
    s.add_wire([u6b["A23"], r12["1"]])
    s.add_wire([r12["2"], u7["W6"]])

    # EMMC_DS + 10k pull-down
    s.add_wire([u6b["A26"], u7["R5"]])
    r13 = s.add_resistor("R13", "10k", 740, u6b["A26"][1] - 60, vertical=True, description="eMMC DS Pull-down")
    s.add_wire([(740, u6b["A26"][1]), r13["1"]])
    s.add_junction(740, u6b["A26"][1])
    s.wire_gnd(r13["2"], dy=-10)

    # eMMC power + decoupling
    s.wire_pwr(u7["M6"], "VCC3V3_SYS", dx=20, dy=10)
    s.wire_pwr(u7["C6"], "VCC_1V8", dx=20, dy=0)
    c29 = s.add_capacitor("C29", "100nF", 965, 910, vertical=True, description="eMMC VDDI Cap")
    s.add_wire([u7["K2"], (965, 935), c29["1"]])
    s.wire_gnd(c29["2"], dy=-10)
    s.wire_gnd(u7["P5"], dx=10, dy=-10)

    # Pull-ups on CMD & RSTn + Decoupling caps
    r14 = s.add_resistor("R14", "10k", 600, 560, vertical=True, description="eMMC CMD Pull-up")
    s.wire_pwr(r14["1"], "VCC_1V8", dy=15)
    s.wire_net(r14["2"], "EMMC_CMD", 20)
    r15 = s.add_resistor("R15", "10k", 690, 560, vertical=True, description="eMMC RSTn Pull-up")
    s.wire_pwr(r15["1"], "VCC_1V8", dy=15)
    s.wire_net(r15["2"], "EMMC_RSTn", 20)
    c30 = s.add_capacitor("C30", "4.7uF", 790, 560, vertical=True, description="eMMC VCC 3.3V Cap")
    s.wire_pwr(c30["1"], "VCC3V3_SYS", dy=15)
    s.wire_gnd(c30["2"], dy=-10)
    c31 = s.add_capacitor("C31", "4.7uF", 870, 560, vertical=True, description="eMMC VCCQ 1.8V Cap")
    s.wire_pwr(c31["1"], "VCC_1V8", dy=15)
    s.wire_gnd(c31["2"], dy=-10)

    s.add_note_box(
        540, 150, 960, 310,
        "eMMC 5.1 LAYOUT & BOOT NOTES",
        [
            "- VCCIO2 = 1.8V (HS200/HS400 mode); R12=22R close to RK3568.",
            "- Length-match EMMC_D[0:7], CMD, CLK, DS within +/-25 mil.",
            "- Short EMMC_CLK to GND at boot to enter Rockchip MaskROM.",
            "- Verify JEDEC FBGA-153 ball map against chosen eMMC vendor.",
        ],
    )

    # ---- Section 3: LPDDR4 4GB 32-bit (Right: x=1000..1520) ----
    s.add_section_box(1000, 120, 1520, 1070, "3. LPDDR4 Memory (4GB, 32-bit ChA+ChB, 1.1V)")

    u6c = s.add_ic(
        "U6", "RK3568 (DDR)", "FCBGA-636-19x19", 1030, 1010, 130,
        [],
        [
            ("F2",   "DDR_DQ_A[0:15]"),
            ("DQS_A","DDR_DQS_A[0:1]"),
            ("CA_A", "DDR_CA_A[0:5]"),
            ("CK_A", "DDR_CK_A_P/N"),
            ("CS_A", "DDR_CS_CKE_A"),
            ("DQ_B", "DDR_DQ_B[0:15]"),
            ("DQS_B","DDR_DQS_B[0:1]"),
            ("CA_B", "DDR_CA_B[0:5]"),
            ("CK_B", "DDR_CK_B_P/N"),
            ("CS_B", "DDR_CS_CKE_B"),
            ("F11",  "LPDDR4_RESETn"),
            ("ZQ",   "DDR_RZQ"),
        ],
        pin_pitch=25, description="RK3568 Part C: LPDDR4 Interface (Grouped Bus View)",
        mpn="RK3568", bom_record=False, current_part=3, part_count=8,
    )

    u8 = s.add_ic(
        "U8", "MT53E1G32D2FW-046", "FBGA-200", 1310, 1010, 150,
        [
            ("DQ_A",  "DQ_A[0:15]"),
            ("DQS_A", "DQS_A[0:1]"),
            ("CA_A",  "CA_A[0:5]"),
            ("CK_A",  "CK_A_t/c"),
            ("CS_A",  "CS/CKE_A"),
            ("DQ_B",  "DQ_B[0:15]"),
            ("DQS_B", "DQS_B[0:1]"),
            ("CA_B",  "CA_B[0:5]"),
            ("CK_B",  "CK_B_t/c"),
            ("CS_B",  "CS/CKE_B"),
            ("T11",   "RESET_n"),
            ("A5",    "ZQ0"),
        ],
        [
            ("F1",  "VDD1_1V8"),
            ("A4",  "VDD2_1V1"),
            ("B3",  "VDDQ_1V1"),
            ("A3",  "VSS"),
        ],
        pin_pitch=25, description="4GB (1Gx32) LPDDR4 SDRAM, 200-ball FBGA", mpn="MT53E1G32D2FW-046",
    )

    for (p1, p2, net) in [
        ("F2", "DQ_A", "DDR_DQ_A[0:15]"), ("DQS_A", "DQS_A", "DDR_DQS_A"),
        ("CA_A", "CA_A", "DDR_CA_A[0:5]"), ("CK_A", "CK_A", "DDR_CK_A"),
        ("CS_A", "CS_A", "DDR_CS_A"), ("DQ_B", "DQ_B", "DDR_DQ_B[0:15]"),
        ("DQS_B", "DQS_B", "DDR_DQS_B"), ("CA_B", "CA_B", "DDR_CA_B[0:5]"),
        ("CK_B", "CK_B", "DDR_CK_B"), ("CS_B", "CS_B", "DDR_CS_B"),
        ("F11", "T11", "LPDDR4_RESETn"),
    ]:
        s.add_wire([u6c[p1], u8[p2]])
        s.add_net_label(1200, u6c[p1][1], net)

    # ZQ 240 ohm 1% resistors
    r16 = s.add_resistor("R16", "240R/1%", 1210, 680, vertical=True, description="RK3568 DDR_RZQ 1%")
    s.add_wire([u6c["ZQ"], (1210, u6c["ZQ"][1]), r16["1"]])
    s.wire_gnd(r16["2"], dy=-10)

    r17 = s.add_resistor("R17", "240R/1%", 1270, 680, vertical=True, description="LPDDR4 ZQ0 1%")
    s.add_wire([u8["A5"], (1270, u8["A5"][1]), r17["1"]])
    s.wire_pwr(r17["2"], "VCC_DDR", dy=-15)

    # LPDDR4 power + decoupling
    s.wire_pwr(u8["F1"], "VCC_1V8", dx=20, dy=10)
    s.wire_pwr(u8["A4"], "VCC_DDR", dx=20, dy=0)
    s.wire_pwr(u8["B3"], "VCC_DDR", dx=20, dy=0)
    s.wire_gnd(u8["A3"], dx=10, dy=-10)

    for idx, (cdes, val, rail) in enumerate([
        ("C32", "10uF", "VCC_DDR"),
        ("C33", "100nF", "VCC_DDR"),
        ("C34", "100nF", "VCC_DDR"),
        ("C35", "10uF", "VCC_1V8"),
    ]):
        cx = 1060 + idx * 100
        c = s.add_capacitor(cdes, val, cx, 550, vertical=True, description=f"LPDDR4 {rail} Cap")
        s.wire_pwr(c["1"], rail, dy=15)
        s.wire_gnd(c["2"], dy=-10)

    s.add_note_box(
        1020, 150, 1500, 340,
        "LPDDR4 DESIGN & VERIFICATION NOTES",
        [
            "- Grouped bus view shown for readability (32-bit ChA+ChB).",
            "- BEFORE PCB LAYOUT: expand all 200 balls of MT53E1G32D2FW",
            "  and match RK3568 LPDDR4 byte-swap table from Rockchip EVB.",
            "- VDD1=1.8V, VDD2=VDDQ=1.1V (RK809-5 BUCK3).",
            "- 40 ohm SE / 80 ohm diff impedance, +/-10 mil byte match.",
        ],
    )
    return s


# ==============================================================================
# SHEET 3: Display (6" 1080P MIPI DSI), Backlight & Capacitive Touch
# ==============================================================================
def build_sheet3() -> SchDoc:
    s = SchDoc("03_Display_MIPI_Touch.SchDoc", "6-inch 1080P MIPI DSI LCD, Backlight Driver & Capacitive Touch", 4, 7)

    # Left: U6D (RK3568 MIPI DSI + Touch GPIOs)
    s.add_section_box(40, 120, 460, 1070, "1. RK3568 MIPI DSI TX0 & Touch Control")
    u6d = s.add_ic(
        "U6", "RK3568 (Display)", "FCBGA-636-19x19", 180, 1020, 170,
        [
            ("W16",  "DSI0_AVDD_0V9"),
            ("Y17",  "DSI0_AVDD_1V8"),
            ("",     ""),
            ("AE23", "PWM4_BL"),
            ("AD22", "LCD_RST/G0C0"),
            ("AD21", "LCD_BL_EN/G0C4"),
            ("AC22", "TP_INT/G0B5"),
            ("AA20", "TP_RST/G0B6"),
        ],
        [
            ("AH17", "MIPI_D0P"),
            ("AG17", "MIPI_D0N"),
            ("AH16", "MIPI_D1P"),
            ("AG16", "MIPI_D1N"),
            ("AH15", "MIPI_CLKP"),
            ("AG15", "MIPI_CLKN"),
            ("AH14", "MIPI_D2P"),
            ("AG14", "MIPI_D2N"),
            ("AH13", "MIPI_D3P"),
            ("AG13", "MIPI_D3N"),
        ],
        pin_pitch=25, description="RK3568 Part D: MIPI DSI TX0 & Touch Interface",
        mpn="RK3568", bom_record=False, current_part=4, part_count=8,
    )
    s.wire_pwr(u6d["W16"], "VCC0V9_MIPI", dx=-40, dy=0)
    s.wire_pwr(u6d["Y17"], "VCC1V8_MIPI", dx=-40, dy=0)
    s.wire_net(u6d["AE23"], "LCD_BL_PWM", -60)
    s.wire_net(u6d["AD22"], "LCD_RST", -60)
    s.wire_net(u6d["AD21"], "LCD_BL_EN", -60)
    s.wire_net(u6d["AC22"], "TP_INT", -60)
    s.wire_net(u6d["AA20"], "TP_RST", -60)

    # Sheet Ports (bottom-left)
    for i, (pname, iotype) in enumerate([
        ("I2C1_SCL", 3), ("I2C1_SDA", 3), ("LCD_BL_PWM", 2),
        ("LCD_RST", 2), ("LCD_BL_EN", 2), ("TP_INT", 1), ("TP_RST", 2),
    ]):
        py = 420 - i * 36
        s.add_port(70, py, pname, io_type=iotype, width=90)
        s.wire_net((160, py), pname, 30)

    # Center-Top: J3 40-pin FPC Connector for 6" 1080P MIPI DSI Panel
    s.add_section_box(490, 470, 1040, 1070, "2. 6-inch 1080x1920 MIPI DSI 4-Lane LCD FPC (J3)")
    j3 = s.add_connector(
        "J3", "LCD_MIPI_40P", "FPC-40P-0.5mm", 760, 1030,
        [
            ("1",  "LED_K"),
            ("2",  "LED_A"),
            ("4",  "VCC3V3_LCD"),
            ("6",  "VCC1V8_LCD"),
            ("8",  "LCD_RST"),
            ("10", "GND_1"),
            ("11", "MIPI_D0P"),
            ("12", "MIPI_D0N"),
            ("14", "MIPI_D1P"),
            ("15", "MIPI_D1N"),
            ("17", "MIPI_CLKP"),
            ("18", "MIPI_CLKN"),
            ("20", "MIPI_D2P"),
            ("21", "MIPI_D2N"),
            ("23", "MIPI_D3P"),
            ("24", "MIPI_D3N"),
            ("26", "GND_2"),
            ("40", "GND_SHIELD"),
        ],
        pins_on_left=True, width=130, pin_pitch=25,
        description="40-Pin 0.5mm FPC Connector for 6-inch 1080P MIPI DSI Panel", mpn="FH12-40S-0.5SH",
    )

    s.wire_net(j3["1"], "LED_K", -60)
    s.wire_net(j3["2"], "LED_A", -60)
    s.wire_pwr(j3["4"], "VCC3V3_LCD", dx=-40, dy=0)
    s.wire_pwr(j3["6"], "VCC1V8_MIPI", dx=-40, dy=0)
    s.wire_net(j3["8"], "LCD_RST", -60)
    s.wire_gnd(j3["10"], dx=-20, dy=-10)
    s.wire_gnd(j3["26"], dx=-20, dy=-10)
    s.wire_gnd(j3["40"], dx=-20, dy=-10)

    # Connect MIPI lanes cleanly via net labels (100-ohm differential pairs)
    mipi_sigs = [
        ("AH17", "11", "MIPI_DSI_D0P"), ("AG17", "12", "MIPI_DSI_D0N"),
        ("AH16", "14", "MIPI_DSI_D1P"), ("AG16", "15", "MIPI_DSI_D1N"),
        ("AH15", "17", "MIPI_DSI_CLKP"), ("AG15", "18", "MIPI_DSI_CLKN"),
        ("AH14", "20", "MIPI_DSI_D2P"), ("AG14", "21", "MIPI_DSI_D2N"),
        ("AH13", "23", "MIPI_DSI_D3P"), ("AG13", "24", "MIPI_DSI_D3N"),
    ]
    for p_soc, p_j3, net in mipi_sigs:
        s.wire_net(u6d[p_soc], net, 70)
        s.wire_net(j3[p_j3], net, -90)

    # LCD Power decoupling
    c36 = s.add_capacitor("C36", "4.7uF", 950, 960, vertical=True, description="VCC3V3_LCD Cap")
    s.wire_pwr(c36["1"], "VCC3V3_LCD", dy=15)
    s.wire_gnd(c36["2"], dy=-10)
    c37 = s.add_capacitor("C37", "1uF", 1000, 960, vertical=True, description="VCC1V8_MIPI Cap")
    s.wire_pwr(c37["1"], "VCC1V8_MIPI", dy=15)
    s.wire_gnd(c37["2"], dy=-10)

    # Center-Bottom: U9 MP3302DJ WLED Backlight Boost Driver
    s.add_section_box(490, 120, 1040, 440, "3. WLED Backlight Boost Driver (MPS MP3302DJ, up to 36V)")
    u9 = s.add_ic(
        "U9", "MP3302DJ", "TSOT23-5", 660, 380, 110,
        [("5", "IN"), ("4", "EN"), ("2", "GND")],
        [("1", "SW"), ("3", "FB")],
        pin_pitch=30, description="40V 1.3A Step-Up White LED Backlight Driver", mpn="MP3302DJ-LF-Z",
    )
    s.wire_pwr(u9["5"], "VCC5V0_SYS", dx=-40, dy=10)
    c38 = s.add_capacitor("C38", "4.7uF/10V", 540, 370, vertical=True, footprint="C0603", description="MP3302 Input Cap")
    s.wire_pwr(c38["1"], "VCC5V0_SYS", dy=15)
    s.wire_gnd(c38["2"], dy=-10)

    # EN <- LCD_BL_PWM with 10k pull-down
    s.wire_net(u9["4"], "LCD_BL_PWM", -60)
    r18 = s.add_resistor("R18", "10k", 620, 270, vertical=True, description="BL PWM Pull-down")
    s.add_wire([(620, 320), r18["1"]])
    s.add_junction(620, 320)
    s.wire_gnd(r18["2"], dy=-10)
    s.wire_gnd(u9["2"], dx=-10, dy=-10)

    # SW -> L9 (10uH) + D4 (B5819W 40V Schottky) -> LED_A
    l9 = s.add_inductor("L9", "10uH/1.5A", 830, 390, footprint="IND-4x4", description="Backlight Boost Inductor")
    s.wire_pwr(l9["1"], "VCC5V0_SYS", dy=15)
    s.add_wire([u9["1"], (860, 350), (860, 390), l9["2"]])
    s.add_junction(860, 390)
    d4 = s.add_diode("D4", "B5819W/40V", 910, 350, vertical=False, footprint="SOD-123", description="40V 1A Schottky Diode")
    s.add_wire([(860, 350), d4["1"]])
    s.add_junction(860, 350)
    s.wire_net(d4["2"], "LED_A", 50)
    c39 = s.add_capacitor("C39", "1uF/50V", 960, 300, vertical=True, footprint="C0805", description="Backlight Output Cap 50V")
    s.add_wire([(960, 350), c39["1"]])
    s.add_junction(960, 350)
    s.wire_gnd(c39["2"], dy=-10)

    # FB -> LED_K + 5.1 ohm 1% (200mV / 5.1R = ~39.2mA for 2-parallel WLED strings)
    s.wire_net(u9["3"], "LED_K", 80)
    r19 = s.add_resistor("R19", "5.1R/1%", 840, 270, vertical=True, description="Backlight Current Sense (~40mA)")
    s.add_wire([(840, 320), r19["1"]])
    s.add_junction(840, 320)
    s.wire_gnd(r19["2"], dy=-10)

    # Right: Capacitive Touch Panel FPC (J4) + ESD (D5)
    s.add_section_box(1070, 360, 1520, 1070, "4. Capacitive Touch Panel (I2C1, GT911/FT5426)")
    j4 = s.add_connector(
        "J4", "CTP_6P_FPC", "FPC-6P-0.5mm", 1340, 990,
        [
            ("1", "VDD_3V3"),
            ("2", "GND"),
            ("3", "I2C1_SCL"),
            ("4", "I2C1_SDA"),
            ("5", "TP_INT"),
            ("6", "TP_RST"),
        ],
        pins_on_left=True, width=110, pin_pitch=30,
        description="6-Pin 0.5mm Capacitive Touch FPC Connector", mpn="FPC-6P-0.5mm",
    )
    s.wire_pwr(j4["1"], "VCC3V3_SYS", dx=-40, dy=10)
    s.wire_gnd(j4["2"], dx=-20, dy=-10)
    s.wire_net(j4["3"], "I2C1_SCL", -70)
    s.wire_net(j4["4"], "I2C1_SDA", -70)
    s.wire_net(j4["5"], "TP_INT", -70)
    s.wire_net(j4["6"], "TP_RST", -70)

    c40 = s.add_capacitor("C40", "100nF", 1480, 930, vertical=True, description="Touch VDD Decoupling")
    s.wire_pwr(c40["1"], "VCC3V3_SYS", dy=10)
    s.wire_gnd(c40["2"], dy=-10)

    d5 = s.add_ic(
        "D5", "SRV05-4", "SOT23-6", 1140, 720, 90,
        [("1", "IO1"), ("2", "GND"), ("3", "IO2")],
        [("6", "IO4"), ("5", "VN"), ("4", "IO3")],
        pin_pitch=25, description="4-Line ESD Protection for Capacitive Touch", mpn="SRV05-4",
    )
    s.wire_net(d5["1"], "I2C1_SCL", -30)
    s.wire_gnd(d5["2"], dx=-10, dy=-10)
    s.wire_net(d5["3"], "I2C1_SDA", -30)
    s.wire_net(d5["6"], "TP_INT", 30)
    s.wire_pwr(d5["5"], "VCC3V3_SYS", dx=20, dy=10)
    s.wire_net(d5["4"], "TP_RST", 30)

    s.add_note_box(
        1070, 120, 1520, 330,
        "DISPLAY & TOUCH NOTES",
        [
            "- MIPI DSI pairs: 100 ohm diff impedance, +/-5 mil intra-pair.",
            "- J3 pinout is representative 40P MIPI; MUST verify against",
            "  the exact 6-inch 1080P panel datasheet before PCB layout.",
            "- MP3302 R19=5.1R sets ~40mA; adjust to match panel I_LED.",
            "- I2C1 pull-ups (2.2k) are placed on Sheet 2.",
        ],
    )
    return s


# ==============================================================================
# SHEET 4: Gigabit Ethernet (GMAC0 RGMII + RTL8211F-CG + HR911130A)
# ==============================================================================
def build_sheet4() -> SchDoc:
    s = SchDoc("04_Gigabit_Ethernet.SchDoc", "1000BASE-T Gigabit Ethernet (RTL8211F-CG + HR911130A)", 5, 7)

    # Left: U6E (RK3568 GMAC0 RGMII)
    s.add_section_box(40, 120, 420, 1070, "1. RK3568 GMAC0 (RGMII, VCCIO4=3.3V)")
    u6e = s.add_ic(
        "U6", "RK3568 (GMAC0)", "FCBGA-636-19x19", 110, 1030, 160,
        [],
        [
            ("F28",  "GMAC0_TXD0"),
            ("G27",  "GMAC0_TXD1"),
            ("C27",  "GMAC0_TXD2"),
            ("C28",  "GMAC0_TXD3"),
            ("D27",  "GMAC0_TXCLK"),
            ("G28",  "GMAC0_TXEN"),
            ("",     ""),
            ("F27",  "GMAC0_RXD0"),
            ("H25",  "GMAC0_RXD1"),
            ("E27",  "GMAC0_RXD2"),
            ("E28",  "GMAC0_RXD3"),
            ("B28",  "GMAC0_RXCLK"),
            ("F24",  "GMAC0_RXDV"),
            ("",     ""),
            ("H24",  "GMAC0_MDC"),
            ("H23",  "GMAC0_MDIO"),
            ("AH26", "PHY_RSTn/G0B7"),
            ("AE24", "PHY_INTn/G0A6"),
        ],
        pin_pitch=25, description="RK3568 Part E: GMAC0 RGMII Interface",
        mpn="RK3568", bom_record=False, current_part=5, part_count=8,
    )

    # 22R series damping on TX lines
    tx_nets = [
        ("F28", "R20", "RGMII_TXD0"), ("G27", "R21", "RGMII_TXD1"),
        ("C27", "R22", "RGMII_TXD2"), ("C28", "R23", "RGMII_TXD3"),
        ("D27", "R24", "RGMII_TXC"),  ("G28", "R25", "RGMII_TXCTL"),
    ]
    for pin, rdes, net in tx_nets:
        tx, ty = u6e[pin]
        r = s.add_resistor(rdes, "22R", tx + 40, ty, vertical=False, description=f"{net} Damping")
        s.add_wire([(tx, ty), r["1"]])
        s.wire_net(r["2"], net, 45)

    for pin, net in [
        ("F27", "RGMII_RXD0"), ("H25", "RGMII_RXD1"), ("E27", "RGMII_RXD2"),
        ("E28", "RGMII_RXD3"), ("B28", "RGMII_RXC"),  ("F24", "RGMII_RXCTL"),
        ("H24", "GMAC0_MDC"),  ("H23", "GMAC0_MDIO"),
        ("AH26", "PHY_RSTn"),  ("AE24", "PHY_INTn"),
    ]:
        s.wire_net(u6e[pin], net, 80)

    # Sheet Ports for Sheet 4 (bottom-left)
    for i, (pname, iotype) in enumerate([
        ("GMAC0_TX_BUS", 2), ("GMAC0_RX_BUS", 1), ("GMAC0_MDC", 2),
        ("GMAC0_MDIO", 3), ("PHY_RSTn", 2), ("PHY_INTn", 1),
    ]):
        py = 380 - i * 36
        s.add_port(70, py, pname, io_type=iotype, width=100)
        s.wire_net((170, py), pname, 30)

    # Center: U10 Realtek RTL8211F-CG (QFN-40, all verified pins!)
    s.add_section_box(450, 120, 1020, 1070, "2. Realtek RTL8211F-CG Gigabit PHY (QFN-40)")
    u10 = s.add_ic(
        "U10", "RTL8211F-CG", "QFN-40-5x5", 630, 1030, 170,
        [
            ("18", "TXD0"),
            ("17", "TXD1"),
            ("16", "TXD2"),
            ("15", "TXD3"),
            ("20", "TXC"),
            ("19", "TXCTL"),
            ("",   ""),
            ("25", "RXD0/RXDLY"),
            ("24", "RXD1/TXDLY"),
            ("23", "RXD2"),
            ("22", "RXD3"),
            ("27", "RXC"),
            ("26", "RXCTL"),
            ("",   ""),
            ("13", "MDC"),
            ("14", "MDIO"),
            ("12", "PHYRSTB"),
            ("31", "INTB/PMEB"),
            ("36", "XTAL_IN"),
            ("37", "XTAL_OUT"),
            ("39", "RSET"),
        ],
        [
            ("1",  "MDIP0"),
            ("2",  "MDIN0"),
            ("4",  "MDIP1"),
            ("5",  "MDIN1"),
            ("6",  "MDIP2"),
            ("7",  "MDIN2"),
            ("9",  "MDIP3"),
            ("10", "MDIN3"),
            ("",   ""),
            ("32", "LED0/PHYAD0"),
            ("33", "LED1/PHYAD1"),
            ("34", "LED2/PHYAD2"),
            ("35", "CLKOUT"),
            ("",   ""),
            ("29", "DVDD33"),
            ("28", "DVDD_RG"),
            ("11", "AVDD33_1"),
            ("40", "AVDD33_2"),
            ("30", "REG_OUT"),
            ("21", "DVDD10"),
            ("3",  "AVDD10_1"),
            ("8",  "AVDD10_2"),
            ("38", "AVDD10_3"),
            ("41", "EPAD_GND"),
        ],
        pin_pitch=25, description="10/100/1000M RGMII Ethernet PHY Transceiver", mpn="RTL8211F-CG",
    )

    for pin, net in [
        ("18", "RGMII_TXD0"), ("17", "RGMII_TXD1"), ("16", "RGMII_TXD2"),
        ("15", "RGMII_TXD3"), ("20", "RGMII_TXC"),  ("19", "RGMII_TXCTL"),
        ("25", "RGMII_RXD0"), ("24", "RGMII_RXD1"), ("23", "RGMII_RXD2"),
        ("22", "RGMII_RXD3"), ("27", "RGMII_RXC"),  ("26", "RGMII_RXCTL"),
        ("13", "GMAC0_MDC"),  ("14", "GMAC0_MDIO"),
        ("12", "PHY_RSTn"),   ("31", "PHY_INTn"),
    ]:
        s.wire_net(u10[pin], net, -80)

    # 25MHz Crystal on pins 36/37
    y3 = s.add_crystal("Y3", "25MHz/18pF", 520, 540, footprint="SMD-3225-4P", description="25MHz Ethernet PHY Crystal")
    s.add_wire([u10["36"], (550, u10["36"][1]), (550, 540), y3["3"]])
    s.add_wire([u10["37"], (490, u10["37"][1]), (490, 540), y3["1"]])
    c41 = s.add_capacitor("C41", "18pF", 490, 490, vertical=True, description="25MHz XTAL Cap")
    s.add_wire([(490, 540), c41["1"]])
    s.add_junction(490, 540)
    s.wire_gnd(c41["2"], dy=-10)
    c42 = s.add_capacitor("C42", "18pF", 550, 490, vertical=True, description="25MHz XTAL Cap")
    s.add_wire([(550, 540), c42["1"]])
    s.add_junction(550, 540)
    s.wire_gnd(c42["2"], dy=-10)

    # RSET 2.49k 1%
    r26 = s.add_resistor("R26", "2.49k/1%", 550, 430, vertical=True, description="RTL8211F RSET Reference 1%")
    s.add_wire([u10["39"], (550, u10["39"][1]), r26["1"]])
    s.wire_gnd(r26["2"], dy=-10)

    # MDIO 1.5k pull-up, PHY_RSTn 10k pull-up, PHY_INTn 4.7k pull-up, RXDLY/TXDLY 4.7k strapping
    for idx, (rdes, val, net) in enumerate([
        ("R27", "1.5k", "GMAC0_MDIO"),
        ("R28", "10k",  "PHY_RSTn"),
        ("R29", "4.7k", "PHY_INTn"),
        ("R30", "4.7k", "RGMII_RXD0"),  # RXDLY=1 (2ns)
        ("R31", "4.7k", "RGMII_RXD1"),  # TXDLY=1 (2ns)
        ("R32", "4.7k", "PHY_LED0"),    # PHYAD0=1 (Addr=0x01)
    ]):
        rx = 480 + idx * 85
        r = s.add_resistor(rdes, val, rx, 260, vertical=True, description=f"{net} Pull-up/Strap")
        s.wire_pwr(r["1"], "VCC3V3_SYS", dy=15)
        s.wire_net(r["2"], net, 15)

    # Right side of U10: MDI pairs, LEDs, Power & Internal 1.0V LDO (REG_OUT -> L10 -> PHY_1V0)
    for pin, net in [
        ("1", "MDI0_P"), ("2", "MDI0_N"), ("4", "MDI1_P"), ("5", "MDI1_N"),
        ("6", "MDI2_P"), ("7", "MDI2_N"), ("9", "MDI3_P"), ("10", "MDI3_N"),
        ("32", "PHY_LED0"), ("33", "PHY_LED1"), ("34", "PHY_LED2"),
    ]:
        s.wire_net(u10[pin], net, 80)
    s.add_no_erc(u10["35"][0], u10["35"][1])

    for p in ["29", "28", "11", "40"]:
        s.wire_pwr(u10[p], "VCC3V3_SYS", dx=40, dy=0)

    # REG_OUT -> L10 (2.2uH) -> PHY_1V0
    l10 = s.add_inductor("L10", "2.2uH/1A", 860, u10["30"][1], footprint="IND-2520", description="RTL8211F 1.0V SWR Inductor")
    s.add_wire([u10["30"], l10["1"]])
    s.wire_pwr(l10["2"], "PHY_1V0", dx=30, dy=10)
    c43 = s.add_capacitor("C43", "10uF", 930, u10["30"][1] - 40, vertical=True, description="PHY 1.0V Bulk Cap")
    s.wire_pwr(c43["1"], "PHY_1V0", dy=10)
    s.wire_gnd(c43["2"], dy=-10)

    for p in ["21", "3", "8", "38"]:
        s.wire_pwr(u10[p], "PHY_1V0", dx=40, dy=0)
    s.wire_gnd(u10["41"], dx=20, dy=-10)

    # Right: ESD (D6, D7) & RJ45 w/ Magnetics (J5: HR911130A)
    s.add_section_box(1050, 120, 1520, 1070, "3. RJ45 w/ 1000BASE-T Magnetics (HR911130A) & ESD")
    j5 = s.add_connector(
        "J5", "HR911130A", "RJ45-HR911130A", 1310, 1020,
        [
            ("1",  "TD1+"),
            ("2",  "TD1-"),
            ("3",  "TD2+"),
            ("4",  "TD2-"),
            ("5",  "TD3+"),
            ("6",  "TD3-"),
            ("7",  "TD4+"),
            ("8",  "TD4-"),
            ("9",  "CT_TXRX"),
            ("10", "GND_MAG"),
            ("11", "LED_G_A"),
            ("12", "LED_G_K"),
            ("13", "LED_Y_A"),
            ("14", "LED_Y_K"),
            ("S1", "SHIELD"),
        ],
        pins_on_left=True, width=130, pin_pitch=25,
        description="1000BASE-T RJ45 Jack w/ Integrated Magnetics & LEDs", mpn="HR911130A",
    )
    for pin, net in [
        ("1", "MDI0_P"), ("2", "MDI0_N"), ("3", "MDI1_P"), ("4", "MDI1_N"),
        ("5", "MDI2_P"), ("6", "MDI2_N"), ("7", "MDI3_P"), ("8", "MDI3_N"),
    ]:
        s.wire_net(j5[pin], net, -80)

    # Center tap cap (0.1uF) & GND
    c44 = s.add_capacitor("C44", "100nF/50V", 1250, j5["9"][1] - 20, vertical=True, description="Magnetics Center Tap Cap")
    s.add_wire([j5["9"], (1250, j5["9"][1]), c44["1"]])
    s.wire_gnd(c44["2"], dy=-10)
    s.wire_gnd(j5["10"], dx=-20, dy=-10)

    # Link/Act LEDs
    r33 = s.add_resistor("R33", "470R", 1230, j5["11"][1], vertical=False, description="RJ45 Green LED Limit")
    s.wire_pwr(r33["1"], "VCC3V3_SYS", dy=10)
    s.add_wire([r33["2"], j5["11"]])
    s.wire_net(j5["12"], "PHY_LED1", -60)

    r34 = s.add_resistor("R34", "470R", 1230, j5["13"][1], vertical=False, description="RJ45 Yellow LED Limit")
    s.wire_pwr(r34["1"], "VCC3V3_SYS", dy=10)
    s.add_wire([r34["2"], j5["13"]])
    s.wire_net(j5["14"], "PHY_LED2", -60)

    # Chassis RC isolation (1M // 1000pF 2kV)
    c45 = s.add_capacitor("C45", "1000pF/2kV", 1230, j5["S1"][1] - 30, vertical=True, footprint="C1206", description="Chassis Isolation Cap 2kV")
    s.add_wire([j5["S1"], (1230, j5["S1"][1]), c45["1"]])
    s.wire_gnd(c45["2"], dy=-10)

    # ESD Arrays D6, D7 (SRV05-4)
    d6 = s.add_ic(
        "D6", "SRV05-4", "SOT23-6", 1130, 520, 80,
        [("1", "IO1"), ("2", "GND"), ("3", "IO2")],
        [("6", "IO4"), ("5", "VN"), ("4", "IO3")],
        pin_pitch=25, description="GbE MDI0/1 ESD Array", mpn="SRV05-4",
    )
    s.wire_net(d6["1"], "MDI0_P", -30)
    s.wire_gnd(d6["2"], dx=-10, dy=-10)
    s.wire_net(d6["3"], "MDI0_N", -30)
    s.wire_net(d6["6"], "MDI1_P", 30)
    s.wire_pwr(d6["5"], "VCC3V3_SYS", dx=20, dy=10)
    s.wire_net(d6["4"], "MDI1_N", 30)

    d7 = s.add_ic(
        "D7", "SRV05-4", "SOT23-6", 1130, 380, 80,
        [("1", "IO1"), ("2", "GND"), ("3", "IO2")],
        [("6", "IO4"), ("5", "VN"), ("4", "IO3")],
        pin_pitch=25, description="GbE MDI2/3 ESD Array", mpn="SRV05-4",
    )
    s.wire_net(d7["1"], "MDI2_P", -30)
    s.wire_gnd(d7["2"], dx=-10, dy=-10)
    s.wire_net(d7["3"], "MDI2_N", -30)
    s.wire_net(d7["6"], "MDI3_P", 30)
    s.wire_pwr(d7["5"], "VCC3V3_SYS", dx=20, dy=10)
    s.wire_net(d7["4"], "MDI3_N", 30)

    return s


# ==============================================================================
# SHEET 5: Dual Isolated RS485 (2x ADI ADM2587EBRWZ, 2.5kVrms Signal+Power)
# ==============================================================================
def build_sheet5() -> SchDoc:
    s = SchDoc("05_Isolated_RS485.SchDoc", "Dual Isolated RS485 Channels (2x ADI ADM2587E, 2.5kVrms)", 6, 7)

    # Left: U6F (RK3568 UART3 + UART4)
    s.add_section_box(40, 120, 360, 1070, "1. RK3568 UART3 & UART4 (3.3V)")
    u6f = s.add_ic(
        "U6", "RK3568 (RS485)", "FCBGA-636-19x19", 90, 990, 160,
        [],
        [
            ("E18", "UART3_TX_M0"),
            ("D18", "UART3_RX_M0"),
            ("A19", "RS485_1_DE"),
            ("",    ""),
            ("C20", "UART4_TX_M0"),
            ("F18", "UART4_RX_M0"),
            ("AD4", "RS485_2_DE"),
        ],
        pin_pitch=30, description="RK3568 Part F: Dual UART for Isolated RS485",
        mpn="RK3568", bom_record=False, current_part=6, part_count=8,
    )
    for pin, net in [
        ("E18", "UART3_TX"), ("D18", "UART3_RX"), ("A19", "RS485_1_DE"),
        ("C20", "UART4_TX"), ("F18", "UART4_RX"), ("AD4", "RS485_2_DE"),
    ]:
        s.wire_net(u6f[pin], net, 70)

    # Sheet Ports (bottom-left)
    for i, (pname, iotype) in enumerate([
        ("UART3_TX", 2), ("UART3_RX", 1), ("RS485_1_DE", 2),
        ("UART4_TX", 2), ("UART4_RX", 1), ("RS485_2_DE", 2),
    ]):
        py = 440 - i * 40
        s.add_port(70, py, pname, io_type=iotype, width=100)
        s.wire_net((170, py), pname, 30)

    # Helper to draw one complete isolated RS485 channel (ADM2587E + protection + terminal block)
    def draw_rs485_channel(ch: int, y_top: int, u_des: str, tx_net: str, rx_net: str, de_net: str,
                           j_des: str, jp_des: str, d_des: str, f_a: str, f_b: str, r_base: int, c_base: int):
        iso_gnd = f"GND_ISO{ch}"
        viso = f"VISO_485_{ch}"
        net_a = f"RS485_{ch}_A"
        net_b = f"RS485_{ch}_B"

        s.add_section_box(390, y_top - 430, 1520, y_top, f"{ch+1}. Isolated RS485 Channel {ch} (ADM2587E, 2.5kVrms, Independent {iso_gnd})")

        # Isolation barrier dashed indicator line through center of ADM2587E
        s.add_polyline([(670, y_top - 410), (670, y_top - 30)], color=COLOR_RED, width=1)
        s.add_label(610, y_top - 422, "<-- 2.5kVrms ISOLATION BARRIER -->", font_id=4, color=COLOR_RED)

        u = s.add_ic(
            u_des, "ADM2587EBRWZ", "SOIC-20W", 580, y_top - 40, 180,
            [
                ("2",  "VCC_1"),
                ("8",  "VCC_2"),
                ("4",  "RxD"),
                ("5",  "RE#"),
                ("6",  "DE"),
                ("7",  "TxD"),
                ("1",  "GND1_1"),
                ("3",  "GND1_2"),
                ("9",  "GND1_3"),
                ("10", "GND1_4"),
            ],
            [
                ("12", "VISOOUT"),
                ("19", "VISOIN"),
                ("18", "A_RX+"),
                ("13", "Y_TX+"),
                ("17", "B_RX-"),
                ("15", "Z_TX-"),
                ("11", "GND2_1"),
                ("14", "GND2_2"),
                ("16", "GND2_3"),
                ("20", "GND2_4"),
            ],
            pin_pitch=25, description=f"2.5kVrms Signal+Power Isolated RS485 Transceiver Ch{ch}", mpn="ADM2587EBRWZ",
        )

        # Logic side power & decoupling (3.3V direct interface to RK3568)
        s.add_wire([u["2"], (530, u["2"][1]), (530, u["8"][1]), u["8"]])
        s.add_junction(530, u["2"][1])
        s.wire_pwr((530, u["2"][1]), "VCC3V3_SYS", dx=-30, dy=10)
        c_l1 = s.add_capacitor(f"C{c_base}", "10uF", 420, y_top - 75, vertical=True, description=f"ADM2587E Ch{ch} VCC 10uF")
        s.wire_pwr(c_l1["1"], "VCC3V3_SYS", dy=10)
        s.wire_gnd(c_l1["2"], dy=-10)
        c_l2 = s.add_capacitor(f"C{c_base+1}", "100nF", 465, y_top - 75, vertical=True, description=f"ADM2587E Ch{ch} VCC 100nF")
        s.wire_pwr(c_l2["1"], "VCC3V3_SYS", dy=10)
        s.wire_gnd(c_l2["2"], dy=-10)

        # Logic signals: RxD, RE#+DE tied -> DE_net (w/ 10k pull-down), TxD
        s.wire_net(u["4"], rx_net, -70)
        s.add_wire([u["5"], (530, u["5"][1]), (530, u["6"][1]), u["6"]])
        s.add_junction(530, u["6"][1])
        s.wire_net((530, u["6"][1]), de_net, -60)
        r_de = s.add_resistor(f"R{r_base}", "10k", 450, u["6"][1] - 50, vertical=True, description=f"RS485 Ch{ch} DE Pull-down (RX default)")
        s.add_wire([(470, u["6"][1]), (450, u["6"][1]), r_de["1"]])
        s.add_junction(470, u["6"][1])
        s.wire_gnd(r_de["2"], dy=-10)
        s.wire_net(u["7"], tx_net, -70)

        # Logic GND1 (pins 1, 3, 9, 10)
        s.add_wire([u["1"], (540, u["1"][1]), (540, u["10"][1]), u["10"]])
        s.add_wire([u["3"], (540, u["3"][1])])
        s.add_wire([u["9"], (540, u["9"][1])])
        s.add_junction(540, u["3"][1])
        s.add_junction(540, u["9"][1])
        s.wire_gnd((540, u["10"][1]), dy=-15)

        # Bus side: tie VISOOUT(12) to VISOIN(19) with 10uF + 100nF per datasheet!
        s.add_wire([u["12"], (820, u["12"][1]), (820, u["19"][1]), u["19"]])
        s.add_junction(820, u["12"][1])
        s.wire_pwr((820, u["12"][1]), viso, dx=20, dy=15)
        c_i1 = s.add_capacitor(f"C{c_base+2}", "10uF", 860, y_top - 105, vertical=True, description=f"Ch{ch} VISO 10uF")
        s.wire_pwr(c_i1["1"], viso, dy=10)
        s.wire_gnd(c_i1["2"], dy=-10, name=iso_gnd)
        c_i2 = s.add_capacitor(f"C{c_base+3}", "100nF", 900, y_top - 105, vertical=True, description=f"Ch{ch} VISO 100nF")
        s.wire_pwr(c_i2["1"], viso, dy=10)
        s.wire_gnd(c_i2["2"], dy=-10, name=iso_gnd)

        # Half-duplex tie: A(18)+Y(13) -> RS485_A, B(17)+Z(15) -> RS485_B
        ya = u["18"][1]
        yb = u["17"][1]
        s.add_wire([u["18"], (820, ya), (820, u["13"][1]), u["13"]])
        s.add_junction(820, ya)
        s.add_wire([u["17"], (810, yb), (810, u["15"][1]), u["15"]])
        s.add_junction(810, yb)

        # Failsafe biasing: 560R pull-up on A to VISO, 560R pull-down on B to GND_ISO
        r_pu = s.add_resistor(f"R{r_base+1}", "560R", 960, ya + 40, vertical=True, description=f"Ch{ch} Failsafe Pull-up")
        s.wire_pwr(r_pu["1"], viso, dy=10)
        s.add_wire([(820, ya), (960, ya), r_pu["2"]])
        s.add_junction(960, ya)

        r_pd = s.add_resistor(f"R{r_base+2}", "560R", 960, yb - 45, vertical=True, description=f"Ch{ch} Failsafe Pull-down")
        s.add_wire([(810, yb), (960, yb), r_pd["1"]])
        s.add_junction(960, yb)
        s.wire_gnd(r_pd["2"], dy=-10, name=iso_gnd)

        # Switchable 120-ohm termination (R_term + 2-pin jumper JP)
        r_tm = s.add_resistor(f"R{r_base+3}", "120R", 1030, (ya + yb) // 2 + 15, vertical=True, description=f"Ch{ch} 120R Bus Termination")
        jp = s.add_switch(jp_des, "TERM_EN", 1030, yb - 25, footprint="HDR-2P-2.54mm", description=f"Ch{ch} 120R Termination Jumper")
        s.add_wire([(960, ya), (1030, ya), r_tm["1"]])
        s.add_junction(1030, ya)
        s.add_wire([r_tm["2"], (1030, yb - 10), (1010, yb - 10), (1010, yb - 25), jp["1"]])
        s.add_wire([jp["2"], (1050, yb - 25), (1050, yb), (960, yb)])
        s.add_junction(1050, yb)

        # PTC Resettable Fuses (100mA) in series with A and B
        fa = s.add_resistor(f_a, "PTC_100mA", 1120, ya, vertical=False, footprint="R1206", description=f"Ch{ch} A-Line PTC Fuse")
        fb = s.add_resistor(f_b, "PTC_100mA", 1120, yb, vertical=False, footprint="R1206", description=f"Ch{ch} B-Line PTC Fuse")
        s.add_wire([(1030, ya), fa["1"]])
        s.add_wire([(1050, yb), fb["1"]])

        # SM712-02HTG Asymmetric RS485 TVS (-7V/+12V, SOT-23: 1=A, 2=B, 3=GND_ISO)
        tvs = s.add_ic(
            d_des, "SM712-02HTG", "SOT-23", 1200, yb - 40, 90,
            [("1", "IO1_A"), ("2", "IO2_B")],
            [("3", "GND")],
            pin_pitch=25, description=f"Ch{ch} RS485 Asymmetric TVS (-7V/+12V)", mpn="SM712-02HTG",
        )
        s.add_wire([fa["2"], (1170, ya), (1320, ya)])
        s.add_wire([(1170, ya), (1170, tvs["1"][1]), tvs["1"]])
        s.add_junction(1170, ya)
        s.add_net_label(1220, ya, net_a)

        s.add_wire([fb["2"], (1160, yb), (1320, yb)])
        s.add_wire([(1160, yb), (1160, tvs["2"][1]), tvs["2"]])
        s.add_junction(1160, yb)
        s.add_net_label(1220, yb, net_b)

        s.wire_gnd(tvs["3"], dx=10, dy=-10, name=iso_gnd)

        # Bus GND2 (pins 11, 14, 16, 20)
        s.add_wire([u["11"], (820, u["11"][1]), (820, u["20"][1]), u["20"]])
        s.add_wire([u["14"], (820, u["14"][1])])
        s.add_wire([u["16"], (820, u["16"][1])])
        s.add_junction(820, u["14"][1])
        s.add_junction(820, u["16"][1])
        s.wire_gnd((820, u["20"][1]), dy=-15, name=iso_gnd)

        # 3-pin 3.81mm Pluggable Terminal Block
        j = s.add_connector(
            j_des, f"RS485_CH{ch}_3P", "TERM-3.81mm-3P", 1360, ya + 25,
            [("1", "A(+)"), ("2", "B(-)"), ("3", iso_gnd)],
            pins_on_left=True, width=110, pin_pitch=25,
            description=f"RS485 Channel {ch} 3.81mm Pluggable Terminal Block", mpn="WJ15EDGK-3.81-3P",
        )
        s.add_wire([(1320, ya), j["1"]])
        s.add_wire([(1320, yb), (1320, j["2"][1]), j["2"]])
        s.wire_gnd(j["3"], dx=-20, dy=-15, name=iso_gnd)

    draw_rs485_channel(1, 1070, "U11", "UART3_TX", "UART3_RX", "RS485_1_DE", "J6", "JP1", "D8", "F1", "F2", 35, 46)
    draw_rs485_channel(2, 570,  "U12", "UART4_TX", "UART4_RX", "RS485_2_DE", "J7", "JP2", "D9", "F3", "F4", 40, 50)

    return s


# ==============================================================================
# SHEET 6: USB 2.0 Host, MicroSD Slot, Debug UART2 & User Buttons/LEDs
# ==============================================================================
def build_sheet6() -> SchDoc:
    s = SchDoc("06_USB_Debug_Misc.SchDoc", "USB 2.0 Host, MicroSD Card, UART2 Debug & User Controls", 7, 7)

    # Left: U6G (RK3568 USB + SDMMC0 + UART2)
    s.add_section_box(40, 120, 380, 1070, "1. RK3568 USB2, SDMMC0 & Debug")
    u6g = s.add_ic(
        "U6", "RK3568 (USB/SD)", "FCBGA-636-19x19", 90, 1020, 160,
        [],
        [
            ("P24",  "USB3_HOST1_DP"),
            ("P25",  "USB3_HOST1_DM"),
            ("AF25", "USB_HOST_EN"),
            ("",     ""),
            ("AH24", "UART2_TX_M0"),
            ("AC20", "UART2_RX_M0"),
            ("",     ""),
            ("J25",  "SDMMC0_D0"),
            ("J24",  "SDMMC0_D1"),
            ("H26",  "SDMMC0_D2"),
            ("J23",  "SDMMC0_D3"),
            ("H28",  "SDMMC0_CLK"),
            ("H27",  "SDMMC0_CMD"),
            ("Y22",  "SDMMC0_DET"),
            ("",     ""),
            ("AG27", "LED_SYS/G0A0"),
        ],
        pin_pitch=25, description="RK3568 Part G: USB Host, MicroSD & Debug",
        mpn="RK3568", bom_record=False, current_part=7, part_count=8,
    )
    for pin, net in [
        ("P24", "USB_HOST_DP"), ("P25", "USB_HOST_DM"), ("AF25", "USB_HOST_EN"),
        ("AH24", "UART2_TX_DBG"), ("AC20", "UART2_RX_DBG"),
        ("J25", "SD0_D0"), ("J24", "SD0_D1"), ("H26", "SD0_D2"), ("J23", "SD0_D3"),
        ("H28", "SD0_CLK"), ("H27", "SD0_CMD"), ("Y22", "SD0_DET"),
        ("AG27", "LED_SYS_EN"),
    ]:
        s.wire_net(u6g[pin], net, 70)

    # Sheet Ports (bottom-left)
    for i, (pname, iotype) in enumerate([
        ("USB_HOST_EN", 2), ("UART2_TX_DBG", 1), ("UART2_RX_DBG", 2),
        ("KEY_PWRON", 1), ("NPOR", 3), ("RECOVERY_KEY", 1),
    ]):
        py = 380 - i * 38
        s.add_port(70, py, pname, io_type=iotype, width=100)
        s.wire_net((170, py), pname, 30)

    # Top-Right: USB 2.0 Type-A Host (SY6280AAC + USBLC6-2SC6 + J8)
    s.add_section_box(420, 620, 1520, 1070, "2. USB 2.0 Type-A Host (SY6280AAC 1.0A Limit + USBLC6 ESD)")

    u13 = s.add_ic(
        "U13", "SY6280AAC", "SOT23-5", 560, 1010, 120,
        [("5", "IN"), ("4", "EN"), ("2", "GND")],
        [("1", "OUT"), ("3", "ISET")],
        pin_pitch=30, description="5.5V 2A Programmable Current-Limit Power Switch", mpn="SY6280AAC",
    )
    s.wire_pwr(u13["5"], "VCC5V0_SYS", dx=-40, dy=10)
    c54 = s.add_capacitor("C54", "10uF/10V", 455, 985, vertical=True, footprint="C0603", description="SY6280 Input Cap")
    s.wire_pwr(c54["1"], "VCC5V0_SYS", dy=15)
    s.wire_gnd(c54["2"], dy=-10)
    s.wire_net(u13["4"], "USB_HOST_EN", -60)
    r45 = s.add_resistor("R45", "10k", 520, 890, vertical=True, description="USB_EN Pull-down")
    s.add_wire([(520, 950), r45["1"]])
    s.add_junction(520, 950)
    s.wire_gnd(r45["2"], dy=-10)
    s.wire_gnd(u13["2"], dx=-10, dy=-10)

    # ISET 6.8k -> 1.0A limit
    r46 = s.add_resistor("R46", "6.8k/1%", 740, 900, vertical=True, description="SY6280 ISET (Ilim=1.0A)")
    s.add_wire([u13["3"], (740, u13["3"][1]), r46["1"]])
    s.wire_gnd(r46["2"], dy=-10)

    # VBUS_USB_HOST + 100uF bulk cap
    s.wire_pwr(u13["1"], "VBUS_USB_HOST", dx=90, dy=0)
    c55 = s.add_capacitor("C55", "100uF/10V", 770, 940, vertical=True, footprint="C1206", description="USB Host VBUS Bulk Cap")
    s.add_wire([(770, u13["1"][1]), c55["1"]])
    s.add_junction(770, u13["1"][1])
    s.wire_gnd(c55["2"], dy=-10)

    # USBLC6-2SC6 ESD
    d10 = s.add_ic(
        "D10", "USBLC6-2SC6", "SOT23-6", 940, 980, 100,
        [("1", "IO1"), ("2", "GND"), ("3", "IO2")],
        [("6", "IO1_B"), ("5", "VBUS"), ("4", "IO2_B")],
        pin_pitch=25, description="USB 2.0 ESD Protection", mpn="USBLC6-2SC6",
    )
    s.wire_net(d10["1"], "USB_HOST_DP", -50)
    s.wire_gnd(d10["2"], dx=-10, dy=-10)
    s.wire_net(d10["3"], "USB_HOST_DM", -50)
    s.wire_net(d10["6"], "USB_HOST_DP", 50)
    s.wire_pwr(d10["5"], "VBUS_USB_HOST", dx=30, dy=10)
    s.wire_net(d10["4"], "USB_HOST_DM", 50)

    # J8: USB Type-A Host Connector
    j8 = s.add_connector(
        "J8", "USB-A-HOST", "USB-A-SMD-4P", 1280, 1000,
        [
            ("1", "VBUS_5V"),
            ("2", "D-"),
            ("3", "D+"),
            ("4", "GND"),
            ("5", "SHIELD1"),
            ("6", "SHIELD2"),
        ],
        pins_on_left=True, width=120, pin_pitch=30,
        description="USB 2.0 Type-A Host Receptacle", mpn="USB-A-F-90",
    )
    s.wire_pwr(j8["1"], "VBUS_USB_HOST", dx=-50, dy=10)
    s.wire_net(j8["2"], "USB_HOST_DM", -70)
    s.wire_net(j8["3"], "USB_HOST_DP", -70)
    s.wire_gnd(j8["4"], dx=-20, dy=-10)
    s.wire_gnd(j8["5"], dx=-20, dy=-10)
    s.wire_gnd(j8["6"], dx=-20, dy=-10)

    # Bottom-Center: MicroSD Card Slot (J9)
    s.add_section_box(420, 120, 960, 590, "3. MicroSD (TF) Card Slot (Boot / Image Flash / Field Logs)")
    j9 = s.add_connector(
        "J9", "TF_CARD_SLOT", "TF-PUSH-PUSH", 720, 540,
        [
            ("1", "DAT2"),
            ("2", "CD/DAT3"),
            ("3", "CMD"),
            ("4", "VDD_3V3"),
            ("5", "CLK"),
            ("6", "VSS"),
            ("7", "DAT0"),
            ("8", "DAT1"),
            ("9", "CD_SW"),
            ("S1","SHIELD"),
        ],
        pins_on_left=True, width=120, pin_pitch=25,
        description="Push-Push MicroSD Card Socket", mpn="TF-01A",
    )
    for pin, net in [
        ("1", "SD0_D2"), ("2", "SD0_D3"), ("3", "SD0_CMD"),
        ("7", "SD0_D0"), ("8", "SD0_D1"), ("9", "SD0_DET"),
    ]:
        s.wire_net(j9[pin], net, -70)
    s.wire_pwr(j9["4"], "VCC3V3_SD", dx=-40, dy=10)
    r47 = s.add_resistor("R47", "22R", 660, j9["5"][1], vertical=False, description="SDMMC0 CLK Damping")
    s.add_wire([r47["2"], j9["5"]])
    s.wire_net(r47["1"], "SD0_CLK", -45)
    s.wire_gnd(j9["6"], dx=-20, dy=-10)
    s.wire_gnd(j9["S1"], dx=-20, dy=-10)

    # Pull-ups on SD0 CMD & D0..D3 + decoupling
    for idx, (rdes, net) in enumerate([
        ("R48", "SD0_CMD"), ("R49", "SD0_D0"), ("R50", "SD0_D1"),
        ("R51", "SD0_D2"),  ("R52", "SD0_D3"),
    ]):
        rx = 460 + idx * 80
        r = s.add_resistor(rdes, "10k", rx, 200, vertical=True, description=f"{net} Pull-up")
        s.wire_pwr(r["1"], "VCC3V3_SD", dy=15)
        s.wire_net(r["2"], net, 15)
    c56 = s.add_capacitor("C56", "10uF", 880, 200, vertical=True, description="MicroSD VDD Cap")
    s.wire_pwr(c56["1"], "VCC3V3_SD", dy=15)
    s.wire_gnd(c56["2"], dy=-10)

    # Bottom-Right: Debug UART2 Header (J10), Keys (SW1..3) & LEDs (D11, D12)
    s.add_section_box(990, 120, 1520, 590, "4. Debug UART2, User Buttons & Status LEDs")

    j10 = s.add_connector(
        "J10", "UART2_DBG_3P", "HDR-1x3-2.54mm", 1360, 550,
        [("1", "TXD"), ("2", "RXD"), ("3", "GND")],
        pins_on_left=True, width=90, pin_pitch=25,
        description="Linux Console Debug UART2 (1.5Mbps)", mpn="HDR-1x3-2.54",
    )
    r53 = s.add_resistor("R53", "100R", 1290, j10["1"][1], vertical=False, description="UART2 TX Protection")
    s.add_wire([r53["2"], j10["1"]])
    s.wire_net(r53["1"], "UART2_TX_DBG", -60)
    r54 = s.add_resistor("R54", "100R", 1290, j10["2"][1], vertical=False, description="UART2 RX Protection")
    s.add_wire([r54["2"], j10["2"]])
    s.wire_net(r54["1"], "UART2_RX_DBG", -60)
    s.wire_gnd(j10["3"], dx=-20, dy=-10)

    # Buttons SW1 (Power), SW2 (Reset), SW3 (Recovery)
    for idx, (sw_des, label, net) in enumerate([
        ("SW1", "PWR_KEY",  "KEY_PWRON"),
        ("SW2", "RST_KEY",  "NPOR"),
        ("SW3", "MASKROM",  "RECOVERY_KEY"),
    ]):
        sy = 430 - idx * 65
        sw = s.add_switch(sw_des, label, 1110, sy, description=f"{label} Tactile Button")
        s.wire_net(sw["1"], net, -60)
        s.wire_gnd(sw["2"], dx=20, dy=-10)

    # Status LEDs D11 (Power Green), D12 (System Blue)
    r55 = s.add_resistor("R55", "1k", 1320, 350, vertical=True, description="Power LED Resistor")
    s.wire_pwr(r55["1"], "VCC3V3_SYS", dy=15)
    d11 = s.add_diode("D11", "LED_GREEN", 1320, 290, vertical=True, footprint="LED0603", description="3.3V Power LED", is_led=True)
    s.add_wire([r55["2"], d11["1"]])
    s.wire_gnd(d11["2"], dy=-10)

    r56 = s.add_resistor("R56", "1k", 1420, 350, vertical=True, description="System Status LED Resistor")
    s.wire_net(r56["1"], "LED_SYS_EN", 20)
    d12 = s.add_diode("D12", "LED_BLUE", 1420, 290, vertical=True, footprint="LED0603", description="System Heartbeat LED", is_led=True)
    s.add_wire([r56["2"], d12["1"]])
    s.wire_gnd(d12["2"], dy=-10)

    return s


# ==============================================================================
# Project File (.PrjPcb) & BOM CSV
# ==============================================================================
def write_prjpcb(sheets: list[SchDoc]):
    lines = [
        "[Design]",
        "Version=1.0",
        "HierarchyMode=0",
        "CurrentConfigurationName=",
        "TargetOutputMedium=PDF",
        "OutputPath=Output\\",
        "LogFolderPath=",
        "ManagedProjectGUID=",
        "",
    ]
    for i, s in enumerate(sheets, 1):
        lines += [
            f"[Document{i}]",
            f"DocumentPath=schematics\\{s.filename}",
            "AnnotationEnabled=1",
            "AnnotateStartValue=1",
            "AnnotationIndexControlEnabled=0",
            "AnnotateSuffix=",
            "AnnotateScope=All",
            "AnnotateOrder=-1",
            "DoLibraryUpdate=1",
            "DoDatabaseUpdate=1",
            "ClassGenCCAutoEnabled=1",
            "ClassGenCCAutoRoomEnabled=0",
            "ClassGenNCAutoScope=None",
            "DItemRevisionGUID=",
            "GenerateClassCluster=0",
            "",
        ]
    lines += [
        "[Parameter1]",
        "Name=PROJECT_TITLE",
        "Value=RK3568 Portable Communication Debugger",
        "",
        "[Parameter2]",
        "Name=REVISION",
        "Value=V1.0",
        "",
        "[Parameter3]",
        "Name=TARGET_CAD",
        "Value=Altium Designer 15 (ASCII SchDoc v5.0)",
        "",
    ]
    prj_path = os.path.join(OUT_DIR, "RK3568_Comm_Debugger.PrjPcb")
    with open(prj_path, "w", encoding="ascii", newline="") as f:
        f.write("\r\n".join(lines) + "\r\n")
    print(f"Wrote {prj_path}")


def write_bom(sheets: list[SchDoc]):
    grouped = defaultdict(list)
    for s in sheets:
        for item in s.bom_items:
            key = (item["Comment"], item["MPN"], item["Footprint"], item["Description"])
            grouped[key].append(item["Designator"])

    bom_path = os.path.join(OUT_DIR, "BOM_RK3568_Comm_Debugger.csv")
    with open(bom_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Item", "Designator", "Quantity", "Comment", "MPN", "Footprint", "Description"])
        for idx, ((comment, mpn, fp, desc), des_list) in enumerate(sorted(grouped.items(), key=lambda kv: kv[1][0]), 1):
            w.writerow([idx, ", ".join(des_list), len(des_list), comment, mpn, fp, desc])
    print(f"Wrote {bom_path} ({len(grouped)} unique BOM lines, {sum(len(v) for v in grouped.values())} total parts)")


def main():
    sheets = [
        build_sheet0(),
        build_sheet1(),
        build_sheet2(),
        build_sheet3(),
        build_sheet4(),
        build_sheet5(),
        build_sheet6(),
    ]
    for s in sheets:
        out_path = os.path.join(SCH_DIR, s.filename)
        s.save(out_path)
        print(f"Wrote {out_path} ({len(s.records)} records, {len(s.bom_items)} BOM items)")
    write_prjpcb(sheets)
    write_bom(sheets)


if __name__ == "__main__":
    main()
