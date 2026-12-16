# -*- coding: utf-8 -*-
# B27 FAMILY GENERATOR - builds the spec of b27_spec.py as a real Revit family from an office template, then FLEXES it:
# changes the parameters and measures every solid against what the numbers say it must be.
# IronPython 2.7 (pyRevit button / Revit connector).
from __future__ import division
import os
import clr

clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import (                                                    # noqa
    BuiltInParameter, Color, CurveArrArray, CurveArray, Element, FailureProcessingResult, FailureSeverity,
    FilteredElementCollector, GroupTypeId, HostObjectUtils, IFailuresPreprocessor, IFamilyLoadOptions, Level, Line,
    Material, Options, Plane, PlanarFace, ReferenceArray, ReferencePlane, SaveAsOptions, ShellLayerType, SketchPlane,
    Solid, SpecTypeId, Transaction, View, ViewType, Wall, XYZ)

MM = 1.0 / 304.8
TOL = 0.5 * MM


class B27Error(Exception):
    pass


class _Failures(IFailuresPreprocessor):
    """errors roll the step back and are reported; warnings are noted and removed"""

    def __init__(self, sink):
        self.sink = sink
        self.errors = []

    def PreprocessFailures(self, fa):
        bad = False
        for f in list(fa.GetFailureMessages()):
            text = f.GetDescriptionText()
            if f.GetSeverity() == FailureSeverity.Warning:
                self.sink.append('Revit warning: ' + text)
                fa.DeleteWarning(f)
            else:
                self.errors.append(text)
                bad = True
        return FailureProcessingResult.ProceedWithRollBack if bad else FailureProcessingResult.Continue


def _tx(doc, name, fn, warnings):
    t = Transaction(doc, name)
    t.Start()
    pre = _Failures(warnings)
    opts = t.GetFailureHandlingOptions()
    opts.SetFailuresPreprocessor(pre)
    opts.SetClearAfterRollback(True)
    opts.SetForcedModalHandling(False)
    t.SetFailureHandlingOptions(opts)
    try:
        result = fn()
        status = t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if pre.errors or str(status) != 'Committed':
        raise B27Error('%s: %s' % (name, '; '.join(pre.errors) or 'Revit did not accept the step'))
    return result


def template_path(app, category, template_name):
    roots = []
    try:
        if app.FamilyTemplatePath:
            roots.append(app.FamilyTemplatePath)
    except Exception:
        pass
    base = r'C:\ProgramData\Autodesk\RVT %s\Family Templates' % app.VersionNumber
    roots += [os.path.join(base, 'English'), base]
    for r in roots:
        for folder in (r, os.path.join(r, 'English')):
            p = os.path.join(folder, template_name)
            if os.path.isfile(p):
                return p
    raise B27Error('Family template "%s" not found. Looked in: %s' % (template_name, '; '.join(roots)))


def _name(e):
    return Element.Name.GetValue(e)


class Builder(object):
    def __init__(self, fdoc, spec, mod, log):
        self.doc, self.spec, self.mod, self.log = fdoc, spec, mod, log
        self.win = spec['category'] == 'WINDOW'
        self.ceil = spec['category'] == 'CEILING'
        self.fm = fdoc.FamilyManager
        self.warnings = []
        self.refs = {}          # plane id -> Reference
        self.fparams = {}
        self.pieces = []        # (name, element id)
        # model direction of u (width), v (height), w (depth)
        if self.win:
            self.ax = {'u': XYZ.BasisX, 'v': XYZ.BasisZ, 'w': XYZ.BasisY}
        else:
            self.ax = {'u': XYZ.BasisX, 'v': XYZ.BasisY, 'w': XYZ.BasisZ}
        self.base = {'u': 0.0, 'v': 0.0, 'w': 0.0}     # model coordinate (feet) of the spec's zero on each axis
        self.wsign = -1.0 if self.ceil else 1.0      # ceiling: depth runs downwards

    # ---------------- template
    def _views(self):
        views = [v for v in FilteredElementCollector(self.doc).OfClass(View) if not v.IsTemplate]
        plans = [v for v in views if v.ViewType == ViewType.FloorPlan]
        elev = [v for v in views if v.ViewType == ViewType.Elevation]
        if not plans or not elev:
            raise B27Error('The template has no plan / elevation view.')
        self.plan = plans[0]
        for p in plans:
            if 'ref' in _name(p).lower():
                self.plan = p
        front = [v for v in elev if abs(v.ViewDirection.Y) > 0.9]
        if not front:
            raise B27Error('The template has no front elevation.')
        self.front = front[0]

    def _view_for(self, axis_vec):
        """a view in which planes square to axis_vec are seen edge on"""
        if abs(axis_vec.X) > 0.9 or abs(axis_vec.Y) > 0.9:
            return self.plan
        return self.front

    def _template_planes(self):
        return list(FilteredElementCollector(self.doc).OfClass(ReferencePlane))

    def _find_plane(self, axis_vec, coord):
        for rp in self._template_planes():
            pl = rp.GetPlane()
            if abs(abs(pl.Normal.DotProduct(axis_vec)) - 1.0) < 1e-6 and abs(pl.Origin.DotProduct(axis_vec) - coord) < TOL:
                return rp
        return None

    def prepare_template(self):
        self._views()
        d, v = self.doc, self.spec['values']
        if self.fm.CurrentType is None:
            self.fm.NewType(self.mod.type_name(self.spec))
        else:
            self.fm.RenameCurrentType(self.mod.type_name(self.spec))
        if self.win:
            for nm in ('Width', 'Height'):
                p = self.fm.get_Parameter(nm)
                if p is None:
                    raise B27Error('The window template has no "%s" parameter.' % nm)
                self.fm.Set(p, v[nm] * MM)
                self.fparams[nm] = p
            sill = self.fm.get_Parameter('Default Sill Height')
            if sill is not None:
                self.fm.Set(sill, float(self.spec['settings'].get('sill') or 900) * MM)
            d.Regenerate()
            walls = list(FilteredElementCollector(d).OfClass(Wall))
            if not walls:
                raise B27Error('The window template has no host wall.')
            wall = walls[0]
            face_ref = HostObjectUtils.GetSideFaces(wall, ShellLayerType.Exterior)[0]
            face = wall.GetGeometryObjectFromReference(face_ref)
            n = face.FaceNormal
            if abs(n.Y) < 0.99:
                raise B27Error('The template wall does not run along X.')
            self.base['w'] = face.Origin.Y
            self.wsign = -1.0 if n.Y > 0 else 1.0          # depth runs from outside into the wall
            self.refs['W0'] = face_ref
            sill_z = float(self.spec['settings'].get('sill') or 900) * MM
            levels = list(FilteredElementCollector(d).OfClass(Level))
            if levels:
                sill_z += levels[0].Elevation
            self.base['v'] = sill_z

        if self.ceil:
            from Autodesk.Revit.DB import Ceiling
            hosts = list(FilteredElementCollector(d).OfClass(Ceiling))
            if not hosts:
                raise B27Error('The ceiling template has no host ceiling.')
            face_ref = HostObjectUtils.GetBottomFaces(hosts[0])[0]
            face = hosts[0].GetGeometryObjectFromReference(face_ref)
            self.base['w'] = face.Origin.Z
            # NOT dimensioned from the ceiling face: Revit then moves the parts twice when the family is placed.
            # make_planes() puts a free reference plane at this height instead.

    def _plan_size(self):
        if self.ceil:
            return self.spec['plan']
        return self.spec['values']['Width'], self.spec['values']['Height']

    # ---------------- parameters
    def add_parameters(self):
        spec_type = {'length': SpecTypeId.Length, 'material': SpecTypeId.Reference.Material}
        groups = {'geometry': GroupTypeId.Geometry, 'materials': GroupTypeId.Materials, 'other': GroupTypeId.Constraints}
        for p in self.spec['params']:
            nm = p['name']
            fp = self.fm.get_Parameter(nm)
            if fp is None:
                fp = self.fm.AddParameter(nm, groups[p['group']], spec_type[p['kind']], False)
            self.fparams[nm] = fp
        for p in self.spec['params']:
            fp = self.fparams[p['name']]
            if p['kind'] == 'material':
                self.fm.Set(fp, self._material(p['value']))
            elif p['formula'] is None:
                self.fm.Set(fp, float(p['value']) * MM)
        for p in self.spec['params']:
            if p['formula'] is not None:
                self.fm.SetFormula(self.fparams[p['name']], p['formula'])

    def _material(self, name):
        for m in FilteredElementCollector(self.doc).OfClass(Material):
            if _name(m) == name:
                return m.Id
        mid = Material.Create(self.doc, name)
        m = self.doc.GetElement(mid)
        r, g, b, tr = self.mod.material_rgb(name)
        m.Color = Color(r, g, b)
        m.Transparency = tr
        return mid

    # ---------------- reference planes and labelled dimensions
    def _coord(self, axis, value_mm):
        sign = self.wsign if axis == 'w' else 1.0
        return self.base[axis] + sign * value_mm * MM

    def _new_plane(self, pid, axis, coord):
        a = self.ax[axis]
        view = self._view_for(a)
        big = max(6.0, sum(self._plan_size()) * MM)
        if abs(a.X) > 0.9:
            p0, p1, cut = XYZ(coord, -big, 0), XYZ(coord, big, 0), XYZ.BasisZ
        elif abs(a.Y) > 0.9:
            p0, p1, cut = XYZ(-big, coord, 0), XYZ(big, coord, 0), XYZ.BasisZ
        else:
            p0, p1, cut = XYZ(-big, 0, coord), XYZ(big, 0, coord), XYZ.BasisY
        rp = self.doc.FamilyCreate.NewReferencePlane(p0, p1, cut, view)
        try:
            rp.Name = 'B27 ' + pid
        except Exception:
            pass
        return rp

    def _dim(self, axis, coords_refs, view, label=None, equal=False, slot=0):
        a = self.ax[axis]
        # the dimension line runs along the axis, drawn outside the family, one row per dimension
        along = XYZ.BasisY if abs(a.X) > 0.9 else XYZ.BasisX
        reach = (max(self._plan_size()) + 300 + 80 * slot) * MM
        arr = ReferenceArray()
        for _c, r in coords_refs:
            arr.Append(r)
        lo = min(c for c, _r in coords_refs) - 0.5
        hi = max(c for c, _r in coords_refs) + 0.5
        off = along.Multiply(reach)
        line = Line.CreateBound(off.Add(a.Multiply(lo)), off.Add(a.Multiply(hi)))
        dim = self.doc.FamilyCreate.NewLinearDimension(view, line, arr)
        if equal:
            dim.AreSegmentsEqual = True
        if label is not None:
            dim.FamilyLabel = self.fparams[label]
        return dim

    def make_planes(self):
        mod, spec = self.mod, self.spec
        pos = mod.positions(spec, spec['values'])
        coords, slot, done_sym = {}, 0, set()
        planes = dict((p['id'], p) for p in spec['planes'])
        origin_axis = {}
        for pl in spec['planes']:
            pid, axis = pl['id'], pl['axis']
            coord = self._coord(axis, pos[pid])
            coords[pid] = coord
            if pl['kind'] == 'origin':
                origin_axis[axis] = pid
                if pid in self.refs:                      # host wall face
                    continue
                if axis == 'w' and self.ceil:
                    self.refs[pid] = self._new_plane(pid, axis, coord).GetReference()
                    continue
                if axis == 'w':                           # face based: the host face = reference level
                    levels = list(FilteredElementCollector(self.doc).OfClass(Level))
                    if not levels:
                        raise B27Error('The template has no reference level.')
                    self.base['w'] = levels[0].Elevation
                    coords[pid] = self.base['w']
                    self.refs[pid] = levels[0].GetPlaneReference()
                    continue
                rp = self._find_plane(self.ax[axis], coord)
                if rp is None:
                    if self.win and axis == 'v':
                        rp = self._new_plane(pid, axis, coord)
                    else:
                        raise B27Error('Template centre plane for "%s" not found.' % axis)
                self.refs[pid] = rp.GetReference()
                continue
            if pl['kind'] == 'same':
                self.refs[pid] = self.refs[pl['ref']]
                continue
            existing = self._find_plane(self.ax[axis], coord) if pl['template'] else None
            if existing is not None:                       # the template already drives this one
                self.refs[pid] = existing.GetReference()
                self.log.append('Template plane used for %s' % pid)
                continue
            rp = self._new_plane(pid, axis, coord)
            self.refs[pid] = rp.GetReference()
        self.doc.Regenerate()
        for pl in spec['planes']:
            pid, axis = pl['id'], pl['axis']
            if pl['kind'] in ('origin', 'same') or (pl['template'] and 'Template plane used for %s' % pid in self.log):
                continue
            view = self._view_for(self.ax[axis])
            ref = pl['ref']
            if pl['kind'] == 'offset':
                slot += 1
                self._dim(axis, [(coords[ref], self.refs[ref]), (coords[pid], self.refs[pid])], view,
                          label=pl['param'], slot=slot % 12)
            else:
                key = (ref, pl['param'])
                if key in done_sym:
                    continue
                done_sym.add(key)
                lo = [q for q in spec['planes'] if (q['ref'], q['param']) == key and q['kind'] == 'sym' and q['sign'] < 0][0]
                hi = [q for q in spec['planes'] if (q['ref'], q['param']) == key and q['kind'] == 'sym' and q['sign'] > 0][0]
                a, b, c = lo['id'], ref, hi['id']
                slot += 1
                self._dim(axis, [(coords[a], self.refs[a]), (coords[b], self.refs[b]), (coords[c], self.refs[c])],
                          view, equal=True, slot=slot % 12)
                slot += 1
                self._dim(axis, [(coords[a], self.refs[a]), (coords[c], self.refs[c])], view, label=pl['param'],
                          slot=slot % 12)
        self.coords = coords

    # ---------------- solids
    def _point(self, u, v, w):
        if self.win:
            return XYZ(u, w, v)
        return XYZ(u, v, w)

    def _faces(self, el):
        opt = Options()
        opt.ComputeReferences = True
        out = []
        for g in el.get_Geometry(opt):
            if isinstance(g, Solid) and g.Faces.Size:
                for f in g.Faces:
                    if isinstance(f, PlanarFace):
                        out.append(f)
        return out

    def make_solids(self):
        cats = {}
        owner = self.doc.OwnerFamily.FamilyCategory
        for s in self.spec['solids']:
            w_a, w_b = self.coords[s['w'][0]], self.coords[s['w'][1]]
            w0, w1 = min(w_a, w_b), max(w_a, w_b)
            if s.get('poly'):
                pts = [self._point(q[0] * MM, q[1] * MM, w0) for q in s['poly']]
            else:
                u0, u1 = sorted([self.coords[s['u'][0]], self.coords[s['u'][1]]])
                v0, v1 = sorted([self.coords[s['v'][0]], self.coords[s['v'][1]]])
                pts = [self._point(u0, v0, w0), self._point(u1, v0, w0), self._point(u1, v1, w0),
                       self._point(u0, v1, w0)]
            loop = CurveArray()
            for i in range(len(pts)):
                loop.Append(Line.CreateBound(pts[i], pts[(i + 1) % len(pts)]))
            prof = CurveArrArray()
            prof.Append(loop)
            normal = self.ax['w']
            sketch = SketchPlane.Create(self.doc, Plane.CreateByNormalAndOrigin(normal, pts[0]))
            ext = self.doc.FamilyCreate.NewExtrusion(True, prof, sketch, w1 - w0)
            self.doc.Regenerate()
            if abs(self._extent(ext, 'w')[0] - w0) > TOL or abs(self._extent(ext, 'w')[1] - w1) > TOL:
                ext.StartOffset = 0.0
                ext.EndOffset = -(w1 - w0)
                self.doc.Regenerate()
            # lock the faces to their planes (lattice pieces: top and bottom only, their plan shape is fixed)
            wanted = [('w', s['w'][0]), ('w', s['w'][1])]
            if not s.get('poly'):
                wanted += [('u', s['u'][0]), ('u', s['u'][1]), ('v', s['v'][0]), ('v', s['v'][1])]
            for axis, pid in wanted:
                a = self.ax[axis]
                face = None
                for f in self._faces(ext):
                    if abs(abs(f.FaceNormal.DotProduct(a)) - 1.0) < 1e-6 and abs(f.Origin.DotProduct(a) - self.coords[pid]) < TOL:
                        face = f
                        break
                if face is None or face.Reference is None:
                    raise B27Error('%s: face for plane %s not found.' % (s['name'], pid))
                self.doc.FamilyCreate.NewAlignment(self._view_for(a), self.refs[pid], face.Reference)
            mp = ext.get_Parameter(BuiltInParameter.MATERIAL_ID_PARAM)
            self.fm.AssociateElementParameterToFamilyParameter(mp, self.fparams[s['mat']])
            if s['sub'] not in cats:
                try:
                    sub = None
                    if owner.SubCategories.Contains(s['sub']):
                        sub = owner.SubCategories.get_Item(s['sub'])
                    if sub is None:
                        sub = self.doc.Settings.Categories.NewSubcategory(owner, s['sub'])
                    cats[s['sub']] = sub
                except Exception as ex:
                    self.log.append('Subcategory %s not made: %s' % (s['sub'], ex))
                    cats[s['sub']] = None
            if cats[s['sub']] is not None:
                ext.Subcategory = cats[s['sub']]
            self.pieces.append((s['name'], ext.Id))

    def _extent(self, el, axis):
        """low / high of the real geometry on one axis (feet, model coordinates)"""
        a = self.ax[axis]
        vals = []                      # every corner: slanted lattice pieces have no face square to u / v
        for f in self._faces(el):
            for loop in f.EdgeLoops:
                for edge in loop:
                    for p in edge.Tessellate():
                        vals.append(p.DotProduct(a))
        if not vals:
            raise B27Error('No geometry left on a solid.')
        return min(vals), max(vals)

    # ---------------- flex
    def measure(self, changes):
        """every solid against the numbers -> list of differences"""
        mod, spec = self.mod, self.spec
        pos = mod.positions(spec, mod.evaluate(spec, changes))
        bad = []
        by_name = dict((s['name'], s) for s in spec['solids'])
        for name, eid in self.pieces:
            el = self.doc.GetElement(eid)
            if el is None:
                bad.append('%s was deleted' % name)
                continue
            s = by_name[name]
            for axis in ('u', 'v', 'w'):
                try:
                    lo, hi = self._extent(el, axis)
                except Exception as ex:
                    bad.append('%s: %s' % (name, ex))
                    break
                if s.get('poly') and axis != 'w':
                    k = 0 if axis == 'u' else 1
                    want = [min(q[k] for q in s['poly']) * MM, max(q[k] for q in s['poly']) * MM]
                else:
                    want = sorted([self._coord(axis, pos[s[axis][0]]), self._coord(axis, pos[s[axis][1]])])
                if abs(lo - want[0]) > TOL or abs(hi - want[1]) > TOL:
                    bad.append('%s %s: is %.1f..%.1f, should be %.1f..%.1f mm'
                               % (name, axis, lo / MM, hi / MM, want[0] / MM, want[1] / MM))
        bad.sort(key=lambda t: ' w:' not in t)        # depth faults first
        return bad

    def _set(self, values):
        for nm, v in values.items():
            self.fm.Set(self.fparams[nm], v * MM)
        self.doc.Regenerate()

    def flex(self):
        results = []
        base = self.spec['values']
        first = self.measure({})
        results.append(('As generated', not first, first[:4]))
        for title, changes in self.mod.flex_cases(self.spec):
            try:
                _tx(self.doc, 'B27 flex ' + title, lambda c=changes: self._set(c), self.warnings)
                diff = self.measure(changes)
            except Exception as ex:
                diff = [str(ex)]
            results.append((title, not diff, diff[:4]))
            back = dict((k, base[k]) for k in changes)
            try:
                _tx(self.doc, 'B27 flex back', lambda c=back: self._set(c), self.warnings)
            except Exception as ex:
                results.append((title + ' - back to start', False, [str(ex)]))
                break
        if self.win:
            results += self._flex_sill()
        last = self.measure({})
        results.append(('Back to the first size', not last, last[:4]))
        return results

    def _flex_sill(self):
        sill = self.fm.get_Parameter('Default Sill Height')
        if sill is None:
            return []
        old_value = self.fm.CurrentType.AsDouble(sill)
        old_base = self.base['v']
        title = 'Sill height + 200'
        try:
            _tx(self.doc, 'B27 flex sill', lambda: (self.fm.Set(sill, old_value + 200 * MM), self.doc.Regenerate()),
                self.warnings)
            self.base['v'] = old_base + 200 * MM
            diff = self.measure({})
        except Exception as ex:
            diff = [str(ex)]
        self.base['v'] = old_base
        try:
            _tx(self.doc, 'B27 flex sill back', lambda: (self.fm.Set(sill, old_value), self.doc.Regenerate()),
                self.warnings)
        except Exception as ex:
            diff = diff + [str(ex)]
        return [(title, not diff, diff[:4])]


class _LoadOptions(IFamilyLoadOptions):
    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        overwriteParameterValues.Value = True
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source, overwriteParameterValues):
        overwriteParameterValues.Value = True
        return True


def generate(app, spec, mod, out_folder, keep_failed=True):
    """build, flex, save -> {'path', 'ok', 'flex': [(title, ok, notes)], 'log': [..], 'warnings': [..]}"""
    tpl = template_path(app, spec['category'], mod.TEMPLATES[spec['category']])
    fdoc = app.NewFamilyDocument(tpl)
    log = ['Template: ' + tpl]
    try:
        b = Builder(fdoc, spec, mod, log)
        _tx(fdoc, 'B27 template and parameters', lambda: (b.prepare_template(), b.add_parameters()), b.warnings)
        _tx(fdoc, 'B27 reference planes', b.make_planes, b.warnings)
        _tx(fdoc, 'B27 solids', b.make_solids, b.warnings)
        log.append('%d solids, %d parameters' % (len(b.pieces), len(spec['params'])))
        results = b.flex()
        ok = all(r[1] for r in results)
        path = None
        if ok or keep_failed:
            if not os.path.isdir(out_folder):
                os.makedirs(out_folder)
            name = mod.family_file_name(spec) + ('' if ok else '_FLEX-FAILED')
            path = os.path.join(out_folder, name + '.rfa')
            so = SaveAsOptions()
            so.OverwriteExistingFile = True
            so.MaximumBackups = 1
            fdoc.SaveAs(path, so)
        return {'path': path, 'ok': ok, 'flex': results, 'log': log, 'warnings': b.warnings[:20]}
    finally:
        try:
            fdoc.Close(False)
        except Exception:
            pass


def load_into(doc, path):
    """load (or reload) the saved family into a project -> family name"""
    app = doc.Application
    fdoc = app.OpenDocumentFile(path)
    try:
        fam = fdoc.LoadFamily(doc, _LoadOptions())
        return _name(fam)
    finally:
        fdoc.Close(False)


def report_text(result):
    lines = []
    lines.append('FLEX TEST: ' + ('PASSED' if result['ok'] else 'FAILED - not a parametric family yet'))
    for title, ok, notes in result['flex']:
        lines.append('  %s  %s' % ('OK  ' if ok else 'FAIL', title))
        for n in notes:
            lines.append('          ' + n)
    for w in result['warnings']:
        lines.append(w)
    lines += result['log']
    if result['path']:
        lines.append('Saved: ' + result['path'])
    return '\r\n'.join(lines)
