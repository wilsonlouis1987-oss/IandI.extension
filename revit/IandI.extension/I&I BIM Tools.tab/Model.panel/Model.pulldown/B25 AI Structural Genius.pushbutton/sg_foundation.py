# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - foundation engine (pure Python; needs sg_codes / sg_loads / sg_design in the namespace)
#  Isolated + combined RECTANGULAR pad footings under axial load only (no moments, no eccentricity, no groundwater,
#  no settlement).  Strip / raft / pile: the engine only RECOMMENDS (overlap + coverage rule), it does not design them.
#  SOIL DATA ARE MANDATORY INPUTS: allowable bearing pressure (kN/m2) and founding depth (m) from a geotechnical report.
#  There are NO defaults - without them no footing size is produced.
# =====================================================================


def sg_soil_ok(soil):
    """soil = {'sbc': kN/m2, 'df': m, 'gw': m or None, 'placeholder': bool}. returns (ok, [what is missing])"""
    miss = []
    if not soil or not soil.get('sbc') or float(soil.get('sbc') or 0) <= 0:
        miss.append('allowable bearing pressure (kN/m2) from the geotechnical report')
    if not soil or not soil.get('df') or float(soil.get('df') or 0) <= 0:
        miss.append('founding depth (m) from the geotechnical report')
    return (len(miss) == 0), miss


def _sgf_up(v, step):
    return math.ceil(v / step - 1e-9) * step


def sg_footing_plan(country, P_service_kN, sbc, col_b, col_h, step=50.0, ratio=True):
    """plan size (L along col_h, B along col_b) mm so that P(1+self weight allowance)/(L B) <= sbc.
    TEXTBOOK: A = P / q_allowable.  returns dict"""
    f = libv(country, 'ftg_self_weight_frac', 0.10)
    A_m2 = P_service_kN * (1.0 + f) / sbc
    asp = (col_h / float(col_b)) if (ratio and col_b > 0) else 1.0
    asp = max(1.0, min(asp, 2.0))
    B = math.sqrt(A_m2 / asp) * 1000.0
    Bm = _sgf_up(B, step)
    Lm = _sgf_up(B * asp, step)
    area = Bm * Lm / 1e6
    return {'L': Lm, 'B': Bm, 'area_req_m2': A_m2, 'area_m2': area, 'pressure': P_service_kN * (1.0 + f) / area, 'allow': f}


def sg_footing_design(country, Pu_kN, L, B, col_b, col_h, fck, fy, thk=None, cover=None):
    """thickness + shear / punching checks for a pad footing under axial Pu (kN). L (mm) is along col_h, B along col_b.
    When thk is None the smallest thickness (step 25 mm) that passes one-way shear and punching is searched.
    Flexure gives an INDICATIVE Ast only. returns dict {D, d, checks[], ast_L, ast_B}"""
    cov = cover if cover is not None else libv(country, 'ftg_cover', 50.0)
    tmin = libv(country, 'ftg_min_thk', 300.0)
    pk = libv(country, 'ftg_punch')
    chks_all = None
    D = thk if thk else tmin
    qu = Pu_kN / (L * B / 1e6)             # kN/m2 net factored upward pressure (axial only)
    while True:
        d = D - cov - 8.0                  # 16 mm bars assumed: cover + half bar
        chks = []
        res = {'D': D, 'd': d, 'qu': qu}
        # bending at the column face (both directions) -> indicative steel
        pts = []
        for nm, span, w, cdim in (('long', L, B, col_h), ('short', B, L, col_b)):
            a = (span - cdim) / 2.0 / 1000.0                       # m, projection beyond the column face
            Mu = qu * (w / 1000.0) * a * a / 2.0                   # kNm
            ast = sg_ast_required(Mu, w, d, fck, fy)
            res['ast_' + nm] = ast
            res['Mu_' + nm] = Mu
            if ast is not None:
                astmin = (libv(country, 'slab_ast_min', {}).get('HYSD', 0.12) / 100.0) * w * D
                ast = max(ast, astmin)
                res['ast_' + nm] = ast
                pts.append(100.0 * ast / (w * d))
            else:
                pts.append(None)
        # one-way shear at d from the column face - the larger projection governs
        worst = None
        for nm, span, w, cdim, pt in (('long', L, B, col_h, pts[0]), ('short', B, L, col_b, pts[1])):
            a = (span - cdim) / 2.0
            Vu = qu * (w / 1000.0) * max(0.0, a - d) / 1000.0      # kN
            tv = Vu * 1000.0 / (w * d)
            tc = interp_tau_c(country, fck, pt if pt else 0.15)
            if worst is None or tv > worst[0]:
                worst = (tv, tc, nm, Vu)
        tv, tc, nm, Vu = worst
        if tc is None:
            chks.append(sg_nc('FTG.shear', 'footing one-way shear', 'tau_c for grade M%d not in the library' % fck))
            ok1 = True
        else:
            ok1 = tv <= tc
            chks.append(sg_chk('FTG.shear', 'footing one-way shear (section d from the column face)', 'PASS' if ok1 else 'FAIL',
                               'tau_v %.2f vs tau_c %.2f N/mm2 (%s direction, Vu %.0f kN)' % (tv, tc, nm, Vu), country,
                               ['ftg_oneway_section', 'tau_c']))
        # punching at d/2
        if pk is None:
            chks.append(sg_nc('FTG.punch', 'footing punching shear', 'ftg_punch missing from the library'))
            ok2 = True
        else:
            b1, h1 = col_b + d, col_h + d
            b0 = 2.0 * (b1 + h1)
            Vp = Pu_kN - qu * (b1 * h1 / 1e6)
            tp = Vp * 1000.0 / (b0 * d)
            beta = min(col_b, col_h) / float(max(col_b, col_h))
            ks = min(1.0, 0.5 + beta)
            allow = ks * pk['k'] * math.sqrt(fck)
            ok2 = tp <= allow
            chks.append(sg_chk('FTG.punch', 'footing punching shear (perimeter d/2 from the column face)', 'PASS' if ok2 else 'FAIL',
                               'tau_p %.2f vs ks*0.25*sqrt(fck) = %.2f N/mm2 (ks %.2f, Vp %.0f kN)' % (tp, allow, ks, Vp), country, ['ftg_punch']))
        if thk or (ok1 and ok2) or D >= 2500:
            res['checks'] = chks
            return res
        D += 25.0


def sg_footing_boxes(cols):
    """cols = [{'id','x','y','L','B'}] -> axis-aligned boxes (mm)"""
    return [(c['id'], c['x'] - c['L'] / 2.0, c['y'] - c['B'] / 2.0, c['x'] + c['L'] / 2.0, c['y'] + c['B'] / 2.0) for c in cols]


def sg_overlaps(cols, clear=150.0):
    """pairs of footings closer than `clear` mm (overlap or practically touching). TEXTBOOK geometry"""
    bx = sg_footing_boxes(cols)
    out = []
    for i in range(len(bx)):
        for j in range(i + 1, len(bx)):
            a, b = bx[i], bx[j]
            gx = max(a[1] - b[3], b[1] - a[3])
            gy = max(a[2] - b[4], b[2] - a[4])
            gap = max(gx, gy)
            if gap < clear:
                out.append((a[0], b[0], gap))
    return out


def sg_combined(country, c1, c2, P1_service, P2_service, sbc, step=50.0):
    """rectangular combined footing for two columns c = {'x','y'} (service loads kN). Centroid of the footing = resultant of the loads
    (TEXTBOOK). The long side runs along the line joining the columns. returns dict"""
    f = libv(country, 'ftg_self_weight_frac', 0.10)
    P = P1_service + P2_service
    A = P * (1.0 + f) / sbc
    dx, dy = c2['x'] - c1['x'], c2['y'] - c1['y']
    s = math.hypot(dx, dy)
    if s < 1e-6:
        return None
    ux, uy = dx / s, dy / s
    xbar = P2_service * s / P                                 # resultant measured from column 1 along the line (mm)
    e1 = max(300.0, c1.get('half', 150.0) + 150.0)          # projection beyond the outer column faces (ASSUMPTION)
    e2 = max(300.0, c2.get('half', 150.0) + 150.0)
    # footing centroid = load resultant: the footing must reach e beyond both columns measured from the centroid
    Lc = _sgf_up(2.0 * max(xbar + e1, (s - xbar) + e2), step)
    Bc = _sgf_up(A * 1e6 / Lc, step)
    cx0 = c1['x'] + ux * xbar
    cy0 = c1['y'] + uy * xbar
    return {'cx': cx0, 'cy': cy0, 'L': Lc, 'B': Bc, 'ux': ux, 'uy': uy, 'area_m2': Lc * Bc / 1e6, 'area_req_m2': A, 'xbar': xbar}


def sg_foundation_advice(country, plan_area_m2, footings, overlaps, raft_ratio=None):
    """recommendations with reasons. footings = list of {'L','B'} mm"""
    rr = raft_ratio if raft_ratio else libv(country, 'raft_ratio', 0.5)
    tot = sum(f['L'] * f['B'] for f in footings) / 1e6
    out = []
    if plan_area_m2 > 0:
        ratio = tot / plan_area_m2
        if ratio > rr:
            out.append('Footing area %.1f m2 is %.0f %% of the building plan area (> %.0f %% rule of thumb [ASSUMPTION]) - consider a RAFT foundation. Not designed by this tool.' % (
                tot, 100.0 * ratio, 100.0 * rr))
        else:
            out.append('Footing area %.1f m2 = %.0f %% of the plan area (<= %.0f %%): isolated footings are plausible on this load/bearing basis.' % (tot, 100.0 * ratio, 100.0 * rr))
    if overlaps:
        out.append('%d footing pair(s) overlap or nearly touch: combine them (combined footing) or use strip footings / raft. Reason: isolated pads cannot be built through each other.' % len(overlaps))
    return out
