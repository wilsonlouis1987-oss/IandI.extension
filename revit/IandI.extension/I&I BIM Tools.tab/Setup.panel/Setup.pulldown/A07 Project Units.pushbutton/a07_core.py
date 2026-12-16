# -*- coding: utf-8 -*-
# =====================================================================
#  A07 PROJECT + DIMENSION UNITS - one click mm / cm / m / feet-inches / decimal feet   (Revit 2026)   v2
#  Sets the project's display units (Manage > Project Units) for
#    Length (+ the other length-type specs you tick: slab / wall thickness use Length),
#    Area and Volume  -> metric (m2, m3) or imperial (ft2, ft3), with sensible rounding.
#  Dimension types (linear, radial, diameter, arc, spot elevation / coordinate) get the same unit, so the
#  dimensions in every view change too (angular + slope stay).  Optional: name filter, rounding, unit symbol.
#  Nothing in the model moves or changes size - only how numbers are shown (dims, schedules, tags, properties).
#  PREVIEW (make = False) reports old -> new and changes nothing.  One undo (Ctrl+Z).
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import os

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa

LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'A07_units_log.txt')

# choice -> (label, length unit, length accuracy, area unit, area accuracy, volume unit, volume accuracy)
#   accuracy is in the unit itself (Revit rule); feet-inches accuracy is in feet (1/8" = 1/96 ft)
CHOICES = {
    'MM': ('millimetres', 'Millimeters', 1.0, 'SquareMeters', 0.01, 'CubicMeters', 0.01),
    'CM': ('centimetres', 'Centimeters', 0.1, 'SquareMeters', 0.01, 'CubicMeters', 0.01),
    'M': ('metres', 'Meters', 0.001, 'SquareMeters', 0.01, 'CubicMeters', 0.01),
    'FT-IN': ('feet-inches', 'FeetFractionalInches', 1.0 / 96.0, 'SquareFeet', 0.01, 'CubicFeet', 0.01),
    'FT': ('decimal feet', 'Feet', 0.01, 'SquareFeet', 0.01, 'CubicFeet', 0.01),
}


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def norm_choice(choice):
    c = str(choice or 'MM').strip().upper().replace(' ', '').replace('_', '-')
    if c in CHOICES:
        return c
    if c.startswith('MM') or c.startswith('MILLI'):
        return 'MM'
    if c.startswith('CM') or c.startswith('CENTI'):
        return 'CM'
    if c in ('METRE', 'METER', 'METRES', 'METERS'):
        return 'M'
    if c.startswith('FEETINCH') or c.startswith('FT-IN') or c.startswith('FTIN') or "'-" in c or 'INCH' in c:
        return 'FT-IN'
    if c.startswith('DEC') or c in ('FEET', 'FOOT', "'"):
        return 'FT' if c.startswith('DEC') else 'FT-IN'
    raise Exception('Units "{0}" not known - use MM, CM, M, FT-IN (feet-inches) or FT (decimal feet)'.format(choice))


def unit_name(fo):
    """readable name of a FormatOptions' unit"""
    try:
        if fo.UseDefault:
            return 'default'
    except Exception:
        pass
    try:
        tid = fo.GetUnitTypeId()
        try:
            return LabelUtils.GetLabelForUnit(tid)
        except Exception:
            return tid.TypeId.split(':')[-1].split('-')[0]
    except Exception:
        return '?'


def current_units(doc):
    u = doc.GetUnits()
    out = {}
    for key, spec in (('Length', SpecTypeId.Length), ('Area', SpecTypeId.Area), ('Volume', SpecTypeId.Volume)):
        try:
            out[key] = unit_name(u.GetFormatOptions(spec))
        except Exception:
            out[key] = '?'
    return out


def _fo(unit_attr, acc, symbol=False):
    tid = getattr(UnitTypeId, unit_attr)
    fo = FormatOptions(tid)
    try:
        fo.UseDefault = False
    except Exception:
        pass
    try:
        if fo.IsValidAccuracy(acc):
            fo.Accuracy = acc
    except Exception as ex:
        log('accuracy {0} {1}: {2}'.format(unit_attr, acc, ex))
    try:                                                  # 350 cm, 11.5 cm - not 350.0
        if fo.CanSuppressTrailingZeros():
            fo.SuppressTrailingZeros = True
    except Exception:
        pass
    if symbol:
        try:
            syms = [x for x in fo.GetValidSymbols() if x is not None and x.TypeId]
            if syms:
                fo.SetSymbolTypeId(syms[0])
        except Exception as ex:
            log('symbol {0}: {1}'.format(unit_attr, ex))
    return fo


def dim_accuracy(c, rounding, default):
    """rounding typed by the user: metric / decimal feet = number of decimals (0, 1, 2);
    feet-inches = 1/x inch (8 = 1/8", 16 = 1/16", 1 = whole inches).  blank = default"""
    r = str(rounding if rounding is not None else '').strip().replace('"', '')
    if not r:
        return default
    if '/' in r:
        r = r.split('/')[-1]
    try:
        n = float(r)
    except Exception:
        raise Exception('Rounding "{0}" - use decimals (0, 1, 2) or for feet-inches 1/x inch (8, 16)'.format(rounding))
    if c == 'FT-IN':
        return 1.0 / (12.0 * max(1.0, n))
    return 10.0 ** (-int(n))


SKIP_STYLES = ('Angular', 'SpotSlope')


def dim_types(doc, name_filter=''):
    """length-type dimension types (linear, aligned, radial, diameter, arc length, spot elevation / coordinate)"""
    words = [w.strip().upper() for w in str(name_filter or '').split(',') if w.strip() and w.strip().upper() != 'ALL']
    skip_vals = []
    for nm in SKIP_STYLES:
        try:
            skip_vals.append(getattr(DimensionStyleType, nm))
        except Exception:
            pass
    out, skipped = [], []
    for dt in FilteredElementCollector(doc).OfClass(DimensionType):
        try:
            nm = dt.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString() or ''
        except Exception:
            nm = ''
        if not nm:                                        # system "family" rows have no name
            continue
        try:
            st = dt.StyleType
            if any(st == v for v in skip_vals):
                continue
        except Exception:
            pass
        if words and not any(w in nm.upper() for w in words):
            continue
        try:
            fo = dt.GetUnitsFormatOptions()
            if not fo.UseDefault and not UnitUtils.IsValidUnit(SpecTypeId.Length, fo.GetUnitTypeId()):
                skipped.append(nm)
                continue
        except Exception:
            skipped.append(nm)
            continue
        out.append((dt, nm))
    return out, skipped


def dim_unit_name(dt):
    try:
        fo = dt.GetUnitsFormatOptions()
        return 'project' if fo.UseDefault else unit_name(fo)
    except Exception:
        return '?'


def run(doc, choice='MM', area_volume=True, make=True, project=True, dims=True, dim_filter='', rounding='',
        dim_symbol=False):
    if doc is None:
        raise Exception('No Revit document open.')
    c = norm_choice(choice)
    label, lu, la, au, aa, vu, va = CHOICES[c]
    before = current_units(doc)
    out, specs, drows, dskip = [], [], [], []
    if project:
        specs = [('Length', SpecTypeId.Length, lu, la)]
        if area_volume:
            specs += [('Area', SpecTypeId.Area, au, aa), ('Volume', SpecTypeId.Volume, vu, va)]
    dacc = dim_accuracy(c, rounding, la)
    t = Transaction(doc, 'A07 Units -> ' + label)
    t.Start()
    try:
        if specs:
            units = doc.GetUnits()
            for key, spec, ua, acc in specs:
                units.SetFormatOptions(spec, _fo(ua, acc))
            doc.SetUnits(units)
        if dims:
            types, dskip = dim_types(doc, dim_filter)
            for dt, nm in types:
                old = dim_unit_name(dt)
                try:
                    dt.SetUnitsFormatOptions(_fo(lu, dacc, dim_symbol))
                    drows.append((nm, old, dim_unit_name(dt)))
                except Exception as ex:
                    dskip.append('{0} ({1})'.format(nm, str(ex).splitlines()[0][:60]))
        after = current_units(doc)
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if make:
        t.Commit()
        out.append('Units set to {0} in "{1}"'.format(label.upper(), doc.Title))
    else:
        t.RollBack()
        out.append('PREVIEW (RUN = False): nothing changed - "{0}" would get {1}'.format(doc.Title, label.upper()))
    if specs:
        out.append('PROJECT UNITS:')
        for key, spec, ua, acc in specs:
            out.append('  {0}: {1}  ->  {2}'.format(key, before.get(key, '?'), after.get(key, '?')))
        if not area_volume:
            out.append('  Area / Volume left as they were ({0} / {1})'.format(before.get('Area'), before.get('Volume')))
    else:
        out.append('PROJECT UNITS: not changed (still {0})'.format(before.get('Length')))
    if dims:
        out.append('DIMENSION TYPES: {0} set to {1}{2}{3}'.format(
            len(drows), label, ' with unit symbol' if dim_symbol else '',
            '' if not str(rounding or '').strip() else ', rounding ' + str(rounding)))
        for nm, old, new in drows[:12]:
            out.append('  {0}: {1} -> {2}'.format(nm, old, new))
        if len(drows) > 12:
            out.append('  ... and {0} more'.format(len(drows) - 12))
        if dskip:
            out.append('  left alone: ' + ', '.join(dskip[:8]))
        if not drows and not dskip:
            out.append('  no dimension type matched "{0}"'.format(dim_filter))
        out.append('  (angular and slope dimensions are never changed)')
    out.append('Only the display changes - the model keeps its real sizes.  Ctrl+Z undoes it.')
    log('\n'.join(out))
    return out
