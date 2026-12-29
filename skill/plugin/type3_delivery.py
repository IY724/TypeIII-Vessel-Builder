# -*- coding: utf-8 -*-
"""Type-III Vessel Builder delivery entry (all-metal integrated vessel).

Run with the system Python (no Abaqus needed):
    python -I type3_delivery.py describe
    python -I type3_delivery.py precheck --request <req.json> [--preview <png>]
    python -I type3_delivery.py cad --request <req.json>
Run inside Abaqus/CAE for the model:
    abaqus cae noGUI=type3_delivery.py -- build --request <req.json>
          [--accept-warnings=<token>] [--python <py with pywin32>]

Exit codes: 0 OK/PARTIAL, 1 geometry or runtime error, 2 usage/request error,
3 warnings need confirmation, 5 read-back verification failed.
The last stdout line is "TYPE3_DELIVERY_RESULT <json>".
"""
import base64
import difflib
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import traceback

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_CONFIRM, EXIT_VERIFY = 0, 1, 2, 3, 5
COMMANDS = ('describe', 'precheck', 'cad', 'build')
REQUEST_KEYS = ('outputs', 'outputRoot', 'paramsFile', 'acceptWarnings', 'params',
                'modelDim', 'angle')
OUTPUT_ALIASES = {'cae': 'cae', 'dxf': 'dxf', 'cad': 'dxf', 'step': 'step', 'stp': 'step',
                  'dwg': 'dwg'}
RAW_GEOMETRY = ('barrelRadius', 'boreRadius', 'neckWallThickness')
NOT_ALLOWED = {
    'profileMode': "type3 uses the kernel's single parameterized profile (no profileMode switch)",
}
DESIGN_PAIRS = (
    ('barrelOuterDiameter', 'barrelRadius'),
    ('neckInnerDiameter', 'boreRadius'),
    ('neckOuterDiameter', 'neckWallThickness'),
)
ALTERNATE_PAIRS = (
    ('overallLength', 'neckStraightLength'),
    ('neckFillet', 'shoulderThickness'),
)


class RequestError(ValueError):
    """Malformed request: reported as a usage error (exit code 2)."""


class UsageError(ValueError):
    """Malformed command line (exit code 2)."""


def script_dir():
    """Folder of this script; abaqus cae noGUI=<script> may omit __file__."""
    fallback = None
    for arg in sys.argv:
        if isinstance(arg, str) and arg.lower().endswith('.py'):
            fallback = os.path.dirname(os.path.abspath(arg))
            if os.path.basename(arg).lower() == 'type3_delivery.py':
                return fallback
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except NameError:
        return fallback or os.getcwd()


HERE = script_dir()
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import type3_builder_kernel as K      # noqa: E402
import type3_inputs as I              # noqa: E402
import type3_cad as CAD               # noqa: E402


# ---------------------------------------------------------------------------
#  Request parsing
# ---------------------------------------------------------------------------

def _read_json(path):
    if not os.path.isfile(path):
        raise RequestError('request file not found: %s' % path)
    try:
        with open(path, encoding='utf-8-sig') as fh:
            doc = json.load(fh)
    except ValueError as exc:
        raise RequestError('request is not valid JSON: %s' % exc) from None
    if not isinstance(doc, dict):
        raise RequestError('request must be a JSON object')
    return doc


def _close(word, choices):
    hit = difflib.get_close_matches(str(word), list(choices), n=1, cutoff=0.6)
    return hit[0] if hit else None


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _allowed_keys():
    return (set(I.SPEC['fields']) | set(I.SPEC['head']['fields'])
            | set(I.SPEC['model']['fields']) | set(RAW_GEOMETRY) | {'headType'})


def _numeric_keys():
    return ((set(I.SPEC['fields']) | set(I.SPEC['head']['fields'])
             | set(I.SPEC['model']['fields'])) - {'modelName', 'modelDim'}) | set(RAW_GEOMETRY)


def _normalize_outputs(raw, where='outputs'):
    if raw is None:
        raw = list(I.DEFAULT_OUTPUTS)
    if not isinstance(raw, list) or not raw:
        raise RequestError('%s must list one or more of: cae, dxf, step, dwg' % where)
    out = []
    for item in raw:
        name = str(item).strip().lower().lstrip('.')
        if name not in OUTPUT_ALIASES:
            raise RequestError('unknown output %r; choose cae, dxf, step, dwg' % (item,))
        kind = OUTPUT_ALIASES[name]
        if kind not in out:
            out.append(kind)
    if 'dwg' in out and 'dxf' not in out:
        out.insert(out.index('dwg'), 'dxf')
    return out


def _default_params():
    params = dict(I.PRIMARY_DEFAULTS)
    params.update(I.SPEC['head']['defaults'])
    params.update(I.SPEC['model']['defaults'])
    params.pop('modelName', None)
    return params


def _merge_params(base, overrides, where='params'):
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, dict):
        raise RequestError('%s must be a JSON object' % where)
    allowed = _allowed_keys()
    numeric = _numeric_keys()
    out = dict(base)
    for key, value in overrides.items():
        if key not in allowed:
            if key in NOT_ALLOWED:
                raise RequestError('%s: %s' % (key, NOT_ALLOWED[key]))
            hint = _close(key, allowed)
            raise RequestError('unknown parameter %r.%s' % (
                key, (' Did you mean %r?' % hint) if hint else ''))
        if key in numeric:
            if not _finite(value):
                raise RequestError('%s must be a finite number; got %r' % (key, value))
            value = float(value)
        elif key == 'modelDim':
            value = str(value).strip().upper()
            if value == 'AXISYMMETRIC':
                value = '2D'
            if value not in ('2D', '3D'):
                raise RequestError("modelDim must be '2D' or '3D'; got %r" % (value,))
        elif key == 'modelName':
            value = str(value).strip()
            if (not value or value in ('.', '..') or value.rstrip(' .') != value
                    or any(ch in value for ch in '<>:"/\\|?*') or any(ord(ch) < 32 for ch in value)):
                raise RequestError('modelName must be a single name without path characters; got %r'
                                   % (value,))
        elif key == 'headType':
            value = str(value).strip().lower()
            if value == 'ellipsoidal':
                value = 'semiellipsoidal'
            if value not in ('semiellipsoidal', 'hemispherical', 'isotensoid'):
                raise RequestError("headType must be 'semiellipsoidal' (or 'ellipsoidal'), "
                                   "'hemispherical' or 'isotensoid'; got %r" % (value,))
        out[key] = value
    return out


def _apply_overrides(base, overrides, where='params'):
    """Merge one layer of parameters, resolving mutually exclusive inputs."""
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, dict):
        raise RequestError('%s must be a JSON object' % where)
    messages = []
    for primary, alternate in ALTERNATE_PAIRS:
        if primary in overrides and alternate in overrides:
            messages.append('%s and %s are mutually exclusive' % (primary, alternate))
    for design, raw in DESIGN_PAIRS:
        if design in overrides and raw in overrides:
            messages.append('%s and %s are mutually exclusive' % (design, raw))
    if messages:
        raise RequestError('%s: %s' % (where, '; '.join(messages)))
    merged = _merge_params(base, overrides, where)
    for primary, alternate in ALTERNATE_PAIRS:
        if alternate in overrides:
            merged.pop(primary, None)
        elif primary in overrides:
            merged.pop(alternate, None)
    for design, raw in DESIGN_PAIRS:
        if raw in overrides:
            merged.pop(design, None)
        elif design in overrides:
            merged.pop(raw, None)
    return merged


def _finalize(p):
    dim = p.get('modelDim', '2D')
    if p.get('modelName') in (None, ''):
        p['modelName'] = dict(I.MODEL_NAMES)[dim]
    head = p.get('headType', 'semiellipsoidal')
    if head == 'hemispherical':
        p['ellipRatio'] = 1.0
    elif head == 'semiellipsoidal':
        if abs(float(p.get('ellipRatio', 1.2)) - 1.0) < 1e-12:
            p['headType'] = 'hemispherical'
    if dim == '2D':
        p['sectorAngle'] = 360.0
    else:
        angle = p.get('sectorAngle', 10.0)
        if not (0.0 < angle <= 360.0):
            raise RequestError('sectorAngle must be in (0, 360]; got %r' % (angle,))
    return p


def finalize_params(params):
    """Fill defaults, normalize head/length conventions and validate ranges."""
    return _finalize(_apply_overrides(_default_params(), params or {}))


def kernel_args(params):
    return {k: v for k, v in params.items() if k in K.PROFILE_INPUTS}


def parse_request(path):
    """Read a request file -> dict with resolved outputs, paths and params."""
    path = os.path.abspath(path)
    raw = _read_json(path)
    errors = []
    for key in sorted(raw, key=str):
        if key not in REQUEST_KEYS:
            hint = _close(key, REQUEST_KEYS)
            errors.append('unknown request key %r%s' % (key, (' (did you mean %r?)' % hint) if hint else ''))
    if errors:
        raise RequestError('; '.join(errors))
    outputs = _normalize_outputs(raw.get('outputs'))
    base = _default_params()
    params_file = raw.get('paramsFile')
    if params_file is not None:
        if not isinstance(params_file, str) or not params_file.strip():
            raise RequestError('paramsFile must be a path string')
        params_file = os.path.abspath(os.path.join(os.path.dirname(path), params_file))
        record = _read_json(params_file)
        if not isinstance(record.get('params'), dict):
            raise RequestError('paramsFile has no params object: %s' % params_file)
        record_params = dict(record['params'])
        # Older records keep the modelling mode / revolve angle beside params.
        if 'modelDim' not in record_params and record.get('modelDim') is not None:
            record_params['modelDim'] = record['modelDim']
        if 'sectorAngle' not in record_params:
            legacy_angle = record.get('revolveAngle', record.get('sector'))
            if legacy_angle is not None:
                record_params['sectorAngle'] = legacy_angle
        base = _apply_overrides(base, record_params, 'paramsFile.params')
    overrides = raw.get('params')
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, dict):
        raise RequestError('params must be a JSON object')
    overrides = dict(overrides)
    # Legacy request shape: modelDim / angle at the top level.
    if raw.get('modelDim') is not None and 'modelDim' not in overrides:
        overrides['modelDim'] = raw['modelDim']
    if raw.get('angle') is not None and 'sectorAngle' not in overrides:
        overrides['sectorAngle'] = raw['angle']
    merged = _apply_overrides(base, overrides)
    params = _finalize(merged)
    root = raw.get('outputRoot') or '.'
    if not isinstance(root, str) or not root.strip():
        raise RequestError('outputRoot must be a path string')
    output_root = os.path.abspath(os.path.join(os.path.dirname(path), root))
    return {
        'requestPath': path,
        'dir': os.path.dirname(path),
        'outputs': outputs,
        'outputRoot': output_root,
        'paramsFile': params_file,
        'acceptWarnings': bool(raw.get('acceptWarnings', False)),
        'params': params,
    }


# ---------------------------------------------------------------------------
#  Evaluation (pure Python)
# ---------------------------------------------------------------------------

def review_token(args, warnings):
    payload = {'params': {k: args[k] for k in sorted(args) if k in _allowed_keys()},
               'warnings': [w.get('message') for w in warnings]}
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode('utf-8')).hexdigest()[:20]


def metrics_of(resolved, derived, profile):
    R_out = float(resolved['barrelRadius']) + float(resolved['linerThickness'])
    return {
        'volumeL': CAD.capacity_liters(profile) if profile is not None else None,
        'metalVolumeL': (K.loop_volume_moment(K.sample_segments(profile['segments']), 360.0) / 1e6
                         if profile is not None else None),
        'LOverD': float(resolved['overallLength']) / (2.0 * R_out),
        'domeDepth': derived.get('domeDepth'),
        'neckStraight': derived.get('outerNeckStraight', derived.get('neckStraight')),
        'shoulderThickness': derived.get('shoulderThickness'),
        'outerRadius': R_out,
        'neckOuterRadius': derived.get('neckOuterRadius'),
        'knuckleThickness': resolved.get('knuckleThickness'),
        'knuckleLength': resolved.get('knuckleLength'),
        'poleFillet': resolved.get('poleFillet'),
        'boreFillet': resolved.get('boreFillet'),
    }


def evaluate(params):
    """Run the single kernel check and build the profile when the geometry is valid."""
    args = kernel_args(params)
    warnings, errors = [], []
    profile, derived = None, {}
    status = 'OK'
    try:
        profile = K.generate_profile(args)
        for text in profile.get('warnings') or []:
            warnings.append({'severity': 'WARNING', 'code': 'geometry', 'field': None,
                             'message': str(text), 'plain': str(text), 'fix': None})
        if warnings:
            status = 'WARNING'
        derived = profile.get('derived') or {}
        profile['modelDim'] = params.get('modelDim', '2D')
        profile['params']['modelDim'] = params.get('modelDim', '2D')
    except Exception as exc:
        status = 'ERROR'
        profile = None
        errors = [{'severity': 'ERROR', 'code': 'geometry', 'field': None, 'value': None,
                   'message': str(exc), 'plain': str(exc), 'fix': None, 'source': 'geometry'}]
    token = review_token(params, warnings) if warnings and status != 'ERROR' else None
    resolved = None
    if profile is not None:
        resolved = dict(profile['params'])
    return {
        'params': params, 'kernelArgs': args, 'resolved': resolved, 'status': status,
        'buildAllowed': status != 'ERROR', 'errors': errors, 'warnings': warnings,
        'reviewToken': token, 'requiresConfirmation': bool(warnings) and status != 'ERROR',
        'metrics': metrics_of(resolved, derived, profile) if resolved else {},
        'derived': derived, 'profile': profile,
        'designInputs': profile.get('designInputs') if profile is not None else {},
    }


def preview_payload(raw_params, show_values=True):
    """Used by the web designer: resolve + check + render the live section."""
    params = finalize_params(raw_params or {})
    ev = evaluate(params)
    out = {
        'status': ev['status'], 'buildAllowed': ev['buildAllowed'],
        'requiresConfirmation': ev['requiresConfirmation'],
        'errors': ev['errors'], 'warnings': ev['warnings'],
        'metrics': ev['metrics'], 'token': ev['reviewToken'],
        'params': ev['params'], 'resolved': ev['resolved'],
        'designInputs': ev['designInputs'], 'derived': ev['derived'],
    }
    if ev['profile'] is not None:
        try:
            out['svg'] = CAD.render_preview_svg(ev['profile'], show_values=bool(show_values))
        except Exception as exc:
            out['svgError'] = str(exc)
        try:
            png = CAD.render_preview_png(ev['profile'], None, show_values=bool(show_values))
            out['png'] = base64.b64encode(png['bytes']).decode('ascii')
        except Exception as exc:
            out['previewError'] = str(exc)
    return out


# ---------------------------------------------------------------------------
#  Delivery helpers
# ---------------------------------------------------------------------------

def _now():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _file_entry(path):
    return {'path': path, 'bytes': os.path.getsize(path) if os.path.isfile(path) else 0}


def reserve_folder(root, model):
    os.makedirs(root, exist_ok=True)
    index = 1
    while True:
        folder = os.path.join(root, model if index == 1 else '%s_%d' % (model, index))
        try:
            os.makedirs(folder)
            return folder
        except FileExistsError:
            index += 1


def write_params_record(folder, resolved, derived, model_dim, sector, design_inputs=None):
    params = dict(resolved)
    params['modelDim'] = model_dim
    params['sectorAngle'] = sector
    record = {
        'savedBy': 'type3_delivery', 'tool': I.SPEC['tool'],
        'params': params, 'designInputs': design_inputs or {},
        'derived': derived, 'modelDim': model_dim, 'sectorAngle': sector,
        'time': _now(),
    }
    path = os.path.join(folder, '%s_params.json' % params['modelName'])
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2, default=str)
        fh.write('\n')
    return path


def _refresh_sizes(result):
    for entry in (result.get('files') or {}).values():
        if isinstance(entry, dict) and entry.get('path') and os.path.isfile(entry['path']):
            entry['bytes'] = os.path.getsize(entry['path'])


def _write_result(folder, result):
    _refresh_sizes(result)
    path = os.path.join(folder, 'delivery_result.json')
    result['resultPath'] = path
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2, default=str)
        fh.write('\n')
    return path


def _python_candidates(explicit=None):
    seen = []
    for cand in (explicit, os.environ.get('TYPE3_PYTHON'), r'E:\python\python.exe',
                 shutil.which('python'), shutil.which('python3')):
        if cand and os.path.isfile(cand) and os.path.normcase(cand) not in [
                os.path.normcase(s) for s in seen]:
            seen.append(cand)
    return seen


def _find_win32_python(explicit=None):
    for cand in _python_candidates(explicit):
        try:
            done = subprocess.run([cand, '-c', 'import win32com.client'], capture_output=True,
                                  timeout=30)
            if done.returncode == 0:
                return cand
        except Exception:
            continue
    return None


def convert_dwg(dxf_path, dwg_path, python_exe=None):
    """Convert DXF -> DWG with the bundled helper; returns (ok, info)."""
    helper = os.path.join(HERE, 'type3_export_dwg.py')
    if not os.path.isfile(helper):
        return False, 'type3_export_dwg.py missing'
    py = _find_win32_python(python_exe)
    if py is None:
        return False, 'no Python with pywin32 found for AutoCAD COM'
    try:
        done = subprocess.run([py, '-I', helper, dxf_path, dwg_path],
                              capture_output=True, text=True, timeout=600,
                              encoding='utf-8', errors='replace')
    except Exception as exc:
        return False, 'DWG conversion error: %s' % exc
    if done.returncode != 0 or not os.path.isfile(dwg_path):
        tail = (done.stderr or done.stdout or '').strip().splitlines()
        return False, 'DWG conversion failed: %s' % (tail[-1] if tail else 'unknown error')
    return True, done.stdout.strip()


def _say(req, text):
    print(text, flush=True)
    path = req.get('requestPath') if isinstance(req, dict) else None
    if path:
        try:
            with open(path + '.delivery.log', 'a', encoding='utf-8') as fh:
                fh.write(str(text) + '\n')
        except Exception:
            pass


def _begin_log(req):
    path = req.get('requestPath') if isinstance(req, dict) else None
    if path:
        try:
            with open(path + '.delivery.log', 'w', encoding='utf-8') as fh:
                fh.write('')
        except Exception:
            pass


def _stage(req, name):
    path = req.get('requestPath') if isinstance(req, dict) else None
    if path:
        try:
            with open(path + '.stage', 'w', encoding='utf-8') as fh:
                fh.write(name)
        except Exception:
            pass
    _say(req, '[stage] ' + name)


def _write_pointer(req, result, code):
    path = req.get('requestPath') if isinstance(req, dict) else None
    if not path:
        return
    payload = {'resultPath': result.get('resultPath') if isinstance(result, dict) else None,
               'outputDir': result.get('outputDir') if isinstance(result, dict) else None,
               'status': result.get('status') if isinstance(result, dict) else 'FAIL',
               'exitCode': code}
    try:
        with open(path + '.delivery.json', 'w', encoding='utf-8') as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write('\n')
    except Exception:
        pass


def _emit_json_block(data):
    print('TYPE3_JSON_BEGIN')
    print(json.dumps(data, ensure_ascii=False, indent=1, default=str))
    print('TYPE3_JSON_END')


def _final(result, code, status=None, req=None):
    status = status or result.get('status', 'FAIL')
    payload = {'exitCode': code, 'status': status,
               'resultPath': result.get('resultPath'),
               'outputDir': result.get('outputDir')}
    if req is not None:
        _stage(req, 'done')
        _say(req, '[done] status=%s outputDir=%s' % (status, result.get('outputDir')))
        _write_pointer(req, result, code)
    print('TYPE3_DELIVERY_RESULT ' + json.dumps(payload, ensure_ascii=False, default=str))
    return code

# ---------------------------------------------------------------------------
#  Commands
# ---------------------------------------------------------------------------

def cmd_describe():
    spec = I.describe()
    _emit_json_block(spec)
    print('TYPE3_DELIVERY_RESULT ' + json.dumps(
        {'exitCode': EXIT_OK, 'status': 'OK', 'command': 'describe'}, ensure_ascii=False))
    return EXIT_OK


def _preview_path(req, opts):
    if opts.get('preview'):
        return os.path.abspath(opts['preview'])
    return os.path.join(req['dir'], '%s_preview.png' % req['params']['modelName'])


def cmd_precheck(opts):
    req = parse_request(opts['request'])
    _begin_log(req)
    _stage(req, 'precheck')
    ev = evaluate(req['params'])
    _say(req, '[precheck] status=%s warnings=%d errors=%d' % (
        ev['status'], len(ev['warnings']), len(ev['errors'])))
    preview_path, preview_note = None, None
    if ev['profile'] is not None:
        target = _preview_path(req, opts)
        try:
            CAD.render_preview_png(ev['profile'], target)
            preview_path = target
        except Exception as exc:
            preview_note = 'preview unavailable: %s' % exc
    out = {
        'command': 'precheck', 'requestPath': req['requestPath'],
        'outputs': req['outputs'], 'outputRoot': req['outputRoot'],
        'status': ev['status'], 'buildAllowed': ev['buildAllowed'],
        'requiresConfirmation': ev['requiresConfirmation'],
        'reviewToken': ev['reviewToken'],
        'errors': ev['errors'], 'warnings': ev['warnings'],
        'metrics': ev['metrics'], 'derived': ev['derived'],
        'params': ev['params'], 'resolved': ev['resolved'],
        'designInputs': ev['designInputs'],
        'preview': preview_path, 'previewNote': preview_note,
        'time': _now(),
    }
    _emit_json_block(out)
    code = EXIT_OK if ev['status'] == 'OK' else (EXIT_CONFIRM if ev['status'] == 'WARNING'
                                                else EXIT_ERROR)
    if preview_path:
        _say(req, '[preview] %s' % preview_path)
    print('TYPE3_DELIVERY_RESULT ' + json.dumps({
        'exitCode': code, 'status': ev['status'], 'preview': preview_path,
        'reviewToken': ev['reviewToken']}, ensure_ascii=False))
    return code


def _write_sketch_and_preview(ev, folder, outputs, opts, result):
    """Write DXF (+ preview + params record) and run the DXF read-back check."""
    params = ev['params']
    resolved = dict(ev['resolved'] or {})
    model_dim = params['modelDim']
    sector = params['sectorAngle']
    profile = ev['profile']
    if 'dxf' in outputs:
        dxf_path = os.path.join(folder, '%s_sketch.dxf' % params['modelName'])
        report = CAD.write_profile_dxf(dxf_path, profile)
        result['files']['dxf'] = _file_entry(dxf_path)
        result['checks']['dxfEntities'] = {
            'passed': bool(report.get('ok')), 'arcsChecked': report.get('arcsChecked'),
            'maxArcError_mm': report.get('maxArcError_mm'), 'counts': report.get('counts'),
            'closedLoops': report.get('closedLoops'), 'maxGap_mm': report.get('maxGap_mm'),
            'maxKernelJoinAdjustment_mm': report.get('maxKernelJoinAdjustment_mm'),
            'issues': report.get('issues')}
        if 'dwg' in outputs:
            dwg_path = os.path.splitext(dxf_path)[0] + '.dwg'
            ok, info = convert_dwg(dxf_path, dwg_path, opts.get('python'))
            if ok and os.path.isfile(dwg_path):
                result['files']['dwg'] = _file_entry(dwg_path)
                result['checks']['dwgConverted'] = {'passed': True, 'detail': info[:200]}
            else:
                if 'dwg' not in result['skipped']:
                    result['skipped'].append('dwg')
                result['warnings'].append('DWG was not generated; the DXF sketch is kept: %s' % info)
    preview_path = os.path.join(folder, 'preview.png')
    try:
        CAD.render_preview_png(profile, preview_path)
        result['files']['preview'] = _file_entry(preview_path)
    except Exception as exc:
        result['notes'].append('preview skipped: %s' % exc)
    record = write_params_record(folder, resolved, ev['derived'], model_dim, sector,
                                 ev.get('designInputs'))
    result['files']['paramsRecord'] = _file_entry(record)
    result['paramsRecord'] = record
    result['params'] = resolved
    result['requestParams'] = params
    result['derived'] = ev['derived']
    result['metrics'] = ev['metrics']
    result['designInputs'] = ev.get('designInputs') or {}
    result['modelDim'] = model_dim
    result['sectorAngle'] = sector


def cmd_cad(opts):
    req = parse_request(opts['request'])
    _begin_log(req)
    _stage(req, 'precheck')
    ev = evaluate(req['params'])
    _say(req, '[precheck] status=%s warnings=%d errors=%d' % (
        ev['status'], len(ev['warnings']), len(ev['errors'])))
    if not ev['buildAllowed']:
        result = {'status': 'FAIL', 'error': ev['errors'][0]['plain'] if ev['errors'] else 'invalid',
                  'errors': ev['errors'], 'warnings': ev['warnings'], 'files': {}, 'checks': {},
                  'skipped': [], 'notes': [], 'params': req['params']}
        _emit_json_block(result)
        return _final(result, EXIT_ERROR, 'FAIL', req)
    outputs = [o for o in req['outputs'] if o in ('dxf', 'dwg')]
    if 'dxf' not in outputs:
        outputs.append('dxf')
    warnings = [w['plain'] for w in ev['warnings']]
    folder = reserve_folder(req['outputRoot'], req['params']['modelName'])
    result = {'status': 'RUNNING', 'outputDir': folder, 'requestPath': req['requestPath'],
              'outputs': outputs, 'requestedOutputs': req['outputs'],
              'files': {}, 'checks': {}, 'warnings': warnings, 'skipped': [], 'notes': [],
              'modelDim': req['params']['modelDim'], 'sectorAngle': req['params']['sectorAngle'],
              'time': _now()}
    try:
        _stage(req, 'dxf')
        _say(req, '[dxf] writing sketch for %s' % req['params']['modelName'])
        _write_sketch_and_preview(ev, folder, outputs, opts, result)
        _stage(req, 'verify')
        _say(req, '[verify] checks: %s' % ', '.join(
            '%s=%s' % (k, 'pass' if v.get('passed') else 'fail')
            for k, v in result['checks'].items()))
        fail = [k for k, v in result['checks'].items() if not v.get('passed')]
        if fail:
            result['status'] = 'FAIL'
            result['error'] = 'read-back check failed: %s' % ', '.join(fail)
            _write_result(folder, result)
            _emit_json_block(result)
            return _final(result, EXIT_VERIFY, 'FAIL', req)
        result['status'] = 'PARTIAL' if 'dwg' in result['skipped'] else 'OK'
        result['timeFinished'] = _now()
        _write_result(folder, result)
        _emit_json_block(result)
        return _final(result, EXIT_OK, result['status'], req)
    except Exception as exc:
        result['status'] = 'FAIL'
        result['error'] = str(exc)
        result['traceback'] = traceback.format_exc()
        try:
            _write_result(folder, result)
        except Exception:
            pass
        _say(req, '[fail] %s' % exc)
        _emit_json_block(result)
        return _final(result, EXIT_ERROR, 'FAIL', req)

# ---------------------------------------------------------------------------
#  Build (inside Abaqus/CAE)
# ---------------------------------------------------------------------------

def _rel(actual, expected):
    return abs(actual - expected) / max(abs(expected), 1e-12)


def _inspect_model(db, model_name, HIGH):
    model = db.models[model_name]
    out = {'parts': {}}
    for name in sorted(model.parts.keys()):
        part = model.parts[name]
        three_d = len(part.cells) > 0
        info = {'geometryValidity': bool(part.geometryValidity), 'threeD': three_d,
                'cells': len(part.cells), 'faces': len(part.faces),
                'sets': sorted(part.sets.keys())}
        if three_d:
            info['volume_mm3'] = part.getMassProperties(relativeAccuracy=HIGH)['volume']
        else:
            area = 0.0
            for face in part.faces:
                area += face.getSize(printResults=False)
            info['area_mm2'] = area
        out['parts'][name] = info
    return out


def _step_readback(db, path, expected, model_dim, THREE_D, DEFORMABLE_BODY, HIGH):
    """Import the STEP body and compare its size with the CAE value."""
    report = {}
    tmp_name = 'Type3StepVerification'
    while tmp_name in db.models:
        tmp_name += '_x'
    model = db.Model(name=tmp_name)
    try:
        geom = db.openStep(fileName=path, scale=1.0)
        total, bodies, valid = 0.0, 0, True
        for i in range(1, 12):
            try:
                part = model.PartFromGeometryFile(
                    name='Imp_Vessel_%d' % i, geometryFile=geom, bodyNum=i,
                    dimensionality=THREE_D, type=DEFORMABLE_BODY)
            except Exception:
                break
            valid = valid and bool(part.geometryValidity)
            bodies += 1
            if model_dim == '2D':
                for face in part.faces:
                    total += face.getSize(printResults=False)
            elif len(part.cells) > 0:
                total += part.getMassProperties(relativeAccuracy=HIGH)['volume']
        diff = _rel(total, expected) if bodies else float('inf')
        report['Vessel'] = {'passed': bool(valid and bodies and diff <= 5e-3),
                            'bodies': bodies, 'valid': valid, 'imported': total,
                            'expected': expected, 'relDiff': diff, 'path': path}
        report['allPassed'] = report['Vessel']['passed']
    finally:
        try:
            del db.models[tmp_name]
        except Exception:
            pass
    return report


def cmd_build(opts):
    try:
        from abaqus import mdb
        from abaqusConstants import THREE_D, DEFORMABLE_BODY, HIGH
        import caeModules  # noqa: F401
    except Exception as exc:
        raise RequestError('build must run inside Abaqus/CAE (abaqus cae noGUI=...): %s' % exc)
    req = parse_request(opts['request'])
    _begin_log(req)
    _stage(req, 'precheck')
    ev = evaluate(req['params'])
    params = ev['params']
    _say(req, '[precheck] status=%s warnings=%d errors=%d' % (
        ev['status'], len(ev['warnings']), len(ev['errors'])))
    if not ev['buildAllowed']:
        result = {'status': 'FAIL', 'error': ev['errors'][0]['plain'] if ev['errors'] else 'invalid',
                  'errors': ev['errors'], 'warnings': ev['warnings'], 'files': {}, 'checks': {},
                  'skipped': [], 'notes': [], 'params': params}
        _emit_json_block(result)
        return _final(result, EXIT_ERROR, 'FAIL', req)
    if ev['requiresConfirmation']:
        token = opts.get('accept')
        if not token or token != ev['reviewToken']:
            print('TYPE3_CONFIRMATION_REQUIRED reviewToken=%s' % ev['reviewToken'])
            for w in ev['warnings']:
                print('TYPE3_WARNING ' + w['plain'])
            print('Pass --accept-warnings=<reviewToken> after confirming these warnings.')
            _say(req, '[confirm] warnings need confirmation; reviewToken=%s' % ev['reviewToken'])
            _write_pointer(req, {'status': 'CONFIRMATION_REQUIRED',
                                 'warnings': [w['plain'] for w in ev['warnings']]}, EXIT_CONFIRM)
            print('TYPE3_DELIVERY_RESULT ' + json.dumps({
                'exitCode': EXIT_CONFIRM, 'status': 'CONFIRMATION_REQUIRED',
                'reviewToken': ev['reviewToken'],
                'warnings': [w['plain'] for w in ev['warnings']]}, ensure_ascii=False))
            return EXIT_CONFIRM

    outputs = list(req['outputs'])
    model_dim = params['modelDim']
    sector = params['sectorAngle']
    folder = reserve_folder(req['outputRoot'], params['modelName'])
    result = {
        'status': 'RUNNING', 'outputDir': folder, 'requestPath': req['requestPath'],
        'outputs': outputs, 'files': {}, 'checks': {}, 'notes': [],
        'warnings': [w['plain'] for w in ev['warnings']], 'skipped': [],
        'requestParams': params, 'derived': ev['derived'], 'metrics': ev['metrics'],
        'designInputs': ev.get('designInputs') or {},
        'modelDim': model_dim, 'sectorAngle': sector,
        'acceptWarnings': bool(opts.get('accept')), 'time': _now(),
        'kernelSha256': _sha256(os.path.join(HERE, 'type3_builder_kernel.py')),
        'cadSha256': _sha256(os.path.join(HERE, 'type3_cad.py')),
    }
    saved_cwd = os.getcwd()
    try:
        os.chdir(folder)
        # ---- build the model
        _stage(req, 'build')
        _say(req, '[build] creating model %s (%s, sector %s)' % (
            params['modelName'], model_dim, sector))
        built = K.build_vessel(modelDim=model_dim, **ev['kernelArgs'])
        model_name = built['model']
        result['model'] = model_name
        result['modelNameRequested'] = params['modelName']
        resolved = dict(built['params'])
        resolved['modelDim'] = model_dim
        resolved['sectorAngle'] = sector
        result['params'] = resolved
        # ---- snapshot the build-time geometry, then save and reopen from disk
        before = _inspect_model(mdb, model_name, HIGH)
        cae_path = os.path.join(folder, '%s.cae' % params['modelName'])
        _stage(req, 'save')
        mdb.saveAs(pathName=cae_path)
        _say(req, '[save] %s' % cae_path)
        result['files']['cae'] = _file_entry(cae_path)
        mdb.close()
        try:
            reopened = __import__('abaqus').openMdb(pathName=cae_path)
        except Exception:
            from abaqus import openMdb as _open
            reopened = _open(pathName=cae_path)
        after = _inspect_model(reopened, model_name, HIGH)
        # ---- caeReopen checks
        issues = []
        if set(after['parts']) != {'Vessel'}:
            issues.append('parts %s != [Vessel]' % sorted(after['parts']))
        info = after['parts'].get('Vessel', {})
        if not info.get('geometryValidity'):
            issues.append('geometry invalid after reopen')
        if model_dim == '3D':
            if info.get('cells') != 1:
                issues.append('Vessel cells %s != 1' % info.get('cells'))
            want = built.get('volumes_mm3', {}).get('Vessel')
            got = info.get('volume_mm3')
            if want is not None and got is not None and _rel(got, want) > 5e-4:
                issues.append('Vessel volume %.6f vs %.6f' % (got, want))
        else:
            if info.get('faces') != 1:
                issues.append('Vessel faces %s != 1' % info.get('faces'))
            want = built.get('areas_mm2', {}).get('Vessel')
            got = info.get('area_mm2')
            if want is not None and got is not None and _rel(got, want) > 5e-4:
                issues.append('Vessel area %.6f vs %.6f' % (got, want))
        if 'SET_VESSEL' not in (info.get('sets') or []):
            issues.append('missing set SET_VESSEL')
        result['checks']['caeReopen'] = {
            'passed': not issues, 'issues': issues,
            'parts': {k: {'geometryValidity': v['geometryValidity'],
                          'cells': v['cells'], 'faces': v['faces']}
                      for k, v in after['parts'].items()}}
        # ---- meridian (kernel) vs reopened model
        pts = K.sample_segments(ev['profile']['segments'])
        if model_dim == '3D':
            meridian = K.loop_volume_moment(pts, 360.0) * sector / 360.0
            got = info.get('volume_mm3')
            unit = 'volume_mm3'
        else:
            meridian = K.polygon_area(pts)
            got = info.get('area_mm2')
            unit = 'area_mm2'
        m_issues = []
        m_diff = _rel(got, meridian) if got is not None else float('inf')
        if m_diff > 5e-4:
            m_issues.append('Vessel %.6f vs meridian %.6f' % (got or 0.0, meridian))
        result['checks']['meridianVsModel'] = {
            'passed': not m_issues, 'issues': m_issues, 'relDiff': m_diff,
            'model': got, 'meridian': meridian, 'unit': unit}
        # ---- STEP export from the reopened model and read-back
        if 'step' in outputs:
            _stage(req, 'step')
            _say(req, '[step] exporting STEP from the reopened model')
            part = reopened.models[model_name].parts['Vessel']
            suffix = '_vessel_section.stp' if model_dim == '2D' else '_vessel.stp'
            step_path = os.path.join(folder, params['modelName'] + suffix)
            part.writeStepFile(fileName=step_path)
            result['files']['step'] = _file_entry(step_path)
            if model_dim == '2D':
                area = 0.0
                for face in part.faces:
                    area += face.getSize(printResults=False)
                expected = area
            else:
                expected = part.getMassProperties(relativeAccuracy=HIGH)['volume']
            step_check = _step_readback(reopened, step_path, expected, model_dim,
                                        THREE_D, DEFORMABLE_BODY, HIGH)
            result['checks']['stepReadback'] = step_check
            _say(req, '[step] readback allPassed=%s' % step_check.get('allPassed'))
        # ---- sketch DXF, preview, params record, optional DWG
        _stage(req, 'dxf')
        _say(req, '[dxf] writing sketch, preview and params record')
        ev_after = dict(ev)
        ev_after['resolved'] = resolved
        _write_sketch_and_preview(ev_after, folder, outputs, opts, result)
        # ---- verdict
        _stage(req, 'verify')
        failed = [k for k, v in result['checks'].items()
                  if isinstance(v, dict) and (v.get('passed') is False or
                                              (k == 'stepReadback' and not v.get('allPassed', True)))]
        _say(req, '[verify] checks: %s' % ', '.join(
            '%s=%s' % (k, 'pass' if not (isinstance(v, dict) and v.get('passed') is False) else 'fail')
            for k, v in result['checks'].items()))
        if failed:
            result['status'] = 'FAIL'
            result['error'] = 'read-back verification failed: %s' % ', '.join(sorted(set(failed)))
            _write_result(folder, result)
            _emit_json_block(result)
            return _final(result, EXIT_VERIFY, 'FAIL', req)
        result['status'] = 'PARTIAL' if 'dwg' in result['skipped'] else 'OK'
        result['timeFinished'] = _now()
        _write_result(folder, result)
        _emit_json_block(result)
        return _final(result, EXIT_OK, result['status'], req)
    except Exception as exc:
        result['status'] = 'FAIL'
        result['error'] = str(exc)
        result['traceback'] = traceback.format_exc()
        try:
            _write_result(folder, result)
        except Exception:
            pass
        _say(req, '[fail] %s' % exc)
        _emit_json_block(result)
        return _final(result, EXIT_ERROR, 'FAIL', req)
    finally:
        os.chdir(saved_cwd)


# ---------------------------------------------------------------------------
#  Command line
# ---------------------------------------------------------------------------

def parse_args(argv):
    opts = {'command': None, 'request': None, 'preview': None, 'accept': None,
            'python': None, 'help': False}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == '--':
            i += 1
            continue
        if arg in ('-h', '--help'):
            opts['help'] = True
        elif arg in COMMANDS and opts['command'] is None:
            opts['command'] = arg
        elif arg in ('--request', '--preview', '--python'):
            if i + 1 >= len(argv) or argv[i + 1].startswith('--'):
                raise UsageError('%s needs a value' % arg)
            opts[arg[2:]] = argv[i + 1]
            i += 1
        elif arg.startswith('--request='):
            opts['request'] = arg.split('=', 1)[1]
        elif arg.startswith('--preview='):
            opts['preview'] = arg.split('=', 1)[1]
        elif arg.startswith('--python='):
            opts['python'] = arg.split('=', 1)[1]
        elif arg == '--accept-warnings':
            opts['accept'] = True
        elif arg.startswith('--accept-warnings='):
            value = arg.split('=', 1)[1].strip()
            if not value:
                raise UsageError('--accept-warnings= needs the reviewToken printed by precheck')
            opts['accept'] = value
        elif arg.startswith('--'):
            raise UsageError('unknown option %r' % arg)
        i += 1
    if opts['help']:
        return opts
    if opts['command'] is None:
        raise UsageError('command required: describe, precheck, cad or build')
    if opts['command'] in ('precheck', 'cad', 'build') and not opts['request']:
        raise UsageError('--request <req.json> is required for %s' % opts['command'])
    if opts['command'] == 'describe' and opts['request']:
        raise UsageError('describe takes no --request')
    return opts


USAGE = """usage:
  python -I type3_delivery.py describe
  python -I type3_delivery.py precheck --request <req.json> [--preview <png>]
  python -I type3_delivery.py cad --request <req.json> [--python <py>]
  abaqus cae noGUI=type3_delivery.py -- build --request <req.json>
        [--accept-warnings=<reviewToken>] [--python <py with pywin32>]
exit codes: 0 OK/PARTIAL, 1 geometry or runtime error, 2 usage/request error,
            3 warnings need confirmation, 5 read-back verification failed"""


def main(argv):
    try:
        opts = parse_args(argv)
        if opts['help']:
            print(USAGE)
            return EXIT_OK
        if opts['command'] == 'describe':
            return cmd_describe()
        if opts['command'] == 'precheck':
            return cmd_precheck(opts)
        if opts['command'] == 'cad':
            return cmd_cad(opts)
        return cmd_build(opts)
    except (UsageError, RequestError, ValueError) as exc:
        print('TYPE3_DELIVERY_ERROR %s' % exc)
        print('TYPE3_DELIVERY_RESULT ' + json.dumps(
            {'exitCode': EXIT_USAGE, 'status': 'USAGE_ERROR', 'error': str(exc)}, ensure_ascii=False))
        return EXIT_USAGE
    except Exception:
        print('TYPE3_DELIVERY_FAIL unhandled:\n%s' % traceback.format_exc())
        print('TYPE3_DELIVERY_RESULT ' + json.dumps(
            {'exitCode': EXIT_ERROR, 'status': 'FAIL'}, ensure_ascii=False))
        return EXIT_ERROR


def _is_script_invocation():
    if __name__ == '__main__':
        return True
    for arg in sys.argv:
        text = str(arg).replace('\\', '/').lower()
        if text.endswith('/type3_delivery.py') or text == 'type3_delivery.py':
            return True
        if '=' in text and text.split('=', 1)[1].endswith('type3_delivery.py'):
            return True
    return False


if _is_script_invocation():
    sys.exit(main(sys.argv[1:]))