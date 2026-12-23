# ZepCat
便携协议调试器

# RK3568 便携式通讯调试器硬件原理图工程

面向 Linux + Qt 应用开发的便携式通讯调试器硬件原理图工程，采用 **Altium Designer 15 兼容的 ASCII `.SchDoc`（v5.0）** 与 `.PrjPcb` 工程格式交付，同时提供全部 7 页原理图的 SVG/PNG/PDF 预览图及同步生成的物料清单（BOM）。

> **说明**：本项目仅包含硬件原理图设计，不含软件开发。

---

## 1. 工程目录与文件清单

| 路径 | 说明 |
| :--- | :--- |
| `RK3568_Comm_Debugger.PrjPcb` | Altium Designer 工程文件（引用 7 页层次化原理图） |
| `schematics/00_Top_Level.SchDoc` | 顶层层次化原理图（6 个子模块 Sheet Symbol 与跨页信号互联） |
| `schematics/01_Power_Battery_Charging.SchDoc` | 电源树、USB-C 快充（BQ25895）、3.7V/8000mAh 电池与电量计（CW2015）、5V 升压（TPS61230A）、CPU Buck（TCS4525）、RK809-5 PMIC |
| `schematics/02_RK3568_Core_DDR_eMMC.SchDoc` | RK3568 最小系统（24MHz 时钟、复位、I2C、电源域、32GB eMMC 5.1、4GB LPDDR4） |
| `schematics/03_Display_MIPI_Touch.SchDoc` | 6 英寸 1080P MIPI DSI 4-lane 屏接口、MP3302 背光升压驱动、I2C 电容触摸接口与 ESD |
| `schematics/04_Gigabit_Ethernet.SchDoc` | 千兆以太网（RK3568 GMAC0 RGMII + Realtek RTL8211F-CG + HR911130A 磁耦 RJ45 + ESD） |
| `schematics/05_Isolated_RS485.SchDoc` | 两路完全独立隔离 RS485（2× ADI ADM2587E 2.5kVrms 信号+电源一体隔离、可切 120Ω 终端、SM712 TVS、PTC、3.81mm 端子） |
| `schematics/06_USB_Debug_Misc.SchDoc` | 1 路 USB 2.0 Type-A Host（SY6280AAC 1.0A 限流 + USBLC6 ESD）、MicroSD 卡槽、UART2 调试串口、电源/复位/MaskROM 按键与状态 LED |
| `BOM_RK3568_Comm_Debugger.csv` | 与原理图同步导出的物料清单（162 颗器件） |
| `previews/RK3568_Comm_Debugger_All_Sheets.pdf` | 全部 7 页原理图合并 PDF 预览 |
| `previews/00_Top_Level.png` ~ `06_USB_Debug_Misc.png` | 各页高分辨率 PNG 预览图（另有同名 `.svg` / `.pdf`） |
| `scripts/` | 原理图生成脚本（`altium_builder.py`、`generate_project.py`）与独立 ERC/渲染验证脚本（`verify_and_render.py`） |

---

## 2. 关键器件选型与数据手册核实

| 模块 | 选型型号 | 封装 | 选型理由与核实情况 |
| :--- | :--- | :--- | :--- |
| **主控 SoC** | **Rockchip RK3568** | FCBGA-636 | 四核 Cortex-A55，原生支持 1080P MIPI DSI、双千兆 GMAC、多路 UART、Linux + Qt 生态成熟；关键接口球位已核实自《RK3568 Datasheet V2.4》 |
| **主 PMIC** | **Rockchip RK809-5** | QFN-68 (7×7mm) | RK3568 官方配套 PMIC，集成 5 路 Buck + 9 路 LDO + 32.768kHz RTC，直接支持单节锂电 `VSYS` 输入；全部 68 脚已核实自《RK809 Datasheet V1.7》 |
| **CPU 核压 Buck** | **TCS4525** | CSP-12/QFN | 3A I2C 可编程降压芯片，为 `VDD_CPU` 提供动态调压（DVFS）；可与 `SYR837PKC` 互换 |
| **内存** | **MT53E1G32D2FW-046** | FBGA-200 | 单颗 32-bit 4GB LPDDR4，占板面积远小于双颗 DDR4，适合 6 英寸手持机紧凑布局 |
| **存储** | **KLMAG1JETD-B041** | FBGA-153 | 32GB eMMC 5.1（HS400，1.8V VCCQ），满足 Linux + Qt 及现场日志存储 |
| **USB-C 充电管理** | **TI BQ25895** | WQFN-24 (4×4mm) | 5A 单节锂电开关充电器，带 NVDC 动态电源路径管理（`VSYS`）、I2C 控制、NTC 温控，支持 5V/3A 或 9V/2A 快充；全部 24 脚已核实自 TI SLUSC88C |
| **电池电量计** | **CellWise CW2015** | TDFN-8 (2×3mm) | Rockchip 平台常用低成本 I2C 锂电电量计，Linux 主线/SDK 驱动完善 |
| **5V 系统升压** | **TI TPS61230A** | VQFN-7 (2×2mm) | 5V/2.4A 高效同步升压，`VSYS`→`VCC5V0_SYS`，为 USB Host 和背光驱动供电；7 脚已核实自 TI 官方手册 |
| **背光驱动** | **MPS MP3302DJ** | TSOT23-5 | 40V/1.3A WLED 升压驱动，单线 PWM 调光（接 RK3568 `PWM4`）；5 脚已核实自 MPS 手册 |
| **千兆以太网 PHY** | **Realtek RTL8211F-CG** | QFN-40 (5×5mm) | 工业/嵌入式最成熟 RGMII 千兆 PHY，内置 1.0V SWR；全部 40 脚已核实自《RTL8211F Datasheet V1.7》 |
| **网络接口** | **HanRun HR911130A** | RJ45 磁耦 | 集成 1000BASE-T 网络变压器与双色指示灯，节省 PCB 面积 |
| **双路隔离 RS485** | **2× ADI ADM2587EBRWZ** | SOIC-20W | 集成 **2.5kVrms 信号隔离 + isoPower 隔离电源**，无需外挂 B0505S 砖块电源，支持 3.3V 直接对接 RK3568 UART，最高 500kbps（轻松覆盖 115200bps）；全部 20 脚已核实自 ADI Rev.D |
| **RS485 保护** | **SM712-02HTG + 100mA PTC** | SOT-23 + 1206 | 专用非对称 -7V/+12V RS485 TVS 防浪涌 + 自恢复保险丝 + 跳线可切 120Ω 终端电阻 |
| **USB 限流与 ESD** | **SY6280AAC + USBLC6-2SC6** | SOT23-5 + SOT23-6 | `R46=6.8kΩ` 设定 1.0A 限流保护，防止外设短路拖垮整机；引脚均已核实自官方手册 |

---

## 3. 电源树与电池容量/续航估算

### 3.1 电源树架构
- **输入**：USB-C 5V/3A（CC1/CC2 接 5.1kΩ 下拉，支持 BC1.2/9V 快充）→ **BQ25895** → 动态电源路径 **`VSYS` (3.5V–4.35V)** + 电池 **`VBAT` (3.0V–4.2V)**。
- **主系统电源**：
  - `VSYS` → **TPS61230A** → `VCC5V0_SYS` (5.0V/2.4A)：供 USB Host (`SY6280AAC`) 与 LCD 背光 (`MP3302DJ`)。
  - `VSYS` → **TCS4525** → `VDD_CPU` (0.8V–1.15V/3A，I2C0 DVFS)。
  - `VSYS` → **RK809-5**：
    - `BUCK1` → `VDD_LOGIC` (0.9V)
    - `BUCK2` → `VDD_GPU` (0.9V)
    - `BUCK3` → `VCC_DDR` (1.1V, LPDDR4)
    - `BUCK4` → `VCC3V3_SYS` (3.3V，供系统 IO、千兆 PHY、双路 ADM2587E 逻辑侧、触摸)
    - `BUCK5` → `VCC_1V8` (1.8V，供 eMMC VCCQ、LPDDR4 VDD1、IO)
    - `LDO1/2/4/6/7/9` → `VCC_1V8_PMU`、`VCC_0V9_PMU`、`VCC3V3_SD`、`VCC1V8_MIPI`、`VCC0V9_MIPI`、`VCC3V3_LCD`。
- **隔离电源**：两路 **ADM2587E** 内置独立 `isoPower` 隔离 DC-DC，各自生成 `VISO_485_1`/`GND_ISO1` 与 `VISO_485_2`/`GND_ISO2`，**主系统与两路 RS485 之间、两路 RS485 彼此之间均实现 2.5kVrms 电气隔离**。

### 3.2 功耗预算与电池容量建议（目标：续航 ≥ 4 小时并留余量）

| 子系统 | 典型工作功耗（调试场景） | 峰值功耗 | 说明 |
| :--- | :---: | :---: | :--- |
| 6 英寸 1080P IPS 屏 + 背光 | 1.8 W | 2.6 W | 50%~70% 室内典型亮度（背光是最大功耗项） |
| RK3568 + 4GB LPDDR4 + eMMC | 2.0 W | 3.5 W | 运行 Linux + Qt 通讯调试界面、串口/网口收发 |
| 千兆以太网（RTL8211F 1000M 活动） | 0.45 W | 0.6 W | 百兆或未插网线时降至 ~0.15W |
| 两路隔离 RS485（2× ADM2587E） | 0.55 W | 1.1 W | 115200bps 常规轮询（双路满载发送约 1.1W） |
| USB 2.0 Host 外设（U 盘/键鼠） | 0.25 W | 0.5 W | 轻载外设（未接时 ~0W） |
| **板级负载合计** | **~5.05 W** | **~8.3 W** | — |
| **计入电源转换效率（~85%）** | **~5.95 W** | **~9.8 W** | 电池端实际输出功率 |

- **4 小时所需能量**：`5.95 W × 4 h = 23.8 Wh`（按 3.7V 标称电压折合约 `6430 mAh`）。
- **推荐电池规格**：**3.7V 8000mAh（29.6 Wh）单节并联（1S2P）聚合物锂电池**（例如两片 4000mAh 扁平软包电芯，尺寸约 110×60×8mm，正好贴合 6 英寸屏背面）。
- **预期续航**：
  - 典型全功能调试（亮屏 60% + 千兆网 + 双路 RS485 活动）：`29.6 Wh × 0.90（可用放电深度） / 5.95 W ≈ 4.5 小时`；
  - 常规间歇调试（亮度 40%~50% 或仅启用部分接口）：**5.5 ~ 6.5 小时**；
  - 配合 BQ25895（5V/3A 15W 或 9V/2A 18W 充电），约 2.5~3 小时可充至 80%+。

---

## 4. 外壳与板卡尺寸建议

- 典型 6 英寸 1080×1920 窄边框 IPS 液晶模组外形约为 **138mm × 68mm**。
- 建议主板采用 **6 层或 8 层高密度 PCB（推荐 8 层以便 LPDDR4 与 MIPI 完整参考地平面）**，板框控制在 **140mm × 70mm** 以内，与屏幕背靠背堆叠，电池夹在屏与主板（或主板背面）之间，外壳边框可控制在单边 3~4mm 以内。
- 隔离 RS485 的 `GND_ISO1`、`GND_ISO2` 区域需在 PCB 所有层挖空铜皮，保持 **≥ 2.5mm ~ 4mm 爬电距离与电气间隙**（紧贴 ADM2587E SOIC-20W 跨距）。

---

## 5. 验证方式与结果

1. **开源 Altium 解析与渲染验证（`vadmium/python-altium`）**：
   - 使用独立开源 Altium 解析器 `altium.py` 解析全部 7 个 ASCII `.SchDoc` 文件，成功输出全部 7 页 SVG，并经 `cairosvg` 渲染为高分辨率 PNG 与合并 PDF；逐页目检全部 7 张预览图并完成布局修正。
2. **电气规则与层级一致性检查（`scripts/verify_and_render.py`）**：
   - 校验结果：**0 错误**，168 个器件位号唯一，**699 个器件引脚 0 悬空**（2 个刻意未用引脚已加 `No-ERC` 标记），顶层 6 个 Sheet Symbol 与子页 Port 100% 匹配，`WEIGHT` 与 `OWNERINDEX` 全部合规。
3. **关于 AD15 实机打开的诚实说明**：
   - 本环境为 Linux 沙箱，未安装 Windows 版 Altium Designer 15，**因此未在 AD15 实机中打开验证**；文件严格遵循 Protel/Altium Schematic Capture Ascii File Version 5.0 规范（`|HEADER=...` 管道键值格式），理论上 AD15 可直接打开。

---

## 6. 投板前必须核对的事项（待核对清单）

1. **LPDDR4 完整 200 球展开**：`02_RK3568_Core_DDR_eMMC.SchDoc` 中为保持可读性，LPDDR4 采用按通道分组总线视图；进入 PCB Layout 前，需参照 Rockchip RK3568 EVB 参考设计完整展开 `MT53E1G32D2FW` 全部 200 球、核对 DQ 字节内位交换（bit-swap）规则并补充全部电源去耦电容。
2. **RK3568 完整 636 球符号**：当前原理图画出了所有核心功能球位与代表性电源/地引脚；制作正式 `.SchLib`/`.PcbLib` 时建议直接导入 Rockchip 官方提供的 RK3568 Altium 符号与封装库，确保全部电源/地引脚（含未用模块电源域）按手册要求正确供电或接地。
3. **6 英寸 1080P 屏具体型号的 FPC 线序与背光参数**：不同屏厂的 40-pin 0.5mm FPC 定义差异很大，确定具体屏幕型号后必须逐脚核对 `J3` 线序、确认背光 LED 串并联数（调整 `R19` 设定恒流值）及确认屏供电时序。
4. **eMMC 5.1 料号与多球电源**：确定具体 eMMC 料号（如三星/江波龙/闪迪）后，按其 JEDEC FBGA-153 规格书核实所有 `VCC`/`VCCQ`/`VSS` 球位。
5. **HR911130A 磁耦与 LED 引脚**：不同批次/替代料号的 RJ45 磁耦中心抽头与 11–14 脚 LED 极性偶有差异，下单采购后需对照实物规格书复核 `J5`。
6. **TCS4525 封装与设备树地址**：若采购更易获取的 `SYR837PKC` 替代 `TCS4525`，需同步更新其封装与 Linux 设备树（DTS）中的 `vdd_cpu` I2C 地址。
7. **RS485 收发方向控制**：当前采用 GPIO（`RS485_1_DE` / `RS485_2_DE`）控制半双工方向（Linux 串口驱动原生支持 `rs485-rts-active-high`）；如需免软件控制的纯硬件自动收发切换，可在 `TXD` 与 `DE/RE#` 间增加三极管/单稳态自动换向电路。

---

## 7. 如何在 Altium Designer 15 中打开

1. 将整个 `rk3568-debugger` 目录复制到 Windows 电脑。
2. 启动 Altium Designer 15，点击 **File → Open Project...**，选择 `RK3568_Comm_Debugger.PrjPcb`。
3. 在左侧 Projects 面板中依次双击 `schematics\00_Top_Level.SchDoc` 及各子页即可浏览。
4. 如需保存为 AD15 默认二进制格式：打开各 `.SchDoc` 后点击 **File → Save As...**，保存类型选择 **Binary Schematic Document (*.SchDoc)** 覆盖保存即可。
5. 如打开时提示图纸边界或字体告警，在 **Design → Document Options** 中确认纸张为 `A3 Landscape` 即可正常显示。

---

## 外壳

外壳模型位于 `enclosure/`，详见 [enclosure/README.md](enclosure/README.md)。

- Blender 文件：`enclosure/ZepCat_Enclosure.blend`
- STL 文件：
  - `enclosure/stl/ZepCat_Front_Frame.stl`
  - `enclosure/stl/ZepCat_Back_Cover.stl`
  - `enclosure/stl/ZepCat_Button_Caps_x3.stl`
- 渲染图：`enclosure/renders/`
