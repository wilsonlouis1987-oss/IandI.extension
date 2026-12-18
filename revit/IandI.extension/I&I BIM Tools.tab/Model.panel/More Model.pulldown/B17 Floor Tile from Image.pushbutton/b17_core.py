# -*- coding: utf-8 -*-
# =====================================================================
#  B17 FLOOR TILE PATTERN FROM A PICTURE   (Revit 2026)   v1
#  Picture of a tiled floor / tile layout (JPG / PNG ...)  ->
#    1. joint lines read from the picture: tile shape (square / long) and layout
#       GRID (straight), BRICK (1/2 offset), BRICK3 (1/3 offset), HERRINGBONE - straight or turned 45 deg
#    2. you give the tile size in mm (a picture has no scale): "600" or "600 x 1200"
#    3. Revit model fill pattern + material "TILE_<w>x<h>_<layout>" -> painted on the top of the floors
#  No picture = typed size + layout.  Run again = pattern / material updated.  pyRevit (IronPython) + Dynamo CPython3.
# =====================================================================
import math, os, re

try:
    import clr
    clr.AddReference('RevitAPI')
    clr.AddReference('System.Drawing')
    from Autodesk.Revit.DB import *                       # noqa
    import System
    import System.Drawing as SD
    import System.Drawing.Imaging as SDI
    import System.Drawing.Drawing2D as SD2
    from System.Collections.Generic import List
    REVIT = True
except Exception:
    REVIT = False

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B17_tile_log.txt')
LAYOUTS = ('GRID', 'BRICK', 'BRICK3', 'HERRINGBONE')


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


# ------------------------------------------------------------------ picture -> grey rows (list of lists 0..255)
def load_gray(path, max_px=500):
    from System.Runtime.InteropServices import Marshal
    src = SD.Bitmap(path)
    try:
        W0, H0 = src.Width, src.Height
        f = min(1.0, float(max_px) / max(W0, H0))
        W, H = max(8, int(W0 * f)), max(8, int(H0 * f))
        bmp = SD.Bitmap(W, H, SDI.PixelFormat.Format24bppRgb)
        g = SD.Graphics.FromImage(bmp)
        try:
            g.InterpolationMode = SD2.InterpolationMode.HighQualityBicubic
            g.DrawImage(src, SD.Rectangle(0, 0, W, H))
        finally:
            g.Dispose()
    finally:
        src.Dispose()
    data = bmp.LockBits(SD.Rectangle(0, 0, W, H), SDI.ImageLockMode.ReadOnly, SDI.PixelFormat.Format24bppRgb)
    try:
        stride = abs(data.Stride)
        arr = System.Array.CreateInstance(System.Byte, stride * H)
        Marshal.Copy(data.Scan0, arr, 0, stride * H)
    finally:
        bmp.UnlockBits(data)
        bmp.Dispose()
    s = str(System.Text.Encoding.GetEncoding(28591).GetString(arr))
    rows = []
    for y in range(H):
        r = s[y * stride: y * stride + 3 * W]
        b, gg, rr = r[0::3], r[1::3], r[2::3]
        rows.append([(ord(rr[i]) * 299 + ord(gg[i]) * 587 + ord(b[i]) * 114) // 1000 for i in range(W)])
    return rows


def period(p, lo=4, hi=None):
    """main repeat distance (px) of a profile and how clear it is (0..1): the strongest repeat,
       taking the shortest one that is nearly as strong (so not a multiple of it)"""
    n = len(p)
    hi = min(hi or n // 2, n // 2)
    if hi <= lo + 2:
        return None, 0.0
    m = sum(p) / float(n)
    q = [v - m for v in p]
    r0 = sum(v * v for v in q) or 1.0
    rs = []
    for k in range(lo, hi):
        rs.append((k, sum(q[i] * q[i + k] for i in range(n - k)) / r0 * n / float(n - k)))
    peaks = [(i, k, r) for i, (k, r) in enumerate(rs[1:-1], 1)
             if r > rs[i - 1][1] and r >= rs[i + 1][1] and r > 0.15]
    if not peaks:
        return None, 0.0
    best = max(r for i, k, r in peaks)
    i, k, r = min((pk for pk in peaks if pk[2] >= 0.8 * best), key=lambda pk: pk[1])
    a_, b_, c_ = rs[i - 1][1], rs[i][1], rs[i + 1][1]
    den = a_ - 2 * b_ + c_
    if abs(den) > 1e-9:
        return k + 0.5 * (a_ - c_) / den, min(1.0, r)
    return float(k), min(1.0, r)


def _peaks(p, per):
    """positions of the joint lines (one per period)"""
    n = len(p)
    out = []
    x = 0
    while x < n:
        hi = min(n, int(x + per))
        if hi - x < 2:
            break
        seg = p[x:hi]
        k = max(range(len(seg)), key=lambda i: seg[i])
        out.append(x + k)
        x = x + k + int(per * 0.5) + 1
    return out


# ------------------------------------------------------------------ joints -> layout (pure Python)  v2
def _grad(g):
    H, W = len(g), len(g[0])
    gx = [[0] * W for _ in range(H)]
    gy = [[0] * W for _ in range(H)]
    for y in range(1, H - 1):
        r0, r1, r2 = g[y - 1], g[y], g[y + 1]
        ox, oy = gx[y], gy[y]
        for x in range(1, W - 1):
            ox[x] = r1[x + 1] - r1[x - 1]
            oy[x] = r2[x] - r0[x]
    return gx, gy


def _diag_share(gx, gy):
    """share of strong edges running at 45 / 135 deg"""
    mags = []
    for ry, rx in zip(gy, gx):
        for a, b in zip(rx, ry):
            m = abs(a) + abs(b)
            if m:
                mags.append(m)
    if not mags:
        return 0.0
    mags.sort()
    thr = mags[int(len(mags) * 0.8)]
    d = n = 0
    for ry, rx in zip(gy, gx):
        for a, b in zip(rx, ry):
            if abs(a) + abs(b) >= thr:
                n += 1
                if 0.45 < abs(a) / float(abs(a) + abs(b)) < 0.55 or (abs(a) > 0 and abs(b) > 0 and 0.6 < abs(a) / float(abs(b)) < 1.66):
                    d += 1
    return d / float(n or 1)


def _rotate45(g):
    """picture turned 45 deg (inner square only)"""
    H, W = len(g), len(g[0])
    cx, cy = W / 2.0, H / 2.0
    s = int(min(W, H) / math.sqrt(2.0)) - 2
    c = math.cos(math.pi / 4)
    out = []
    for j in range(s):
        row = []
        v = j - s / 2.0
        for i in range(s):
            u = i - s / 2.0
            x = int(cx + u * c - v * c)
            y = int(cy + u * c + v * c)
            row.append(g[y][x] if 0 <= x < W and 0 <= y < H else 128)
        out.append(row)
    return out


def _transpose(g):
    return [list(r) for r in zip(*g)]


def _coverage(edge_rows, lines, frac=0.3):
    """how much of each joint line is really a joint (1 = unbroken line, ~0.7 = herringbone dashes)"""
    vals = []
    for y in lines:
        if y < 2 or y > len(edge_rows) - 3:
            continue
        best = None
        for yy in (y - 1, y, y + 1):
            r = [abs(v) for v in edge_rows[yy][2:-2]]
            if best is None or sum(r) > sum(best):
                best = r
        if not best:
            continue
        hi = sorted(best)[int(len(best) * 0.9)] or 1
        vals.append(sum(1 for v in best if v >= frac * hi) / float(len(best)))
    if not vals:
        return 0.0
    vals.sort()
    return vals[len(vals) // 2]


def _band_period_and_stagger(g, gx, rows_at):
    W = len(g[0])
    pers, profs = [], []
    for a, b in zip(rows_at, rows_at[1:]):
        if b - a < 4:
            continue
        prof = [0.0] * W
        for y in range(a + 2, b - 1):
            r = gx[y]
            for x in range(W):
                prof[x] += abs(r[x])
        profs.append(prof)
        p, s = period(prof)
        if p:
            pers.append(p)
    if not pers:
        return None, 0.0
    pers.sort()
    per = pers[len(pers) // 2]
    phases = []
    for prof in profs:
        best, bx = -1.0, 0
        for s in range(int(per)):
            v, x = 0.0, float(s)
            while x < W:
                v += prof[int(x)]
                x += per
            if v > best:
                best, bx = v, s
        phases.append(bx / per)
    d = [((q - p) % 1.0) for p, q in zip(phases, phases[1:])]
    d = sorted(min(v, 1.0 - v) for v in d)
    return per, (d[len(d) // 2] if d else 0.0)


def _k_from_dashes(edge_rows, lines, w):
    """herringbone: along a joint line a dash = (length + width), a gap = (length - width) -> length / width"""
    ks = []
    for y in lines:
        if y < 2 or y > len(edge_rows) - 3:
            continue
        r = [max(abs(edge_rows[yy][x]) for yy in (y - 1, y, y + 1)) for x in range(len(edge_rows[0]))]
        hi = sorted(r)[int(len(r) * 0.9)] or 1
        on = [v >= 0.3 * hi for v in r]
        for want in (True, False):                        # crossing joints = tiny blips: fill them in both ways
            x = 0
            while x < len(on):
                if on[x] == want:
                    x0 = x
                    while x < len(on) and on[x] == want:
                        x += 1
                    if x - x0 <= 3 and x0 > 0 and x < len(on):
                        for i in range(x0, x):
                            on[i] = not want
                else:
                    x += 1
        runs, x, n = [], 0, len(on)
        while x < n:                                      # runs of joint / no joint
            v = on[x]
            x0 = x
            while x < n and on[x] == v:
                x += 1
            runs.append([v, x0, x])
        merged = []
        for v, x0, x1 in runs:                            # a crossing joint makes a tiny blip: ignore it
            if merged and (x1 - x0) <= 3 and not v:
                merged[-1][2] = x1
                continue
            if merged and merged[-1][0] == v:
                merged[-1][2] = x1
            else:
                merged.append([v, x0, x1])
        inner = [m for m in merged if m[1] > 0 and m[2] < n]  # cut-off pieces at the picture edge do not count
        for v, x0, x1 in inner:
            L = (x1 - x0) / float(w)
            if v and L >= 1.8:
                ks.append(L - 1.0)
            elif not v and L >= 0.6:
                ks.append(L + 1.0)
    if len(ks) < 2:
        return None
    ks.sort()
    return ks[len(ks) // 2]


def read_tiles(g):
    """grey rows -> dict(layout GRID / BRICK / BRICK3 / HERRINGBONE, rot deg, w_px along, h_px across, k, report)"""
    gx, gy = _grad(g)
    rot = 0.0
    dshare = _diag_share(gx, gy)
    if dshare > 0.5:                                      # joints at 45 deg: turn the picture straight first
        g = _rotate45(g)
        gx, gy = _grad(g)
        rot = 45.0
    prow = [sum(abs(v) for v in r) for r in gy]
    pcol = [sum(abs(gx[y][x]) for y in range(len(gx))) for x in range(len(gx[0]))]
    py, sy = period(prow)
    px, sx = period(pcol)
    if not (px or py):
        raise Exception('no regular joints found in the picture - type the layout and size instead')
    px, py = px or py, py or px
    rows_at = _peaks(prow, py)
    cols_at = _peaks(pcol, px)
    cov_h = _coverage(gy, rows_at)
    cov_v = _coverage(_transpose(gx), cols_at)
    rep = 'joints {0:.0f} / {1:.0f} px apart, unbroken {2:.0%} / {3:.0%}'.format(py, px, cov_h, cov_v)
    if cov_h >= 0.85 and cov_v >= 0.85:
        return {'layout': 'GRID', 'rot': rot, 'w_px': px, 'h_px': py, 'k': None, 'report': 'straight grid, ' + rep}
    if cov_h >= 0.85 or cov_v >= 0.85:
        if cov_v > cov_h:                                 # columns unbroken: a brick bond running up the picture
            g, gx = _transpose(g), _transpose(gy)
            rows_at, rot = cols_at, rot + 90.0
        per, st = _band_period_and_stagger(g, gx, rows_at)
        lay = 'BRICK' if st > 0.4 else ('BRICK3' if st > 0.22 else 'GRID')
        h = py if rot % 180 == 0 else px
        return {'layout': lay, 'rot': rot, 'w_px': per or px, 'h_px': h, 'k': None,
                'report': '{0} bond, row shift {1:.2f}, '.format(lay.lower(), st) + rep}
    w = (px + py) / 2.0
    k = _k_from_dashes(gy, rows_at, w) or _k_from_dashes(_transpose(gx), cols_at, w)
    if not k:                                             # fall back on how broken the lines are: share = (k+1)/2k
        c = (cov_h + cov_v) / 2.0
        k = 1.0 / max(0.05, 2.0 * c - 1.0)
    k = max(1.5, min(6.0, round(k * 2.0) / 2.0))
    return {'layout': 'HERRINGBONE', 'rot': rot, 'w_px': w * k, 'h_px': w, 'k': k,
            'report': 'herringbone, tile about {0:.1f} : 1, '.format(k) + rep}


# ------------------------------------------------------------------ herringbone tiling (W = tile width, k = length / width)
def herringbone_edges(k):
    """unit cell: H brick [0,k]x[0,1], V brick [k-1,k]x[1,k+1]; lattice t1=(-1,1), t2=(k,k).
       bottom + left edges of every brick draw each joint once.  -> [(angle, origin, length)]"""
    return [(0.0, (0.0, 0.0), k), (90.0, (0.0, 0.0), 1.0), (0.0, (k - 1.0, 1.0), 1.0), (90.0, (k - 1.0, 1.0), k)]


def parse_size(text):
    nums = [float(v) for v in re.findall(r'[\d.]+', str(text or '').replace(',', '.'))]
    if not nums:
        return 600.0, None
    return nums[0], (nums[1] if len(nums) > 1 else None)


# ------------------------------------------------------------------ Revit: fill pattern + material + paint
def _grid(angle, origin_uv, offset, shift, segs=None):
    g = FillGrid()
    g.Angle = angle
    g.Origin = origin_uv
    g.Offset = offset
    g.Shift = shift
    if segs:
        lst = List[float]()
        for s in segs:
            lst.Add(s)
        g.SetSegments(lst)
    return g


def make_pattern(doc, name, layout, w_mm, h_mm, rot_deg=0.0):
    """model fill pattern: w along the rows, h across them (mm)"""
    W, H = w_mm * MMF, h_mm * MMF
    r = math.radians(rot_deg)
    grids = List[FillGrid]()
    if layout == 'HERRINGBONE':                          # w_mm = tile length, h_mm = tile width
        Wt = min(W, H)
        k = max(W, H) / Wt
        for ang, (ox, oy), ln in herringbone_edges(k):
            o = UV((ox * math.cos(r) - oy * math.sin(r)) * Wt, (ox * math.sin(r) + oy * math.cos(r)) * Wt)
            if ang == 0.0:                                # next line = t1 = (-1, 1): shift -1, offset 1
                grids.Add(_grid(r, o, Wt, -Wt, [ln * Wt, (2 * k - ln) * Wt]))
            else:                                         # vertical: normal (-1, 0) -> offset 1, shift +1
                grids.Add(_grid(r + math.pi / 2, o, Wt, Wt, [ln * Wt, (2 * k - ln) * Wt]))
    else:
        grids.Add(_grid(r, UV(0, 0), H, 0.0))                              # row joints
        if layout == 'GRID':
            grids.Add(_grid(r + math.pi / 2, UV(0, 0), W, 0.0))
        elif layout == 'BRICK':                                            # joints shift half a tile per row
            grids.Add(_grid(r + math.pi / 2, UV(0, 0), W / 2.0, H, [H, H]))
        else:                                                              # BRICK3: a third per row
            grids.Add(_grid(r + math.pi / 2, UV(0, 0), W / 3.0, H, [H, 2 * H]))
    fp = FillPattern(name, FillPatternTarget.Model, FillPatternHostOrientation.ToHost)
    fp.SetFillGrids(grids)
    old = None
    for e in FilteredElementCollector(doc).OfClass(FillPatternElement):
        try:
            if e.Name == name and e.GetFillPattern().Target == FillPatternTarget.Model:
                old = e
                break
        except Exception:
            pass
    if old is not None:
        old.SetFillPattern(fp)
        return old, False
    return FillPatternElement.Create(doc, fp), True


def make_material(doc, name, pattern_id):
    mat = None
    for m in FilteredElementCollector(doc).OfClass(Material):
        if m.Name == name:
            mat = m
            break
    new = mat is None
    if new:
        mat = doc.GetElement(Material.Create(doc, name))
        try:
            mat.Color = Color(225, 220, 210)
        except Exception:
            pass
    for prop in ('SurfaceForegroundPatternId',):
        try:
            setattr(mat, prop, pattern_id)
        except Exception:
            try:
                mat.SurfacePatternId = pattern_id                     # older API name
            except Exception:
                pass
    try:
        mat.SurfaceForegroundPatternColor = Color(120, 120, 120)
    except Exception:
        pass
    return mat, new


def top_faces(floor):
    opt = Options()
    opt.ComputeReferences = True
    res = []
    for g in floor.get_Geometry(opt):
        if tname_of(g) == 'Solid' and g.Volume > 0:
            for f in g.Faces:
                try:
                    if tname_of(f) == 'PlanarFace' and f.FaceNormal.Z > 0.9:
                        res.append(f)
                except Exception:
                    pass
    return res


def tname_of(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def floors_to_paint(doc, uidoc, how):
    h = (how or 'VIEW').strip().upper()
    if h.startswith('N'):
        return [], 'none (pattern + material only)'
    sel = []
    try:
        sel = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
        sel = [e for e in sel if tname_of(e) == 'Floor']
    except Exception:
        sel = []
    if h.startswith('S') and sel:
        return sel, '{0} selected floor(s)'.format(len(sel))
    view = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    fl = [e for e in FilteredElementCollector(doc, view.Id).OfClass(Floor)]
    return fl, 'all {0} floor(s) in "{1}"'.format(len(fl), view.Name) + (' (nothing selected)' if h.startswith('S') else '')


try:
    class _Cap(IFailuresPreprocessor):
        __namespace__ = 'B17_TILE'

        def PreprocessFailures(self, fa):
            for f in fa.GetFailureMessages():
                try:
                    if f.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(f)
                except Exception:
                    pass
            return FailureProcessingResult.Continue
except Exception:
    _Cap = None


def in_tx(doc, name, fn):
    t = Transaction(doc, name)
    if _Cap is not None:
        try:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(_Cap())
            t.SetFailureHandlingOptions(o)
        except Exception:
            pass
    t.Start()
    try:
        r = fn()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    t.Commit()
    return r


def show_patterns(doc, view):
    """floor surface patterns are often switched off in plan views (template default): switch them on here"""
    try:
        if view.ViewTemplateId != ElementId.InvalidElementId:
            return 'CHECK view "{0}" has a view template - switch on Floors > Surface patterns there'.format(view.Name)
        cat = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Floors)
        o = view.GetCategoryOverrides(cat.Id)
        if not o.IsSurfaceForegroundPatternVisible:
            o.SetSurfaceForegroundPatternVisible(True)
            view.SetCategoryOverrides(cat.Id, o)
            msg = 'Floor surface patterns switched on in "{0}" (they were off)'.format(view.Name)
        else:
            msg = ''
        try:
            if str(view.DisplayStyle) in ('Textures', 'Realistic', '5', '6'):
                msg += ('; ' if msg else '') + 'CHECK "{0}" is in {1} style: tile lines show in Shaded / Hidden Line / Consistent Colors'.format(
                    view.Name, view.DisplayStyle)
        except Exception:
            pass
        return msg
    except Exception as ex:
        return 'CHECK could not switch on floor patterns: ' + str(ex)


def show_patterns_all(doc, active):
    """switch floor surface patterns on in every floor plan + the view you are in (views with a template are listed)"""
    views = [v for v in FilteredElementCollector(doc).OfClass(ViewPlan)
             if not v.IsTemplate and v.ViewType in (ViewType.FloorPlan, ViewType.EngineeringPlan, ViewType.AreaPlan)]
    if active is not None and all(v.Id != active.Id for v in views):
        views.append(active)
    on, tpl, notes = [], [], []
    cat = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Floors)
    for v in views:
        try:
            if v.ViewTemplateId != ElementId.InvalidElementId:
                tpl.append(v.Name)
                continue
            o = v.GetCategoryOverrides(cat.Id)
            if not o.IsSurfaceForegroundPatternVisible:
                o.SetSurfaceForegroundPatternVisible(True)
                v.SetCategoryOverrides(cat.Id, o)
                on.append(v.Name)
        except Exception:
            pass
    if on:
        notes.append('Floor surface patterns switched on in {0} view(s): {1}'.format(len(on), ', '.join(on)[:300]))
    if tpl:
        notes.append('CHECK {0} view(s) use a view template - switch on Floors > Surface patterns in the template: {1}'.format(
            len(tpl), ', '.join(tpl)[:200]))
    try:
        if active is not None and str(active.DisplayStyle) in ('Textures', 'Realistic'):
            notes.append('CHECK "{0}" is in {1} style: tile lines show in Shaded / Hidden Line / Consistent Colors'.format(
                active.Name, active.DisplayStyle))
    except Exception:
        pass
    return '; '.join(notes)


def run(doc, uidoc, picture='', size='600', layout='AUTO', rot=0.0, name='', paint='VIEW', make=True):
    out = []
    lay = (layout or 'AUTO').strip().upper()
    if lay.startswith('DIAG'):
        lay, rot = 'GRID', rot + 45.0
    if lay.startswith('HERR') and lay != 'HERRINGBONE':
        lay = 'HERRINGBONE'
    w_mm, h_mm = parse_size(size)
    pic = str(picture or '').strip().strip('"')
    if pic and pic.lower() != 'no file selected.':
        if not os.path.isfile(pic):
            raise Exception('Picture not found: ' + pic)
        info = read_tiles(load_gray(pic))
        out.append('Picture: ' + info['report'])
        if lay == 'AUTO':
            lay = info['layout']
            rot = rot + info['rot']
        if h_mm is None:                                  # one size typed: the other from the picture's proportion
            if lay == 'HERRINGBONE':
                h_mm = round(w_mm * (info['k'] or 2.0) / 5.0) * 5.0     # typed = width, length = k x width
            else:
                h_mm = round(w_mm * info['h_px'] / info['w_px'] / 5.0) * 5.0
    if lay not in LAYOUTS:
        lay = 'GRID'
    if h_mm is None:
        h_mm = w_mm * 2.0 if lay == 'HERRINGBONE' else w_mm
    if lay == 'HERRINGBONE':
        w_mm, h_mm = min(w_mm, h_mm), max(w_mm, h_mm)    # width x length
    name = name or 'TILE_{0:.0f}x{1:.0f}_{2}{3}'.format(w_mm, h_mm, lay, '_{0:g}DEG'.format(rot % 180) if rot % 180 else '')
    out.insert(0, 'Tile {0:.0f} x {1:.0f} mm, {2} layout{3} -> pattern + material "{4}"'.format(
        w_mm, h_mm, lay.lower(), ', turned {0:g} deg'.format(rot % 180) if rot % 180 else '', name))
    if not make:
        out.insert(0, 'ONLY READ (Make it = False): nothing made')
        return out
    floors, how = floors_to_paint(doc, uidoc, paint)
    st = {'faces': 0, 'fail': 0}

    def work():
        fpe, new_p = make_pattern(doc, name, lay, w_mm, h_mm, rot)
        mat, new_m = make_material(doc, name, fpe.Id)
        st['new'] = (new_p, new_m)
        for fl in floors:
            for f in top_faces(fl):
                try:
                    doc.Paint(fl.Id, f, mat.Id)
                    st['faces'] += 1
                except Exception as ex:
                    st['fail'] += 1
                    log('paint: ' + str(ex))
        st['vis'] = show_patterns_all(doc, uidoc.ActiveView if uidoc is not None else doc.ActiveView)
    in_tx(doc, 'B17 Floor tile pattern', work)
    out.append('{0} pattern, {1} material; painted {2} top face(s) on {3}'.format(
        'New' if st['new'][0] else 'Updated', 'new' if st['new'][1] else 'updated', st['faces'], how))
    if st['fail']:
        out.append('CHECK {0} face(s) could not be painted'.format(st['fail']))
    if st.get('vis'):
        out.append(st['vis'])
    out.append('Move / turn the tiles in Revit: select a pattern line on the floor (Tab) and Move / Rotate / Align it')
    log('\n'.join(out))
    return out
