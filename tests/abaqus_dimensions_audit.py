# -*- coding: utf-8 -*-
"""Build existing presets and dimensional counterexamples in Abaqus/CAE.

Run from the project directory with
    abaqus cae noGUI=tests/abaqus_dimensions_audit.py

Only geometry is created. Results and sampled CAE edges are written under
tests/audit_20261118 for independent thickness and continuity measurements.
"""
import json
import os
import sys
import traceback

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

import type3_builder_kernel as kernel
from abaqus import mdb
from abaqusConstants import ON
import caeModules

OUTPUT = os.path.join(ROOT, 'tests', 'audit_20261118')
os.makedirs(OUTPUT, exist_ok=True)

PRESETS = [
    ('kernel_ellipsoid_k12', {}),
    ('gui_ellipsoid_k20', {'ellipRatio': 2.0}),
    ('gui_hemisphere', {'headType': 'hemispherical', 'overallLength': 1570.0}),
    ('gui_isotensoid', {'headType': 'isotensoid'}),
]
CASES = [(name + '_' + dim, dict(values, modelDim=dim))
         for name, values in PRESETS for dim in ('2D', '3D')]
CASES += [
    ('gui_ellipsoid_full360', {'ellipRatio': 2.0, 'modelDim': '3D', 'sectorAngle': 360.0}),
    ('thin_barrel_0001', {'linerThickness': 0.001}),
    ('thin_neck_001', {'neckWallThickness': 0.01}),
    ('thick_dome_60', {'knuckleThickness': 60.0, 'neckFillet': 80.0,
                       'overallLength': 1800.0}),
    ('steep_taper', {'knuckleLength': 5.0, 'knuckleThickness': 40.0,
                      'overallLength': 1700.0}),
]


def sample_edge(part, edge):
    vertices = [list(part.vertices[index].pointOn[0]) for index in edge.getVertices()]
    record = {'index': edge.index, 'vertices': vertices,
              'length': edge.getSize(printResults=False)}
    try:
        start = edge.getCurvature(parameter=0.0)
    except Exception:
        record.update(points=vertices, curved=False)
        return record
    end = edge.getCurvature(parameter=1.0)
    record.update(curved=True, tangent_start=list(start['tangent']),
                  tangent_end=list(end['tangent']))
    record['points'] = [list(edge.getCurvature(parameter=i / 600.0)['evaluationPoint'])
                        for i in range(601)]
    return record


results = []
for name, changes in CASES:
    record = {'case': name, 'changes': changes}
    try:
        report = kernel.build_vessel(modelName='Audit_' + name, **changes)
        part = mdb.models[report['model']].parts['Vessel']
        part.checkGeometry(detailed=ON, level=20)
        record.update(status='BUILT', report=report,
                      geometry_valid=bool(part.geometryValidity),
                      faces=len(part.faces), cells=len(part.cells), edges=len(part.edges))
        if report['modelDim'] == '2D':
            record['sampled_edges'] = [sample_edge(part, edge) for edge in part.edges]
    except Exception:
        record.update(status='FAILED', error=traceback.format_exc())
    results.append(record)
    with open(os.path.join(OUTPUT, 'abaqus_dimensions.json'), 'w', encoding='utf-8') as stream:
        json.dump(results, stream, indent=2, ensure_ascii=False)
    print('DIMENSION AUDIT %s %s' % (name, record['status']))

mdb.saveAs(pathName=os.path.join(OUTPUT, 'Dimension_Audit.cae'))
# 显式循环计数：Abaqus 内核对 sum(generator) 抛 TypeError（found 'generator'），
# 导致此前审计虽完整写出数据但进程以错误退出
n_built = 0
for result in results:
    if result['status'] == 'BUILT':
        n_built += 1
print('DIMENSION AUDIT BUILT %d/%d' % (n_built, len(results)))
