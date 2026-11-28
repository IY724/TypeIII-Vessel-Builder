# -*- coding: utf-8 -*-
"""构建三型瓶 10° 扇区实体并用 Abaqus Viewer 渲染三种放大视图。

运行：abaqus cae noGUI=tests/render_model.py
输出：renders/render_<head>_section.png（Front 竖版 = 子午切面整条）
      renders/render_<head>_pole.png   （Front 竖版 + 3.2x = 极部细节放大）
      renders/render_<head>_iso.png    （ISO = 扇区立体）
      renders/TypeIII_Vessel_Models.cae
"""
import os
import sys
import traceback

try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    HERE = os.getcwd()
if not os.path.isfile(os.path.join(HERE, 'type3_builder_kernel.py')):
    HERE = r'F:\abaqus_temp\Type-Ⅲ-Vessel-Builder'
if HERE not in sys.path:
    sys.path.insert(0, HERE)

RENDER_DIR = os.path.join(HERE, 'renders')
if not os.path.isdir(RENDER_DIR):
    os.makedirs(RENDER_DIR)

import type3_builder_kernel as k
from abaqus import mdb, session
from abaqusConstants import PNG, ON, OFF, SOLID

HEADS = ['semiellipsoidal', 'hemispherical', 'isotensoid']
SECTOR = 10.0
report = {}
lines = []

for head in HEADS:
    try:
        report[head] = k.build_vessel(headType=head, modelDim='3D', sectorAngle=SECTOR,
                                      modelName='Render_%s' % head,
                                      **k.GUI_PRESET_PARAMS)
        lines.append('BUILD OK %s  V=%.0f mm^3' %
                     (head, report[head]['volumes_mm3']['Vessel']))
    except Exception:
        lines.append('BUILD FAIL %s\n%s' % (head, traceback.format_exc()))

try:
    session.graphicsOptions.setValues(backgroundStyle=SOLID,
                                      backgroundColor='#FFFFFF')
    vp = session.viewports['Viewport: 1']
    vp.maximize()
    try:
        vp.viewportAnnotationOptions.setValues(triad=ON, legend=OFF,
                                               title=OFF, state=OFF)
    except Exception:
        pass

    # (tag, view, 图幅, 变换)：None=fitView；(rx, ry)=旋转后 fitView；数字=极部
    # 世界坐标视野高（Front 竖版，中心对准 +Y 封头与极孔端面）
    VIEWS = [('section', 'Front', (720, 1440), None),
             ('pole', 'Front', (720, 1440), 480.0),
             ('iso', 'Iso', (1400, 1100), (0, 70))]

    for head in HEADS:
        if head not in report:
            continue
        part = mdb.models[report[head]['model']].parts['Vessel']
        vp.setValues(displayedObject=part)
        for tag, vname, size, extra in VIEWS:
            session.pngOptions.setValues(imageSize=size)
            vp.view.setValues(session.views[vname])
            vp.view.fitView()
            if isinstance(extra, tuple):
                vp.view.rotate(extra[0], extra[1])
                vp.view.fitView()
            elif extra:
                # 极部放大：cameraTarget 指定视野中心（本机 View.setValues 不支持
                # xCenter/yCenter，但支持 cameraTarget + 世界坐标 width/height）
                d = report[head]['derived']
                vp.view.setValues(
                    cameraTarget=(95.0, d['poleFace'] - 0.25 * extra, 0.0),
                    width=extra * size[0] / float(size[1]), height=extra)
            fn = os.path.join(RENDER_DIR, 'render_%s_%s.png' % (head, tag))
            session.printToFile(fn, format=PNG)
            lines.append('RENDER OK %s %s -> %s' % (head, tag, fn))
except Exception:
    lines.append('RENDER FAIL:\n' + traceback.format_exc())

try:
    cae_path = os.path.join(RENDER_DIR, 'TypeIII_Vessel_Models.cae')
    mdb.saveAs(pathName=cae_path)
    lines.append('SAVED %s' % cae_path)
except Exception:
    lines.append('SAVE FAIL:\n' + traceback.format_exc())

with open(os.path.join(RENDER_DIR, 'render_result.log'), 'w') as f:
    f.write('\n'.join(lines) + '\n')
for ln in lines:
    print(ln)
