---
name: type3-vessel-cad
description: Ⅲ型储氢瓶一体化金属瓶身（Type-III Vessel Builder）设计器与无头交付：在本地网页里实时预览真实子午面，一次生成 Abaqus CAE、真实圆弧 DXF 草图、STEP 与可选 DWG，并带预检、警告确认与回读校验；也可由 agent 直接写请求 JSON 走 CLI。
---

# Type-III Vessel Builder 交付（type3-vessel-cad）

几何由 `type3_builder_kernel.py` 完成（三型瓶全金属一体瓶身：内胆、封头、折边渐变、瓶口同一闭合子午线回路，单个 Part `Vessel`）。本技能提供网页设计器（主入口）与无头 CLI（兜底），内部构造与 `type4-step-vessel-cad` 相同：同一份 `serve_form.py` / `form.html`（由 `skill_config.py` 接线）、同一份请求 JSON、同一预检、同一令牌门和同一 `delivery_result.json`。所有前端共用同一份几何与校验。

## 环境探测（只跑一次）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill目录>\probe.ps1"
```

输出一行 JSON：

- `entry`：含 `type3_delivery.py` 的插件目录（`$entryRoot`）。为空就停下，请用户提供绝对路径，不要猜。
- `abaqus`：`abaqus.bat`；为空时页面只能出 DXF，CAE/STEP 会失败。
- `python`：系统 Python（需要 Pillow 出预览；pywin32 供 DWG）。
- `pillow`、`autocad`、`pywin32`、`edge`：无 Pillow 时实时剖面仍可用（内联 SVG），但 `preview.png` 不生成，不影响其他产物；无 AutoCAD/pywin32 时 DWG 不可用（页面会禁用该项）；`edge` 为 true 时用 Edge 应用窗口打开页面。

**探测结果只供 agent 决策，不向用户汇报。**

## 主流程：可视化设计器（默认）

1. 起页面服务（独立进程，`--port 0` 自动选端口；`--out` 每次用新文件名，防止读到旧提交）：

```powershell
powershell -NoProfile -Command "Start-Process '<python>' -WindowStyle Hidden -ArgumentList '-I','<skill目录>\serve_form.py','--entry','<entryRoot>','--out','<cwd>\type3_request_<HHmmss>.json','--root','<默认输出目录>','--abaqus','<abaqus>','--python','<python>','--build','--port','0'"
```

用户已在对话里给出部分参数时加 `--defaults '<JSON对象>'`（键为参数名，如 `{"barrelOuterDiameter":380,"linerThickness":7}`；也可给 `outputs` / `outputRoot`；给 `neckStraightLength` 或 `shoulderThickness` 会自动切到对应反算开关）。表单其余字段按默认值预填（D=373、t1=6、l1=1120、L=1520、k=1.2、tk=10、Lk=100、Di=44、Do=74、Rnf=28、Rp=0、Rb=5；2D 轴对称）。

2. 等 `<out>.url` 出现，读 URL 并打开页面（`edge: true` 用应用窗口，提交后能自动关闭；否则默认浏览器）：

```powershell
cmd /c start msedge --app=<url>      # edge=false 时：cmd /c start "" "<url>"
```

3. 起表单后对用户的回复**只有一句**，例如：“页面已打开（<url>），在页面里设计并生成。” 不汇报探测结果、端口、进程或预填值。

4. 挂后台任务等完成标记 `<out>.done`（不要前台轮询、不要 sleep 等待）：

```powershell
$deadline = (Get-Date).AddMinutes(30)
while (-not (Test-Path -LiteralPath '<out>.done')) {
    if ((Get-Date) -gt $deadline) { Write-Output 'TIMEOUT'; exit 2 }
    Start-Sleep -Milliseconds 500
}
Get-Content -LiteralPath '<out>.result.json' -Raw
```

5. `<out>.done` 出现后读 `<out>.result.json`，在对话里简报：
   - 状态（`OK` / `PARTIAL` / `FAIL`）、交付目录绝对路径、文件列表（名称与字节数）、校验结果（每项通过/失败）、警告与 `skipped`（如 DWG 未生成原因）。`FAIL` 时附错误与日志尾。
   - 用户可在页面点「再改一版」继续迭代；此时页面新建交付目录、不覆盖旧目录。用户再询问时读最新的 `<out>.result.json`。
6. 用户结束或关闭页面时：`POST <url>shutdown`（或结束该进程）收尾。30 分钟仍未收到 `<out>.done`：问用户是否继续。

页面地址只绑定 `127.0.0.1`。服务由界面发起构建：仅 DXF/DWG 时走纯 Python `cad`（约 1 秒）；含 CAE/STEP 时在后台调用 `abaqus cae noGUI` 并显示进度/日志，可「取消构建」。实时剖面为内联 SVG（纯 Python 生成）：尺寸符号一律用真下标，改参数时几何约 250 ms 平滑形变过渡；点击图上标注符号会定位并聚焦左侧对应输入框；「显示数值」切换数值/纯符号，「封头示意」按当前封头类型切换，「放大图纸」全宽查看。左侧「由直颈长 L_n 反算总长」「由轴向肩厚 S 反算外圆角」两个开关互斥切换 L/L_n 与 R_nf/S，同时只发送被启用的那个。

## 兜底：对话式 / CLI

用户直接给出完整参数、或浏览器/服务起不来时，agent 写请求 JSON 并走 CLI：

```powershell
# 预检（纯 Python，不启动 Abaqus）：输出状态、错误/警告、指标、reviewToken、预览 PNG/SVG
& <python> -I "<entryRoot>\type3_delivery.py" precheck --request "<req>"

# 仅草图（纯 Python）：写 DXF + preview.png + 参数记录 + delivery_result.json
& <python> -I "<entryRoot>\type3_delivery.py" cad --request "<req>"

# 含 CAE/STEP：在 Abaqus/CAE noGUI 中运行（请求路径用绝对路径）
& <abaqus> cae "noGUI=<entryRoot>\type3_delivery.py" -- build --request "<req>" [--accept-warnings=<reviewToken>] --python "<python>"
```

- 退出码：`0` OK/PARTIAL；`1` 几何或运行错误；`2` 用法/请求错误；`3` 有警告待确认（未构建任何东西）；`5` 回读校验失败。（Abaqus 启动器可能把退出码吞成 0，以 `<req>.delivery.json` 的 `exitCode`/`status` 为准。）
- 标准输出含 `TYPE3_JSON_BEGIN`/`TYPE3_JSON_END` 包裹的完整 JSON 与末行 `TYPE3_DELIVERY_RESULT {json}`；同时在请求 JSON 旁写 `<req>.delivery.log`、`<req>.stage`、`<req>.delivery.json`（Abaqus noGUI 下 stdout 不可见，以这些文件为准）。
- **警告必须确认**：`precheck` 状态为 `WARNING` 时返回 `reviewToken`；把警告原文、涉及尺寸与可调方向告诉用户，用户确认后把该令牌传给 `build`。参数再改则令牌失效，需重新预检。**不要自动改用户参数**（三型瓶的警告为工程提示，几何仍合法）。
- 参数发现：`describe` 输出字段、分组、符号、单位、默认值、说明、切换开关（`alternates`）与固定值；可在不确定字段名时调用。

## 请求 JSON（schema v1）

```json
{
  "outputs": ["cae", "dxf", "step"],
  "outputRoot": ".",
  "paramsFile": null,
  "acceptWarnings": false,
  "params": {
    "modelName": "TypeIII_Vessel",
    "modelDim": "2D",
    "sectorAngle": 360,
    "headType": "semiellipsoidal",
    "ellipRatio": 1.2,
    "alpha0Deg": 5,
    "barrelOuterDiameter": 373,
    "linerThickness": 6,
    "barrelLength": 1120,
    "knuckleThickness": 10,
    "knuckleLength": 100,
    "overallLength": 1520,
    "neckInnerDiameter": 44,
    "neckOuterDiameter": 74,
    "neckFillet": 28,
    "poleFillet": 0,
    "boreFillet": 5
  }
}
```

- 单位：mm、deg。外径类 `barrelOuterDiameter`/`neckInnerDiameter`/`neckOuterDiameter` 填直径；圆角/厚度填数值。CLI 也接受等价几何键 `barrelRadius`/`boreRadius`/`neckWallThickness`（与设计输入在同一层不能混用）。
- `outputs` 可选 `cae`、`dxf`、`step`（别名 `stp`）、`dwg`；`dwg` 自动附带 `dxf`。默认 `cae, dxf, step`；`cad` 只处理 `dxf/dwg`。
- 封头：`semiellipsoidal`（旧名 `ellipsoidal`）+ `ellipRatio`；`ellipRatio=1` 自动归一为半球 `hemispherical`；`isotensoid` + `alpha0Deg`（0 < α₀ < 54.74°，并满足极孔可达条件）。
- 长度二选一：`overallLength`（总长 L）或 `neckStraightLength`（直颈长 L_n，由它反算总长）；同一参数层不能同时给。肩部二选一：`neckFillet`（外圆角 R_nf）或 `shoulderThickness`（轴向肩厚 S，由它反算 R_nf）；不能同时给。
- `modelDim`：`2D`（轴对称，`sectorAngle` 固定 360）或 `3D`（`sectorAngle` ∈ (0, 360]）。`modelName` 默认 `TypeIII_Vessel`。旧版请求把 `modelDim`/`angle` 写在顶层也兼容（`angle` 等价 `sectorAngle`）。
- `paramsFile` 指向之前交付的 `<modelName>_params.json`（或旧版参数记录），`params` 只写要覆盖的键；复用且未指定封头时沿用记录的类型。
- 未知键、NaN/Inf、非法 `modelName`、互斥键同给在解析阶段报错（退出 2），未知键给近似建议。`outputRoot` 相对路径以请求 JSON 所在目录为基准；每次生成新建子目录（重名加 `_2`…），绝不覆盖旧结果。

## 交付物与校验

`<outputRoot>/<modelName>/`：
- `<modelName>.cae`（单个 Part `Vessel`，集合 `SET_VESSEL`）
- `<modelName>_sketch.dxf`（真实 LINE/ARC/POLYLINE 双壁全剖面草图，分层 `GEOM_VESSEL/CENTER/DIM/TABLE`，带尺寸、引线与参数表；镜像两端）
- 3D：`<modelName>_vessel.stp`（旋转实体，1 body）；2D：`<modelName>_vessel_section.stp`（轴对称截面面模型）
- `<modelName>_params.json`、`preview.png`、可选 `<modelName>_sketch.dwg`
- `delivery_result.json`：`status`、`outputDir`、`files{}`、`checks{}`、`warnings[]`、`skipped[]`、`params`、`derived`、`error` 等；`params` 是内核解析后的几何参数（含 `designInputs` 另列）

校验项：`caeReopen`（重开 CAE：仅 Part `Vessel`、几何有效、3D 1 cell / 2D 1 face、体积或面积与建模一致、`SET_VESSEL` 存在）、`meridianVsModel`（Pappus 积分/截面面积对模型，≤5e-4）、`stepReadback`（导入全部 body，3D 体积/2D 面积偏差 ≤5e-3）、`dxfEntities`（分层、两环闭合、ARC 采样对内核圆弧 ≤1e-6 mm、EOF；`maxKernelJoinAdjustment_mm` 记录等张力孔口圆角端点吸附量，约 7.7e-4 mm，内核未改）。`status=OK` 且 `files` 齐全才算成功；`PARTIAL` 只出现在 DWG 未生成（DXF 保留）。

## 失败与边界

- 插件只生成金属瓶身几何：不含复合材料缠绕层，不含材料、截面、铺层、网格、载荷；不启动求解、不提取 ODB。
- 几何硬错误（如 `t_k < t1`、`D_o ≤ D_i`、`r_pf` 过大、`α₀` 越界或等张力轨迹无法到达极孔）→ `status=ERROR`，不产生任何文件；警告（颈直段偏短、壁厚低于经验下限、`t_k/t1` 高于文献参考比较上限等）只提醒、不自动改参数。默认参数（D=373、t1=6、L=1520、k=1.2、t_k=10、R_nf=28）无警告，对应内核参考模型（金属体积 12.34 L，内容积 135.32 L）。
- 2D 的 STEP 是轴对称截面面模型；3D 的 STEP 是旋转实体。DXF 始终全剖面。实时预览与 `preview.png` 共用同一套 SVG/Pillow 工程图排版（真下标、局部短引线、无交叉）。
- 无 Abaqus 时含 CAE/STEP 的构建在页面/CLI 明确报错；无 AutoCAD/pywin32 时 DWG 记 `PARTIAL`；无 Pillow 时跳过 `preview.png`（实时 SVG 仍可用）。
- Abaqus 2025 noGUI 注意：`abaqusConstants` 必须显式导入；脚本用绝对 `noGUI=<path>` 并从 argv 定位目录；Abaqus 会注入 `-cae/-noGUI/-tmpdir/-lmlog` 参数，CLI 已忽略；脚本 stdout 不回到终端，进度以 `<req>.delivery.log` 为准。
- 不修改母库/内核/GUI 行为；本技能只调用插件接口。旧版 `type3_delivery.py --request ... --plan` 已由 `precheck/cad/build` 取代；旧请求键与旧参数记录兼容。

## 技能目录内容

`SKILL.md`、`probe.ps1`、`serve_form.py`、`form.html`（与 type4-step-vessel-cad 同一份文件）、`skill_config.py`（type3 接线）、`examples\request_default.json`、`examples\preview_default.png`。插件侧文件在 `$entryRoot`：`type3_delivery.py`、`type3_cad.py`、`type3_inputs.py`、`export_dwg.py` 及原有内核/插件/示意图文件。
