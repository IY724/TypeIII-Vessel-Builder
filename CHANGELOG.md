# 更新记录

## 2026-12-29

- 技能 `type3-vessel-cad` 自带完整 Abaqus 插件包（`plugin/`）：GUI 菜单入口、对话框、预览、内核、交付与导出模块。
- 新增 `install_plugin.ps1`（安装插件到 Abaqus，可指定版本、`-WhatIf`、`-Force`、`-Link`）与 `sync_plugin.ps1`（从仓库同步插件包）。
- `probe.ps1` 自动查找 Abaqus 与 Python 3.8+，报告插件是否已安装及是否与技能版本一致；`serve_form.py` 默认使用技能内插件包。
- 网页设计器在未检测到 Abaqus 时禁用 CAE/STEP、默认只勾 DXF；未检测到 AutoCAD 时禁用 DWG。
- 网页设计器与无头交付统一：实时 SVG 剖面、真实 LINE/ARC/POLYLINE DXF、`describe/precheck/cad/build`、警告确认与回读校验。

## 2026-11-29

- V1.0：三型瓶一体化金属瓶身插件（2D/3D，椭球与等张力封头，Abaqus GUI）。
