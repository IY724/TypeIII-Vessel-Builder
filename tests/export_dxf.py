# -*- coding: utf-8 -*-
"""纯 Python DXF 导出入口（不需要 Abaqus）。

运行：python -I tests/export_dxf.py [参数JSON路径]
JSON 可为参数字典或建模/导出的参数记录，缺省 = 默认底模。
复用当前目录中的参数记录时，输出到 cad/，以保留输入记录。
与 tests/export_cad.py 共用 export_cad（此处固定
exportStep=False，不导入 abaqus）。
"""
import json
import os
import sys
import traceback

try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    HERE = os.getcwd()
ROOT = os.path.dirname(HERE)
if not os.path.isfile(os.path.join(ROOT, 'type3_builder_kernel.py')):
    ROOT = r'F:\abaqus_temp\Type-Ⅲ-Vessel-Builder'
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import type3_builder_kernel as k


def main():
    json_path = None
    for arg in sys.argv[1:]:
        if arg != '--' and arg.lower().endswith('.json'):
            json_path = arg
            break
    kw = {}
    if json_path:
        with open(json_path, 'r') as fh:
            kw = json.load(fh)
        if isinstance(kw, dict) and 'params' in kw:
            kw = {'paramsFile': json_path}
            source_dir = os.path.dirname(os.path.abspath(json_path))
            if os.path.samefile(source_dir, os.getcwd()):
                kw['cadOutDir'] = os.path.join(os.getcwd(), 'cad')
    kw['exportStep'] = False
    kw.setdefault('exportDxf', True)

    rep = k.export_cad(**kw)
    lines = ['DXF OK %s' % rep['dxf'],
             'PARAMS %s' % rep['paramsRecord'],
             'PAPPUS_FULL_V %.1f mm^3' % rep['pappusFullVolume_mm3']]
    for ln in lines:
        print(ln)
    result_path = os.path.join(rep['cadOutDir'], 'export_dxf_result.json')
    with open(result_path, 'w') as fh:
        json.dump({'status': 'OK', 'dxf': rep['dxf'],
                   'paramsRecord': rep['paramsRecord'],
                   'pappusFullVolume_mm3': rep['pappusFullVolume_mm3'],
                   'warnings': rep['warnings']}, fh, indent=2)
        fh.write('\n')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        with open(os.path.join(os.getcwd(), 'export_dxf_result.json'), 'w') as fh:
            json.dump({'status': 'FAIL', 'error': traceback.format_exc()}, fh)
        sys.exit(1)
