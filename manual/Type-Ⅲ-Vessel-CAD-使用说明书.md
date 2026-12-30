# Type-Ⅲ 储氢气瓶 CAD 导出说明书

`type3-vessel-cad` · Agent 调用

## 1 用途与产物

制作设计 Type-Ⅲ 储氢气瓶的 CAD 图纸与模型：

| 产物 | 文件 | 说明 |
|---|---|---|
| DXF 草图 | `<模型名>_sketch.dxf` | 全剖面图（±r 镜像+中心线+标注），mm |
| STEP | `<模型名>_vessel.stp` | 旋转实体，角度任意（360=全周，10=楔形）；2D 为截面面模型 `_section.stp` |
| Abaqus 模型 | `.cae` | 2D 轴对称 / 3D |
| DWG（可选） | `<模型名>_sketch.dwg` | 需本机 AutoCAD |

三种产物同一套参数，几何一致。无 Abaqus 时仅出 DXF。

![DXF 全剖面](../images/drawing.png)

## 2 使用方法

向 Agent 下达指令：产物（DXF / STEP / .cae / DWG，多选）+ 参数来源（默认 / 参数记录 JSON / 自定义项）。

| 需求 | 指令 |
|---|---|
| 默认参数全套 | 默认参数出 cae+dxf+stp |
| 半球封头 | 半球，出 CAE、STEP 和 DXF |
| 复现已建模型 | 用 xxx_params.json 出 CAD |
| 修改尺寸 | k=1.5、L=1600，出 STEP 和 DXF |
| 仅二维图 | 出 DXF |
| 楔形扇区 | 出 10° 扇区 STEP |
| DWG | 出 DXF 并转 DWG |

选定产物与参数来源后，补齐所需尺寸。生成后查看文件路径和校验结果。

![10度扇区](img/dxf_sector10_preview.png)

## 3 参数

下表列出 Abaqus 插件的几何预置。Skill 默认按总长 1520 mm、封头壁厚 10 mm、颈部外圆角 28 mm 建模。长度和直径填 mm，角度填度。Abaqus 左栏各项的定义和填写步骤见[输入尺寸与预览](../README.md)。

| 左栏尺寸 | 请求字段 | 初始值 |
|---|---|---|
| 封头 | `headType` | 椭球 `semiellipsoidal` 或等张力 `isotensoid` |
| 椭球比 k、赤道角 a0 | `ellipRatio`、`alpha0Deg` | 椭球默认 1.2，填 1 得半球。等张力默认 5° |
| 筒身外径 D、壁厚 t1、筒长 l1 | `barrelOuterDiameter`、`linerThickness`、`barrelLength` | 373、6、1120 |
| 外直颈 Ln、总长 L | `neckStraightLength`、`overallLength` | Ln = 23，L 随封头反算。指定 L 时填写总长 |
| 封头壁厚 tk、折边长度 Lk | `knuckleThickness`、`knuckleLength` | 12、100 |
| 瓶口内径 Di、外径 Do | `neckInnerDiameter`、`neckOuterDiameter` | 44、74 |
| 轴向肩厚 S、肩颈外圆角 Rnf | `shoulderThickness`、`neckFillet` | S = 32，Rnf 随封头反算。指定 Rnf 时填写圆角 |
| 端面圆角 Rp、孔口圆角 Rb | `poleFillet`、`boreFillet` | 0、5 |
| 3D 旋转角 | `sectorAngle` | 填 360° 生成整瓶，填 10° 生成楔形。复用记录时沿用原角度；2D 模型无旋转角 |

![极部](img/render_pole_zoom.png)

| semiellipsoidal | hemispherical | isotensoid |
|---|---|---|
| ![semi](img/render_semiellipsoidal_iso.png) | ![hemi](img/render_hemispherical_iso.png) | ![iso](img/render_isotensoid_iso.png) |

每次使用 Skill 导出后自动保存参数记录 `<模型名>_params.json`；以此为参数来源可精确复现同一几何。

## 4 图纸信息

一体化金属瓶身（内胆+瓶口一体），子午线回路：

```
极孔端面(r_pf) → 颈外壁(t₄) → R_nf 宽肩圆角 → 封头外曲线(恒厚 t_k)
→ 折边渐变段(L_k, t_k→t₁) → 筒身外圆(t₁) → 对称侧 → 筒身内圆
→ 封头内曲线(R_bf 过渡) → 极孔孔壁(r₀) → 极孔端面
```

![示意图](img/type3_schematic_semiellipsoidal.png)

![切面](img/render_section_zoom.png)

## 5 注意

- DXF 内不含中文（R12 格式）；X=轴向、Y=半径。
- 同名交付会创建带序号的目录。

---

> created by IY, China University of Petroleum (East China)
> [MIT License](../LICENSE)
