# Type-Ⅲ Vessel Builder

**Type-Ⅲ Vessel Builder** 是一款用于快速生成 **Ⅲ 型（金属内胆纤维全缠绕）储氢气瓶** 一体化金属瓶身的 Abaqus/CAE 参数化建模插件。

插件左侧集中输入几何尺寸，顶部可在 **2D 轴对称（默认）** 与 **3D 实体（可自定义扇区角）** 之间切换，右侧随窗口大小实时绘制带尺寸标注的剖面图。除了在 Abaqus/CAE 中直接建模，项目也可配合 `type3-vessel-cad` Skill 在本地网页表单中填写参数，直接生成 `.cae`、STEP、全剖面 DXF 与可选 DWG。

> created by IY, China University of Petroleum (East China)
> 禁止商用 / Non-commercial use only

## 效果预览

| 界面实时剖面预览（椭球封头，k = 1.2） | Abaqus 建模极部放大 |
| :---: | :---: |
| ![界面实时剖面预览](type3_schematic_semiellipsoidal.png) | ![Abaqus 极部截面放大](manual/img/render_pole_zoom.png) |

| 半球封头（k = 1） | 椭球封头（k = 1.2） | 等张力封头（α₀ = 5°） |
| :---: | :---: | :---: |
| ![半球封头模型](manual/img/render_hemispherical_iso.png) | ![椭球封头模型](manual/img/render_semiellipsoidal_iso.png) | ![等张力封头模型](manual/img/render_isotensoid_iso.png) |

### CAD 交付物预览

**STEP 实体渲染（360° 整周，默认参数）**

![STEP 实体渲染](manual/img/render_step_360.png)

**CAD 全剖面草图（DXF，±r 镜像 + 中心线 + 尺寸标注）**

![CAD 全剖面草图](manual/img/dxf_full_profile.png)

## 安装与打开

1. 将仓库中的插件文件放入 Abaqus 插件目录（如 `<Abaqus安装目录>\plugins\type3_vessel_builder\` 或 `%USERPROFILE%\abaqus_plugins\type3_vessel_builder\`）。
2. 启动 Abaqus/CAE，点击顶部菜单 **Plug-ins → Type-III Vessel Builder** 打开建模对话框。
3. 加载异常时，可查看插件目录下的 `type3_load.log` 与 `type3_gui_load.log`。

## 怎么用

长度与直径单位均为 mm，角度单位为度，椭球比无量纲，气瓶两端共用一组尺寸。

- **选择维度与封头**：在顶部标签页选择 `2D Axisymmetric` 或 `3D Solid`，在 `Head type` 中选择椭球封头 `Ellipsoidal` 或等张力封头 `Isotensoid`。
- **查看参数提示**：点击任意输入框旁的 **?** 按钮，可查看该参数的具体含义、预置值与填写范围。
- **实时预览与校验**：右半栏实时显示整瓶、封头折边与瓶口肩部的标注剖面，其中 `l2` 表示封头弧深。左侧灰色字段实时显示反算结果，参数不满足几何条件时左栏会给出提示。
- **生成模型**：确认预览无误后点击 `OK` 或 `Apply`，Abaqus/CAE 会自动建出单个一体化金属瓶身 Part（`Vessel`）。

## 各参数说明

| 界面参数 | 预置值 | 含义与填写方法 |
|---|---:|---|
| `2D Axisymmetric` / `3D Solid` | `2D` | 轴对称分析选 2D，实体或扇区建模选 3D。 |
| `Sector angle` | `10°` | 仅 3D 标签页可填，范围 `0 < θ ≤ 360°`。填 `360` 生成完整气瓶。 |
| `Head type` | `Ellipsoidal` | 椭球封头显示 `k`，等张力封头显示 `a0`。 |
| `k` Ellipsoid ratio | `1.2` | 椭球径向半轴与轴向半轴之比。填 `1` 得到半球封头。筒径相同时，`k` 越大封头越浅。 |
| `a0` Angle | `5°` | 等张力封头的赤道缠绕角，仅等张力封头可填。若提示轨迹到不了极孔，请减小角度或在接口允许时增大 `Di`。 |
| `D` Barrel OD | `373` | 筒身外径，填直筒段外圆直径。筒身内径 `D − 2 × t1` 须大于瓶口外径 `Do`。 |
| `t1` Wall | `6` | 直筒段壁厚，填正值，且不大于主封头壁厚 `tk`。 |
| `l1` Barrel length | `1120` | 两个封头赤道之间的筒身段长度，包含两端的折边渐变段。 |
| `L` Overall | 随封头反算 | 两端瓶口端面间的整瓶总长。已知总长时，取消勾选 `Drive overall length with Ln` 后再填写 `L`。 |
| `Ln` Straight neck | `23` | 外侧直颈轴向净长，量取外肩圆角切点到端面外圆角切点。直接控制瓶口伸出长度时勾选 `Drive overall length with Ln`。 |
| `tk` Dome wall | `12` | 主封头的恒定法向壁厚，至少等于筒身壁厚 `t1`。 |
| `Lk` Knuckle length | `100` | 每端自赤道向筒身一侧过渡的渐变长度，壁厚从 `tk` 线性过渡到 `t1`，范围 `5` 至 `l1/2 − 5`。 |
| `Di` Neck ID | `44` | 瓶口孔壁直段内径，按实际接口孔径填写。 |
| `Do` Neck OD | `74` | 瓶口外侧直段外径，须大于 `Di` 且小于筒身内径 `D − 2 × t1`。 |
| `Rnf` Outer radius | 随封头反算 | 连接外直颈与封头外轮廓的圆角半径。已知圆角时，取消勾选 `Drive outer radius with shoulder S` 后再填正值。 |
| `S` Axial shoulder | `32` | 在半径 `Do/2` 处，从实际内表面量到外肩圆角与直颈切点的轴向距离。直接控制肩厚时勾选 `Drive outer radius with shoulder S`。 |
| `Rp` End fillet | `0` | 瓶口端面内外两缘圆角。填 `0` 保留直角，填正值时须小于 `(Do − Di)/4`。 |
| `Rb` Bore fillet | `5` | 瓶口孔壁与封头内表面的过渡圆角。填 `0` 保留折角，收到无法相切提示时减小半径。 |

### 驱动切换与预置恢复

界面默认勾选 `Drive overall length with Ln`（用 `Ln` 反算总长 `L`）与 `Drive outer radius with shoulder S`（用 `S` 反算外圆角 `Rnf`），两组开关可独立切换。

例如要建立总长 `1540 mm`、肩厚保持 `32 mm` 的半椭球气瓶，只需取消勾选 `Drive overall length with Ln` 并输入 `1540`，保持 `S` 为 `32`，即可在左侧灰色框查看自动算出的 `Ln` 与 `Rnf`。

点击 **Restore geometry preset** 可将当前封头类型恢复为预置尺寸与默认驱动方式（椭球 `k` 恢复为 `1.2`，3D 扇区角保持当前设置）。

| 封头类型 | 预置反算总长 L (mm) | 预置肩颈外圆角 Rnf (mm) |
|---|---:|---:|
| 椭球，`k = 1`（半球） | `1583.33` | `25.26` |
| 椭球，`k = 1.2` | `1524.44` | `24.42` |
| 等张力，`a0 = 5°` | `1446.28` | `21.43` |

## 用 Skill 由 Agent 驱动（网页设计器 + 无头交付）

配套 Skill `type3-vessel-cad`（本仓库 `skill/` 目录，本机 skills-hub 已安装）与 `type4-step-vessel-cad` 内部构造一致：同一份 `serve_form.py` / `form.html`（`skill_config.py` 接线），同一套请求 JSON、预检、警告确认与 `delivery_result.json`。

1. 将 `skill/` 目录复制或链接到 Agent 的 skills 目录（本机为 `C:\Users\Administrator\skills-hub\type3-vessel-cad`）。目录内自带完整 Abaqus 插件包 `plugin\`（`type3_plugin.py`、`type3_builder_db.py`、`type3_preview.py`、`type3_builder_kernel.py`、`type3_inputs.py`、`type3_delivery.py`、`type3_cad.py`、`type3_export_dwg.py`、示意图），**无需克隆仓库即可运行**；它同时是无头交付引擎。要把 GUI 插件装进 Abaqus，对 Agent 说“把 type3 插件装到 Abaqus”（执行 `skill\install_plugin.ps1`，默认复制到 `<Abaqus根>\plugins\type3_vessel_builder`，重启 Abaqus/CAE 后菜单出现 Type-III Vessel Builder）。`probe.ps1` 自动查找 Abaqus 与 Python 3.8+，也可用环境变量 `TYPE3_ENTRY` / `TYPE3_ABAQUS` / `TYPE3_PYTHON` 指定。
2. 对 Agent 说“用 type3-vessel-cad 打开设计器，做一个三型储氢瓶”（或直接给尺寸）——Agent 探测环境、起本地服务并打开页面。
3. 页面里改参数即可实时看剖面（内联 SVG 形变过渡、真下标标注），点“生成模型”后后台执行 Abaqus 建模与 CAD 导出，页面显示进度/日志与结果校验。
4. 交付：`.cae`、3D `<model>_vessel.stp` / 2D `<model>_vessel_section.stp`、`<model>_sketch.dxf`（真实 LINE/ARC/POLYLINE + 尺寸/引线/参数表）、`preview.png`、`<model>_params.json`、可选 DWG、`delivery_result.json`。也可由 Agent 直接写请求 JSON 走 CLI：`type3_delivery.py describe|precheck|cad|build`。

Skill 表单默认值取内核默认（D=373、t1=6、l1=1120、L=1520、k=1.2、tk=10、Lk=100、Di=44、Do=74、Rnf=28、Rp=0、Rb=5；默认 2D 轴对称），并提供“由直颈长 Ln 反算总长 / 由轴向肩厚 S 反算外圆角”两个互斥开关。旧版请求键（顶层 `modelDim` / `angle`）与旧参数记录仍兼容。

![Skill 网页设计器](manual/img/form_preview.png)
其他用户注意：只需 Windows + PowerShell + 系统 Python 3.8+（建议 `pip install pillow` 出 `preview.png`，`pip install pywin32` 配合 AutoCAD 出 DWG）。Abaqus/CAE 仅 CAE/STEP 需要，未检测到时页面自动禁用 CAE/STEP、只出 DXF（及 DWG）；无 Pillow 时实时剖面与其余产物不受影响；无 AutoCAD/pywin32 时 DWG 记 `PARTIAL`。