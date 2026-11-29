# -*- coding: utf-8 -*-
# ============================================================================
#  Type-III Vessel Builder
#  created by IY,China University of Petroleum (East China)
#  禁止商用 / Non-commercial use only
#  禁止商用：本软件仅供学习与研究使用，未经作者书面许可不得用于任何商业用途。
#  Non-commercial use only. Unauthorized commercial use is prohibited.
# ============================================================================

"""Type-III 储氢气瓶几何生成内核（纯 Python，无 Abaqus 依赖；build_vessel 在 CAE 内调用）。

与 Type-IV 插件（type4_builder_kernel）同一套段定义 schema（line / arc / poly，
坐标 (半径 r, 轴向 y)，y_eq = 筒身-封头切点高度），但拓扑不同：Ⅲ 型瓶为全金属
结构，boss 与内胆是一体件，因此 generate_profile 只输出 **一条闭合子午线回路**，
建模后是单个 Part（Vessel），无粘结界面、无布尔合并。

几何分解（文献 张宜凯《车载复合材料储氢气瓶优化设计与失效模式研究》Ⅲ型瓶，
图 2.5：筒身外径 373、筒体长 1120、总长 1520、瓶口半径 37、边界段长 100）：
- 内表面（承压面，光滑）：筒身内半径 R_in 直段 → 封头内曲线（随 headType 变化）
  → 极孔 r0 处翻入孔壁（孔壁与封头极帽近正交，折角处带 R_bf 过渡圆角
  ——boreFillet，与孔壁直线和内曲线双相切，圆心在孔壁偏置线上；0 = 直角）。
- 封头内曲线（r 从 R_in 降到 r0）：
    hemispherical   r(z)=sqrt(R_in²−z²)（k=1 特例）
    semiellipsoidal r(z)=R_in·sqrt(1−(z/b)²), b=R_in/k（椭球比 k，默认 2）
    isotensoid      等张力 ODE 数值积分（网架理论等张力条件 + 测地线 Clairaut）：
                    sinα = r_cl/R_in·…, r_cl = R_in·sinα0,
                    r''(z) = −(1+r'²)(2−tan²α)/r；轨迹到达极孔需 r0 ≥ r_min，
                    r_min 有闭式解（ODE 首次积分）：
                    r_min = (R/2)·(sqrt(1+4·r_cl²/(R²−r_cl²)) − 1)。
- 壁厚（法向度量，垂直于封头曲面；外曲线由内曲线沿外法线偏置 t_k 生成）：
    封头段    恒厚 t_k（= 折边厚度 = 最大边界段厚度，文献默认 10 mm）
    折边段    自赤道向筒身侧延伸 L_k，厚度线性渐变 t_k → t1（非均匀渐变过渡，
              文献"边界区域的厚度自封头段开始逐渐减小到筒身段，可看作线性"）
    筒身段    恒厚 t1（文献默认 6 mm）
  注：L_k 位于筒身侧——椭球比 2 时封头深度 b=R/k≈90 < L_k=100，渐变段不可能
  完整放在封头侧，与文献图 2.5(a) 中 100 mm 标注于筒身端部一致。
- 颈部（一体 boss）：孔 r0、颈外半径 r_n=r0+t4、颈圆角 R_nf（数值求切，与
  Type-IV 同法：圆心 (r_n+R_nf, y_c)，与封头外曲线相切并相切于颈壁竖直线，
  取最大 y_c 解并校验无回钩）、极孔端面（r0→r_n，位于 y=±L/2；两端面两角
  带 r_pf 圆角——poleFillet，与孔壁/颈壁相切，0 = 直角保持图 2.5(a) 示意画法）。

build_vessel(**kw)：Abaqus CAE 入口（GUI 关键字直通），建单个 Part「Vessel」。
modelDim='2D'（默认）为二维轴对称 Part（BaseShell，忽略扇区角）；'3D' 为三维
实体（sectorAngle 扇区/整周旋转）。单回路、不与回转轴相交（r ≥ r0 > 0），
2D 得 1 个面、3D 得 1 个 cell。

export_cad(**kw)：独立 CAD 导出入口（与建模对话框无关）——按实际输入角度
revolveAngle 旋转实体导出 STEP（需 Abaqus），同时输出全剖面 DXF 草图
（纯 Python，无需 Abaqus）。build_vessel / export_cad 成功后均落盘
<modelName>_params.json 参数记录，保证"GUI 建模那次"与后续 CAD 导出参数同源。
"""
import json
import math
import os
import time

# 注意：不要在模块层 import abaqus——系统 Python 里若装有 abqpy 风格的 abaqus
# 垫片包，导入即会拉起 abaqus cae。Abaqus 模块在 build_vessel() 内懒加载。

# --------------------------------------------------------------------------
# 默认参数（预置 = 文献Ⅲ型瓶 图 2.5 尺寸 + 最优边界段厚度 10 mm）
DEFAULT_PARAMS = {
    'modelName': 'TypeIII_Vessel',
    'overallLength': 1520.0,        # 整瓶总长 L（两端极孔端面间距）
    'sectorAngle': 10.0,            # 扇区角（360 = 整周，仅 3D）
    'barrelRadius': 180.5,          # 筒身内半径 R_in（外径 373 − 2×6）
    'barrelLength': 1120.0,         # 筒身段长度 l1（含两端折边段）
    'linerThickness': 6.0,          # 筒身段壁厚 t1
    'headType': 'semiellipsoidal',  # hemispherical | semiellipsoidal | isotensoid
    'ellipRatio': 1.2,              # 椭球比 k（a/b）；1.2 复现文献图 2.5(a) 比例
                                    # （深封头+短瓶口；文字"默认2"与图不自洽）
    'alpha0Deg': 5.0,               # isotensoid：赤道缠绕角（deg）
    'knuckleThickness': 10.0,       # t_k 折边厚度 = 封头段恒厚（最大边界段厚度）
    'knuckleLength': 100.0,         # L_k 折边长度（自赤道向筒身侧渐变段）
    'boreRadius': 22.0,             # r0 极孔半径（内径 Φ44，薄壁颈，对齐文献图 3.9）
    'neckWallThickness': 15.0,      # t4 颈壁厚（r_n = r0 + t4 = 37，瓶口外径 Φ74）
    'neckFillet': 28.0,             # R_nf 颈-封头宽肩圆角（对齐图 3.9 过渡形态与
                                    # 四型瓶 R_so=30/R_si=28 量级；圆弧凸出恒厚
                                    # 偏置曲线形成连续增厚楔，缓解过渡区应力集中）
    'poleFillet': 0.0,              # r_pf 瓶口端面两角圆角（孔口侧与口缘侧，两端对称）。
                                    # 默认 0 = 直角（用户 2026-11-29 看 DXF 图纸后定稿，
                                    # 对齐图 2.5(a) 瓶口直角画法）；需要时填正值，须小于
                                    # (Do − Di)/4
    'boreFillet': 5.0,              # R_bf 孔口-封头内曲线过渡圆角（孔壁与内曲线近正交
                                    # 折角处，两端对称；经验值，无文献出处——对齐四型瓶
                                    # 同位置参数 R_bf 的命名与作用；0 = 直角，保持
                                    # derived['boreCornerDeg'] 记录的设计折角）
}
HEAD_TYPES = ('hemispherical', 'semiellipsoidal', 'isotensoid')
GUI_PRESET_PARAMS = {
    'neckStraightLength': 23.0,
    'shoulderThickness': 32.0,
    'knuckleThickness': 12.0,
}

# 可选设计输入。轮廓和参数记录始终使用 DEFAULT_PARAMS 中的等效几何参数。
DESIGN_INPUTS = ('barrelOuterDiameter', 'neckInnerDiameter', 'neckOuterDiameter',
                 'neckStraightLength', 'shoulderThickness')
PROFILE_INPUTS = frozenset(DEFAULT_PARAMS).union(DESIGN_INPUTS)

REFERENCE_VOLUME = 12336443.810140224  # mm^3，默认参数 k=1.2 半椭球预置（Pappus；法向恒厚壁，
                                # + R_nf=28 宽肩圆角 + 连续切点精化 + R_bf=5 孔口圆角，
                                # r_pf=0 瓶口直角；2026-11-29 r_pf 默认 3→0 后自
                                # 12334994.0 更新）

# ---- 尺寸协调性诊断阈值（advisory：只产生 warnings 提示，不拦截建模） ----
# 归因分两类，提示信息中必须区分，不得把经验阈值说成文献结论：
# 【经验提示阈值】本插件工程约定，无文献出处，可配置（运行期改写本表即可）：
#   minWall=2.0          壁厚绝对下限提示（mm）
#   taperSlopeMax=0.15   折边渐变坡度提示阈
#   neckStraightMax=100  颈直段上限提示（mm）
# 【文献参考值】仅描述文献预置参考模型（张宜凯，车载复合材料储氢气瓶优化设计
#   与失效模式研究），作为比较基准，不是通用限值：
#   t1=6 mm              文献 Barlow 计算 6.48 圆整（p26）——minWall 提示中给出此参考
#   t_k∈[6,14] mm@t1=6   文献优化范围（p52）→ tkRatioMax=14.0/6.0（精确表达式，
#                        舍入值 2.33 会在 tk=14 边界自误报）是与该参考模型的
#                        比较量，非通用上限
#   坡度 4/100=0.04      文献参考模型值（p21）——taperSlopeMax 的比较参考
#   瓶口 stub≈40 mm      文献图 2.5(a) 像素实测——neckStraightMax 的比较参考
# 几何合法的极端参数保持可用于研究。
DIAG_THRESHOLDS = {
    'minWall': 2.0,          # 经验提示阈值（可配置）
    'tkRatioMax': 14.0 / 6.0,  # 与文献参考模型的比较量（t_k∈[6,14] @ t1=6）。
                               # 用精确表达式而非舍入值 2.33：否则 tk=14（比
                               # 值 14/6=2.333…）会被舍入阈值误判为超限，
                               # 出现"2.33 高于 2.33"的边界误报
    'taperSlopeMax': 0.15,   # 经验提示阈值（可配置）；文献参考模型坡度 0.04
    'neckStraightMin': 20.0, # 经验提示阈值（可配置）
    'neckStraightMax': 100.0,# 经验提示阈值（可配置）；文献参考 stub≈40 mm
}


class ProfileError(ValueError):
    """参数无法生成合法几何。"""


# --------------------------------------------------------------------------
# 封头曲线
# --------------------------------------------------------------------------

_ISO_CACHE = {}


def iso_min_radius(R, alpha0_deg):
    """等张力轨迹回折半径的闭式解（ODE 首次积分）。

    r''=−(1+r'²)(2−tan²α)/r 与 tan²α=r_cl²/(r²−r_cl²) 联立消去 z：
    cosφ = (r³/√(r²−r_cl²))·(√(R²−r_cl²)/R³)，φ=atan(r')；回折处 φ=0：
    r_min⁶/(r_min²−r_cl²) = R⁶/(R²−r_cl²)，非平凡根
    r_min = (R/2)·(sqrt(1 + 4·r_cl²/(R²−r_cl²)) − 1) ≈ r_cl。
    """
    s2 = math.sin(math.radians(alpha0_deg)) ** 2
    rcl2 = R * R * s2
    u = (R * R / 2.0) * (-1.0 + math.sqrt(1.0 + 4.0 * rcl2 / (R * R - rcl2)))
    return math.sqrt(u)


def _iso_trajectory(R, alpha0_deg, r_stop):
    """等张力子午线 RK4 轨迹 [(r,z,r')]：从赤道 (R,0) 积分到 r ≤ r_stop。

    网架理论等张力条件 + 测地线（Clairaut）：sinα = r_cl/r,
    r_cl = R·sinα0；R₂/R₁ = 2 − tan²α → r''(z) = −(1+r'²)(2−tan²α)/r。
    赤道附近 r_cl 消失于大 r（tan²α→0），下降段与 α0 无关（普适曲线），
    α0 只影响极孔端收口；r0 ≥ iso_min_radius 时必然在有限 z 处穿越 r_stop。
    """
    key = (round(R, 6), round(alpha0_deg, 6), round(r_stop, 6))
    if key in _ISO_CACHE:
        return _ISO_CACHE[key]
    alpha0 = math.radians(alpha0_deg)
    r_cl = R * math.sin(alpha0)
    dz = 0.25
    z_cap = 2.0 * R

    def accel(r, rp):
        tan2a = r_cl * r_cl / max(r * r - r_cl * r_cl, 1e-9)
        return -(1.0 + rp * rp) * (2.0 - tan2a) / r

    r, rp, z = R, 0.0, 0.0
    pts = [(r, z, rp)]
    crossed = r <= r_stop
    for _ in range(int(z_cap / dz)):
        h = dz
        k1r, k1p = rp, accel(r, rp)
        k2r, k2p = rp + 0.5 * h * k1p, accel(r + 0.5 * h * k1r, rp + 0.5 * h * k1p)
        k3r, k3p = rp + 0.5 * h * k2p, accel(r + 0.5 * h * k2r, rp + 0.5 * h * k2p)
        k4r, k4p = rp + h * k3p, accel(r + h * k3r, rp + h * k3p)
        r_new = r + h / 6.0 * (k1r + 2 * k2r + 2 * k3r + k4r)
        rp = rp + h / 6.0 * (k1p + 2 * k2p + 2 * k3p + k4p)
        z += h
        r = r_new
        pts.append((r, z, rp))
        if r <= r_stop:
            crossed = True
            break
    _ISO_CACHE[key] = (r_cl, pts, crossed)
    return r_cl, pts, crossed


def _dome_pts_parametric(R_in, b, r0, n=240):
    """椭球封头（b=R_in 即半球）按参数角均匀采样 [(r, z, n_r, n_z)]。

    r = R_in·cos t，z = b·sin t，t ∈ [0, acos(r0/R_in)]——末点精确落在极孔 r0。
    近赤道弧长均匀（ds≈b·dt，k=1.2 时弦长约 2 mm），样条端部切向逼近竖直方向：
    旧的均匀 r 采样（Δr≈1.3 mm）在近平顶段对应 Δz≈18 mm，样条端部切向偏离
    竖直 2°~4°，是与筒身内圆连接处实测折角的主要来源。
    """
    t_end = math.acos(max(-1.0, min(r0 / R_in, 1.0)))
    out = []
    for k in range(n + 1):
        t = t_end * k / float(n)
        r = R_in * math.cos(t)
        z = b * math.sin(t)
        nr, nz = r / (R_in * R_in), z / (b * b)   # 椭圆外法线 ∝ (r/R², z/b²)
        L = math.hypot(nr, nz)
        out.append((r, z, nr / L, nz / L))
    return out


def _inner_dome_pts(head_type, params):
    """封头内曲线采样 [(r, z, n_r, n_z)]：z 相对赤道，r 从 R_in 递减到 r0，
    (n_r, n_z) 为指向壁侧（+r/+z）的单位外法线（精确解析，供等壁厚偏置）。"""
    R_in = params['barrelRadius']
    r0 = params['boreRadius']
    if head_type == 'hemispherical':
        # 球面法线过球心：N = (r, z)/R —— 椭圆公式 b=R_in 的特例，统一采样路径
        return _dome_pts_parametric(R_in, R_in, r0)
    if head_type == 'semiellipsoidal':
        b = R_in / float(params['ellipRatio'])
        return _dome_pts_parametric(R_in, b, r0)
    if head_type == 'isotensoid':
        r_cl, pts, crossed = _iso_trajectory(R_in, params['alpha0Deg'], r0)
        if not crossed:
            raise ProfileError(
                'isotensoid: α0=%.2f° 的测地线轨迹无法到达极孔 r0=%.2f'
                '（轨迹回折半径 r_min=%.2f > r0）；请减小 α0 或增大极孔半径 r0'
                % (params['alpha0Deg'], r0, iso_min_radius(R_in, params['alpha0Deg'])))
        out = []
        for (r, z, rp) in pts:
            if r <= r0 + 1e-9:
                break
            L = math.hypot(1.0, rp)
            out.append((r, z, 1.0 / L, -rp / L))
        # 末段线性插值，使曲线精确终止于 r0（否则样条与孔壁之间出现缝隙）
        (ra, za, pa), (rb, zb, pb) = pts[len(out) - 1], pts[len(out)]
        t = (ra - r0) / max(ra - rb, 1e-12)
        rp_i = pa + t * (pb - pa)
        L = math.hypot(1.0, rp_i)
        out.append((r0, za + t * (zb - za), 1.0 / L, -rp_i / L))
        return out
    raise ProfileError('headType 必须是 %s，得到 %r' % (HEAD_TYPES, head_type))


# --------------------------------------------------------------------------
# 参数校验
# --------------------------------------------------------------------------

def _validate(p, design):
    R_in = p['barrelRadius']
    R_out = R_in + p['linerThickness']
    t_k = p['knuckleThickness']
    L_k = p['knuckleLength']
    r0 = p['boreRadius']
    r_n = r0 + p['neckWallThickness']
    R_nf = p['neckFillet']
    y_eq = p['barrelLength'] / 2.0
    H = p['overallLength'] / 2.0 - y_eq          # 极孔端面局部高度（相对切点）

    if p['headType'] not in HEAD_TYPES:
        raise ProfileError('headType 必须是 %s，得到 %r' % (HEAD_TYPES, p['headType']))
    for name, v in (('barrelRadius', R_in), ('linerThickness', p['linerThickness']),
                    ('barrelLength', p['barrelLength']), ('overallLength', p['overallLength']),
                    ('sectorAngle', p['sectorAngle']), ('ellipRatio', p['ellipRatio']),
                    ('alpha0Deg', p['alpha0Deg'])):
        if v <= 0:
            raise ProfileError('%s 必须为正，得到 %g' % (name, v))
    if p['sectorAngle'] > 360.0:
        raise ProfileError('sectorAngle ≤ 360，得到 %g' % p['sectorAngle'])
    if not (0 < r0 < r_n < R_in < R_out):
        raise ProfileError('半径须满足 0 < r0 < r_n(=r0+t4) < R_in < R_out，'
                           '当前 r0=%.2f r_n=%.2f R_in=%.2f' % (r0, r_n, R_in))
    if t_k < p['linerThickness']:
        raise ProfileError('折边厚度 t_k=%.2f 须不小于筒身壁厚 t1=%.2f（封头不薄于筒身）'
                           % (t_k, p['linerThickness']))
    if L_k < 5.0:
        raise ProfileError('折边长度 L_k=%.2f 过小（≥5）' % L_k)
    if L_k > y_eq - 5.0:
        raise ProfileError('折边长度 L_k=%.2f 超出半筒身 y_eq=%.2f（须 ≤ y_eq−5）' % (L_k, y_eq))
    if 'neckStraightLength' not in design and H < 10.0:
        raise ProfileError('极孔端面到切点的局部高度 H=%.2f 过小（须 ≥10）' % H)
    if 'shoulderThickness' not in design and R_nf <= 0.0:
        raise ProfileError('颈圆角 R_nf 须为正，得到 %g' % R_nf)
    r_pf = p['poleFillet']
    if r_pf < 0.0:
        raise ProfileError('poleFillet 必须 ≥ 0（0 = 端面直角），得到 %g' % r_pf)
    if r_pf > 0.0 and 2.0 * r_pf >= r_n - r0:
        raise ProfileError('瓶口端面圆角 r_pf=%.2f 过大：两侧圆角切点合计 2·r_pf 须小于'
                           '端面宽度 r_n−r0=%.2f' % (r_pf, r_n - r0))
    if p['boreFillet'] < 0.0:
        raise ProfileError('boreFillet 必须 ≥ 0（0 = 孔口直角），得到 %g' % p['boreFillet'])
    if head_type_isotensoid(p):
        alpha0 = float(p['alpha0Deg'])
        if not (0 < alpha0 < 54.74):
            raise ProfileError('isotensoid 要求 0 < α0 < 54.74°（等张力可达域），得到 %.2f°' % alpha0)
        r_min = iso_min_radius(R_in, alpha0)
        if r0 < r_min + 0.2:
            raise ProfileError('isotensoid: α0=%.2f° 使轨迹回折半径 r_min=%.2f，无法到达极孔 '
                               'r0=%.2f；请减小 α0 或增大 r0' % (alpha0, r_min, r0))
    return dict(R_in=R_in, R_out=R_out, r_n=r_n, H=H, y_eq=y_eq, t_k=t_k, L_k=L_k,
                r0=r0, R_nf=R_nf)


def head_type_isotensoid(p):
    return str(p['headType']) == 'isotensoid'


# --------------------------------------------------------------------------
# 肩颈几何。z 是以封头赤道为零点的轴向坐标。
# --------------------------------------------------------------------------

def _closest_on_polyline(points, center):
    """在连续线段上投影，返回最近点和距离。"""
    closest, smallest = None, math.inf
    for a, b in zip(points, points[1:]):
        dx, dz = b[0] - a[0], b[1] - a[1]
        length_sq = dx * dx + dz * dz
        if length_sq == 0.0:
            continue
        t = ((center[0] - a[0]) * dx + (center[1] - a[1]) * dz) / length_sq
        t = max(0.0, min(1.0, t))
        point = (a[0] + t * dx, a[1] + t * dz)
        distance = math.hypot(point[0] - center[0], point[1] - center[1])
        if distance < smallest:
            closest, smallest = point, distance
    return closest, smallest


def _round_bore(points, r0, radius):
    """截断内封头于孔内圆角切点，返回内曲线、孔壁切点高度和半径残差。"""
    z_pole = points[-1][1]
    if not radius:
        return points, z_pole, None
    center_r = r0 + radius
    offsets = [q[0] + radius * q[2] - center_r for q in points]
    for i, (before, after) in enumerate(zip(offsets, offsets[1:])):
        if before >= 0.0 > after:
            break
    else:
        raise ProfileError('孔口圆角 R_bf=%.2f 无法与封头内曲线相切，请减小 R_bf' % radius)

    t = before / (before - after)
    a, b = points[i:i + 2]
    r, z, nr, nz = (x + t * (y - x) for x, y in zip(a, b))
    norm = math.hypot(nr, nz)
    z_bore = z + radius * nz / norm
    if z_bore <= z_pole:
        raise ProfileError('孔口圆角 R_bf=%.2f 的切点高度须高于原孔口，请调整 R_bf' % radius)
    contact = (r, z, nr / norm, nz / norm)
    trimmed = points[:i + 1] + ([contact] if t > 0.0 else [])
    _, distance = _closest_on_polyline(trimmed, (center_r, z_bore))
    return trimmed, z_bore, distance - radius


def _inner_shoulder_height(points, neck_radius, r0, radius, z_bore):
    """在颈外壁所在半径上取得实际内表面轴向坐标（计入孔内圆角）。"""
    if neck_radius < points[-1][0]:
        offset = neck_radius - (r0 + radius)
        return z_bore - math.sqrt(max(0.0, radius * radius - offset * offset))
    for a, b in zip(points, points[1:]):
        if a[0] >= neck_radius >= b[0] and a[0] > b[0]:
            t = (a[0] - neck_radius) / (a[0] - b[0])
            return a[1] + t * (b[1] - a[1])
    raise ProfileError('颈外径处无法确定内侧肩部量测点，请检查口部尺寸')


def _neck_join(points, neck_radius, radius):
    """从上方将肩颈圆压到封头外轮廓，求圆心高度和连续切点。"""
    center_r = neck_radius + radius
    highest, contact = -math.inf, None
    for a, b in zip(points, points[1:]):
        dr, dz = b[0] - a[0], b[1] - a[1]
        left = max(min(a[0], b[0]), neck_radius)
        right = min(max(a[0], b[0]), center_r + radius)
        if right < left:
            continue
        if dr == 0.0:
            r, z = a[0], max(a[1], b[1])
        else:
            # 线段上圆心高度 z(r)+sqrt(R²-(r-c)²) 的极大值。
            optimum = center_r + (radius if dr > 0.0 else -radius) * dz / math.hypot(dr, dz)
            r = max(left, min(right, optimum))
            z = a[1] + (r - a[0]) / dr * dz
        offset = (r - center_r) / radius
        lift = radius * math.sqrt(max(0.0, 1.0 - offset * offset))
        if z + lift > highest:
            highest, contact = z + lift, (r, z)
    if contact is None or contact[0] <= neck_radius or contact[1] <= 0.0:
        raise ProfileError('肩颈圆角 R_nf=%.3g 无法在封头段相切，请调整圆角或口部尺寸' % radius)
    return highest, contact


def _shoulder_radius(points, neck_radius, center_z, thickness):
    """给定肩部量测上端，求与外封头相切的肩颈圆角半径。"""
    # 对每个采样点，圆经过该点所需的半径给出首次接触半径的一个上界。
    upper = min(((r - neck_radius) ** 2 + (z - center_z) ** 2) / (2.0 * (r - neck_radius))
                for r, z in points if r > neck_radius)
    lower = 0.0
    for _ in range(44):
        mid = (lower + upper) / 2.0
        _, distance = _closest_on_polyline(points, (neck_radius + mid, center_z))
        if distance > mid:
            lower = mid
        else:
            upper = mid
    radius = (lower + upper) / 2.0
    actual_z, contact = _neck_join(points, neck_radius, radius)
    if not math.isclose(actual_z, center_z, rel_tol=0.0, abs_tol=1e-7):
        raise ProfileError('目标肩厚 S=%.3g mm 无法形成光顺过渡，请调整肩厚或口部尺寸' % thickness)
    return radius, actual_z, contact


# --------------------------------------------------------------------------
# 轮廓生成
# --------------------------------------------------------------------------

def generate_profile(params):
    """生成一体化瓶身闭合子午线回路（全局坐标，y_eq 已含）。

    可用外径、口部内外径、外直颈长或轴向肩厚驱动。返回等效几何参数及实际量测。
    段链顺序（自 +Y 极孔端面起，沿外侧下行、内侧上行回到端面，闭合）：
    颈壁 → R_nf 圆角 → 封头外曲线(沿法线恒厚 t_k 偏置) → 折边渐变段(线性 t_k→t1)
    → 筒身外圆 → 对端折边/封头外曲线/圆角/颈壁 → 端面 → 孔壁 → 封头内曲线
    → 筒身内圆 → 封头内曲线 → 孔壁 → 端面闭合。
    """
    if params is not None and not isinstance(params, dict):
        raise ProfileError('params 必须是参数字典或 None，得到 %s'
                           % type(params).__name__)
    supplied = params or {}
    unknown = sorted(str(key) for key in supplied if key not in PROFILE_INPUTS)
    if unknown:
        raise ProfileError('未知参数 %s；有效参数：%s'
                           % (', '.join(unknown), ', '.join(sorted(PROFILE_INPUTS))))
    values = dict(DEFAULT_PARAMS)
    values.update(supplied)
    for key, val in values.items():
        if key in ('headType', 'modelName'):
            values[key] = str(val)
            continue
        try:
            num = float(val)
        except (TypeError, ValueError):
            raise ProfileError('参数 %s 必须为数值，得到 %r' % (key, val))
        if not math.isfinite(num):
            raise ProfileError('参数 %s 必须为有限数值（不得为 NaN/±Inf），得到 %r'
                               % (key, val))
        values[key] = num

    design = {key: values.pop(key) for key in DESIGN_INPUTS if key in values}
    for key, value in design.items():
        if value <= 0.0:
            raise ProfileError('参数 %s 须为正，得到 %g' % (key, value))
    p = values
    if 'barrelOuterDiameter' in design:
        p['barrelRadius'] = design['barrelOuterDiameter'] / 2.0 - p['linerThickness']
        if p['barrelRadius'] <= 0.0:
            raise ProfileError('筒身外径 D 必须大于两倍筒身壁厚 t1')
    if 'neckInnerDiameter' in design:
        p['boreRadius'] = design['neckInnerDiameter'] / 2.0
    if 'neckOuterDiameter' in design:
        p['neckWallThickness'] = design['neckOuterDiameter'] / 2.0 - p['boreRadius']
        if p['neckWallThickness'] <= 0.0:
            raise ProfileError('瓶口外径 Do 必须大于瓶口内径 Di')

    ctx = _validate(p, design)
    head = p['headType']
    y_eq, H = ctx['y_eq'], ctx['H']
    R_in, t1, t_k, L_k = ctx['R_in'], p['linerThickness'], ctx['t_k'], ctx['L_k']
    r0, r_n, R_nf = ctx['r0'], ctx['r_n'], ctx['R_nf']
    r_bf, r_pf = p['boreFillet'], p['poleFillet']
    warnings = []

    # 外封头按原始内曲线法向偏置；孔内圆角只改变内表面。
    original_inner = _inner_dome_pts(head, p)
    z0, apex_n_r, apex_n_z = original_inner[-1][1:]
    outer_pts = [(r + t_k * nr, z + t_k * nz) for r, z, nr, nz in original_inner]
    inner_pts, z_bore_tan, bore_residual = _round_bore(original_inner, r0, r_bf)
    shoulder_start = _inner_shoulder_height(inner_pts, r_n, r0, r_bf, z_bore_tan)

    if 'shoulderThickness' in design:
        thickness = design['shoulderThickness']
        R_nf, yc, tangency = _shoulder_radius(outer_pts, r_n, shoulder_start + thickness,
                                             thickness)
        p['neckFillet'] = R_nf
    else:
        yc, tangency = _neck_join(outer_pts, r_n, R_nf)
    c = (r_n + R_nf, yc)
    if 'neckStraightLength' in design:
        H = yc + r_pf + design['neckStraightLength']
        p['overallLength'] = 2.0 * (y_eq + H)
    if z0 >= H - 3.0:
        raise ProfileError('%s 封头深度 %.2f mm 逼近极孔端面 %.2f mm；'
                           '请增大总长或调整颈直段/封头参数' % (head, z0, H))
    if H < 10.0:
        raise ProfileError('极孔端面到切点的局部高度 H=%.2f 过小（须 ≥10）' % H)
    if r_bf and z_bore_tan >= H - r_pf - 0.5:
        raise ProfileError('孔内圆角 R_bf=%.2f 与端面圆角/直段相接；'
                           '请减小圆角或增大端部长度' % r_bf)
    if H - yc < 3.0:
        raise ProfileError('%s 颈直段仅 %.2f mm；请增大整体长度 L 或调整封头/颈参数'
                           % (head, H - yc))
    if r_pf > 0.0:
        # 端面圆角切点须落在直段上：颈壁与孔壁各留出 r_pf
        if r_pf >= H - yc:
            raise ProfileError('瓶口端面圆角 r_pf=%.2f 达到/超过颈直段 %.2f；'
                               '请减小 r_pf 或增大总长 L' % (r_pf, H - yc))
        if r_pf >= H - z0:
            raise ProfileError('瓶口端面圆角 r_pf=%.2f 达到/超过孔壁直段 %.2f；'
                               '请减小 r_pf' % (r_pf, H - z0))
    if H - yc < DIAG_THRESHOLDS['neckStraightMin']:
        warnings.append('%s 封头占据端部区过多，颈直段仅 %.1f mm（偏短，建议增大总长 L 或减小 '
                        't_k/R_nf）' % (head, H - yc))
    # 外曲线只保留切点以下部分，末端精确落在切点上（若切点恰为采样点则去重）
    dome_outer = [q for q in outer_pts if q[1] <= tangency[1] + 1e-9]
    dome_outer[-1] = (tangency[0], tangency[1])
    while len(dome_outer) > 1 and dist(dome_outer[-1], dome_outer[-2]) < 1e-9:
        dome_outer.pop()

    # ---- 尺寸协调性诊断（advisory 提示；经验阈值与文献参考值分开归因，见
    #      DIAG_THRESHOLDS 注释。文献值只描述文献预置参考模型，作比较基准） ----
    diag = DIAG_THRESHOLDS
    if t1 < diag['minWall']:
        warnings.append('筒身壁厚 t1=%.3f mm 低于经验提示下限 %.1f mm（经验阈值可配置，'
                        '无文献出处；文献参考模型壁厚为 6 mm，Barlow 计算 6.48）；'
                        '几何仍可建模，供极端研究用' % (t1, diag['minWall']))
    if p['neckWallThickness'] < diag['minWall']:
        warnings.append('颈壁厚 t4=%.3f mm 低于经验提示下限 %.1f mm（经验阈值可配置，'
                        '无文献出处）；几何仍可建模，供极端研究用'
                        % (p['neckWallThickness'], diag['minWall']))
    tk_ratio = t_k / t1
    if tk_ratio > diag['tkRatioMax']:
        warnings.append('厚度比 t_k/t1=%.2f 高于与文献参考模型的比较上限 %.2f（该模型 '
                        't_k 优化范围 6~14 mm @ t1=6，此为比较量而非通用限值）；'
                        '封头过渡区较参考模型明显增厚，注意应力分布'
                        % (tk_ratio, diag['tkRatioMax']))
    slope = (t_k - t1) / L_k
    if slope > diag['taperSlopeMax']:
        warnings.append('折边渐变坡度 %.2f 高于经验提示阈值 %.2f（(t_k−t1)/L_k，经验阈值'
                        '可配置；文献参考模型坡度为 4/100=0.04）——陡过渡可能引入应力集中'
                        % (slope, diag['taperSlopeMax']))
    if L_k < 20.0:
        warnings.append('折边长度 L_k=%.1f mm 短于文献参考模型 100 mm（比较提示），'
                        '过渡区被压缩' % L_k)
    if H - yc > diag['neckStraightMax']:
        warnings.append('颈直段 %.1f mm 长于经验提示上限 %.1f mm（经验阈值可配置；文献'
                        '参考模型瓶口 stub≈40 mm，图 2.5(a) 实测）——如非有意加长请减小'
                        '总长 L' % (H - yc, diag['neckStraightMax']))

    # ---- 段构造辅助 ----
    def arc(cx, cy, R, A, B):
        a1 = math.atan2(A[1] - cy, A[0] - cx)
        a2 = math.atan2(B[1] - cy, B[0] - cx)
        while a2 - a1 > math.pi:
            a2 -= 2 * math.pi
        while a2 - a1 < -math.pi:
            a2 += 2 * math.pi
        return {'kind': 'arc', 'A': list(A), 'B': list(B), 'center': [cx, cy],
                'radius': R, 'u1': a1, 'u2': a2}

    def line(A, B):
        return {'kind': 'line', 'A': list(A), 'B': list(B)}

    def poly(pts):
        return {'kind': 'poly', 'A': list(pts[0]), 'B': list(pts[-1]), 'points': pts}

    z_t = tangency[1]

    # ---- 瓶口端面圆角切点（r_pf=0 时退化为原直角坐标） ----
    y_pole = y_eq + H
    r0e = r0 + r_pf          # 端面内端（孔口圆角与端面切点）
    rne = r_n - r_pf         # 端面外端（口缘圆角与端面切点）
    z_mouth = y_pole - r_pf  # 孔壁上端 / 颈壁上端（圆角切点）
    fillet_up = []
    fillet_dn = []
    if r_pf > 0.0:
        fillet_up = [        # +Y：孔口圆角（链首）、口缘圆角
            arc(r0 + r_pf, y_pole - r_pf, r_pf,
                (r0, z_mouth), (r0e, y_pole)),
            arc(r_n - r_pf, y_pole - r_pf, r_pf,
                (rne, y_pole), (r_n, z_mouth)),
        ]
        fillet_dn = [        # -Y：口缘圆角、孔口圆角（镜像）
            arc(r_n - r_pf, -y_pole + r_pf, r_pf,
                (r_n, -z_mouth), (rne, -y_pole)),
            arc(r0 + r_pf, -y_pole + r_pf, r_pf,
                (r0e, -y_pole), (r0, -z_mouth)),
        ]

    bore_arc_up = None
    bore_arc_dn = None
    bore_tan_pt = None
    if r_bf:
        r_contact, z_contact = inner_pts[-1][:2]
        bore_tan_pt = [r_contact, y_eq + z_contact]
        bore_arc_up = arc(r0 + r_bf, y_eq + z_bore_tan, r_bf,
                          bore_tan_pt, (r0, y_eq + z_bore_tan))
        bore_arc_dn = arc(r0 + r_bf, -y_eq - z_bore_tan, r_bf,
                          (r0, -y_eq - z_bore_tan), (r_contact, -y_eq - z_contact))

    # 绝对坐标：+Y 封头 y = y_eq + z；-Y 封头 y = -y_eq - z
    outer_up_rev = [(r, y_eq + z) for (r, z) in reversed(dome_outer)]  # 切点 → 赤道
    outer_dn = [(r, -y_eq - z) for (r, z) in dome_outer]               # -Y 赤道 → 切点
    inner_up = [(r, y_eq + z) for (r, z, nr, nz) in inner_pts]         # 赤道 → 极孔
    inner_dn = [(r, -y_eq - z) for (r, z, nr, nz) in reversed(inner_pts)]  # -Y 极孔 → 赤道

    # ---- 一体化瓶身闭合回路（r_pf>0 时 20 段，首尾相接） ----
    segments = [
        # +Y 端：孔口圆角? → 端面 → 口缘圆角? → 颈壁(下行) → 颈圆角
        # → 封头外曲线(切点→赤道) → 折边 → 筒身外圆
        *fillet_up[0:1],
        line((r0e, y_pole), (rne, y_pole)),                               # +Y 极孔端面
        *fillet_up[1:2],
        line((r_n, z_mouth), (r_n, y_eq + yc)),                           # 颈外壁
        arc(r_n + R_nf, y_eq + yc, R_nf,
            (r_n, y_eq + yc), (tangency[0], y_eq + z_t)),                 # 颈圆角
        poly(outer_up_rev),                                               # 封头外曲线
        line((R_in + t_k, y_eq), (R_in + t1, y_eq - L_k)),                # 折边渐变段
        line((R_in + t1, y_eq - L_k), (R_in + t1, -y_eq + L_k)),          # 筒身外圆
        # -Y 端：折边 → 封头外曲线 → 颈圆角 → 颈壁 → 口缘圆角? → 端面 → 孔口圆角?
        line((R_in + t1, -y_eq + L_k), (R_in + t_k, -y_eq)),              # 折边渐变段
        poly(outer_dn),                                                   # 封头外曲线
        arc(r_n + R_nf, -y_eq - yc, R_nf,
            (tangency[0], -y_eq - z_t), (r_n, -y_eq - yc)),               # 颈圆角
        line((r_n, -y_eq - yc), (r_n, -z_mouth)),                         # 颈外壁
        *fillet_dn[0:1],
        line((rne, -y_pole), (r0e, -y_pole)),                             # -Y 极孔端面
        *fillet_dn[1:2],
        # -Y 孔壁(上行) → 孔口圆角? → 封头内曲线 → 筒身内圆
        line((r0, -z_mouth), (r0, -y_eq - z_bore_tan)),                   # 孔壁
        *([bore_arc_dn] if bore_arc_dn else []),
        poly(inner_dn),                                                   # 封头内曲线
        line((R_in, -y_eq), (R_in, y_eq)),                                # 筒身内圆
        # +Y 封头内曲线 → 孔口圆角? → 孔壁 → 闭合于端面圆角起点
        poly(inner_up),                                                   # 封头内曲线
        *([bore_arc_up] if bore_arc_up else []),
        line((r0, y_eq + z_bore_tan), (r0, z_mouth)),                     # 孔壁
    ]

    # 闭合性与连续性自检（开发期保障；参数非法时 _validate 已先行拦截）
    for s_a, s_b in zip(segments, segments[1:] + segments[:1]):
        if dist(s_a['B'], s_b['A']) > 1e-6:
            raise ProfileError('轮廓段链不连续：%s → %s 间隙 %g'
                               % (s_a['B'], s_b['A'], dist(s_a['B'], s_b['A'])))

    # 圆角切点半径残差，CAE 侧可独立复核。
    fillet_residual = math.hypot(tangency[0] - c[0], tangency[1] - c[1]) - R_nf
    derived = {'y_eq': y_eq, 'poleFace': y_eq + H, 'domeDepth': z0,
               'knuckleTop': y_eq, 'knuckleEnd': y_eq - L_k,
               'filletTangency': [tangency[0], y_eq + z_t],
               'filletCenter': [r_n + R_nf, y_eq + yc],
               'filletResidual': fillet_residual,
               'boreFilletTangency': bore_tan_pt,
               'boreFilletResidual': bore_residual,
               'neckStraight': H - yc, 'neckOuterRadius': r_n,
               'outerNeckStraight': H - yc - r_pf,
               'shoulderThickness': yc - shoulder_start,
               'shoulderSection': [[r_n, y_eq + shoulder_start], [r_n, y_eq + yc]],
               'outerNeckSection': [[r_n, y_eq + yc], [r_n, z_mouth]],
               'boreWallStart': y_eq + z_bore_tan,
               # 设计折角（如实记录，非缺陷）：线性折边与筒身/封头外曲线在两端各留
               # atan((t_k−t1)/L_k) 的方向不连续；孔壁与封头内曲线为近正交折角
               #（有意不设圆角，见 README）。
               'knuckleKinkDeg': math.degrees(math.atan((t_k - t1) / L_k)),
               'boreCornerDeg': 90.0 - math.degrees(
                   math.atan(apex_n_r / apex_n_z))}
    return {'params': p, 'designInputs': design, 'derived': derived,
            'warnings': warnings, 'segments': segments}


def dist(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


# --------------------------------------------------------------------------
# 采样与体积（纯 Python 测试用）
# --------------------------------------------------------------------------

def sample_segments(segments, step=0.4):
    def sample(s):
        if s['kind'] == 'line':
            return [tuple(s['A']), tuple(s['B'])]
        if s['kind'] == 'arc':
            n = max(8, int(abs(s['u2'] - s['u1']) * s['radius'] / step))
            return [(s['center'][0] + s['radius'] * math.cos(
                        s['u1'] + (s['u2'] - s['u1']) * k / float(n)),
                     s['center'][1] + s['radius'] * math.sin(
                        s['u1'] + (s['u2'] - s['u1']) * k / float(n)))
                    for k in range(n + 1)]
        return [tuple(q) for q in s['points']]

    pts = []
    for s in segments:
        sp = sample(s)
        pts += sp if not pts else sp[1:]
    return pts


def loop_volume_moment(pts, sector_deg):
    """Pappus：V = |∫ r dA| × Δφ。"""
    mom = 0.0
    n = len(pts)
    for k in range(n):
        r1, y1 = pts[k]
        r2, y2 = pts[(k + 1) % n]
        cr = r1 * y2 - r2 * y1
        mom += (r1 + r2) * cr / 6.0
    return abs(mom) * math.radians(sector_deg)


def polygon_area(pts):
    """闭合子午线截面积（鞋带公式），pts 为 (r, y) 采样点。"""
    s = 0.0
    n = len(pts)
    for k in range(n):
        r1, y1 = pts[k]
        r2, y2 = pts[(k + 1) % n]
        s += r1 * y2 - r2 * y1
    return abs(s) / 2.0


# --------------------------------------------------------------------------
# Abaqus 草图绘制（build_vessel / export_cad 共用）
# --------------------------------------------------------------------------

def draw_profile(sketch, chain):
    """把闭合段链画入 Abaqus ConstrainedSketch（abaqusConstants 懒加载）。"""
    from abaqusConstants import COUNTERCLOCKWISE, CLOCKWISE
    for s in chain:
        if s['kind'] == 'line':
            sketch.Line(point1=tuple(s['A']), point2=tuple(s['B']))
        elif s['kind'] == 'arc':
            sketch.ArcByCenterEnds(center=tuple(s['center']), point1=tuple(s['A']),
                                   point2=tuple(s['B']),
                                   direction=COUNTERCLOCKWISE if s['u2'] > s['u1']
                                   else CLOCKWISE)
        else:
            sketch.Spline(points=[tuple(q) for q in s['points']],
                          constrainPoints=False)


# --------------------------------------------------------------------------
# DXF 全剖面草图（纯 Python，无 Abaqus 依赖）
# --------------------------------------------------------------------------

def _dome_inner_pt(params, head, dz):
    """封头内曲线在赤道上方 dz 处的 (r, n_r, n_z)（单位外法线，指向壁侧）。

    与 make_schematics._r_inner 同一锚点约定；n 与 _inner_dome_pts 的解析法线
    一致（球/椭球 ∝(r/R², z/b²)，isotensoid ∝(1, −r')）。"""
    R_in = params['barrelRadius']
    r0 = params['boreRadius']
    if head == 'isotensoid':
        for (r, z, rp) in _iso_trajectory(R_in, params['alpha0Deg'], r0)[1]:
            if z >= dz:
                Lg = math.hypot(1.0, rp)
                return r, 1.0 / Lg, -rp / Lg
        return r0, 1.0, 0.0
    b = R_in if head == 'hemispherical' else R_in / float(params['ellipRatio'])
    z = min(max(dz, 0.0), b)
    r = R_in * math.sqrt(max(1.0 - (z / b) ** 2, 0.0))
    nr, nz = r / (R_in * R_in), z / (b * b)
    Lg = math.hypot(nr, nz)
    return r, nr / Lg, nz / Lg


def write_profile_dxf(path, profile):
    """全剖面（±r 镜像）DXF R12 草图：GEOM 轮廓 + CENTER 轴线 + DIM 尺寸。

    坐标映射：DXF X = 轴向 y（瓶长方向），DXF Y = 半径 r（上壁 +r、下壁 −r）。
    所有尺寸锚点均从 profile 的 params/derived 实时计算（与 make_schematics
    同一锚点约定：圆角弧中点、封头曲线中段、错开避让），禁止手拍坐标。
    文本仅 ASCII（R12 无 Unicode 约定），图题注明 units: mm。
    """
    p = profile['params']
    d = profile['derived']
    segs = profile['segments']
    head = p['headType']
    R_in = p['barrelRadius']
    t1 = p['linerThickness']
    t_k = p['knuckleThickness']
    L_k = p['knuckleLength']
    r0 = p['boreRadius']
    t4 = p['neckWallThickness']
    r_n = r0 + t4
    R_nf = p['neckFillet']
    R_out = R_in + t1
    y_eq = d['y_eq']
    pole = d['poleFace']
    z0 = d['domeDepth']
    neck_straight = d['neckStraight']
    L = p['overallLength']

    pts = sample_segments(segs, step=1.5)
    if dist(pts[0], pts[-1]) < 1e-9:
        pts = pts[:-1]                       # 首尾重复点交给 POLYLINE closed 标志

    GEOM, DIM, CENTER = 'GEOM', 'DIM', 'CENTER'
    ent = []

    def num(v):
        return '%.4f' % v

    def line(layer, x1, y1, x2, y2):
        ent.extend(('0', 'LINE', '8', layer,
                    '10', num(x1), '20', num(y1), '30', '0.0',
                    '11', num(x2), '21', num(y2), '31', '0.0'))

    def poly(layer, pts_xy):
        ent.extend(('0', 'POLYLINE', '8', layer, '66', '1', '70', '1',
                    '10', '0.0', '20', '0.0', '30', '0.0'))
        for (x, y) in pts_xy:
            ent.extend(('0', 'VERTEX', '8', layer,
                        '10', num(x), '20', num(y), '30', '0.0'))
        ent.extend(('0', 'SEQEND', '8', layer))

    def text(layer, x, y, h, s, center=False):
        ent.extend(('0', 'TEXT', '8', layer,
                    '10', num(x), '20', num(y), '30', '0.0',
                    '40', num(h), '1', s))
        if center:
            ent.extend(('72', '1',
                        '11', num(x), '21', num(y), '31', '0.0'))

    CHAR_W = 0.65   # TXT 标准字体近似字宽（×字高），用于下标组合排版

    def label(x, y, h, main, sub, value, center=False):
        """组合标注：主字符 + 下标（0.6h、下沉 0.25h）+ 值串（主字高）。

        R12 TEXT 无下标语法，用小字高独立实体模拟（AutoCAD 中呈真实下标
        观感，如 tₖ / Lₖ / r₀ / R_NF）。center=True 按估算总宽反推左起点。
        """
        w_main = len(main) * CHAR_W * h
        w_sub = len(sub) * CHAR_W * 0.6 * h
        w_val = len(value) * CHAR_W * h
        sx = x - 0.5 * (w_main + w_sub + w_val) if center else x
        text(DIM, sx, y, h, main)
        if sub:
            text(DIM, sx + w_main, y - 0.25 * h, 0.6 * h, sub)
        if value:
            text(DIM, sx + w_main + w_sub, y, h, value)

    def slash(x, y):
        line(DIM, x - 0.8, y - 0.8, x + 0.8, y + 0.8)   # 45° 斜杠端符

    def dim_h(x1, x2, y, main, sub, value, ext_from=None, ext_side=1):
        line(DIM, x1, y, x2, y)
        slash(x1, y)
        slash(x2, y)
        if ext_from is not None:
            v1, v2 = ext_from if isinstance(ext_from, tuple) else (ext_from, ext_from)
            line(DIM, x1, v1, x1, y + ext_side * 4.0)
            line(DIM, x2, v2, x2, y + ext_side * 4.0)
        label(0.5 * (x1 + x2), y + 3.0, 6.0, main, sub, value, center=True)

    def dim_v(y1, y2, x, main, sub, value, ext=None):
        line(DIM, x, y1, x, y2)
        slash(x, y1)
        slash(x, y2)
        if ext is not None:
            ey, ex_from = ext
            line(DIM, ex_from, ey, x + (4.0 if x >= ex_from else -4.0), ey)
        label(x + 3.0, 0.5 * (y1 + y2), 6.0, main, sub, value)

    def leader(ax_, ay_, tx_, ty_, main, sub='', value=''):
        line(DIM, ax_, ay_, tx_, ty_)
        label(tx_ + 1.5, ty_, 6.0, main, sub, value)

    # ---- 轮廓（上下壁镜像闭合 POLYLINE）与中心轴线 ----
    poly(GEOM, [(q[1], q[0]) for q in pts])
    poly(GEOM, [(q[1], -q[0]) for q in pts])
    line(CENTER, -pole - 25.0, 0.0, pole + 25.0, 0.0)

    fmt = lambda v: '%g' % v
    # ---- 水平尺寸 ----
    dim_h(-pole, pole, -R_out - 28.0, 'L', '', '=%s' % fmt(L),
          ext_from=-r_n, ext_side=-1)
    dim_h(-y_eq, y_eq, R_out + 30.0, 'l', '1', '=%s' % fmt(p['barrelLength']),
          ext_from=R_in + t_k, ext_side=1)
    dim_h(y_eq - L_k, y_eq, R_in + t_k + 16.0, 'L', 'k', '=%s' % fmt(L_k),
          ext_from=(R_in + t1, R_in + t_k), ext_side=1)
    dim_h(y_eq, y_eq + z0, 0.45 * r0, 'l', '2', '=%s' % fmt(z0),
          ext_from=(0.0, r0), ext_side=1)
    # ---- 竖直尺寸（筒身内部 + 极孔面外侧） ----
    r_pf = p['poleFillet']
    x_r = -y_eq + L_k + 35.0
    dim_v(0.0, R_in, x_r, 'R', '', '=%s' % fmt(R_in))
    dim_v(R_in, R_out, x_r + 24.0, 't', '1', '=%s' % fmt(t1))
    # 孔壁/颈壁直段止于 pole−r_pf（端面圆角切点），延伸线从壁端引出
    dim_v(0.0, r0, pole + 8.0, 'r', '0', '=%s' % fmt(r0), ext=(r0, pole - r_pf))
    dim_v(r0, r_n, pole + 22.0, 't', '4', '=%s' % fmt(t4), ext=(r_n, pole - r_pf))
    # ---- t_k：封头恒厚跨壁尺寸（+X 封头 z=0.6 z0 处，沿法线） ----
    # 跨壁斜杠 + 自外壁端引线进入封头上方空区（避开 Lk/l1 尺寸线与 k 引线）
    z_tk = 0.60 * z0
    r_tk, n_r, n_z = _dome_inner_pt(p, head, z_tk)
    nx, ny = n_z, n_r                       # (r,y) 法线 → (X,Y) 映射
    xi, yi = y_eq + z_tk, r_tk              # 内壁点
    xo, yo = xi + t_k * nx, yi + t_k * ny   # 外壁点（外曲线=内曲线法向偏置 t_k）
    line(DIM, xi - 7.0 * nx, yi - 7.0 * ny, xo + 7.0 * nx, yo + 7.0 * ny)
    leader(xo, yo, xo + 0.030 * L, yo + 0.013 * L, 't', 'k', '=%s' % fmt(t_k))
    # ---- R_nf：引线锚在颈圆角弧中点，文字置于颈壁上方空区 ----
    for s in segs:
        if s['kind'] == 'arc' and abs(s['radius'] - R_nf) < 1e-6 and s['B'][1] > 0:
            mid = 0.5 * (s['u1'] + s['u2'])
            rm = s['center'][0] + s['radius'] * math.cos(mid)
            ym = s['center'][1] + s['radius'] * math.sin(mid)
            leader(ym, rm, ym + 0.023 * L, rm + 0.031 * L, 'R', 'nf',
                   '=%s' % fmt(R_nf))
            break
    # ---- R_pf：引线锚在瓶口端面圆角弧中点，文字置于孔内空区（避让曲线/尺寸线） ----
    if r_pf > 0.0:
        for s in segs:
            if (s['kind'] == 'arc' and abs(s['radius'] - r_pf) < 1e-6
                    and abs(s['A'][0] - r0) < 1e-6 and s['B'][1] > 0):
                mid = 0.5 * (s['u1'] + s['u2'])
                rm = s['center'][0] + s['radius'] * math.cos(mid)
                ym = s['center'][1] + s['radius'] * math.sin(mid)
                leader(ym, rm, ym - 0.026 * L, rm - 0.0098 * L, 'r', 'pf',
                       '=%s' % fmt(r_pf))
                break
    # ---- R_bf：引线锚在孔口圆角弧中点，文字置于腔内空区（缩短引线不跨线） ----
    r_bf = p['boreFillet']
    if r_bf > 0.0:
        for s in segs:
            if (s['kind'] == 'arc' and abs(s['radius'] - r_bf) < 1e-6
                    and abs(s['B'][0] - r0) < 1e-6 and s['A'][1] > 0):
                mid = 0.5 * (s['u1'] + s['u2'])
                rm = s['center'][0] + s['radius'] * math.cos(mid)
                ym = s['center'][1] + s['radius'] * math.sin(mid)
                leader(ym, rm, ym - 0.0397 * L, rm + 0.0208 * L, 'R', 'bf',
                       '=%s' % fmt(r_bf))
                break
    # ---- k / alpha0：引线锚在封头内曲线中段，文字置于腔内低处（避让 tk 引线） ----
    z_mid = 0.48 * z0
    r_mid = _dome_inner_pt(p, head, z_mid)[0]
    if head == 'isotensoid':
        leader(y_eq + z_mid, r_mid, y_eq + z_mid - 0.057 * L, r_mid - 0.042 * L,
               'alpha', '0', '=%s deg' % fmt(p['alpha0Deg']))
    elif head == 'hemispherical':
        leader(y_eq + z_mid, r_mid, y_eq + z_mid - 0.057 * L, r_mid - 0.042 * L,
               'k', '', '=1')
    else:
        leader(y_eq + z_mid, r_mid, y_eq + z_mid - 0.057 * L, r_mid - 0.042 * L,
               'k', '', '=%s' % fmt(p['ellipRatio']))
    # ---- 图题 ----
    text(DIM, 0.0, R_out + 52.0, 11.0,
         'TYPE-III VESSEL FULL SECTION  head=%s  units: mm' % head, center=True)

    rows = ['0', 'SECTION', '2', 'HEADER',
            '9', '$ACADVER', '1', 'AC1009',
            '0', 'ENDSEC',
            '0', 'SECTION', '2', 'TABLES',
            '0', 'TABLE', '2', 'LTYPE', '70', '1',
            '0', 'LTYPE', '2', 'CONTINUOUS', '70', '0', '3', 'Solid line',
            '72', '65', '73', '0', '40', '0.0',
            '0', 'ENDTAB',
            '0', 'TABLE', '2', 'LAYER', '70', '3']
    for name, color in ((GEOM, 7), (DIM, 2), (CENTER, 1)):
        rows += ['0', 'LAYER', '2', name, '70', '0', '62', str(color),
                 '6', 'CONTINUOUS']
    rows += ['0', 'ENDTAB', '0', 'ENDSEC',
             '0', 'SECTION', '2', 'ENTITIES']
    rows += ent
    rows += ['0', 'ENDSEC', '0', 'EOF']
    # newline=''：显式写 CRLF（R12 约定），避免 Windows 文本模式二次翻译成 \r\r\n
    with open(path, 'w', newline='') as fh:
        fh.write('\r\n'.join(rows) + '\r\n')
    return path


# --------------------------------------------------------------------------
# 参数记录（GUI 建模与 CAD 导出的一致性锚点）
# --------------------------------------------------------------------------

def _write_params_record(model_name, out_dir, record):
    """落盘 <modelName>_params.json（参数同源记录，可供 paramsFile 复用）。"""
    path = os.path.join(out_dir, '%s_params.json' % model_name)
    with open(path, 'w') as fh:
        json.dump(record, fh, indent=2, ensure_ascii=True)
        fh.write('\n')
    return path


def _load_params_record(path):
    """读取参数记录：返回 (params 字典, 完整记录)。只接受已知几何参数键。"""
    with open(path, 'r') as fh:
        record = json.load(fh)
    if not isinstance(record, dict) or not isinstance(record.get('params'), dict):
        raise ProfileError('参数记录 %s 缺少 params 字典' % path)
    unknown = sorted(key for key in record['params'] if key not in PROFILE_INPUTS)
    if unknown:
        raise ProfileError('参数记录 %s 含未知参数 %s'
                           % (path, ', '.join(unknown)))
    return dict(record['params']), record


def _as_bool(val, default):
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in ('1', 'true', 'yes', 'on')
    return bool(val)


# --------------------------------------------------------------------------
# 独立 CAD 导出入口（与建模对话框无关）
# --------------------------------------------------------------------------

CAD_KW_EXTRA = ('revolveAngle', 'cadOutDir', 'exportStep', 'exportDxf',
                'paramsFile', 'modelDim')


def export_cad(**kw):
    """独立 CAD 导出：STEP（按实际输入角度）+ 全剖面 DXF 草图 + 参数记录。

    几何参数同 DEFAULT_PARAMS（13 个）。附加参数：
      revolveAngle  旋转角（默认 360=全周；按实际输入角度导出，如 10=楔形扇区）。
                    CAD 导出不受 GUI sectorAngle 影响，以本参数为准。
                    仅 modelDim='3D' 有效；'2D' 导出轴对称截面面模型，角度忽略。
      cadOutDir     输出目录（默认当前工作目录，不存在则创建）
      exportStep    是否导出 STEP（默认 True；需 Abaqus 内核，临时模型导完即删）
      exportDxf     是否导出 DXF（默认 True；纯 Python，无需 Abaqus）
      paramsFile    参数记录 JSON（build_vessel/export_cad 落盘的
                    <modelName>_params.json）；其 params 优先于散参，
                    保证与 GUI 建模那次完全一致。sectorAngle 对 CAD 无效。
    仅 exportDxf=True 时可在任何 Python 中运行（不导入 abaqus）。
    成功后返回 report 并落盘 <modelName>_params.json。
    """
    kw = dict(kw)
    params_file = kw.pop('paramsFile', None)
    unknown = sorted(key for key in kw
                     if key not in PROFILE_INPUTS and key not in CAD_KW_EXTRA)
    if unknown:
        raise ProfileError('未知参数 %s；有效参数：%s、%s'
                           % (', '.join(unknown), ', '.join(sorted(PROFILE_INPUTS)),
                              ', '.join(CAD_KW_EXTRA)))
    params = dict(DEFAULT_PARAMS)
    if params_file is not None:
        params, _rec = _load_params_record(params_file)
    for key, val in kw.items():
        if key in PROFILE_INPUTS:
            params[key] = val

    export_step = _as_bool(kw.get('exportStep'), True)
    export_dxf = _as_bool(kw.get('exportDxf'), True)
    try:
        revolve_angle = float(kw.get('revolveAngle', 360.0))
    except (TypeError, ValueError):
        raise ProfileError('revolveAngle 必须为数值，得到 %r' % (kw.get('revolveAngle'),))
    if not math.isfinite(revolve_angle) or not 0.0 < revolve_angle <= 360.0:
        raise ProfileError('revolveAngle 须在 (0, 360]，得到 %r' % revolve_angle)
    model_dim = str(kw.get('modelDim', '3D')).strip().upper()
    if model_dim == 'AXISYMMETRIC':
        model_dim = '2D'
    if model_dim not in ('2D', '3D'):
        raise ProfileError("modelDim 必须是 '2D' 或 '3D'，得到 %r" % (kw.get('modelDim'),))
    out_dir = os.path.abspath(str(kw.get('cadOutDir') or os.getcwd()))
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    profile = generate_profile(params)
    for w in profile['warnings']:
        print('TYPE3 WARNING: %s' % w)
    model_name = profile['params']['modelName']

    step_path = None
    volume = None
    area_mm2 = None
    if export_step:
        try:
            from abaqus import mdb
            from abaqusConstants import (THREE_D, AXISYMMETRIC, DEFORMABLE_BODY, ON, HIGH)
            import caeModules  # noqa: F401
        except Exception as exc:
            raise RuntimeError('STEP 导出需在 Abaqus 内核中运行（abaqus cae）；'
                               '如仅需 DXF 请传 exportStep=False：%s' % exc)
        tmp_name = model_name
        index = 1
        while tmp_name in mdb.models:
            tmp_name = '%s_%d' % (model_name, index)
            index += 1
        profile['params']['modelName'] = tmp_name
        model = mdb.Model(name=tmp_name)
        sk = model.ConstrainedSketch(name='Sketch_Vessel', sheetSize=4000.0)
        # 构造线限幅与 build_vessel 一致（过长轴线会撑大 fitView 取景）
        ax_half = profile['derived']['poleFace'] + 30.0
        sk.ConstructionLine(point1=(0.0, -ax_half), point2=(0.0, ax_half))
        draw_profile(sk, profile['segments'])
        if model_dim == '2D':
            # 轴对称截面面模型：子午面区域直接作为面写入 STEP（单面）。
            part = model.Part(name='Vessel', dimensionality=AXISYMMETRIC,
                              type=DEFORMABLE_BODY)
            part.BaseShell(sketch=sk)
            assert len(part.faces) == 1, ('CAD 导出面模型应为单面，得到 %d'
                                          % len(part.faces))
            area_mm2 = part.faces[0].getSize(printResults=False)
            volume = None
            step_path = os.path.join(out_dir, '%s_section.stp' % tmp_name)
        else:
            part = model.Part(name='Vessel', dimensionality=THREE_D,
                              type=DEFORMABLE_BODY)
            part.BaseSolidRevolve(sketch=sk, angle=revolve_angle,
                                  flipRevolveDirection=ON)
            part.checkGeometry(detailed=ON, level=20)
            assert len(part.cells) == 1, ('CAD 导出实体应为单连通 cell，得到 %d'
                                          % len(part.cells))
            volume = part.getMassProperties(relativeAccuracy=HIGH)['volume']
            area_mm2 = None
            step_path = os.path.join(out_dir, '%s_%gdeg.stp' % (tmp_name, revolve_angle))
        part.writeStepFile(fileName=step_path)
        del mdb.models[tmp_name]        # 临时模型：交付物是 STEP 文件本身
        model_name = tmp_name

    dxf_path = None
    if export_dxf:
        dxf_path = os.path.join(out_dir, '%s_profile.dxf' % model_name)
        write_profile_dxf(dxf_path, profile)

    pts = sample_segments(profile['segments'])
    pappus_full = loop_volume_moment(pts, 360.0)
    record = {'savedBy': 'type3_builder_kernel.export_cad',
              'params': profile['params'], 'revolveAngle': revolve_angle,
              'modelDim': model_dim, 'stepKind': 'face' if model_dim == '2D' else 'solid',
              'designInputs': profile['designInputs'], 'derived': profile['derived'],
              'step': step_path, 'dxf': dxf_path,
              'volume_mm3': volume, 'area_mm2': area_mm2,
              'pappusFullVolume_mm3': pappus_full,
              'time': time.strftime('%Y-%m-%d %H:%M:%S')}
    record_path = _write_params_record(model_name, out_dir, record)

    report = {'status': 'EXPORTED', 'model': model_name,
              'revolveAngle': revolve_angle, 'cadOutDir': out_dir,
              'step': step_path, 'dxf': dxf_path, 'paramsRecord': record_path,
              'modelDim': model_dim,
              'stepKind': 'face' if model_dim == '2D' else 'solid',
              'volume_mm3': volume, 'area_mm2': area_mm2,
              'pappusFullVolume_mm3': pappus_full,
              'warnings': profile['warnings'], 'params': profile['params'],
              'derived': profile['derived']}
    print('TYPE3_CAD_OK %s' % json.dumps(
        {'step': step_path, 'dxf': dxf_path, 'revolveAngle': revolve_angle,
         'stepKind': report['stepKind'], 'volume_mm3': volume,
         'area_mm2': area_mm2, 'pappusFullVolume_mm3': pappus_full}))
    return report


# --------------------------------------------------------------------------
# Abaqus CAE 入口（GUI 关键字直通）
# --------------------------------------------------------------------------

def build_vessel(**kw):
    """Abaqus CAE 内建 Part：一体化金属瓶身「Vessel」（内胆+瓶口一体，单实体）。

    modelDim='2D'（默认）：二维轴对称 Part（AXISYMMETRIC，BaseShell 由子午线
    截面直接生成，sectorAngle 被忽略；体积按 Pappus 由子午线算出，另报截面
    面积）。modelDim='3D'：三维实体旋转（sectorAngle 扇区或 360° 整周）。
    """
    # 参数名检查前置到 Abaqus 导入之前：拼错的参数名立即得到命名错误，
    # 纯 Python 测试也可覆盖此路径。
    known = PROFILE_INPUTS
    unknown = sorted(key for key in kw if key not in known and key != 'modelDim')
    if unknown:
        raise ProfileError('未知参数 %s；有效参数：%s、modelDim'
                           % (', '.join(unknown), ', '.join(sorted(known))))
    try:
        from abaqus import mdb
        # 注意：此安装的 noGUI 内核里 from abaqusConstants import * 会段错误，
        # 必须显式列出常量。
        from abaqusConstants import (THREE_D, AXISYMMETRIC, DEFORMABLE_BODY, ON, HIGH,
                                     COUNTERCLOCKWISE, CLOCKWISE, CARTESIAN)
        import caeModules  # noqa: F401
    except Exception as exc:
        raise RuntimeError('build_vessel 需在 Abaqus 内核中运行（abaqus cae）：%s' % exc)

    params = dict(DEFAULT_PARAMS)
    for k, v in kw.items():
        if k in PROFILE_INPUTS:
            params[k] = v
    model_dim = str(kw.get('modelDim', '2D')).strip().upper()
    if model_dim == 'AXISYMMETRIC':
        model_dim = '2D'
    if model_dim not in ('2D', '3D'):
        raise RuntimeError("modelDim 必须是 '2D' 或 '3D'，得到 %r" % (kw.get('modelDim'),))

    profile = generate_profile(params)
    for w in profile['warnings']:
        print('TYPE3 WARNING: %s' % w)

    requested_name = profile['params']['modelName']
    model_name = requested_name
    index = 1
    while model_name in mdb.models:
        model_name = '%s_%d' % (requested_name, index)
        index += 1
    profile['params']['modelName'] = model_name
    model = mdb.Model(name=model_name)

    sector = 360.0 if model_dim == '2D' else float(profile['params']['sectorAngle'])

    sk = model.ConstrainedSketch(name='Sketch_Vessel', sheetSize=4000.0)
    # 构造线（回转轴）限制在模型范围内：过长的轴线会撑大 fitView 取景留白
    ax_half = profile['derived']['poleFace'] + 30.0
    sk.ConstructionLine(point1=(0.0, -ax_half), point2=(0.0, ax_half))
    draw_profile(sk, profile['segments'])

    if model_dim == '2D':
        # 二维轴对称实体：子午面截面区域直接作为 Part（BaseShell），
        # 草图 x=半径、y=轴向，构造线定义对称轴（不可省）。
        part = model.Part(name='Vessel', dimensionality=AXISYMMETRIC,
                          type=DEFORMABLE_BODY)
        part.BaseShell(sketch=sk)
        part.Set(name='SET_VESSEL', faces=part.faces)
        assert len(part.faces) == 1, 'Vessel 轴对称截面应为 1 个面，得到 %d' % len(part.faces)
        pts = sample_segments(profile['segments'])
        volumes = {'Vessel': loop_volume_moment(pts, 360.0)}
        areas = {'Vessel': polygon_area(pts)}
    else:
        part = model.Part(name='Vessel', dimensionality=THREE_D, type=DEFORMABLE_BODY)
        part.BaseSolidRevolve(sketch=sk, angle=sector, flipRevolveDirection=ON)
        part.Set(name='SET_VESSEL', cells=part.cells)
        part.checkGeometry(detailed=ON, level=20)
        assert len(part.cells) == 1, 'Vessel 应为单连通实体，得到 %d 个 cell' % len(part.cells)
        volumes = {'Vessel': part.getMassProperties(relativeAccuracy=HIGH)['volume']}
        areas = None

    report = {'status': 'BUILT', 'model': model_name, 'modelDim': model_dim,
              'params': profile['params'], 'derived': profile['derived'],
              'warnings': profile['warnings'], 'volumes_mm3': volumes}
    if areas is not None:
        report['areas_mm2'] = areas

    # 参数同源记录：GUI/脚本建模成功后落盘，供后续 export_cad(paramsFile=...)
    # 完全复用本次参数（CAD 导出与建模永不分叉）。
    record = {'savedBy': 'type3_builder_kernel.build_vessel',
              'params': profile['params'], 'modelDim': model_dim,
              'designInputs': profile['designInputs'], 'derived': profile['derived'],
              'sector': sector, 'model': model_name,
              'volumes_mm3': volumes,
              'time': time.strftime('%Y-%m-%d %H:%M:%S')}
    report['paramsRecord'] = _write_params_record(model_name, os.getcwd(), record)

    print('TYPE3_BUILD_OK %s' % json.dumps(report['volumes_mm3']))
    return report
