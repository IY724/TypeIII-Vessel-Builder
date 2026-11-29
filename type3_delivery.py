# -*- coding: utf-8 -*-
"""Run a Type-III vessel request from Python or Abaqus/CAE noGUI."""
import argparse
import json
import math
import os
from pathlib import Path
import sys


# Abaqus noGUI may omit __file__. Run it from the directory holding this script.
SCRIPT_DIR = Path(globals().get('__file__', Path.cwd() / 'type3_delivery.py')).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import type3_builder_kernel as kernel


OUTPUT_TYPES = {'cae': 'cae', 'stp': 'step', 'step': 'step', 'cad': 'dxf', 'dxf': 'dxf',
                'dwg': 'dwg'}
REQUEST_KEYS = {'outputs', 'outputRoot', 'modelDim', 'angle', 'paramsFile', 'params'}


def read_object(path):
    with path.open(encoding='utf-8-sig') as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError('%s 必须包含一个 JSON 对象' % path)
    return data


def write_record(path, data):
    with path.open('w', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=True, indent=2, allow_nan=False)
        stream.write('\n')


def resolve_request(path):
    """Resolve a preset or parameter record into one canonical build geometry."""
    request = read_object(path)
    unknown = sorted(request.keys() - REQUEST_KEYS)
    if unknown:
        raise ValueError('请求包含未知字段：%s' % ', '.join(unknown))
    outputs = request.get('outputs')
    if not isinstance(outputs, list) or not outputs:
        raise ValueError('outputs 需要列出一种或多种产物：cae、step、dxf、dwg')
    names = [str(name).strip().lower().lstrip('.') for name in outputs]
    try:
        outputs = list(dict.fromkeys(OUTPUT_TYPES[name] for name in names))
    except KeyError as exc:
        raise ValueError('未知产物 %r。可选 cae、step、dxf、dwg' % exc.args[0]) from None

    changes = request.get('params', {})
    if not isinstance(changes, dict):
        raise ValueError('params 必须是几何参数对象')
    source_path = request.get('paramsFile')
    output_root = request.get('outputRoot', '.')
    for name, value in (('paramsFile', source_path), ('outputRoot', output_root)):
        if name == 'paramsFile' and value is None:
            continue
        if not isinstance(value, str) or not value.strip():
            raise ValueError('%s 需要有效的路径字符串' % name)
    record = {}
    if source_path:
        source_path = (path.parent / source_path).resolve()
        record = read_object(source_path)
        if not isinstance(record.get('params'), dict):
            raise ValueError('参数记录缺少 params 对象：%s' % source_path)
        params = dict(record['params'])
    else:
        params = dict(kernel.GUI_PRESET_PARAMS)
        if 'overallLength' in changes:
            params.pop('neckStraightLength', None)
        if 'neckFillet' in changes:
            params.pop('shoulderThickness', None)
    params.update(changes)

    dim = str(request.get('modelDim', record.get('modelDim', '3D'))).strip().upper()
    if dim == 'AXISYMMETRIC':
        dim = '2D'
    if dim not in ('2D', '3D'):
        raise ValueError('modelDim 必须是 2D 或 3D')
    recorded_angle = record.get('revolveAngle', record.get('sector', 360.0))
    angle_value = request.get('angle', changes.get('sectorAngle', recorded_angle))
    try:
        angle = float(angle_value)
    except (TypeError, ValueError):
        raise ValueError('angle 必须为度数') from None
    if not math.isfinite(angle) or not 0.0 < angle <= 360.0:
        raise ValueError('angle 需要在 (0, 360] 范围内')
    params['sectorAngle'] = angle

    profile = kernel.generate_profile(params)
    model = profile['params']['modelName']
    if (not model or model in ('.', '..') or model.rstrip(' .') != model
            or any(ch in model for ch in '<>:"/\\|?*') or any(ord(ch) < 32 for ch in model)):
        raise ValueError('modelName 需要是有效的单一名称，不能含路径字符')
    return {
        'status': 'PLANNED',
        'outputRoot': str((path.parent / output_root).resolve()),
        'outputs': outputs,
        'modelDim': dim,
        'sector': 360.0 if dim == '2D' else angle,
        'revolveAngle': angle,
        'paramsFile': str(source_path) if source_path else None,
        'params': profile['params'],
        'designInputs': profile['designInputs'],
        'derived': profile['derived'],
        'warnings': profile['warnings'],
    }


def reserve_output(root, model):
    """Keep each request together and avoid overwriting earlier deliveries."""
    root.mkdir(parents=True, exist_ok=True)
    index = 1
    while True:
        folder = root / (model if index == 1 else '%s_%d' % (model, index))
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            index += 1


def relative_difference(actual, expected):
    return abs(actual - expected) / max(abs(actual), abs(expected), 1e-12)


def check_step(path, expected_volume):
    from abaqus import mdb
    from abaqusConstants import DEFORMABLE_BODY, HIGH, THREE_D

    name = 'Type3StepVerification'
    model = mdb.Model(name=name)
    try:
        geometry = mdb.openStep(fileName=path, scale=1.0)
        part = model.PartFromGeometryFile(name='Imported', geometryFile=geometry, bodyNum=1,
                                          dimensionality=THREE_D, type=DEFORMABLE_BODY)
        volume = part.getMassProperties(relativeAccuracy=HIGH)['volume']
        difference = relative_difference(volume, expected_volume)
        if not part.geometryValidity or len(part.cells) != 1 or difference > 1e-3:
            raise RuntimeError('STEP 回读失败：实体数 %d，体积偏差 %.3g' % (len(part.cells), difference))
        return {'cells': len(part.cells), 'volume_mm3': volume, 'relDiff': difference}
    finally:
        del mdb.models[name]


def check_step_face(path, expected_area):
    from abaqus import mdb
    from abaqusConstants import DEFORMABLE_BODY, THREE_D

    name = 'Type3StepVerification'
    model = mdb.Model(name=name)
    try:
        geometry = mdb.openStep(fileName=path, scale=1.0)
        part = model.PartFromGeometryFile(name='Imported', geometryFile=geometry, bodyNum=1,
                                          dimensionality=THREE_D, type=DEFORMABLE_BODY)
        area = part.faces[0].getSize(printResults=False) if part.faces else None
        difference = relative_difference(area, expected_area)
        if not part.geometryValidity or len(part.faces) != 1 or difference > 1e-3:
            raise RuntimeError('STEP 回读失败：面数 %d，面积偏差 %.3g'
                               % (len(part.faces), difference))
        return {'faces': len(part.faces), 'area_mm2': area, 'relDiff': difference}
    finally:
        del mdb.models[name]


def python_exe():
    """Prefer a real CPython over the host interpreter (Abaqus may embed one)."""
    import shutil
    for candidate in (os.environ.get('TYPE3_PYTHON'), shutil.which('python'),
                      shutil.which('python3')):
        if candidate and Path(candidate).is_file():
            return candidate
    return sys.executable


def autocad_available():
    """Return (ok, reason). AutoCAD COM is optional: DWG only."""
    try:
        import pythoncom  # noqa: F401
        import win32com.client
    except ImportError:
        return False, '未安装 pywin32，无法调用 AutoCAD COM'
    try:
        import pythoncom
        try:
            win32com.client.GetActiveObject('AutoCAD.Application')
        except pythoncom.com_error:
            win32com.client.Dispatch('AutoCAD.Application')
        return True, ''
    except Exception as exc:
        return False, '未检测到可用的 AutoCAD：%s' % exc


def convert_dwg(dxf_path, dwg_path):
    """Convert through the bundled export_dwg helper; raise on failure."""
    import subprocess
    helper = SCRIPT_DIR / 'export_dwg.py'
    if not helper.is_file():
        helper = SCRIPT_DIR / 'tests' / 'export_dwg.py'
    if not helper.is_file():
        raise RuntimeError('缺少 export_dwg.py，无法转换 DWG')
    completed = subprocess.run(
        [python_exe(), '-I', str(helper), str(dxf_path), str(dwg_path)],
        capture_output=True, text=True, timeout=600)
    if completed.returncode != 0 or not Path(dwg_path).is_file():
        detail = (completed.stderr or completed.stdout or '').strip().splitlines()
        raise RuntimeError('DWG 转换失败：%s' % (detail[-1] if detail else '未知原因'))
    return Path(dwg_path).stat().st_size


def deliver(plan):
    outputs = plan['outputs']
    needs_abaqus = 'cae' in outputs or 'step' in outputs
    if needs_abaqus:
        try:
            from abaqus import mdb
        except ImportError:
            raise RuntimeError('生成 CAE 或 STEP 需要用 abaqus cae noGUI 运行本入口') from None
    params = plan['params']
    folder = reserve_output(Path(plan['outputRoot']), params['modelName'])
    record_path = folder / 'delivery_result.json'
    result = dict(plan, status='RUNNING', savedBy='type3_delivery',
                  outputDir=str(folder), files={}, checks={})
    saved_cwd = Path.cwd()
    try:
        os.chdir(folder)
        wants_dxf = 'dxf' in outputs or 'dwg' in outputs
        if 'step' in outputs or wants_dxf:
            cad = kernel.export_cad(cadOutDir=str(folder), revolveAngle=plan['revolveAngle'],
                                    exportStep='step' in outputs, exportDxf=wants_dxf,
                                    modelDim=plan['modelDim'], **params)
            for kind in ('step', 'dxf'):
                if cad[kind]:
                    result['files'][kind] = cad[kind]
            result['params'] = cad['params']
            result['paramsRecord'] = cad['paramsRecord']
            if 'step' in outputs and plan['modelDim'] == '2D':
                # 2D：STEP 是轴对称截面面模型，按面积校验
                result['checks']['stepReadback'] = check_step_face(cad['step'],
                                                                   cad['area_mm2'])
            elif 'step' in outputs:
                volume = cad['volume_mm3']
                expected = cad['pappusFullVolume_mm3'] * plan['revolveAngle'] / 360.0
                difference = relative_difference(volume, expected)
                if difference > 5e-3:
                    raise RuntimeError('STEP 扇区体积与子午线核算偏差 %.3g' % difference)
                result['checks']['stepPappusRelDiff'] = difference
                result['checks']['stepReadback'] = check_step(cad['step'], volume)
            if wants_dxf:
                with Path(cad['dxf']).open(encoding='ascii') as stream:
                    data = stream.read()
                polyline_count = data.count('\nPOLYLINE\n')
                if polyline_count != 2 or not data.rstrip().endswith('\nEOF'):
                    raise RuntimeError('DXF 回读未找到完整的双壁全剖面')
                result['checks']['dxfPolylines'] = polyline_count

        if 'dwg' in outputs:
            # DWG is optional: keep DXF when AutoCAD is absent and report why.
            ok, reason = autocad_available()
            if not ok:
                result['status'] = 'PARTIAL'
                result['warnings'] = list(result.get('warnings', [])) + [
                    '%s；DWG 未生成，DXF 已保留：%s' % (reason, result['files'].get('dxf', ''))]
                result['skipped'] = ['dwg']
            else:
                dwg_path = Path(cad['dxf']).with_suffix('.dwg')
                if dwg_path.exists():
                    dwg_path.unlink()
                result['files']['dwg'] = str(dwg_path)
                result['checks']['dwgBytes'] = convert_dwg(cad['dxf'], dwg_path)

        if 'cae' in outputs:
            built = kernel.build_vessel(modelDim=plan['modelDim'], **params)
            part = mdb.models[built['model']].parts['Vessel']
            if not part.geometryValidity:
                raise RuntimeError('Abaqus 模型未通过几何检查')
            result['params'] = built['params']
            result['paramsRecord'] = built['paramsRecord']
            result['model'] = built['model']
            volume = built['volumes_mm3']['Vessel']
            result['checks']['caeVolume_mm3'] = volume
            if 'step' in outputs and plan['modelDim'] == '2D':
                difference = relative_difference(cad['area_mm2'],
                                                built['areas_mm2']['Vessel'])
                if difference > 5e-3:
                    raise RuntimeError('CAE 与 STEP 面积偏差 %.3g' % difference)
                result['checks']['caeStepRelDiff'] = difference
            elif 'step' in outputs:
                difference = relative_difference(cad['volume_mm3'], volume)
                if difference > 5e-3:
                    raise RuntimeError('CAE 与 STEP 体积偏差 %.3g' % difference)
                result['checks']['caeStepRelDiff'] = difference

            cae_path = folder / ('%s.cae' % built['model'])
            mdb.saveAs(pathName=str(cae_path))
            result['files']['cae'] = str(cae_path)

        for kind, path in result['files'].items():
            if not Path(path).is_file() or not Path(path).stat().st_size:
                raise RuntimeError('未生成有效的 %s 文件：%s' % (kind, path))
        skipped = set(result.get('skipped', []))
        if set(result['files']) | skipped != set(outputs):
            raise RuntimeError('请求的产物尚未齐全')
        if result.get('status') != 'PARTIAL':
            result['status'] = 'OK'
        write_record(Path(result['paramsRecord']), result)
    except Exception as exc:
        result['status'] = 'FAIL'
        result['error'] = str(exc)
        raise
    finally:
        os.chdir(saved_cwd)
        write_record(record_path, result)
        print('TYPE3_DELIVERY_RESULT %s' % record_path)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', required=True, type=Path, help='Path to the request JSON')
    parser.add_argument('--plan', action='store_true', help='Resolve dimensions without writing outputs')
    # Abaqus may keep its launcher arguments in sys.argv before the user arguments.
    args, _ = parser.parse_known_args([arg for arg in sys.argv[1:] if arg != '--'])
    request_path = args.request.resolve()
    plan = resolve_request(request_path)
    if args.plan:
        print(json.dumps(plan, ensure_ascii=True, indent=2))
    else:
        deliver(plan)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, RuntimeError) as error:
        print('TYPE3_DELIVERY_ERROR %s' % error, file=sys.stderr)
        sys.exit(1)
