# -*- coding: utf-8 -*-
"""纯 Python 测试：DXF 结构/范围 + export_cad 纯路径 + 参数记录一致性。

运行：python -I tests/test_cad_export.py   （不需要 Abaqus）
覆盖：
  1) write_profile_dxf：实体计数、闭合双回路、bbox 与 profile 特征精确吻合
  2) export_cad 纯 DXF 路径（exportStep=False 不导入 abaqus）与参数记录落盘
  3) paramsFile 一致性：同一参数两次导出 DXF 逐字节相同（同源 ⇒ 同产物）
  4) 非法输入：revolveAngle 越界/非数值、未知参数、坏参数记录
"""
import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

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
from type3_delivery import deliver, resolve_request, write_record


# --------------------------------------------------------------------------
# 极简 DXF R12 解析
# --------------------------------------------------------------------------

def parse_dxf(path):
    with open(path, 'r', newline='') as fh:
        toks = fh.read().replace('\r\n', '\n').split('\n')
    pairs = []
    i = 0
    while i + 1 < len(toks):
        pairs.append((toks[i].strip(), toks[i + 1]))
        i += 2
    ents = []
    for code, val in pairs:
        if code == '0':
            ents.append((val.strip(), {}))
        elif ents:
            ents[-1][1].setdefault(code, []).append(val)
    counts = {}
    xs, ys = [], []
    texts = []
    heights = []
    loops = []          # 每个 POLYLINE 的顶点数（按文件顺序）
    for name, d in ents:
        counts[name] = counts.get(name, 0) + 1
        exs = [float(v) for v in d.get('10', []) + d.get('11', [])]
        eys = [float(v) for v in d.get('20', []) + d.get('21', [])]
        xs.extend(exs)
        ys.extend(eys)
        if name == 'TEXT' and d.get('1'):
            texts.append(d['1'][0])
        if name == 'TEXT' and d.get('40'):
            heights.append(float(d['40'][0]))
        if name == 'POLYLINE':
            loops.append([0])           # 用可变计数器，直到 SEQEND
        if name == 'VERTEX' and loops:
            loops[-1][0] += 1
    return counts, (min(xs), min(ys), max(xs), max(ys)), texts, [n[0] for n in loops], heights


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def main():
    profile = k.generate_profile(None)
    p, d = profile['params'], profile['derived']
    R_in = p['barrelRadius']
    t_k = p['knuckleThickness']
    pole = d['poleFace']
    R_out = R_in + p['linerThickness']

    tmp = tempfile.mkdtemp(prefix='t3_cad_')
    try:
        # ---- 1) DXF 结构与范围 ----
        dxf = os.path.join(tmp, 'a_profile.dxf')
        k.write_profile_dxf(dxf, profile)
        counts, (min_x, min_y, max_x, max_y), texts, loops, heights = parse_dxf(dxf)
        check(counts.get('POLYLINE') == 2,
              '应恰好 2 条闭合 POLYLINE（上下壁），得到 %s' % counts.get('POLYLINE'))
        check(counts.get('SEQEND') == 2, 'SEQEND 应为 2')
        check(len(loops) == 2 and loops[0] == loops[1] and loops[0] > 800,
              '上下壁顶点数应相等且足够密：%s' % loops)
        check(counts.get('LINE', 0) >= 30,
              '尺寸线/引线 LINE 数量不足：%s' % counts.get('LINE'))
        check(counts.get('TEXT', 0) >= 20,
              '尺寸/下标/标题 TEXT 数量不足：%s' % counts.get('TEXT'))
        # 下标模拟实体：0.6×6.0=3.6 字高的 TEXT 至少 5 个（t_k/L_k/l1/l2/r0/t4/R_nf…）
        sub_texts = sum(1 for hh in heights if abs(hh - 3.6) < 1e-9)
        check(sub_texts >= 5, '下标模拟实体不足：%d' % sub_texts)
        # bbox 锚定：轴线伸出 25（minX 精确）、t4 竖尺寸标签值串向右越出
        # （pole+22+3+主下标宽 ≈ pole+31，maxX 用范围）、L 尺寸延伸线到
        # -R_out-32（minY 精确）、标题在 R_out+52（maxY 精确）
        check(abs(min_x - (-pole - 25.0)) < 1e-6,
              'minX=%.6f 与特征值 %.6f 不符（锚点漂移）' % (min_x, -pole - 25.0))
        check(pole + 25.0 <= max_x <= pole + 33.0,
              'maxX=%.3f 越出合理范围 [%.1f, %.1f]' % (max_x, pole + 25.0, pole + 33.0))
        for got, want, tag in ((min_y, -R_out - 32.0, 'minY'),
                               (max_y, R_out + 52.0, 'maxY')):
            check(abs(got - want) < 1e-6,
                  '%s=%.6f 与特征值 %.6f 不符（锚点漂移）' % (tag, got, want))
        check(any('units: mm' in t for t in texts), '图题缺 units: mm')
        check(all(ord(c) < 128 for t in texts for c in t),
              'DXF 文本含非 ASCII 字符')
        print('OK 1 dxf structure/bbox (%d vertices/loop)' % loops[0])

        # ---- 2) export_cad 纯 DXF 路径（无 abaqus） ----
        out1 = os.path.join(tmp, 'out1')
        rep = k.export_cad(cadOutDir=out1, exportStep=False, revolveAngle=360.0)
        check(rep['step'] is None, 'exportStep=False 不应产出 STEP')
        check(os.path.isfile(rep['dxf']), 'DXF 未落盘')
        record = json.load(open(rep['paramsRecord']))
        check(record['revolveAngle'] == 360.0, '参数记录 revolveAngle 错误')
        check(record['params'] == rep['params'], '参数记录 params 不一致')
        check(record['savedBy'] == 'type3_builder_kernel.export_cad',
              '参数记录来源标记错误')
        print('OK 2 export_cad pure-dxf path')

        # ---- 3) paramsFile 一致性：同参数 → DXF 逐字节相同 ----
        out2 = os.path.join(tmp, 'out2')
        rep2 = k.export_cad(paramsFile=rep['paramsRecord'], cadOutDir=out2,
                            exportStep=False)
        with open(rep['dxf'], 'rb') as fh:
            raw_a = fh.read()
        with open(rep2['dxf'], 'rb') as fh:
            raw_b = fh.read()
        check(raw_a == raw_b, '同参数两次导出 DXF 内容不同（同源性被破坏）')
        check(rep2['params']['modelName'] == rep['params']['modelName'],
              'paramsFile 未复用记录中的 modelName')
        print('OK 3 paramsFile determinism (%d bytes identical)' % len(raw_a))

        # ---- 4) 非法输入 ----
        bad_cases = [
            ({'revolveAngle': 0.0}, 'revolveAngle'),
            ({'revolveAngle': 361.0}, 'revolveAngle'),
            ({'revolveAngle': float('nan')}, 'revolveAngle'),
            ({'revolveAngle': 'abc'}, 'revolveAngle'),
            ({'noSuchParam': 1.0}, '未知参数'),
            ({'barrelRadius': -5.0}, '必须为正'),
        ]
        n_err = 0
        for kw, expect in bad_cases:
            try:
                k.export_cad(cadOutDir=os.path.join(tmp, 'bad'), **kw)
            except k.ProfileError as exc:
                check(expect in str(exc) or expect == 'revolveAngle',
                      '错误信息不含预期关键字 %r：%s' % (expect, exc))
                n_err += 1
            except Exception:
                raise AssertionError('参数 %r 应抛 ProfileError，得到其他异常：%s'
                                     % (kw, traceback.format_exc()))
            else:
                raise AssertionError('参数 %r 应抛 ProfileError，却成功了' % kw)
        check(n_err == len(bad_cases), '非法用例计数不符')
        # 坏参数记录
        bad_rec = os.path.join(tmp, 'bad.json')
        with open(bad_rec, 'w') as fh:
            json.dump({'params': {'noSuchParam': 1.0}}, fh)
        for expect in ('未知参数', 'params'):
            try:
                k.export_cad(paramsFile=bad_rec, cadOutDir=tmp, exportStep=False)
            except k.ProfileError:
                pass
            except Exception:
                raise AssertionError('坏参数记录应抛 ProfileError：%s'
                                     % traceback.format_exc())
            else:
                raise AssertionError('坏参数记录应抛 ProfileError，却成功了')
        print('OK 4 invalid inputs (%d cases rejected)' % n_err)

        # Agent 路径须继承记录的实际扇区。重复交付保留前次产物和输入记录。
        source = Path(tmp) / 'gui_params.json'
        write_record(source, {'params': record['params'], 'modelDim': '3D', 'sector': 10})
        original = source.read_bytes()
        request = Path(tmp) / 'request.json'
        write_record(request, {'outputs': ['dxf'], 'paramsFile': source.name, 'outputRoot': 'jobs'})
        plan = resolve_request(request)
        check(plan['revolveAngle'] == 10 and plan['params']['sectorAngle'] == 10,
              'Agent 路径未继承角度')
        first, second = deliver(plan), deliver(plan)
        check(first['files']['dxf'] != second['files']['dxf'], '重复交付占用了前次目录')
        check(Path(first['files']['dxf']).read_bytes() == Path(second['files']['dxf']).read_bytes(),
              '重复交付的 DXF 轮廓不一致')
        check(source.read_bytes() == original, '交付过程中改写了源记录')

        write_record(request, {'outputs': ['dxf'], 'params': {
            'headType': 'isotensoid', 'overallLength': 1465, 'neckFillet': 24}})
        custom = resolve_request(request)['params']
        check(custom['overallLength'] == 1465 and custom['neckFillet'] == 24
              and custom['knuckleThickness'] == k.GUI_PRESET_PARAMS['knuckleThickness'],
              '自定义总长/圆角和新版预置组合错误')
        print('OK 5 agent request, replay angle, and repeat delivery')

        print('TEST RESULT: all passed')
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
