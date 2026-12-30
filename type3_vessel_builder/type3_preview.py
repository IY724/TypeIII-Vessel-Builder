# -*- coding: utf-8 -*-
"""Render the same meridian used by the Abaqus build command."""
import math
import os
from functools import lru_cache
from pathlib import Path

from type3_builder_kernel import (DEFAULT_PARAMS, GUI_PRESET_PARAMS, _dome_inner_pt,
                                 generate_profile, sample_segments)


WIDTH, HEIGHT = 572, 507
INK = '#18384b'
SECONDARY = '#4d6370'
OUTLINE = '#315a72'
METAL = '#dbeaf1'
FOLD = '#f1d2ab'
GUIDE = '#889fac'
NECK = '#a64b23'
SHOULDER = '#087c71'
PANEL = '#f9fbfc'
FRAME = '#d9e3e8'


def field_defaults(head=DEFAULT_PARAMS['headType']):
    """Map profile defaults to the dimension inputs and their alternate readouts."""
    profile = generate_profile(dict(GUI_PRESET_PARAMS, headType=head))
    p, d = profile['params'], profile['derived']
    excluded = ('headType', 'modelName', 'barrelRadius', 'boreRadius', 'neckWallThickness')
    fields = {name: value for name, value in p.items() if name not in excluded}
    fields.update(barrelOuterDiameter=2 * (p['barrelRadius'] + p['linerThickness']),
                  neckInnerDiameter=2 * p['boreRadius'],
                  neckOuterDiameter=2 * d['neckOuterRadius'],
                  neckStraightLength=GUI_PRESET_PARAMS['neckStraightLength'],
                  shoulderThickness=GUI_PRESET_PARAMS['shoulderThickness'])
    return fields


@lru_cache(maxsize=6)
def _font(size, bold=False):
    from PIL import ImageFont
    fonts = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
    try:
        return ImageFont.truetype(str(fonts / ('segoeuib.ttf' if bold else 'segoeui.ttf')), size)
    except OSError:
        return ImageFont.load_default()


def _axes(rect, xlim, ylim):
    left, top, right, bottom = rect
    scale = min((right - left) / (xlim[1] - xlim[0]),
                (bottom - top) / (ylim[1] - ylim[0]))
    center_x, center_y = (left + right) / 2.0, (top + bottom) / 2.0
    mid_x, mid_y = sum(xlim) / 2.0, sum(ylim) / 2.0

    def position(x, y):
        return (center_x + (x - mid_x) * scale,
                center_y - (y - mid_y) * scale)

    return position


def _trace(image, outline, transform, mirror=False, swap=False):
    from PIL import Image, ImageDraw

    # Keep the icon's logical dimensions while smoothing small fillets at high DPI.
    scale = 3
    layer = Image.new('RGBA', (image.width * scale, image.height * scale))
    draw = ImageDraw.Draw(layer)
    for sign in (1, -1) if mirror else (1,):
        positions = (transform(z, sign * r) if swap else transform(sign * r, z)
                     for r, z in outline)
        points = [(round(x * scale), round(y * scale)) for x, y in positions]
        draw.polygon(points, fill=METAL)
        draw.line(points + points[:1], fill=OUTLINE, width=2 * scale, joint='curve')
    smooth = layer.resize(image.size, Image.Resampling.LANCZOS)
    image.paste(smooth, mask=smooth.getchannel('A'))


def _centerline(draw, a, b, s=1):
    span = math.hypot(b[0] - a[0], b[1] - a[1])
    if not span:
        return
    dash = max(2, int(round(4 * s)))
    for start in range(0, int(span), 2 * dash):
        end = min(span, start + dash)
        draw.line([a[0] + (b[0] - a[0]) * start / span,
                   a[1] + (b[1] - a[1]) * start / span,
                   a[0] + (b[0] - a[0]) * end / span,
                   a[1] + (b[1] - a[1]) * end / span], fill=GUIDE)


def _dim(draw, a, b, label, label_at, color=SECONDARY, guides=(), s=1):
    stroke = max(1, int(round(s)))
    for start, end in guides:
        draw.line([start, end], fill=GUIDE, width=stroke)
    draw.line([a, b], fill=color, width=stroke)
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length >= 12 * s:
        ux, uy = dx / length, dy / length
        for (x, y), sign in ((a, 1), (b, -1)):
            tip = (x + sign * ux * 5 * s, y + sign * uy * 5 * s)
            draw.line([(tip[0] - 2 * s * uy, tip[1] + 2 * s * ux), (x, y),
                       (tip[0] + 2 * s * uy, tip[1] - 2 * s * ux)], fill=color,
                      width=stroke)
    else:
        for x, y in (a, b):
            draw.line([(x - 2 * s, y + 2 * s), (x + 2 * s, y - 2 * s)], fill=color,
                      width=stroke)
    draw.text(label_at, label, fill=color, font=_font(max(9, round(12 * s)), True), anchor='mm')


def _leader(draw, start, end, label, color=SECONDARY, s=1):
    draw.line([start, end], fill=color, width=max(1, int(round(s))))
    x, y = start
    dot = 2 * s
    draw.ellipse((x - dot, y - dot, x + dot, y + dot), fill=color)
    direction = 1 if end[0] >= start[0] else -1
    draw.text((end[0] + 3 * s * direction, end[1]), label, fill=color,
              font=_font(max(9, round(11 * s)), True), anchor='lm' if direction > 0 else 'rm')


def render_preview(profile, path, width=WIDTH, height=HEIGHT):
    """Write an annotated profile using the exact dimensions of this build."""
    from PIL import Image, ImageDraw

    sx, sy = width / float(WIDTH), height / float(HEIGHT)
    s = min(sx, sy)
    def X(value):
        return int(round(value * sx))
    def Y(value):
        return int(round(value * sy))
    image = Image.new('RGB', (int(width), int(height)), '#ffffff')
    draw = ImageDraw.Draw(image)
    p, d = profile['params'], profile['derived']
    end, eq, depth = d['poleFace'], d['y_eq'], d['domeDepth']
    inner, outer = p['barrelRadius'], p['barrelRadius'] + p['linerThickness']
    bore, neck = p['boreRadius'], d['neckOuterRadius']
    fold = p['knuckleLength']
    outline = sample_segments(profile['segments'], step=0.9)

    for bounds, title in (((X(9), Y(8), X(562), Y(161)), 'Overall section'),
                          ((X(9), Y(169), X(322), Y(498)), 'Dome and knuckle'),
                          ((X(330), Y(169), X(562), Y(498)), 'Neck and shoulder')):
        draw.rounded_rectangle(bounds, radius=max(2, int(6 * s)), fill=PANEL,
                               outline=FRAME, width=max(1, int(round(s))))
        draw.text((bounds[0] + X(11), bounds[1] + Y(7)), title,
                  font=_font(max(9, round(13 * s)), True), fill=INK)

    whole = _axes((X(40), Y(51), X(531), Y(127)), (-end, end),
                  (-inner - p['knuckleThickness'], inner + p['knuckleThickness']))
    _trace(image, outline, whole, mirror=True, swap=True)
    _centerline(draw, whole(-end, 0), whole(end, 0), s)
    x_left, x_right = whole(-end, 0)[0], whole(end, 0)[0]
    _dim(draw, (x_left, Y(136)), (x_right, Y(136)), 'L', ((x_left + x_right) // 2, Y(149)),
         guides=((whole(-end, -bore), (x_left, Y(138))),
                 (whole(end, -bore), (x_right, Y(138)))), s=s)
    x1, x2 = whole(-eq, 0)[0], whole(eq, 0)[0]
    _dim(draw, (x1, Y(45)), (x2, Y(45)), 'l1', ((x1 + x2) // 2, Y(35)),
         guides=((whole(-eq, inner + p['knuckleThickness']), (x1, Y(43))),
                 (whole(eq, inner + p['knuckleThickness']), (x2, Y(43)))), s=s)
    a, b = whole(0, -outer), whole(0, outer)
    _dim(draw, a, b, 'D', (a[0] + X(11), (a[1] + b[1]) // 2), s=s)

    # Clip the end section and neck zoom to their own plotting area.
    dome_image = Image.new('RGB', (max(1, X(293)), max(1, Y(275))), PANEL)
    dome_draw = ImageDraw.Draw(dome_image)
    dome_bottom = eq - fold - max(8.0, 0.12 * fold)
    dome = _axes((X(39), Y(12), X(249), Y(252)), (0.0, inner + p['knuckleThickness']),
                 (dome_bottom, end))
    _trace(dome_image, outline, dome)
    _centerline(dome_draw, dome(0, dome_bottom), dome(0, end), s)
    dome_draw.polygon([dome(inner, eq - fold), dome(outer, eq - fold),
                       dome(inner + p['knuckleThickness'], eq), dome(inner, eq)],
                      fill=FOLD, outline=OUTLINE, width=max(1, int(round(s))))
    y_lower, y_eq = dome(inner, eq - fold)[1], dome(inner, eq)[1]
    _dim(dome_draw, (X(270), y_lower), (X(270), y_eq), 'Lk', (X(282), (y_lower + y_eq) // 2),
         guides=((dome(outer, eq - fold), (X(272), y_lower)),
                 (dome(inner + p['knuckleThickness'], eq), (X(272), y_eq))), s=s)
    y_l2 = dome(0, eq + depth)[1]
    _dim(dome_draw, (X(22), y_eq), (X(22), y_l2), 'l2', (X(10), (y_eq + y_l2) // 2),
         guides=((dome(0, eq), (X(20), y_eq)), (dome(0, eq + depth), (X(20), y_l2))), s=s)
    wall_y = (dome_bottom + eq - fold) / 2.0
    t1 = dome(inner + p['linerThickness'] / 2.0, wall_y)
    _leader(dome_draw, t1, (max(X(8), t1[0] - X(44)), t1[1] + Y(8)), 't1', s=s)
    middle_z = 0.42 * depth
    r, nr, nz = _dome_inner_pt(p, p['headType'], middle_z)
    thickness = p['knuckleThickness']
    a = dome(r, eq + middle_z)
    b = dome(r + thickness * nr, eq + middle_z + thickness * nz)
    _dim(dome_draw, a, b, 'tk', ((a[0] + b[0]) // 2 + X(14), min(a[1], b[1]) - Y(9)), s=s)
    image.paste(dome_image, (X(15), Y(204)))

    zoom_image = Image.new('RGB', (max(1, X(220)), max(1, Y(285))), PANEL)
    zoom_draw = ImageDraw.Draw(zoom_image)
    shoulder_a, shoulder_b = d['shoulderSection']
    neck_a, neck_b = d['outerNeckSection']
    view_r = max(neck * 1.25, d['filletTangency'][0] * 1.12)
    view_low = shoulder_a[1] - max(neck * 0.26, 0.18 * (end - shoulder_a[1]))
    zoom = _axes((X(9), Y(68), X(175), Y(267)), (-view_r, view_r), (view_low, end))
    _trace(zoom_image, outline, zoom, mirror=True)
    _centerline(zoom_draw, zoom(0, view_low), zoom(0, end), s)
    neck_measurement = (neck_a[1] + neck_b[1]) / 2.0
    for radius, line_y, name in ((neck, Y(21), 'Do'), (bore, Y(42), 'Di')):
        left, right = zoom(-radius, neck_measurement), zoom(radius, neck_measurement)
        _dim(zoom_draw, (left[0], line_y), (right[0], line_y), name,
             ((left[0] + right[0]) // 2, line_y - Y(8)),
             guides=((left, (left[0], line_y)), (right, (right[0], line_y))), s=s)
    neck_start, neck_end = zoom(*neck_a), zoom(*neck_b)
    zoom_draw.line([neck_start, neck_end], fill=NECK, width=max(1, int(round(3 * s))))
    for start, stop, name, x, color in (
            (neck_start, neck_end, 'Ln', X(186), NECK),
            (zoom(*shoulder_a), zoom(*shoulder_b), 'S', X(186), SHOULDER)):
        _dim(zoom_draw, (x, start[1]), (x, stop[1]), name,
             (x + X(15), (start[1] + stop[1]) // 2), color,
             guides=((start, (x + X(2), start[1])), (stop, (x + X(2), stop[1]))), s=s)
    circle = d['filletCenter']
    contact = d['filletTangency']
    angle = math.atan2(contact[1] - circle[1], contact[0] - circle[0])
    middle_angle = (angle - math.pi) / 2.0
    radius = p['neckFillet']
    fillet_pos = zoom(circle[0] + radius * math.cos(middle_angle),
                      circle[1] + radius * math.sin(middle_angle))
    _leader(zoom_draw, fillet_pos, (max(X(7), fillet_pos[0] - X(59)), fillet_pos[1] + Y(14)),
            'Rnf', s=s)
    if p['poleFillet']:
        tip = zoom(neck - p['poleFillet'] * (1.0 - math.sqrt(0.5)),
                   end - p['poleFillet'] * (1.0 - math.sqrt(0.5)))
        _leader(zoom_draw, tip, (max(X(7), tip[0] - X(41)), tip[1] - Y(12)), 'Rp', s=s)
    if d['boreFilletTangency']:
        entry = zoom(*d['boreFilletTangency'])
        _leader(zoom_draw, entry, (max(X(7), entry[0] - X(50)), entry[1] + Y(17)), 'Rb', s=s)
    image.paste(zoom_image, (X(336), Y(205)))
    image.save(path, format='PNG')
