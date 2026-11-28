# 三型瓶尺寸问题与逐项验收

测试日期为 2026-11-18。工作区为 F:\abaqus_temp\Type-Ⅲ-Vessel-Builder，已安装插件目录为 E:\ABAQUS2025\plugins\type3_vessel_builder。

## 修复与验收记录（2026-11-18，逐项）

### 1. GUI k=2 与内核 k=1.2 默认漂移 —— 已修复
- 修改：`type3_builder_db.py` kwK 默认 2.0→1.2（内核 DEFAULT_PARAMS 为兼容基线）；
  k=2 保留显式输入能力（文本框/参数），审计用例 `gui_ellipsoid_k20` 即显式 k=2。
- 校验：新增 `tests/test_db_sync.py`（文本正则提取 GUI 关键字默认值 vs 内核），
  17/17 PASS（含全部 12 个数值关键字、headType、命令目标）；顺带固化上轮已
  修复的 r0=22/t4=15/R_nf=28 同步。
- 实测：`python -I tests/test_db_sync.py` → DB SYNC OK。

### 2. 冒烟实际 4/6 + 诊断脚本半球退出 + README 过期 —— 已修复
- 根因：R_nf=28 宽肩在 L=1520 下半球回钩（几何不可行），smoke/diag 未对齐
  GUI 的半球自动加长 1520→1570。
- 修改：`tests/abaqus_smoke.py` 半球用例 L=1570（注释说明对齐 GUI/_applyHead）；
  `tests/diag_thickness.py` 同步；README R_nf 行 12→28、k 矛盾行（"默认 2"）修正、
  冒烟状态更新。
- 实测：`abaqus cae noGUI=tests/abaqus_smoke.py` 退出码 **0**，结果
  `smoke_result.log` **6/6**（半球 2D/3D L=1570 均成功）；控制台副本
  `tests/audit_20261118/abaqus_smoke_console.log`。

### 3. 参数健壮性 —— 已修复
- 修改（均在 `type3_builder_kernel.py`）：
  - `generate_profile`：未知参数名显式拒绝（错误含参数名与有效参数表）；
    逐参数严格 `float()` 转换失败 → 命名错误；`math.isfinite` 拦截 NaN/±Inf
    （此前 NaN 可通过 `v<=0` 检查进入轮廓结果）；params 非 dict 报错；
  - `build_vessel`：未知关键字检查**前置于 abaqus 导入**（纯 Python 可测，
    拼错参数名立即报错而非静默忽略）；
  - 保留约定：`generate_profile(None)` 与 `generate_profile({})` 均为默认预置。
- 回归：`tests/test_profile.py` 新增 13 项健壮性检查全 PASS（NaN/Inf/字符串/
  None/列表/拼错名/build_vessel 未知 kw/显式 k=2）。

### 4. 尺寸协调性诊断 —— 已补充（提示层，不拦截）
- 修改：内核新增 `DIAG_THRESHOLDS` + 6 类 warning。**归因分两层并在提示文本中
  区分**：经验提示阈值（壁厚 2 mm、坡度 0.15、颈直段 100 mm——本插件约定、
  可配置、无文献出处）与文献参考值（t1=6 Barlow 圆整、t_k∈[6,14]@t1=6 →
  tk/t1≤2.33 为与参考模型的比较量、坡度 0.04、瓶口 stub≈40 mm——仅描述
  文献预置模型，非通用限值）。
- 实测：审计 4 个极端组合全部 BUILT（几何合法、geometry valid）且带命名提示：
  thin_barrel_0001 →"低于经验提示下限…文献参考模型壁厚为 6"；thin_neck_001 →
  颈壁经验下限；thick_dome_60 → 厚度比"比较上限…比较量而非通用限值"+陡坡度；
  steep_taper → 坡度经验阈值+文献 0.04 参考+L_k 比较提示；L=1800 → 颈直段
  经验上限+stub 参考。默认参数零提示。

### 5. 连接切向误差 —— 已修复并按曲线精度验收
- 根因与修改（`type3_builder_kernel.py`）：
  - **内封头赤道**：解析封头原均匀 r 采样（Δr≈1.3 mm）在近平顶段 Δz≈18 mm，
    样条端部切向偏离竖直 → 实测折角 2.27°/3.87°。改为**参数角均匀采样**
    （r=R·cos t, z=b·sin t, n=240，t 终点精确落在极孔；半球=椭圆 b=R 统一路径），
    近赤道弧长均匀。
  - **颈圆角切点**：原离散 argmin 把切点吸附到采样点（偏差达半个采样间距）。
    改为**逐段连续投影 + 圆心-切点不动点迭代**（yc ← yc−(|T−C|−R_nf)），
    收敛残差记录于 `derived['filletResidual']`。
  - **线性折边两端设计折角** `atan((t_k−t1)/L_k)`=2.2906° 属设计不连续，
    如实记录于 `derived['knuckleKinkDeg']` 与本文件；孔壁↔封头内曲线近正交
    折角（设计值 `derived['boreCornerDeg']`=84.16°@k=1.2）为有意不设圆角。
- 实测（`independent_measurements.py` 对真实 CAE 边，getCurvature 精确切向；
  before → after）：

  | 预置 | 内封头赤道 | 外圆角切点 | 外赤道（设计 2.291°） | 孔壁折角 | 折边↔筒身 |
  |---|---|---|---|---|---|
  | 内核 k=1.2 | 2.274→**0.120** | 0.286→**0.040** | 4.564→**2.410** | 84.055→84.074 | **2.2906** |
  | GUI k=2 显式 | 3.870→**0.200** | 1.017→**0.060** | 6.135→**2.490** | 86.425→86.436 | **2.2906** |
  | 半球 L=1570 | 1.888→**0.100** | 0.138→**0.208** | 4.178→**2.390** | 82.877→82.899 | **2.2906** |
  | 等张力 | 0.046→**0.046** | 0.965→**0.025** | 2.336→**2.336** | 88.901→88.901 | **2.2906** |

  验收容差（与采样精度相符，记录于量测输出 meta）：设计光滑接缝（内赤道、
  圆角切点）≤0.5°——实测最大 0.21°（半球切点，样条端部拟合残差量级）；
  设计折角接缝 ≤0.5°——实测偏差 ≤0.20°。
- **切点精度复核（真实 CAE 数据）**：CAE 圆角边端点半径残差 |v−C|−R_nf
  ≤3.6e-07 mm（内核收敛残差 −2.7e-12 mm；差值为 CAE 端点坐标量化精度）。
- **肩部 24~28 mm 解释与复核**：峰值出现在孔壁-封头内曲线折角点，解析式
  `||corner−filletCenter|−R_nf|`（宽肩圆弧到孔壁折角点的最短距离，即上轮
  按需求加入的过渡增厚楔）：解析 24.793/26.350/24.120/27.709 vs CAE 实测
  24.79/26.35/24.12/27.71，偏差 ≤0.003 mm。属设计特征，非缺陷。
- **体积对应**：3D 扇区 vs 2D Pappus×sector/360 比值 1.000001/1.000001/
  1.000158/0.999994（半球 1.6e-4 为既有水平，before 为 1.3e-4，非回归；
  k=1.2/k=2 用例较 before 1.5e-4/2.2e-4 改善）。CAE 边 Pappus vs 内核采样
  Pappus 偏差 ≤6e-6。

### 设计取舍（保留）
- 兼容基线 t1=6、t_k=10、t4=15、R_nf=28、内核 k=1.2 不变；显式 k=2 可用。
- 输出仍为内胆+一体化瓶口的理想化几何：孔壁-封头内曲线保留近正交折角
  （阀座/螺纹/密封槽/缠绕层属后续设计范围）。
- 线性折边设计与其两端设计折角保留（文献"可看作线性"）。
- 诊断层只提示不拦截：几何合法的极端参数保持可用于研究。

### 实测日志与数据路径
- 冒烟：`smoke_result.log`（项目根，6/6，退出码 0）、
  `tests/audit_20261118/abaqus_smoke_console.log`
- 审计：`tests/audit_20261118/abaqus_dimensions.json`（修复后 13/13 BUILT）、
  `abaqus_dimensions_console.log`（退出码 0）、`Dimension_Audit.cae`
- 独立量测：`tests/audit_20261118/abaqus_dimensions_independent_measurements.json`、
  `abaqus_dimensions_volume_crosscheck.json`（修复后）；before 基线证据保留于
  `before/`、`before_*.json`、`before_measurements.json`、
  `before_abaqus_dimensions_independent_measurements.json`（未改动）
- 纯 Python：`python -I tests/test_profile.py` 全 PASS（含 13 项健壮性 + 7 项
  诊断回归）；`python -I tests/test_db_sync.py` DB SYNC OK

### 6. 边界误报：tk=14 触发厚度比舍入阈值 —— 已修复（独立复核发现）
- 现象：knuckleThickness=14、linerThickness=6 时比值 14/6=2.333… 被舍入阈值
  `tkRatioMax=2.33` 判为超限，提示"2.33 高于 2.33"自相矛盾。
- 修改：`DIAG_THRESHOLDS['tkRatioMax']` 改用精确表达式 `14.0/6.0`（注释说明
  舍入值会造成边界误报）；提示文本不变（显示 2.33 为两位小数渲染）。
- 回归：`tests/test_profile.py` 新增边界两项——tk=14 无厚度比提示（精确阈值）、
  tk=15 触发提示；全文件 ALL CHECKS PASSED（退出码 0），日志
  `tests/audit_20261118/test_profile_after_tkratio.log`。
- 说明：tk=14 用例中另出现的"颈直段偏短（15.9 mm）"提示为独立的正确提示
  （宽肩+厚封头占端部区，与厚度比阈值无关），非误报。
- 同步：已复制到 `E:\ABAQUS2025\plugins\type3_vessel_builder\type3_builder_kernel.py`，
  diff 一致。该项仅修正比较精度，其余基线不动。

## 已复现的问题（原始记录，2026-11-18 00:53）

1. 默认参数存在漂移。GUI 的 ellipRatio 为 2.0，内核、README 和示意图为 1.2。相同界面示意对应的实际封头深度和颈长因此不同。统一默认来源，保留显式输入 k=2 的功能。当前内核预置作为兼容基线。
2. 现有冒烟测试实际为 4/6。半球沿用 L=1520 而 GUI 预置切换到 1570，导致两个半球用例失败。diag_thickness.py 同样在半球处退出。README 保留旧的 6/6 结果，默认圆角表仍写 12，当前值为 28。更新测试输入和实际结果，校验进程退出码与结果日志。
3. 参数输入健壮性不足。sectorAngle=NaN 可进入轮廓结果，非法字符串可能泄漏 TypeError，拼错参数名会被忽略或保留为无效字段。对实际使用的数值作类型、有限性和几何关系检查，错误包含参数名。保留 generate_profile(None)、generate_profile({}) 的默认预置调用约定。
4. 尺寸协调性覆盖不足。linerThickness=0.001、neckWallThickness=0.01 均在 Abaqus 生成合法 2D 几何。knuckleThickness=60、neckFillet=80、overallLength=1800，以及 knuckleLength=5、knuckleThickness=40、overallLength=1700 也生成合法几何。补充可解释的厚度比例、渐变坡度与颈长诊断，并给极端组合明确提示。工程厚度阈值需要来源或可配置依据，几何合法参数保持可用于研究。
5. 曲线连接位置连续，切向仍有误差。独立读取 Abaqus Edge.getCurvature 的真实切向得到下表。修复解析封头赤道处的采样与样条端部切向误差，以及颈圆角以离散最近点代替连续切点造成的误差。线性折边两端的设计折角应如实说明。采用与曲线逼近精度相符的验收容差。

| 预置 | 内封头与筒身夹角 | 外圆角与封头夹角 | 外封头与线性折边夹角 | 颈直段 |
|---|---|---|---|---|
| 内核椭球 k=1.2 | 2.274° | 0.286° | 4.564° | 20.076 mm |
| GUI 椭球 k=2 | 3.870° | 1.017° | 6.135° | 77.185 mm |
| 半球 L=1570 | 1.888° | 0.138° | 4.178° | 16.392 mm |
| 等张力 | 0.046° | 0.965° | 2.336° | 55.968 mm |

## 尺寸设计中需要保留的依据

- 已修正的法向偏置有效。独立量测 CAE 样条后，默认纯封头区域厚度约 9.9996～10.0011 mm，筒身为 6 mm，线性折边为 6→10 mm，直颈为 15 mm。
- 宽肩最短内外壁间距的最大值约为 24.12～27.71 mm，位置在内封头与直孔交接附近。这一量测值反映局部肩台形态，需结合结构目标解释厚区。保持既有 t1=6、tk=10、t4=15、Rnf=28 的预置尺寸作为回归基线。
- 当前输出是内胆与一体化瓶口的理想化几何。孔壁与内封头仍为折角。阀座、螺纹、密封槽、缠绕层及承压强度属于进一步设计范围。先核实简化范围与用户当前用途，再判断是否需要增加独立尺寸。

## 验收要求

1. 逐项记录问题、修改理由、涉及文件、实测结果和保留的设计取舍。采用局部修改并复用已有逻辑。
2. 三种 GUI 预置在 2D 和 3D 均成功，另检查椭球 k=2 的显式调用和 360° 旋转。有效几何状态、闭合性、单面或单实体、体积对应关系均须通过。
3. 厚度量测覆盖筒身、折边、封头、肩台和直颈，包含连接点附近及插值区间。使用真实 CAE 曲线交叉核查。误差容差与采样精度一起记录。
4. 覆盖典型参数扰动、极端薄厚、过短或过陡过渡、非法类型、非有限值及参数遗漏。有效参数结果与预置保持一致，几何不成立的组合应有明确错误。
5. 完成后同步已安装插件，校验源码与安装副本一致。通过插件正常入口验证字段值与最终模型的对应关系。

## 基线证据

- before/ 中保留修改前的核心源码、README 和三个测试脚本。
- before_smoke_result.log 保存当前 4/6 的复现结果。
- before_abaqus_dimensions.json 保存 13 个成功建模用例与真实 CAE 边采样。
- before_measurements.json 保存上述真实曲线厚度和夹角量测。
- abaqus_dimensions_audit.py 位于 tests/，可复跑三种预置、k=2、全周和四个极端尺寸组合。

## 本地官方依据

- Edge.getCurvature 的 evaluationPoint 和 tangent 接口见 E:\ABAQUS2025\documention\English\SIMACAEKERRefMap\simaker-c-edgepyc.htm。
- Part.checkGeometry 的几何有效性检查见 E:\ABAQUS2025\documention\English\SIMACAEKERRefMap\simaker-c-partpyc.htm。


## Codex 独立复核与真实界面补验

- 最终纯 Python 回归与 GUI 默认值一致性测试均为退出码 0。日志为 `codex_final_profile.log` 和 `codex_final_db_sync.log`。
- 对三种封头的有效尺寸逐项施加 ±5% 扰动，共 58 例。修改前后的接受或几何拒绝状态完全一致。12 个数值字段分别输入 NaN、Inf 和非法字符串，共 36 例，均抛出带参数名的 ProfileError。数据为 `codex_parameter_checks.json`。
- 通过真实 Abaqus/CAE 菜单 Plug-ins → Type-III Vessel Builder 打开已安装插件，检查默认字段，并依次使用 Apply 建立三种封头的 2D 与 3D 模型，共 6/6 成功。实际传入 k=1.2、t1=6、tk=10、t4=15、Rnf=28。半球总长切换到 1570，切回其它封头恢复为 1520。三维扇区角为 10°。
- 实际界面会话从一个空模型增加到七个模型，六次均记录 TYPE3_BUILD_OK。三个三维模型均报告 ACIS level 20 检查零错误、零警告。执行参数与体积保存在 `GUI_ENTRY_AUDIT.json`，原生回放摘录为 `GUI_ENTRY_REPLAY.log`。界面测试模型保留在当前 Abaqus 会话。
- 核对 13 个内核建模用例的有效几何状态，以及四个极端尺寸用例的提示。最终核对源码、GUI、注册文件和三张示意图的安装副本 SHA256 全部一致。汇总为 `CODEX_FINAL_ACCEPTANCE.json`。
- 本机当前显示缩放下，插件初始窗口有部分区域超出可见范围，本次通过移动窗口使 Apply 按钮可见后完成操作。窗口尺寸适配是现有界面限制。

本次以原有内核预置 k=1.2 为统一默认值依据，并保留显式 k=2 的输入。尺寸提示采用可配置经验阈值。几何验收采用报告中记录的 0.5° 接缝近似容差，实测光滑接缝最大约 0.21°。孔壁与封头之间的简化折角保留，肩台约 24～28 mm 的局部加厚已量测。承压强度与局部屈服仍需结合材料、载荷和网格进行分析。
