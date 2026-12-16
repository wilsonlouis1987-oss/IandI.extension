# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - analysis pipeline (pure Python; needs sg_codes, sg_loads, sg_design, sg_foundation, sg_layout)
#  geometry -> layout -> slab loads -> beam loads / reactions / sizes -> column load take-down + sizes -> footings -> checks
#  Simplified hand methods only (see the README): slab panels load the beams by the 45-degree rule, beams are treated as
#  simply supported between their supports (conservative bending), beam-on-beam reactions go to the carrier beam as point
#  loads, column loads are the sum of the beam reactions floor by floor.  NO frame analysis, NO lateral analysis.
# =====================================================================

SG_SETTINGS = {
    'country': 'INDIA', 'use': 'residential', 'fck': 25.0, 'fy': 500.0,
    'n_floors': None,          # storeys above the base level (None = all levels above the plan level)
    'floor_h': 3000.0,         # ASSUMPTION: used only when the model has no levels above the plan level
    'slab_support': 'CONT',    # slab depth ratio: CONT (26) / SS (20)   [IS 456 23.2.1]
    'slab_t': None,            # None = proposed from the span/depth ratio
    'cont_factor': 1.10,       # ASSUMPTION: continuity amplification of beam reactions at columns the beam passes over
    'col_strict': True,        # strict applicability of the short-column axial formula (IS 456 39.3)
    'll_reduction': False,     # IS 875 Part 2 reduction of imposed load on columns (off = conservative)
    'parapet_mm': 900.0,       # ASSUMPTION: roof parapet height on external walls
    'wall_material': 'brick',  # brick / block  (unit weight from the library, editable)
    'beam_b_min': 230.0, 'col_min': 230.0,
    'plinth_offset': 0.0,      # mm: plinth beam level above the base level
    'soil': {'sbc': None, 'df': None, 'gw': None},   # NO DEFAULTS - geotechnical report
    'seismic': {'Z': None, 'I': None, 'R': None, 'SaG': None},
    'switch': {'columns': True, 'col_sizing': True, 'plinth': True, 'floor_beams': True, 'roof_beams': True, 'footings': True,
               'slab': True, 'stairs': True},
}
for _k, _v in SG_DEFAULTS.items():
    SG_SETTINGS.setdefault(_k, _v)


def sg_merge_settings(user):
    S = json.loads(json.dumps(SG_SETTINGS))
    for k, v in (user or {}).items():
        if isinstance(v, dict) and isinstance(S.get(k), dict):
            S[k].update(v)
        else:
            S[k] = v
    return S


def _sga_room_zone(name):
    n = str(name or '').lower()
    if 'balcon' in n or 'terrace' in n or 'verand' in n:
        return 'balcony'
    for k in ('corridor', 'passage', 'lobby', 'stair', 'landing', 'lift'):
        if k in n:
            return 'corridor'
    return 'room'


def _sga_seg(b):
    """(fam, c, u0, u1) of a beam in the rotated frame"""
    if b['fam'] == 'X':
        return 'X', b['a'][0], min(b['a'][1], b['b'][1]), max(b['a'][1], b['b'][1])
    return 'Y', b['a'][1], min(b['a'][0], b['b'][0]), max(b['a'][0], b['b'][0])


def sg_levels(geo, S):
    """storey data: list of dicts {'j','name','elev','h'} for j = 0 (base) .. n (roof)"""
    lv = sorted(geo.get('levels', []), key=lambda l: l['elev'])
    base = geo.get('base_level')
    bi = 0
    for i, l in enumerate(lv):
        if l['name'] == base:
            bi = i
    above = lv[bi + 1:]
    notes = []
    if S.get('n_floors'):
        above = above[:int(S['n_floors'])]
    out = []
    if lv:
        out.append({'j': 0, 'name': lv[bi]['name'], 'elev': lv[bi]['elev'], 'h': 0.0})
    else:
        out.append({'j': 0, 'name': 'BASE', 'elev': 0.0, 'h': 0.0})
    prev = out[0]['elev']
    for k, l in enumerate(above):
        h = l['elev'] - prev
        if h < 1500.0:
            notes.append('Level "%s" is only %.0f mm above the previous one - skipped as a storey' % (l['name'], h))
            continue
        out.append({'j': len(out), 'name': l['name'], 'elev': l['elev'], 'h': h})
        prev = l['elev']
    if len(out) == 1:
        n = int(S.get('n_floors') or 1)
        for k in range(n):
            out.append({'j': k + 1, 'name': 'STOREY %d (assumed height)' % (k + 1), 'elev': out[-1]['elev'] + S['floor_h'], 'h': S['floor_h']})
        notes.append('The model has no levels above the plan level: %d storey(s) of %.0f mm ASSUMED.' % (n, S['floor_h']))
    return out, notes


def _sga_overlap(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


def sg_slab_to_beams(panels, beams, w_dl, ll_by_zone, zone_of, tol, ratio):
    """distribute slab panel loads to beam segments. returns {beam id: {'dl','ll','mdl','mll'}} totals in kN (moment ones = UDL-eq x length)"""
    res = dict([(_g25_b['id'], {'dl': 0.0, 'll': 0.0, 'mdl': 0.0, 'mll': 0.0}) for _g25_b in beams])
    segs = [(b, _sga_seg(b)) for b in beams]
    for p in panels:
        zone = zone_of(((p['x0'] + p['x1']) / 2.0, (p['y0'] + p['y1']) / 2.0))
        wl = ll_by_zone.get(zone, ll_by_zone.get('room', 0.0)) or 0.0
        fill = p['fill']
        pd = sg_panel_to_beams(w_dl * fill, p['lx'] / 1000.0, p['ly'] / 1000.0, ratio)
        pl = sg_panel_to_beams(wl * fill, p['lx'] / 1000.0, p['ly'] / 1000.0, ratio)
        horiz_long = (p['x1'] - p['x0']) >= (p['y1'] - p['y0'])
        edges = [('Y', p['y0'], p['x0'], p['x1'], horiz_long), ('Y', p['y1'], p['x0'], p['x1'], horiz_long),
                 ('X', p['x0'], p['y0'], p['y1'], not horiz_long), ('X', p['x1'], p['y0'], p['y1'], not horiz_long)]
        for fam, c, e0, e1, is_long in edges:
            for b, (bf, bc, u0, u1) in segs:
                if bf != fam or abs(bc - c) > tol:
                    continue
                ov = _sga_overlap(u0, u1, e0, e1) / 1000.0
                if ov <= 0:
                    continue
                k = 'long' if is_long else 'short'
                r = res[b['id']]
                r['dl'] += pd[k + '_shear'] * ov
                r['mdl'] += pd[k + '_mom'] * ov
                r['ll'] += pl[k + '_shear'] * ov
                r['mll'] += pl[k + '_mom'] * ov
    return res


def sg_opening_loads(holes, beams, w_dl_stair, w_ll_stair, tol, only_kind=None):
    """total stair/landing load of each stair opening shared to the beams on its edges (by overlap length)"""
    res = {}
    segs = [(b, _sga_seg(b)) for b in beams]
    for h in holes:
        if only_kind and h['kind'] != only_kind:
            continue
        xs, ys = [p[0] for p in h['poly']], [p[1] for p in h['poly']]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        A = (x1 - x0) * (y1 - y0) / 1e6
        edges = [('Y', y0, x0, x1), ('Y', y1, x0, x1), ('X', x0, y0, y1), ('X', x1, y0, y1)]
        hits, tot = [], 0.0
        for fam, c, e0, e1 in edges:
            for b, (bf, bc, u0, u1) in segs:
                if bf == fam and abs(bc - c) <= tol + 50.0:
                    ov = _sga_overlap(u0, u1, e0, e1)
                    if ov > 0:
                        hits.append((b['id'], ov))
                        tot += ov
        for bid, ov in hits:
            r = res.setdefault(bid, {'dl': 0.0, 'll': 0.0})
            r['dl'] += A * w_dl_stair * ov / tot
            r['ll'] += A * w_ll_stair * ov / tot
    return res


def _sga_carrier(beams, b, end, tol):
    """beam segment that carries the BEAM end of b ('a' or 'b') -> (carrier, t 0..1) or (None, 0)"""
    pt = b['a'] if end == 'a' else b['b']
    best = None
    for c in beams:
        if c['id'] == b['id'] or c['fam'] == b['fam']:
            continue
        fam, cc, u0, u1 = _sga_seg(c)
        along = pt[1] if fam == 'X' else pt[0]
        across = pt[0] if fam == 'X' else pt[1]
        if abs(across - cc) <= tol + 50.0 and u0 - tol <= along <= u1 + tol:
            t = (along - u0) / max(1.0, (u1 - u0))
            return c, max(0.0, min(1.0, t))
    return None, 0.0


def sg_reactions(beams, base_load, tol):
    """base_load[id] = (DL kN, LL kN) UDL totals on each beam (slab + wall + self + stair). Secondary beams hand their end
    reactions to the carrier as point loads. returns {id: {'ra':(dl,ll),'rb':(dl,ll),'pts':[(t,dl,ll)], 'unsupported':[ends]}}"""
    by = dict([(_g24_b['id'], _g24_b) for _g24_b in beams])
    memo = {}
    carriers = {}
    unsup = {}
    for b in beams:
        for e in ('a', 'b'):
            if b['end_' + e] == 'BEAM':
                c, t = _sga_carrier(beams, b, e, tol)
                carriers[(b['id'], e)] = (c, t)
                if c is None:
                    unsup.setdefault(b['id'], []).append(e)
    incoming = {}
    for (bid, e), (c, t) in carriers.items():
        if c is not None:
            incoming.setdefault(c['id'], []).append((bid, e, t))

    def react(bid, stack):
        if bid in memo:
            return memo[bid]
        if bid in stack:
            return {'ra': (0.0, 0.0), 'rb': (0.0, 0.0), 'pts': [], 'cycle': True}
        stack = stack + [bid]
        dl, ll = base_load.get(bid, (0.0, 0.0))
        ra = [dl / 2.0, ll / 2.0]
        rb = [dl / 2.0, ll / 2.0]
        pts = []
        for (sid, e, t) in incoming.get(bid, []):
            r = react(sid, stack)
            R = r['ra'] if e == 'a' else r['rb']
            pts.append((t, R[0], R[1]))
            ra[0] += R[0] * (1.0 - t)
            ra[1] += R[1] * (1.0 - t)
            rb[0] += R[0] * t
            rb[1] += R[1] * t
        out = {'ra': tuple(ra), 'rb': tuple(rb), 'pts': pts}
        if bid in unsup:
            out['unsupported'] = unsup[bid]
        memo[bid] = out
        return out
    res = {}
    for b in beams:
        res[b['id']] = react(b['id'], [])
    return res, unsup


def sg_analyse(geo, user_settings=None):
    """MAIN entry. geo: geometry dict, user_settings: overrides of SG_SETTINGS. returns the full result dict (JSON friendly)"""
    S = sg_merge_settings(user_settings)
    C = S['country']
    opt = {}
    for k in SG_DEFAULTS:                  # (loop, not dict(generator): IronPython on .NET 8 fails with 'Sequence contains no elements' here)
        if k in S:
            opt[k] = S[k]
    R = {'settings': S, 'status': PRELIM_STATUS, 'disclaimer': DISCLAIMER, 'checks': [], 'notes': [], 'warnings': [], 'missing': []}
    lay = sg_generate_layout(geo, opt)
    R['layout'] = lay
    R['notes'] += lay.get('notes', [])
    R['warnings'] += lay.get('warnings', [])
    if not lay['ok'] or not lay['cols']:
        R['ok'] = False
        return R
    R['ok'] = True
    tol = lay['options']['tol']
    levels, ln = sg_levels(geo, S)
    R['levels'] = levels
    R['notes'] += ln
    n = len(levels) - 1
    beams, cols, panels, holes = lay['beams'], lay['cols'], lay['panels'], lay['holes']
    ang = lay['angle']
    # ---- libraries ---------------------------------------------------------------------------------------------
    for k in ('gamma_rcc', 'gamma_brick', 'gf_dl', 'gf_ll'):
        if lib(C, k) is None:
            R['missing'].append('library item "%s" missing for country %s - load / member checks depending on it are NOT CHECKED' % (k, C))
    if R['missing']:
        R['ok'] = False
        return R
    gam = libv(C, 'gamma_rcc')
    wmat = 'gamma_block' if str(S['wall_material']).startswith('bl') else 'gamma_brick'
    gwall = libv(C, wmat, 19.0)
    gf_d, gf_l = libv(C, 'gf_dl'), libv(C, 'gf_ll')
    fck, fy = float(S['fck']), float(S['fy'])
    ratio = libv(C, 'slab_oneway_ratio', 2.0)
    # ---- slab thickness proposal ----------------------------------------------------------------------------------
    lx_max = max([p['lx'] for p in panels] or [3000.0]) / 1000.0
    t_slab = S['slab_t'] or sg_slab_thickness(C, lx_max, S['slab_support'])
    R['slab'] = {'t': t_slab, 'lx_max': lx_max, 'proposed': S['slab_t'] is None, 'checks': []}
    if t_slab is None:
        t_slab = 150.0
        R['notes'].append('Slab thickness could not be proposed (library) - 150 mm ASSUMED.')
    sl_checks = []
    for p in panels:
        sl_checks += sg_slab_check(C, p['lx'] / 1000.0, p['ly'] / 1000.0, t_slab, S['slab_support'], cid='SLAB.' + p['id'])
    R['slab']['checks'] = sl_checks
    R['checks'] += sl_checks
    # ---- loads per level class --------------------------------------------------------------------------------------
    def zone_of(p):
        for r in geo.get('rooms', []):
            pl = [sg_rot(q, -ang) for q in r.get('poly', [])]
            if pl and sg_in_poly(p, pl):
                return _sga_room_zone(r.get('name'))
        return 'room'
    use = S['use']
    ll_room, s1, r1 = sg_live(C, use, 'room')
    ll_cor, _s, _r = sg_live(C, use, 'corridor')
    ll_bal, _s, _r = sg_live(C, use, 'balcony')
    ll_roof, s2, r2 = sg_live(C, use, 'roof_access')
    if ll_room is None:
        R['missing'].append('imposed load for building use "%s" - %s' % (use, r1))
        R['ok'] = False
        return R
    dl_floor, rows_f = sg_floor_dead(C, t_slab, 'floor')
    dl_roof, rows_r = sg_floor_dead(C, t_slab, 'roof')
    R['load_rows'] = {'floor_dead': rows_f, 'roof_dead': rows_r, 'll_room': (ll_room, s1, r1), 'll_roof': (ll_roof, s2, r2)}
    dl_stair = 0.15 * gam * 1.15 + libv(C, 'dl_stair_extra', 1.5)       # waist 150 mm x slope factor 1.15 (ASSUMPTION) + steps / finish
    ll_stair = ll_cor if ll_cor is not None else ll_room
    classes = {}
    cls_of = ['plinth'] + ['floor'] * max(0, n - 1) + (['roof'] if n >= 1 else [])
    if n == 1:
        cls_of = ['plinth', 'roof']
    storey_h = dict([(_g23_l['j'], _g23_l['h']) for _g23_l in levels])
    for cname in sorted(set(cls_of)):
        j = cls_of.index(cname)
        if cname == 'plinth':
            classes[cname] = {'j': 0, 'slab': dict([(_g22_b['id'], {'dl': 0.0, 'll': 0.0, 'mdl': 0.0, 'mll': 0.0}) for _g22_b in beams]), 'stair': {}}
            continue
        wd = dl_roof if cname == 'roof' else dl_floor
        lls = {'room': ll_roof if cname == 'roof' else ll_room, 'corridor': ll_roof if cname == 'roof' else (ll_cor if ll_cor is not None else ll_room),
               'balcony': ll_roof if cname == 'roof' else (ll_bal if ll_bal is not None else ll_room)}
        sb = sg_slab_to_beams(panels, beams, wd, lls, zone_of, tol, ratio)
        if cname == 'roof':
            st = sg_opening_loads(holes, beams, dl_roof, ll_roof or 0.0, tol)       # stair opening is roofed over at the top
        else:
            st = sg_opening_loads(holes, beams, dl_stair, ll_stair, tol, 'stair')
        classes[cname] = {'j': j, 'slab': sb, 'stair': st}
    # ---- beam sizing per class (2 passes: wall height depends on the beam depth) -------------------------------------------
    sizes = {}                      # (loops, not nested generator expressions: IronPython on .NET 8 fails on those inside this long function)
    for cname in classes:
        sizes[cname] = {}
        for b in beams:
            sizes[cname][b['id']] = (S['beam_b_min'], 450.0)
    designs = {}
    results = {}
    for _pass in range(3):
        for cname, cd in classes.items():
            j = cd['j']
            base = {}
            wallu = {}
            for b in beams:
                bw, D = sizes[cname][b['id']]
                L_ = b['len'] / 1000.0
                sb = cd['slab'][b['id']]
                stl = cd['stair'].get(b['id'], {'dl': 0.0, 'll': 0.0})
                self_w = sg_beam_self(bw, D, gam, t_slab if cname != 'plinth' else 0.0)
                wall = 0.0
                if b['wall_t'] > 0:
                    if cname == 'roof':
                        hh = S['parapet_mm'] if b['ext'] else 0.0
                    else:
                        hh = max(0.0, storey_h.get(j + 1, S['floor_h']) - D)
                    wall = sg_wall_line_load(b['wall_t'], hh, gwall, 24.0, b['open_frac'], libv(C, 'gamma_mortar', 20.4))
                wallu[b['id']] = wall
                base[b['id']] = (sb['dl'] + stl['dl'] + (self_w + wall) * L_, sb['ll'] + stl['ll'])
            rx, unsup = sg_reactions(beams, base, tol)
            results[cname] = (base, rx, unsup)
            for b in beams:
                bid = b['id']
                L_ = b['len'] / 1000.0
                r = rx[bid]
                sb = cd['slab'][bid]
                stl = cd['stair'].get(bid, {'dl': 0.0, 'll': 0.0})
                pts = r['pts']
                # carried beams = point loads; equivalent UDLs: moment P t(1-t) L = w L^2/8 ; shear P max(t,1-t) = w L/2
                pm_dl = sum([8.0 * _g21_p[1] * _g21_p[0] * (1.0 - _g21_p[0]) / L_ for _g21_p in pts])
                pm_ll = sum([8.0 * _g20_p[2] * _g20_p[0] * (1.0 - _g20_p[0]) / L_ for _g20_p in pts])
                ps_dl = sum([2.0 * _g19_p[1] * max(_g19_p[0], 1.0 - _g19_p[0]) / L_ for _g19_p in pts])
                ps_ll = sum([2.0 * _g18_p[2] * max(_g18_p[0], 1.0 - _g18_p[0]) / L_ for _g18_p in pts])
                tslab = t_slab if cname != 'plinth' else 0.0

                def fn(bw_, D_, sb=sb, stl=stl, L_=L_, wall=wallu[bid], tslab=tslab, pm_dl=pm_dl, pm_ll=pm_ll, ps_dl=ps_dl, ps_ll=ps_ll):
                    sw = sg_beam_self(bw_, D_, gam, tslab)
                    fixed_dl = stl['dl'] / L_ + wall + sw
                    fixed_ll = stl['ll'] / L_
                    sh = gf_d * (sb['dl'] / L_ + fixed_dl + ps_dl) + gf_l * (sb['ll'] / L_ + fixed_ll + ps_ll)
                    mo = gf_d * (sb['mdl'] / L_ + fixed_dl + pm_dl) + gf_l * (sb['mll'] / L_ + fixed_ll + pm_ll)
                    return sh, mo
                sup = 'CONT' if (b['end_a'] == 'COL' and b['end_b'] == 'COL' and b['kind'] == 'primary') else 'SS'
                bmin = S['beam_b_min'] if b['wall_t'] <= 0 else max(S['beam_b_min'], min(b['wall_t'], 300.0))
                bsel, Dsel, des = sg_propose_beam(C, L_, fn, fck, fy, bmin, sup)
                sizes[cname][bid] = (bsel, Dsel)
                designs[(cname, bid)] = des
    # ---- beam size per segment = governing over classes (floor/roof) so the same beam size is modelled on every floor ---------------
    beam_out = []
    chk = R['checks']
    for b in beams:
        per = {}
        for cname in classes:
            bw, D = sizes[cname][b['id']]
            per[cname] = (bw, D)
        fl = per.get('floor') or per.get('roof')
        gov = max([v for k, v in per.items() if k != 'plinth'] or [(S['beam_b_min'], 450.0)], key=lambda v: v[1])
        r_ = {'id': b['id'], 'kind': b['kind'], 'len': b['len'], 'wa': b['wa'], 'wb': b['wb'], 'end_a': b['end_a'], 'end_b': b['end_b'],
              'ca': b.get('ca'), 'cb': b.get('cb'), 'why': b.get('why', ''), 'plinth': per.get('plinth', gov), 'floor': per.get('floor', gov),
              'roof': per.get('roof', gov), 'size': gov}
        for cname in classes:
            des = designs[(cname, b['id'])]
            for c in des['checks']:
                c = dict(c)
                c['id'] = '%s.%s.%s' % (b['id'], cname, c['id'].split('.')[-1])
                c['name'] = '%s (%s level)' % (c['name'], cname)
                chk.append(c)
        beam_out.append(r_)
    R['beams'] = beam_out
    # ---- column take-down ---------------------------------------------------------------------------------------------------
    cmap = dict([(_g17_c['id'], _g17_c) for _g17_c in cols])
    cost = dict([(_g16_c['id'], dict([(_g15_j, [0.0, 0.0]) for _g15_j in range(0, n + 1)])) for _g16_c in cols])      # reaction at column from beams of level j: [dl, ll]
    contf = S['cont_factor']
    unsupported_total = 0
    for cname, (base, rx, unsup) in results.items():
        for b in beams:
            r = rx[b['id']]
            for e, cid, R_ in (('a', b.get('ca'), r['ra']), ('b', b.get('cb'), r['rb'])):
                if cid is None:
                    continue
                # continuity amplification: the beam continues past the column when another beam of the same line starts here
                cont = any([(_g14_o is not b) and _g14_o['fam'] == b['fam'] and (_g14_o.get('ca') == cid or _g14_o.get('cb') == cid) for _g14_o in beams])
                f = contf if cont else 1.0
                for j in range(0, n + 1):
                    if cls_of[j] == cname:
                        cost[cid][j][0] += R_[0] * f
                        cost[cid][j][1] += R_[1] * f
        unsupported_total += sum([len(_g13_v) for _g13_v in unsup.values()])
    R['unsupported_beam_ends'] = unsupported_total
    # column sizes per storey s (1..n): carries beams of levels s..n
    col_out = []
    wmax = {}
    for c in cols:
        wt = 0.0
        for b in beams:
            if (b.get('ca') == c['id'] or b.get('cb') == c['id']) and b['wall_t'] > wt:
                wt = b['wall_t']
                c['h_along'] = b['fam']
        c['wall_t'] = wt
    redu_info = []
    sizes_col = {}
    prev_size = None
    for c in cols:
        stor = []
        for s in range(n, 0, -1):         # top storey first so sizes only grow downwards
            dl = sum([cost[c['id']][_g12_j][0] for _g12_j in range(s, n + 1)])
            ll = sum([cost[c['id']][_g11_j][1] for _g11_j in range(s, n + 1)])
            floors_carried = n - s + 1
            if S['ll_reduction']:
                red = sg_ll_reduction_pct(C, floors_carried)
                ll_floors = sum([cost[c['id']][_g10_j][1] for _g10_j in range(s, n)])      # roof (level n) is not reduced
                ll = (ll - ll_floors) + ll_floors * (1.0 - red / 100.0)
            self_w = 0.0
            Hc = storey_h.get(s, S['floor_h'])
            bb, hh = (None, None)
            for it in range(3):
                Pdl = dl + self_w
                Pu, Ps, _a, _b, _rows = sg_factored(C, Pdl, ll)
                if Pu is None:
                    break
                size = sg_propose_column(C, Pu, Hc - 400.0, fck, fy, c['wall_t'] if c['wall_t'] >= S['col_min'] else None, S['col_min'], 25.0, S['col_strict'])
                if size is None:
                    break
                bb, hh = size
                self_w = 0.0
                for q in range(s, n + 1):
                    self_w += bb * hh / 1e6 * storey_h.get(q, S['floor_h']) / 1000.0 * gam
            stor.append({'storey': s, 'level_from': levels[s - 1]['name'], 'level_to': levels[s]['name'], 'Pdl': dl + self_w, 'Pll': ll,
                         'Pu': Pu, 'Ps': Ps, 'b': bb, 'h': hh, 'H': Hc})
        stor.sort(key=lambda x: x['storey'])
        # sizes can only stay equal or increase downwards
        for i in range(1, len(stor)):
            top = stor[i - 1]
        for i in range(len(stor) - 2, -1, -1):
            up, me = stor[i + 1], stor[i]
            if me['b'] is not None and up['b'] is not None:
                if me['b'] < up['b']:
                    me['b'] = up['b']
                if me['h'] < up['h']:
                    me['h'] = up['h']
        # plinth level beam reactions add to the foundation load (they do not go up the column)
        plinth_dl, plinth_ll = cost[c['id']][0]
        dl0 = stor[0]['Pdl'] + plinth_dl
        ll0 = stor[0]['Pll'] + plinth_ll
        Pu0, Ps0, _a, _b, _rows = sg_factored(C, dl0, ll0)
        co = {'id': c['id'], 'x': c['x'], 'y': c['y'], 'type': c['type'], 'reason': c['reason'], 'perimeter': c['perimeter'], 'storeys': stor,
              'foundation': {'Pdl': dl0, 'Pll': ll0, 'Pu': Pu0, 'Ps': Ps0}, 'h_along': c.get('h_along', 'Y'), 'wall_t': c['wall_t'], 'existing': c.get('existing', False)}
        for st in stor:
            if st['b'] is None:
                continue
            cks, ptq = sg_col_check(C, st['Pu'], st['b'], st['h'], st['H'] - 400.0, fck, fy, None, S['col_strict'], '%s.S%d' % (c['id'], st['storey']))
            for k_ in cks:
                chk.append(k_)
            st['pt_req'] = ptq
        col_out.append(co)
    R['columns'] = col_out
    # ---- tributary area cross-check (Thiessen) -------------------------------------------------------------------------------
    plate_pts = []
    xs = [p[0] for pl in lay['plate_polys'] for p in pl]
    ys = [p[1] for pl in lay['plate_polys'] for p in pl]
    if xs:
        area = (max(xs) - min(xs)) * (max(ys) - min(ys)) / 1e6
        step = max(250.0, math.sqrt(max(area, 1.0) / 6000.0) * 1000.0)
        x = min(xs) + step / 2.0
        while x < max(xs):
            y = min(ys) + step / 2.0
            while y < max(ys):
                if any([sg_in_poly((x, y), _g9_pl) for _g9_pl in lay['plate_polys']]):
                    plate_pts.append((x, y))
                y += step
            x += step
        trib = sg_tributary([(c['lx'], c['ly']) for c in cols], plate_pts, [h['poly'] for h in holes], step)
        tot_trib = sum(trib)
        w_fl = (dl_floor or 0.0) + (ll_room or 0.0)
        for c, a in zip(col_out, trib):
            c['trib_area'] = a
            s_ = c['storeys'][-1]
            floor_rx = sum([cost[c['id']][_g8_j][0] + cost[c['id']][_g8_j][1] for _g8_j in range(1, max(2, n))])       # reaction of ONE typical floor (j = 1)
            c['trib_check'] = {'area_m2': a, 'slab_only_kN': a * w_fl}
        R['trib_total'] = tot_trib
    # ---- equilibrium (load path) check ---------------------------------------------------------------------------------------
    applied = 0.0
    for cname, (base, rx, unsup) in results.items():
        cnt = sum([1 for _g7_j in range(0, n + 1) if cls_of[_g7_j] == cname])
        applied += cnt * sum([_g6_v[0] + _g6_v[1] for _g6_v in base.values()])
    carried = 0.0
    for cname, (base, rx, unsup) in results.items():
        cnt = sum([1 for _g5_j in range(0, n + 1) if cls_of[_g5_j] == cname])
        for b in beams:
            r = rx[b['id']]
            if b.get('ca') is not None:
                carried += cnt * (r['ra'][0] + r['ra'][1])
            if b.get('cb') is not None:
                carried += cnt * (r['rb'][0] + r['rb'][1])
    # beam-on-beam points are already inside ra/rb of the carriers, so compare against applied load directly
    R['equilibrium'] = {'applied_kN': applied, 'to_columns_kN': carried}
    # ---- seismic (input-driven only) --------------------------------------------------------------------------------------------
    sz = S['seismic']
    if all([sz.get(_g4_k) is not None for _g4_k in ('Z', 'I', 'R', 'SaG')]):
        frac = libv(C, 'seis_ll_frac')
        Wl, hl = [], []
        for j in range(1, n + 1):
            dlj = sum([results[cls_of[j]][0][_g3_b['id']][0] for _g3_b in beams])
            llj = sum([results[cls_of[j]][0][_g2_b['id']][1] for _g2_b in beams])
            wll = 0.0 if j == n else (frac['le3'] if (ll_room or 0) <= 3.0 else frac['gt3']) * llj
            Wl.append(dlj + wll)
            hl.append((levels[j]['elev'] - levels[0]['elev']) / 1000.0)
        R['seismic'] = sg_seismic(Wl, hl, sz['Z'], sz['I'], sz['R'], sz['SaG'])
        R['seismic']['inputs'] = dict(sz)
    else:
        R['seismic'] = None
    R['n'] = n
    R['cls_of'] = cls_of
    R['dl'] = {'floor': dl_floor, 'roof': dl_roof, 'stair': dl_stair, 'll_room': ll_room, 'll_roof': ll_roof}
    # ---- foundations ----------------------------------------------------------------------------------------------------------
    R['footings'] = sg_design_footings(R, S, lay)
    return R


def sg_design_footings(R, S, lay):
    """isolated footings (+ combined for overlapping pairs). NO soil data -> no sizes (reason given)."""
    C = S['country']
    soil = S['soil']
    ok, miss = sg_soil_ok(soil)
    out = {'ok': ok, 'missing': miss, 'items': [], 'combined': [], 'advice': [], 'checks': [], 'overlaps': []}
    if not ok:
        out['advice'].append('FOOTINGS NOT SIZED - missing: ' + '; '.join(miss) + '. Soil bearing capacity and founding depth are mandatory inputs from a geotechnical report; the tool never assumes them.')
        return out
    sbc = float(soil['sbc'])
    fck, fy = float(S['fck']), float(S['fy'])
    items = []
    for c in R['columns']:
        s1 = c['storeys'][0]
        P = c['foundation']
        if s1['b'] is None or P['Pu'] is None:
            continue
        pl = sg_footing_plan(C, P['Ps'], sbc, s1['b'] if c['h_along'] else s1['b'], s1['h'])
        des = sg_footing_design(C, P['Pu'], pl['L'], pl['B'], s1['b'], s1['h'], fck, fy)
        it = {'id': 'F-' + c['id'], 'col': c['id'], 'x': c['x'], 'y': c['y'], 'L': pl['L'], 'B': pl['B'], 'D': des['D'], 'Ps': P['Ps'], 'Pu': P['Pu'],
              'pressure': pl['pressure'], 'allow': sbc, 'ast_long': des.get('ast_long'), 'ast_short': des.get('ast_short'), 'checks': des['checks'],
              'h_along': c['h_along'], 'col_b': s1['b'], 'col_h': s1['h']}
        it['checks'].append(sg_chk('%s.bearing' % it['id'], 'footing bearing pressure', 'PASS' if pl['pressure'] <= sbc + 1e-6 else 'FAIL',
                                   '%.0f kN/m2 (service load +%.0f%% self-weight allowance) vs allowable %.0f kN/m2 as typed by the user' % (
                                       pl['pressure'], 100 * pl['allow'], sbc), C, ['ftg_self_weight_frac']))
        items.append(it)
    # overlap detection in world coordinates -> footings oriented along the local frame; boxes are axis aligned in LOCAL frame
    ang = lay['angle']
    loc = []
    for it in items:
        x, y = sg_rot((it['x'], it['y']), -ang)
        loc.append({'id': it['id'], 'x': x, 'y': y, 'L': it['L'], 'B': it['B']})
    # footing long side follows the column's h direction (X family walls run along y -> h along y)
    for l_, it in zip(loc, items):
        if it['h_along'] == 'Y':          # line family Y = wall along x: h along x
            l_['L'], l_['B'] = it['L'], it['B']
        else:
            l_['L'], l_['B'] = it['B'], it['L']
    ov = sg_overlaps(loc, 150.0)
    out['overlaps'] = ov
    byid = dict([(_g1_i['id'], _g1_i) for _g1_i in items])
    used = set()
    for a, b, gap in ov:
        if a in used or b in used:
            continue
        ia, ib = byid[a], byid[b]
        la = [l for l in loc if l['id'] == a][0]
        lb = [l for l in loc if l['id'] == b][0]
        cb = sg_combined(C, {'x': la['x'], 'y': la['y'], 'half': max(ia['col_b'], ia['col_h']) / 2.0},
                         {'x': lb['x'], 'y': lb['y'], 'half': max(ib['col_b'], ib['col_h']) / 2.0}, ia['Ps'], ib['Ps'], sbc)
        if cb is None:
            continue
        cb['members'] = [a, b]
        cb['Ps'] = ia['Ps'] + ib['Ps']
        cb['Pu'] = ia['Pu'] + ib['Pu']
        cb['wx'], cb['wy'] = sg_rot((cb['cx'], cb['cy']), ang)
        cb['ang'] = ang + math.atan2(cb['uy'], cb['ux'])
        out['combined'].append(cb)
        used.update([a, b])
    out['items'] = [i for i in items if i['id'] not in used]
    out['consumed'] = sorted(used)
    out['advice'] += sg_foundation_advice(C, lay['plate_area'], [{'L': i['L'], 'B': i['B']} for i in items], ov)
    rest = [x for x in ov if x[0] not in used or x[1] not in used]
    if len(ov) > len(out['combined']):
        out['advice'].append('More than two footings overlap in a cluster: use strip footings or a raft - not designed by this tool.')
    out['advice'].append('Footing plan size uses SERVICE load + %.0f %% allowance for self weight / backfill [ASSUMPTION]; thickness from one-way shear and punching shear only; '
                         'bending steel quantities are INDICATIVE. Eccentricity / moments, groundwater, settlement, uplift and plot-boundary limits are NOT CHECKED.' % (100 * libv(C, 'ftg_self_weight_frac', 0.1)))
    return out
