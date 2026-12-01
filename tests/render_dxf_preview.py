# -*- coding: utf-8 -*-
"""DXF 预览渲染：把 write_profile_dxf 的产物画成 PNG 供目检（系统 Python）。

运行：python -I tests/render_dxf_preview.py <dxf路径> [输出PNG路径]
仅解析 LINE/POLYLINE/VERTEX/TEXT（本内核 DXF 只用这些实体），按图层着色。
"""
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

LAYER_COLOR = {'GEOM': ('#26476e', 1.6),
               'DIM': ('#1a56a0', 0.7),
               'CENTER': ('#c03030', 0.8)}


def main():
    dxf = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(dxf)[0] + '_preview.png'

    with open(dxf, 'r', newline='') as fh:
        toks = fh.read().replace('\r\n', '\n').split('\n')
    pairs = [(toks[i].strip(), toks[i + 1]) for i in range(0, len(toks) - 1, 2)]

    ents = []
    for code, val in pairs:
        if code == '0':
            ents.append((val.strip(), {}, []))
        elif ents:
            ents[-1][1].setdefault(code, []).append(val)

    fig, ax = plt.subplots(figsize=(16.0, 6.0), dpi=120)
    for name, d, _v in ents:
        layer = d.get('8', ['GEOM'])[0]
        color, lw = LAYER_COLOR.get(layer, ('#888888', 0.7))
        if name == 'LINE':
            ax.plot([float(d['10'][0]), float(d['11'][0])],
                    [float(d['20'][0]), float(d['21'][0])],
                    color=color, lw=lw, solid_capstyle='butt')
        elif name == 'POLYLINE':
            pts = []
            collecting = False
            for n2, d2, _ in ents:
                if n2 == 'POLYLINE' and d2 is d:
                    collecting = True
                    continue
                if collecting and n2 == 'VERTEX':
                    pts.append((float(d2['10'][0]), float(d2['20'][0])))
                elif collecting and n2 == 'SEQEND':
                    break
            if pts:
                pts.append(pts[0])
                ax.plot([q[0] for q in pts], [q[1] for q in pts],
                        color=color, lw=lw)
        elif name == 'TEXT':
            s = d.get('1', [''])[0]
            if not s:
                continue
            h = float(d['40'][0])
            if d.get('72', ['0'])[0] == '1':
                x, y = float(d['11'][0]), float(d['21'][0])
            else:
                x, y = float(d['10'][0]), float(d['20'][0])
            ax.text(x, y, s, fontsize=max(4.5, h * 0.85), color=color,
                    ha='center' if d.get('72', ['0'])[0] == '1' else 'left',
                    va='baseline')

    ax.set_aspect('equal')
    ax.axis('off')
    fig.tight_layout()
    fig.savefig(out, facecolor='white')
    print('wrote %s' % out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
