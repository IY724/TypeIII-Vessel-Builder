# -*- coding: utf-8 -*-
"""Type-III 内核纯 Python 几何测试（无需 Abaqus）。

运行：python tests/test_profile.py
覆盖：三种封头默认参数建模、回路闭合性、壁厚抽查（筒身/折边/封头）、
测地线可达性、非法参数拦截、Pappus 体积。
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import type3_builder_kernel as k

FAILS = []


def check(name, cond, detail=''):
    tag = 'PASS' if cond else 'FAIL'
    print('%-4s %s %s' % (tag, name, detail))
    if not cond:
        FAILS.append(name)


def crossings(pts, y):
    """闭合采样轮廓与水平线 y 的交点半径（线性插值，+Y 半边 y>0）。"""
    rs = []
    n = len(pts)
    for i in range(n):
        r1, y1 = pts[i]
        r2, y2 = pts[(i + 1) % n]
        if (y1 - y) * (y2 - y) < 0:
            t = (y - y1) / (y2 - y1)
            rs.append(r1 + t * (r2 - r1))
        elif y1 == y and (y2 - y1) * ((pts[(i - 1) % n][1]) - y1) < 0:
            rs.append(r1)
    return sorted(rs)


def pt_seg_dist(p, a, b):
    ax, ay = a[0] - p[0], a[1] - p[1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 == 0.0:
        return math.hypot(ax, ay)
    t = max(0.0, min(1.0, (ax * dx + ay * dy) / L2))
    return math.hypot(ax - t * dx, ay - t * dy)


def pt_poly_dist(p, poly):
    """点到折线各段的最小距离（近似垂直壁厚量测）。"""
    return min(pt_seg_dist(p, poly[i], poly[i + 1]) for i in range(len(poly) - 1))


def main():
    P = dict(k.DEFAULT_PARAMS)
    for head in k.HEAD_TYPES:
        p = dict(P, headType=head)
        if head == 'hemispherical':
            # 与 GUI/make_schematics 的半球自动加长一致：深封头 + 宽肩圆角
            # 在 L=1520 下放不下（回钩拦截），自动加长到 1570
            p['overallLength'] = 1570.0
        prof = k.generate_profile(p)
        segs = prof['segments']
        n = len(segs)
        closed = all(k.dist(s['B'], t['A']) < 1e-9
                     for s, t in zip(segs, segs[1:] + segs[:1]))
        # 段数：r_pf>0 每端 2 个端面圆角弧、r_bf>0 每端 1 个孔口圆角弧
        want_n = 16 + 4 * (p['poleFillet'] > 0.0) + 2 * (p['boreFillet'] > 0.0)
        check('%s: %d segments' % (head, want_n), n == want_n, 'n=%d' % n)
        # 端面圆角存在性：r_pf>0 时应恰有 4 个半径 = r_pf 的圆角弧（两端各 2 个）
        n_pf_arcs = sum(1 for s in segs
                        if s['kind'] == 'arc' and abs(s['radius'] - p['poleFillet']) < 1e-9)
        check('%s: pole face fillet arcs' % head,
              n_pf_arcs == (4 if p['poleFillet'] > 0.0 else 0), 'n_arcs=%d' % n_pf_arcs)
        # 孔口圆角存在性与相切质量：r_bf>0 时 2 个圆弧，残差近机器精度
        if p['boreFillet'] > 0.0:
            n_bf_arcs = sum(1 for s in segs
                            if s['kind'] == 'arc'
                            and abs(s['radius'] - p['boreFillet']) < 1e-9)
            check('%s: bore fillet arcs' % head, n_bf_arcs == 2,
                  'n_arcs=%d' % n_bf_arcs)
            # 相切残差以采样折线为基准：采样间距 2~3mm、近极孔曲率半径 ~200mm 的
            # 弦高 ~3μm，阈值放宽到 5e-3 mm（半精度微米级，远小于任何工程容差）
            check('%s: bore fillet tangency residual < 5e-3 mm' % head,
                  abs(prof['derived']['boreFilletResidual']) < 5e-3,
                  'worst=%.2e' % abs(prof['derived']['boreFilletResidual']))
        check('%s: loop closed' % head, closed)
        pts = k.sample_segments(segs)
        area = k.polygon_area(pts)
        vol = k.loop_volume_moment(pts, 360.0)
        check('%s: area > 0' % head, area > 1e4, 'A=%.1f mm^2' % area)
        check('%s: volume sane' % head, 1e7 < vol < 1e8, 'V=%.0f mm^3' % vol)
        d = prof['derived']
        print('     derived: y_eq=%.1f H=%.1f domeDepth=%.1f neckStraight=%.1f '
              'tangency=(%.1f, %.1f)'
              % (d['y_eq'], d['poleFace'] - d['y_eq'], d['domeDepth'],
                 d['neckStraight'], d['filletTangency'][0], d['filletTangency'][1]))

        # 壁厚抽查：+Y 半边若干高度处，水平线与轮廓交点排序后应为 内/外 成对
        # （筒身/折边外表面近竖直，水平宽度≈壁厚）
        y_eq = d['y_eq']
        probes = ((y_eq - 250.0, 6.0, 0.2, 'barrel'),
                  (y_eq - 50.0, 8.0, 0.4, 'knuckle mid (linear ramp)'))
        for dy, expect, tol, label in probes:
            rs = crossings(pts, dy)
            w = rs[-1] - rs[0] if len(rs) >= 2 else -1.0
            check('%s: %s wall=%.2f (expect %.1f)' % (head, label, w, expect),
                  abs(w - expect) < tol and len(rs) == 2, 'r=%s' % [round(v, 1) for v in rs])

        # 封头法向壁厚：内曲线采样点（圆角切点以下的纯封头段）到外曲线的最小
        # 距离应恒为 t_k——法向偏置的正确性判据（径向偏置会在近平顶段塌缩到近 0）
        r_tan = d['filletTangency'][0]
        # 段链含瓶口端面圆角（r_pf>0 时 20 段），poly 段按几何特征定位而非固定索引：
        # 外曲线 = 首点在切点上方、末点落在赤道；+Y 内曲线 = 首点在赤道 R_in 处
        polys = [s for s in segs if s['kind'] == 'poly']
        seg_outer = [tuple(q) for q in next(
            s for s in polys
            if abs(s['B'][1] - d['y_eq']) < 1e-6 and s['A'][1] > d['y_eq'])['points']]
        seg_inner = [tuple(q) for q in next(
            s for s in polys
            if abs(s['A'][1] - d['y_eq']) < 1e-6
            and abs(s['A'][0] - p['barrelRadius']) < 1e-6
            and s['B'][1] > d['y_eq'])['points']]
        t_k = p['knuckleThickness']
        worst, n_chk = 0.0, 0
        for (r, y) in seg_inner:
            if r < r_tan + 2.0 or r > 180.5 - 2.0:      # 颈圆角段与赤道衔接点除外
                continue
            worst = max(worst, abs(pt_poly_dist((r, y), seg_outer) - t_k))
            n_chk += 1
        check('%s: dome normal thickness = t_k (max dev %.3f over %d pts)'
              % (head, worst, n_chk), n_chk >= 20 and worst < 0.3)

    # 测地线：回折半径闭式解 vs 可达性
    for a0, r0, feasible in ((5.0, 18.5, True), (4.0, 18.5, True),
                             (6.0, 18.5, False), (5.0, 12.0, False)):
        p = dict(P, headType='isotensoid', alpha0Deg=a0, boreRadius=r0)
        try:
            k.generate_profile(p)
            got = True
        except k.ProfileError as e:
            got = False
            print('     (rejected: %s)' % str(e).split('；')[0])
        check('iso a0=%.1f r0=%.1f feasible=%s' % (a0, r0, feasible), got == feasible)

    # 非法参数
    for name, over in (('t_k < t1', dict(knuckleThickness=5.0)),
                       ('L_k too long', dict(knuckleLength=600.0)),
                       ('r_n >= R_in', dict(neckWallThickness=200.0)),
                       ('H too small', dict(overallLength=1140.0)),
                       ('boreFillet < 0', dict(boreFillet=-1.0))):
        try:
            k.generate_profile(dict(P, **over))
            got = True
        except k.ProfileError:
            got = False
        check('reject %s' % name, not got)

    # ---- 参数健壮性：类型/有限性/未知键，错误须含参数名 ----
    prof_none = k.generate_profile(None)
    prof_empty = k.generate_profile({})
    check('generate_profile(None) == ({})', prof_none['params'] == prof_empty['params'])
    check('defaults match DEFAULT_PARAMS',
          all(prof_none['params'][key] == k.DEFAULT_PARAMS[key]
              for key in k.DEFAULT_PARAMS))
    for label, over in (('NaN sectorAngle', dict(sectorAngle=float('nan'))),
                        ('Inf boreRadius', dict(boreRadius=float('inf'))),
                        ('str ellipRatio', dict(ellipRatio='abc')),
                        ('None linerThickness', dict(linerThickness=None)),
                        ('list neckFillet', dict(neckFillet=[12.0]))):
        try:
            k.generate_profile(dict(P, **over))
            got = False
        except k.ProfileError as e:
            got = list(over)[0] in str(e)
        check('reject %s (named error)' % label, got)
    try:
        k.generate_profile(dict(P, boreRadiuss=22.0))
        got = False
    except k.ProfileError as e:
        got = 'boreRadiuss' in str(e)
    check('reject misspelled param (named error)', got)
    try:
        k.build_vessel(bogusParam=1.0)
        got = False
    except k.ProfileError as e:
        got = 'bogusParam' in str(e)
    check('build_vessel rejects unknown kw', got)
    # 显式 k=2 仍可用（GUI 漂移修复后保留显式输入能力）
    check('explicit k=2 accepted',
          k.generate_profile(dict(P, ellipRatio=2.0))['params']['ellipRatio'] == 2.0)

    # 新的设计尺寸须直接落在轮廓和旧格式等效参数上。
    for head in k.HEAD_TYPES:
        requested = dict(headType=head, barrelOuterDiameter=390, linerThickness=8,
                         neckInnerDiameter=48, neckOuterDiameter=82,
                         shoulderThickness=30, neckStraightLength=25)
        profile = k.generate_profile(requested)
        actual, derived = profile['params'], profile['derived']
        check('%s diameter conversion' % head,
              (actual['barrelRadius'], actual['boreRadius'],
               derived['neckOuterRadius']) == (187.0, 24.0, 41.0))
        check('%s axial shoulder and outside straight neck' % head,
              abs(derived['shoulderThickness'] - 30.0) < 1e-7
              and abs(derived['outerNeckStraight'] - 25.0) < 1e-7
              and abs(k.dist(*derived['shoulderSection']) - 30.0) < 1e-7
              and any(k.dist(s['A'], derived['outerNeckSection'][1]) < 1e-7
                      and k.dist(s['B'], derived['outerNeckSection'][0]) < 1e-7
                      for s in profile['segments'] if s['kind'] == 'line'))
        replay = k.generate_profile(actual)['derived']
        check('%s solved dimensions reproduced by canonical params' % head,
              abs(replay['shoulderThickness'] - derived['shoulderThickness']) < 1e-7
              and abs(replay['outerNeckStraight'] - derived['outerNeckStraight']) < 1e-7)
    for name, invalid in (
            ('bottle OD', {'barrelOuterDiameter': 10}),
            ('neck ID over OD', {'neckInnerDiameter': 60, 'neckOuterDiameter': 59}),
            ('negative actual neck', {'neckStraightLength': -2}),
            ('unachievable axial shoulder', {'shoulderThickness': 4})):
        try:
            k.generate_profile(invalid)
            check('reject ' + name, False)
        except k.ProfileError:
            check('reject ' + name, True)

    # ---- 尺寸协调性诊断：极端但可建模尺寸给出归因明确的提示（不拦截） ----
    def warns(over):
        return ' | '.join(k.generate_profile(dict(P, **over))['warnings'])

    check('thin barrel -> empirical limit + paper reference',
          '经验提示下限' in warns(dict(linerThickness=0.001))
          and 'Barlow' in warns(dict(linerThickness=0.001)))
    check('thin neck -> empirical limit (no paper claim)',
          '经验提示下限' in warns(dict(neckWallThickness=0.01, poleFillet=0.0)))
    check('tk ratio -> comparison vs paper reference model',
          '比较上限' in warns(dict(knuckleThickness=60.0, neckFillet=80.0,
                                   overallLength=1800.0))
          and '比较量而非通用限值' in warns(dict(knuckleThickness=60.0, neckFillet=80.0,
                                               overallLength=1800.0)))
    # 厚度比阈值边界：参考模型上界 tk=14（14/6）不应触发舍入阈值误报
    ratio_words = ('厚度比', '比较上限')
    w14 = warns(dict(knuckleThickness=14.0))
    check('tk=14 boundary: no ratio warning (exact 14/6 threshold)',
          not any(w in w14 for w in ratio_words), w14[:60])
    w15 = warns(dict(knuckleThickness=15.0))
    check('tk=15 beyond reference range: ratio warning fires',
          all(w in w15 for w in ratio_words), w15[:60])
    check('steep taper -> empirical threshold + paper 0.04 reference',
          '经验提示阈值' in warns(dict(knuckleLength=5.0, knuckleThickness=40.0,
                                      overallLength=1700.0))
          and '0.04' in warns(dict(knuckleLength=5.0, knuckleThickness=40.0,
                                   overallLength=1700.0)))
    check('short L_k -> paper reference comparison',
          '参考模型 100 mm' in warns(dict(knuckleLength=5.0, knuckleThickness=40.0,
                                         overallLength=1700.0)))
    check('long neck -> empirical limit + stub reference',
          '经验提示上限' in warns(dict(overallLength=1800.0))
          and 'stub' in warns(dict(overallLength=1800.0)))
    check('no diagnostics for defaults', warns({}) == '')
    # 连续相切的圆半径残差应接近机器精度。
    worst_res = 0.0
    for head in k.HEAD_TYPES:
        over = dict(P, headType=head)
        if head == 'hemispherical':
            over['overallLength'] = 1570.0      # 脚本参考尺寸的半球用例
        worst_res = max(worst_res, abs(k.generate_profile(over)
                                       ['derived']['filletResidual']))
    check('fillet tangency residual < 1e-9 mm', worst_res < 1e-9,
          'worst=%.2e' % worst_res)

    print()
    print('reference volume (semiellipsoidal defaults) = %.2f mm^3'
          % k.loop_volume_moment(
              k.sample_segments(k.generate_profile(dict(P))['segments']), 360.0))
    if FAILS:
        print('FAILED: %d checks -> %s' % (len(FAILS), FAILS))
        sys.exit(1)
    print('ALL CHECKS PASSED')


if __name__ == '__main__':
    main()
