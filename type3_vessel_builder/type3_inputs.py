# -*- coding: utf-8 -*-
"""Machine-readable parameter catalogue for the Type-III Vessel Builder."""
import type3_builder_kernel as K

MODEL_NAMES = (('2D', 'TypeIII_Vessel'), ('3D', 'TypeIII_Vessel'))
DEFAULT_OUTPUTS = ('cae', 'dxf', 'step')

# 默认值 = 内核默认（tk=10 与 REFERENCE_VOLUME 对应）；alternate 字段只给表单初始值。
DEFAULTS = {
    'barrelOuterDiameter': 373.0,
    'linerThickness': 6.0,
    'barrelLength': 1120.0,
    'knuckleThickness': 10.0,
    'knuckleLength': 100.0,
    'overallLength': 1520.0,
    'neckStraightLength': 23.0,
    'neckInnerDiameter': 44.0,
    'neckOuterDiameter': 74.0,
    'neckFillet': 28.0,
    'shoulderThickness': 32.0,
    'poleFillet': 0.0,
    'boreFillet': 5.0,
    'ellipRatio': 1.2,
    'alpha0Deg': 5.0,
}

GROUPS = (
    ('Main dimensions', ('barrelOuterDiameter', 'linerThickness', 'barrelLength',
                         'knuckleThickness', 'knuckleLength')),
    ('Length', ('overallLength', 'neckStraightLength')),
    ('Metal boss', ('neckInnerDiameter', 'neckOuterDiameter', 'neckFillet',
                    'shoulderThickness', 'poleFillet', 'boreFillet')),
)

GROUP_TITLES = {'Main dimensions': '主体尺寸', 'Length': '长度', 'Metal boss': '金属瓶口'}

# key: (symbol, label, hint, hint_en, unit)
FIELD_SPEC = {
    'barrelOuterDiameter': (
        'D', '外径', '直筒段外径（D = 2×(R + t1)）；筒身内半径 R = D/2 − t1。',
        'Barrel outer diameter; inner radius R = D/2 - t1.', 'mm'),
    'linerThickness': (
        't1', '筒身壁厚', '直筒段壁厚（折边渐变段末端厚度）。',
        'Wall thickness of the straight barrel.', 'mm'),
    'barrelLength': (
        'l1', '筒身长', '两侧封头切点之间的直筒段长度。',
        'Straight barrel length between the two head tangent planes.', 'mm'),
    'knuckleThickness': (
        't_k', '封头壁厚', '封头段恒厚，也是折边渐变段的厚端（≥ t1）。',
        'Uniform dome thickness and thick end of the knuckle taper (>= t1).', 'mm'),
    'knuckleLength': (
        'L_k', '折边长', '厚度从 t_k 线性渐变到 t1 的筒身侧长度（≥ 5，≤ l1/2 − 5）。',
        'Barrel-side length of the linear thickness transition from t_k to t1.', 'mm'),
    'overallLength': (
        'L', '总长', '两端瓶口端面之间的总长（与直颈长 L_n 二选一）。',
        'Overall length between the two boss end faces.', 'mm'),
    'neckStraightLength': (
        'L_n', '直颈长', '勾选后改由直颈长反算总长（与总长 L 二选一）。',
        'Straight neck length; alternate input that determines overall length.', 'mm'),
    'neckInnerDiameter': (
        'D_i', '瓶口内径', '瓶口通孔内径，孔半径 r0 = D_i/2。',
        'Bore diameter of the neck; bore radius r0 = D_i/2.', 'mm'),
    'neckOuterDiameter': (
        'D_o', '瓶口外径', '瓶口外径，颈壁厚 t4 = (D_o − D_i)/2。',
        'Neck outer diameter; neck wall thickness t4 = (D_o - D_i)/2.', 'mm'),
    'neckFillet': (
        'R_nf', '颈外圆角', '颈壁与封头外表面的过渡圆角半径（与肩厚 S 二选一）。',
        'Outer fillet between the neck wall and the outer dome.', 'mm'),
    'shoulderThickness': (
        'S', '轴向肩厚', '勾选后改由轴向肩厚反算外圆角（与 R_nf 二选一）。',
        'Axial shoulder thickness; alternate input that determines the neck fillet.', 'mm'),
    'poleFillet': (
        'r_pf', '端面圆角', '瓶口端面两角圆角半径；0 = 直角，须小于 (D_o − D_i)/4。',
        'Fillet at both corners of the boss end face; 0 keeps square corners.', 'mm'),
    'boreFillet': (
        'R_bf', '孔口圆角', '孔壁与封头内曲线的过渡圆角半径；0 = 直角。',
        'Fillet between the bore wall and the inner dome; 0 keeps a sharp corner.', 'mm'),
}

ALTERNATE_KEYS = ('neckStraightLength', 'shoulderThickness')

ALTERNATES = (
    {'primary': 'overallLength', 'alternate': 'neckStraightLength',
     'label': '由直颈长 L_n 反算总长'},
    {'primary': 'neckFillet', 'alternate': 'shoulderThickness',
     'label': '由轴向肩厚 S 反算外圆角'},
)

PRIMARY_DEFAULTS = {k: v for k, v in DEFAULTS.items() if k not in ALTERNATE_KEYS}

SPEC = {
    'schemaVersion': 1,
    'tool': 'Type-III Vessel Builder',
    'title': 'Type-III Vessel Builder',
    'subtitle': '三型储氢瓶（全金属瓶身）',
    'units': {'length': 'mm', 'angle': 'deg'},
    'groups': [
        {'id': 'g%d' % i, 'title': GROUP_TITLES[title], 'title_en': title,
         'fields': list(fields)}
        for i, (title, fields) in enumerate(GROUPS)
    ],
    'fields': {
        key: {'symbol': spec[0], 'label': spec[1], 'hint': spec[2],
              'hint_en': spec[3], 'unit': spec[4], 'default': float(DEFAULTS[key])}
        for key, spec in FIELD_SPEC.items()
    },
    'alternates': [dict(a) for a in ALTERNATES],
    'head': {
        'types': ['semiellipsoidal', 'isotensoid'],
        'defaults': {'headType': 'semiellipsoidal', 'ellipRatio': 1.2, 'alpha0Deg': 5.0},
        'fields': {
            'ellipRatio': {'symbol': 'k', 'label': '椭球比', 'unit': '-',
                           'hint': '径向半轴 / 轴向半轴；k = 1 得到半球封头，越大封头越浅。'},
            'alpha0Deg': {'symbol': 'α0', 'label': '缠绕角', 'unit': 'deg',
                          'hint': '等张力封头赤道缠绕角，须满足 0 < α0 < 54.74°。'},
        },
    },
    'model': {
        'nameByDim': dict(MODEL_NAMES),
        'defaults': {'modelDim': '2D', 'sectorAngle': 10.0},
        'fields': {
            'modelName': {'symbol': 'model', 'label': '模型名', 'unit': '',
                          'hint': 'Abaqus 模型名与交付子目录名；只能是一个名称，不能含路径字符。'},
            'modelDim': {'symbol': 'dim', 'label': '建模空间', 'unit': '',
                         'hint': '2D 轴对称；3D 为按旋转角切出的实体扇区。'},
            'sectorAngle': {'symbol': 'angle', 'label': '旋转角', 'unit': 'deg',
                            'hint': '仅 3D 使用，(0, 360]；360 为整周。2D 固定 360°。'},
        },
    },
    'outputs': {
        'options': ['cae', 'dxf', 'step', 'dwg'],
        'defaults': list(DEFAULT_OUTPUTS),
        'labels': {'cae': 'Abaqus CAE 模型', 'dxf': 'CAD 草图 DXF',
                   'step': 'STEP 单文件', 'dwg': 'DWG（需本机 AutoCAD）'},
    },
    'assets': {'schematic': 'type3_schematic_'},
}

def describe():
    """Machine-readable catalogue of the Type-III request parameters."""
    defaults = {}
    for key in SPEC['fields']:
        defaults[key] = float(DEFAULTS[key])
    defaults.update(SPEC['head']['defaults'])
    defaults.update(SPEC['model']['defaults'])
    defaults['modelName'] = None
    return {
        'tool': SPEC['tool'], 'title': SPEC['title'], 'subtitle': SPEC['subtitle'],
        'schemaVersion': SPEC['schemaVersion'],
        'units': dict(SPEC['units']),
        'groups': [dict(g) for g in SPEC['groups']],
        'fields': {k: dict(v) for k, v in SPEC['fields'].items()},
        'alternates': [dict(a) for a in SPEC['alternates']],
        'head': {'types': list(SPEC['head']['types']),
                 'defaults': dict(SPEC['head']['defaults']),
                 'fields': {k: dict(v) for k, v in SPEC['head']['fields'].items()}},
        'model': {'nameByDim': dict(SPEC['model']['nameByDim']),
                  'defaults': dict(SPEC['model']['defaults']),
                  'fields': {k: dict(v) for k, v in SPEC['model']['fields'].items()}},
        'outputs': {'options': list(SPEC['outputs']['options']),
                    'defaults': list(SPEC['outputs']['defaults']),
                    'labels': dict(SPEC['outputs']['labels'])},
        'assets': dict(SPEC['assets']),
        'defaults': defaults,
        'requestTopLevel': ['outputs', 'outputRoot', 'paramsFile', 'acceptWarnings', 'params'],
        'fixed': {},
    }
