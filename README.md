# Type-Ⅲ Vessel Builder（三型储氢气瓶参数化建模插件）

Abaqus/CAE 参数化建模插件，用于快速生成 **Ⅲ 型（金属内胆纤维全缠绕）储氢气瓶**
的一体化金属瓶身几何。V1.2 的左侧是共用的几何输入，顶部选择 **2D 轴对称（默认）**
或 **3D 实体（可自定义扇区角）**。右半栏随窗口尺寸绘制带尺寸的剖面，左半栏可独立滚动。

依据文献：张宜凯《车载复合材料储氢气瓶优化设计与失效模式研究》（大连理工大学，2024）
第 2 章 Ⅲ 型瓶设计参数与图 2.5 内胆尺寸。图 3.3 提供了按直径输入、标注肩部厚度
的界面参考。

> created by IY, China University of Petroleum (East China)
> 禁止商用 / Non-commercial use only

---

## 安装

已安装到：`E:\ABAQUS2025\plugins\type3_vessel_builder\`
（开发源码：`F:\abaqus_temp\Type-Ⅲ-Vessel-Builder\`）

启动 Abaqus/CAE 后，菜单 **Plug-ins → Type-III Vessel Builder**。
加载异常时查看插件目录下 `type3_load.log`（注册）与 `type3_gui_load.log`（对话框）。

## 输入尺寸与预览

长度和直径填 mm，角度填度，椭球比无量纲。两个瓶端共用一组尺寸。
点击输入框旁的 **?** 查看对应参数的含义、预置值和填写条件。
右半栏显示整瓶、封头与折边、瓶口与肩部的带标注剖面，图中的 `l2` 表示封头弧深。反算尺寸在左侧灰色字段中查看。
输入不满足几何条件时，左栏显示相应提示。

| 界面项 | V1.2 初始值 | 含义与填写方法 |
|---|---:|---|
| 2D Axisymmetric / 3D Solid | 2D | 轴对称分析选 2D，实体或扇区建模选 3D。 |
| Sector angle | 10° | 仅 3D 页填写，范围 `0 < θ ≤ 360°`。填 360° 建完整气瓶。 |
| Head type | Ellipsoidal | 椭球 **Ellipsoidal** 显示 `k`，等张力 **Isotensoid** 显示 `a0`。 |
| `k` Ellipsoid ratio | 1.2 | 椭球的径向半轴与轴向半轴之比。填 `1` 得到半球。筒径相同时，`k` 越大，封头越浅。 |
| `a0` Angle | 5° | 等张力封头的赤道缠绕角，仅等张力可填。角度受极孔直径约束，提示轨迹到不了极孔时，减小角度或在接口允许时增大 `Di`。 |
| `D` Barrel OD | 373 | 筒身外径，填直筒段外圆直径。筒身内半径为 `D/2 − t1`。 |
| `t1` Wall | 6 | 直筒段壁厚。输入正值，且筒身内径要大于瓶口外径 `Do`。 |
| `l1` Barrel length | 1120 | 两个封头赤道之间的筒身段长度，包含两端的折边渐变段。 |
| `L` Overall | 随封头反算 | 两端瓶口端面间的整瓶长度。已知总长时取消勾选 **Drive overall length with Ln**，再填 `L`。 |
| `Ln` Straight neck | 23 | 外侧直颈的轴向净长，从外肩圆角切点量到端面外圆角切点。需要直接控制瓶口伸出长度时勾选 **Drive overall length with Ln**，再填 `Ln`。 |
| `tk` Dome wall | 12 | 主封头的法向壁厚，至少等于 `t1`。 |
| `Lk` Knuckle length | 100 | 每端自赤道向筒身一侧的渐变长度，壁厚从 `tk` 过渡到 `t1`。填写范围为 5 至 `l1/2 − 5`。 |
| `Di` Neck ID | 44 | 瓶口孔壁直段的内径，填实际接口孔径。 |
| `Do` Neck OD | 74 | 瓶口外侧直段的外径，须大于 `Di`。直颈径向壁厚为 `(Do − Di)/2`。 |
| `Rnf` Outer radius | 随封头反算 | 连接外直颈和封头外轮廓的圆角半径。已知圆角时取消勾选 **Drive outer radius with shoulder S**，再填为正值。 |
| `S` Axial shoulder | 32 | 在半径 `Do/2` 处，从实际内表面到外肩圆角与直颈切点的轴向距离。需要直接控制肩厚时勾选 **Drive outer radius with shoulder S**，再填 `S`。 |
| `Rp` End fillet | 3 | 瓶口端面内外两缘用同一圆角。填 0 保留折角，正值须小于 `(Do − Di)/4`。 |
| `Rb` Bore fillet | 5 | 瓶口孔壁与封头内表面的过渡圆角。填 0 保留折角，收到无法相切的提示时减小半径。 |

默认编辑 `Ln` 和 `S`，插件据此反算 `L` 和 `Rnf`。两组输入可独立切换。
例如做总长 1540 mm 的半椭球瓶且沿用预置肩厚，切换到 `L` 驱动、输入 1540，保持 `S` 为 32，
再在左栏查看计算出来的直颈长度和外圆角。

| 封头 | 预置总长 L (mm) | 肩颈外圆角 Rnf (mm) |
|---|---:|---:|
| 椭球，k = 1（半球） | 1589.33 | 25.26 |
| 椭球，k = 1.2 | 1530.44 | 24.42 |
| 等张力 | 1452.28 | 21.43 |

**Restore geometry preset** 恢复当前封头类型的预置尺寸及 `Ln`、`S` 驱动方式。椭球的 `k` 恢复为 1.2，扇区角沿用 3D 页的设置。

脚本接口接受 `barrelOuterDiameter`、`neckInnerDiameter`、`neckOuterDiameter`、
`neckStraightLength` 和 `shoulderThickness`。传入时用于换算对应尺寸。原有
`barrelRadius`、`boreRadius`、`neckWallThickness`、`overallLength`、`neckFillet` 仍可使用。
参数 JSON 的 `params` 保存计算后的等效几何参数，`designInputs` 和 `derived` 分别保存
设计输入和计算读数。

## 几何模型（与四型瓶插件的差异）

Ⅲ 型瓶为全金属结构，**瓶口（boss）与内胆是一体件**，因此：

- 只生成 **一个 Part（`Vessel`）**，一条闭合子午线回路；没有 Ⅳ 型瓶的
  Liner/Boss 双部件、粘结界面与布尔合并选项；
- 内表面（承压面）光滑：筒身内圆 + 封头内曲线 + 极孔孔壁（孔壁与内曲线的
  近正交折角带 `R_bf` 过渡圆角，双相切；`R_bf=0` 时为直角）；
- 外表面：封头段恒厚 `t_k`（法向偏置，垂直于封头曲面）→ 折边渐变段（线性
  `t_k → t1`）→ 筒身恒厚 `t1` → 颈圆角 `R_nf` → 颈外壁 → 极孔端面
  （端面两角带 `r_pf` 圆角，与孔壁/颈壁相切；`r_pf=0` 时为直角）；
- 具体的封头构件（阀门座、接口细节等）后续再设计，当前先提供整体瓶身。

### 封头曲线

| 选项 | 内曲线 | 参数 |
|---|---|---|
| Ellipsoidal | 椭球 `r(z)=R·√(1−(z/b)²)`，`b=R/k` | 椭球比 `k` 默认 1.2，`k=1` 为半球 |
| Isotensoid | 等张力测地线 ODE 数值积分 | 赤道缠绕角 α0（需极孔 r0 大于轨迹回折半径，闭式判据 `r_min=(R/2)(√(1+4r_cl²/(R²−r_cl²))−1)≈R·sinα0`） |

### 折边（非均匀渐变厚度过渡，结合封头形状）

- `t_k` 为主封头恒定法向厚度，对应文献的最大边界段厚度。文献参考值取 10 mm，
  V1.2 界面预置取 12 mm。
- `L_k`（折边长度）：自赤道向筒身侧延伸的线性渐变段长度（默认 100 mm，
  对应文献"边界部分长度 100 mm"）；
- 放置在筒身侧的原因：椭球比 2 时封头深度 b=R/k≈90 mm < L_k=100 mm，
  渐变段在封头侧放不下，且与文献图 2.5(a) 中 100 mm 标注于筒身端部一致。

### 脚本参考参数（文献图 2.5 和图 3.9）

| 参数 | 符号 | 默认值 | 文献出处 |
|---|---|---|---|
| 筒身内半径 | R | 180.5 | 外径 373、壁厚 6 |
| 筒身段长度 | l₁ | 1120 | 含两端折边段 |
| 筒身壁厚 | t₁ | 6 | Barlow 方程圆整 |
| 总长 | L | 1520 | 两端极孔端面间距。使用本表其他参数建半球时可指定 1570 mm |
| 椭球比 | k | 1.2 | 复现图 2.5(a) 实测比例（深封头+短瓶口 ~40mm，封头占端部区约 78%）；论文文字"默认 2"与图不自洽，k 在 GUI 中可调（论文分析范围 1.2~2，疲劳最优 1.5） |
| 折边厚度 | t_k | 10 | 最大边界段厚度最优解 |
| 折边长度 | L_k | 100 | 边界部分长度（标注于筒身端部内侧） |
| 极孔半径 | r₀ | 22 | 内径 Φ44（图 3.9 薄壁颈实测比例） |
| 颈壁厚 | t₄ | 15 | 瓶口外径 Φ74 = 2(r₀+t₄)，图 3.9 长颈薄壁 |
| 颈圆角 | R_nf | 28 | 宽肩过渡的经验初值。界面预置的圆角由轴向肩厚约束计算 |
| 瓶口端面圆角 | r_pf | 3 | 端面两角圆角（孔口侧+口缘侧，两端对称；经验值，无文献出处）。论文图 2.5(a) 瓶口凸台画直角且未标圆角（尺寸示意图简化），图 3.9 FE 接头管端部不可辨；真实内胆瓶口必带圆角（成形防裂、疲劳防裂纹源），故按工程惯例设默认 3mm，用户可输入，0=直角 |
| 孔口过渡圆角 | R_bf | 5 | 孔壁↔封头内曲线近正交折角（预置设计折角约 84°）的过渡圆角，与孔壁直线和内曲线双相切（经验值，无文献出处；命名与作用对齐四型瓶同位置参数 R_bf）。真实内胆该处为圆滑过渡；0=直角（图 2.5(a) 示意画法），`derived['boreFilletResidual']` 记录相切质量 |
| 赤道缠绕角 | α₀ | 5 | 测地线默认（需 r₀ ≥ r_min） |

### 设计折角与不连续（如实说明，非缺陷）

- **线性折边两端**：封头外曲线↔折边、折边↔筒身外圆各留设计折角
  `atan((t_k−t1)/L_k)`（预置 4/100 ≈ 2.29°）——文献"可看作线性"的直接后果，
  `derived['knuckleKinkDeg']` 给出实际值；
- **孔壁↔封头内曲线**：近正交折角（预置约 84°，`derived['boreCornerDeg']`，
  为未倒角设计参考值）——默认由 `R_bf=5` 过渡圆角倒圆（双相切，材料侧切除
  微小尖角）；`R_bf=0` 时保持直角（图 2.5(a) 示意画法）；
- **颈壁↔封头外曲线**：R_nf 圆弧的圆心高度和切点从封头外轮廓的连续线段求解，
  半径残差保存在 `derived['filletResidual']`。CAE 边端点
  半径残差与真实样条切向复核见 `tests/audit_20261118/independent_measurements.py`）。

### 尺寸诊断阈值（advisory，只提示不拦截）

几何合法但偏离工程惯例的参数（如极薄壁、超厚封头、陡折边、超长颈）建模照常，
输出 warning 提示。**阈值归因分两类**（见内核 `DIAG_THRESHOLDS` 注释）：
- **经验提示阈值**（本插件约定，可配置，无文献出处）：壁厚下限 2 mm、
  折边坡度 0.15、颈直段上限 100 mm；
- **文献参考值**（仅描述文献预置参考模型，作比较基准而非通用限值）：
  t1=6（Barlow 圆整）、t_k∈[6,14]@t1=6（→ 比较量 tk/t1≤2.33）、坡度 0.04、
  瓶口 stub≈40 mm。

## 测试

```bash
# 纯 Python 几何测试（无需 Abaqus）
python tests/test_profile.py

# CAD 导出测试（纯 Python，无需 Abaqus：DXF 结构/参数记录/paramsFile 一致性/非法输入）
python -I tests/test_cad_export.py

# Abaqus 原生界面与预览检查（在 CAE 中显示插件对话框）
abaqus cae noStartupDialog guiTester=tests/dialog_smoke_gui.py

# Abaqus 内核建模冒烟测试（脚本参考尺寸和界面预置各 6 例）
abaqus cae noGUI=tests/abaqus_smoke.py     # 结果见 smoke_result.log，失败时进程退出码 1

# 尺寸审计（4 预置 × 2D/3D + k=2 显式 + 360° + 4 个极端尺寸组合，真实 CAE 边采样）
abaqus cae noGUI=tests/abaqus_dimensions_audit.py   # 写 tests/audit_20261118/
python tests/audit_20261118/independent_measurements.py   # 独立量测边与夹角
```

历史验收（2026-11-18 审计轮和 2026-11-22 CAD 导出、瓶口圆角轮）：Abaqus
冒烟 6/6（退出码 0）；封头恒厚法向壁厚 CAE 实测 ≈10.00 mm；尺寸审计 13/13 建模成功
（含极端尺寸，几何有效 + 诊断提示）；连接折角实测与容差记录见
`tests/audit_20261118/ISSUES_AND_ACCEPTANCE.md`。瓶口圆角（r_pf=3 端面两角 +
R_bf=5 孔口过渡）加入后 REFERENCE_VOLUME 更新为 12334994.0 mm³（两参数置 0 精确
回到旧值 12337626.0，逐级可复现：12336175.9 → 12334994.0）；CAD 导出验收 2/2
（360°+10°：STEP 回环重导入体积偏差 ≤1.1e-6；360° 对 REFERENCE 偏差 2.3e-6；
10° 楔形 = Pappus×10/360）；DXF→DWG 转换实测通过（AutoCAD 2022）。

## ZCode 和 Agent 交付

`type3-vessel-cad` Skill 收集产物、封头与尺寸信息，再将一份 JSON 请求交给
`type3_delivery.py`。入口可生成 CAE、STEP 和全剖面 DXF。选择 DWG 时用配套脚本转换 DXF。

新建封头与 Abaqus 界面共用两种设置。椭球使用 `headType="semiellipsoidal"` 和 `ellipRatio`（k 默认 1.2），
等张力使用 `headType="isotensoid"` 和 `alpha0Deg`（默认 5°）。在 Agent 中说「半球」即按下例生成。

```json
{
  "outputs": ["cae", "step", "dxf"],
  "modelDim": "3D",
  "angle": 10,
  "outputRoot": "F:/abaqus_temp/交付",
  "params": {"modelName": "Hemisphere_10deg", "headType": "semiellipsoidal", "ellipRatio": 1}
}
```

在脚本所在目录运行。`--plan` 输出实际生效的总长、圆角、建模维度和角度。

```powershell
python -I type3_delivery.py --request request.json --plan
abaqus cae noGUI=type3_delivery.py -- --request request.json
# 仅 DXF 时，可直接使用系统 Python
python -I type3_delivery.py --request request.json
```

新建请求默认使用 V1.2 界面几何预置、3D 和 360°。需要复用时加 `paramsFile`。入口读取
原记录的参数和角度，支持旧 `hemispherical` 请求和参数记录。用 `params` 指定这次的改动，用 `angle` 显式覆盖角度。
相对路径以请求文件所在目录为准。每次交付创建一个模型名子目录，重名时加序号。
`delivery_result.json` 汇总文件路径和验收结果，`*_params.json` 可供下次复用。

## CAD 导出（DXF / STEP，独立入口，与 GUI 对话框无关）

内核提供独立导出入口 `export_cad(**kw)`：**STEP 按实际输入角度**（`revolveAngle`，
默认 360 = 全周；任意角度如 10 = 楔形扇区）旋转实体导出，同时输出**全剖面 DXF 草图**
（±r 镜像 + 中心轴线 + GEOM/DIM/CENTER 图层，尺寸 L/l1/R/t1/tk/Lk/l2/r0/t4/R_nf/k/α0
锚点全部由 params/derived 实时计算）。DXF 为 R12/ASCII、单位 mm、坐标系 X=轴向、Y=半径。

```bash
# DXF 纯 Python 直出（无需 Abaqus）
python -I tests/export_dxf.py [params.json]

# STEP + DXF + 参数记录（Abaqus noGUI，含 STEP 回环重导入验收）
abaqus cae noGUI=tests/export_cad.py                            # 内置 360° 与 10° 两用例
abaqus cae noGUI=tests/export_cad.py -- path/xxx_params.json    # 用已有参数记录
```

产物在 `cad/`（或 `cadOutDir`）：`<model>_<角度>deg.stp`、`<model>_profile.dxf`、
`<model>_params.json` 与 `export_cad_result.json`（回环校验结果）。

**参数记录（一致性锚点）**：`build_vessel` 与 `export_cad` 成功后均落盘
`<modelName>_params.json`。在 CAE GUI 里建模后想出 CAD，把该 JSON 以
`paramsFile=` 传给 `export_cad`，即可严格复用建模那次的参数——三种产物
（Abaqus 模型 / DXF / STEP）同源一致，不会分叉（同一参数两次导出的 DXF
逐字节相同，`tests/test_cad_export.py` 覆盖此性质）。

DXF 目检可用 `python -I tests/render_dxf_preview.py cad/xxx_profile.dxf`
（matplotlib 渲染 PNG），或直接用 AutoCAD 打开。

**DWG 形式**（需要本机 AutoCAD，实测 AutoCAD 2022 可用）：

```bash
python -I tests/export_dwg.py cad/TypeIII_Vessel_profile.dxf cad/TypeIII_Vessel.dwg
```

转换调用 AutoCAD COM 文档接口，保存后回读 DWG 并校验模型空间实体数。

## 文件

| 文件 | 用途 |
|---|---|
| `type3_plugin.py` | 插件注册（菜单项） |
| `type3_builder_db.py` | GUI 对话框、尺寸驱动切换及建模前检查 |
| `type3_builder_kernel.py` | 几何内核（纯 Python 轮廓生成 + CAE 建模入口 + CAD 导出入口） |
| `type3_delivery.py` | Agent 请求入口，统一建模参数及交付记录 |
| `type3_preview.py` | 使用同一轮廓绘制预览与尺寸标注（Abaqus 2025 自带 Pillow） |
| `type3_schematic_*.png` | 三种封头的预置参考图 |
| `make_schematics.py` | 从预览绘图模块重新生成预置参考图 |
| `tests/` | 几何测试、CAD 导出测试/runner（`export_cad.py`、`export_dxf.py`、`test_cad_export.py`、`render_dxf_preview.py`）与 Abaqus 冒烟测试 |
