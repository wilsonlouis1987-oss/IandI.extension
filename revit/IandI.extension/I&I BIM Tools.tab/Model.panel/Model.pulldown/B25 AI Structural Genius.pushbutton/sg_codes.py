# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - code / reference library            (pure Python, IronPython 2.7 + CPython 3)
#
#  Every number the engine uses sits in a library item with a SOURCE TAG:
#    OFFICIAL    value / clause read in a public copy of the standard (law.resource.org PDF, text-extracted, OCR noise
#                possible) on 2026-11-24.  Still: confirm in the CURRENT edition + amendments before relying on it.
#    SECONDARY   value found only in secondary sources (design handbooks, university notes, software help pages);
#                the standard itself was not read for it.  Clause number given only if the sources agree.
#    TEXTBOOK    standard engineering mechanics (e.g. w*L^2/8) - no code clause needed.
#    ASSUMPTION  an editable default chosen by this tool (NOT from a code).  Change it in the window / Dynamo input.
#    PROPOSAL    something this tool proposes (sizes, layouts) - never an approved design.
#    UNVERIFIED  could not be verified - used only as a provisional placeholder; every check that uses it is flagged.
#  The engine NEVER invents a clause number: where a clause was not verified the 'ref' says so.
#
#  Modules of this tool share ONE namespace (they are exec'd one after another, or pasted into one Dynamo node), so
#  there are no imports between them; private helpers start with an underscore + module prefix.
# =====================================================================
import math
import json

PRELIM_STATUS = 'PRELIMINARY PROPOSAL - NOT CHECKED BY A STRUCTURAL ENGINEER'
DISCLAIMER = ('AI STRUCTURAL GENIUS assists structural engineers and does not replace them. Every size, layout and number '
              'here is a PROPOSAL from simplified hand-calculation methods (no frame analysis). Final design, reinforcement '
              'detailing, code compliance and construction approval need sign-off by a qualified structural engineer using '
              'real geotechnical data and the current edition of the governing codes.')

VERIF_TEXT = {
    'OFFICIAL': 'read in a public copy of the standard (confirm current edition)',
    'SECONDARY': 'secondary source only - standard not read for this value',
    'TEXTBOOK': 'standard engineering mechanics',
    'ASSUMPTION': 'tool default - editable assumption, not from a code',
    'PROPOSAL': 'proposal by this tool',
    'UNVERIFIED': 'UNVERIFIED - confirm in the current edition before use',
}


def sg_item(value, unit, source, ref, note=''):
    return {'value': value, 'unit': unit, 'source': source, 'ref': ref, 'note': note}


def _sgc_india():
    L = {}
    I = sg_item
    # ---- unit weights (IS 875 Part 1) -------------------------------------------------------------------------
    L['gamma_rcc'] = I(25.0, 'kN/m3', 'SECONDARY', 'IS 875 (Part 1) Table 1 - reinforced cement concrete',
                       'public-copy table rows depend on steel % and were not cleanly readable; 25 kN/m3 is the commonly quoted design value')
    L['gamma_mortar'] = I(20.4, 'kN/m3', 'OFFICIAL', 'IS 875 (Part 1) Table 1 - cement mortar / cement plaster')
    L['gamma_brick'] = I(19.0, 'kN/m3', 'SECONDARY', 'IS 875 (Part 1) Table 1 - masonry brick',
                         'secondary sources quote 19 and 20 kN/m3; row not readable in the public copy - EDIT to your brick')
    L['gamma_block'] = I(8.0, 'kN/m3', 'ASSUMPTION', '-', 'hollow / AAC block wall - edit to your block')
    L['gamma_steel'] = I(78.5, 'kN/m3', 'TEXTBOOK', '-')
    # ---- dead load allowances (not code values) ----------------------------------------------------------------
    L['dl_floor_finish'] = I(1.0, 'kN/m2', 'ASSUMPTION', '-', 'tiles + screed allowance')
    L['dl_ceiling_services'] = I(0.5, 'kN/m2', 'ASSUMPTION', '-')
    L['dl_partition'] = I(1.0, 'kN/m2', 'ASSUMPTION', '-', 'movable / light partition allowance on floors (set 0 if all walls are modelled)')
    L['dl_roof_finish'] = I(1.5, 'kN/m2', 'ASSUMPTION', '-', 'terrace waterproofing + brick-bat coba + finish')
    L['dl_stair_extra'] = I(1.5, 'kN/m2', 'ASSUMPTION', '-', 'steps + finishes on top of the waist slab')
    # ---- imposed loads (IS 875 Part 2) -------------------------------------------------------------------------
    L['ll_residential'] = I(2.0, 'kN/m2', 'OFFICIAL', 'IS 875 (Part 2) Table 1, residential: rooms and kitchens')
    L['ll_residential_corridor'] = I(3.0, 'kN/m2', 'OFFICIAL', 'IS 875 (Part 2) Table 1, residential: corridors, passages, staircases')
    L['ll_balcony'] = I(3.0, 'kN/m2', 'OFFICIAL', 'IS 875 (Part 2) Table 1, residential: balconies')
    L['ll_office'] = I(2.5, 'kN/m2', 'SECONDARY', 'IS 875 (Part 2) Table 1, offices (table row not readable in the public copy)')
    L['ll_office_corridor'] = I(4.0, 'kN/m2', 'SECONDARY', 'IS 875 (Part 2) Table 1, business: corridors / stairs')
    L['ll_commercial'] = I(4.0, 'kN/m2', 'UNVERIFIED', 'IS 875 (Part 2) Table 1, mercantile - UNVERIFIED - confirm in the current edition')
    L['ll_hospital'] = I(2.0, 'kN/m2', 'UNVERIFIED', 'IS 875 (Part 2) Table 1, institutional wards - UNVERIFIED - confirm in the current edition')
    L['ll_roof_access'] = I(1.5, 'kN/m2', 'OFFICIAL', 'IS 875 (Part 2) Table 2, flat roof up to 10 deg, access provided')
    L['ll_roof_noaccess'] = I(0.75, 'kN/m2', 'OFFICIAL', 'IS 875 (Part 2) Table 2, flat roof up to 10 deg, access not provided')
    L['ll_reduction_table'] = I([[1, 0.0], [2, 10.0], [3, 20.0], [4, 30.0], [5, 40.0]], '% by floors carried', 'OFFICIAL',
                                'IS 875 (Part 2) clause 3.2 reduction of imposed load on columns / walls',
                                '5 to 10 floors: 40 %; not applied to beams; not applied when the load is >= 5 kN/m2; this tool does NOT apply it unless you switch it on')
    # ---- limit state factors (IS 456 Table 18) --------------------------------------------------------------------
    L['gf_dl'] = I(1.5, '-', 'OFFICIAL', 'IS 456:2000 Table 18, DL+IL, limit state of collapse')
    L['gf_ll'] = I(1.5, '-', 'OFFICIAL', 'IS 456:2000 Table 18, DL+IL, limit state of collapse')
    L['gs_dl'] = I(1.0, '-', 'OFFICIAL', 'IS 456:2000 Table 18, DL+IL, serviceability')
    L['gs_ll'] = I(1.0, '-', 'OFFICIAL', 'IS 456:2000 Table 18, DL+IL, serviceability')
    # ---- deflection / depth ------------------------------------------------------------------------------------
    L['ld_ss'] = I(20.0, '-', 'OFFICIAL', 'IS 456:2000 cl. 23.2.1 (a), simply supported, spans up to 10 m')
    L['ld_cont'] = I(26.0, '-', 'OFFICIAL', 'IS 456:2000 cl. 23.2.1 (a), continuous')
    L['ld_cant'] = I(7.0, '-', 'OFFICIAL', 'IS 456:2000 cl. 23.2.1 (a), cantilever')
    L['ld_modfactor'] = I(1.0, '-', 'ASSUMPTION', 'IS 456:2000 cl. 23.2.1 (c) / Fig. 4',
                          'tension-steel modification factor NOT computed - 1.0 is conservative (the real factor can be > 1)')
    # ---- flexure (Annex G) -------------------------------------------------------------------------------------
    L['xu_max_d'] = I({250: 0.53, 415: 0.48, 500: 0.46}, 'xu,max/d', 'OFFICIAL', 'IS 456:2000 cl. 38.1 note (fy 250 / 415 / 500)',
                      'OCR of the 250 value is faint (0.53 matches the usual figure); other fy: NOT CHECKED')
    L['stress_block'] = I({'a': 0.36, 'b': 0.42}, '-', 'OFFICIAL', 'IS 456:2000 cl. 38.1 / Annex G: 0.36 fck b xu, lever arm d - 0.42 xu')
    L['beam_ast_min_k'] = I(0.85, '-', 'SECONDARY', 'IS 456:2000 cl. 26.5.1.1 (a): As/(b d) >= 0.85 / fy')
    L['beam_pt_max'] = I(4.0, '% of b D', 'SECONDARY', 'IS 456:2000 cl. 26.5.1.1 (b)')
    # ---- shear (Table 19 / 20) ---------------------------------------------------------------------------------
    L['tau_c_pt'] = I([0.15, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50, 1.75, 2.00, 2.25, 2.50, 2.75, 3.00], '100As/bd', 'OFFICIAL',
                      'IS 456:2000 Table 19 rows (100As/bd)')
    L['tau_c'] = I({
        20: [0.28, 0.36, 0.48, 0.56, 0.62, 0.67, 0.72, 0.75, 0.79, 0.81, 0.82, 0.82, 0.82],
        25: [0.29, 0.36, 0.49, 0.57, 0.64, 0.70, 0.74, 0.78, 0.82, 0.85, 0.88, 0.90, 0.92],
        30: [0.29, 0.37, 0.50, 0.59, 0.66, 0.71, 0.76, 0.80, 0.84, 0.88, 0.91, 0.94, 0.96],
        35: [0.29, 0.37, 0.50, 0.59, 0.67, 0.73, 0.78, 0.82, 0.86, 0.90, 0.93, 0.96, 0.99],
        40: [0.30, 0.38, 0.51, 0.60, 0.68, 0.74, 0.79, 0.84, 0.88, 0.92, 0.95, 0.98, 1.01]},
        'N/mm2', 'OFFICIAL', 'IS 456:2000 Table 19 design shear strength of concrete (M20..M40 and above)',
        'read from the text-extracted public copy (some digits had OCR noise and were matched to the neighbouring cells); '
        'for 100As/bd below 0.15 use the 0.15 value, above 3.0 use the 3.0 value; M40 values are used for grades above M40')
    L['tau_c_max'] = I({15: 2.5, 20: 2.8, 25: 3.1, 30: 3.5, 35: 3.7, 40: 4.0}, 'N/mm2', 'OFFICIAL',
                       'IS 456:2000 Table 20 maximum shear stress (M40 value used above M40)')
    # ---- columns ---------------------------------------------------------------------------------------------
    L['col_pu_formula'] = I({'k_c': 0.4, 'k_s': 0.67}, '-', 'SECONDARY',
                            'IS 456:2000 cl. 39.3 short axially loaded member: Pu = 0.4 fck Ac + 0.67 fy Asc (valid when e_min <= 0.05 x lateral dimension)')
    L['col_pt_min'] = I(0.8, '% of gross area', 'OFFICIAL', 'IS 456:2000 cl. 26.5.3.1 (a)')
    L['col_pt_max'] = I(6.0, '% of gross area', 'OFFICIAL', 'IS 456:2000 cl. 26.5.3.1 (a)', 'practical limit is lower (laps) - this tool proposes max 4 %')
    L['col_pt_design'] = I(2.0, '% of gross area', 'ASSUMPTION', '-', 'steel % assumed when proposing the concrete size')
    L['col_slender_limit'] = I(12.0, 'le/D', 'SECONDARY', 'IS 456:2000 cl. 25.1.2 (short column when le/D < 12)')
    L['col_emin'] = I({'L_div': 500.0, 'D_div': 30.0, 'min_mm': 20.0}, '-', 'OFFICIAL', 'IS 456:2000 cl. 25.4 minimum eccentricity')
    L['col_k_eff'] = I(1.0, 'le / unsupported length', 'ASSUMPTION', 'IS 456:2000 Table 28 / Annex E (not computed)',
                       'effective length factor needs the real end restraint - edit; 1.0 assumes pinned-pinned')
    L['col_min_mm'] = I(230.0, 'mm', 'ASSUMPTION', '-', 'smallest column dimension the tool will propose (seismic zones: IS 13920 may require more - NOT CHECKED)')
    # ---- slab ------------------------------------------------------------------------------------------------------
    L['slab_ast_min'] = I({'HYSD': 0.12, 'MILD': 0.15}, '% of b D', 'OFFICIAL', 'IS 456:2000 slab minimum reinforcement (HYSD 0.12 %, mild steel 0.15 %); clause number not readable in the public copy')
    L['slab_oneway_ratio'] = I(2.0, 'ly/lx', 'SECONDARY', 'one-way action when ly/lx > 2 (IS 456 cl. 24.4 / Annex D deals with two-way slabs; ratio quoted in handbooks)')
    # ---- footings ----------------------------------------------------------------------------------------------
    L['ftg_punch'] = I({'k': 0.25}, '-', 'SECONDARY',
                       'IS 456:2000 cl. 31.6.3.1: permissible punching stress ks*tau_c, ks = 0.5 + betac (<= 1), tau_c = 0.25 sqrt(fck); critical section d/2 from the column face (31.6.1)')
    L['ftg_oneway_section'] = I('d from column face', '-', 'OFFICIAL', 'IS 456:2000 cl. 34.2.4.1 (a) one-way shear critical section')
    L['ftg_bend_section'] = I('at the column face', '-', 'SECONDARY', 'IS 456:2000 cl. 34.2.3.2 bending section')
    L['ftg_self_weight_frac'] = I(0.10, 'of column service load', 'ASSUMPTION', '-', 'footing + backfill weight allowance when sizing the plan area (common practice, not a code value)')
    L['ftg_min_thk'] = I(300.0, 'mm', 'ASSUMPTION', '-')
    L['ftg_cover'] = I(50.0, 'mm', 'ASSUMPTION', 'IS 456 Table 16 not verified', 'footing cover assumed for d')
    L['raft_ratio'] = I(0.5, 'footing area / plan area', 'ASSUMPTION', '-', 'above this ratio the tool suggests a raft (rule of thumb, not a code value)')
    # ---- seismic (IS 1893 Part 1) - parameters are USER INPUTS; only the formula structure is built in ---------------
    L['seis_ah'] = I('Ah = (Z/2) * (Sa/g) / (R/I)', '-', 'SECONDARY', 'IS 1893 (Part 1):2016 design horizontal seismic coefficient (clause number not confirmed)')
    L['seis_vb'] = I('VB = Ah * W', '-', 'SECONDARY', 'IS 1893 (Part 1):2016 design seismic base shear (clause number not confirmed)')
    L['seis_ll_frac'] = I({'le3': 0.25, 'gt3': 0.50}, 'of imposed load', 'UNVERIFIED', 'IS 1893 (Part 1) seismic weight rule - UNVERIFIED - confirm in the current edition (roof imposed load taken as 0)')
    L['seis_dist'] = I('Qi = VB * Wi hi^2 / sum(Wj hj^2)', '-', 'UNVERIFIED', 'IS 1893 (Part 1) lateral force distribution over height - UNVERIFIED - confirm in the current edition')
    return L


# name -> {'name', 'codes', 'items'} ; other countries plug in with register_country()
COUNTRIES = {}


def register_country(key, name, codes, items):
    """add a country: items = dict of library items (same keys as INDIA where the engine needs them)"""
    COUNTRIES[key] = {'name': name, 'codes': codes, 'items': items}


register_country('INDIA', 'India', ['IS 456', 'IS 875 (1-3, 5)', 'IS 1893', 'IS 13920', 'IS 1904', 'IS 6403', 'IS 2911'], _sgc_india())
# A country with NO values: every check that needs a missing item reports NOT CHECKED (item named). Fill it in to plug a code in.
register_country('OTHER', 'Other / user-defined (empty library)', [], {})

# which IS codes the tool knows about, and how far each one is used (honest scope list for the UI + report)
INDIA_CODE_USE = [
    ('IS 456:2000', 'USED (partly)', 'limit-state factors, Table 19/20 shear, span/depth, column axial formula, footing shear sections'),
    ('IS 875 Part 1', 'USED (partly)', 'unit weights (RCC value from a secondary source)'),
    ('IS 875 Part 2', 'USED (partly)', 'imposed floor + roof loads (residential / roof verified, others flagged)'),
    ('IS 875 Part 3', 'NOT DONE', 'wind load: NOT CHECKED'),
    ('IS 875 Part 5', 'NOT DONE', 'load combinations beyond DL+IL: NOT CHECKED'),
    ('IS 1893', 'INPUT-DRIVEN', 'base shear coefficient method only if you type Z, I, R, Sa/g; no member design for lateral load'),
    ('IS 13920', 'NOT DONE', 'ductile detailing: NOT CHECKED'),
    ('IS 1904', 'NOT DONE', 'foundations in soil: needs real soil data - only bearing / punching / shear sketch checks'),
    ('IS 6403', 'NOT DONE', 'bearing capacity: you type the allowable bearing capacity from the geotechnical report'),
    ('IS 2911', 'NOT DONE', 'pile foundations: NOT DONE'),
]


def get_lib(country):
    c = COUNTRIES.get(str(country or 'INDIA').upper())
    return c['items'] if c else {}


def lib(country, key):
    """library item or None (missing = the check using it must say NOT CHECKED)"""
    return get_lib(country).get(key)


def libv(country, key, default=None):
    it = lib(country, key)
    return it['value'] if it is not None else default


def src_line(country, key):
    it = lib(country, key)
    if it is None:
        return '%s: MISSING from the %s library' % (key, country)
    return '%s [%s] %s' % (it['ref'], it['source'], it.get('note', ''))


def lib_table(country):
    """rows for the code-library report / export"""
    rows = []
    for k in sorted(get_lib(country)):
        it = get_lib(country)[k]
        v = it['value']
        if isinstance(v, (dict, list)):
            v = json.dumps(v, sort_keys=True)
        rows.append((k, v, it['unit'], it['source'], it['ref'], it.get('note', '')))
    return rows


def interp_tau_c(country, fck, pt):
    """design shear strength of concrete tau_c (N/mm2) for 100As/bd = pt; None when the grade is outside the library"""
    tbl = libv(country, 'tau_c')
    rows = libv(country, 'tau_c_pt')
    if not tbl or not rows:
        return None
    g = int(round(fck / 5.0) * 5)
    if g < 20:
        return None
    g = min(g, 40)
    col = tbl.get(g)
    if col is None:
        return None
    p = max(rows[0], min(rows[-1], float(pt)))
    for i in range(len(rows) - 1):
        if rows[i] <= p <= rows[i + 1]:
            t = (p - rows[i]) / (rows[i + 1] - rows[i])
            return col[i] + t * (col[i + 1] - col[i])
    return col[-1]


def tau_c_max(country, fck):
    tbl = libv(country, 'tau_c_max')
    if not tbl:
        return None
    g = int(round(fck / 5.0) * 5)
    g = max(15, min(40, g))
    return tbl.get(g)
