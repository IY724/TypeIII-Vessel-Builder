# -*- coding: utf-8 -*-
"""Local web designer + build orchestrator for vessel builder skills (shared by type3/type4).

System Python only (stdlib). Starts a loopback HTTP server, serves form.html,
runs the live-section preview through the plugin kernel and, with --build,
runs the delivery entry after the user submits and reports the result.

Usage:
    python -I serve_form.py --entry <plugin dir> --out <request.json> \
        [--root <default outputRoot>] [--defaults <json>] [--abaqus <abaqus.bat>] \
        [--python <exe>] [--build] [--exit-on-submit] [--port 0] [--idle-minutes 30]

GET  /                     form
POST /preview              {params, showValues} -> live section + metrics + findings
POST /submit               request JSON -> write <out>; with --build starts the build
GET  /status               build state, elapsed, stage, log tail, result (when done)
POST /cancel               terminate the running build process tree
POST /revise               back to design (after a finished build)
POST /shutdown             stop the server
POST /open-folder          open the latest delivery folder in Explorer
GET  /latest/preview.png   preview image of the latest delivery
GET  /asset/<name>         verified head schematic PNG from the plugin directory
GET  /health               {"ok": true}
"""
import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from skill_config import SKILL  # noqa: E402
ASSET_RE = re.compile(SKILL['asset_re'])


def _autocad_available():
    try:
        import winreg
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, 'AutoCAD.Application').Close()
    except Exception:
        return False
    try:
        import win32com.client  # noqa: F401
        import pythoncom  # noqa: F401
    except Exception:
        return False
    return True




def _candidate_abaqus():
    """Best-effort Abaqus command lookup for machines with a non-default install."""
    for env_key in ('VESSEL_ABAQUS', 'ABAQUS_BAT'):
        value = os.environ.get(env_key)
        if value and os.path.isfile(value):
            return value
    for name in ('abaqus.bat', 'abaqus'):
        found = shutil.which(name)
        if found and os.path.isfile(found):
            return found
    roots = [r'C:\SIMULIA', r'C:\Program Files\SIMULIA',
             r'C:\Program Files\Dassault Systemes\SIMULIA',
             r'C:\Program Files (x86)\SIMULIA']
    for drive in ('C:', 'D:', 'E:', 'F:', 'G:'):
        base = drive + os.sep
        try:
            names = os.listdir(base)
        except OSError:
            continue
        for name in names:
            upper = name.upper()
            if upper.startswith('ABAQUS') or upper.startswith('SIMULIA'):
                roots.append(os.path.join(base, name))
    for root in roots:
        for rel in (('Commands', 'abaqus.bat'), ('commands', 'abaqus.bat')):
            candidate = os.path.join(root, *rel)
            if os.path.isfile(candidate):
                return candidate
    return ''


def _atomic_write(path, text):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        fh.write(text)
    os.replace(tmp, path)


class App(object):
    def __init__(self, args):
        self.args = args
        entry = args.entry or os.path.join(HERE, 'plugin')
        self.entry = os.path.abspath(entry)
        if not os.path.isfile(os.path.join(self.entry, SKILL['delivery_file'])):
            raise SystemExit('entry directory does not contain %s: %s' % (
                SKILL['delivery_file'], self.entry))
        if self.entry not in sys.path:
            sys.path.insert(0, self.entry)
        self.I = importlib.import_module(SKILL['inputs'])
        self.CAD = importlib.import_module(SKILL['cad'])
        self.D = importlib.import_module(SKILL['delivery'])
        self.K = importlib.import_module(SKILL['kernel'])
        self.spec = self.I.describe()
        self.out_path = os.path.abspath(args.out)
        self.out_dir = os.path.dirname(self.out_path)
        self.python = args.python or sys.executable
        self.abaqus = '' if getattr(args, 'no_abaqus', False) else (args.abaqus or _candidate_abaqus())
        self.has_abaqus = bool(self.abaqus and os.path.isfile(self.abaqus))
        self.has_dwg = False if getattr(args, 'no_dwg', False) else _autocad_available()
        self.build = bool(args.build)
        self.exit_on_submit = bool(args.exit_on_submit)
        self.idle = float(args.idle_minutes or 30.0)
        self.state = 'design'
        self.stage = ''
        self.notice = ''
        self.log = deque(maxlen=800)
        self.proc = None
        self.started = None
        self.finished = None
        self.result = None
        self.output_dir = None
        self.cancel_requested = False
        self.timer = None
        self.lock = threading.RLock()
        self.last_seen = time.monotonic()
        self.preview_cache = {}
        self.server = None
        self.timeout_seconds = 900.0
        spec = self.spec
        defaults = dict(spec['defaults'])
        # An explicit name belongs to the caller. Otherwise the form follows the 2D/3D tab.
        defaults['modelName'] = None
        alt_keys = [a['alternate'] for a in spec.get('alternates', [])]
        if args.defaults:
            try:
                overrides = json.loads(args.defaults)
                if not isinstance(overrides, dict):
                    raise ValueError('expected a JSON object')
                if overrides:
                    if overrides.get('headType') == 'hemispherical':
                        overrides['ellipRatio'] = 1.0
                    active_alts = []
                    for key, value in overrides.items():
                        if key in defaults or key in ('modelName', 'outputs', 'outputRoot'):
                            defaults[key] = value
                            if key in alt_keys:
                                active_alts.append(key)
                    if active_alts:
                        defaults['__alt'] = active_alts
                    if 'outputRoot' in overrides:
                        self.root_override = str(overrides.pop('outputRoot'))
                    if 'outputs' in overrides:
                        self.outputs_override = overrides.pop('outputs')
            except ValueError as exc:
                raise SystemExit('Invalid --defaults JSON: %s' % exc)
        self.root_override = getattr(self, 'root_override', None)
        self.outputs_override = getattr(self, 'outputs_override', None)
        if self.outputs_override:
            defaults['outputs'] = self.D._normalize_outputs(self.outputs_override)
        else:
            outs = list(spec['outputs']['defaults'])
            if not self.has_abaqus:
                outs = [o for o in outs if o not in ('cae', 'step')]
            if not self.has_dwg:
                outs = [o for o in outs if o != 'dwg']
            defaults['outputs'] = outs
        if not self.has_abaqus:
            defaults['outputs'] = [o for o in defaults['outputs'] if o not in ('cae', 'step')]
        if not self.has_dwg:
            defaults['outputs'] = [o for o in defaults['outputs'] if o != 'dwg']
        if not defaults['outputs'] and not self.has_abaqus:
            defaults['outputs'] = ['dxf']
        self.cfg = {
            'spec': spec,
            'defaults': defaults,
            'hasAbaqus': self.has_abaqus,
            'hasDwg': self.has_dwg,
            'outputRoot': self.root_override if self.root_override is not None else (args.root or ''),
            'build': self.build,
            'requestPath': self.out_path,
        }

    # ---- helpers -----------------------------------------------------------
    def touch(self):
        self.last_seen = time.monotonic()

    def log_line(self, text):
        with self.lock:
            self.log.append(text)
        stripped = text.strip()
        if stripped.startswith(SKILL['stage_prefix']):
            with self.lock:
                self.stage = stripped[len(SKILL['stage_prefix']):].strip()

    def log_tail(self, count=14):
        with self.lock:
            lines = list(self.log)
        out = []
        for line in lines[-count:]:
            line = line.rstrip()
            if not line or line.startswith(SKILL['stage_prefix']):
                continue
            out.append(line[:400])
        return out

    def elapsed(self):
        if self.started is None:
            return 0.0
        end = self.finished if self.finished is not None else time.monotonic()
        return max(0.0, end - self.started)

    # ---- preview -----------------------------------------------------------
    def preview(self, params, show_values):
        key = json.dumps({'p': params, 'v': bool(show_values)}, sort_keys=True, ensure_ascii=False)
        now = time.monotonic()
        with self.lock:
            hit = self.preview_cache.get(key)
            if hit and now - hit[0] < 5.0:
                return hit[1]
        try:
            payload = self.D.preview_payload(params, show_values=bool(show_values))
        except Exception as exc:
            payload = {'status': 'ERROR', 'buildAllowed': False, 'requiresConfirmation': False,
                       'errors': [{'severity': 'ERROR', 'code': 'request', 'message': str(exc),
                                   'plain': str(exc), 'fix': None, 'field': None}],
                       'warnings': [], 'metrics': {}, 'token': None, 'png': None}
        with self.lock:
            self.preview_cache[key] = (now, payload)
            if len(self.preview_cache) > 24:
                for old in sorted(self.preview_cache, key=lambda k: self.preview_cache[k][0])[:8]:
                    self.preview_cache.pop(old, None)
        return payload

    # ---- submit / worker ---------------------------------------------------
    def submit(self, doc):
        if not isinstance(doc, dict):
            raise ValueError('请求必须是 JSON 对象')
        if not isinstance(doc.get('params'), dict):
            raise ValueError('params 缺失')
        outputs = doc.get('outputs')
        if not isinstance(outputs, list) or not outputs:
            raise ValueError('outputs 至少勾选一项产物')
        doc = dict(doc)
        doc['outputs'] = self.D._normalize_outputs(outputs)
        wants_abaqus = any(o in ('cae', 'step') for o in doc['outputs'])
        if wants_abaqus and not self.has_abaqus:
            raise ValueError('未检测到 Abaqus/CAE（abaqus.bat）；请只选 DXF/DWG，或安装 Abaqus 后重启页面服务')
        # Verify the exact preview that the user acknowledged before starting either worker.
        ack_token = doc.pop('reviewToken', None)
        ev = self.D.evaluate(self.D.finalize_params(doc['params']))
        if not ev['buildAllowed']:
            raise ValueError(ev['errors'][0]['plain'] if ev['errors'] else '参数预检未通过')
        if ev['requiresConfirmation'] and (doc.get('acceptWarnings') is not True
                                           or not ack_token or ack_token != ev['reviewToken']):
            raise ValueError('请先预览当前参数并确认警告，再提交生成')
        with self.lock:
            if self.state == 'building':
                raise ValueError('正在构建中，不能重复提交')
            self._retire_result()
            _atomic_write(self.out_path, json.dumps(doc, ensure_ascii=False, indent=2) + '\n')
            self.notice = ''
            self.log.clear()
            self.stage = 'submitted'
            self.cancel_requested = False
            self.result = None
            self.output_dir = None
            self.started = time.monotonic()
            self.finished = None
            if self.build:
                self.state = 'building'
                thread = threading.Thread(target=self.worker, args=(doc, ack_token if ev['requiresConfirmation'] else None), daemon=True)
                thread.start()
            else:
                self.state = 'submitted'
                if self.exit_on_submit:
                    self._write_done_marker({'mode': 'form-only', 'request': self.out_path})
                    threading.Thread(target=self.shutdown_later, daemon=True).start()
        return {'ok': True, 'mode': 'build' if self.build else 'form-only'}

    def shutdown_later(self, delay=0.6):
        time.sleep(delay)
        self.shutdown()

    def _write_done_marker(self, payload):
        _atomic_write(self.out_path + '.done', json.dumps(payload, ensure_ascii=False, indent=2) + '\n')

    def _kill_tree(self):
        proc = self.proc
        if proc is None:
            return
        try:
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                           capture_output=True, timeout=30)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def _timeout(self):
        with self.lock:
            if self.state != 'building':
                return
            self.log_line(SKILL['stage_prefix'] + 'timeout')
            self.cancel_requested = True
        self._kill_tree()

    def _retire_result(self):
        # A watcher must not mistake the previous revision's marker for this submission.
        if os.path.isfile(self.out_path + '.done'):
            archived = self.out_path + '.previous-' + str(time.time_ns())
            for suffix in ('.done', '.result.json', '.delivery.json', '.stage', '.delivery.log'):
                path = self.out_path + suffix
                if os.path.isfile(path):
                    os.replace(path, archived + suffix)
        self.result = None
        self.output_dir = None

    def worker(self, doc, ack_token=None):
        t0 = time.monotonic()
        log_path = self.out_path + '.delivery.log'
        stage_path = self.out_path + '.stage'
        ptr_path = self.out_path + '.delivery.json'
        for p in (log_path, stage_path, ptr_path):
            try:
                os.remove(p)
            except OSError:
                pass
        offset = 0
        try:
            outputs = list(doc['outputs'])
            needs_abaqus = any(o in ('cae', 'step') for o in outputs)
            delivery = os.path.join(self.entry, SKILL['delivery_file'])
            if not needs_abaqus:
                cmd = [self.python, '-I', delivery, 'cad', '--request', self.out_path,
                       '--python', self.python]
            else:
                if not self.has_abaqus:
                    raise RuntimeError('未检测到 Abaqus/CAE（abaqus.bat）；请安装 Abaqus 或传 --abaqus <abaqus.bat>')
                token_args = []
                if ack_token:
                    token_args = ['--accept-warnings=' + ack_token]
                cmd = ['cmd', '/c', self.abaqus, 'cae', 'noGUI=' + delivery, '--',
                       'build', '--request', self.out_path] + token_args + \
                      ['--python', self.python]
            self.log_line('$ ' + ' '.join(cmd))
            creation = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            proc = subprocess.Popen(cmd, cwd=self.out_dir, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                    creationflags=creation)
            with self.lock:
                self.proc = proc
            self.timer = threading.Timer(self.timeout_seconds, self._timeout)
            self.timer.daemon = True
            self.timer.start()
            code = None
            while True:
                code = proc.poll()
                if os.path.isfile(log_path):
                    try:
                        with open(log_path, encoding='utf-8', errors='replace') as fh:
                            fh.seek(offset)
                            chunk = fh.read()
                            offset = fh.tell()
                        for line in chunk.splitlines():
                            if line.strip():
                                self.log_line(line)
                    except OSError:
                        pass
                if os.path.isfile(stage_path):
                    try:
                        with open(stage_path, encoding='utf-8') as fh:
                            st = fh.read().strip()
                        if st and st != self.stage:
                            with self.lock:
                                self.stage = st
                    except OSError:
                        pass
                if code is not None:
                    break
                time.sleep(0.25)
            if self.timer is not None:
                self.timer.cancel()
            if os.path.isfile(log_path):
                try:
                    with open(log_path, encoding='utf-8', errors='replace') as fh:
                        fh.seek(offset)
                        for line in fh.read().splitlines():
                            if line.strip():
                                self.log_line(line)
                except OSError:
                    pass
            with self.lock:
                self.proc = None
                cancelled = self.cancel_requested
            if cancelled:
                with self.lock:
                    self.state = 'design'
                    self.notice = '已取消构建，参数已保留。'
                    self.stage = ''
                    self.finished = time.monotonic()
                return
            ptr = None
            if os.path.isfile(ptr_path):
                try:
                    with open(ptr_path, encoding='utf-8') as fh:
                        ptr = json.load(fh)
                except Exception:
                    ptr = None
            result_path = ptr.get('resultPath') if isinstance(ptr, dict) else None
            if result_path and os.path.isfile(result_path):
                with open(result_path, encoding='utf-8') as fh:
                    result_doc = json.load(fh)
                self.output_dir = result_doc.get('outputDir') or os.path.dirname(result_path)
            else:
                error_text = '交付脚本未写出结果（退出码 %s）；请查看日志尾。' % code
                if isinstance(ptr, dict) and ptr.get('status') == 'CONFIRMATION_REQUIRED':
                    error_text = '存在需要确认的警告，未执行构建。'
                result_doc = {'status': 'FAIL', 'error': error_text, 'files': {}, 'checks': {},
                              'warnings': (ptr or {}).get('warnings') if isinstance(ptr, dict) else [],
                              'skipped': [], 'outputDir': None, 'logTail': self.log_tail(12)}
            result_doc['exitCode'] = code
            result_doc['elapsedSeconds'] = round(time.monotonic() - t0, 1)
            result_doc['targetRequest'] = self.out_path
            _atomic_write(self.out_path + '.result.json',
                          json.dumps(result_doc, ensure_ascii=False, indent=2, default=str) + '\n')
            self._write_done_marker({'status': result_doc.get('status'),
                                     'outputDir': result_doc.get('outputDir'),
                                     'resultPath': self.out_path + '.result.json'})
            with self.lock:
                self.result = result_doc
                self.state = 'done'
                self.finished = time.monotonic()
                self.stage = 'done'
        except Exception as exc:
            if self.timer is not None:
                self.timer.cancel()
            error_text = str(exc)
            result_doc = {'status': 'FAIL', 'error': error_text, 'files': {}, 'checks': {},
                          'warnings': [], 'skipped': [], 'outputDir': None,
                          'logTail': self.log_tail(12)}
            _atomic_write(self.out_path + '.result.json',
                          json.dumps(result_doc, ensure_ascii=False, indent=2, default=str) + '\n')
            self._write_done_marker({'status': 'FAIL', 'outputDir': None,
                                     'resultPath': self.out_path + '.result.json'})
            with self.lock:
                self.result = result_doc
                self.state = 'done'
                self.finished = time.monotonic()
                self.stage = 'failed'
                self.log_line('[fail] ' + error_text)
                self.proc = None

    # ---- status ------------------------------------------------------------
    def status(self):
        with self.lock:
            out = {'state': self.state, 'stage': self.stage,
                   'elapsed': round(self.elapsed(), 1), 'notice': self.notice,
                   'logTail': self.log_tail(), 'build': self.build}
            if self.state == 'done' and self.result is not None:
                out['result'] = self.result
            return out

    def cancel(self):
        with self.lock:
            if self.state != 'building':
                return {'ok': False, 'error': '当前没有正在构建的任务'}
            self.cancel_requested = True
        self._kill_tree()
        return {'ok': True}

    def revise(self):
        with self.lock:
            if self.state == 'building':
                return {'ok': False, 'error': '正在构建中，请先取消'}
            self._retire_result()
            self.state = 'design'
            self.notice = ''
            self.stage = ''
            return {'ok': True}

    def shutdown(self):
        server = self.server
        if server is not None:
            threading.Thread(target=server.shutdown, daemon=True).start()


def build_handler(app):
    form_path = os.path.join(HERE, 'form.html')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype):
            data = body.encode('utf-8') if isinstance(body, str) else body
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False, default=str),
                       'application/json; charset=utf-8')

        def _read_json(self):
            length = int(self.headers.get('Content-Length') or 0)
            if length > 4 * 1024 * 1024:
                raise ValueError('请求过大')
            raw = self.rfile.read(length) if length else b'{}'
            return json.loads(raw.decode('utf-8'))

        def do_GET(self):
            app.touch()
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path == '/':
                with open(form_path, encoding='utf-8') as fh:
                    html = fh.read()
                inject = '<script>window.FORM_CFG=%s;</script>' % json.dumps(
                    app.cfg, ensure_ascii=False)
                html = html.replace('</head>', inject + '\n</head>')
                return self._send(200, html, 'text/html; charset=utf-8')
            if path == '/health':
                return self._json(200, {'ok': True})
            if path == '/status':
                return self._json(200, app.status())
            if path == '/latest/preview.png':
                with app.lock:
                    folder = app.output_dir
                target = os.path.join(folder, 'preview.png') if folder else None
                if target and os.path.isfile(target):
                    with open(target, 'rb') as fh:
                        return self._send(200, fh.read(), 'image/png')
                return self._send(404, 'no preview', 'text/plain; charset=utf-8')
            if path.startswith('/asset/'):
                name = urllib.parse.unquote(path[len('/asset/'):])
                if not ASSET_RE.match(name):
                    return self._send(404, 'not found', 'text/plain; charset=utf-8')
                target = os.path.join(app.entry, name)
                if os.path.isfile(target):
                    with open(target, 'rb') as fh:
                        return self._send(200, fh.read(), 'image/png')
                return self._send(404, 'not found', 'text/plain; charset=utf-8')
            return self._send(404, 'not found', 'text/plain; charset=utf-8')

        def do_POST(self):
            app.touch()
            path = urllib.parse.urlparse(self.path).path
            try:
                if path == '/preview':
                    doc = self._read_json()
                    if not isinstance(doc, dict) or not isinstance(doc.get('params'), dict):
                        return self._json(400, {'error': 'params missing'})
                    payload = app.preview(doc['params'], doc.get('showValues', True))
                    return self._json(200, payload)
                if path == '/submit':
                    doc = self._read_json()
                    try:
                        result = app.submit(doc)
                    except ValueError as exc:
                        return self._json(400, {'ok': False, 'error': str(exc)})
                    return self._json(200, result)
                if path == '/cancel':
                    return self._json(200, app.cancel())
                if path == '/revise':
                    return self._json(200, app.revise())
                if path == '/shutdown':
                    self._json(200, {'ok': True})
                    app.shutdown()
                    return None
                if path == '/open-folder':
                    with app.lock:
                        folder = app.output_dir
                    if folder and os.path.isdir(folder):
                        subprocess.Popen(['explorer', os.path.normpath(folder)])
                        return self._json(200, {'ok': True})
                    return self._json(400, {'ok': False, 'error': '交付目录不存在'})
                return self._send(404, 'not found', 'text/plain; charset=utf-8')
            except (ValueError, UnicodeDecodeError) as exc:
                return self._json(400, {'ok': False, 'error': str(exc)})
            except Exception as exc:
                return self._json(500, {'ok': False, 'error': str(exc),
                                        'traceback': traceback.format_exc()})

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--entry', default='',
                    help='directory holding the skill delivery entry; defaults to <skill>/plugin')
    ap.add_argument('--out', required=True, help='absolute path of the request JSON to write')
    ap.add_argument('--root', default='', help='default outputRoot shown in the form')
    presets = ap.add_mutually_exclusive_group()
    presets.add_argument('--defaults', default='', help='JSON object overriding initial values')
    presets.add_argument('--defaults-file', help='UTF-8 JSON file of initial values, safe for Windows quoting')
    ap.add_argument('--abaqus', default='', help='abaqus.bat for CAE/STEP builds (auto-detected when omitted)')
    ap.add_argument('--no-abaqus', action='store_true', help='pretend Abaqus is absent (DXF/DWG only)')
    ap.add_argument('--no-dwg', action='store_true', help='pretend AutoCAD is absent (no DWG)')
    ap.add_argument('--python', default='', help='system Python with Pillow / pywin32 (default: this interpreter)')
    ap.add_argument('--build', action='store_true', help='run the delivery after submit')
    ap.add_argument('--exit-on-submit', action='store_true',
                    help='form-only mode: exit right after writing the request')
    ap.add_argument('--port', type=int, default=0)
    ap.add_argument('--idle-minutes', type=float, default=30.0)
    args = ap.parse_args()
    if args.defaults_file:
        with open(args.defaults_file, encoding='utf-8-sig') as source:
            args.defaults = source.read()
    app = App(args)
    handler = build_handler(app)
    server = None
    for port in ((args.port,) if args.port else ()) + (0,):
        try:
            server = ThreadingHTTPServer(('127.0.0.1', port), handler)
            break
        except OSError:
            continue
    if server is None:
        print('cannot bind a local port', file=sys.stderr)
        return 2
    app.server = server
    url = 'http://127.0.0.1:%d/' % server.server_address[1]
    with open(app.out_path + '.url', 'w', encoding='utf-8') as fh:
        fh.write(url + '\n')
    print(url, flush=True)

    def idle_watch():
        while True:
            time.sleep(5)
            with app.lock:
                building = app.state == 'building'
            if not building and time.monotonic() - app.last_seen > app.idle * 60.0:
                app.shutdown()
                return

    threading.Thread(target=idle_watch, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            server.server_close()
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
