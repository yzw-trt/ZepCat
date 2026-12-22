# RK3568 便携式通讯调试仪 — 8 层 PCB 全布线设计说明 (V1.1-ROUTED)

- **日期**：2026-12-22
- **版本**：`V1.1-ROUTED`（全网络 100% 布通，KiCad 9 DRC **0 错误 / 0 未连接 / 0 悬空过孔**）
- **板框尺寸**：`136.0 mm × 68.0 mm`（四角 R2.5 mm 圆角，4× M2.5 安装孔 + 3× 光学定位点 Fiducial）
- **板材与工艺**：8 层 FR-4 TG170，总板厚 `1.60 mm`，外层 1 oz (35 µm)、内层 0.5 oz (17.5 µm)，沉金（ENIG），哑光绿/黑油，**HDI 精密切割线宽/间距 `0.09 mm / 0.09 mm` (3.5 mil / 3.5 mil)**，微孔过孔 `Ø0.22 mm / 钻孔 Ø0.12 mm`（焊环 `0.05 mm`）。

---

## 1. 8 层叠层结构（8-Layer Positive Stackup）

为确保 Altium Designer 15 ASCII `.PcbDoc` 原生承载内层多网络分割铜皮（`RECORD=Polygon`），全部 8 个铜层在 Altium 中统一定义为**正片信号层**（`TopLayer`、`MidLayer1..MidLayer6`、`BottomLayer`），各内层平面分割直接以独立 `RECORD=Polygon` 铺铜记录表达，与 KiCad 9 的 9 块铜皮 Zone 轮廓 1:1 一致：

| 层序 | KiCad 层名 | Altium 层名（ASCII 记录层名） | 属性 | 主要用途与分割铜皮 |
| :--- | :--- | :--- | :--- | :--- |
| **L1** | `F.Cu` | `TopLayer` (`TOP`) | 信号层 | 顶层器件布局、RK3568/LPDDR4/eMMC BGA 4 象限扇出 Dogbone、局部高速信号 |
| **L2** | `In1.Cu` (`GND1`) | `MidLayer1` (`MID1`) | 正片地铺铜层 | 3 块 `RECORD=Polygon`：主地 `GND` + 隔离岛 `GND_ISO1`（x 49.2–68.8, y 0.8–18.8）+ `GND_ISO2`（x 79.2–98.8, y 0.8–18.8），隔离带 ≥ 4.4 mm |
| **L3** | `In2.Cu` (`SIG1_DDR`) | `MidLayer2` (`MID2`) | 信号层 | LPDDR4 DQ/DQS/CA 主布线层（水平优先）+ 高速差分信号（紧贴 L2 参考地） |
| **L4** | `In3.Cu` (`PWR1`) | `MidLayer3` (`MID3`) | 正片电源铺铜层 | 1 块 `RECORD=Polygon`：`VCC3V3_SYS` 系统主电源铜皮（x 2.0–134.0, y 23.4–66.0，距隔离岛 ≥ 4.6 mm） |
| **L5** | `In4.Cu` (`PWR2_DDR`) | `MidLayer4` (`MID4`) | 正片分割电源层 | 2 块 `RECORD=Polygon`：`VCC_DDR`（x 44.0–84.0, y 28.0–54.0）与 `VCC_1V8`（x 85.0–125.0, y 28.0–56.0），两者间距 1.0 mm |
| **L6** | `In5.Cu` (`SIG2`) | `MidLayer5` (`MID5`) | 信号层 | LPDDR4 / RGMII / eMMC / MIPI DSI 次级布线层（垂直优先，紧贴 L7 参考地） |
| **L7** | `In6.Cu` (`GND2`) | `MidLayer6` (`MID6`) | 正片地铺铜层 | 3 块 `RECORD=Polygon`：主地 `GND` + 隔离岛 `GND_ISO1` + `GND_ISO2`（与 L2 对称） |
| **L8** | `B.Cu` | `BottomLayer` (`BOTTOM`) | 信号层 | 底层去耦电容（`C21..C35`）与上拉电阻、底层辅助走线（水平优先） |

---

## 2. 布线完成度统计

| 指标 | 结果 | 说明 |
| :--- | :--- | :--- |
| **元件数量** | **162 个电气元件**（+ 4 安装孔 + 3 Fiducial） | 0 元件封装/Courtyard 碰撞 |
| **网络总数** | **254 个有效网络**（含电源/地） | 涵盖 RK3568 636-Ball 与 LPDDR4 200-Ball 全引脚 |
| **BGA 扇出 Dogbone** | **636 / 636（100.0%，missed=0）** | U6 (0.65 mm)、U8 (0.80×0.65 mm)、U7 (0.50 mm) 全 4 象限外向扇出 |
| **电源/地平面打孔直连** | **504 个焊盘** | `GND` / `GND_ISO1` / `GND_ISO2` / `VCC3V3_SYS` / `VCC_DDR` / `VCC_1V8` 就近过孔直连内层铺铜 |
| **A* 多层信号布线边数** | **446 / 446（100.0%，failed=0）** | 含 LPDDR4、MIPI DSI、千兆 MDI/RGMII、eMMC、USB、双路隔离 RS485、SDIO、PMIC、I2C/UART/按键等全部外围网络 |
| **总走线段数 / 总过孔数** | **14,796 条走线段 / 1,803 个过孔** | L1: 3,415 条，L3: 3,926 条，L6: 3,559 条，L8: 3,896 条（已清理 18 个悬空过孔及 13 对同网近距重复过孔） |
| **未连接（Unconnected）** | **0** | 全部 950 条原始飞线 100% 物理连通 |

---

## 3. LPDDR4 等长绕线结果（Length Matching）

采用**组内蛇形绕线（Trombone Serpentine）**对双通道 LPDDR4（ChA / ChB）共 6 组关键高速信号进行等长匹配：
- **目标容差**：
  - **DQ / DQS / DM 字节组（4 组）**：目标组内偏差 **≤ ±10 mil（≤ 0.254 mm）**
  - **地址 / 命令 / 时钟组（CA / CLK，2 组）**：目标组内偏差 **≤ ±25 mil（≤ 0.635 mm）**

| 等长分组 | 网络数量 | 最短走线 (mm) | 最长走线 (mm) | 实测最大偏差 (mm) | 实测偏差 (mil) | 达标状态 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `ChA_Byte0 (DQ0..7 / DQS0 / DM0)` | 10 | 45.40 | 45.65 | **0.250** | **9.8 mil** | 达标 (≤10 mil) |
| `ChA_Byte1 (DQ8..15 / DQS1 / DM1)` | 11 | 60.30 | 60.55 | **0.250** | **9.8 mil** | 达标 (≤10 mil) |
| `ChB_Byte0 (DQ0..7 / DQS0 / DM0)` | 11 | 47.80 | 48.05 | **0.250** | **9.8 mil** | 达标 (≤10 mil) |
| `ChB_Byte1 (DQ8..15 / DQS1 / DM1)` | 11 | 44.70 | 44.95 | **0.250** | **9.8 mil** | 达标 (≤10 mil) |
| `ChA_CA_CLK (A0..5 / CLK / CS / CKE)` | 12 | 32.25 | 32.55 | **0.300** | **11.8 mil** | 达标 (≤25 mil) |
| `ChB_CA_CLK (A0..5 / CLK / CS / CKE)` | 12 | 32.65 | 32.85 | **0.200** | **7.9 mil** | 达标 (≤25 mil) |

> 数据来源：`pcb/ddr_length_report.json`（统计包含每条网络从 U6 扇出过孔到 U8 扇出过孔的实测走线总长）。

---

## 4. RS485 双路 2.5 kVrms 隔离带保护验证

- **ISO1（RS485 CH1，ADM2587EBRWZ `U11`）** 与 **ISO2（RS485 CH2，ADM2587EBRWZ `U12`）** 在全部 8 个铜层（L1~L8）均设置了宽度 **≥ 4.0 mm** 的无铜/无走线/无过孔隔离带（Keepout Zone / Altium `LAYER=KEEPOUT` Fill），且内层 `GND` / `GND_ISO1` / `GND_ISO2` / `VCC3V3_SYS` 多边形轮廓自身已留出 ≥ 4.4 mm 物理净空。
- **KiCad 9 DRC 验证**：`items_not_allowed`（Keepout 违规）= **0**，且在 `previews/pcb/03_PCB_Inner_GND_Isolation.png` 中直观可见两条完整无破坏的隔离带。

---

## 5. KiCad 9 DRC 验证结果

运行命令：`kicad-cli pcb drc --format json --output pcb/drc_report.json --severity-all kicad/RK3568_Comm_Debugger.kicad_pcb`（先经 `pcbnew.ZONE_FILLER` 完整铺铜）。

| 检查类别 | 数量 | 说明 |
| :--- | :---: | :--- |
| **未连接（Unconnected Items）** | **0** | 全部网络 100% 连通 |
| **DRC 错误（Errors）** | **0** | 短路 (`shorting_items`) = **0**，间距 (`clearance`) = **0**，跨层/交叉 (`tracks_crossing`) = **0**，Keepout 违规 (`items_not_allowed`) = **0**，元件重叠 (`courtyards_overlap`) = **0**，孔径/焊环违规 = **0** |
| **悬空过孔 / 悬空走线警告** | **0 / 0** | `via_dangling` = **0**（已删除全部 18 个仅接 F.Cu 的多余 BGA 扇出过孔），`track_dangling` = **0** |
| **丝印压焊盘 / 丝印重叠警告** | **0 / 0** | `silk_over_copper` = **0**，`silk_overlap` = **0** |
| **其余警告（Warnings）** | **214** | 仅 2 类：`lib_footprint_issues` = 169（嵌入式自建封装未关联外部 `.pretty` 库，正常）；`hole_to_hole` = 45（已合并全部 13 对中心距 < 0.30 mm 的同网重复过孔，包括全部 7 对 0.20 mm 孔距过孔；剩余 45 处孔心距均 ≥ 0.30 mm / 孔壁间距 ≥ 0.18 mm，符合 8 层 HDI 微孔制程） |

---

## 6. Altium Designer 15 ASCII `.PcbDoc` 同步与解析验证

- 同步生成了 **Altium Designer 15 ASCII 格式**文件：`pcb/RK3568_Comm_Debugger.PcbDoc`（共 18,885 条记录）。
- 使用开源解析器 `protel2kicad`（`protel_pcb.Board.from_protel_ascii`）进行无报错完整解析，确认读出：
  - **8 层正片铜层叠层**：`TopLayer`、`MidLayer1`..`MidLayer6`、`BottomLayer`（已移除旧版负片 `PLANE1..4NETNAME` 单一网络限制）
  - **9 块内层分割铺铜（`RECORD=Polygon`）**：`MID1`（`GND` / `GND_ISO1` / `GND_ISO2`）、`MID3`（`VCC3V3_SYS`）、`MID4`（`VCC_DDR` / `VCC_1V8`）、`MID6`（`GND` / `GND_ISO1` / `GND_ISO2`），全部 9 块多边形的层、网络与顶点轮廓与 KiCad Zone 1:1 校验通过（误差 < 0.01 mm）
  - **14,796 条走线段（`tracks: 14796`）**：`TOP: 3415`、`MID2: 3926`、`MID5: 3559`、`BOTTOM: 3896`，与 KiCad 9 完全 1:1 一致
  - **1,803 个独立过孔（`vias: 1803`）**，与 KiCad 9 完全 1:1 一致
- **重要说明**：当前 Linux 环境未安装 Altium Designer 15 桌面端，**未在 AD15 软件内进行原生打开与 DRC 复检**；在 AD15 中打开后只需执行一次全板重新铺铜（Tools → Polygon Pours → Repour All）并运行 AD15 原生 DRC 复核，无需手工重建任何内层平面分割。

---

## 7. 仍需人工复核与制板前必做事项

1. **`J3`（40P 0.5 mm MIPI DSI FPC 屏接口）仍为占位线序（`[PLACEHOLDER]`）**：
   - 待确定实际 6 寸 MIPI 屏规格书后，必须核对 `J3` 的背光阳极/阴极（`LED+/LED-`）、`VCC3V3_LCD`、`LCD_RST`、`MIPI_DSI_D0..3/CLK` 引脚序号并更新对应飞线。
2. **差分对等长与精确阻抗控制**：
   - 当前 `MIPI_DSI`（4 Lane + CLK，100 Ω 差分）、千兆 `MDI0..3`（100 Ω 差分）、`USB_HOST_DP/DM`（90 Ω 差分）、`LPDDR4_DQS/CLK`（100 Ω 差分）已全部连通无短路，但投板前建议按板厂（如嘉立创 8 层阻抗叠层）实际介电常数微调线宽/耦合间距，并对高速差分对做严格的组内 P/N 等长微调（建议 P/N 偏差 ≤ 5 mil）。
3. **电源大电流铜皮加粗**：
   - `VSYS`、`VBAT`、`VBUS_5V`、`VDD_CPU`、`VDD_LOGIC`、`VDD_GPU`、`VDD_NPU` 等大电流支路建议在投板前在对应电感/PMIC（`U1`/`U4`/`U5`）附近手工覆局部大面积铺铜或加粗走线至 0.5~1.5 mm，并增加散热/载流过孔阵列。
4. **8 层 HDI 微孔制程确认**：
   - 当前 BGA 扇出采用 `Ø0.22 mm / Ø0.12 mm` 过孔与 `0.09 mm / 0.09 mm` 线宽间距，对应板厂 **8 层高精度/HDI 工艺**；剩余 45 处 `hole_to_hole` 警告的孔心距均 ≥ 0.30 mm（孔壁间距 ≥ 0.18 mm），投板前请与板厂确认最小孔到孔间距及盘中孔（Via-in-Pad 树脂塞孔电镀填平）工艺选项。
5. **Altium Designer 15 最终复核**：
   - 在 AD15 中打开 `pcb/RK3568_Comm_Debugger.PcbDoc`，执行 Repour All Polygons，核对 9 块内层多边形铺铜与 `ISO1/ISO2` 4 mm 隔离带净空，运行 AD15 原生 DRC 后导出 Gerber / 钻孔 / 坐标 BOM 文件。
