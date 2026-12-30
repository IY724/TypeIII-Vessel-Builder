# -*- coding: utf-8 -*-
"""Sketch DXF and preview rendering for Type-III Vessel Builder.

Pure Python: no Abaqus imports.  Drawing coordinates are DXF coordinates:
X = axial coordinate y (mm), Y = radial coordinate r (mm); the full section
mirrors the meridian about Y = 0.  DXF and preview sheets use the same profile;
the live SVG and delivery PNG share a single annotation layout.
"""
import io
import math
import os

from type3_drafting import Sheet, scale_for, fmt, EXTRA_LAYERS

GEOM_VESSEL = 'GEOM_VESSEL'
CENTER = 'CENTER'
DIM = 'DIM'
TABLE = 'TABLE'

LAYER_COLORS = ((GEOM_VESSEL, 30), (CENTER, 1), (DIM, 2), (TABLE, 3),
                ('DETAIL_VESSEL', 30)) + EXTRA_LAYERS

METAL_RGB = (192, 138, 46)
METAL_FILL = (246, 232, 204)
INK_RGB = (28, 28, 28)
MUTED_RGB = (102, 102, 102)


def _fmt(value, nd=2):
    text = ('%.*f' % (nd, value)).rstrip('0').rstrip('.')
    return text if text not in ('', '-0') else '0'


def _arc_point(seg, fraction):
    c, radius = seg['center'], seg['radius']
    u = seg['u1'] + (seg['u2'] - seg['u1']) * fraction
    return (c[0] + radius * math.cos(u), c[1] + radius * math.sin(u))


def _geometry(profile):
    """Use the positive end of the ordered meridian, not radius-based guesses.

    The kernel stores some inner fillet contacts on the discretized dome
    slightly off the analytical circle. Keep the actual circle and join
    the adjacent polyline to it. Never modify the input or the kernel.
    """
    chain = profile['segments']
    segments, adjustment = [], 0.0
    for i, seg in enumerate(chain):
        if seg['kind'] == 'poly':
            pts = list(seg['points'])
            for end, other, u in ((0, chain[i - 1], 1), (-1, chain[(i + 1) % len(chain)], 0)):
                if other['kind'] == 'arc':
                    hit = _arc_point(other, u)
                    adjustment = max(adjustment, math.dist(pts[end], hit))
                    pts[end] = hit
            seg = dict(seg, points=pts, A=pts[0], B=pts[-1])
        segments.append(seg)

    # The two through-barrel lines straddle the origin. At +Y the
    # outer dome runs toward the equator and the inner one leaves it.
    outer, inner = [i for i, s in enumerate(segments) if s['kind'] == 'poly'
                    and min(s['A'][1], s['B'][1]) > 0]
    # Start at the inner equator, pass the bore and face and finish
    # on the barrel immediately after the taper.
    end = segments[inner:] + segments[:outer + 2]
    return dict(chain=segments, end=end, dome=segments[outer], neck=segments[outer - 1],
                bore=segments[inner + 1], rim=segments[outer - 3], adjustment=adjustment)


def _capacity(g):
    """Full internal volume in litres, capped at both axial end faces."""
    # Integrate circular frusta along the wet side (including bore and
    # end radius), from the centre plane to the positive end face.
    r, z = g['end'][0]['A']
    integral = r * r * z
    for seg in g['end']:
        if seg['A'][1] == seg['B'][1]:  # radial end face
            break
        if seg['kind'] == 'arc':
            points = (_arc_point(seg, j / 64) for j in range(1, 65))
        else:
            points = seg['points'][1:] if seg['kind'] == 'poly' else [seg['B']]
        for rr, zz in points:
            integral += (zz - z) * (r*r + r*rr + rr*rr) / 3
            r, z = rr, zz
    return 2 * math.pi * integral / 1e6


def capacity_liters(profile):
    """Geometric water capacity of the inner cavity, in litres."""
    return _capacity(_geometry(profile))


def _schedule(profile, g):
    p, d = profile['params'], profile['derived']
    diameter = 2 * (p['barrelRadius'] + p['linerThickness'])
    head = p['headType']
    if head == 'semiellipsoidal' and p['ellipRatio'] == 1:
        head = 'hemispherical'
    factor = (('α0', '缠绕角', p['alpha0Deg'], '°') if head == 'isotensoid' else
              ('k', '椭球比', 1 if head == 'hemispherical' else p['ellipRatio'], ''))
    groups = [
        ('主体', [('L', '总长', p['overallLength']), ('l1', '筒身长', p['barrelLength']),
                ('D', '筒身外径', diameter), ('t1', '筒身壁厚', p['linerThickness'])]),
        ('封头', [factor, ('Hd', '封头深度', d['domeDepth'])]),
        ('折边过渡', [('tk', '封头壁厚', p['knuckleThickness']), ('Lk', '折边长', p['knuckleLength'])]),
        ('瓶口', [('Di', '瓶口内径', 2 * p['boreRadius']), ('Do', '瓶口外径', 2 * d['neckOuterRadius']),
                ('Rnf', '颈外圆角', p['neckFillet']), ('rpf', '端面圆角', p['poleFillet']),
                ('Rbf', '孔口圆角', p['boreFillet'])]),
        ('派生量', [('S', '轴向肩厚', d['shoulderThickness']), ('Ln', '直颈长', d['outerNeckStraight']),
                 ('V', '容积', _capacity(g), 'L'), ('L/D', '长径比', p['overallLength'] / diameter, '')])
    ]
    values = {r[0]: (_fmt(r[2]), r[3] if len(r) > 3 else 'mm') for _, rows in groups for r in rows}
    return head, factor[0], groups, values


def _map_pt(r, z, sign):
    return (z, sign * r)


def _dxf_arc(seg, sign):
    """Swapping r,z reverses orientation; mirroring r reverses it again."""
    cr, cz = seg['center']
    u, v = seg['u1'], seg['u2']
    if sign * (v - u) > 0:
        u, v = v, u
    def angle(a):
        return (sign * (90 - math.degrees(a))) % 360
    return cz, sign * cr, seg['radius'], angle(u), angle(v)


class _DxfWriter(object):
    def __init__(self):
        self.ent = []

    @staticmethod
    def _n(v):
        return '%.12f' % v

    def line(self, layer, x1, y1, x2, y2):
        self.ent.extend(('0', 'LINE', '8', layer,
                         '10', self._n(x1), '20', self._n(y1), '30', '0.0',
                         '11', self._n(x2), '21', self._n(y2), '31', '0.0'))

    def arc(self, layer, cx, cy, radius, start, end):
        self.ent.extend(('0', 'ARC', '8', layer,
                         '10', self._n(cx), '20', self._n(cy), '30', '0.0',
                         '40', self._n(radius), '50', self._n(start), '51', self._n(end)))

    def poly(self, layer, pts, closed=True):
        self.ent.extend(('0', 'POLYLINE', '8', layer, '66', '1',
                         '70', '1' if closed else '0',
                         '10', '0.0', '20', '0.0', '30', '0.0'))
        for x, y in pts:
            self.ent.extend(('0', 'VERTEX', '8', layer,
                             '10', self._n(x), '20', self._n(y), '30', '0.0'))
        self.ent.extend(('0', 'SEQEND', '8', layer))

    def text(self, layer, x, y, height, text, align='left'):
        self.ent.extend(('0', 'TEXT', '8', layer,
                         '10', self._n(x), '20', self._n(y), '30', '0.0',
                         '40', self._n(height), '41', '0.91', '7', 'VSL', '1', text))
        if align != 'left':
            code = '1' if align == 'center' else '2'
            self.ent.extend(('72', code, '11', self._n(x), '21', self._n(y), '31', '0.0'))

    def dumps(self):
        low_x, low_y, high_x, high_y = self.bounds
        num, u = self._n, self.sheet_unit
        rows = ['0', 'SECTION', '2', 'HEADER',
                '9', '$ACADVER', '1', 'AC1009',
                '9', '$EXTMIN', '10', num(low_x), '20', num(low_y), '30', '0.',
                '9', '$EXTMAX', '10', num(high_x), '20', num(high_y), '30', '0.',
                '9', '$LIMMIN', '10', num(low_x), '20', num(low_y),
                '9', '$LIMMAX', '10', num(high_x), '20', num(high_y),
                '0', 'ENDSEC',
                '0', 'SECTION', '2', 'TABLES',
                '0', 'TABLE', '2', 'VPORT', '70', '1',
                '0', 'VPORT', '2', '*ACTIVE', '70', '0', '10', '0.', '20', '0.',
                '11', '1.', '21', '1.', '12', '0.', '22', num((low_y+high_y)/2),
                '13', '0.', '23', '0.', '14', '1.', '24', '1.', '15', '10.', '25', '10.',
                '16', '0.', '26', '0.', '36', '1.', '17', '0.', '27', '0.', '37', '0.',
                '40', num(high_y-low_y), '41', num((high_x-low_x)/(high_y-low_y)),
                '42', '50.', '43', '0.', '44', '0.', '50', '0.', '51', '0.',
                '71', '0', '72', '1000', '73', '1', '74', '0', '75', '0', '76', '0',
                '77', '0', '78', '0',
                '0', 'ENDTAB',
                '0', 'TABLE', '2', 'STYLE', '70', '1',
                '0', 'STYLE', '2', 'VSL', '70', '0', '40', '0.', '41', '1.',
                '50', '0.', '71', '0', '42', num(u), '3', 'arial.ttf', '4', '',
                '0', 'ENDTAB',
                '0', 'TABLE', '2', 'LTYPE', '70', '2',
                '0', 'LTYPE', '2', 'CONTINUOUS', '70', '0', '3', 'Solid line',
                '72', '65', '73', '0', '40', '0.0',
                '0', 'LTYPE', '2', 'AXIS', '70', '0', '3', 'Centre line',
                '72', '65', '73', '4', '40', num(4.9*u),
                '49', num(3.3*u), '49', num(-.55*u), '49', num(.5*u), '49', num(-.55*u),
                '0', 'ENDTAB',
                '0', 'TABLE', '2', 'LAYER', '70', str(len(LAYER_COLORS))]
        for name, color in LAYER_COLORS:
            style = 'AXIS' if name in (CENTER, 'DETAIL_AXIS') else 'CONTINUOUS'
            rows += ['0', 'LAYER', '2', name, '70', '0', '62', str(color), '6', style]
        rows += ['0', 'ENDTAB', '0', 'ENDSEC', '0', 'SECTION', '2', 'ENTITIES']
        rows += self.ent
        rows += ['0', 'ENDSEC', '0', 'EOF']
        return '\r\n'.join(rows) + '\r\n'


def _emit_segments(writer, segs, layer, sign):
    for seg in segs:
        if seg['kind'] == 'line':
            x1, y1 = _map_pt(seg['A'][0], seg['A'][1], sign)
            x2, y2 = _map_pt(seg['B'][0], seg['B'][1], sign)
            writer.line(layer, x1, y1, x2, y2)
        elif seg['kind'] == 'arc':
            cx, cy, radius, start, end = _dxf_arc(seg, sign)
            writer.arc(layer, cx, cy, radius, start, end)
        else:
            pts = [_map_pt(r, z, sign) for r, z in seg.get('points', [])]
            if len(pts) >= 2:
                writer.poly(layer, pts, closed=False)


def _dxf_dimensions(w, profile, g):
    p, d = profile['params'], profile['derived']
    _, _, groups, _ = _schedule(profile, g)
    radius, wall = p['barrelRadius'], p['linerThickness']
    crown, outer = radius+p['knuckleThickness'], radius+wall
    neck, bore = d['neckOuterRadius'], p['boreRadius']
    eq, pole, taper = d['y_eq'], d['poleFace'], d['knuckleEnd']
    sheet = Sheet(w, profile, crown, 'TYPE III   /   METAL LINER')
    dome = g['dome']['points']
    sheet.main(p, neck-p['poleFillet'], diameter=True, dome=dome[len(dome)//2])

    # Show one end at a uniform scale; only GEOM_VESSEL is the true-size section.
    scale = scale_for(min(35.7*sheet.u/crown, 51.*sheet.u/(pole-taper)))
    f, y = scale/sheet.u, sheet.axis
    x0 = -28. - .5*f*(pole-taper)
    def tr(r, z):
        return x0 + (z-taper)*f, y + r*f
    cut = x0 - min(6.4, taper*f)
    end = tr(0., pole)[0]
    sheet.detail('A   /   HEAD AND NECK', scale, cut-2., end+12.)
    sheet.project(g['end'], 'DETAIL_VESSEL', tr, scale, _dxf_arc)
    for r in (radius, outer):
        sheet.line('DETAIL_VESSEL', (cut, y+r*f), tr(r, eq if r == radius else taper))
    sheet.line('DETAIL_VESSEL', (cut, y+radius*f), (cut, y+outer*f))
    sheet.horizontal(tr(outer, taper), tr(crown, eq), y+crown*f+3.15,
                     'Lk  '+fmt(p['knuckleLength']), -1 if (eq-taper)*f < 10 else 0)
    top = tr(crown, eq)
    sheet.leader(top, (top[0]+5.5, top[1]+2.7), 'tk  '+fmt(p['knuckleThickness']), 1)
    anchor = tr(*_arc_point(g['neck'], .5))
    sheet.leader(anchor, (anchor[0]+2.15, max(anchor[1]+5., y+neck*f+8.)),
                 'Rnf  '+fmt(p['neckFillet']), 1)
    wet = g['bore']
    if wet['kind'] == 'arc':
        a = tr(*_arc_point(wet, .5))
        sheet.leader(a, (a[0]-6., max(y+1.8, a[1]-1.25)), 'Rbf  '+fmt(p['boreFillet']), -1)
    rim = g['rim']
    if rim['kind'] == 'arc' and p['poleFillet'] > 0:
        a = tr(*_arc_point(rim, .5))
        sheet.leader(a, (end+4., y+neck*f+3.), 'rpf  '+fmt(p['poleFillet']), 1)
    # Straight length is between tangencies, not the overall shoulder length.
    edge = pole-p['poleFillet']
    length = d['outerNeckStraight']
    if length > 0 and p['poleFillet'] == 0:
        sheet.horizontal(tr(neck, edge-length), tr(neck, edge), y+neck*f+3.1,
                         'Ln  '+fmt(length), 1)
    # Half-section diameter convention: arrows on the measured contours,
    # dimension stems past the centre line, numbers on opposite landings.
    for key, r, dx, side in (('Di', bore, 3., -1), ('Do', neck, 9., 1)):
        x, edge_y = end+dx, y+r*f
        src = end-(p['poleFillet']*f if key == 'Do' else 0.)
        sheet.line(DIM, (src+.35, edge_y), (x+.6, edge_y))
        sheet.line(DIM, (x, edge_y), (x, y-3.1))
        sheet.arrow((x, edge_y), (x, y-3.1))
        sheet.line(DIM, (x, y-3.1), (x+side*1.4, y-3.1))
        sheet.text(x+side*2., y-3.1, key+'  %%c'+fmt(2*r), 'right' if side < 0 else 'left')

    names = {'L': 'Overall length', 'l1': 'Barrel length', 'D': 'Barrel OD',
             't1': 'Barrel wall', 'k': 'Ellipsoid ratio', 'α0': 'Start angle',
             'Hd': 'Head depth', 'tk': 'Head wall', 'Lk': 'Transition length',
             'Di': 'Bore diameter', 'Do': 'Neck OD', 'Rnf': 'Neck fillet',
             'rpf': 'End fillet', 'Rbf': 'Bore fillet', 'S': 'Shoulder depth',
             'Ln': 'Straight neck', 'V': 'Capacity', 'L/D': 'Length / diameter'}
    rows = []
    for _, entries in groups:
        for index, row in enumerate(entries):
            code = row[0]
            unit = row[3] if len(row) > 3 else 'mm'
            rows.append((code.replace('α', 'alpha'), names[code], row[2],
                         unit.replace('°', 'deg'), index == 0))
    sheet.table(rows)


def write_profile_dxf(path, profile):
    """Write and verify a mirrored R12 section in millimetres."""
    g = _geometry(profile)
    writer = _DxfWriter()
    for sign in (1, -1):
        _emit_segments(writer, g['chain'], GEOM_VESSEL, sign)
    _dxf_dimensions(writer, profile, g)
    with open(path, 'w', newline='', encoding='ascii') as fh:
        fh.write(writer.dumps())
    report = verify_dxf(path, profile)
    report.update(path=os.fspath(path), bytes=os.path.getsize(path), entities=report['entityTotal'])
    return report


def read_dxf_entities(path):
    """Minimal reader for the entities written by this module."""
    with open(path, encoding='ascii') as fh:
        lines = [line.rstrip('\r\n') for line in fh]
    if len(lines) % 2:
        raise ValueError('DXF 行数为奇数')
    pairs = [(lines[i].strip(), lines[i + 1].strip()) for i in range(0, len(lines), 2)]
    entities, i, eof = [], 0, False
    while i < len(pairs):
        code, val = pairs[i]
        if code != '0':
            i += 1
            continue
        if val == 'EOF':
            eof = i == len(pairs) - 1 and pairs[i - 1] == ('0', 'ENDSEC')
            break
        if val in ('LINE', 'ARC', 'TEXT'):
            ent = {'type': val}
            i += 1
            while i < len(pairs) and pairs[i][0] != '0':
                code2, val2 = pairs[i]
                if code2 == '8':
                    ent['layer'] = val2
                ent[code2] = val2
                i += 1
            entities.append(ent)
            continue
        if val == 'POLYLINE':
            ent = {'type': 'POLYLINE', 'verts': [], 'closed': False}
            i += 1
            while i < len(pairs) and pairs[i][0] != '0':
                if pairs[i][0] == '8':
                    ent['layer'] = pairs[i][1]
                if pairs[i][0] == '70':
                    ent['closed'] = bool(int(pairs[i][1]) & 1)
                i += 1
            while i < len(pairs):
                c, v = pairs[i]
                if c == '0' and v == 'VERTEX':
                    i += 1
                    vert = {}
                    while i < len(pairs) and pairs[i][0] != '0':
                        vert[pairs[i][0]] = pairs[i][1]
                        i += 1
                    ent['verts'].append((float(vert['10']), float(vert['20'])))
                elif c == '0' and v == 'SEQEND':
                    i += 1
                    while i < len(pairs) and pairs[i][0] != '0':
                        i += 1
                    break
                else:
                    break
            entities.append(ent)
            continue
        i += 1
    layers = [pairs[j + 1][1] for j, pair in enumerate(pairs[:-1]) if pair == ('0', 'LAYER')]
    return {'entities': entities, 'eof': eof, 'layers': layers}


def _arc_points(cx, cy, radius, start, end, n=9):
    sweep = (end - start) % 360.0
    pts = []
    for i in range(n):
        a = math.radians(start + sweep * i / (n - 1))
        pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return pts


def verify_dxf(path, profile):
    """Read actual entities back; check both directed loops, not just counts."""
    g = _geometry(profile)
    issues, counts = [], {}
    try:
        parsed = read_dxf_entities(path)
    except (KeyError, ValueError, IndexError) as exc:
        issues.append('invalid DXF: %s' % exc)
        parsed = dict(entities=[], eof=False, layers=[])
    if not parsed['eof']:
        issues.append('missing EOF or ENDSEC')
    entities = parsed['entities']
    for layer, _ in LAYER_COLORS:
        kinds = [e['type'] for e in entities if e.get('layer') == layer]
        counts[layer] = {k: kinds.count(k) for k in ('LINE', 'ARC', 'POLYLINE', 'TEXT')}
        if (layer not in parsed['layers'] or (layer not in (TABLE, 'TITLE') and 'LINE' not in kinds)
                or (layer in (DIM, TABLE, 'TITLE') and 'TEXT' not in kinds)):
            issues.append('missing layer or annotations: ' + layer)
    actual = [e for e in entities if e.get('layer') == GEOM_VESSEL]
    chain = g['chain']
    if len(actual) != 2 * len(chain):
        issues.append('unexpected number of meridian entities')
    max_arc, max_gap, arcs, closed = 0.0, 0.0, 0, 0
    for index, sign in enumerate((1, -1)):
        loop = actual[index * len(chain):(index + 1) * len(chain)]
        ends = []
        for s, e in zip(chain, loop):
            kind = s['kind']
            if e['type'] != ('POLYLINE' if kind == 'poly' else kind.upper()):
                issues.append('geometry type mismatch')
                break
            try:
                if kind == 'arc':
                    points = _arc_points(*(float(e[k]) for k in ('10', '20', '40', '50', '51')), n=41)
                    if sign * (s['u2'] - s['u1']) > 0:
                        points.reverse()
                    reference = [_arc_point(s, i / 40) for i in range(41)]
                    arcs += 1
                elif kind == 'line':
                    points = [(float(e[a]), float(e[b])) for a, b in [('10', '20'), ('11', '21')]]
                    reference = [s['A'], s['B']]
                else:
                    points, reference = e['verts'], s['points']
                    if e['closed']:
                        issues.append('unexpected closed dome polyline')
                if not points or len(points) != len(reference) or not all(math.isfinite(v) for q in points for v in q):
                    raise ValueError('invalid coordinates or vertex count')
                err = max(math.dist(q, (z, sign*r)) for q, (r, z) in zip(points, reference))
                if kind == 'arc':
                    max_arc = max(max_arc, err)
                if err > 1e-6:
                    issues.append('%s mismatch: %.6g mm' % (kind, err))
                ends.append((points[0], points[-1]))
            except (KeyError, ValueError, OverflowError) as exc:
                issues.append('invalid %s: %s' % (kind, exc))
                break
        if len(ends) == len(chain):
            gap = max(math.dist(a[1], b[0]) for a, b in zip(ends, ends[1:] + ends[:1]))
            max_gap = max(gap, max_gap)
            if gap <= 1e-6:
                closed += 1
    if closed != 2:
        issues.append('open or incomplete section')
    return dict(ok=not issues, passed=not issues, issues=issues, counts=counts,
                entityTotal=len(entities), eof=parsed['eof'], closedLoops=closed,
                arcsChecked=arcs, maxArcError_mm=max_arc, maxArcError=max_arc,
                maxGap_mm=max_gap, maxKernelJoinAdjustment_mm=g['adjustment'])


# ---------------------------------------------------------------------------
#  Delivery fonts (Pillow)
# ---------------------------------------------------------------------------

def _font_path(bold=False):
    win = os.environ.get('WINDIR', 'C:/Windows')
    for name in (('msyhbd.ttc' if bold else 'msyh.ttc'), 'segoeui.ttf', 'arial.ttf'):
        path = os.path.join(win, 'Fonts', name)
        if os.path.isfile(path):
            return path
    return None


def _font(size, bold=False):
    from PIL import ImageFont
    path = _font_path(bold)
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
#  Shared drawing sheet: SVG for the designer, Pillow for the delivery PNG.
#  Geometry is fitted in mm; annotations use sheet coordinates so lettering
#  and arrowheads stay legible independently of the current vessel scale.
# ---------------------------------------------------------------------------

_SHEET = (1080, 760)
_RULE = (215, 221, 227)
_FAINT = (246, 248, 250)
_DIM = (61, 73, 86)
_EXT = (139, 150, 162)


def _preview_points(segments):
    """Give each line, fillet and dome a stable range of morph vertices."""
    points = []
    for seg in segments:
        if seg['kind'] == 'arc':
            points.extend(_arc_point(seg, j / 32) for j in range(32))
        elif seg['kind'] == 'poly':
            q = seg['points']
            for i in range(128):
                t = i * (len(q) - 1) / 128
                j = int(t)
                points.append(tuple(a + (b - a) * (t - j) for a, b in zip(q[j], q[j + 1])))
        else:
            points.append(seg['A'])
    return points


class _SvgSheet:
    def __init__(self, topology):
        from html import escape
        self.escape = escape
        self.parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" ' % _SHEET +
                      'role="img" aria-label="整瓶全剖、封头及瓶口放大与尺寸表" data-topology="%s" ' % escape(topology) +
                      'font-family="Segoe UI, Microsoft YaHei, sans-serif" style="font-variant-numeric:tabular-nums">']

    @staticmethod
    def color(rgb):
        return '#%02x%02x%02x' % rgb

    @staticmethod
    def coords(points):
        return ' '.join('%.2f,%.2f' % p for p in points)

    def line(self, points, color=_DIM, width=1, dashed=False):
        self.parts.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="%g"%s/>' % (
            self.coords(points), self.color(color), width, ' stroke-dasharray="13 5 3 5"' if dashed else ''))

    def polygon(self, points, fill, edge=None):
        outline = (' stroke="%s" stroke-width="1.8" stroke-linejoin="round" data-geometry=""' %
                   self.color(edge)) if edge else ''
        self.parts.append('<polygon points="%s" fill="%s"%s/>' % (self.coords(points), self.color(fill), outline))

    def text(self, x, y, value, size=17, color=INK_RGB, align='start', bold=False, sub='', tail='', halo=False, symbol=''):
        label = self.escape(str(value))
        if sub:
            label += '<tspan dy="%g" font-size="%g">%s</tspan>' % (size * .26, size * .72, self.escape(sub))
        if tail:
            label += '<tspan dy="%g" font-weight="400">%s</tspan>' % (
                -size * .26 if sub else 0, self.escape(tail.replace(' ', '\u00a0')))
        attrs = ' data-symbol="%s"' % self.escape(symbol) if symbol else ''
        if halo and align == 'middle':
            # Only wide horizontal dimensions run behind their own label.
            width = 12 + size * (.68 + len(sub) * .45 + len(tail) * .56)
            self.parts.append('<rect x="%.2f" y="%.2f" width="%.2f" height="24" fill="white"/>' % (
                x - width / 2, y - 12, width))
        self.parts.append('<text x="%.2f" y="%.2f" font-size="%g" text-anchor="%s" fill="%s"%s%s>%s</text>' % (
            x, y + size * .34, size, align, self.color(color), ' font-weight="600"' if bold else '',
            attrs, label))


class _RasterSheet:
    def __init__(self, width, height):
        from PIL import Image, ImageDraw
        self.image = Image.new('RGB', (width * 2, height * 2), 'white')
        self.draw = ImageDraw.Draw(self.image)
        self.scale = min(2 * width / _SHEET[0], 2 * height / _SHEET[1])
        self.origin = (width - self.scale * _SHEET[0] / 2, height - self.scale * _SHEET[1] / 2)
        self.fonts = {}

    def pt(self, x, y):
        return (self.origin[0] + self.scale * x, self.origin[1] + self.scale * y)

    def line(self, points, color=_DIM, width=1, dashed=False):
        if dashed:
            (x, y), (end, _) = points
            while x < end:
                for a, b in ((x, x + 13), (x + 18, x + 21)):
                    if a < end:
                        self.line([(a, y), (min(b, end), y)], color, width)
                x += 26
            return
        self.draw.line([self.pt(*p) for p in points], fill=color, width=max(1, round(width * self.scale)))

    def polygon(self, points, fill, edge=None):
        self.draw.polygon([self.pt(*p) for p in points], fill=fill)
        if edge:
            self.line(points + [points[0]], edge, 1.8)

    def font(self, size, bold):
        key = (round(size * self.scale), bold)
        if key not in self.fonts:
            self.fonts[key] = _font(*key)
        return self.fonts[key]

    def text(self, x, y, value, size=17, color=INK_RGB, align='start', bold=False, sub='', tail='', halo=False, symbol=''):
        runs = [(str(value), self.font(size, bold), 0)]
        if sub:
            runs.append((sub, self.font(size * .72, bold), size * self.scale * .26))
        if tail:
            runs.append((tail, self.font(size, False), 0))
        widths = [self.draw.textlength(t, font=f) for t, f, _ in runs]
        px, py = self.pt(x, y + size * .34)
        px -= sum(widths) * {'start': 0, 'middle': .5, 'end': 1}[align]
        if halo:
            self.draw.rectangle((px - 4 * self.scale, py - size * self.scale, px + sum(widths) + 4 * self.scale,
                                 py + size * self.scale * .4), fill='white')
        for (t, f, offset), w in zip(runs, widths):
            self.draw.text((px, py + offset), t, font=f, fill=color, anchor='ls')
            px += w


def _draw_sheet(sheet, profile, g, show_values, title):
    p, d = profile['params'], profile['derived']
    line, text, polygon = sheet.line, sheet.text, sheet.polygon
    eq, pole, taper = d['y_eq'], d['poleFace'], d['knuckleEnd']
    radius, wall = p['barrelRadius'], p['linerThickness']
    outer, crown = radius + wall, radius + p['knuckleThickness']
    bore, neck = p['boreRadius'], d['neckOuterRadius']
    head, factor, groups, values = _schedule(profile, g)
    shape = {'isotensoid': '等张力封头', 'hemispherical': '半球封头'}.get(head, '椭球封头')
    mode = '2D 轴对称'
    if (profile.get('modelDim') or p.get('modelDim')) == '3D':
        mode = '3D 扇区 ' + _fmt(p['sectorAngle']) + '°'

    def symbol(key, x, y, align='start', dimension=False):
        main, sub = (key, '') if key == 'L/D' else (key[0], key[1:])
        value, unit = values[key]
        tail = ('  ' + value + ('°' if unit == '°' else '')) if dimension and show_values else ''
        text(x, y, main, 18 if dimension else 17, _DIM, align, True, sub, tail, dimension, key)

    def arrow(a, b):
        dx, dy = a[0] - b[0], a[1] - b[1]
        scale = min(.45, 9 / max(.01, math.hypot(dx, dy)))
        dx, dy = dx * scale, dy * scale
        polygon([b, (b[0] + dx - .29 * dy, b[1] + dy + .29 * dx),
                 (b[0] + dx + .29 * dy, b[1] + dy - .29 * dx)], _DIM)

    def leader(key, anchor, x, y, left=False):
        side = -1 if left else 1
        elbow = (x - side * 21, y)
        line([(x, y), elbow, anchor], width=1.25)
        arrow(elbow, anchor)
        symbol(key, x + side * 8, y, 'end' if left else 'start', True)

    def horizontal(key, x1, x2, y, edge1, edge2):
        for x, edge in ((x1, edge1), (x2, edge2)):
            line([(x, edge), (x, y + (6 if edge < y else -6))], _EXT)
        a, b = (x1, y), (x2, y)
        if x2 - x1 < (114 if show_values else 52):
            line([(x1 - 19, y), (x2 + 19, y)])
            arrow((x1 - 20, y), a)
            arrow((x2 + 20, y), b)
            symbol(key, x1 - 25, y, 'end', True)
        else:
            line([a, b])
            arrow(a, b)
            arrow(b, a)
            symbol(key, (x1 + x2) / 2, y, 'middle', True)

    def part(pts):
        polygon(pts, METAL_FILL, METAL_RGB)

    text(22, 24, title or '整瓶全剖', 20, bold=True)
    if not title:
        text(126, 24, shape + '   /   ' + mode, 16, MUTED_RGB)
    line([(579, 24), (601, 24)], METAL_RGB, 5)
    text(610, 24, '金属瓶身', 16, _DIM)
    text(774, 24, 'mm', 16, MUTED_RGB, 'end')
    cx, axis = 373, 126
    scale = min(288 / pole, 49 / crown)
    left, end = cx - pole * scale, cx + pole * scale
    line([(left - 18, axis), (end + 18, axis)], _EXT, 1, True)
    loop = _preview_points(g['chain'])
    for sign in (1, -1):
        part([(cx + z * scale, axis - sign * r * scale) for r, z in loop])
    edge = axis - scale * crown - 3
    horizontal('l1', cx - eq * scale, cx + eq * scale, 55, edge, edge)
    edge = axis + (neck - p['poleFillet']) * scale + 3
    horizontal('L', left, end, 199, edge, edge)
    half = outer * scale
    # A short barrel cannot fit the OD text between the two heads.
    # Break the projection lines at the outside of the thicker taper.
    cramped = eq * scale < 100 and left > 150
    x = left - 24 if cramped else cx
    a, b = (x, axis - half), (x, axis + half)
    line([a, b])
    arrow(a, b)
    arrow(b, a)
    if cramped:
        stop = min(cx + z * scale for r, z in loop if (outer - r) * scale <= 2) - 3
        for _, y in (a, b):
            line([(x - 6, y), (stop, y)], _EXT)
        symbol('D', x - 12, axis - 16, 'end', True)
    elif radius * scale >= 31:
        symbol('D', cx + 12, axis - 16, dimension=True)
    else:
        line([b, (cx, b[1] + 17), (cx + 10, b[1] + 17)])
        symbol('D', cx + 18, b[1] + 17, dimension=True)
    dome = _preview_points([g['dome']])
    r, z = dome[64]
    leader(factor, (cx + z * scale, axis - r * scale), end + 29, 80)
    line([(0, 226), (796, 226)], _RULE, 1.4)

    text(22, 253, '封头与瓶口放大', 20, bold=True)
    text(188, 253, '一体式金属内胆', 16, MUTED_RGB)
    # Retain a short land before the taper, never extending beyond the
    # true barrel. Both sides of the cut and both end fillets are real.
    axis = 629
    scale = min(302 / crown, 451 / (pole - taper))
    start = 347 - .5 * (pole - taper) * scale
    def tr(r, z):
        return (start + (z - taper) * scale, axis - r * scale)
    cut = start - min(68, taper * scale)
    line([(28, axis), (766, axis)], _EXT, 1, True)
    part([(cut, axis - radius * scale)] + [tr(*q) for q in _preview_points(g['end'])] +
         [(start, axis - outer * scale), (cut, axis - outer * scale)])
    horizontal('Lk', start, tr(0, eq)[0], 295, axis - outer * scale - 3, axis - crown * scale - 3)
    x, y = (cut + start) / 2, axis - radius * scale
    leader('t1', (x, y), x + 48, y + 45)
    x, y = tr(*dome[90])
    leader('tk', (x, y), x + 57, y - 42)
    x, y = tr(*_arc_point(g['neck'], .5))
    edge, top = tr(neck, pole)
    leader('Rnf', (x, y), x + 54, min(y - 50, top - 87))
    rim, wet = g['rim'], g['bore']
    tip = _arc_point(rim, .5) if rim['kind'] == 'arc' else rim['B']
    leader('rpf', tr(*tip), edge + 58, top - 40)
    root = _arc_point(wet, .5) if wet['kind'] == 'arc' else wet['A']
    x, y = tr(*root)
    leader('Rbf', (x, y), x - 58, min(y + 21, axis - 16), True)

    # Single-arrow diameter dimensions extend past the axis on the half
    # section. Separate label shelves keep text clear of thin necks.
    for key, x, r, side in (('Di', 612, bore, -1), ('Do', 648, neck, 1)):
        y = axis - r * scale
        line([(edge + 3, y), (x + 7, y)], _EXT)
        line([(x, y), (x, 659), (x + side * 12, 659)])
        arrow((x, 659), (x, y))
        symbol(key, x + side * 19, 659, 'start' if side > 0 else 'end', True)

    # Dimension schedule and a single, aligned strip of design indicators.
    text(816, 26, '尺寸与派生量', 20, bold=True)
    y = 49
    for group, rows in groups:
        polygon([(796, y), (1080, y), (1080, y + 25), (796, y + 25)], _FAINT)
        text(816, y + 12, group, 15, _DIM, bold=True)
        y += 27
        for row in rows:
            key, label = row[:2]
            value, unit = values[key]
            symbol(key, 816, y + 10)
            text(865, y + 10, label, 16, MUTED_RGB)
            if show_values:
                text(1018, y + 10, value, 17, align='end')
                text(1027, y + 10, unit, 14, MUTED_RGB)
            y += 28.5
        y += 2
    line([(796, 0), (796, 690)], _RULE, 1.4)
    line([(0, 690), (1080, 690)], _RULE, 1.4)
    for i, (key, label) in enumerate((('V', '容积'), ('L/D', '长径比'), ('Hd', '封头深度'),
                                      ('Ln', '直颈长'), ('S', '轴向肩厚'), ('Lk', '折边长'))):
        x = 180 * i
        if i:
            line([(x, 704), (x, 746)], _RULE)
        value, unit = values[key]
        text(x + 22, 711, label, 15, MUTED_RGB)
        symbol(key, x + 22, 737)
        if show_values:
            text(x + 159, 737, value + (' ' + unit if unit else ''), 18, align='end', bold=True)


def render_preview_svg(profile, show_values=True, title=None):
    """Standalone SVG. Polygon point lists double as the live morph payload."""
    g = _geometry(profile)
    topology = profile['params']['headType'] + ':' + ','.join(s['kind'] for s in g['chain'])
    sheet = _SvgSheet(topology)
    _draw_sheet(sheet, profile, g, show_values, title)
    return ''.join(sheet.parts) + '</svg>'


def render_preview_png(profile, out=None, width=1280, height=900, show_values=True, title=None):
    """Draw the same sheet with Pillow, without an SVG rasterizer."""
    from PIL import Image
    sheet = _RasterSheet(width, height)
    _draw_sheet(sheet, profile, _geometry(profile), show_values, title)
    image = sheet.image.resize((width, height), Image.LANCZOS)
    if out is None:
        buf = io.BytesIO()
        image.save(buf, format='PNG')
        return {'bytes': buf.getvalue(), 'width': width, 'height': height}
    parent = os.path.dirname(os.path.abspath(out))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    image.save(out, format='PNG')
    return {'path': out, 'bytes': os.path.getsize(out), 'width': width, 'height': height}
