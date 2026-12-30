# -*- coding: utf-8 -*-
"""R12 drafting primitives. Model geometry stays in mm on GEOM_* at 1:1.

The two standalone builders ship this module under different names to avoid
Abaqus plug-in name collisions. Layout coordinates are multiples of text
height. Detail geometry is a uniform projection onto separate DETAIL_* layers.
"""
import math

DIM, TABLE, FRAME, TITLE = 'DIM', 'TABLE', 'FRAME', 'TITLE'
EXTRA_LAYERS = (('DETAIL_AXIS', 1), (FRAME, 8), (TITLE, 7))


def fmt(v):
    return ('%.3f' % v).rstrip('0').rstrip('.') or '0'


def scale_for(limit):
    """Choose a readable marked scale without fitting the two axes separately."""
    exp = math.floor(math.log10(limit))
    return max(s * 10.0**exp for s in (1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8)
               if s * 10.0**exp <= limit + 1.e-10)


def spaced(levels, bottom, top, separation=3.15):
    """Keep labels ordered bottom-to-top without stacking text on close radii."""
    step = min(separation, (top - bottom) / max(1, len(levels) - 1))
    ys = []
    for i, value in enumerate(levels):
        low = ys[-1] + step if i else bottom
        high = top - (len(levels) - 1 - i) * step
        ys.append(min(high, max(low, value)))
    return ys


class Sheet:
    def __init__(self, writer, profile, radius, family):
        self.w = writer
        p, d = profile['params'], profile['derived']
        self.u = max(float(p['overallLength']) / 128., radius / 18.)
        self.pole = pole = d['poleFace'] / self.u
        self.eq = d['y_eq'] / self.u
        self.r = r = radius / self.u
        self.div = -r - 8.
        self.axis = self.div - 44.
        self.bottom = self.div - 51.
        self.top = r + 12.
        self.w.sheet_unit = self.u
        self.w.bounds = (-76.5*self.u, (self.bottom - 2.5)*self.u,
                         76.5*self.u, (self.top + 2.5)*self.u)
        self.box(-74, self.bottom, 74, self.top)
        self.line(FRAME, (-74, self.div), (74, self.div))
        self.line(FRAME, (-74, r+6.7), (74, r+6.7))
        self.line(FRAME, (18, self.bottom), (18, self.div))
        mode = ('3D  /  ' + fmt(p['sectorAngle']) + '%%d SECTOR'
                if p.get('modelDim') == '3D' else '2D  /  AXISYMMETRIC')
        head = {'isotensoid': 'ISOTENSOID', 'hemispherical': 'HEMISPHERICAL'}.get(
            p.get('headType'), 'ELLIPSOIDAL')
        self.text(-71.6, r+9.4, family, size=1.63, layer=TITLE)
        self.text(71.6, r+9.4, head+'    /    '+mode+'    /    1:1    /    mm',
                  'right', 1.06, TITLE)
        self.line('CENTER', (-pole-3., 0.), (pole+3., 0.))

    def xy(self, pt):
        return pt[0]*self.u, pt[1]*self.u

    def line(self, layer, a, b):
        if math.dist(a, b) > 1.e-8:
            self.w.line(layer, *self.xy(a), *self.xy(b))

    def text(self, x, y, value, align='left', size=1.1, layer=DIM):
        self.w.text(layer, x*self.u, (y - size*.5)*self.u, size*self.u, value, align)

    def box(self, x0, y0, x1, y1):
        points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        for a, b in zip(points, points[1:]):
            self.line(FRAME, a, b)

    def arrow(self, tip, back, maximum=1.14):
        x, y = tip
        dx, dy = back[0] - x, back[1] - y
        length = math.hypot(dx, dy)
        if length < 1.e-6:
            return
        k = min(.74, maximum/length)
        dx, dy = dx*k, dy*k
        a, b = (x+dx-.16*dy, y+dy+.16*dx), (x+dx+.16*dy, y+dy-.16*dx)
        # R12 SOLID with a repeated third corner is a filled triangle.
        rows = ['0', 'SOLID', '8', DIM]
        for i, pt in enumerate((tip, a, b, b)):
            xc, yc = self.xy(pt)
            rows.extend((str(10+i), self.w._n(xc), str(20+i), self.w._n(yc)))
        self.w.ent.extend(rows)

    def leader(self, anchor, shelf, label, side):
        """A single inclined leg and an aligned horizontal landing."""
        x, y = shelf
        elbow = (x - side * 1.9, y)
        self.line(DIM, anchor, elbow)
        self.line(DIM, elbow, shelf)
        self.arrow(anchor, elbow)
        self.text(x + side*.62, y, label, 'left' if side > 0 else 'right')

    def horizontal(self, a, b, y, label, outside=0):
        (x0, y0), (x1, y1) = sorted((a, b))
        for x, edge in ((x0, y0), (x1, y1)):
            sign = 1 if y > edge else -1
            if abs(y - edge) > .42:
                self.line(DIM, (x, edge + sign*.36), (x, y + sign*.65))
        if not outside and x1-x0 < max(7.5, 1.05*len(label)+3):
            outside = 1
        start, end = (x0, y), (x1, y)
        if outside:
            low, high = (x0-2.15, y), (x1+2.15, y)
            self.line(DIM, low, high)
            self.arrow(start, low)
            self.arrow(end, high)
            self.text(x1+2.82 if outside > 0 else x0-2.82, y, label,
                      'left' if outside > 0 else 'right')
        else:
            self.line(DIM, start, end)
            self.arrow(start, end)
            self.arrow(end, start)
            self.text(.5*(x0+x1), y+1.16, label, 'center')

    def main(self, p, lip_r, diameter=False, dome=None):
        """Main section: lengths outside; radial and wall sizes inside the barrel."""
        radius = p['barrelRadius']/self.u
        od = radius+p['linerThickness']/self.u
        eq, pole = self.eq, self.pole
        self.horizontal((-eq, self.r), (eq, self.r), self.r+3.3,
                        'l1  '+fmt(p['barrelLength']))
        self.horizontal((-pole, -lip_r/self.u), (pole, -lip_r/self.u),
                        -self.r-4.7, 'L  '+fmt(p['overallLength']))
        x = -min(.54*eq, 32.)
        lo, hi = (-od, od) if diameter else (0., radius)
        self.line(DIM, (x, lo), (x, hi))
        self.arrow((x, lo), (x, hi))
        self.arrow((x, hi), (x, lo))
        label = ('D  %%c'+fmt(2*(p['barrelRadius']+p['linerThickness'])) if diameter
                 else 'R  '+fmt(p['barrelRadius']))
        self.text(x+1.08, .48*hi, label)
        self.leader((.22*eq, radius), (.22*eq-5.5, .55*radius),
                    't1  '+fmt(p['linerThickness']), -1)
        if dome is not None:
            r, z = dome
            factor = ('alpha0  '+fmt(p['alpha0Deg'])+'%%d' if p.get('headType') == 'isotensoid'
                      else 'k  '+fmt(1 if p.get('headType') == 'hemispherical' else p['ellipRatio']))
            self.leader((z/self.u, r/self.u), (min(62., z/self.u+5.4), self.r+2.4),
                        factor, 1)

    def detail(self, caption, scale, left, right):
        self.text(-71.6, self.div-3, caption+'    /    '+fmt(scale)+':1', size=1.27, layer=TITLE)
        self.line('DETAIL_AXIS', (left, self.axis), (right, self.axis))

    def table(self, rows):
        # One aligned row per parameter. The group rules separate sections
        # without turning the schedule into a dense grid of boxes.
        self.text(20.4, self.div - 2.8, 'DIMENSIONS', size=1.35, layer=TITLE)
        self.text(71.6, self.div - 2.8, 'mm  /  deg  /  L', 'right', 1., TITLE)
        top = self.div - 5.1
        self.line(FRAME, (18., top), (74., top))
        dy = (top - self.bottom - 1.65) / len(rows)
        for index, (symbol, description, value, unit, rule) in enumerate(rows):
            y = top - (index+.5)*dy - .55
            if index and rule:
                self.line(FRAME, (20., y+.5*dy), (72., y+.5*dy))
            self.text(20.45, y, symbol, size=1.02, layer=TABLE)
            self.text(29.4, y, description, size=1., layer=TITLE)
            self.text(65.5, y, fmt(value), 'right', 1.06, TABLE)
            if unit:
                self.text(67., y, unit, size=.9, layer=TABLE)

    def project(self, segments, layer, tr, scale, arc_data):
        """Use the same exact lines/arcs as the 1:1 section, projected uniformly."""
        for seg in segments:
            if seg['kind'] == 'line':
                self.line(layer, tr(*seg['A']), tr(*seg['B']))
            elif seg['kind'] == 'arc':
                _, _, r, start, end = arc_data(seg, 1)
                self.w.arc(layer, *self.xy(tr(*seg['center'])), scale*r, start, end)
            elif seg['kind'] == 'poly':
                self.w.poly(layer, [self.xy(tr(*q)) for q in seg['points']], closed=False)
