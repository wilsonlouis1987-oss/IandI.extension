# -*- coding: utf-8 -*-
"""I&I BIM Tools toolkit - shared Revit helpers (pyRevit IronPython)."""
import os
import datetime
import traceback

import clr
clr.AddReference('RevitAPI')
clr.AddReference('RevitAPIUI')
clr.AddReference('System')
import System
from System.Collections.Generic import List
import Autodesk.Revit.DB as DB

import iitk_core as core

LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'IITK_log.txt')

CATEGORIES = {
    'doors': ('Doors', 'OST_Doors'),
    'windows': ('Windows', 'OST_Windows'),
    'walls': ('Walls', 'OST_Walls'),
    'floors': ('Slabs / floors', 'OST_Floors'),
    'roofs': ('Roofs', 'OST_Roofs'),
    'ceilings': ('Ceilings', 'OST_Ceilings'),
    'columns': ('Structural columns', 'OST_StructuralColumns'),
    'acolumns': ('Architectural columns', 'OST_Columns'),
    'beams': ('Beams', 'OST_StructuralFraming'),
    'footings': ('Footings', 'OST_StructuralFoundation'),
    'stairs': ('Stairs', 'OST_Stairs'),
    'rooms': ('Rooms', 'OST_Rooms'),
    'curtain': ('Curtain panels', 'OST_CurtainWallPanels'),
}
ALL_MODEL = ('walls', 'floors', 'roofs', 'ceilings', 'columns', 'acolumns', 'beams', 'footings', 'stairs',
             'doors', 'windows', 'curtain')


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write((u'%s  %s\n' % (datetime.datetime.now(), msg)).encode('utf-8'))
    except Exception:
        pass


def log_error(where):
    log('%s FAILED\n%s' % (where, traceback.format_exc()))


def idv(eid):
    try:
        return eid.Value
    except AttributeError:
        return eid.IntegerValue


def bic(key):
    return getattr(DB.BuiltInCategory, CATEGORIES[key][1])


class Session(object):
    def __init__(self, uiapp):
        self.uidoc = uiapp.ActiveUIDocument
        if self.uidoc is None:
            raise core.UserError('Open a project first.')
        self.doc = self.uidoc.Document
        if self.doc.IsFamilyDocument:
            raise core.UserError('This tool works in a project, not in the family editor.')
        self.selected = list(self.uidoc.Selection.GetElementIds())
        self.levels = sorted(DB.FilteredElementCollector(self.doc).OfClass(DB.Level).ToElements(),
                             key=lambda l: l.Elevation)

    # ------------------------------------------------------------ names and levels
    def level_names(self):
        return [l.Name for l in self.levels]

    def level_of(self, e):
        doc = self.doc
        ids = []
        try:
            ids.append(e.LevelId)
        except Exception:
            pass
        for name in ('FAMILY_BASE_LEVEL_PARAM', 'INSTANCE_REFERENCE_LEVEL_PARAM', 'FAMILY_LEVEL_PARAM',
                     'SCHEDULE_LEVEL_PARAM', 'WALL_BASE_CONSTRAINT', 'STAIRS_BASE_LEVEL_PARAM',
                     'INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM'):
            try:
                p = e.get_Parameter(getattr(DB.BuiltInParameter, name))
                if p is not None:
                    ids.append(p.AsElementId())
            except Exception:
                pass
        for i in ids:
            if i is not None and idv(i) > 0:
                lv = doc.GetElement(i)
                if isinstance(lv, DB.Level):
                    return lv
        return None

    def level_name(self, e):
        lv = self.level_of(e)
        return lv.Name if lv is not None else '(no level)'

    def type_of(self, e):
        try:
            return self.doc.GetElement(e.GetTypeId())
        except Exception:
            return None

    def type_name(self, e):
        t = self.type_of(e)
        return name_of(t) if t is not None else name_of(e)

    # ------------------------------------------------------------ scope
    def collect(self, key):
        return list(DB.FilteredElementCollector(self.doc).OfCategory(bic(key)).WhereElementIsNotElementType().ToElements())

    def elements(self, scope, keys=None):
        """-> [(category key, element)] for the choice made in the "Which ...?" box"""
        keys = keys or scope['cats']
        if not keys:
            raise core.UserError('Tick at least one category.')
        if scope['levels'] is not None and not scope['levels']:
            raise core.UserError('Tick "All levels" or at least one level.')
        found = []
        if scope['selected']:
            if not self.selected:
                raise core.UserError('Nothing is selected. Press "Pick in model..." or choose "All in project".')
            want = dict((idv(DB.ElementId(bic(k))), k) for k in keys)
            for i in self.selected:
                e = self.doc.GetElement(i)
                if e is None or e.Category is None:
                    continue
                k = want.get(idv(e.Category.Id))
                if k is not None and not isinstance(e, DB.ElementType):
                    found.append((k, e))
        else:
            for k in keys:
                found.extend((k, e) for e in self.collect(k))
        if scope['levels'] is not None:
            found = [(k, e) for k, e in found if self.level_name(e) in scope['levels']]
        return found

    # ------------------------------------------------------------ rooms
    def phase_of(self, e):
        try:
            ph = self.doc.GetElement(e.CreatedPhaseId)
            if ph is not None:
                return ph
        except Exception:
            pass
        phases = self.doc.Phases
        return phases.get_Item(phases.Size - 1)

    def room_name_at(self, point, phase):
        try:
            r = self.doc.GetRoomAtPoint(point, phase)
        except Exception:
            r = None
        if r is None:
            return '', None
        return pstr(r, 'ROOM_NAME') or 'ROOM', r

    def sides_of(self, inst):
        """rooms on the two sides of a door / window: (name on +facing, room, name on -facing, room)"""
        p = inst.Location.Point
        n = inst.FacingOrientation
        host = inst.Host
        half = 0.5
        try:
            half = host.Width / 2.0
        except Exception:
            pass
        off = half + 300.0 / core.FT_MM
        phase = self.phase_of(inst)
        up = DB.XYZ(0, 0, 1000.0 / core.FT_MM)
        a, ra = self.room_name_at(p.Add(n.Multiply(off)).Add(up), phase)
        b, rb = self.room_name_at(p.Add(n.Multiply(-off)).Add(up), phase)
        return a, ra, b, rb

    # ------------------------------------------------------------ changes
    def transact(self, name, fn):
        t = DB.Transaction(self.doc, name)
        t.Start()
        try:
            result = fn()
            status = t.Commit()
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            raise
        if status != DB.TransactionStatus.Committed:
            raise core.UserError('Revit did not accept the change, so nothing was changed.')
        log('committed: ' + name)
        return result

    def each(self, items, fn):
        """run fn on every item in its own sub-transaction -> (done, [failed messages])"""
        done, failed = 0, []
        for it in items:
            st = DB.SubTransaction(self.doc)
            st.Start()
            try:
                fn(it)
                st.Commit()
                done += 1
            except Exception as ex:
                st.RollBack()
                failed.append(u'%s' % ex)
                log_error('item')
        return done, failed


def name_of(e):
    if e is None:
        return ''
    try:
        return DB.Element.Name.GetValue(e)
    except Exception:
        try:
            return e.Name
        except Exception:
            return ''


def param(e, bip_name):
    try:
        return e.get_Parameter(getattr(DB.BuiltInParameter, bip_name))
    except Exception:
        return None


def pstr(e, bip_name):
    p = param(e, bip_name)
    if p is None:
        return ''
    return p.AsString() or p.AsValueString() or ''


def pnum(e, bip_name):
    p = param(e, bip_name)
    if p is None or not p.HasValue:
        return None
    return p.AsDouble()


def mark(e):
    return pstr(e, 'ALL_MODEL_MARK')


def lookup(e, names):
    for n in names:
        p = e.LookupParameter(n) if e is not None else None
        if p is not None and p.HasValue:
            return p
    return None


def id_list(ids):
    out = List[DB.ElementId]()
    for i in ids:
        out.Add(i)
    return out


def failed_text(failed):
    if not failed:
        return ''
    seen = []
    for f in failed:
        if f not in seen:
            seen.append(f)
    return '\n\n%d could not be changed:\n- %s' % (len(failed), '\n- '.join(seen[:4]))


# ------------------------------------------------------------ schedules
def schedule_by_name(doc, name):
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule).ToElements():
        if name_of(v).lower() == name.lower():
            return v
    return None


_SCHEMA_ID = 'b3a1f5c2-7d41-4c9e-9a57-1f6a0c2e8d11'


def _schema():
    from Autodesk.Revit.DB import ExtensibleStorage as ES
    s = ES.Schema.Lookup(System.Guid(_SCHEMA_ID))
    if s is None:
        b = ES.SchemaBuilder(System.Guid(_SCHEMA_ID))
        b.SetSchemaName('IIToolkit')
        b.SetReadAccessLevel(ES.AccessLevel.Public)
        b.SetWriteAccessLevel(ES.AccessLevel.Public)
        b.AddSimpleField('Tag', System.String)
        s = b.Finish()
    return ES, s


def tag(element, text):
    """remember that this tool made the element (call inside a transaction)"""
    ES, s = _schema()
    ent = ES.Entity(s)
    ent.Set[System.String](s.GetField('Tag'), text)
    element.SetEntity(ent)


def tag_of(element):
    try:
        ES, s = _schema()
        ent = element.GetEntity(s)
        if ent is None or not ent.IsValid():
            return ''
        return ent.Get[System.String](s.GetField('Tag'))
    except Exception:
        return ''


def own_schedule(session, name, kind, make):
    """the schedule called `name`: ours -> reused; somebody else's -> refused; absent -> make()  (in a transaction)"""
    vs = schedule_by_name(session.doc, name)
    if vs is not None:
        if tag_of(vs) != kind:
            raise core.UserError('A schedule called "%s" already exists and was not made by this tool.\n'
                                 'It is left as it is - type another schedule name.' % name)
        return vs, False
    vs = make()
    vs.Name = name
    tag(vs, kind)
    return vs, True


def schedule_fields(doc, definition, names):
    """add (or find) fields by their schedule names -> {name: field}, [names Revit does not offer here]"""
    have = {}
    for i in range(definition.GetFieldCount()):
        f = definition.GetField(i)
        have[f.GetName().lower()] = f
    offered = {}
    for sf in definition.GetSchedulableFields():
        offered.setdefault(sf.GetName(doc).lower(), sf)
    out, missing = {}, []
    for n in names:
        k = n.lower()
        if k not in have:
            if k not in offered:
                missing.append(n)
                continue
            have[k] = definition.AddField(offered[k])
        out[n] = have[k]
    return out, missing


# ------------------------------------------------------------ yes/no parameter used to filter "selected" schedules
def ensure_flag(session, name, guid, key):
    """bind an instance Yes/No parameter to one category (inside a transaction)"""
    doc = session.doc
    app = doc.Application
    category = DB.Category.GetCategory(doc, bic(key))
    it = doc.ParameterBindings.ForwardIterator()
    while it.MoveNext():
        if it.Key.Name == name:
            if it.Current.Categories.Contains(category):
                return
            raise core.UserError('A parameter "%s" exists but is not on %s. Add that category to it in '
                                 'Manage > Project Parameters.' % (name, CATEGORIES[key][0]))
    old = app.SharedParametersFilename
    path = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'IITK_shared_parameters.txt')
    try:
        if not os.path.exists(path):
            open(path, 'w').close()
        app.SharedParametersFilename = path
        f = app.OpenSharedParameterFile()
        group = f.Groups.get_Item('II Toolkit') or f.Groups.Create('II Toolkit')
        definition = group.Definitions.get_Item(name)
        if definition is None:
            opt = DB.ExternalDefinitionCreationOptions(name, DB.SpecTypeId.Boolean.YesNo)
            opt.GUID = System.Guid(guid)
            definition = group.Definitions.Create(opt)
        cats = app.Create.NewCategorySet()
        cats.Insert(category)
        if not doc.ParameterBindings.Insert(definition, app.Create.NewInstanceBinding(cats), DB.GroupTypeId.Data):
            raise core.UserError('Revit did not add the parameter "%s".' % name)
    finally:
        app.SharedParametersFilename = old or ''
    doc.Regenerate()
