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

## 用 Skill 由 Agent 驱动（网页表单交付）

不想手动填 Abaqus 对话框时，可使用配套 Skill `type3-vessel-cad`（本仓库 `skill/` 目录）：

1. 将 `skill/` 目录复制到 Agent 的 skills 目录（如 `~/.agents/skills/type3-vessel-cad/`）。
2. 对 Agent 说"生成一个三型储氢瓶"（或直接给出尺寸）——Agent 自动探测环境并打开网页表单。
3. 表单与 Abaqus 插件 GUI 同一套字段、按默认值预填，改完点"生成请求"，窗口自动关闭。
4. Agent 收到参数后自动完成预检与交付：`.cae`、STEP、全剖面 DXF；装了 AutoCAD 还会附带 DWG。

![Skill 网页参数表单](manual/img/form_preview.png)
