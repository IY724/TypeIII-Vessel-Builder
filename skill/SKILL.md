---
name: type3-vessel-cad
description: 用本地表单页收集三型储氢瓶参数（GUI 默认值预填，用户改完提交），生成 Abaqus CAE、STEP/STP、CAD 剖面 DXF 或可选 DWG；支持复用已有参数记录。
---

# Type-Ⅲ Vessel Builder 交付

几何计算由 `type3_builder_kernel.py` 完成。Agent 把用户提交的参数整理成请求 JSON，交给 `type3_delivery.py`，各产物共用同一份几何参数。

## 环境探测（只跑一次）

skill 目录（SKILL.md 同目录）下有 `probe.ps1`，一条命令完成全部探测：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill目录>\probe.ps1"
```

输出一行 JSON：

- `entry`：`type3_delivery.py` 所在目录，即 `$entryRoot`。为空时停止，请用户提供绝对路径，不要猜。
- `abaqus`：CAE/STEP 用的命令；为空时表单禁用这两项产物。
- `autocad`、`pywin32`：DWG 转换前提，任一为 false 时表单禁用 DWG。

不要分步 Test-Path / Get-Command 重复探测。**探测结果只供 agent 决策，不向用户汇报。**

## 参数表单（主流程）

交互式工具：探测完成后立即自动打开网页进入设计，过程静默。

1. 独立进程起服务（每次全新实例；`--port 0` 自动选端口，无残留实例/端口冲突）：

```powershell
powershell -NoProfile -Command "Start-Process python -WindowStyle Hidden -ArgumentList '-I','<skill目录>\serve_form.py','--out','<req>','--root','<默认输出目录>','--exit-on-submit','--port','0'"
```

`<req>` 每次用新文件名（如 `<cwd>\type3_request_<HHmmss>.json`），防止读到旧提交误触发。读 `<out>.url` 拿页面地址。可选：`--no-abaqus`（探测无 Abaqus）、`--no-dwg`（无 AutoCAD/pywin32）、`--defaults '{"head":"iso"}'`（预填用户在对话中已给出的值，键为表单字段 id）。

2. 自动打开页面，并挂后台监视任务等提交信号（agent 不会自动醒，靠任务结束唤醒）。探测输出 `edge: true` 时优先用 Edge 应用窗口打开——提交后窗口能自动关闭：

```powershell
cmd /c start msedge --app=<url>
```

`edge: false` 时退回默认浏览器（脚本关不掉用户开的标签页，页面会停在"请求已提交"终态，不影响交付）：

```powershell
cmd /c start "" "<url>"
```

```bash
for i in $(seq 1 600); do [ -f "<req>" ] && { echo SUBMITTED; exit 0; }; sleep 3; done; echo TIMEOUT; exit 1
```

提交后服务自动退出、文件落盘，监视任务结束即唤醒 agent 读 `$req`。监视任务提前结束而文件不在（会话回收误伤）就重新挂上；30 分钟无提交就直接问用户。**不要前台轮询等待。**

3. 起表单后对用户的回复**只有一句**，例如："表单已打开（<url>），请填表。" 不汇报探测结果、预填值、端口/进程等任何过程信息——表单内全部字段已按 GUI 默认值预填（用户自己看、自己改、自己提交）。
4. 用户提交后才进入下一轮对话：`--plan` 预检 → 生成 → 按结果回告（见"运行和核对"），这一步才需要向用户说话。
5. 表单不可用（无浏览器/服务起不来）时退回 AskUserQuestion 兜底：每轮至多 4 条，按表单分组（筒身 → 长度 → 封头 → 瓶口 → 肩部 → 圆角 → 模型）逐项问完。问题只写参数名、单位和默认值，把默认值做成推荐选项，数值由 Other 填写；不提文献、参考模型或任何解释性铺垫。

## 请求格式

表单提交的 JSON 即请求。兜底或复用时按同一结构手写：

```json
{
  "outputs": ["cae", "step", "dxf", "dwg"],
  "modelDim": "3D",
  "angle": 10,
  "outputRoot": "F:/abaqus_temp/交付",
  "params": {
    "modelName": "TypeIII_Vessel",
    "headType": "semiellipsoidal",
    "ellipRatio": 1.2,
    "barrelOuterDiameter": 373,
    "linerThickness": 6,
    "barrelLength": 1120,
    "overallLength": 1520,
    "knuckleThickness": 12,
    "knuckleLength": 100,
    "neckInnerDiameter": 44,
    "neckOuterDiameter": 74,
    "neckFillet": 28,
    "poleFillet": 0,
    "boreFillet": 5
  }
}
```

- 封头：椭球写 `headType: semiellipsoidal` + `ellipRatio`，半球用 `ellipRatio: 1`，等张力写 `headType: isotensoid` + `alpha0Deg`（表单自动选择）。修改已有封头的 `k` 或 `α₀` 时同时写入对应 `headType`。
- 长度：`overallLength` 与 `neckStraightLength` 互斥，肩部：`neckFillet` 与 `shoulderThickness` 互斥（表单按勾选只发其一）。
- **默认每次都是全新设计**，不复用任何旧参数记录；仅当用户明确要求（"用上次的参数"）时才加 `"paramsFile": "<*_params.json 绝对路径>"`，`params` 只列要覆盖的值，省略 `modelDim`/`angle` 即继承记录；复用且未指定封头时沿用记录的类型（含旧 `hemispherical` 记录）。
- `modelDim` 为 CAE 建模空间（2D/3D）。3D：`angle` 为 STEP 旋转角（0 < angle ≤ 360），CAE 扇区与 STEP 同角。2D：STEP 是轴对称截面**面模型**（`<模型名>_section.stp`，按面积校验），旋转角不适用——表单隐藏该字段、请求固定发 `angle: 360`。DXF 始终全剖面。请求未指定时按 3D、360°。
- 相对路径以请求 JSON 所在目录为准；`outputRoot` 省略时用该目录。每次生成一个按模型名命名的子目录，重名自动加序号。

## 运行和核对

自定义尺寸先用 `--plan` 查看反算的总长、圆角、维度、角度和 `warnings`。出现比例提示时，向用户指出对应尺寸和可调整的参数，保留用户已明确指定的值。

```powershell
# 预检（系统 Python）
& python -I "$entryRoot\type3_delivery.py" --request "$req" --plan

# 仅 DXF
& python -I "$entryRoot\type3_delivery.py" --request "$req"

# 包含 CAE 或 STEP：从入口目录运行
Push-Location -LiteralPath $entryRoot
try {
    & $abaqus cae noGUI=type3_delivery.py -- --request "$req"
} finally {
    Pop-Location
}
```

查看输出子目录的 `delivery_result.json`。`status` 为 `OK`、`files` 齐全才回告成功。STEP 的 `checks.stepReadback`：3D 为单实体与体积偏差，2D 为单面与面积偏差。`paramsRecord` 指向同次几何的可复用记录。回告绝对路径、实际生效的封头和尺寸、STEP 旋转角；椭球回告 `k`（`k=1` 标为半球），等张力回告 `α₀`。

## DWG

`dwg` 是请求 `outputs` 的一项，交付脚本内部完成 DXF→DWG 转换（调用安装目录自带的 `export_dwg.py`）。未检测到 AutoCAD 时不中断：结果 `status` 为 `PARTIAL`、`skipped` 含 `dwg`、`warnings` 说明原因，DXF 仍保留。回告时必须说明 DWG 是否生成，不得省略该项。用户只要 DWG 时，DXF 作为转换中间件照常交付。
