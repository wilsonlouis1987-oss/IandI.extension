# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - load engine (pure Python; needs sg_codes.py in the same namespace)
#  Units: lengths mm unless the name says _m; loads kN, kN/m, kN/m2; stresses N/mm2.
#  Each function returns the number AND the list of library keys / sources it used, so the report can show them.
# =====================================================================


def sg_floor_dead(country, slab_t_mm, kind='floor'):
    """dead load on a slab (kN/m2): self weight + finishes + services (+ partitions on floors).
    returns (total, rows) rows = [(label, value, source, ref)]"""
    rows = []
    g = lib(country, 'gamma_rcc')
    if g is None:
        return None, [('slab self weight', None, 'MISSING', 'gamma_rcc missing from the library')]
    rows.append(('slab self weight %.0f mm x %.1f kN/m3' % (slab_t_mm, g['value']), slab_t_mm / 1000.0 * g['value'], g['source'], g['ref']))
    keys = ['dl_roof_finish', 'dl_ceiling_services'] if kind == 'roof' else ['dl_floor_finish', 'dl_ceiling_services', 'dl_partition']
    for k in keys:
        it = lib(country, k)
        if it is None:
            rows.append((k, None, 'MISSING', k + ' missing from the library'))
        else:
            rows.append((k, it['value'], it['source'], it['ref']))
    tot = sum(r[1] for r in rows if r[1] is not None)
    return tot, rows


def sg_live(country, use, zone='room'):
    """imposed load kN/m2 for a building use and zone ('room','corridor','balcony','roof_access','roof_noaccess').
    returns (value or None, source, ref)"""
    use = str(use or '').lower()
    if zone == 'roof_access':
        key = 'll_roof_access'
    elif zone == 'roof_noaccess':
        key = 'll_roof_noaccess'
    elif use.startswith('res'):
        key = {'room': 'll_residential', 'corridor': 'll_residential_corridor', 'balcony': 'll_balcony'}.get(zone, 'll_residential')
    elif use.startswith('off'):
        key = 'll_office_corridor' if zone == 'corridor' else 'll_office'
    elif use.startswith('com'):
        key = 'll_commercial'
    elif use.startswith('hos'):
        key = 'll_hospital'
    else:
        return None, 'MISSING', 'no imposed-load value for use "%s" (storage / industrial / assembly: type the value from IS 875 Part 2 yourself)' % use
    it = lib(country, key)
    if it is None:
        return None, 'MISSING', key + ' missing from the library'
    return it['value'], it['source'], it['ref']


def sg_ll_reduction_pct(country, n_floors):
    """% reduction of imposed load on a column carrying n floors (incl. roof). 0 when the table is missing."""
    t = libv(country, 'll_reduction_table')
    if not t:
        return 0.0
    pct = 0.0
    for n, p in t:
        if n_floors >= n:
            pct = p
    return pct


def sg_wall_line_load(t_mm, h_mm, gamma, plaster_mm=24.0, open_frac=0.0, plaster_gamma=20.4):
    """kN/m of wall: brick/block + plaster both sides (plaster_mm total), minus an opening fraction. TEXTBOOK (weight = volume x unit weight)"""
    t, h = t_mm / 1000.0, h_mm / 1000.0
    w = (t * gamma + plaster_mm / 1000.0 * plaster_gamma) * h
    return w * (1.0 - open_frac)


def sg_beam_self(b_mm, h_mm, gamma, slab_t_mm=0.0):
    """kN/m beam self weight (web below the slab if slab_t given). TEXTBOOK"""
    return b_mm / 1000.0 * max(0.0, (h_mm - slab_t_mm)) / 1000.0 * gamma


def sg_panel_to_beams(w, lx_m, ly_m, oneway_ratio=2.0):
    """Slab panel load w (kN/m2) lx<=ly -> equivalent UDL (kN/m) on the supporting beams.
    TEXTBOOK 45-degree load distribution (e.g. Pillai & Menon, Reinforced Concrete Design):
      two-way (ly/lx <= ratio): short-span beam  shear-equivalent w lx/4 , moment-equivalent w lx/3
                                long-span beam   shear-equivalent w lx (2-m)/4 , moment-equivalent w lx (3-m^2)/6 , m = lx/ly
      one-way (ly/lx >  ratio): the two LONG edges carry w lx/2, the short edges nothing.
    returns dict"""
    lx, ly = min(lx_m, ly_m), max(lx_m, ly_m)
    if lx <= 0:
        return {'mode': 'NONE', 'short_shear': 0.0, 'short_mom': 0.0, 'long_shear': 0.0, 'long_mom': 0.0, 'lx': lx, 'ly': ly, 'ratio': 0.0}
    r = ly / lx
    if r > oneway_ratio:
        q = w * lx / 2.0
        return {'mode': 'ONE-WAY', 'short_shear': 0.0, 'short_mom': 0.0, 'long_shear': q, 'long_mom': q, 'lx': lx, 'ly': ly, 'ratio': r}
    m = lx / ly
    return {'mode': 'TWO-WAY', 'short_shear': w * lx / 4.0, 'short_mom': w * lx / 3.0,
            'long_shear': w * lx * (2.0 - m) / 4.0, 'long_mom': w * lx * (3.0 - m * m) / 6.0, 'lx': lx, 'ly': ly, 'ratio': r}


def sg_factored(country, DL, LL):
    """ultimate load (collapse limit state, DL+IL) and service load. returns (Pu, Ps, gf_dl, gf_ll, rows)"""
    a, b, c, d = lib(country, 'gf_dl'), lib(country, 'gf_ll'), lib(country, 'gs_dl'), lib(country, 'gs_ll')
    if a is None or b is None:
        return None, DL + LL, None, None, ['load factors missing from the library -> factored load NOT CHECKED']
    return (a['value'] * DL + b['value'] * LL, (c['value'] if c else 1.0) * DL + (d['value'] if d else 1.0) * LL, a['value'], b['value'],
            [a['ref'] + ' [' + a['source'] + ']'])


def sg_seismic(W_list, h_list, Z, I, R, SaG):
    """INPUT-DRIVEN coefficient method (formula structure only; every parameter is typed by the user, no defaults):
       Ah = (Z/2)(Sa/g)/(R/I) ; VB = Ah * W ; Qi = VB Wi hi^2 / sum(Wj hj^2).
       W_list: seismic weight of each storey (kN), h_list: height of each floor above base (m).  returns dict or None"""
    if None in (Z, I, R, SaG) or R == 0:
        return None
    Ah = (Z / 2.0) * SaG / (R / float(I))
    W = sum(W_list)
    VB = Ah * W
    den = sum(w * h * h for w, h in zip(W_list, h_list))
    Q = [VB * w * h * h / den if den > 0 else 0.0 for w, h in zip(W_list, h_list)]
    return {'Ah': Ah, 'W': W, 'VB': VB, 'Q': Q}
