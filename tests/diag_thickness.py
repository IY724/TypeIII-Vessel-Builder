# -*- coding: utf-8 -*-
"""诊断：沿封头内曲线取站点，量测到外曲线polyline的法向(垂直)壁厚。

运行：python tests/diag_thickness.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import type3_builder_kernel as k


def seg_polyline(segs, idx):
    s = segs[idx]
    return [tuple(q) for q in s['points']]


def pt_seg_dist(p, a, b):
    ax, ay = a[0] - p[0], a[1] - p[1]
    bx, by = b[0] - p[0], b[1] - p[1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = max(0.0, min(1.0, (ax * dx + ay * dy) / L2))
    return math.hypot(ax - t * dx, ay - t * dy)


def pt_poly_dist(p, poly):
    return min(pt_seg_dist(p, poly[i], poly[i + 1]) for i in range(len(poly) - 1))


def main():
    P = dict(k.DEFAULT_PARAMS)
    R_in = P['barrelRadius']
    r0 = P['boreRadius']
    t_k = P['knuckleThickness']
    y_eq = P['barrelLength'] / 2.0

    for head in k.HEAD_TYPES:
        p = dict(P, headType=head)
        if head == 'hemispherical':
            # 与 GUI 自动加长一致：R_nf=28 宽肩在 L=1520 下回钩不可行
            p['overallLength'] = 1570.0
        prof = k.generate_profile(p)
        segs = prof['segments']
        # +Y 封头外曲线 = segs[3]（poly，切点→赤道），内曲线 = segs[14]（poly，赤道→极孔）
        outer = seg_polyline(segs, 3)
        inner = seg_polyline(segs, 14)

        # 内曲线法向：由相邻采样点求切向 T=(dr,dz)，外法线 N=(dz,-dr)/|·|（指向 +r/+z 侧）
        stations = []
        for i, (r, y) in enumerate(inner):
            z = y - y_eq
            if not (r0 + 2.0 <= r <= R_in - 2.0):
                continue
            j = min(i + 1, len(inner) - 1)
            m = max(i - 1, 0)
            dr = inner[j][0] - inner[m][0]
            dz = inner[j][1] - inner[m][1]
            L = math.hypot(dr, dz)
            if L == 0:
                continue
            nr, nz = dz / L, -dr / L
            if nr < 0:  # 朝封头壁一侧
                nr, nz = -nr, -nz
            stations.append((r, z, nr, nz))

        r_tan = prof['derived']['filletTangency'][0]
        print('%s  (t_k=%.1f, 圆角切点 r=%.1f，仅统计切点以下纯封头段)'
              % (head, t_k, r_tan))
        want = (175.0, 150.0, 120.0, 90.0, 60.0, 50.0)
        wi = 0
        for r, z, nr, nz in stations:
            if r < r_tan + 2.0:
                continue                                # 圆角/颈部：外表面已非封头曲线
            if wi < len(want) and r <= want[wi]:
                pa = (r, y_eq + z)                      # 内曲线点绝对坐标
                d = pt_poly_dist(pa, outer)
                print('  r=%6.1f  z=%7.2f  N=(%.3f,%.3f)  法向壁厚=%6.2f mm'
                      % (r, z, nr, nz, d))
                wi += 1
        print()


if __name__ == '__main__':
    main()
