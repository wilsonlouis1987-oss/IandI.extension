# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - report writer (pure Python; needs all earlier modules in the namespace)
#  sg_run(geo, settings) = analyse + validate + text report.  The report has: status line, disclaimer, inputs and
#  assumptions, formulas and their sources, layout with reasons, loads, members, footings, every check with
#  PASS / FAIL / NOT CHECKED, unverified items and the NOT DONE list.
# =====================================================================

SG_NOT_DONE = [
    'Frame analysis (continuous beams, column moments, joint design, slender-column moments) - NOT DONE',
    'Wind load (IS 875 Part 3) - NOT DONE',
    'Seismic: only a base shear from the numbers YOU type (formula structure); member design, drift, irregularity checks - NOT DONE',
    'Two-way slab strength / reinforcement (IS 456 Annex D) - NOT DONE; slab thickness only',
    'Reinforcement detailing, ductile detailing (IS 13920), bar bending - NOT DONE; steel quantities are indicative',
    'Strip footings, raft, piles (IS 2911) - recommended only, not designed or modelled',
    'Combined footing thickness / shear / steel - NOT DONE (plan size from the load centroid only)',
    'Settlement, groundwater, eccentric / moment footings, plot-boundary limits - NOT CHECKED',
    'Cantilever slabs / beams, lintels (use B21), tie beams other than plinth beams - NOT DONE',
    'Structural slab modelling in Revit - NOT DONE (existing architectural floors are left untouched)',
    'Other countries: only a pluggable empty library exists - NOT POPULATED',
]


def _sgr_f(v, d=0):
    return ('%.' + str(d) + 'f') % v if v is not None else 'n/a'


def sg_report_text(R, run_id='-'):
    L = []
    A = L.append
    S = R['settings']
    A('=' * 100)
    A('AI STRUCTURAL GENIUS - structural layout, load take-down and preliminary sizing report')
    A('Run id: %s' % run_id)
    A('STATUS: ' + PRELIM_STATUS)
    A('=' * 100)
    A(DISCLAIMER)
    A('')
    if not R.get('ok'):
        A('ANALYSIS DID NOT RUN:')
        for m in R.get('missing', []) + R.get('warnings', []) + R.get('notes', []):
            A('  - ' + m)
        A(R['summary']['verdict'] if R.get('summary') else '')
        return '\n'.join(L)
    A('1. INPUTS AND ASSUMPTIONS')
    A('-' * 100)
    A('Country / codes: %s   use: %s   concrete M%.0f   steel Fe%.0f' % (S['country'], S['use'], S['fck'], S['fy']))
    A('Layout source: %s   max beam / column spacing %.0f mm [ASSUMPTION]   max slab short span %.0f mm [ASSUMPTION]   min structural wall %.0f mm [ASSUMPTION]' % (
        R['layout']['source'], S['max_span'], S['slab_max_span'], S['min_wall_t']))
    A('Storeys above the plan level: %d   %s' % (R['n'], ', '.join('%s %.0f' % (l['name'], l['elev']) for l in R['levels'])))
    sl = R['slab']
    A('Slab thickness %.0f mm (%s), support condition %s' % (sl['t'], 'PROPOSED from span/depth' if sl['proposed'] else 'typed by user', S['slab_support']))
    A('Soil: allowable bearing pressure %s kN/m2, founding depth %s m, groundwater %s  (typed by the user from the geotechnical report; NO defaults)' % (
        S['soil'].get('sbc') or 'NOT GIVEN', S['soil'].get('df') or 'NOT GIVEN', S['soil'].get('gw') or 'not given'))
    A('Other assumptions: beam reaction continuity factor %.2f [ASSUMPTION], column axial formula strict applicability %s, imposed-load reduction %s, parapet %.0f mm [ASSUMPTION], walls %s' % (
        S['cont_factor'], S['col_strict'], S['ll_reduction'], S['parapet_mm'], S['wall_material']))
    A('')
    A('2. LOADS (kN/m2) - source tags in [ ]')
    A('-' * 100)
    for kind, key in (('Floor dead load', 'floor_dead'), ('Roof dead load', 'roof_dead')):
        A(kind + ':')
        tot = 0.0
        for lab, v, src, ref in R['load_rows'][key]:
            A('   %-48s %6s   [%s] %s' % (lab, _sgr_f(v, 2), src, ref))
            tot += v or 0.0
        A('   TOTAL %.2f' % tot)
    v, s_, r_ = R['load_rows']['ll_room']
    A('Imposed (floors): %.2f kN/m2  [%s] %s' % (v, s_, r_))
    v, s_, r_ = R['load_rows']['ll_roof']
    A('Imposed (roof):   %s kN/m2  [%s] %s' % (_sgr_f(v, 2), s_, r_))
    A('Stair dead load %.2f kN/m2 [ASSUMPTION: 150 mm waist x 1.15 slope factor + steps/finish]' % R['dl']['stair'])
    A('Factored load = %.1f DL + %.1f LL   [%s]' % (libv(S['country'], 'gf_dl'), libv(S['country'], 'gf_ll'), lib(S['country'], 'gf_dl')['ref']))
    A('Slab -> beam load: 45-degree rule [TEXTBOOK]; two-way short beam shear-eq w lx/4, moment-eq w lx/3; long beam shear-eq w lx(2-m)/4, moment-eq w lx(3-m^2)/6, m = lx/ly; one-way when ly/lx > 2')
    A('Beam moment w L^2/8 and shear w L/2 (simply supported, conservative for bending) [TEXTBOOK]; column load = sum of beam reactions floor by floor [TEXTBOOK]')
    A('')
    A('3. STRUCTURAL LAYOUT (PROPOSAL)')
    A('-' * 100)
    lay = R['layout']
    for n_ in lay.get('notes', []) + lay.get('warnings', []):
        A('  * ' + n_)
    A('Columns: %d   beams per floor: %d (primary %d, secondary %d, stair %d)   slab panels: %d' % (
        len(R['columns']), len(R['beams']), sum(1 for b in R['beams'] if b['kind'] == 'primary'), sum(1 for b in R['beams'] if b['kind'] == 'secondary'),
        sum(1 for b in R['beams'] if b['kind'] == 'stair'), len(lay['panels'])))
    A('Junctions deliberately NOT made columns: %d' % len(lay['unused']))
    for u in lay['unused'][:40]:
        A('   (%.0f, %.0f) %s' % (u['wx'], u['wy'], u['reason']))
    A('')
    A('Column placement reasons:')
    for c in R['columns']:
        A('   %-5s (%.0f, %.0f)  %s' % (c['id'], c['x'], c['y'], c['reason']))
    A('')
    A('Span flags and recommendations (with reasons):')
    adv = sg_span_advice(R)
    for a in adv or ['none - every beam is within the maximum span and passes its simplified checks']:
        A('   - ' + a)
    A('')
    A('4. BEAMS (size b x D mm; plinth / floor / roof level classes)')
    A('-' * 100)
    for b in R['beams']:
        A('   %-6s %-9s %6.2f m  ends %s/%s   plinth %.0fx%.0f   floor %.0fx%.0f   roof %.0fx%.0f   -> modelled %.0fx%.0f %s' % (
            b['id'], b['kind'], b['len'] / 1000.0, b['end_a'], b['end_b'], b['plinth'][0], b['plinth'][1], b['floor'][0], b['floor'][1], b['roof'][0], b['roof'][1],
            b['size'][0], b['size'][1], b.get('why', '')))
    A('')
    A('5. COLUMNS (axial take-down, factored Pu kN; size b x h mm) - no frame moments')
    A('-' * 100)
    for c in R['columns']:
        A('   %s at (%.0f, %.0f) %s' % (c['id'], c['x'], c['y'], c['type']))
        for st in c['storeys']:
            A('        storey %d (%s -> %s): Pu %.0f kN, service %.0f kN  -> %s x %s mm, steel about %s %% (indicative)' % (
                st['storey'], st['level_from'], st['level_to'], st['Pu'], st['Ps'], _sgr_f(st['b']), _sgr_f(st['h']), _sgr_f(st.get('pt_req'), 2)))
        A('        at the foundation: Pu %.0f kN, service %.0f kN' % (c['foundation']['Pu'], c['foundation']['Ps']))
    A('')
    A('6. FOUNDATIONS')
    A('-' * 100)
    f = R['footings']
    for a in f['advice']:
        A('   * ' + a)
    for it in f['items']:
        A('   %-8s %5.0f x %5.0f x %4.0f mm  service %.0f kN  pressure %.0f / %.0f kN/m2   Ast(indicative) long %s short %s mm2' % (
            it['id'], it['L'], it['B'], it['D'], it['Ps'], it['pressure'], it['allow'], _sgr_f(it.get('ast_long')), _sgr_f(it.get('ast_short'))))
    for cb in f['combined']:
        A('   COMBINED %s  %.0f x %.0f mm (plan size only)  service %.0f kN' % ('+'.join(cb['members']), cb['L'], cb['B'], cb['Ps']))
    A('')
    if R.get('seismic'):
        sm = R['seismic']
        A('7. SEISMIC (input-driven, formula structure only): Ah %.4f  W %.0f kN  VB %.0f kN; storey forces %s kN' % (sm['Ah'], sm['W'], sm['VB'], ', '.join('%.0f' % q for q in sm['Q'])))
        A('   Z %s I %s R %s Sa/g %s typed by the user. Seismic weight rule is UNVERIFIED. No member design for lateral load.' % (
            sm['inputs']['Z'], sm['inputs']['I'], sm['inputs']['R'], sm['inputs']['SaG']))
        A('')
    A('8. CHECKS - PASS / FAIL / NOT CHECKED')
    A('-' * 100)
    sm_ = R['summary']
    A(sm_['verdict'])
    for status in ('FAIL', 'NOT CHECKED', 'PASS'):
        A('')
        A('--- %s ---' % status)
        seen = 0
        for c in R['checks']:
            if c['status'] != status:
                continue
            seen += 1
            if status == 'PASS' and seen > 60:
                continue
            A(' [%s] %s: %s' % (status, c['name'] if c['id'][:1] in 'VF' else c['id'] + ' ' + c['name'], c['detail']))
            for b in c.get('basis', [])[:3]:
                A('        basis: ' + b)
            for fl in c.get('flags', []):
                A('        FLAG: ' + fl)
        if status == 'PASS' and seen > 60:
            A(' ... %d more PASS lines not printed (see the .json file)' % (seen - 60))
    A('')
    A('9. UNVERIFIED / SECONDARY-ONLY VALUES USED')
    A('-' * 100)
    for fl in sm_.get('flags', []) or ['none flagged']:
        A('   - ' + fl)
    A('   Library source legend: ' + '; '.join('%s = %s' % (k, VERIF_TEXT[k]) for k in ('OFFICIAL', 'SECONDARY', 'TEXTBOOK', 'ASSUMPTION', 'PROPOSAL', 'UNVERIFIED')))
    A('')
    A('10. NOT DONE / OUT OF SCOPE')
    A('-' * 100)
    for x in SG_NOT_DONE:
        A('   - ' + x)
    A('')
    A('STATUS: ' + PRELIM_STATUS)
    return '\n'.join(L)


def sg_report_csv(R):
    rows = ['kind,id,x_or_ax,y_or_ay,bx,by,length_mm,b_mm,h_mm,Pu_kN,note']
    for c in R.get('columns', []):
        for st in c['storeys']:
            rows.append('column,%s_S%d,%.0f,%.0f,,,%.0f,%s,%s,%.0f,"%s"' % (c['id'], st['storey'], c['x'], c['y'], st['H'], _sgr_f(st['b']), _sgr_f(st['h']), st['Pu'], c['reason']))
    for b in R.get('beams', []):
        rows.append('beam,%s,%.0f,%.0f,%.0f,%.0f,%.0f,%.0f,%.0f,,"%s %s"' % (b['id'], b['wa'][0], b['wa'][1], b['wb'][0], b['wb'][1], b['len'], b['size'][0], b['size'][1], b['kind'], b.get('why', '')))
    for it in R.get('footings', {}).get('items', []):
        rows.append('footing,%s,%.0f,%.0f,,,%.0f,%.0f,%.0f,%.0f,"L x B x D = %.0f x %.0f x %.0f; PROPOSED"' % (it['id'], it['x'], it['y'], it['L'], it['L'], it['B'], it['Pu'], it['L'], it['B'], it['D']))
    return '\n'.join(rows)


def sg_run(geo, user_settings=None, run_id='-'):
    """analyse + validate + report in one call (pure Python). returns (R, text)"""
    R = sg_analyse(geo, user_settings)
    sg_validate(R)
    text = sg_report_text(R, run_id)
    return R, text
