# 更新记录

## v1.2 · 2026-12-30

- Abaqus 插件与 Agent Skill 分别提供安装包，均采用 MIT 许可。
- 新增两种使用方式的操作示例、真实界面和模型与图纸预览。

## 2026-12-30 · Abaqus 插件与 Agent 入口联测

- 在真实 Abaqus/CAE 菜单测试默认 2D 的 Apply、3D 的 OK，核对几何与保存。原生建模界面保持原样。
- 设计器保留 Agent 指定的模型名、输出项和半球封头，支持 `--defaults-file` 传入含空格路径的 UTF-8 预填。修复“再改一版”读到上一轮完成标记的问题。
- 网页提交时核对本次预检的警告确认。修复 `stp` 别名误走纯 DXF 路径，增加服务回归。

## 2026-12-29 · CAD 尺寸排版

- DXF、DWG 的 1:1 全剖面与封头瓶口详图分别设层。尺寸线采用实心箭头，瓶口内外径分列，参数表对齐，详图标明比例。
- 保留一体化瓶身与单文件 STEP。完善 R12 初始视口和 AutoCAD 转换日志编码。

## 2026-12-29

- 技能 `type3-vessel-cad` 自带完整 Abaqus 插件包（`plugin/`）：GUI 菜单入口、对话框、预览、内核、交付与导出模块。
- 新增 `install_plugin.ps1`（安装插件到 Abaqus，可指定版本、`-WhatIf`、`-Force`、`-Link`）与 `sync_plugin.ps1`（从仓库同步插件包）。
- `probe.ps1` 自动查找 Abaqus 与 Python 3.8+，报告插件是否已安装及是否与技能版本一致；`serve_form.py` 默认使用技能内插件包。
- 网页设计器在未检测到 Abaqus 时禁用 CAE/STEP、默认只勾 DXF；未检测到 AutoCAD 时禁用 DWG。
- 网页设计器与无头交付统一：实时 SVG 剖面、真实 LINE/ARC/POLYLINE DXF、`describe/precheck/cad/build`、警告确认与回读校验。

## 2026-11-29

- V1.0：三型瓶一体化金属瓶身插件（2D/3D，椭球与等张力封头，Abaqus GUI）。
