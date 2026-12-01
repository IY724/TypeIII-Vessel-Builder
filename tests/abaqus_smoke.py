# -*- coding: utf-8 -*-
"""Abaqus noGUI 冒烟测试：参考参数及界面预置，均覆盖三种封头和 2D/3D。

运行：abaqus cae noGUI=tests/abaqus_smoke.py
（在 CAE 内核中执行，验证 build_vessel 全链路：草图→Part→几何检查→体积）
"""
import os
import sys
import traceback

# Abaqus noGUI 脚本没有 __file__：以启动目录为准（从项目根目录启动），否则用绝对路径
try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    HERE = os.getcwd()
if not os.path.isfile(os.path.join(HERE, 'type3_builder_kernel.py')):
    HERE = r'F:\abaqus_temp\Type-Ⅲ-Vessel-Builder'
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import type3_builder_kernel as k
from abaqus import mdb

# 脚本参考尺寸下，半球选用 L=1570，为 R_nf=28 的颈部过渡留出空间。
CASES = [
    ('hemispherical', '2D', 360.0, 1570.0),
    ('semiellipsoidal', '2D', 360.0, 1520.0),
    ('isotensoid', '2D', 360.0, 1520.0),
    ('hemispherical', '3D', 90.0, 1570.0),
    ('semiellipsoidal', '3D', 10.0, 1520.0),
    ('isotensoid', '3D', 30.0, 1520.0),
]

fails = []
lines = []
reference_cases = [('Smoke', head, dim, sector, {'overallLength': overall})
                   for head, dim, sector, overall in CASES]
preset_cases = [('SmokePreset', head, dim, sector, k.GUI_PRESET_PARAMS)
                for head, dim, sector, _ in CASES]
for prefix, head, dim, sector, dimensions in reference_cases + preset_cases:
    try:
        rep = k.build_vessel(headType=head, modelDim=dim, sectorAngle=sector,
                             modelName='%s_%s_%s' % (prefix, head, dim), **dimensions)
        v = rep['volumes_mm3']['Vessel']
        part = mdb.models[rep['model']].parts['Vessel']
        if not part.geometryValidity or v <= 0:
            raise ValueError('Invalid geometry or non-positive volume')
        if prefix == 'SmokePreset':
            for name, target in (('outerNeckStraight', dimensions['neckStraightLength']),
                                 ('shoulderThickness', dimensions['shoulderThickness'])):
                if abs(rep['derived'][name] - target) > 1e-7:
                    raise ValueError('Preset constraint %s not satisfied' % name)
        lines.append('SMOKE OK  %-16s %s sector=%-5.0f L=%-7.2f V=%.1f mm^3  model=%s'
                     % (head, dim, sector, rep['params']['overallLength'], v, rep['model']))
    except Exception:
        lines.append('SMOKE FAIL %s %s %s\n%s' % (prefix, head, dim, traceback.format_exc()))
        fails.append((prefix, head, dim, traceback.format_exc(limit=3)))

total = len(reference_cases) + len(preset_cases)
lines.append('SMOKE RESULT: %d/%d passed' % (total - len(fails), total))
report = os.path.join(HERE, 'smoke_result.log')
with open(report, 'w') as f:
    f.write('\n'.join(lines) + '\n')
for ln in lines:
    print(ln)
if fails:
    sys.exit(1)
