# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - member design / checks (pure Python; needs sg_codes.py + sg_loads.py in the namespace)
#  Simplified hand-calculation methods only: simply-supported beam moments (conservative for continuous beams),
#  short axially loaded columns, one-way slab strip.  No frame analysis.  Results are PROPOSALS.
#  Every check returns a dict {id, name, status PASS|FAIL|NOT CHECKED, detail, basis:[...], flags:[...]}.
# =====================================================================


def sg_chk(cid, name, status, detail, country=None, keys=None, extra=None):
    """one check result. basis = source line of every library item used; flags = UNVERIFIED / SECONDARY items it relies on"""
    basis, flags = [], []
    for k in (keys or []):
        it = lib(country, k)
        if it is None:
            basis.append('%s: MISSING from the library' % k)
            flags.append('MISSING ' + k)
        else:
            basis.append('%s [%s]' % (it['ref'], it['source']))
            if it['source'] in ('UNVERIFIED', 'SECONDARY'):
                flags.append('%s relies on %s value' % (k, it['source']))
    r = {'id': cid, 'name': name, 'status': status, 'detail': detail, 'basis': basis, 'flags': flags}
    if extra:
        r.update(extra)
    return r


def sg_nc(cid, name, why):
    """NOT CHECKED - why names the missing input / method"""
    return {'id': cid, 'name': name, 'status': 'NOT CHECKED', 'detail': why, 'basis': [], 'flags': []}


# ------------------------------------------------------------------ flexure helpers (IS 456 Annex G forms, OFFICIAL)
def sg_ast_required(Mu_kNm, b, d, fck, fy):
    """Ast (mm2) of a singly reinforced rectangular section for Mu: Mu = 0.87 fy Ast d (1 - Ast fy/(b d fck)).
    returns None when Mu is beyond what a section of this size can carry in bending alone"""
    Mu = Mu_kNm * 1e6
    A = 0.87 * fy * fy / (b * fck)
    B = 0.87 * fy * d
    disc = B * B - 4.0 * A * Mu
    if disc < 0:
        return None
    return (B - math.sqrt(disc)) / (2.0 * A)


def sg_mu_lim_kNm(country, b, d, fck, fy):
    x = libv(country, 'xu_max_d', {}).get(int(fy)) if libv(country, 'xu_max_d') else None
    if x is None:
        return None
    return 0.36 * x * (1.0 - 0.42 * x) * fck * b * d * d / 1e6


# ------------------------------------------------------------------ beams
def sg_beam_design(country, span_m, wu_shear, wu_mom, b, D, fck, fy, support='SS', eff_cover=40.0, cid='BEAM'):
    """check ONE beam span. wu_* = factored UDL kN/m (shear-equivalent / moment-equivalent, incl. self weight).
    support SS (simply supported / default) | CONT (continuous: depth ratio 26 but moments still wL2/8 = conservative) | CANT.
    returns dict with the numbers and a list of checks"""
    d = D - eff_cover
    out = {'span_m': span_m, 'b': b, 'D': D, 'd': d, 'checks': []}
    chks = out['checks']
    # depth / deflection (simplified): span/d against the basic ratio * modification factor (assumed 1.0)
    lk = {'SS': 'ld_ss', 'CONT': 'ld_cont', 'CANT': 'ld_cant'}[support]
    basic = lib(country, lk)
    mf = libv(country, 'ld_modfactor', 1.0)
    if basic is None:
        chks.append(sg_nc(cid + '.defl', 'beam depth (span/d)', lk + ' missing from the library'))
    else:
        dreq = span_m * 1000.0 / (basic['value'] * mf)
        chks.append(sg_chk(cid + '.defl', 'beam depth (span/d)', 'PASS' if d >= dreq else 'FAIL',
                           'span %.2f m, d %.0f mm, need d >= %.0f mm (span/%.0f x mf %.1f)' % (span_m, d, dreq, basic['value'], mf),
                           country, [lk, 'ld_modfactor'], {'d_req': dreq}))
        out['d_req'] = dreq
    # bending
    k = 0.5 if support == 'CANT' else 1.0 / 8.0
    Mu = wu_mom * span_m * span_m * (k if support != 'CANT' else 0.5)
    Vu = wu_shear * span_m / 2.0 if support != 'CANT' else wu_shear * span_m
    out['Mu'], out['Vu'] = Mu, Vu
    mlim = sg_mu_lim_kNm(country, b, d, fck, fy)
    ast = sg_ast_required(Mu, b, d, fck, fy)
    if mlim is None:
        chks.append(sg_nc(cid + '.bend', 'beam bending', 'xu,max/d for fy %s is not in the library' % fy))
        ast = None
    else:
        ok = (Mu <= mlim) and ast is not None
        chks.append(sg_chk(cid + '.bend', 'beam bending (singly reinforced)', 'PASS' if ok else 'FAIL',
                           'Mu %.1f kNm vs Mu,lim %.1f kNm; Ast about %s mm2 (indicative, NOT a reinforcement design)' % (
                               Mu, mlim, ('%.0f' % ast) if ast else 'n/a'), country, ['xu_max_d', 'stress_block', 'gf_dl'],
                           {'mu_lim': mlim, 'ast': ast}))
    out['ast'] = ast
    # shear
    if ast is not None:
        amin = (libv(country, 'beam_ast_min_k', 0.85) / fy) * b * d
        a_use = max(ast, amin)
        pt = 100.0 * a_use / (b * d)
        tc = interp_tau_c(country, fck, pt)
        tmax = tau_c_max(country, fck)
        tv = Vu * 1000.0 / (b * d)
        if tc is None or tmax is None:
            chks.append(sg_nc(cid + '.shear', 'beam shear', 'tau_c / tau_c,max for grade M%d not in the library (library covers M20 and above)' % fck))
        else:
            st = 'PASS' if tv <= tmax else 'FAIL'
            txt = 'Vu %.1f kN, tau_v %.2f N/mm2, tau_c %.2f (100As/bd %.2f), tau_c,max %.2f; ' % (Vu, tv, tc, pt, tmax)
            txt += 'stirrups to be DESIGNED' if tv > tc else 'nominal stirrups only'
            chks.append(sg_chk(cid + '.shear', 'beam shear', st, txt, country, ['tau_c', 'tau_c_max'], {'tau_v': tv, 'tau_c': tc}))
        # tension steel limits
        pmax = libv(country, 'beam_pt_max', 4.0)
        pt_gross = 100.0 * a_use / (b * D)
        chks.append(sg_chk(cid + '.pt', 'beam tension steel limit', 'PASS' if pt_gross <= pmax else 'FAIL',
                           'Ast/bD = %.2f %% (limit %.1f %%)' % (pt_gross, pmax), country, ['beam_pt_max']))
    return out


def sg_propose_beam(country, span_m, wu_shear_fn, fck, fy, b_min=230.0, support='SS', step=25.0, dmax=1200.0):
    """smallest depth (mm, step 25) that passes depth + bending + shear. wu_shear_fn(D) -> (wu_shear, wu_mom) (self weight depends on D).
    returns (b, D, design dict) - D is capped at dmax and the design then FAILs visibly"""
    b = b_min
    D = max(300.0, math.ceil(span_m * 1000.0 / 20.0 / step) * step * 0.6)
    best = None
    while D <= dmax:
        ws, wm = wu_shear_fn(b, D)
        des = sg_beam_design(country, span_m, ws, wm, b, D, fck, fy, support)
        best = (b, D, des)
        if all(c['status'] != 'FAIL' for c in des['checks']):
            return best
        D += step
    return best


# ------------------------------------------------------------------ columns
def sg_col_capacity_kN(country, b, h, fck, fy, pt_pct):
    """Pu = 0.4 fck Ac + 0.67 fy Asc  (SECONDARY source for the formula); Asc = pt % of gross, Ac = gross - Asc"""
    f = libv(country, 'col_pu_formula')
    if not f:
        return None
    Ag = b * h
    Asc = Ag * pt_pct / 100.0
    return (f['k_c'] * fck * (Ag - Asc) + f['k_s'] * fy * Asc) / 1000.0


def sg_col_check(country, Pu_kN, b, h, L_mm, fck, fy, pt_pct=None, strict=True, cid='COL'):
    """check one column section for axial load only (frame / lateral moments are NOT included).
    returns list of checks + the steel % needed"""
    chks = []
    cf = libv(country, 'col_pu_formula')
    emin = libv(country, 'col_emin')
    k_eff = libv(country, 'col_k_eff', 1.0)
    lim = libv(country, 'col_slender_limit')
    pmin, pmax = libv(country, 'col_pt_min'), libv(country, 'col_pt_max')
    if not (cf and emin and pmin and pmax):
        return [sg_nc(cid + '.axial', 'column axial capacity', 'column formula / limits missing from the %s library' % country)], None
    le = k_eff * L_mm
    if lim:
        ratio = max(le / min(b, h), le / max(b, h))
        chks.append(sg_chk(cid + '.slender', 'column slenderness', 'PASS' if le / min(b, h) < lim else 'FAIL',
                           'le = %.2f x %.0f = %.0f mm, le/D = %.1f (short column if < %.0f); slender-column additional moments are NOT implemented' % (
                               k_eff, L_mm, le, le / min(b, h), lim), country, ['col_slender_limit', 'col_k_eff']))
    ex = max(emin['min_mm'], L_mm / emin['L_div'] + h / emin['D_div'])
    ey = max(emin['min_mm'], L_mm / emin['L_div'] + b / emin['D_div'])
    applicable = ex <= 0.05 * h and ey <= 0.05 * b
    # steel needed for Pu:  Pu = 0.4 fck (Ag - Asc) + 0.67 fy Asc
    Ag = b * h
    den = cf['k_s'] * fy - cf['k_c'] * fck
    asc = (Pu_kN * 1000.0 - cf['k_c'] * fck * Ag) / den if den > 0 else None
    pt_req = None if asc is None else max(pmin, 100.0 * asc / Ag)
    cap_max = sg_col_capacity_kN(country, b, h, fck, fy, pmax)
    cap_min = sg_col_capacity_kN(country, b, h, fck, fy, pmin)
    fits = Pu_kN <= cap_max
    if not applicable and strict:
        st = 'NOT CHECKED'
        why = 'minimum eccentricity %.0f / %.0f mm exceeds 0.05 x dimension (%.0f / %.0f mm): the short-column axial formula does not apply, a bending design with the minimum eccentricity is needed (not implemented)' % (
            ex, ey, 0.05 * h, 0.05 * b)
    elif fits:
        st = 'PASS'
        why = ''
    else:
        st = 'FAIL'
        why = ''
    detail = 'Pu %.0f kN vs capacity %.0f kN at %.1f %% steel (%.0f kN at %.1f %%); steel needed about %.2f %% of gross (indicative); %s' % (
        Pu_kN, cap_max, pmax, cap_min, pmin, pt_req if pt_req else 0.0, why or 'e_min ok')
    chks.append(sg_chk(cid + '.axial', 'column axial capacity (no frame moments)', st, detail, country,
                       ['col_pu_formula', 'col_emin', 'col_pt_min', 'col_pt_max', 'gf_dl'], {'pt_req': pt_req, 'applicable': applicable}))
    return chks, pt_req


def sg_propose_column(country, Pu_kN, L_mm, fck, fy, b_pref=None, min_mm=230.0, step=25.0, strict=True, pt_design=None, max_mm=1500.0):
    """smallest column (b, h) mm, h >= b, that carries Pu with at most the design steel % (ASSUMPTION) and, when strict, whose
    both sides satisfy the applicability rule of the short-column axial formula (e_min <= 0.05 x side, IS 456 39.3).
    b_pref = preferred width (the wall thickness) - used when it is large enough, otherwise the smallest applicable side"""
    cf = libv(country, 'col_pu_formula')
    emin = libv(country, 'col_emin')
    if not cf or not emin:
        return None
    ptd = pt_design if pt_design else libv(country, 'col_pt_design', 2.0)

    def applicable(D):
        return max(emin['min_mm'], L_mm / emin['L_div'] + D / emin['D_div']) <= 0.05 * D + 1e-9
    b = math.ceil(max(min_mm, b_pref or min_mm) / step - 1e-9) * step
    if strict:
        while not applicable(b) and b < max_mm:
            b += step
    h = b
    while h <= max_mm:
        bb = max(b, math.ceil(h / 2.0 / step - 1e-9) * step)          # keep the aspect ratio <= 2: the width grows with the depth
        if sg_col_capacity_kN(country, bb, h, fck, fy, ptd) >= Pu_kN:
            return (bb, h)
        h += step
    return (max(b, math.ceil(max_mm / 2.0 / step) * step), max_mm)


# ------------------------------------------------------------------ slab (one-way strip, thickness)
def sg_slab_thickness(country, lx_m, kind='SS', cover=25.0, step=5.0, tmin=125.0):
    """slab overall thickness from the span/effective-depth ratio (IS 456 23.2.1, mf = ASSUMED 1.0; short span lx). PROPOSAL"""
    lk = {'SS': 'ld_ss', 'CONT': 'ld_cont', 'CANT': 'ld_cant'}[kind]
    r = libv(country, lk)
    mf = libv(country, 'ld_modfactor', 1.0)
    if r is None:
        return None
    d = lx_m * 1000.0 / (r * mf)
    return max(tmin, math.ceil((d + cover) / step) * step)


def sg_slab_check(country, lx_m, ly_m, t_mm, kind='SS', cover=25.0, cid='SLAB'):
    """slab thickness check only (span/d). Strength of two-way panels needs the Annex D moment coefficients (not implemented): NOT CHECKED"""
    lk = {'SS': 'ld_ss', 'CONT': 'ld_cont', 'CANT': 'ld_cant'}[kind]
    r = libv(country, lk)
    mf = libv(country, 'ld_modfactor', 1.0)
    out = []
    if r is None:
        return [sg_nc(cid + '.defl', 'slab thickness (span/d)', lk + ' missing from the library')]
    d = t_mm - cover
    need = lx_m * 1000.0 / (r * mf)
    out.append(sg_chk(cid + '.defl', 'slab thickness (span/d)', 'PASS' if d >= need else 'FAIL',
                      'short span %.2f m, d %.0f mm, need d >= %.0f mm' % (lx_m, d, need), country, [lk, 'ld_modfactor']))
    out.append(sg_nc(cid + '.str', 'slab strength / reinforcement', 'two-way slab moment coefficients (IS 456 Annex D) are not implemented - design the slab separately'))
    return out
