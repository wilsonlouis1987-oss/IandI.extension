# -*- coding: utf-8 -*-
# =====================================================================
#  A10 VIEW DISCIPLINE + SUB-DISCIPLINE - Lighting / Power / HVAC / Plumbing / Fire ...   (Revit 2026)   v5
#  Puts views under  Discipline > Sub-Discipline  in the Project Browser, e.g.
#     Electrical > Lighting      Electrical > Power        Electrical > Fire Alarm
#     Mechanical > HVAC          Plumbing > Plumbing       Plumbing > Fire Fighting   ...
#  - Adds the view parameter "Sub-Discipline" (Text, Identity Data) if the project does not have it.
#  - ASSIGN: sets Discipline + Sub-Discipline on the views you choose.
#  - COPY:   duplicates the chosen views (with detailing) once per sub-discipline you list,
#            names them "<view> - <SUB>" and files each copy under its discipline.
#  - CLEAR:  empties Sub-Discipline on the chosen views.
#  - LIST:   overview of every view by Discipline > Sub-Discipline (changes nothing).
#  PROJECT DISCIPLINES: each project keeps its own list of allowed sub-disciplines (saved in Project
#  Information as "SD Sub-Disciplines").  Sub-disciplines not on the list are refused.  ALL = no limit.
#  Discipline AUTO picks it from the sub-discipline (Lighting -> Electrical, HVAC -> Mechanical ...).
#  Views whose Discipline is locked by a view template are reported, not changed.
#  PREVIEW (RUN = False) reports what would change and changes nothing.  One undo (Ctrl+Z).
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
#
#  INPUTS
#   0  Views:  SELECTED (views picked in the Project Browser) / ACTIVE / text = view names containing (comma list)
#   1  Sub-discipline(s): LIGHTING, POWER, FIRE ALARM, ELV, HVAC, MECHANICAL, PLUMBING, DRAINAGE,
#      FIRE FIGHTING, STRUCTURAL, INTERIOR, COORDINATION ... or your own word.  Comma list for COPY.
#      COPY + PROJECT = one copy for every sub-discipline in the project list (new project setup).
#   2  Discipline: AUTO / ARCHITECTURAL / STRUCTURAL / MECHANICAL / ELECTRICAL / PLUMBING / COORDINATION
#   3  Mode: ASSIGN / COPY / CLEAR / LIST
#   4  Copy name format, {VIEW} and {SUB} are replaced  (default "{VIEW} - {SUB}")
#   5  Project disciplines: blank = use the list saved in this project (none saved = ALL),
#      ALL = no limit, or a comma list e.g. LIGHTING, POWER, HVAC, PLUMBING  (saved on RUN = True)
#   6  RUN  (False = preview, nothing changes;  True = change)
#   7  Input window (default True): one window asks views / sub-discipline / discipline / what to do, with
#      Apply and Preview buttons - so the ribbon button (which runs this graph hidden) can be used without
#      opening Dynamo.  False = no window, inputs 0 - 6 are used as they are.
#  OPEN VIEW (v5): when the Project Browser was clicked last Revit reports "Project View" as the active view -
#  the script now takes the open drawing view instead.
#
#  NO ??? FOLDERS (v4): on RUN = True (ASSIGN / COPY) every other view that has no Sub-Discipline gets its
#  discipline's name (Architectural > Architectural, Coordination > Coordination ...).  FILL_EMPTY = False
#  near the top of the script switches this off.
#  PROJECT BROWSER (v3): on RUN = True the script adds the browser scheme "SD Discipline" (Discipline >
#  Sub-Discipline > Family and Type) from its seed file and switches the browser to it - the Browser
#  Organization window opens and closes by itself.  The seed file is saved the first time A10 runs in a
#  project that has the scheme:  %APPDATA%\pyRevit\A10_SD_Discipline_Browser_Seed.rvt
#  (copy that file to another PC, or make the scheme once by hand there:  right-click Views > Browser
#  Organization > New "SD Discipline" > Grouping: Discipline, then Sub-Discipline, then Family and Type).
# =====================================================================
import os
import traceback

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
from System import Guid

LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'A10_discipline_log.txt')
NOTES = []
PARAM = 'Sub-Discipline'
PARAM_GUID = 'c6b7a1d2-5f3e-4a8b-9d10-a10d15c1b001'      # fixed so every project gets the same shared parameter
PROJ_PARAM = 'SD Sub-Disciplines'                         # Project Information: allowed list for this project
PROJ_GUID = 'c6b7a1d2-5f3e-4a8b-9d10-a10d15c1b002'
FILL_EMPTY = True                                         # views without a Sub-Discipline get their discipline's name (no ??? folders); False = leave them
ORG_NAME = 'SD Discipline'                                # Project Browser scheme: Discipline > Sub-Discipline
SEED = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'A10_SD_Discipline_Browser_Seed.rvt')
# Revit has no API to switch the browser scheme: this helper ticks it in the Browser Organization window.
SWITCH_PS1 = r'''param([int]$RevitPid = 0, [string]$Org = 'SD Discipline', [int]$Timeout = 180, [string]$Log = '')
# A10 helper: waits for Revit's "Browser Organization" dialog, ticks the organization named $Org and presses OK.
# Run ONLY when $Org is not the current organization (a click on a ticked row would do nothing useful).
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class A10Win {
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, string l);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, StringBuilder l);
    [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, ref RECT l);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
}
"@
$AE = [System.Windows.Automation.AutomationElement]
$TS = [System.Windows.Automation.TreeScope]
function Say($m) { if ($Log) { Add-Content -Path $Log -Value ("switch: " + $m) } }
function Cond($prop, $val) { New-Object System.Windows.Automation.PropertyCondition($prop, $val) }
$deadline = (Get-Date).AddSeconds($Timeout)
$win = $null
while ((Get-Date) -lt $deadline -and -not $win) {
    Start-Sleep -Milliseconds 400
    $c = Cond $AE::NameProperty 'Browser Organization'
    $tops = if ($RevitPid -gt 0) { $AE::RootElement.FindAll($TS::Children, (Cond $AE::ProcessIdProperty $RevitPid)) } else { @() }
    foreach ($top in $tops) {
        if ($top.Current.Name -eq 'Browser Organization') { $win = $top; break }
        $win = $top.FindFirst($TS::Children, $c)
        if ($win) { break }
    }
    if (-not $win -and $RevitPid -le 0) { $win = $AE::RootElement.FindFirst($TS::Children, $c) }
}
if (-not $win) { Say 'dialog not found'; exit 1 }
Start-Sleep -Milliseconds 600
$lbEl = $win.FindFirst($TS::Descendants, (Cond $AE::ClassNameProperty 'ListBox'))
if (-not $lbEl) { Say 'no list in the dialog'; exit 2 }
$lb = [IntPtr]$lbEl.Current.NativeWindowHandle
$n = [A10Win]::SendMessage($lb, 0x018B, [IntPtr]::Zero, [IntPtr]::Zero).ToInt32()          # LB_GETCOUNT
$idx = -1
for ($i = 0; $i -lt $n; $i++) {
    $sb = New-Object System.Text.StringBuilder 512
    [void][A10Win]::SendMessage($lb, 0x0189, [IntPtr]$i, $sb)                               # LB_GETTEXT
    if ($sb.ToString().Trim() -eq $Org) { $idx = $i; break }
}
if ($idx -lt 0) { Say "no row named $Org ($n rows)"; exit 3 }
$r = New-Object A10Win+RECT
[void][A10Win]::SendMessage($lb, 0x0198, [IntPtr]$idx, [ref]$r)                             # LB_GETITEMRECT
$x = $r.L + 7
$y = [int](($r.T + $r.B) / 2)
$lp = [IntPtr](($y -shl 16) -bor $x)
[void][A10Win]::PostMessage($lb, 0x0201, [IntPtr]1, $lp)                                    # WM_LBUTTONDOWN on the tick box
[void][A10Win]::PostMessage($lb, 0x0202, [IntPtr]0, $lp)                                    # WM_LBUTTONUP
Say "clicked the tick box of row $idx ($Org)"
Start-Sleep -Milliseconds 700
$ok = $null
foreach ($b in $win.FindAll($TS::Descendants, (Cond $AE::ClassNameProperty 'Button'))) { if ($b.Current.Name -eq 'OK') { $ok = $b; break } }
if (-not $ok) { Say 'no OK button'; exit 4 }
[void][A10Win]::PostMessage([IntPtr]$ok.Current.NativeWindowHandle, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero)   # BM_CLICK
Say 'OK pressed'
exit 0
'''

DISC = {'ARCHITECTURAL': 1, 'STRUCTURAL': 2, 'MECHANICAL': 4, 'ELECTRICAL': 8, 'PLUMBING': 16,
        'COORDINATION': 4095}
DISC_NAME = dict((v, k.title()) for k, v in DISC.items())

# typed word -> (Sub-Discipline text written on the view, discipline)
SUBS = [
    (('LIGHTING', 'LIGHT', 'LIGHTS'), 'Lighting', 'ELECTRICAL'),
    (('POWER', 'SMALL POWER', 'SOCKETS'), 'Power', 'ELECTRICAL'),
    (('ELECTRICAL', 'ELEC'), 'Electrical', 'ELECTRICAL'),
    (('FIRE ALARM', 'FA', 'FIRE DETECTION'), 'Fire Alarm', 'ELECTRICAL'),
    (('ELV', 'LOW VOLTAGE', 'DATA', 'CCTV', 'SECURITY', 'IT'), 'ELV', 'ELECTRICAL'),
    (('HVAC', 'AC', 'AIR CONDITIONING'), 'HVAC', 'MECHANICAL'),
    (('MECHANICAL', 'MECH'), 'Mechanical', 'MECHANICAL'),
    (('VENTILATION', 'VENT', 'EXHAUST'), 'Ventilation', 'MECHANICAL'),
    (('PLUMBING', 'PLUMB', 'WATER SUPPLY'), 'Plumbing', 'PLUMBING'),
    (('DRAINAGE', 'SANITARY', 'STORM'), 'Drainage', 'PLUMBING'),
    (('FIRE', 'FIRE FIGHTING', 'FIREFIGHTING', 'FIRE PROTECTION', 'SPRINKLER', 'SPRINKLERS'), 'Fire Fighting',
     'PLUMBING'),
    (('STRUCTURAL', 'STRUCTURE', 'STR'), 'Structural', 'STRUCTURAL'),
    (('ARCHITECTURAL', 'ARCH'), 'Architectural', 'ARCHITECTURAL'),
    (('INTERIOR', 'INTERIORS', 'FINISHES', 'FURNITURE'), 'Interior', 'ARCHITECTURAL'),
    (('COORDINATION', 'COORD', 'MEP', 'SERVICES'), 'Coordination', 'COORDINATION'),
]


def log(msg):
    try:
        folder = os.path.dirname(LOG)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def _key(s):
    return ' '.join(str(s or '').upper().replace('_', ' ').replace('-', ' ').split())


def parse_sub(word):
    """-> (sub text, discipline key or None)"""
    k = _key(word)
    for keys, text, disc in SUBS:
        if k in keys:
            return text, disc
    return str(word).strip(), None          # own word: keep as typed, discipline must come from input 2


def parse_disc(word):
    k = _key(word)
    if k in ('', 'AUTO'):
        return None
    for name in DISC:
        if name.startswith(k) or k.startswith(name[:4]):
            return name
    raise Exception('Discipline "%s" not known. Use AUTO, ' % word + ', '.join(sorted(DISC)))


# ---------------------------------------------------------------- parameter
def find_param(doc, name=PARAM):
    it = doc.ParameterBindings.ForwardIterator()
    it.Reset()
    while it.MoveNext():
        if it.Key is not None and it.Key.Name == name:
            return it.Key
    return None


def create_param(doc, name=PARAM, guid=PARAM_GUID, bic=BuiltInCategory.OST_Views,
                 desc='Project Browser sub-folder under Discipline (Lighting, HVAC, Plumbing ...)'):
    """Bind a shared text parameter (instance, Identity Data) to one category.
    Uses a temporary shared parameter file; the user's own shared parameter file setting is put back."""
    app = doc.Application
    orig = app.SharedParametersFilename
    tmp = os.path.join(os.environ.get('TEMP', 'C:\\Temp'), 'A10_SD_SharedParam.txt')
    with open(tmp, 'w') as f:
        f.write('')
    try:
        app.SharedParametersFilename = tmp
        dfile = app.OpenSharedParameterFile()
        grp = dfile.Groups.Create('SD A10')
        opt = ExternalDefinitionCreationOptions(name, SpecTypeId.String.Text)
        opt.GUID = Guid(guid)
        opt.Description = desc
        defn = grp.Definitions.Create(opt)
        cats = app.Create.NewCategorySet()
        cats.Insert(Category.GetCategory(doc, bic))
        ok = doc.ParameterBindings.Insert(defn, app.Create.NewInstanceBinding(cats), GroupTypeId.IdentityData)
        if not ok:
            raise Exception('Revit refused to add the parameter "%s".' % name)
    finally:
        try:
            if orig:
                app.SharedParametersFilename = orig
        except Exception:
            pass


# ---------------------------------------------------------------- project list
def parse_list(txt):
    """'LIGHTING, hvac' -> ['Lighting', 'HVAC'];  ALL / blank -> None (no limit)"""
    k = _key(txt)
    if k in ('', 'ALL', 'ANY', 'NONE'):
        return None
    out = []
    for w in str(txt).split(','):
        if w.strip():
            t = parse_sub(w)[0]
            if t not in out:
                out.append(t)
    return out or None


def saved_list(doc):
    p = doc.ProjectInformation.LookupParameter(PROJ_PARAM)
    return (p.AsString() or '') if p is not None else ''


def save_list(doc, allowed):
    if find_param(doc, PROJ_PARAM) is None:
        create_param(doc, PROJ_PARAM, PROJ_GUID, BuiltInCategory.OST_ProjectInformation,
                     'Sub-disciplines this project uses (A10). ALL = no limit.')
        doc.Regenerate()
    doc.ProjectInformation.LookupParameter(PROJ_PARAM).Set(', '.join(allowed) if allowed else 'ALL')


_NAMEPROP = []


def ename(e):
    """element name - also where Dynamo CPython3 cannot read .Name"""
    try:
        n = e.Name
        if n:
            return n
    except Exception:
        pass
    try:
        if not _NAMEPROP:
            _NAMEPROP.append(clr.GetClrType(Element).GetProperty('Name'))
        return str(_NAMEPROP[0].GetValue(e, None))
    except Exception:
        return ''


def find_org(doc):
    """the views browser scheme called ORG_NAME, or None"""
    for b in FilteredElementCollector(doc).OfClass(BrowserOrganization).ToElements():
        try:
            if b.Type == BrowserOrganizationType.Views and ename(b) == ORG_NAME:
                return b
        except Exception:
            pass
    return None


def copy_org(seed_doc, doc):
    """inside a transaction of doc: copy the scheme from the seed file"""
    try:
        from System.Collections.Generic import List
        s = find_org(seed_doc)
        if s is None:
            return 'Browser seed file has no scheme "%s".' % ORG_NAME
        ids = List[ElementId]()
        ids.Add(s.Id)
        ElementTransformUtils.CopyElements(seed_doc, ids, doc, Transform.Identity, CopyPasteOptions())
        doc.Regenerate()
        return 'Browser scheme "%s": ADDED to this project.' % ORG_NAME
    except Exception as ex:
        return 'Browser scheme could not be copied in (%s).' % str(ex).splitlines()[0][:90]


def save_seed(doc, org):
    """keep the scheme in a small empty project so other projects can get it"""
    from System.Collections.Generic import List
    nd = doc.Application.NewProjectDocument(UnitSystem.Metric)
    try:
        t = Transaction(nd, 'A10 seed')
        t.Start()
        ids = List[ElementId]()
        ids.Add(org.Id)
        ElementTransformUtils.CopyElements(doc, ids, nd, Transform.Identity, CopyPasteOptions())
        t.Commit()
        o = SaveAsOptions()
        o.OverwriteExistingFile = True
        nd.SaveAs(SEED, o)
    finally:
        nd.Close(False)


def switch_org(uidoc):
    """open Revit's Browser Organization window and let the helper tick ORG_NAME + OK"""
    if uidoc is None:
        raise Exception('no Revit window')
    clr.AddReference('RevitAPIUI')
    from Autodesk.Revit.UI import RevitCommandId, PostableCommand
    from System.Diagnostics import Process, ProcessStartInfo
    uiapp = uidoc.Application
    cid = RevitCommandId.LookupPostableCommandId(PostableCommand.BrowserOrganization)
    if not uiapp.CanPostCommand(cid):
        raise Exception('Revit is busy')
    ps1 = os.path.join(os.environ.get('TEMP', 'C:\\Temp'), 'A10_browser_switch.ps1')
    with open(ps1, 'w') as f:
        f.write(SWITCH_PS1)
    uiapp.PostCommand(cid)
    psi = ProcessStartInfo('powershell.exe',
                           '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%s" -RevitPid %d '
                           '-Org "%s" -Timeout 180 -Log "%s"' % (ps1, Process.GetCurrentProcess().Id, ORG_NAME, LOG))
    psi.UseShellExecute = False
    psi.CreateNoWindow = True
    Process.Start(psi)


def browser_setup(doc, uidoc, sample, note=''):
    """after a real run: make sure the Project Browser shows Discipline > Sub-Discipline"""
    lines = [note] if note else []
    try:
        cur = BrowserOrganization.GetCurrentBrowserOrganizationForViews(doc)
        cur_name = ename(cur)
    except Exception:
        return lines
    s = sample.LookupParameter(PARAM)
    sub = (s.AsString() or '') if s is not None else ''

    def shows(o):
        try:
            return (not sub) or sub in [fi.Name for fi in o.GetFolderItems(sample.Id)]
        except Exception:
            return False

    org = find_org(doc)
    if org is None:
        if shows(cur):
            lines.append('Project Browser scheme "%s" already shows Discipline > Sub-Discipline.' % cur_name)
            return lines
        lines.append('>> Project Browser: this project has no scheme "%s" and this PC has no seed file yet.' % ORG_NAME)
        lines.append('   ONE TIME: right-click Views > Browser Organization > New "%s" > Grouping: Discipline, then %s, '
                     'then Family and Type > OK > tick it > OK.  Run A10 once more there - after that A10 adds and '
                     'switches the scheme in every project by itself.' % (ORG_NAME, PARAM))
        return lines
    if shows(org) and not os.path.exists(SEED):
        try:
            save_seed(doc, org)
            lines.append('Browser scheme "%s" remembered for all projects: %s' % (ORG_NAME, SEED))
        except Exception as ex:
            lines.append('Could not save the browser seed file (%s).' % str(ex).splitlines()[0][:90])
    if cur_name == ORG_NAME:
        lines.append('Project Browser scheme "%s" is on - views show under Discipline > Sub-Discipline.' % ORG_NAME)
        return lines
    try:
        switch_org(uidoc)
        lines.append('Project Browser: switching from "%s" to "%s" - the Browser Organization window opens and '
                     'closes by itself after this message.' % (cur_name, ORG_NAME))
    except Exception as ex:
        lines.append('>> Could not switch the Project Browser by itself (%s).  Right-click Views > Browser '
                     'Organization > tick "%s" > OK.' % (str(ex).splitlines()[0][:80], ORG_NAME))
    return lines


def browser_check(doc, sample):
    """Where does the Project Browser put this view?  (Revit API can read the scheme, not switch it.)"""
    try:
        bo = BrowserOrganization.GetCurrentBrowserOrganizationForViews(doc)
        scheme = ename(bo)
        path = [fi.Name for fi in bo.GetFolderItems(sample.Id)] if sample is not None else []
    except Exception:
        return []
    s = sample.LookupParameter(PARAM) if sample is not None else None
    sub = (s.AsString() or '') if s is not None else ''
    disc = DISC_NAME.get(sample.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE).AsInteger(), '') \
        if sample is not None else ''
    where = ' > '.join(path) if path else '(top level)'
    lines = ['Project Browser scheme: "%s".  "%s" shows under: %s' % (scheme, sample.Name, where)]
    if sub and not (disc in path and sub in path):
        others = []
        try:
            for bid in FilteredElementCollector(doc).OfClass(BrowserOrganization).ToElementIds():
                b = doc.GetElement(bid)
                if b is not None and ename(b) != scheme:
                    others.append(ename(b))
        except Exception:
            pass
        hint = [n for n in others if 'DISC' in n.upper()]
        lines.append('>> NOT grouped by Discipline > Sub-Discipline.  View > User Interface > Browser Organization'
                     ' > Views > tick %s > OK  (one time per project; the API cannot tick it).'
                     % ('"%s"' % hint[0] if hint else 'a scheme grouped by Discipline, then Sub-Discipline'))
    return lines


def select_views(uidoc, ids):
    """Select the views so they are highlighted in the Project Browser."""
    if uidoc is None or not ids:
        return
    try:
        from System.Collections.Generic import List
        uidoc.Selection.SetElementIds(List[ElementId](ids))
    except Exception:
        pass


def all_views(doc):
    out = []
    for v in FilteredElementCollector(doc).OfClass(View).ToElements():
        if v.IsTemplate or v.ViewType in (ViewType.ProjectBrowser, ViewType.SystemBrowser,
                                          ViewType.Internal, ViewType.Undefined, ViewType.DrawingSheet):
            continue
        if v.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE) is None:
            continue
        out.append(v)
    return out


def fill_empty(doc):
    """views with an empty Sub-Discipline get the name of their discipline -> no ??? folder.  -> count"""
    n = 0
    for v in all_views(doc):
        try:
            s = v.LookupParameter(PARAM)
            if s is None or s.IsReadOnly or (s.AsString() or ''):
                continue
            d = DISC_NAME.get(v.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE).AsInteger(), '')
            if d:
                s.Set(d)
                n += 1
        except Exception:
            pass
    return n


def overview(doc, allowed):
    groups = {}
    for v in all_views(doc):
        p = v.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE)
        d = DISC_NAME.get(p.AsInteger(), '?')
        s = v.LookupParameter(PARAM)
        s = (s.AsString() or '') if s is not None else ''
        groups.setdefault((d, s), []).append(v.Name)
    rows = []
    if allowed:      # allowed sub-disciplines that have no views yet
        for a in allowed:
            d = (parse_sub(a)[1] or '?').title()
            if (d, a) not in groups:
                rows.append('  %s > %s : 0 views' % (d, a))
    bad = []
    for (d, s) in sorted(groups):
        names = sorted(groups[(d, s)])
        tag = ''
        if not s:
            tag = '   (no sub-discipline - shows as ???)'
        elif allowed and s not in allowed:
            tag = '   NOT IN PROJECT LIST'
            bad.append(s)
        rows.append('  %s > %s : %d view%s%s' % (d, s or '???', len(names), '' if len(names) == 1 else 's', tag))
        for n in names[:6]:
            rows.append('      ' + n)
        if len(names) > 6:
            rows.append('      ... +%d more' % (len(names) - 6))
    return rows, bad


# ---------------------------------------------------------------- views
def open_view(doc, uidoc):
    """the open drawing view.  doc.ActiveView is the Project Browser ("Project View") when the browser
    was clicked last, so fall back to the active graphical view, then to any open view tab."""
    cands = []
    try:
        cands.append(doc.ActiveView)
    except Exception:
        pass
    if uidoc is not None:
        try:
            cands.append(uidoc.ActiveGraphicalView)
        except Exception:
            pass
        try:
            for uv in uidoc.GetOpenUIViews():
                cands.append(doc.GetElement(uv.ViewId))
        except Exception:
            pass
    for v in cands:
        try:
            if v is not None and not v.IsTemplate and \
                    v.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE) is not None:
                return v
        except Exception:
            pass
    raise Exception('No drawing view is open. Open a plan / section / elevation / 3D view (or pick views in '
                    'the Project Browser) and run again.')


def selected_views(doc, uidoc):
    """views picked in the Project Browser (or viewports picked on a sheet)"""
    views = []
    if uidoc is None:
        return views
    for eid in uidoc.Selection.GetElementIds():
        e = doc.GetElement(eid)
        if isinstance(e, View) and not e.IsTemplate:
            views.append(e)
        elif isinstance(e, Viewport):
            views.append(doc.GetElement(e.ViewId))
    return views


def get_views(doc, uidoc, how):
    k = _key(how)
    views = []
    if k in ('', 'SELECTED', 'SELECTION', 'SEL'):
        if uidoc is None:
            raise Exception('No selection available - type ACTIVE or view names in input 0.')
        views = selected_views(doc, uidoc)
        if not views:      # nothing picked in the browser -> use the open view
            views = [open_view(doc, uidoc)]
            NOTES.append('Nothing selected in the Project Browser - used the open view "%s".' % views[0].Name)
    elif k in ('ACTIVE', 'CURRENT'):
        views = [open_view(doc, uidoc)]
        NOTES.append('Open view: "%s".' % views[0].Name)
    else:
        words = [_key(w) for w in str(how).split(',') if w.strip()]
        for v in FilteredElementCollector(doc).OfClass(View).ToElements():
            if v.IsTemplate or v.ViewType in (ViewType.ProjectBrowser, ViewType.SystemBrowser,
                                              ViewType.Internal, ViewType.Undefined):
                continue
            if any(w in _key(v.Name) for w in words):
                views.append(v)
        if not views:
            raise Exception('No view name contains: ' + str(how))
    seen, out = set(), []
    for v in views:
        if v.Id.ToString() not in seen:
            seen.add(v.Id.ToString())
            out.append(v)
    return out


def disc_locked(doc, v):
    p = v.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE)
    if p is None:
        return 'no Discipline'
    if p.IsReadOnly:
        t = doc.GetElement(v.ViewTemplateId) if not v.ViewTemplateId.Equals(ElementId.InvalidElementId) else None
        return 'Discipline locked by view template "%s"' % (t.Name if t is not None else '?')
    return ''


def current(v):
    p = v.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE)
    d = DISC_NAME.get(p.AsInteger(), '?') if p is not None else '-'
    s = v.LookupParameter(PARAM)
    return '%s > %s' % (d, (s.AsString() or '-') if s is not None else '-')


def apply(v, disc, sub):
    if disc is not None:
        v.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE).Set(DISC[disc])
    s = v.LookupParameter(PARAM)
    if s is not None and not s.IsReadOnly:
        s.Set(sub or '')


def unique_name(doc, name):
    names = set(v.Name for v in FilteredElementCollector(doc).OfClass(View).ToElements())
    if name not in names:
        return name
    i = 2
    while '%s (%d)' % (name, i) in names:
        i += 1
    return '%s (%d)' % (name, i)


# ---------------------------------------------------------------- input window
MODES = [('ASSIGN', 'Assign - put the views under Discipline > Sub-Discipline'),
         ('COPY', 'Copy - one copy of each view per sub-discipline'),
         ('CLEAR', 'Clear - empty the Sub-Discipline of the views'),
         ('LIST', 'List - show all views by Discipline > Sub-Discipline')]
DISC_ORDER = ['ARCHITECTURAL', 'STRUCTURAL', 'MECHANICAL', 'ELECTRICAL', 'PLUMBING', 'COORDINATION']


def ask_window(doc, uidoc, cur):
    """One input window (Windows Forms: works in pyRevit and in Dynamo, also when the graph runs hidden).
    cur = [views, subs, discipline, mode].  -> [views, subs, discipline, mode, make]  or None on Cancel."""
    clr.AddReference('System.Windows.Forms')
    clr.AddReference('System.Drawing')
    from System.Windows.Forms import (Form, Label, ComboBox, TextBox, Button, DialogResult, ComboBoxStyle,
                                      FormStartPosition, FormBorderStyle)
    from System.Drawing import Point, Size

    nsel = len(selected_views(doc, uidoc))
    try:
        open_name = open_view(doc, uidoc).Name
    except Exception:
        open_name = ''
    allowed = parse_list(saved_list(doc))

    f = Form()
    f.Text = 'A10 Discipline / Sub-Discipline'
    f.ClientSize = Size(470, 330)
    f.FormBorderStyle = FormBorderStyle.FixedDialog
    f.StartPosition = FormStartPosition.CenterScreen
    f.MaximizeBox = False
    f.MinimizeBox = False
    f.TopMost = True

    def label(text, y):
        l = Label()
        l.Text = text
        l.Location = Point(14, y)
        l.Size = Size(442, 18)
        f.Controls.Add(l)

    def combo(y, items, editable=False):
        c = ComboBox()
        c.Location = Point(14, y)
        c.Size = Size(442, 24)
        c.DropDownStyle = ComboBoxStyle.DropDown if editable else ComboBoxStyle.DropDownList
        for it in items:
            c.Items.Add(it)
        f.Controls.Add(c)
        return c

    label('1  Which views', 12)
    c_views = combo(32, ['Views selected in the Project Browser (%d selected)' % nsel,
                         'Open view: %s' % (open_name or '(no drawing view open)'),
                         'Views whose name contains the text below'])
    t_names = TextBox()
    t_names.Location = Point(14, 60)
    t_names.Size = Size(442, 22)
    f.Controls.Add(t_names)
    k = _key(cur[0])
    if k in ('', 'SELECTED', 'SELECTION', 'SEL'):
        c_views.SelectedIndex = 0 if nsel else 1
    elif k in ('ACTIVE', 'CURRENT'):
        c_views.SelectedIndex = 1
    else:
        c_views.SelectedIndex = 2
        t_names.Text = str(cur[0])

    label('2  Sub-discipline  (pick or type.  Copy: several with commas)', 94)
    c_sub = combo(114, allowed or [t for _keys, t, _dk in SUBS], True)
    c_sub.Text = ', '.join([parse_sub(w)[0] for w in str(cur[1] or '').split(',') if w.strip()])

    label('3  Discipline', 148)
    c_disc = combo(168, ['AUTO - from the sub-discipline'] + [d.title() for d in DISC_ORDER])
    c_disc.SelectedIndex = 0
    try:
        forced = parse_disc(cur[2])
        if forced:
            c_disc.SelectedIndex = 1 + DISC_ORDER.index(forced)
    except Exception:
        pass

    label('4  What to do', 202)
    c_mode = combo(222, [m[1] for m in MODES])
    c_mode.SelectedIndex = 0
    for i, m in enumerate(MODES):
        if m[0] == (_key(cur[3]) or 'ASSIGN'):
            c_mode.SelectedIndex = i

    label('Apply = change the project (Ctrl+Z undoes).   Preview = only show.', 258)

    def button(text, x, result):
        b = Button()
        b.Text = text
        b.Location = Point(x, 288)
        b.Size = Size(110, 28)
        b.DialogResult = result
        f.Controls.Add(b)
        return b

    b_ok = button('Apply', 110, DialogResult.OK)
    button('Preview', 228, DialogResult.Yes)
    b_no = button('Cancel', 346, DialogResult.Cancel)
    f.AcceptButton = b_ok
    f.CancelButton = b_no
    try:
        res = int(f.ShowDialog())
        vi, di, mi = int(c_views.SelectedIndex), int(c_disc.SelectedIndex), int(c_mode.SelectedIndex)
        names, sub = str(t_names.Text or '').strip(), str(c_sub.Text or '').strip()
    finally:
        f.Dispose()
    if res not in (int(DialogResult.OK), int(DialogResult.Yes)):
        return None
    if vi == 2 and not names:
        raise Exception('Type a part of the view name(s) in the box under "Which views".')
    how = 'SELECTED' if vi == 0 else ('ACTIVE' if vi == 1 else names)
    return [how, sub, 'AUTO' if di <= 0 else DISC_ORDER[di - 1], MODES[max(mi, 0)][0],
            res == int(DialogResult.OK)]


# ---------------------------------------------------------------- main
def run(doc, uidoc, views_how='SELECTED', subs_txt='LIGHTING', disc_txt='AUTO', mode='ASSIGN',
        name_fmt='{VIEW} - {SUB}', proj_txt='', make=False):
    if doc is None:
        raise Exception('No Revit document open.')
    mode = _key(mode) or 'ASSIGN'
    if mode not in ('ASSIGN', 'COPY', 'CLEAR', 'LIST'):
        raise Exception('Mode must be ASSIGN, COPY, CLEAR or LIST.')

    # ---- this project's allowed sub-disciplines
    saved = saved_list(doc)
    typed = str(proj_txt or '').strip()
    allowed = parse_list(typed if typed else saved)
    save_new = bool(typed) and (', '.join(allowed) if allowed else 'ALL') != (saved or '')
    proj_line = 'Project disciplines: %s%s' % (', '.join(allowed) if allowed else 'ALL (no limit)',
                                               '' if not save_new else
                                               ('   - SAVED in Project Information' if make else
                                                '   - will be saved on RUN = True'))

    force = parse_disc(disc_txt)
    plan = []
    if mode in ('ASSIGN', 'COPY', 'CLEAR'):
        words = [w for w in str(subs_txt or '').split(',') if w.strip()] or ['']
        if _key(subs_txt) in ('PROJECT', 'ALL') and mode == 'COPY':     # one copy per project sub-discipline
            if not allowed:
                raise Exception('Input 1 = %s needs the project list: type it in input 5, e.g. '
                                'LIGHTING, POWER, HVAC, PLUMBING, FIRE.' % _key(subs_txt))
            words = list(allowed)
        for w in (words if mode == 'COPY' else words[:1]):
            sub, d = parse_sub(w) if mode != 'CLEAR' else ('', None)
            d = force or d
            if mode != 'CLEAR' and d is None:
                raise Exception('"%s" is not in the list - set input 2 to the discipline it goes under '
                                '(e.g. ELECTRICAL).' % w.strip())
            if mode != 'CLEAR' and allowed and sub not in allowed:
                raise Exception('"%s" is not used in this project.\nThis project uses: %s\n'
                                'Add it in input 5 (Project disciplines) if the project needs it.'
                                % (sub, ', '.join(allowed)))
            plan.append((sub, d))

    out = ['PREVIEW - nothing changed' if not make else 'DONE - ' + mode, proj_line]

    if mode == 'LIST':
        if make and save_new:
            t = Transaction(doc, 'A10 Project disciplines')
            t.Start()
            try:
                save_list(doc, allowed)
                t.Commit()
            except Exception:
                t.RollBack()
                raise
        rows, bad = overview(doc, allowed)
        out.append('Views by Discipline > Sub-Discipline:')
        out += rows
        if bad:
            out.append('Not in project list: %s - re-file those views (ASSIGN) or add them to input 5.'
                       % ', '.join(sorted(set(bad))))
        withsub = [v for v in all_views(doc) if v.LookupParameter(PARAM) is not None
                   and (v.LookupParameter(PARAM).AsString() or '')]
        if withsub:
            out += browser_check(doc, withsub[0])
        log('\n'.join(out))
        return out

    views = get_views(doc, uidoc, views_how)
    has_param = find_param(doc) is not None
    out.append('Parameter "%s": %s' % (PARAM, 'already in project' if has_param else
                                       ('ADDED to views (Identity Data)' if make else 'missing - will be added')))
    rows, skipped, touched = [], [], []
    seed_doc, org_note, filled = None, '', 0
    if make and find_org(doc) is None and os.path.exists(SEED):
        try:
            seed_doc = doc.Application.OpenDocumentFile(SEED)
        except Exception as ex:
            org_note = 'Browser seed file could not be opened (%s).' % str(ex).splitlines()[0][:90]
    if make:
        t = Transaction(doc, 'A10 Discipline / Sub-Discipline - ' + mode)
        t.Start()
    try:
        if make and not has_param:
            create_param(doc)
            doc.Regenerate()
        if make and save_new:
            save_list(doc, allowed)
        if seed_doc is not None:
            org_note = copy_org(seed_doc, doc)
        for v in views:
            lock = disc_locked(doc, v)
            if mode == 'COPY':
                if not v.CanViewBeDuplicated(ViewDuplicateOption.WithDetailing):
                    skipped.append('%s: cannot be duplicated' % v.Name)
                    continue
                for sub, d in plan:
                    nm = (name_fmt or '{VIEW} - {SUB}').replace('{VIEW}', v.Name).replace('{SUB}', sub.upper())
                    if make:
                        nv = doc.GetElement(v.Duplicate(ViewDuplicateOption.WithDetailing))
                        nm = unique_name(doc, nm)
                        nv.Name = nm
                        if not nv.ViewTemplateId.Equals(ElementId.InvalidElementId) and \
                                nv.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE).IsReadOnly:
                            nv.ViewTemplateId = ElementId.InvalidElementId    # copy only: free it to file it
                        apply(nv, d, sub)
                        touched.append(nv.Id)
                    rows.append('NEW  %s  ->  %s > %s' % (nm, d.title(), sub))
            else:
                sub, d = plan[0]
                if lock and d is not None and mode != 'CLEAR':
                    if lock == 'no Discipline':
                        skipped.append('%s: this kind of view has no Discipline (sheet / schedule / legend)' % v.Name)
                    else:
                        skipped.append('%s: %s (remove the template or tick off Discipline in it)' % (v.Name, lock))
                    continue
                was = current(v)
                if make:
                    apply(v, None if mode == 'CLEAR' else d, sub)
                    touched.append(v.Id)
                now = '%s > %s' % ((d or '').title() or was.split(' >')[0], sub or '-')
                rows.append('%s :  %s  ->  %s' % (v.Name, was, now))
        if make and FILL_EMPTY and mode != 'CLEAR':
            filled = fill_empty(doc)
        if make:
            t.Commit()
    except Exception:
        if make and t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    finally:
        if seed_doc is not None:
            try:
                seed_doc.Close(False)
            except Exception:
                pass
    out += NOTES
    out.append('Views: %d   Changes: %d   Skipped: %d' % (len(views), len(rows), len(skipped)))
    out += rows
    if skipped:
        out.append('SKIPPED:')
        out += ['  ' + s for s in skipped]
    if filled:
        out.append('Other views without a Sub-Discipline: %d filled with their discipline name (no ??? folders).' % filled)
    sample = doc.GetElement(touched[0]) if touched else None
    if make and sample is not None:
        select_views(uidoc, touched)
        out += browser_setup(doc, uidoc, sample, org_note)
        out.append('The %d view(s) are now SELECTED - look for the highlight in the Project Browser.' % len(touched))
    log('\n'.join(out))
    return out


# =====================================================================
#  host glue - Dynamo (IN / OUT) or pyRevit (doc, uidoc, A10_INPUTS)
# =====================================================================
try:
    IN                                                    # noqa - Dynamo
    DYNAMO = True
except NameError:
    DYNAMO = False
TM = None
doc = globals().get('doc')
uidoc = globals().get('uidoc')
if DYNAMO:
    try:
        clr.AddReference('RevitServices')
        from RevitServices.Persistence import DocumentManager
        from RevitServices.Transactions import TransactionManager
        _dyn_doc = DocumentManager.Instance.CurrentDBDocument
        if _dyn_doc is not None:
            doc = _dyn_doc
            TM = TransactionManager
        try:
            uidoc = DocumentManager.Instance.CurrentUIApplication.ActiveUIDocument
        except Exception:
            uidoc = None
    except Exception:
        pass
    RAW = list(IN)
else:
    RAW = list(globals().get('A10_INPUTS', []))


def _inp(i, default):
    try:
        v = RAW[i]
    except Exception:
        return default
    if v is None or (isinstance(v, str) and not v.strip()):
        return default
    return v


def _flag(i, default):
    v = _inp(i, default)
    if isinstance(v, str):
        return v.strip().upper() in ('TRUE', 'YES', '1', 'Y')
    return bool(v)


def _show(lines):
    """result message"""
    try:
        clr.AddReference('RevitAPIUI')
        from Autodesk.Revit.UI import TaskDialog
        td = TaskDialog('A10 Discipline / Sub-Discipline')
        td.MainInstruction = 'Failed' if any(l.startswith('FAILED') for l in lines) else (
            'Preview - nothing changed' if lines and lines[0].startswith('PREVIEW') else 'Done')
        td.MainContent = '\n'.join(lines)[:1900]
        td.Show()
    except Exception:
        pass


QUIET = bool(globals().get('NO_DIALOG'))
ASK = _flag(7, True) and not QUIET and doc is not None
ARGS = [str(_inp(0, 'SELECTED')), str(_inp(1, 'LIGHTING')), str(_inp(2, 'AUTO')), str(_inp(3, 'ASSIGN'))]
MAKE = _flag(6, False)
out = []
for _turn in range(30):                 # window -> Preview -> window again ... until Apply or Cancel
    out = []
    del NOTES[:]
    failed = False
    try:
        if TM is not None:
            TM.Instance.ForceCloseTransaction()
        if ASK:
            try:
                answer = ask_window(doc, uidoc, ARGS)
            except Exception as ex:
                answer = False
                if str(ex).startswith('Type a part'):
                    raise
                ASK = False             # no window on this PC: carry on with inputs 0 - 6
                log('input window failed:\n' + traceback.format_exc())
                NOTES.append('The input window could not open (%s) - used the graph inputs.'
                             % str(ex).splitlines()[0][:80])
            if answer is None:
                out = ['CANCELLED - nothing changed']
                log(out[0])
                break
            if answer:
                ARGS = answer[:4]
                MAKE = answer[4]
        out = run(doc, uidoc, ARGS[0], ARGS[1], ARGS[2], ARGS[3], str(_inp(4, '{VIEW} - {SUB}')),
                  str(_inp(5, '')), MAKE)
    except Exception as ex:
        failed = True
        out.append('FAILED: ' + str(ex))
        log(traceback.format_exc())
    if (DYNAMO or ASK) and not QUIET:
        _show(out)
    if not ASK or (MAKE and not failed):
        break
OUT = out