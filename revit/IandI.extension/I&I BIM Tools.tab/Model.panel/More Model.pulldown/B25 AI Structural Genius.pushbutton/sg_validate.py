# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - validation (pure Python; needs sg_design in the namespace)
#  Adds the model-level checks to R['checks'] and builds R['summary'].  Wording rule: a check is PASS, FAIL or NOT CHECKED.
#  The tool NEVER declares a design "safe" or "code compliant".
# =====================================================================


def sg_validate(R):
    chk = R['checks']
    if not R.get('ok'):
        R['summary'] = {'PASS': 0, 'FAIL': 0, 'NOT CHECKED': 0, 'flags': [],
                        'verdict': PRELIM_STATUS + ' - analysis could not run: ' + '; '.join(R.get('missing', []) + R.get('warnings', []))}
        return R['summary']
    lay = R['layout']
    # --- load path continuity / connectivity
    nun = R.get('unsupported_beam_ends', 0)
    chk.append(sg_chk('V01', 'load-path continuity: every beam end rests on a column or on another beam', 'PASS' if nun == 0 else 'FAIL',
                      '%d beam end(s) have no support found' % nun))
    eq = R['equilibrium']
    d = abs(eq['applied_kN'] - eq['to_columns_kN'])
    chk.append(sg_chk('V02', 'vertical equilibrium of the load take-down (internal consistency only, not a safety check)',
                      'PASS' if d <= 0.005 * max(1.0, eq['applied_kN']) else 'FAIL',
                      'applied floor/beam load %.0f kN, delivered to columns %.0f kN' % (eq['applied_kN'], eq['to_columns_kN'])))
    inc = {}
    for b in R['beams']:
        for k in ('ca', 'cb'):
            if b.get(k):
                inc[b[k]] = inc.get(b[k], 0) + 1
    lone = [c['id'] for c in R['columns'] if inc.get(c['id'], 0) < 2]
    chk.append(sg_chk('V03', 'beam-column connectivity: every column has at least two beams framing in', 'PASS' if not lone else 'FAIL',
                      'columns with fewer than 2 beams: %s' % (', '.join(lone) if lone else 'none')))
    chk.append(sg_chk('V04', 'column alignment across floors', 'PASS',
                      'every storey uses the same column positions (one typical plan, by construction of this tool); columns already in the model were NOT compared'))
    bad = [b['id'] for b in R['beams'] if b['kind'] == 'primary' and (b['end_a'] != 'COL' or b['end_b'] != 'COL')]
    chk.append(sg_chk('V05', 'primary beams span between columns', 'PASS' if not bad else 'FAIL', 'not between two columns: %s' % (', '.join(bad) if bad else 'none')))
    ov = lay.get('overhang', 0.0)
    chk.append(sg_chk('V06', 'every slab area is enclosed by beams (no unsupported / cantilever slab)', 'PASS' if ov <= 0.5 else 'NOT CHECKED',
                      '%.1f m2 of floor outside the beam frame (cantilever / balcony): cantilever slabs and beams are NOT analysed' % ov))
    # --- foundations
    f = R['footings']
    if not f['ok']:
        chk.append(sg_nc('V07', 'foundation load transfer / footing bearing / punching / one-way shear', 'missing soil input: ' + '; '.join(f['missing'])))
    else:
        for it in f['items']:
            chk += it['checks']
        ok_n = len(f['items']) + 2 * len(f['combined'])
        chk.append(sg_chk('V07', 'foundation load transfer: every column has a footing', 'PASS' if ok_n >= len(R['columns']) else 'FAIL',
                          '%d isolated + %d combined footing(s) for %d columns' % (len(f['items']), len(f['combined']), len(R['columns']))))
        chk.append(sg_chk('V08', 'footing overlap', 'PASS' if not f['overlaps'] or f['combined'] else 'FAIL',
                          '%d overlapping pair(s), %d combined footing(s) proposed' % (len(f['overlaps']), len(f['combined']))))
        for cb in f['combined']:
            chk.append(sg_nc('V08.' + '+'.join(cb['members']), 'combined footing %s thickness / shear / flexure' % '+'.join(cb['members']),
                             'combined footing plan size only (centroid of loads); thickness, shear, punching and steel are NOT designed'))
    chk.append(sg_nc('V09', 'settlement', 'needs soil compressibility data - not implemented'))
    gw = R['settings']['soil'].get('gw')
    chk.append(sg_nc('V10', 'groundwater effects (uplift, reduced bearing)', 'groundwater depth %s given but no check is implemented' % ('(%.1f m)' % float(gw) if gw else 'NOT')))
    chk.append(sg_nc('V11', 'footing eccentricity / moments / plot boundaries', 'no moments and no boundary data: footings are centred under the column, axial load only'))
    # --- lateral
    sm = R.get('seismic')
    if sm:
        chk.append(sg_nc('V12', 'seismic design of members', 'base shear from your inputs: Ah %.4f, VB %.0f kN (formula structure [SECONDARY], seismic weight rule [UNVERIFIED]); member design / drift / irregularity under lateral load is NOT DONE' % (sm['Ah'], sm['VB'])))
    else:
        chk.append(sg_nc('V12', 'seismic', 'type Z, I, R and Sa/g to get a base shear; no defaults are assumed. Member design for lateral load is NOT DONE in any case'))
    chk.append(sg_nc('V13', 'wind (IS 875 Part 3)', 'not implemented'))
    chk.append(sg_nc('V14', 'structural irregularities (plan / vertical / soft storey / torsion)', 'needs a lateral analysis - not implemented'))
    chk.append(sg_nc('V15', 'reinforcement detailing, ductile detailing (IS 13920), development / lap lengths', 'not implemented - Ast values are indicative only'))
    chk.append(sg_nc('V16', 'frame action: column moments, beam-column joints, slender-column additional moments', 'no frame analysis: columns carry axial load + minimum eccentricity only'))
    chk.append(sg_nc('V17', 'slab strength and reinforcement (two-way panels)', 'moment coefficients not implemented; slab thickness only'))
    # --- summary
    cnt = {'PASS': 0, 'FAIL': 0, 'NOT CHECKED': 0}
    for c in chk:
        cnt[c['status']] = cnt.get(c['status'], 0) + 1
    unv = sorted(set(x for c in chk for x in c.get('flags', [])))
    R['summary'] = {'PASS': cnt['PASS'], 'FAIL': cnt['FAIL'], 'NOT CHECKED': cnt['NOT CHECKED'], 'flags': unv,
                    'verdict': PRELIM_STATUS + ' - %d PASS, %d FAIL, %d NOT CHECKED (a PASS only means that simplified check passed; it is not a statement of safety or code compliance)' % (
                        cnt['PASS'], cnt['FAIL'], cnt['NOT CHECKED'])}
    return R['summary']


def sg_span_advice(R):
    """flag long spans / failing beams and recommend a measure WITH the engineering reason"""
    out = []
    mx = R['layout']['options']['max_span']
    fails = {}
    for c in R['checks']:
        if c['status'] == 'FAIL' and c['id'].startswith('BM'):
            fails.setdefault(c['id'].split('.')[0], []).append(c['name'])
    for b in R['beams']:
        L = b['len'] / 1000.0
        if b['id'] in fails:
            out.append('%s (%s, %.1f m): %s fails at the largest allowed depth. Add an intermediate column or a secondary beam: bending moment grows with span squared (M = wL^2/8), so halving the span cuts the moment to a quarter and the depth needed to about half.' % (
                b['id'], b['kind'], L, ', '.join(sorted(set(fails[b['id']])))))
        elif b['kind'] == 'primary' and b['len'] > mx + 1.0:
            out.append('%s (%.1f m) is longer than the %.1f m maximum span: add an intermediate column (shorter span = smaller moment, shear and deflection).' % (b['id'], L, mx / 1000.0))
        elif b['kind'] == 'secondary' and L > 6.0:
            out.append('%s is a %.1f m beam-on-beam: it loads its carrier beam with a large point load; consider a column under that point or a different beam layout.' % (b['id'], L))
    for p in R['layout']['panels']:
        if p['ly'] / max(p['lx'], 1.0) > 2.0:
            out.append('Panel %s (%.1f x %.1f m): ly/lx > 2, behaves as a ONE-WAY slab: load goes to the two long edges; thickness governed by the short span.' % (p['id'], p['lx'] / 1000.0, p['ly'] / 1000.0))
    return out
