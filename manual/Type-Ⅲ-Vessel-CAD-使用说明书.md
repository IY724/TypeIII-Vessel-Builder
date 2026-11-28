# Type-Ⅲ 储氢气瓶 CAD 导出说明书

`type3-vessel-cad` · Agent 调用

## 1 用途与产物

制作设计 Type-Ⅲ 储氢气瓶的 CAD 图纸与模型：

| 产物 | 文件 | 说明 |
|---|---|---|
| DXF 草图 | `<模型名>_profile.dxf` | 全剖面图（±r 镜像+中心线+标注），mm |
| STEP | `<模型名>_<角度>deg.stp` | 旋转实体，角度任意（360=全周，10=楔形） |
| Abaqus 模型 | `.cae` | 2D 轴对称 / 3D |
| DWG（可选） | `<模型名>.dwg` | 需本机 AutoCAD |

三种产物同一套参数，几何一致。无 Abaqus 时仅出 DXF。

![DXF 全剖面](img/dxf_full_profile.png)

## 2 使用方法

向 Agent 下达指令：产物（DXF / STEP / .cae / DWG，多选）+ 参数来源（默认 / 参数记录 JSON / 自定义项）。

| 需求 | 指令 |
|---|---|
| 默认参数全套 | 默认参数出 cae+dxf+stp |
| 复现已建模型 | 用 xxx_params.json 出 CAD |
| 修改尺寸 | k=1.5、L=1600，出 STEP 和 DXF |
| 仅二维图 | 出 DXF |
| 楔形扇区 | 出 10° 扇区 STEP |
| DWG | 出 DXF 并转 DWG |

流程：确认产物与参数 → 回显参数表 → 生成 → 返回产物路径与校验结果。

![10度扇区](img/dxf_sector10_preview.png)

## 3 参数

默认值 = 文献底模（张宜凯《车载复合材料储氢气瓶优化设计与失效模式研究》图 2.5 + 图 3.9）。指令中只列与默认不同的项。

| 参数 | 符号 | 默认 | 含义 |
|---|---|---|---|
| `overallLength` | L | 1520 | 总长（两端极孔端面间距） |
| `barrelRadius` | R | 180.5 | 筒身内半径 |
| `barrelLength` | l₁ | 1120 | 筒身段长（含两端折边段） |
| `linerThickness` | t₁ | 6 | 筒身壁厚 |
| `headType` | — | semiellipsoidal | hemispherical / semiellipsoidal / isotensoid |
| `ellipRatio` | k | 1.2 | 椭球比（仅 semiellipsoidal） |
| `alpha0Deg` | α₀ | 5 | 赤道缠绕角（仅 isotensoid） |
| `knuckleThickness` | t_k | 10 | 封头段壁厚（恒厚） |
| `knuckleLength` | L_k | 100 | 折边渐变段长（赤道→筒身线性 t_k→t₁） |
| `boreRadius` | r₀ | 22 | 极孔半径（内径 Φ44） |
| `neckWallThickness` | t₄ | 15 | 颈壁厚（外径 Φ74） |
| `neckFillet` | R_nf | 28 | 颈-封头宽肩圆角 |
| `poleFillet` | r_pf | 3 | 瓶口端面两角圆角（0=直角） |
| `boreFillet` | R_bf | 5 | 孔口-封头内曲线过渡圆角（0=直角） |
| `revolveAngle` | — | 360 | STEP 旋转角（度），10=楔形 |

![极部](img/render_pole_zoom.png)

| semiellipsoidal | hemispherical | isotensoid |
|---|---|---|
| ![semi](img/render_semiellipsoidal_iso.png) | ![hemi](img/render_hemispherical_iso.png) | ![iso](img/render_isotensoid_iso.png) |

每次建模/导出自动保存参数记录 `<模型名>_params.json`；以此为参数来源可精确复现同一几何。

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
- 同名输出文件直接覆盖。
- GUI 对话框截图需人工截取。

---

> created by IY, China University of Petroleum (East China)
> 禁止商用 / Non-commercial use only
