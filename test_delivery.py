# -*- coding: utf-8 -*-
"""Pure-Python tests for Type-Vessel delivery, CAD and web designer.

Run with the system Python:  python -I test_delivery.py
Abaqus build is exercised separately with abaqus cae noGUI=type3_delivery.py.
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.join(ROOT, 'type3_vessel_builder')
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import type3_builder_kernel as K     # noqa: E402
import type3_cad as CAD              # noqa: E402
import type3_delivery as D           # noqa: E402
import type3_inputs as I             # noqa: E402

RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print(('PASS ' if cond else 'FAIL ') + name + (('  [' + str(detail) + ']') if not cond else ''))


def expect_request_error(name, fn):
    try:
        fn()
    except D.RequestError as exc:
        check(name, True)
        return str(exc)
    except Exception as exc:
        check(name, False, 'wrong exception: %r' % (exc,))
        return ''
    check(name, False, 'no error raised')
    return ''


def default_params():
    return D.finalize_params({})


def make_request(folder, name, doc):
    path = os.path.join(folder, name)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
    return path


def run_cli(args, cwd=None):
    cmd = [sys.executable, '-X', 'utf8', '-I', os.path.join(HERE, 'type3_delivery.py')] + args
    done = subprocess.run(cmd, cwd=cwd or HERE, capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=120)
    parsed = None
    for line in done.stdout.splitlines():
        if line.startswith('TYPE3_DELIVERY_RESULT '):
            try:
                parsed = json.loads(line[len('TYPE3_DELIVERY_RESULT '):])
            except ValueError:
                parsed = None
    return done, parsed


def test_describe_and_params():
    spec = D.I.describe()
    check('describe: 13 fields', len(spec['fields']) == 13, len(spec['fields']))
    check('describe: 3 groups', len(spec['groups']) == 3, [g['title'] for g in spec['groups']])
    check('describe: 2 alternates', len(spec['alternates']) == 2)
    check('describe: title + assets',
          spec['title'] == 'Type-III Vessel Builder' and spec['assets']['schematic'] == 'type3_schematic_')
    check('describe: defaults complete',
          spec['defaults']['barrelOuterDiameter'] == 373.0
          and spec['defaults']['knuckleThickness'] == 10.0
          and spec['defaults']['overallLength'] == 1520.0
          and spec['defaults']['neckFillet'] == 28.0)
    p = default_params()
    check('defaults: 2D name and angle',
          p['modelName'] == 'TypeIII_Vessel' and p['modelDim'] == '2D'
          and p['sectorAngle'] == 360.0 and p['headType'] == 'semiellipsoidal'
          and p['ellipRatio'] == 1.2 and p['alpha0Deg'] == 5.0)
    p3 = D.finalize_params({'modelDim': '3D', 'sectorAngle': 25, 'modelName': 'MyVessel'})
    check('params: 3D name/sector', p3['modelName'] == 'MyVessel' and p3['sectorAngle'] == 25.0)
    p4 = D.finalize_params({'modelDim': '3D'})
    check('params: 3D default name', p4['modelName'] == 'TypeIII_Vessel' and p4['sectorAngle'] == 10.0)
    iso = D.finalize_params({'headType': 'isotensoid', 'alpha0Deg': 12})
    check('params: isotensoid', iso['headType'] == 'isotensoid' and iso['alpha0Deg'] == 12.0)
    hemi = D.finalize_params({'headType': 'semiellipsoidal', 'ellipRatio': 1})
    check('params: k=1 becomes hemisphere', hemi['headType'] == 'hemispherical')
    alias = D.finalize_params({'headType': 'ellipsoidal'})
    check('params: ellipsoidal alias', alias['headType'] == 'semiellipsoidal')
    check('outputs: default', D._normalize_outputs(None) == ['cae', 'dxf', 'step'])
    check('outputs: dwg implies dxf', D._normalize_outputs(['dwg']) == ['dxf', 'dwg'])
    check('outputs: alias stp', D._normalize_outputs(['stp', 'cae']) == ['step', 'cae'])
    expect_request_error('error: unknown param', lambda: D.finalize_params({'barrelRadiu': 1}))
    expect_request_error('error: length conflict',
                         lambda: D.finalize_params({'overallLength': 1520, 'neckStraightLength': 23}))
    expect_request_error('error: shoulder conflict',
                         lambda: D.finalize_params({'neckFillet': 28, 'shoulderThickness': 32}))
    expect_request_error('error: diameter conflict',
                         lambda: D.finalize_params({'barrelOuterDiameter': 373, 'barrelRadius': 180.5}))
    expect_request_error('error: profileMode rejected',
                         lambda: D.finalize_params({'profileMode': 'parameterized'}))
    expect_request_error('error: NaN rejected', lambda: D.finalize_params({'linerThickness': float('nan')}))
    expect_request_error('error: bad modelName', lambda: D.finalize_params({'modelName': '../x'}))
    expect_request_error('error: bad sector', lambda: D.finalize_params({'modelDim': '3D', 'sectorAngle': 0}))
    expect_request_error('error: bad head', lambda: D.finalize_params({'headType': 'spherical'}))
    expect_request_error('error: unknown output', lambda: D._normalize_outputs(['pdf']))


def test_evaluate_and_token():
    ev = D.evaluate(default_params())
    check('evaluate: default OK', ev['status'] == 'OK' and ev['reviewToken'] is None,
          [w['plain'] for w in ev['warnings']])
    m = ev['metrics']
    check('evaluate: metrics',
          abs(m['volumeL'] - 135.3175) < 5e-3 and abs(m['metalVolumeL'] - 12.3364) < 5e-3
          and abs(m['LOverD'] - 4.07507) < 1e-4 and abs(m['domeDepth'] - 149.2952) < 5e-3
          and abs(m['neckStraight'] - 20.0757) < 5e-3
          and abs(m['shoulderThickness'] - 32.7019) < 5e-3, m)
    warn = default_params(); warn['knuckleThickness'] = 12.0
    evw = D.evaluate(warn)
    check('evaluate: warning status', evw['status'] == 'WARNING' and evw['reviewToken'])
    check('evaluate: warning text', evw['warnings'] and '颈直段' in evw['warnings'][0]['plain'],
          evw['warnings'])
    warn2 = dict(warn); warn2['barrelLength'] = 1130.0
    evw2 = D.evaluate(warn2)
    check('token: changes with params', evw['reviewToken'] != evw2['reviewToken'])
    evw_again = D.evaluate(warn)
    check('token: deterministic', evw['reviewToken'] == evw_again['reviewToken'])
    err = default_params(); err['knuckleThickness'] = 5.0
    eve = D.evaluate(err)
    check('evaluate: geometry error', eve['status'] == 'ERROR' and eve['errors'] and eve['profile'] is None,
          eve['status'])
    tiny = default_params(); tiny['poleFillet'] = 10.0
    check('evaluate: pole fillet error', D.evaluate(tiny)['status'] == 'ERROR')
    thin = default_params(); thin['linerThickness'] = 1.5
    evt = D.evaluate(thin)
    check('evaluate: thin wall warning', evt['status'] == 'WARNING'
          and any('壁厚' in w['plain'] for w in evt['warnings']), [w['plain'] for w in evt['warnings']])
    alt_ln = D.evaluate(D.finalize_params({'neckStraightLength': 23}))
    check('alternate: neckStraightLength drives length',
          alt_ln['status'] == 'OK' and abs(alt_ln['resolved']['overallLength'] - 1525.849) < 1e-2,
          alt_ln['resolved'].get('overallLength'))
    alt_s = D.evaluate(D.finalize_params({'shoulderThickness': 32}))
    check('alternate: shoulderThickness drives Rnf',
          alt_s['status'] == 'OK' and abs(alt_s['resolved']['neckFillet'] - 27.087) < 1e-2
          and abs(alt_s['derived'].get('shoulderThickness', 0.0) - 32.0) < 1e-2,
          (alt_s['resolved'].get('neckFillet'), alt_s['derived'].get('shoulderThickness')))


def test_preview_payload():
    payload = D.preview_payload(default_params(), show_values=True)
    check('preview: status OK', payload['status'] == 'OK' and payload['buildAllowed'])
    svg = payload.get('svg') or ''
    check('preview: svg payload', '<svg' in svg and 'data-geometry' in svg and 'data-topology' in svg
          and 'viewBox="0 0 1080 760"' in svg and len(svg) > 8000, len(svg))
    check('preview: svg uses subscripts', 'data-symbol="Rnf"' in svg and 'R_nf' not in svg)
    png = base64.b64decode(payload.get('png') or '')
    check('preview: png signature', png[:8] == b'\x89PNG\r\n\x1a\n' and len(png) > 20000,
          len(png))
    plain = D.preview_payload(default_params(), show_values=False)
    check('preview: symbols only', plain.get('png') and plain.get('svg')
          and base64.b64decode(plain['png'])[:8] == b'\x89PNG\r\n\x1a\n')
    warn = default_params(); warn['knuckleThickness'] = 12.0
    wp = D.preview_payload(warn)
    check('preview: warning token', wp['status'] == 'WARNING' and wp['token'] and wp.get('svg'))
    err = default_params(); err['knuckleThickness'] = 5.0
    ep = D.preview_payload(err)
    check('preview: error has no drawing', ep['status'] == 'ERROR' and not ep.get('png')
          and not ep.get('svg') and ep['errors'])


def test_cad_module(tmp):
    ev = D.evaluate(default_params())
    profile = ev['profile']
    dxf = os.path.join(tmp, 'sketch.dxf')
    info = CAD.write_profile_dxf(dxf, profile)
    check('dxf: written', os.path.isfile(dxf) and info['bytes'] > 20000, info.get('bytes'))
    ver = CAD.verify_dxf(dxf, profile)
    check('dxf: verify ok', ver['ok'], ver['issues'])
    c = ver['counts']
    entities = CAD.read_dxf_entities(dxf)['entities']
    h = max(float(profile['params']['overallLength']) / 128.,
            (profile['params']['barrelRadius'] + profile['params']['knuckleThickness']) / 18.)
    lines = [e for e in entities if e.get('layer') == 'DIM' and e['type'] == 'LINE']
    labels = [e for e in entities if e.get('layer') == 'DIM' and e['type'] == 'TEXT']
    check('dxf: projections inside drawing', all(abs(float(e['21']) - float(e['20'])) < 38*h
                                                 for e in lines))
    check('dxf: detail and main geometry on separate layers',
          c['DETAIL_VESSEL']['ARC'] >= 2 and c['FRAME']['LINE'] >= 4)
    check('dxf: closed profile loops', ver['closedLoops'] == 2 and ver['maxGap_mm'] < 1.e-6)
    check('dxf: local annotations below section',
          all(float(e['20']) < -h*8 for e in labels if e['1'].startswith(('Rbf', 'Rnf'))))
    check('dxf: arrows, line style and legible text', all(tag in open(dxf, encoding='ascii').read()
                                                        for tag in ('SOLID', 'arial.ttf', 'AXIS')))
    check('dxf: aligned value table', c['TABLE']['TEXT'] >= 40 and c['TITLE']['TEXT'] >= 20)
    check('dxf: vessel entities', c['GEOM_VESSEL']['LINE'] == 20 and c['GEOM_VESSEL']['ARC'] == 8
          and c['GEOM_VESSEL']['POLYLINE'] == 8, c['GEOM_VESSEL'])
    check('dxf: centre + dims + table', c['CENTER']['LINE'] == 1 and c['DIM']['TEXT'] >= 12
          and c['TABLE']['TEXT'] >= 45, c)
    check('dxf: arcs consistent', ver['arcsChecked'] == 8 and ver['maxArcError_mm'] < 1e-6
          and ver['closedLoops'] == 2 and ver['maxKernelJoinAdjustment_mm'] < 1e-6,
          (ver['arcsChecked'], ver['maxArcError_mm'], ver['closedLoops'],
           ver['maxKernelJoinAdjustment_mm']))
    iso = D.finalize_params({'headType': 'isotensoid'})
    iso_profile = D.evaluate(iso)['profile']
    dxf2 = os.path.join(tmp, 'sketch_iso.dxf')
    CAD.write_profile_dxf(dxf2, iso_profile)
    ver2 = CAD.verify_dxf(dxf2, iso_profile)
    check('dxf: isotensoid verify ok', ver2['ok'], ver2['issues'])
    svg = CAD.render_preview_svg(profile)
    check('svg: standalone', '<svg' in svg and 'data-geometry' in svg and len(svg) > 8000)
    png = os.path.join(tmp, 'preview.png')
    pinfo = CAD.render_preview_png(profile, png)
    check('preview: png file', os.path.isfile(png) and pinfo['bytes'] > 40000, pinfo)


def test_cli(tmp):
    done, parsed = run_cli(['describe'])
    check('cli: describe', done.returncode == 0 and parsed and parsed['exitCode'] == 0)
    req_ok = make_request(tmp, 'req_ok.json', {
        'outputs': ['dxf'], 'outputRoot': '.', 'params': {'modelName': 'CliTest'}})
    done, parsed = run_cli(['precheck', '--request', req_ok])
    check('cli: precheck OK', done.returncode == 0 and parsed['status'] == 'OK', done.stderr[-300:])
    preview = os.path.join(tmp, 'CliTest_preview.png')
    check('cli: precheck preview file', os.path.isfile(preview) and os.path.getsize(preview) > 20000)
    req_warn = make_request(tmp, 'req_warn.json', {
        'outputs': ['dxf'], 'outputRoot': '.',
        'params': {'modelName': 'CliWarn', 'knuckleThickness': 12}})
    done, parsed = run_cli(['precheck', '--request', req_warn])
    check('cli: precheck WARNING exit 3', done.returncode == 3 and parsed['status'] == 'WARNING'
          and parsed['reviewToken'], (done.returncode, parsed))
    req_err = make_request(tmp, 'req_err.json', {
        'outputs': ['dxf'], 'outputRoot': '.',
        'params': {'modelName': 'CliErr', 'knuckleThickness': 5}})
    done, parsed = run_cli(['precheck', '--request', req_err])
    check('cli: precheck ERROR exit 1', done.returncode == 1 and parsed['status'] == 'ERROR')
    done, parsed = run_cli(['cad', '--request', req_ok])
    check('cli: cad OK', done.returncode == 0 and parsed['status'] == 'OK', done.stdout[-400:])
    out1 = parsed['outputDir']
    res = json.load(open(os.path.join(out1, 'delivery_result.json'), encoding='utf-8'))
    check('cli: cad files', set(res['files']) == {'dxf', 'preview', 'paramsRecord'}
          and res['checks']['dxfEntities']['passed'], sorted(res['files']))
    done, parsed2 = run_cli(['cad', '--request', req_ok])
    out2 = parsed2['outputDir']
    check('cli: cad unique folder', out2 != out1 and out2.endswith('CliTest_2') and os.path.isdir(out1),
          (out1, out2))
    done, parsed = run_cli(['cad', '--request', req_err])
    check('cli: cad error exit 1', done.returncode == 1 and parsed['status'] == 'FAIL')
    record = os.path.join(out1, 'CliTest_params.json')
    req_reuse = make_request(tmp, 'req_reuse.json', {
        'outputs': ['dxf'], 'outputRoot': '.', 'paramsFile': record,
        'params': {'barrelOuterDiameter': 380}})
    done, parsed = run_cli(['cad', '--request', req_reuse])
    res2 = json.load(open(os.path.join(parsed['outputDir'], 'delivery_result.json'), encoding='utf-8'))
    check('cli: paramsFile override', done.returncode == 0
          and abs(res2['params']['barrelRadius'] - 184.0) < 1e-9
          and abs(res2['params']['overallLength'] - 1520.0) < 1e-9, res2.get('params'))
    req_legacy = make_request(tmp, 'req_legacy.json', {
        'outputs': ['dxf'], 'outputRoot': '.', 'modelDim': '3D', 'angle': 25,
        'params': {'modelName': 'Legacy3D', 'knuckleThickness': 10}})
    done, parsed = run_cli(['cad', '--request', req_legacy])
    res3 = json.load(open(os.path.join(parsed['outputDir'], 'delivery_result.json'), encoding='utf-8'))
    check('cli: legacy top-level modelDim/angle', done.returncode == 0
          and res3['modelDim'] == '3D' and abs(res3['sectorAngle'] - 25.0) < 1e-9,
          (res3.get('modelDim'), res3.get('sectorAngle')))
    req_bad = make_request(tmp, 'req_bad.json', {'outputs': ['dxf'], 'params': {'nope': 1}})
    done, parsed = run_cli(['cad', '--request', req_bad])
    check('cli: bad request exit 2', done.returncode == 2 and parsed['status'] == 'USAGE_ERROR')


def test_server(tmp):
    serve = os.environ.get('TYPE3_SERVE_FORM') or os.path.join(ROOT, 'skill', 'serve_form.py')
    if not os.path.isfile(serve):
        check('server: serve_form.py present', False, serve)
        return
    sdir = os.path.join(tmp, 'server')
    os.makedirs(sdir, exist_ok=True)
    out = os.path.join(sdir, 'req.json')
    init = os.path.join(sdir, 'agent defaults.json')
    with open(init, 'w', encoding='utf-8-sig') as fh:
        json.dump({'modelName': 'AgentTry', 'modelDim': '3D', 'outputs': ['dxf'],
                   'headType': 'hemispherical'}, fh)
    proc = subprocess.Popen([sys.executable, '-X', 'utf8', '-I', serve, '--entry', HERE,
                             '--defaults-file', init,
                             '--out', out, '--root', os.path.join(sdir, 'out'),
                             '--python', sys.executable, '--build', '--port', '0'],
                            cwd=os.path.dirname(serve), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    base = None
    try:
        for _ in range(100):
            if os.path.isfile(out + '.url'):
                base = open(out + '.url', encoding='utf-8').read().strip()
                break
            time.sleep(0.1)
        check('server: url written', bool(base), base)
        if not base:
            return

        def get(path):
            with urllib.request.urlopen(base.rstrip('/') + path, timeout=30) as resp:
                return resp.read()

        def post(path, obj):
            req = urllib.request.Request(base.rstrip('/') + path,
                                         data=json.dumps(obj).encode('utf-8'),
                                         headers={'Content-Type': 'application/json'},
                                         method='POST')
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode('utf-8'))

        html = get('/').decode('utf-8')
        check('server: form served', 'window.FORM_CFG' in html and '实时剖面' in html and len(html) > 20000)
        cfg = json.JSONDecoder().raw_decode(html.split('window.FORM_CFG=', 1)[1])[0]
        init = cfg['defaults']
        check('server: agent presets preserved', init['outputs'] == ['dxf']
              and init['modelName'] == 'AgentTry' and init['modelDim'] == '3D'
              and init['ellipRatio'] == 1.0, init)
        params = default_params()
        pv = post('/preview', {'params': params, 'showValues': True})
        check('server: /preview', pv['status'] == 'OK' and len(pv.get('png') or '') > 20000
              and 'data-geometry' in (pv.get('svg') or ''))
        warn_params = dict(params); warn_params['knuckleThickness'] = 12.0
        pvw = post('/preview', {'params': warn_params, 'showValues': False})
        check('server: /preview warning', pvw['status'] == 'WARNING' and pvw['token'])
        for ack, token in ((False, pvw['token']), (True, 'stale')):
            rejected = False
            try:
                post('/submit', {'outputs': ['dxf'], 'outputRoot': '.', 'acceptWarnings': ack,
                                 'reviewToken': token, 'params': warn_params})
            except urllib.error.HTTPError as err:
                rejected = err.code == 400 and not json.loads(err.read().decode('utf-8'))['ok']
            check('server: reject ' + ('stale warning token' if ack else 'missing confirmation'),
                  rejected and not os.path.exists(out))
        sub = post('/submit', {'outputs': ['dxf'], 'outputRoot': '.', 'acceptWarnings': False,
                               'params': params})
        check('server: /submit accepted', sub.get('ok') and sub.get('mode') == 'build')
        status = {}
        for _ in range(80):
            time.sleep(0.25)
            status = json.loads(get('/status').decode('utf-8'))
            if status.get('state') == 'done':
                break
        res = status.get('result') or {}
        check('server: build done OK', status.get('state') == 'done' and res.get('status') == 'OK',
              (status.get('state'), res.get('status'), status.get('logTail')))
        check('server: done marker + result file',
              os.path.isfile(out + '.done') and os.path.isfile(out + '.result.json')
              and os.path.isfile(out + '.delivery.log'))
        check('server: files in delivery', 'dxf' in (res.get('files') or {})
              and 'preview' in (res.get('files') or {}), sorted(res.get('files') or {}))
        with urllib.request.urlopen(base.rstrip('/') + '/latest/preview.png', timeout=30) as resp:
            check('server: latest preview', resp.read()[:8] == b'\x89PNG\r\n\x1a\n')
        rv = post('/revise', {})
        check('server: /revise', rv.get('ok') and json.loads(get('/status').decode('utf-8'))['state'] == 'design')
        check('server: revision clears stale completion', not os.path.exists(out + '.done')
              and not os.path.exists(out + '.result.json') and os.path.isdir(res['outputDir']))
        sub = post('/submit', {'outputs': ['dxf'], 'outputRoot': '.', 'acceptWarnings': True,
                               'reviewToken': pvw['token'], 'params': warn_params})
        for _ in range(80):
            time.sleep(0.25)
            status = json.loads(get('/status').decode('utf-8'))
            if status.get('state') == 'done':
                break
        revised = status.get('result') or {}
        check('server: confirmed revision delivers a separate result',
              sub['ok'] and revised.get('status') == 'OK' and revised.get('warnings')
              and revised['outputDir'] != res['outputDir'] and os.path.isdir(res['outputDir'])
              and os.path.isfile(out + '.done') and os.path.isfile(out + '.result.json'), revised.get('error'))
        post('/shutdown', {})
        try:
            proc.wait(timeout=15)
        except Exception:
            proc.kill()
        check('server: shutdown', proc.poll() is not None)
    finally:
        if proc.poll() is None:
            proc.kill()


def main():
    tmp = tempfile.mkdtemp(prefix='t3_delivery_test_')
    try:
        test_describe_and_params()
        test_evaluate_and_token()
        test_preview_payload()
        test_cad_module(tmp)
        test_cli(tmp)
        test_server(tmp)
    finally:
        if os.environ.get('VESSEL_KEEP_TEST_OUTPUT'):
            print('Test output: ' + tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    failed = [name for name, ok, _ in RESULTS if not ok]
    print('-' * 60)
    print('TOTAL %d checks: %d passed, %d failed' % (len(RESULTS), len(RESULTS) - len(failed), len(failed)))
    if failed:
        for name in failed:
            print('FAILED: ' + name)
        print('TYPE3_DELIVERY_TESTS_FAIL')
        return 1
    print('TYPE3_DELIVERY_TESTS_PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
