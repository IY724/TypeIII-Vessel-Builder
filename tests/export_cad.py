# -*- coding: utf-8 -*-
"""CAD 导出验收 runner：export_cad 全链路 + STEP 回环重导入校验（abaqus noGUI）。

运行：abaqus cae noGUI=tests/export_cad.py [可选 -- 参数JSON路径]
无参数时跑两个内置用例（默认底模 revolveAngle=360 与 10，按实际输入角度
验证全周与楔形两种导出）；带 JSON 时以记录参数跑一个用例。
输出：<项目>/cad/ 下各用例 .stp/.dxf/_params.json + export_cad_result.json。
"""
import json
import os
import sys
import traceback

# Abaqus noGUI 脚本没有 __file__：以启动目录为准，否则回退项目根目录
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
from abaqusConstants import THREE_D, DEFORMABLE_BODY, HIGH

OUT = os.path.join(HERE, 'cad')
if not os.path.isdir(OUT):
    os.makedirs(OUT)

REFERENCE_VOLUME = k.REFERENCE_VOLUME
REL_STEP = 1e-3      # STEP 回环重导入 vs 导出时 CAE 实体体积
REL_PAPPUS = 5e-3    # CAE 实体 vs Pappus（θ° 按 Pappus 线性缩放）
REL_REF = 5e-3       # 默认底模 360° vs REFERENCE_VOLUME


def rel_diff(a, b):
    denom = max(abs(a), abs(b), 1e-12)
    return abs(a - b) / denom


def check_case(tag, case, index):
    rep = k.export_cad(cadOutDir=OUT, **case)
    res = {'tag': tag, 'status': 'OK',
           'step': rep['step'], 'dxf': rep['dxf'],
           'paramsRecord': rep['paramsRecord'],
           'revolveAngle': rep['revolveAngle'],
           'volume_mm3': rep['volume_mm3'],
           'pappusFullVolume_mm3': rep['pappusFullVolume_mm3'],
           'warnings': rep['warnings']}
    lines = ['EXPORT OK %-12s angle=%-4g  V=%.1f mm^3  pappus=%.1f'
             % (tag, rep['revolveAngle'], rep['volume_mm3'],
                rep['pappusFullVolume_mm3'])]

    # 1) CAE 实体 vs Pappus（θ° 线性缩放）
    expect = rep['pappusFullVolume_mm3'] * rep['revolveAngle'] / 360.0
    res['relDiff_pappus'] = rel_diff(rep['volume_mm3'], expect)
    if res['relDiff_pappus'] > REL_PAPPUS:
        raise RuntimeError('体积偏离 Pappus 预期：%.6f > %g'
                           % (res['relDiff_pappus'], REL_PAPPUS))
    lines.append('  PAPPUS(rel=%.2e) OK' % res['relDiff_pappus'])

    # 2) 默认底模 360° 对 REFERENCE_VOLUME
    if tag == 'angle360':
        res['relDiff_reference'] = rel_diff(rep['volume_mm3'], REFERENCE_VOLUME)
        if res['relDiff_reference'] > REL_REF:
            raise RuntimeError('默认底模体积偏离 REFERENCE_VOLUME：%.6f > %g'
                               % (res['relDiff_reference'], REL_REF))
        lines.append('  REFERENCE(rel=%.2e) OK' % res['relDiff_reference'])

    # 3) STEP 回环：重导入 → cells=1 → 体积一致
    acis = mdb.openStep(fileName=rep['step'], scale=1.0)
    model_key = sorted(mdb.models.keys())[0]
    chk = mdb.models[model_key].PartFromGeometryFile(
        name='CadCheck_%d' % index, geometryFile=acis, bodyNum=1,
        dimensionality=THREE_D, type=DEFORMABLE_BODY)
    res['stepReimport_cells'] = len(chk.cells)
    if res['stepReimport_cells'] != 1:
        raise RuntimeError('STEP 重导入应为 1 个 cell，得到 %d'
                           % res['stepReimport_cells'])
    vol_chk = chk.getMassProperties(relativeAccuracy=HIGH)['volume']
    res['stepReimport_volume_mm3'] = vol_chk
    res['relDiff_step'] = rel_diff(vol_chk, rep['volume_mm3'])
    if res['relDiff_step'] > REL_STEP:
        raise RuntimeError('STEP 回环体积偏差：%.6f > %g'
                           % (res['relDiff_step'], REL_STEP))
    lines.append('  STEP-REIMPORT(cells=1, rel=%.2e) OK' % res['relDiff_step'])

    # 4) DXF 产物存在且非空
    if rep['dxf']:
        size = os.path.getsize(rep['dxf'])
        res['dxf_bytes'] = size
        if size < 10000:
            raise RuntimeError('DXF 过小（%d 字节），疑似生成不完整' % size)
        lines.append('  DXF(%d bytes) OK' % size)
    return res, lines


def main():
    json_path = None
    for arg in sys.argv[1:]:
        if arg != '--' and arg.lower().endswith('.json'):
            json_path = arg
            break

    if json_path:
        cases = [('record', {'paramsFile': json_path})]
    else:
        cases = [('angle360', {'revolveAngle': 360.0}),
                 ('angle10', {'revolveAngle': 10.0,
                              'modelName': 'TypeIII_Sector10'})]

    results = []
    lines = []
    fails = 0
    for index, (tag, case) in enumerate(cases):
        try:
            res, case_lines = check_case(tag, case, index)
            results.append(res)
            lines.extend(case_lines)
        except Exception:
            results.append({'tag': tag, 'status': 'FAIL',
                            'error': traceback.format_exc()})
            lines.append('EXPORT FAIL %s\n%s' % (tag, traceback.format_exc()))
            fails += 1

    lines.append('EXPORT RESULT: %d/%d passed' % (len(cases) - fails, len(cases)))
    result_path = os.path.join(OUT, 'export_cad_result.json')
    with open(result_path, 'w') as fh:
        json.dump({'passed': len(cases) - fails, 'total': len(cases),
                   'results': results}, fh, indent=2)
        fh.write('\n')
    for ln in lines:
        print(ln)
    if fails:
        sys.exit(1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
