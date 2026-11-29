# -*- coding: utf-8 -*-
"""Serve the type3-vessel-cad parameter form and capture the submitted request JSON.

System python only (stdlib). Usage:

    python -I serve_form.py --out <abs path of request json> \
        [--root <default outputRoot>] [--no-abaqus] [--no-dwg] \
        [--defaults <json obj>] [--port 8749] [--exit-on-submit]

GET /      -> form.html with window.FORM_CFG injected
POST /submit -> writes the request to --out (atomic), answers {"ok": true}
On bind, prints the URL and writes it next to --out as <out>.url.
With --exit-on-submit the server shuts down after the first valid submission,
so a background task waiting on this process ends exactly when the user submits.
"""
import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))


def build_handler(cfg, out_path, holder, exit_on_submit):
    form_path = os.path.join(HERE, 'form.html')

    class Handler(BaseHTTPRequestHandler):
        def _touch(self):
            holder['last'] = time.monotonic()

        def _send(self, code, body, ctype):
            data = body.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._touch()
            if self.path != '/':
                self._send(404, 'not found', 'text/plain; charset=utf-8')
                return
            with open(form_path, encoding='utf-8') as fh:
                html = fh.read()
            inject = '<script>window.FORM_CFG=%s;</script>' % (
                json.dumps(cfg, ensure_ascii=False))
            html = html.replace('</head>', inject + '\n</head>')
            self._send(200, html, 'text/html; charset=utf-8')

        def do_POST(self):
            self._touch()
            if self.path != '/submit':
                self._send(404, 'not found', 'text/plain; charset=utf-8')
                return
            try:
                length = int(self.headers.get('Content-Length') or 0)
                req = json.loads(self.rfile.read(length).decode('utf-8'))
                if not isinstance(req, dict):
                    raise ValueError('请求必须是 JSON 对象')
                if not isinstance(req.get('outputs'), list) or not req['outputs']:
                    raise ValueError('outputs 至少勾选一项产物')
                if not isinstance(req.get('params'), dict):
                    raise ValueError('params 缺失')
            except (ValueError, UnicodeDecodeError) as exc:
                self._send(400, json.dumps({'ok': False, 'error': str(exc)},
                                           ensure_ascii=False),
                           'application/json; charset=utf-8')
                return
            tmp = out_path + '.tmp'
            root = str(req.get('outputRoot') or '').strip().strip('"').strip("'").strip()
            if root:
                req['outputRoot'] = root
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(req, fh, ensure_ascii=False, indent=2)
                fh.write('\n')
            os.replace(tmp, out_path)
            self._send(200, json.dumps({'ok': True, 'path': out_path},
                                       ensure_ascii=False),
                       'application/json; charset=utf-8')
            if exit_on_submit and holder.get('server') is not None:
                threading.Thread(target=holder['server'].shutdown,
                                 daemon=True).start()

        def log_message(self, *args):
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, help='request JSON 输出的绝对路径')
    ap.add_argument('--root', default='', help='表单里预填的默认输出目录')
    ap.add_argument('--no-abaqus', action='store_true', help='本机无 Abaqus，禁用 CAE/STEP')
    ap.add_argument('--no-dwg', action='store_true', help='本机无 AutoCAD/pywin32，禁用 DWG')
    ap.add_argument('--defaults', default='', help='覆盖表单初始值的 JSON 对象')
    ap.add_argument('--exit-on-submit', action='store_true',
                    help='第一次有效提交后自动退出（后台任务结束即提交信号）')
    ap.add_argument('--idle-minutes', type=float, default=60.0,
                    help='无任何请求超过该分钟数后自动退出（防残留进程）')
    ap.add_argument('--port', type=int, default=8749)
    args = ap.parse_args()

    out_path = os.path.abspath(args.out)
    cfg = {'hasAbaqus': not args.no_abaqus, 'hasDwg': not args.no_dwg,
           'outputRoot': args.root or os.path.dirname(out_path)}
    if args.defaults:
        try:
            cfg['defaults'] = json.loads(args.defaults)
        except ValueError:
            print('defaults 不是合法 JSON，忽略', file=sys.stderr)

    server = None
    holder = {}
    for port in (args.port, 0):
        try:
            server = ThreadingHTTPServer(('127.0.0.1', port),
                                         build_handler(cfg, out_path, holder,
                                                       args.exit_on_submit))
            break
        except OSError:
            continue
    if server is None:
        print('无法绑定端口', file=sys.stderr)
        return 2
    url = 'http://127.0.0.1:%d/' % server.server_address[1]
    holder['server'] = server
    holder['last'] = time.monotonic()

    def watchdog():
        limit = args.idle_minutes * 60
        while True:
            time.sleep(30)
            if time.monotonic() - holder['last'] > limit:
                threading.Thread(target=server.shutdown, daemon=True).start()
                return

    threading.Thread(target=watchdog, daemon=True).start()
    with open(out_path + '.url', 'w', encoding='utf-8') as fh:
        fh.write(url + '\n')
    print(url, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
