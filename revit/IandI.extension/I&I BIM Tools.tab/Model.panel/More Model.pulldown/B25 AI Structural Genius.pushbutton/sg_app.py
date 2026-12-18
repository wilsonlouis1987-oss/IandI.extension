# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - application layer shared by the pyRevit window and the Dynamo graph
#  Workflow: read -> analyse (layout, loads, beams, columns, footings, checks) -> preview -> approve -> generate -> report
#  Needs every other sg_*.py module in the same namespace.
# =====================================================================
import time

SG_APPDIR = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit')
SG_SETTINGS_FILE = os.path.join(SG_APPDIR, 'B25_settings.json')


def sg_new_run_id():
    return 'R' + time.strftime('%y%m%d-%H%M%S')


def sg_out_dir(run_id):
    home = os.environ.get('USERPROFILE') or os.path.expanduser('~')
    d = os.path.join(home, 'Documents', 'SD_Structural_Genius', run_id)
    if not os.path.isdir(d):
        os.makedirs(d)
    return d


def sg_load_saved():
    try:
        with open(SG_SETTINGS_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def sg_save_saved(d):
    try:
        if not os.path.isdir(SG_APPDIR):
            os.makedirs(SG_APPDIR)
        with open(SG_SETTINGS_FILE, 'w') as f:
            json.dump(d, f, indent=1)
    except Exception:
        pass


def sg_analyse_model(doc, uidoc, settings, level_name=None, use_selection=True, run_id=None):
    """read the model + analyse + validate + report. returns dict {run, geo, R, text}"""
    run_id = run_id or sg_new_run_id()
    geo = sg_read_model(doc, uidoc, level_name, use_selection)
    R, text = sg_run(geo, settings, run_id)
    sg_log('analyse %s: %s' % (run_id, R['summary']['verdict'] if R.get('summary') else 'no summary'))
    return {'run': run_id, 'geo': geo, 'R': R, 'text': text}


def sg_export(res):
    """write report.txt, members.csv, results.json, geometry.json, code_library.csv to Documents\\SD_Structural_Genius\\<run>"""
    d = sg_out_dir(res['run'])
    paths = {}
    for name, content in (('report.txt', res['text']), ('members.csv', sg_report_csv(res['R'])),
                          ('results.json', json.dumps(res['R'], default=str, indent=1)), ('geometry.json', json.dumps(res['geo'], default=str, indent=1)),
                          ('code_library.csv', sg_library_csv(res['R']['settings']['country']))):
        p = os.path.join(d, name)
        with open(p, 'w') as f:
            f.write(content)
        paths[name] = p
    return d, paths


def sg_library_csv(country):
    rows = ['key,value,unit,source,reference,note']
    for k, v, u, s, r, n in lib_table(country):
        rows.append('"%s","%s","%s","%s","%s","%s"' % (k, str(v).replace('"', "'"), u, s, str(r).replace('"', "'"), str(n).replace('"', "'")))
    return '\n'.join(rows)


def sg_summary_lines(res):
    """short text for message boxes / the window log"""
    R = res['R']
    if not R.get('ok'):
        return ['ANALYSIS DID NOT RUN:'] + ['  ' + m for m in R.get('missing', []) + R.get('warnings', [])]
    s = R['summary']
    lay = R['layout']
    L = [PRELIM_STATUS, 'Run %s   source %s   %d storey(s)' % (res['run'], lay['source'], R['n']),
         'Columns %d | beams per floor %d | slab panels %d | junctions left without a column %d' % (len(R['columns']), len(R['beams']), len(lay['panels']), len(lay['unused'])),
         'Checks: %d PASS, %d FAIL, %d NOT CHECKED' % (s['PASS'], s['FAIL'], s['NOT CHECKED'])]
    if not R['footings']['ok']:
        L.append('FOOTINGS NOT SIZED - missing: ' + '; '.join(R['footings']['missing']))
    else:
        L.append('Footings: %d isolated + %d combined (PROPOSALS, axial load only)' % (len(R['footings']['items']), len(R['footings']['combined'])))
    for a in sg_span_advice(R)[:6]:
        L.append('  ! ' + a)
    for n_ in (lay.get('notes') or [])[:5] + (lay.get('warnings') or [])[:5]:
        L.append('  * ' + n_)
    return L


def sg_run_action(doc, uidoc, action, settings, approve, state=None, level_name=None, use_selection=True):
    """one entry for the window + Dynamo. action: ANALYSE / PREVIEW / PREVIEW3D / GENERATE / DELETE / EXPORT / LIBRARY.
    state = the dict returned by a previous ANALYSE (so Preview / Generate use the reviewed result). returns (state, lines)"""
    act = str(action).upper()
    lines = []
    if act == 'LIBRARY':
        d = sg_out_dir('library')
        p = os.path.join(d, 'code_library_%s.csv' % settings.get('country', 'INDIA'))
        with open(p, 'w') as f:
            f.write(sg_library_csv(settings.get('country', 'INDIA')))
        return state, ['Code / reference library written: ' + p] + ['%s: %s - %s' % x for x in INDIA_CODE_USE]
    if act == 'DELETE':
        n = sg_delete_all(doc)
        return state, ['Deleted %d B25 element(s) / preview line(s). Existing columns / beams of other tools are untouched.' % n]
    if act == 'ANALYSE' or state is None:
        state = sg_analyse_model(doc, uidoc, settings, level_name, use_selection)
        lines += sg_summary_lines(state)
        d, paths = sg_export(state)
        lines.append('Report + members.csv + results.json saved in ' + d)
        if act == 'ANALYSE':
            return state, lines
    R = state['R']
    if not R.get('ok'):
        return state, lines + ['Nothing to do: the analysis did not run.']
    if act in ('PREVIEW', 'PREVIEW3D'):
        view = sg_plan_view(doc, uidoc)
        mode = '3D' if act == 'PREVIEW3D' else 'PLAN'
        if view is None and mode == 'PLAN':
            return state, lines + ['Open a floor plan to draw the preview in.']
        n = sg_preview(doc, view, R, R['settings'], mode)
        return state, lines + ['PREVIEW drawn (%d lines, %s) - NOT structural elements; red = columns, blue = primary beams, green = secondary, orange = stair beams, brown = footings. '
                               'Use Delete to remove them.' % (n, mode)]
    if act == 'GENERATE':
        sw = R['settings']['switch']
        kinds = set()
        if approve.get('columns') and sw.get('columns'):
            kinds.add('COL')
        if approve.get('beams'):
            if sw.get('plinth'):
                kinds.add('PLINTH')
            if sw.get('floor_beams'):
                kinds.add('FLOOR')
            if sw.get('roof_beams'):
                kinds.add('ROOF')
            if sw.get('stairs'):
                kinds.add('STAIR')
        if approve.get('footings') and sw.get('footings'):
            if R['footings']['ok']:
                kinds.add('FOOT')
            else:
                lines.append('Footings skipped: ' + '; '.join(R['footings']['missing']) + ' (never assumed).')
        if not kinds:
            return state, lines + ['Nothing to generate: tick the components AND the engineer approval boxes first (columns / beams / footings).']
        lines += sg_build(doc, R, R['settings'], approve, kinds, state['run'])
        lines.append('Approval recorded in the elements: every element says PROPOSED - B25 - NOT CHECKED BY A STRUCTURAL ENGINEER.')
        return state, lines
    if act == 'EXPORT':
        d, paths = sg_export(state)
        return state, lines + ['Exported to ' + d]
    return state, lines + ['Unknown action ' + act]
