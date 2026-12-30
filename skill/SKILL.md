---
name: type3-vessel-cad
license: MIT
description: Ⅲ型储氢瓶一体化金属瓶身（Type-III Vessel Builder）设计器与无头交付：在本地网页里实时预览真实子午面，一次生成 Abaqus CAE、真实圆弧 DXF 草图、STEP 与可选 DWG，并带预检、警告确认与回读校验；也可由 agent 直接写请求 JSON 走 CLI。
---

# Type-III Vessel Builder 交付（type3-vessel-cad）

Ⅲ型储氢瓶一体化金属瓶身（内胆、封头、折边渐变、瓶口同一闭合子午线回路，单个 Part `Vessel`）。几何由 `type3_builder_kernel.py` 完成；本技能提供网页设计器（主入口）与无头 CLI（兜底）。内部构造与 `type4-step-vessel-cad` 相同：同一份 `serve_form.py` / `form.html`（由 `skill_config.py` 接线）、同一份请求 JSON、同一预检、同一令牌门和同一 `delivery_result.json`。

**按用户的操作方式选择入口。** 用户要自己在 Abaqus 里做，使用 Plug-ins 菜单中的 `Type-III Vessel Builder`，在当前会话点 Apply 或 OK 建模，保存 CAE 由用户控制。用户让 Agent 操作时，参数齐全直接走 CLI，想边调边看就打开本地设计器。这两种 Agent 方式都可直接使用技能自带的 `plugin` 目录，无需另装 GUI 插件或打开当前 CAE 数据库。

## 技能能做什么

- 网页设计器：实时内联 SVG 子午面（真下标、改参数约 250 ms 形变过渡、点击标注定位输入框、封头示意/显示数值/放大图纸），在页面里提交并查看进度、日志、取消与结果。
- 无头交付：`describe / precheck / cad / build`，一次生成 `<model>.cae`（Part `Vessel`）、`<model>_sketch.dxf`（真实 LINE/ARC/POLYLINE 双壁全剖面）、STEP（3D 旋转实体 / 2D 轴对称截面面模型）、可选 DWG、`preview.png`、`<model>_params.json`、`delivery_result.json`。
- Abaqus GUI 插件：技能自带完整插件包 `plugin\`，用 `install_plugin.ps1` 装进 Abaqus/CAE（菜单见下），与无头交付同一套内核。
- 校验：重开 CAE 核对 Part/体积面积/集合、Pappus 子午线对模型、STEP 回读、DXF 分层/闭合/圆弧采样。
- 互斥输入：`overallLength↔neckStraightLength`、`neckFillet↔shoulderThickness` 两组开关，页面左侧勾选切换。

## 面向其他用户：环境要求

| 项目 | 是否必需 | 说明 |
| --- | --- | --- |
| Windows 10/11 + PowerShell | 必需 | probe / 启动脚本用 |
| 系统 Python 3.8+ | 必需（页面与 CLI） | 标准库即可跑页面与预检；建议装 Pillow（`pip install pillow`）出 `preview.png`，`pip install pywin32` 供 DWG |
| Abaqus/CAE | 可选 | 只有 CAE/STEP 与 GUI 插件需要（本机在 2025 验证；其他版本未验证）。没有时页面自动禁用 CAE/STEP，只能出 DXF（及 DWG） |
| AutoCAD + pywin32 | 可选 | 只有 DWG 需要；没有时页面禁用 DWG，CLI 记 `PARTIAL` |
| 浏览器 | 可选 | 页面只监听 `127.0.0.1`；Edge 可用时用应用窗口打开 |

**技能自带完整 Abaqus 插件包**：`<skill目录>\plugin\` 与仓库的 type3_vessel_builder 目录同源，既是无头交付引擎（`type3_delivery.py`、`type3_cad.py`、`type3_drafting.py`、`type3_inputs.py`、`type3_builder_kernel.py`、`type3_export_dwg.py`、示意图），也是 Abaqus/CAE 的 GUI 插件（`type3_plugin.py` 菜单入口 + `type3_builder_db.py` 对话框 + `type3_preview.py` 预览）。**不需要克隆仓库即可运行**；要把 GUI 插件装进 Abaqus 见下一节。若已安装的插件目录要用作引擎，设环境变量 `TYPE3_ENTRY` 指向它即可（`probe` 会优先采用）。

可选环境变量（probe 与服务都会读）：`TYPE3_ENTRY`（引擎目录）、`TYPE3_ABAQUS` 或 `ABAQUS_BAT`（`abaqus.bat` 路径）、`TYPE3_PYTHON`（Python 路径）。

## 与 Abaqus GUI 插件联动（安装插件）

技能自带的 `plugin\` 就是完整插件包，装到 Abaqus 的 `plugins` 目录后，Abaqus/CAE 里会出现菜单 **Type-III Vessel Builder**（与无头交付同一套内核与校验，二者可同时使用）。

**用户说“把 type3 插件装到 Abaqus / 装到 Abaqus 2025 / 插件装了吗”时**：

1. 先跑 `probe.ps1` 看 `abaqus`、`pluginInstalled`、`pluginInSync`。
2. 安装（默认复制到 `<Abaqus根>\plugins\type3_vessel_builder`，已装且一致则直接报 ALREADY_INSTALLED）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill目录>\install_plugin.ps1"
# 指定某个 Abaqus 版本 / 先看会做什么 / 覆盖不同版本 / 建目录联接（改技能即生效）
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill目录>\install_plugin.ps1" -AbaqusRoot "D:\ABAQUS2025"
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill目录>\install_plugin.ps1" -WhatIf
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill目录>\install_plugin.ps1" -Force
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill目录>\install_plugin.ps1" -Link
```

3. 按脚本输出汇报：`INSTALLED / ALREADY_INSTALLED / EXISTS_DIFFERENT`、目标路径；**让用户重启 Abaqus/CAE** 后再看菜单；菜单不出现看 `<Abaqus根>\plugins\type3_vessel_builder\type3_load.log`。`EXISTS_DIFFERENT` 表示本机已有不同版本，先问用户是否覆盖（`-Force`），不要擅自覆盖。
4. 不需要安装时不要主动装；只用网页设计器/CLI 时不装插件也能跑（入口就是技能的 `plugin` 目录）。
5. 写权限：装到 Abaqus 安装目录可能需要管理员权限；没有权限就告诉用户，或让用户把技能 `plugin\` 目录手动复制到 `<Abaqus根>\plugins\type3_vessel_builder`。多版本 Abaqus 用 `-AbaqusRoot` 指定，不要猜。


## 环境探测（只跑一次）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill目录>\probe.ps1"
```

输出一行 JSON：

- `entry`：含 `type3_delivery.py` 的目录（`$entryRoot`）。默认就是技能自带的 `plugin`；正常不会为空。若为空：技能目录被复制/解压不完整，请补全 `plugin` 目录，或设 `TYPE3_ENTRY` 指向插件目录，再不行请用户给出绝对路径，不要猜。
- `abaqus`：`abaqus.bat`（自动从 PATH、环境变量、常见安装目录查找，多版本取较新者）。为空时页面自动禁用 CAE/STEP、默认只勾 DXF；需要 CAE/STEP 时请用户安装 Abaqus 或设 `TYPE3_ABAQUS`。
- `python`：系统 Python 3.8+（自动从环境变量、PATH、py 启动器、常见安装目录查找）。为空时页面与 CLI 都无法运行，请用户安装 Python 3.8+（不要用 Abaqus 自带 Python 跑服务）。
- `pillow`：false 时实时剖面（内联 SVG）仍正常，仅 `preview.png` 不生成；不影响其他产物。
- `autocad`、`pywin32`：不同时为 true 时 DWG 不可用（页面禁用该项，CLI 记 `PARTIAL`）。
- `edge`：true 时用 Edge 应用窗口打开页面（提交后能自动关闭）；否则用默认浏览器。
- `pluginInstalled` / `pluginInSync` / `pluginPath`：Abaqus 的 `plugins\type3_vessel_builder` 是否已装本插件、是否与技能自带版本一致、安装路径。false 时可问用户是否安装（见下一节）。

**探测结果只供 agent 决策，不向用户汇报**（除非用户问环境问题）。

## 怎么用（对用户/agent 都适用）

对 agent 直接说，例如：

- “用 type3-vessel-cad 打开设计器，我要调壁厚和瓶口尺寸。”
- “用 type3-vessel-cad 打开设计器，先填好 3D、等张力封头 α₀=8°、总长 1600。”
- “用 type3-vessel-cad 按这些参数直接出 2D CAE+DXF+STEP：……”（完整参数 → 走 CLI）
- “用 type3-vessel-cad 只出 DXF 草图。”
- “把 type3-vessel-cad 的插件装到 Abaqus”（或“装到 Abaqus 2025”“看看插件装了没”）

网页设计器模式下的 Agent 操作：跑 probe → 起 `serve_form.py` → 等 `<out>.url` 并用 Edge 应用窗口打开 → 一句话告知 → 等 `<out>.done` → 读 `<out>.result.json` 汇报。用户不需要知道端口、日志路径或探测结果。

## 主流程：可视化设计器（默认）

1. 在 PowerShell 中执行以下启动段。已运行过探测时直接复用 `$probe`，跳过重复调用。把用户给出的预填字段写入 `$presets` 顶层，例如 `modelDim = '3D'`、`sectorAngle = 10`、`outputs = @('dxf')`。字段名同请求的 `params`。给出 `neckStraightLength` 或 `shoulderThickness` 会切换至相应反算模式。使用独立 UTF-8 文件传值，避免 Windows 启动参数中的引号、空格或中文路径导致预填丢失。程序仍支持直接传 `--defaults` JSON。

```powershell
$skill = '<skill目录>'
$work = '<已存在的独立工作目录>'
$presets = @{ outputRoot = '<默认输出目录>' }
$probe = & "$skill\probe.ps1" | ConvertFrom-Json
if (-not $probe.python -or -not $probe.entry) { throw '请检查 Python 和技能自带的 plugin 目录' }
$out = Join-Path $work ('vessel_' + [guid]::NewGuid().ToString('N') + '.json')
$presets | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath "$out.defaults.json" -Encoding UTF8
$argv = @('-I', "$skill\serve_form.py", '--out', $out, '--build', '--port', '0',
          '--entry', $probe.entry, '--python', $probe.python, '--defaults-file', "$out.defaults.json")
if ($probe.abaqus) { $argv += @('--abaqus', $probe.abaqus) } else { $argv += '--no-abaqus' }
$quoted = ($argv | ForEach-Object { '"' + $_ + '"' }) -join ' '
$service = Start-Process -FilePath $probe.python -ArgumentList $quoted -WorkingDirectory $work -WindowStyle Hidden -PassThru -RedirectStandardError "$out.stderr.log"
$until = (Get-Date).AddSeconds(30)
while (-not (Test-Path -LiteralPath "$out.url")) {
    if ($service.HasExited -or (Get-Date) -ge $until) { throw "设计器未启动，请查看 $out.stderr.log" }
    Start-Sleep -Milliseconds 200
}
$url = (Get-Content -LiteralPath "$out.url" -Raw -Encoding UTF8).Trim()
$url
```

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
Get-Content -LiteralPath '<out>.result.json' -Raw -Encoding UTF8
```

5. `<out>.done` 出现后读 `<out>.result.json`，在对话里简报：
   - 状态（`OK` / `PARTIAL` / `FAIL`）、交付目录绝对路径、文件列表（名称与字节数）、校验结果（每项通过/失败）、警告与 `skipped`（如 DWG 未生成原因）。`FAIL` 时附错误与日志尾。
   - 用户点「再改一版」后，服务会移走旧的完成标记和回执，保留上一版交付目录。须等新的 `<out>.done` 再读当前 `<out>.result.json`。用户确认警告的记录只适用于当次预检参数，改参后需重新确认。
6. 用户结束或关闭页面时：`POST <url>shutdown`（或结束该进程）收尾。30 分钟仍未收到 `<out>.done`：问用户是否继续。

页面地址只绑定 `127.0.0.1`。服务由界面发起构建：仅 DXF/DWG 时走纯 Python `cad`（约 1 秒）；含 CAE/STEP 时在后台调用 `abaqus cae noGUI` 并显示进度/日志，可「取消构建」。未检测到 Abaqus 时页面自动禁用 CAE/STEP 并只勾 DXF；未检测到 AutoCAD 时禁用 DWG。

实时剖面为内联 SVG（纯 Python 生成）：尺寸符号一律用真下标，改参数时几何约 250 ms 平滑形变过渡；点击图上标注符号会定位并聚焦左侧对应输入框；「显示数值」切换数值/纯符号，「封头示意」按当前封头类型切换，「放大图纸」全宽查看。左侧「由直颈长 L_n 反算总长」「由轴向肩厚 S 反算外圆角」两个开关互斥切换 L/L_n 与 R_nf/S，同时只发送被启用的那个。

## 兜底：对话式 / CLI

用户直接给出完整参数、或浏览器/服务起不来时，agent 写请求 JSON 并走 CLI（`$entryRoot` 默认 `<skill目录>\plugin`）：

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
- `<modelName>_sketch.dxf` 保留真实 LINE/ARC/POLYLINE 双壁全剖面，`GEOM_VESSEL` 层按 1:1 绘制。下方为标明比例的封头与瓶口详图，位于 `DETAIL_*` 层。重新建模时只选 `GEOM_VESSEL`。`CENTER`、`DIM`、`TABLE`、`TITLE`、`FRAME` 可单独控制。
- 3D：`<modelName>_vessel.stp`（旋转实体，1 body）；2D：`<modelName>_vessel_section.stp`（轴对称截面面模型）
- `<modelName>_params.json`、`preview.png`、可选 `<modelName>_sketch.dwg`
- `delivery_result.json`：`status`、`outputDir`、`files{}`、`checks{}`、`warnings[]`、`skipped[]`、`params`、`derived`、`error` 等；`params` 是内核解析后的几何参数（含 `designInputs` 另列）

校验项：`caeReopen`（重开 CAE：仅 Part `Vessel`、几何有效、3D 1 cell / 2D 1 face、体积或面积与建模一致、`SET_VESSEL` 存在）、`meridianVsModel`（Pappus 积分/截面面积对模型，≤5e-4）、`stepReadback`（导入全部 body，3D 体积/2D 面积偏差 ≤5e-3）、`dxfEntities`（分层、两环闭合、ARC 采样对内核圆弧 ≤1e-6 mm、EOF；`maxKernelJoinAdjustment_mm` 记录等张力孔口圆角端点吸附量，约 7.7e-4 mm，内核未改）。`status=OK` 且 `files` 齐全才算成功；`PARTIAL` 只出现在 DWG 未生成（DXF 保留）。

## 常见问题（其他用户先看）

- **probe 的 `entry` 为空**：技能目录不完整（缺 `plugin`）；补全或设 `TYPE3_ENTRY` 指向含 `type3_delivery.py` 的目录。
- **probe 的 `python` 为空**：安装 Python 3.8+（python.org，勾 Add to PATH），重开 PowerShell 再 probe；或设 `TYPE3_PYTHON`。不要用 WindowsApps 的 python 占位符。
- **probe 的 `abaqus` 为空或版本不对**：确认 `abaqus.bat` 存在，设 `TYPE3_ABAQUS` 指向它；多版本机器 probe 取名称较新的安装，可在启动时显式 `--abaqus`。
- **页面打不开**：看 `<out>.url` 是否生成、`serve_form.py` 进程是否还在；用返回的 URL 原样打开（只绑 127.0.0.1）；端口 0 会自动选空闲端口。
- **页面里 CAE/STEP 是灰的**：没检测到 Abaqus；只用 DXF/DWG 可直接生成，或装好 Abaqus 后重启页面服务。DWG 灰同理（需 AutoCAD + pywin32）。
- **没有 `preview.png`**：缺 Pillow（`pip install pillow`）；实时 SVG 与 DXF/CAE/STEP 不受影响。
- **Abaqus 版本**：仅在 2025 实测；其他版本请先跑一个 `cad` 和一次小模型 `build` 验证；`.cae` 不能跨大版本打开，STEP/DXF 可以。
- **Abaqus 构建失败/超时**：看 `<req>.delivery.log` 与 `delivery_result.json` 的 `error`；页面可「取消构建」（会结束 Abaqus 进程）；30 分钟超时问用户是否继续。
- **Abaqus 菜单里没有 Type-III Vessel Builder**：确认插件已装到该版本 Abaqus 的 `plugins\type3_vessel_builder`（多版本机器用 `-AbaqusRoot` 指定）、重启 Abaqus/CAE；看 `type3_load.log` 的 REGISTER FAILED 详情；或直接只用网页设计器/CLI。
- **安装插件报 EXISTS_DIFFERENT**：本机已有不同版本，先问用户是否 `-Force` 覆盖；脚本不会自动覆盖。
- **安装插件无权限**：Abaqus 装在受保护目录时需管理员权限；可改用户目录插件路径或手动复制 `plugin\` 到 `<Abaqus根>\plugins\type3_vessel_builder`。
- **中文路径/空格**：支持，命令里路径要加引号。
- **构建成功但想改参数**：页面「再改一版」会新建目录；CLI 用 `paramsFile` 复用旧参数只改要动的键，每次生成都新建目录不覆盖。

## 失败与边界

- 插件只生成金属瓶身几何：不含复合材料缠绕层，不含材料、截面、铺层、网格、载荷；不启动求解、不提取 ODB。
- 几何硬错误（如 `t_k < t1`、`D_o ≤ D_i`、`r_pf` 过大、`α₀` 越界或等张力轨迹无法到达极孔）→ `status=ERROR`，不产生任何文件；警告（颈直段偏短、壁厚低于经验下限、`t_k/t1` 高于文献参考比较上限等）只提醒、不自动改参数。默认参数（D=373、t1=6、L=1520、k=1.2、t_k=10、R_nf=28）无警告，对应内核参考模型（金属体积 12.34 L，内容积 135.32 L）。
- 2D 的 STEP 是轴对称截面面模型；3D 的 STEP 是旋转实体。DXF 始终全剖面。实时预览与 `preview.png` 共用同一套 SVG/Pillow 工程图排版（真下标、局部短引线、无交叉）。
- 无 Abaqus 时页面自动禁用 CAE/STEP 并只勾 DXF，提交含 CAE/STEP 会被拒绝并提示；CLI 需用 `abaqus cae noGUI` 才能构建 CAE/STEP。无 AutoCAD/pywin32 时 DWG 记 `PARTIAL`；无 Pillow 时跳过 `preview.png`（实时 SVG 仍可用）。
- Abaqus 2025 noGUI 注意：`abaqusConstants` 必须显式导入；脚本用绝对 `noGUI=<path>` 并从 argv 定位目录；Abaqus 会注入 `-cae/-noGUI/-tmpdir/-lmlog` 参数，CLI 已忽略；脚本 stdout 不回到终端，进度以 `<req>.delivery.log` 为准。
- 不修改母库/内核/GUI 行为；本技能只调用插件接口。旧版 `type3_delivery.py --request ... --plan` 已由 `precheck/cad/build` 取代；旧请求键与旧参数记录兼容。

## 技能目录内容

`SKILL.md`、`probe.ps1`、`serve_form.py`、`form.html`（与 type4-step-vessel-cad 逐字节同一份）、`skill_config.py`（type3 接线）、`install_plugin.ps1`（安装 GUI 插件到 Abaqus）、`sync_plugin.ps1`（维护者同步插件包用）、`plugin\`（完整 Abaqus 插件包，同时是无头交付引擎）、`examples\request_default.json`、`examples\preview_default.png`。

`plugin\` 是仓库 `TypeIII-Vessel-Builder` type3_vessel_builder 目录的同步副本（不含测试与日志）；改仓库后运行 `sync_plugin.ps1 -RepoDir <仓库\type3_vessel_builder>` 更新并核对哈希。普通用户无需关心同步。
