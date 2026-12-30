# Type-III Vessel Builder · Ⅲ 型储氢瓶一体式金属内胆

**[下载 Abaqus 插件](https://github.com/IY724/TypeIII-Vessel-Builder/releases/latest/download/type3_vessel_builder.zip)　·　[下载 Agent Skill](https://github.com/IY724/TypeIII-Vessel-Builder/releases/latest/download/type3-vessel-cad.zip)　·　[Releases](https://github.com/IY724/TypeIII-Vessel-Builder/releases)　·　[MIT](LICENSE)**

在 Abaqus/CAE 中将筒身、折边、封头和瓶口建成一个连续的金属内胆。支持二维轴对称截面、三维扇区和 360° 整瓶。

## 在 Abaqus/CAE 中建模

1. [下载插件包](https://github.com/IY724/TypeIII-Vessel-Builder/releases/latest/download/type3_vessel_builder.zip)，将解压后的 `type3_vessel_builder` 文件夹放入 `%USERPROFILE%\abaqus_plugins\`。
2. 重启 Abaqus/CAE，打开 **Plug-ins → Type-III Vessel Builder**。
3. 选择 **3D Solid**，将扇区角设为 **10°**。取消勾选两项 **Drive**，输入总长 **1520 mm**、封头壁厚 **10 mm** 和颈部外圆角 **28 mm**。
4. 在右侧核对整瓶、折边和瓶口剖面。点击 **Apply** 建模，关闭对话框后保存 CAE。

![三型瓶插件中的 10° 扇区与瓶口尺寸](images/abaqus.png)

封头可选椭球、半球或等张力。已知直颈长时可反算总长，已知轴向肩厚时可反算颈部外圆角。

## 用 AI 建模

[下载 Skill 包](https://github.com/IY724/TypeIII-Vessel-Builder/releases/latest/download/type3-vessel-cad.zip)，将解压后的 `type3-vessel-cad` 文件夹放入 Agent 的技能目录。Codex 用户可放在 `%USERPROFILE%\.codex\skills\`，再新开一个对话。Skill 可独立使用，无需另装插件。

### 复制给 AI · 安装并打开设计器

将这段话发给能访问本机文件、运行命令的 AI 助手。

```text
请帮我安装并使用 type3-vessel-cad。如果还没安装，请下载下面的 Skill 包。
https://github.com/IY724/TypeIII-Vessel-Builder/releases/latest/download/type3-vessel-cad.zip
解压到当前客户端的技能目录，保留 type3-vessel-cad 文件夹。已有同名 Skill 时先检查版本，不覆盖已有文件。
打开本地设计器，预填三型瓶，椭球比 1.2，总长 1520 mm，筒身外径 373 mm，筒身壁厚 6 mm，封头壁厚 10 mm，3D 扇区 10°。
先让我看剖面，等我在页面点击“生成模型”。
```

点击图中的总长 **L**，左侧会选中对应输入框。修改总长后，直颈长、容积和长径比同步更新。

![三型瓶网页设计器与封头、瓶口放大图](images/designer.png)

### 复制给 AI · 直接生成示例模型和图纸

```text
用 type3-vessel-cad 生成三型瓶一体式金属内胆。
总长 1520 mm，筒长 1120 mm，筒身外径 373 mm，筒身壁厚 6 mm，封头壁厚 10 mm，颈部外圆角 28 mm。
椭球比 1.2，3D 扇区 10°，其余采用 Skill 默认值。
预检通过后直接导出 CAE、STEP 和 DXF 到当前工作区。若有警告，请等我确认。
完成后给我文件链接和回读校验结果。
```

## 模型与图纸

| 10° 扇区 · 一体式金属内胆 | 全剖面与 2∶1 瓶口详图 |
| :---: | :---: |
| ![三型瓶金属内胆](images/model.gif) | ![三型瓶 CAD 图纸](images/drawing.png) |

二维 STEP 为轴对称截面，三维 STEP 为一体式实体。DXF 和 DWG 包含 1∶1 整瓶全剖面、封头与瓶口详图及尺寸表。

**运行环境**　Windows · Abaqus/CAE 2025 实测。Skill 需要 PowerShell 和 Python 3.8+。仅导出 DXF 可使用系统 Python，生成 CAE 和 STEP 需要 Abaqus，导出 DWG 另需 AutoCAD 和 pywin32。

---

IY · 中国石油大学（华东） · [Z25150070@s.upc.edu.cn](mailto:Z25150070@s.upc.edu.cn) · [Ⅳ 型瓶插件](https://github.com/IY724/TypeIV-Vessel-Builder)
