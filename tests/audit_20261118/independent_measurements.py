"""Measure exported CAE edges independently of the plug-in's thickness checks."""
import json
import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import type3_builder_kernel as kernel


def match_edge(segment, edges):
    start = np.asarray(segment['A'])
    end = np.asarray(segment['B'])

    def endpoint_error(edge):
        first, last = np.asarray(edge['vertices'])[:, :2]
        return min(np.linalg.norm(first - start) + np.linalg.norm(last - end),
                   np.linalg.norm(last - start) + np.linalg.norm(first - end))

    result = min(edges, key=endpoint_error)
    if endpoint_error(result) > 1e-4:
        raise ValueError('CAE edge endpoints differ from the generated profile')
    return result


def directed_points(edge, segment):
    points = np.asarray(edge['points'])[:, :2]
    start = np.asarray(segment['A'])
    if np.linalg.norm(points[0] - start) > np.linalg.norm(points[-1] - start):
        return points[::-1]
    return points


def wall_distances(points, outer_segments):
    starts = np.concatenate([segment[:-1] for segment in outer_segments])
    deltas = np.concatenate([np.diff(segment, axis=0) for segment in outer_segments])
    length_squared = (deltas * deltas).sum(axis=1)
    valid = length_squared > 1e-16
    starts, deltas, length_squared = starts[valid], deltas[valid], length_squared[valid]
    distances = []
    for point in points:
        fraction = np.clip(((point - starts) * deltas).sum(axis=1) / length_squared, 0, 1)
        vectors = starts + fraction[:, None] * deltas - point
        distances.append(np.sqrt((vectors * vectors).sum(axis=1)).min())
    return np.asarray(distances)


def tangent_at(edge, point):
    if not edge['curved']:
        return np.subtract(edge['vertices'][1][:2], edge['vertices'][0][:2])
    points = np.asarray(edge['points'])[:, :2]
    side = 'start' if np.linalg.norm(points[0] - point) < np.linalg.norm(points[-1] - point) else 'end'
    return np.asarray(edge['tangent_' + side])[:2]


def joint_angle(first, second, point):
    first_tangent = tangent_at(first, point)
    second_tangent = tangent_at(second, point)
    cosine = abs(first_tangent @ second_tangent) / np.linalg.norm(first_tangent) / np.linalg.norm(second_tangent)
    return math.degrees(math.acos(np.clip(cosine, -1, 1)))


def densified(edge, step=1.0):
    """直线边按 ~1 mm 加密采样（曲线边已自带 601 点）。"""
    points = np.asarray(edge['points'])[:, :2]
    if edge.get('curved') or len(points) > 2:
        return points
    a, b = points
    n = max(2, int(np.linalg.norm(b - a) / step) + 1)
    t = np.linspace(0.0, 1.0, n)[:, None]
    return a * (1 - t) + b * t


def fillet_end_radius_residuals(edges, derived, R_nf):
    """圆角弧边两端顶点到对应圆心的距离与 R_nf 之差（CAE 侧复核）。

    derived['filletCenter'] 是 +Y 圆心；−Y 弧的圆心与端点关于 y=0 对称，
    按端点 y 符号取对应圆心。"""
    cy = abs(derived['filletCenter'][1])
    cx = derived['filletCenter'][0]
    residuals = []
    for index in (2, 8):                      # +Y / -Y 圆角弧段
        edge = edges[index]
        sign = 1.0 if np.asarray(edge['vertices'])[0][1] > 0 else -1.0
        center = np.asarray([cx, sign * cy])
        for vertex in np.asarray(edge['vertices'])[:, :2]:
            residuals.append(float(np.linalg.norm(vertex - center) - R_nf))
    return residuals


def measure(record):
    profile = kernel.generate_profile(record['report']['params'])
    segments = profile['segments']
    edges = [match_edge(segment, record['sampled_edges']) for segment in segments]
    outer = [directed_points(edges[index], segments[index]) for index in range(1, 6)]
    outer_full = [directed_points(edges[index], segments[index])
                  for index in range(1, 10)]   # 双侧外表面链（不含端面/孔壁/内表面）
    inner = directed_points(edges[14], segments[14])
    distances = wall_distances(inner, outer)
    pure_dome = ((inner[:, 0] > profile['derived']['filletTangency'][0] + 5)
                 & (inner[:, 0] < profile['params']['barrelRadius'] - 2))
    loop = np.concatenate([directed_points(edge, segment)[:-1]
                           for edge, segment in zip(edges, segments)])

    # ---- 厚度分区扩展：筒身 / 折边 / 直颈 / 近接缝窗口（含连接点附近） ----
    d = profile['derived']
    pr = profile['params']
    R_in = pr['barrelRadius']
    L_k = pr['knuckleLength']
    y_eq = d['y_eq']
    r_t = d['filletTangency'][0]
    t_k = pr['knuckleThickness']
    t1 = pr['linerThickness']

    barrel_pts = densified(edges[13])                    # 筒身内圆（全长）
    bore_pts = densified(edges[15])                      # +Y 孔壁
    barrel_dist = wall_distances(barrel_pts, outer_full)
    bore_dist = wall_distances(bore_pts, outer_full)
    # 直颈壁厚只在共段区间量测（孔壁与颈壁重叠段：y ≥ 圆角圆心高度），
    # 该区间两壁平行，距离恒 = t4
    neck_only = [directed_points(edges[1], segments[1])]
    neck_band = bore_pts[:, 1] >= d['filletCenter'][1] - 1e-6
    neck_dist = wall_distances(bore_pts[neck_band], neck_only)
    in_knuckle = np.abs(barrel_pts[:, 1]) >= y_eq - L_k - 1e-9
    near_eq_band = np.abs(barrel_pts[:, 1]) >= y_eq - 5.0
    dome_out_only = [directed_points(edges[3], segments[3])]
    dome_near_eq = wall_distances(inner[inner[:, 0] > R_in - 5.0], dome_out_only)
    dome_near_tan = wall_distances(
        inner[(inner[:, 0] > r_t + 5) & (inner[:, 0] < r_t + 15)], dome_out_only)

    result = {
        'case': record['case'],
        'dome_min_mm': float(distances[pure_dome].min()),
        'dome_max_mm': float(distances[pure_dome].max()),
        'shoulder_max_mm': float(distances.max()),
        'inner_equator_kink_deg': joint_angle(edges[13], edges[14], segments[14]['A']),
        'outer_fillet_kink_deg': joint_angle(edges[2], edges[3], segments[3]['A']),
        'outer_equator_kink_deg': joint_angle(edges[3], edges[4], segments[4]['A']),
        'knuckle_barrel_kink_deg': joint_angle(edges[4], edges[5], segments[5]['A']),
        'bore_corner_deg': joint_angle(edges[14], edges[15], segments[15]['A']),
        'neck_straight_mm': profile['derived']['neckStraight'],
        'true_edge_volume_mm3': kernel.loop_volume_moment(loop.tolist(), 360),
        # ---- 扩展量测（v2：覆盖筒身/折边/直颈/近接缝；既有键不变） ----
        'thickness_regions': {
            'barrel_mm': {'min': float(barrel_dist[~in_knuckle].min()),
                          'max': float(barrel_dist[~in_knuckle].max()),
                          'design': t1},
            'knuckle_band_mm': {'min': float(barrel_dist[in_knuckle].min()),
                                'max': float(barrel_dist[in_knuckle].max()),
                                'near_equator_mm': float(barrel_dist[near_eq_band].max()),
                                'design': '%g->%g linear' % (t1, t_k)},
            'neck_wall_mm': {'min': float(neck_dist.min()),
                             'max': float(neck_dist.max()),
                             'design': pr['neckWallThickness']},
            'bore_span_mm': {'min': float(bore_dist.min()),
                             'max': float(bore_dist.max())},
            'dome_near_equator_mm': {'min': float(dome_near_eq.min()),
                                     'max': float(dome_near_eq.max()),
                                     'design': t_k},
            'dome_near_tangency_mm': {'min': float(dome_near_tan.min()),
                                      'max': float(dome_near_tan.max()),
                                      'design': t_k},
        },
        'fillet_end_radius_residual_mm': fillet_end_radius_residuals(edges, d, pr['neckFillet']),
        'kernel_fillet_residual_mm': d.get('filletResidual'),
        'pappus_2d_report_mm3': record['report']['volumes_mm3']['Vessel'],
        'pappus_dev_rel': abs(kernel.loop_volume_moment(loop.tolist(), 360)
                              - record['report']['volumes_mm3']['Vessel'])
                          / record['report']['volumes_mm3']['Vessel'],
    }
    return result


def volume_crosscheck(records):
    """3D 扇区体积 vs 同预置 2D Pappus × sector/360（360° 用例比值为 1）。"""
    v2d = {r['case'][:-3]: r['report']['volumes_mm3']['Vessel']
           for r in records if r['status'] == 'BUILT' and r['case'].endswith('_2D')}
    rows = []
    for r in records:
        if not (r['status'] == 'BUILT' and r['case'].endswith('_3D')):
            continue
        base = v2d.get(r['case'][:-3])
        if base is None:
            continue
        sector = r['report']['params']['sectorAngle']
        expect = base * sector / 360.0
        rows.append({'case': r['case'], 'sector_deg': sector,
                     'v3d_mm3': r['report']['volumes_mm3']['Vessel'],
                     'expected_mm3': expect,
                     'ratio': r['report']['volumes_mm3']['Vessel'] / expect})
    return rows


if __name__ == '__main__':
    source = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).parent / 'abaqus_dimensions.json'
    records = json.loads(source.read_text(encoding='utf-8'))
    measurements = [measure(record) for record in records
                    if record['status'] == 'BUILT' and record['case'].endswith('_2D')]
    target = source.with_name(source.stem + '_independent_measurements.json')
    target.write_text(json.dumps(measurements, indent=2), encoding='utf-8')
    print(json.dumps(measurements, indent=2))
    cross = volume_crosscheck(records)
    cross_path = source.with_name(source.stem + '_volume_crosscheck.json')
    cross_path.write_text(json.dumps(cross, indent=2), encoding='utf-8')
    print('volume cross-check (3D sector vs 2D Pappus x sector/360):')
    for row in cross:
        print('  %-28s sector=%5.1f  ratio=%.6f' %
              (row['case'], row['sector_deg'], row['ratio']))
    print('cross-check -> %s' % cross_path)
    print('summary:')
    for m in measurements:
        tr = m['thickness_regions']
        print('  %-28s dome %.4f..%.4f  shoulder %.2f  barrel %.3f..%.3f  '
              'knuckle %.2f..%.2f  neck %.3f..%.3f  fillet_resid %s  pappus_dev %.2e'
              % (m['case'], m['dome_min_mm'], m['dome_max_mm'], m['shoulder_max_mm'],
                 tr['barrel_mm']['min'], tr['barrel_mm']['max'],
                 tr['knuckle_band_mm']['min'], tr['knuckle_band_mm']['max'],
                 tr['neck_wall_mm']['min'], tr['neck_wall_mm']['max'],
                 ['%.1e' % v for v in m['fillet_end_radius_residual_mm']],
                 m['pappus_dev_rel']))
