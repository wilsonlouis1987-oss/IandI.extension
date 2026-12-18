# -*- coding: utf-8 -*-
# =====================================================================
#  A09  CLIENT BIM REQUIREMENTS  ->  REVIT PROJECT SETUP + BEP / ISO 19650 CHECKS
#  Svarda Design - SD Tools.   Part 1: read + analyse the client documents, report.
#  Reads PDF, XLSX/XLSM, DOCX, CSV, TXT/MD from one folder (sub-folders too):
#  BEP / EIR, BIM execution schedule (MIDP/TIDP), AIR, COBie template, FM asset
#  information package, ISO 19650 checklist, workflow packages, material register.
#  Runs in Dynamo CPython3 and in IronPython (no f-strings).
# =====================================================================
import os, re, io, json, zipfile, zlib, difflib, datetime, traceback, subprocess, sys
import xml.etree.ElementTree as ET

try:
    basestring
except NameError:
    basestring = str
try:
    unicode
except NameError:
    unicode = str

LOG = []


def log(msg):
    try:
        LOG.append(unicode(msg))
    except Exception:
        LOG.append(repr(msg))


def _s(v):
    if v is None:
        return ''
    if isinstance(v, float) and v == int(v):
        v = int(v)
    try:
        return unicode(v).strip()
    except Exception:
        return str(v).strip()


def norm(s):
    s = _s(s).lower()
    s = re.sub(r'[^a-z0-9]+', ' ', s)
    return ' '.join(s.split())


SPELL = [('centre', 'center'), ('metre', 'meter'), ('millimetre', 'millimeter'), ('colour', 'color'),
         ('organisation', 'organization'), ('programme', 'program'), ('authorised', 'authorized'),
         ('aluminium', 'aluminum')]


def norm_spell(s):
    s = ' ' + norm(s) + ' '
    for a, b in SPELL:
        s = s.replace(a, b)
    return s.strip()


def key(s):
    return re.sub(r'[^a-z0-9]', '', _s(s).lower())


# ===================================================================== readers
NS_X = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
NS_R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
NS_W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def _col_index(ref):
    m = re.match(r'([A-Z]+)', ref or '')
    if not m:
        return None
    n = 0
    for ch in m.group(1):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_xlsx(path):
    """-> list of (sheet name, rows as lists of strings)"""
    z = zipfile.ZipFile(path)
    names = z.namelist()
    shared = []
    if 'xl/sharedStrings.xml' in names:
        root = ET.fromstring(z.read('xl/sharedStrings.xml'))
        for si in root.findall(NS_X + 'si'):
            shared.append(''.join([t_.text or '' for t_ in si.iter(NS_X + 't')]))
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rels = {}
    try:
        rr = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        for r in rr:
            rels[r.get('Id')] = r.get('Target')
    except Exception:
        pass
    out = []
    sheets = wb.find(NS_X + 'sheets')
    for i, sh in enumerate(sheets if sheets is not None else []):
        title = sh.get('name')
        rid = sh.get(NS_R + 'id')
        target = rels.get(rid, 'worksheets/sheet%d.xml' % (i + 1))
        target = target.lstrip('/')
        if not target.startswith('xl/'):
            target = 'xl/' + target
        if target not in names:
            continue
        root = ET.fromstring(z.read(target))
        rows = []
        for row in root.iter(NS_X + 'row'):
            cells = {}
            for c in row.findall(NS_X + 'c'):
                idx = _col_index(c.get('r'))
                if idx is None:
                    idx = len(cells)
                t = c.get('t')
                val = ''
                if t == 'inlineStr':
                    val = ''.join([x_.text or '' for x_ in c.iter(NS_X + 't')])
                else:
                    v = c.find(NS_X + 'v')
                    if v is not None and v.text is not None:
                        val = v.text
                        if t == 's':
                            try:
                                val = shared[int(val)]
                            except Exception:
                                pass
                        elif t == 'b':
                            val = 'TRUE' if val == '1' else 'FALSE'
                        elif t is None or t == 'n':
                            try:
                                f = float(val)
                                val = _s(f) if f == int(f) else _s(round(f, 6))
                            except Exception:
                                pass
                cells[idx] = _s(val)
            if cells:
                n = max(cells.keys()) + 1
                rows.append([cells.get(k_, '') for k_ in range(n)])
            else:
                rows.append([])
        out.append((title, rows))
    z.close()
    return out


def read_docx(path):
    """-> blocks: ('h', text) headings, ('p', text) paragraphs, ('t', rows) tables - in document order"""
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read('word/document.xml'))
    z.close()
    body = root.find(NS_W + 'body')
    blocks = []

    def ptext(p):
        return ''.join([t_.text or '' for t_ in p.iter(NS_W + 't')]).strip()

    for el in list(body):
        if el.tag == NS_W + 'p':
            txt = ptext(el)
            if not txt:
                continue
            style = ''
            ppr = el.find(NS_W + 'pPr')
            if ppr is not None:
                ps = ppr.find(NS_W + 'pStyle')
                if ps is not None:
                    style = (ps.get(NS_W + 'val') or '').lower()
            blocks.append(('h' if ('heading' in style or style == 'title') else 'p', txt))
        elif el.tag == NS_W + 'tbl':
            rows = []
            for tr in el.iter(NS_W + 'tr'):
                rows.append([' '.join([ptext(p_) for p_ in tc_.iter(NS_W + 'p')]).strip() for tc_ in tr.findall(NS_W + 'tc')])
            blocks.append(('t', rows))
    return blocks


PDF_HELPER = r'''
import sys
from pypdf import PdfReader
r = PdfReader(sys.argv[1])
out = []
for p in r.pages:
    try:
        out.append(p.extract_text() or '')
    except Exception:
        out.append('')
sys.stdout.buffer.write('\n\f\n'.join(out).encode('utf-8'))
'''


def _find_python():
    cands = []
    try:
        import shutil
        for n in ('python', 'python3', 'py'):
            p = shutil.which(n)
            if p and 'WindowsApps' not in p:
                cands.append(p)
    except Exception:
        pass
    base = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Python')
    if os.path.isdir(base):
        for d in sorted(os.listdir(base), reverse=True):
            p = os.path.join(base, d, 'python.exe')
            if os.path.isfile(p):
                cands.append(p)
    for d in ('C:\\Python312', 'C:\\Python311', 'C:\\Python310', 'C:\\Program Files\\Python312'):
        p = os.path.join(d, 'python.exe')
        if os.path.isfile(p):
            cands.append(p)
    return cands


def read_pdf(path):
    """-> (text, method).  pypdf in this Python  ->  pypdf in the PC's normal Python  ->  built-in basic reader"""
    try:
        from pypdf import PdfReader
        r = PdfReader(path)
        return '\n\f\n'.join([(p_.extract_text() or '') for p_ in r.pages]), 'pypdf'
    except Exception:
        pass
    for py in _find_python():
        try:
            flags = 0x08000000 if os.name == 'nt' else 0
            p = subprocess.Popen([py, '-I', '-c', PDF_HELPER, path], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 creationflags=flags)
            o, e = p.communicate()
            if p.returncode == 0 and o:
                return o.decode('utf-8', 'replace'), 'pypdf (' + os.path.basename(os.path.dirname(py)) + ')'
        except Exception:
            continue
    try:
        return basic_pdf_text(path), 'basic reader - CHECK the result'
    except Exception as ex:
        return '', 'FAILED: ' + str(ex)


# ---- minimal PDF text reader (no libraries): Flate streams, ToUnicode cmaps, Tj/TJ text
def _pdf_objects(data):
    objs = {}
    for m in re.finditer(br'(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj', data, re.S):
        objs[int(m.group(1))] = m.group(3)
    return objs


def _pdf_stream(body):
    m = re.search(br'stream\r?\n(.*?)\r?\n?endstream', body, re.S)
    if not m:
        return b''
    raw = m.group(1)
    if b'FlateDecode' in body.split(b'stream')[0]:
        try:
            return zlib.decompress(raw)
        except Exception:
            try:
                return zlib.decompressobj().decompress(raw)
            except Exception:
                return b''
    return raw


def _hexbytes(h):
    h = re.sub(br'[^0-9A-Fa-f]', b'', h)
    if len(h) % 2:
        h += b'0'
    return bytearray([int(h[i_:i_ + 2], 16) for i_ in range(0, len(h), 2)])


def _parse_cmap(txt):
    cmap = {}
    width = 1
    for blk in re.findall(br'beginbfchar(.*?)endbfchar', txt, re.S):
        for a, b in re.findall(br'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>', blk):
            width = max(width, len(a) // 2)
            cmap[int(a, 16)] = _hexbytes(b)
    for blk in re.findall(br'beginbfrange(.*?)endbfrange', txt, re.S):
        for m in re.finditer(br'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<[0-9A-Fa-f]+>|\[[^\]]*\])', blk):
            lo, hi = int(m.group(1), 16), int(m.group(2), 16)
            width = max(width, len(m.group(1)) // 2)
            dst = m.group(3)
            if dst.startswith(b'['):
                items = re.findall(br'<([0-9A-Fa-f]+)>', dst)
                for i, it in enumerate(items):
                    cmap[lo + i] = _hexbytes(it)
            else:
                base = _hexbytes(dst[1:-1])
                bv = 0
                for x in base:
                    bv = bv * 256 + x
                for c in range(lo, min(hi, lo + 4000) + 1):
                    v = bv + (c - lo)
                    bb = bytearray()
                    n = max(2, len(base))
                    for k in range(n - 1, -1, -1):
                        bb.append((v >> (8 * k)) & 255)
                    cmap[c] = bb
    return cmap, width


def _u16(bb):
    try:
        return bytes(bb).decode('utf-16-be', 'ignore')
    except Exception:
        return ''


def basic_pdf_text(path):
    data = open(path, 'rb').read()
    objs = _pdf_objects(data)
    fonts = {}                                                  # resource name -> (cmap, width)
    tounicode = {}
    for n, body in objs.items():
        m = re.search(br'/ToUnicode\s+(\d+)\s+0\s+R', body)
        if m and int(m.group(1)) in objs:
            tounicode[n] = _parse_cmap(_pdf_stream(objs[int(m.group(1))]))
    for n, body in objs.items():                                # font dicts inline or as their own object
        for name, ref in re.findall(br'/([A-Za-z0-9_.+-]+)\s+(\d+)\s+0\s+R', body):
            if int(ref) in tounicode and name not in (b'ToUnicode', b'FontDescriptor', b'DescendantFonts'):
                fonts[name] = tounicode[int(ref)]
    # pages in order
    pages = []

    def walk(num, depth=0):
        body = objs.get(num, b'')
        if depth > 30:
            return
        if re.search(br'/Type\s*/Pages\b', body):
            km = re.search(br'/Kids\s*\[(.*?)\]', body, re.S)
            for k in re.findall(br'(\d+)\s+0\s+R', km.group(1) if km else b''):
                walk(int(k), depth + 1)
        elif re.search(br'/Type\s*/Page\b', body):
            pages.append(num)

    root = None
    for n, body in objs.items():
        if re.search(br'/Type\s*/Catalog', body):
            m = re.search(br'/Pages\s+(\d+)\s+0\s+R', body)
            if m:
                root = int(m.group(1))
    if root:
        walk(root)
    if not pages:
        pages = [n_ for n_, b_ in sorted(objs.items()) if re.search(br'/Type\s*/Page\b', b_)]
    out = []
    for pn in pages:
        body = objs[pn]
        cm = re.search(br'/Contents\s*(\[.*?\]|\d+\s+0\s+R)', body, re.S)
        refs = [int(x_) for x_ in re.findall(br'(\d+)\s+0\s+R', cm.group(1))] if cm else []
        content = b'\n'.join([_pdf_stream(objs.get(r_, b'')) for r_ in refs])
        out.append(_pdf_content_text(content, fonts))
    return '\n\f\n'.join(out)


def _pdf_content_text(c, fonts):
    """text runs placed by Td/TD/Tm/T* -> grouped into lines by height on the page, left to right"""
    segs = []                                                  # (y, x, text)
    state = {'x': 0.0, 'y': 0.0, 'lx': 0.0, 'ly': 0.0, 'lead': 12.0, 'font': (None, 1)}
    tok = re.compile(br'\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>|\[|\]|/[^\s/\[\]()<>]+|[-+]?\d*\.?\d+|[A-Za-z\'"*]+')
    numre = re.compile(br'[-+]?\d*\.?\d+$')
    stack = []

    def emit(txt):
        if txt:
            segs.append((round(state['y'], 0), state['x'], txt))
            state['x'] += len(txt) * 5.0

    def newline(dx, dy):
        state['lx'] += dx
        state['ly'] += dy
        state['x'], state['y'] = state['lx'], state['ly']

    for m in tok.finditer(c):
        t = m.group(0)
        if t[:1] in (b'(', b'<', b'[', b']', b'/') or numre.match(t):
            stack.append(t)
            continue
        nums = []
        for x in stack:
            if numre.match(x):
                try:
                    nums.append(float(x))
                except Exception:
                    pass
        if t == b'BT':
            state.update({'x': 0.0, 'y': 0.0, 'lx': 0.0, 'ly': 0.0})
        elif t == b'Tf':
            names = [x_ for x_ in stack if x_.startswith(b'/')]
            if names:
                state['font'] = fonts.get(names[-1][1:], (None, 1))
        elif t in (b'Td', b'TD') and len(nums) >= 2:
            if t == b'TD':
                state['lead'] = -nums[-1]
            newline(nums[-2], nums[-1])
        elif t == b'Tm' and len(nums) >= 6:
            state['lx'], state['ly'] = nums[-2], nums[-1]
            state['x'], state['y'] = nums[-2], nums[-1]
        elif t == b'TL' and nums:
            state['lead'] = nums[-1]
        elif t == b'T*':
            newline(0, -state['lead'])
        elif t in (b'Tj', b"'", b'"'):
            if t != b'Tj':
                newline(0, -state['lead'])
            strs = [x_ for x_ in stack if x_[:1] in (b'(', b'<')]
            if strs:
                emit(_pdf_decode(strs[-1], state['font']))
        elif t == b'TJ':
            parts = []
            for x in stack:
                if x[:1] in (b'(', b'<'):
                    parts.append(_pdf_decode(x, state['font']))
                elif numre.match(x):
                    try:
                        if float(x) < -200:
                            parts.append(' ')
                    except Exception:
                        pass
            emit(''.join(parts))
        stack = []
    rows = {}
    for y, x, txt in segs:
        k = None
        for yy in rows:
            if abs(yy - y) <= 2:
                k = yy
                break
        rows.setdefault(y if k is None else k, []).append((x, txt))
    out = []
    for y in sorted(rows.keys(), reverse=True):
        items = sorted(rows[y])
        line, last_end = '', None
        for x, txt in items:
            if last_end is not None and x - last_end > 15:
                line += '  '
            line += txt
            last_end = x + len(txt) * 5.0
        if line.strip():
            out.append(line.strip())
    return '\n'.join(out)


def _pdf_decode(s, font):
    if s.startswith(b'<'):
        bb = _hexbytes(s[1:-1])
    else:
        raw = s[1:-1]
        bb = bytearray()
        i = 0
        while i < len(raw):
            ch = raw[i:i + 1]
            if ch == b'\\' and i + 1 < len(raw):
                nx = raw[i + 1:i + 2]
                if nx in b'01234567':
                    m = re.match(br'[0-7]{1,3}', raw[i + 1:i + 4])
                    bb.append(int(m.group(0), 8) & 255)
                    i += 1 + len(m.group(0))
                    continue
                bb.extend({b'n': b'\n', b'r': b'\r', b't': b'\t', b'b': b'\b', b'f': b'\f'}.get(nx, nx))
                i += 2
                continue
            bb.extend(ch)
            i += 1
    cmap, w = font
    if cmap:
        txt = []
        for i in range(0, len(bb) - w + 1, w):
            code = 0
            for k in range(w):
                code = code * 256 + bb[i + k]
            txt.append(_u16(cmap[code]) if code in cmap else '')
        return ''.join(txt)
    return bytes(bb).decode('latin-1', 'ignore')


def load_document(path):
    ext = os.path.splitext(path)[1].lower()
    d = {'path': path, 'name': os.path.basename(path), 'ext': ext, 'lines': [], 'tables': [], 'blocks': [],
         'method': '', 'error': ''}
    try:
        if ext in ('.xlsx', '.xlsm'):
            for title, rows in read_xlsx(path):
                d['tables'].append({'title': title, 'heading': title, 'rows': rows})
                d['blocks'].append(('h', title))
                d['blocks'].append(('t', rows))
                for r in rows:
                    cells = [c_ for c_ in r if c_]
                    if cells:
                        d['lines'].append('  '.join(cells))
            d['method'] = 'xlsx'
        elif ext == '.docx':
            blocks = read_docx(path)
            d['blocks'] = blocks
            head = ''
            for b in blocks:
                if b[0] == 't':
                    d['tables'].append({'title': head, 'heading': head, 'rows': b[1]})
                    for r in b[1]:
                        cells = [c_ for c_ in r if c_]
                        if cells:
                            d['lines'].append('  '.join(cells))
                else:
                    if b[0] == 'h':
                        head = b[1]
                    d['lines'].append(b[1])
            d['method'] = 'docx'
        elif ext == '.pdf':
            txt, method = read_pdf(path)
            d['method'] = method
            txt = re.sub(r'(?<=[A-Za-z])-\s*\n\s*(?=[A-Za-z])', '-', txt)
            d['lines'] = [l_.strip() for l_ in txt.replace('\f', '\n').split('\n') if l_.strip()]
            d['blocks'] = [('p', l_) for l_ in d['lines']]
        elif ext in ('.csv', '.tsv'):
            import csv
            raw = io.open(path, 'r', encoding='utf-8-sig', errors='replace').read()
            delim = '\t' if ext == '.tsv' else (';' if raw.count(';') > raw.count(',') else ',')
            rows = [[_s(c_) for c_ in r_] for r_ in csv.reader(raw.splitlines(), delimiter=delim)]
            d['tables'].append({'title': d['name'], 'heading': d['name'], 'rows': rows})
            d['blocks'] = [('t', rows)]
            d['lines'] = ['  '.join([c_ for c_ in r_ if c_]) for r_ in rows if any(r_)]
            d['method'] = 'csv'
        elif ext in ('.txt', '.md'):
            txt = io.open(path, 'r', encoding='utf-8', errors='replace').read()
            d['lines'] = [l_.strip() for l_ in txt.splitlines() if l_.strip()]
            d['blocks'] = [('p', l_) for l_ in d['lines']]
            d['method'] = 'text'
        elif ext in ('.xls', '.doc'):
            d['error'] = 'old binary format - save it as ' + ('.xlsx' if ext == '.xls' else '.docx') + ' and run again'
        else:
            d['error'] = 'format not read'
    except Exception as ex:
        d['error'] = 'could not read: ' + str(ex)
    return d


# ===================================================================== classification
DOC_TYPES = [
    ('MATERIALS', ['material register', 'approved material', 'material code', 'materials register', 'material schedule'],
     ['material', 'materials']),
    ('COBIE', ['cobie'], ['cobie']),
    ('AIR', ['asset information requirement', 'asset information requirements'], ['air']),
    ('FM', ['asset information package', 'facility management', 'facilities management', 'fm handover',
            'asset information model'], ['fm', 'aim']),
    ('CHECKLIST', ['compliance checklist', 'checklist', 'compliance'], ['checklist', 'compliance']),
    ('MIDP', ['master information delivery plan', 'task information delivery plan', 'execution schedule',
              'information delivery plan', 'drawing register', 'deliverables schedule'], ['midp', 'tidp', 'schedule', 'register']),
    ('WORKFLOW', ['workflow', 'approval process', 'cde workflow'], ['workflow', 'workflows', 'process']),
    ('EIR', ['exchange information requirement', 'employer s information requirement', 'employers information requirement'],
     ['eir', 'oir', 'pir']),
    ('BEP', ['bim execution plan', 'execution plan', 'bim plan'], ['bep']),
]
# which document wins when two documents disagree (1 = strongest)
PRECEDENCE_FACTS = {'BEP': 1, 'EIR': 2, 'MIDP': 3, 'AIR': 4, 'FM': 5, 'COBIE': 6, 'WORKFLOW': 7, 'CHECKLIST': 8,
                    'MATERIALS': 9, 'OTHER': 10}
PRECEDENCE_PARAMS = {'AIR': 1, 'FM': 2, 'EIR': 3, 'BEP': 4, 'COBIE': 5, 'MIDP': 8, 'OTHER': 9}
TYPE_LABEL = {'BEP': 'BIM Execution Plan', 'EIR': 'Exchange Information Requirements', 'MIDP': 'BIM execution schedule / MIDP',
              'AIR': 'Asset Information Requirements', 'COBIE': 'COBie template', 'FM': 'FM asset information package',
              'CHECKLIST': 'ISO 19650 compliance checklist', 'WORKFLOW': 'BIM workflow package',
              'MATERIALS': 'Approved material register', 'OTHER': 'Other / not recognised'}


def classify(d):
    fname = norm(os.path.splitext(d['name'])[0])
    ftoks = set(fname.split())
    text = norm(' '.join(d['lines'][:400]))
    best, score = 'OTHER', 0
    for typ, phrases, toks in DOC_TYPES:
        s = 0
        for p in phrases:
            if p in fname:
                s += 12
            s += min(text.count(p), 5) * 2
        for t in toks:
            if t in ftoks:
                s += 8
        if typ == 'COBIE':
            titles = set([norm(t_['title']) for t_ in d['tables']])
            s += 6 * len(titles & set(['facility', 'floor', 'space', 'type', 'component', 'system']))
        if s > score:
            best, score = typ, s
    return best if score >= 6 else 'OTHER'


# ===================================================================== table schemas
SCHEMAS = {
    # field order matters (first field claims its column first) - lists, not dicts, so IronPython keeps the order
    'deliverables': {'req': ['number', 'title'], 'fields': [
        ('number', ['container id', 'container name', 'document number', 'information container', 'drawing number',
                    'sheet number', 'document no', 'drawing no', 'doc no', 'doc number', 'file name', 'document reference',
                    'deliverable reference', 'container']),
        ('title', ['title', 'document title', 'drawing title', 'sheet name', 'sheet title', 'deliverable', 'description',
                   'information container title']),
        ('originator', ['task team originator', 'originator', 'originator code', 'task team']),
        ('type', ['type', 'document type', 'information type', 'container type']),
        ('role', ['role', 'discipline']),
        ('scale', ['scale']),
        ('size', ['size', 'sheet size', 'paper size']),
        ('stage', ['stage', 'project stage']),
        ('milestone', ['milestone']),
        ('status', ['suitability at delivery', 'status', 'suitability', 'status code', 'suitability code']),
        ('revision', ['revision', 'rev']),
        ('due', ['due date', 'delivery date', 'planned date', 'date due', 'target date', 'deadline', 'due']),
        ('responsible', ['responsible', 'responsibility', 'author', 'responsible party', 'producer'])]},
    'params': {'req': ['attribute'], 'fields': [
        ('attribute', ['attribute', 'attribute name', 'parameter', 'parameter name', 'property', 'property name',
                       'field', 'data field', 'information requirement']),
        ('category', ['revit category', 'revit family category', 'category', 'element category', 'applies to',
                      'object type', 'asset category', 'asset class', 'element', 'class']),
        ('datatype', ['data type', 'datatype', 'type of data', 'format', 'value type', 'data format']),
        ('unit', ['unit', 'units', 'unit of measure']),
        ('stage', ['required at stage', 'required by stage', 'due at', 'stage', 'required by', 'milestone',
                   'delivery stage']),
        ('binding', ['instance or type', 'instance type', 'type or instance', 'binding', 'parameter type']),
        ('required', ['required', 'mandatory', 'compulsory']),
        ('cobie', ['cobie field', 'cobie mapping', 'cobie property', 'cobie']),
        ('description', ['description', 'definition', 'notes', 'comment'])]},
    'checklist': {'req': ['requirement'], 'fields': [
        ('ref', ['ref', 'reference', 'item', 'no', 'id', 'number']),
        ('requirement', ['requirement', 'title', 'check', 'item description', 'description', 'criteria', 'question']),
        ('clause', ['iso 19650 clauses', 'iso 19650 clause', 'clause', 'iso clause', 'standard reference']),
        ('applicability', ['applicability', 'applicable']),
        ('status', ['compliance status', 'status', 'compliant', 'complied', 'compliance', 'response', 'result']),
        ('action', ['action', 'missing inputs']),
        ('closed', ['closed', 'date closed']),
        ('comment', ['comment', 'comments', 'remarks', 'notes'])]},
    'materials': {'req': ['code', 'name'], 'fields': [
        ('code', ['material code', 'mat code', 'material ref', 'material reference', 'code', 'item code', 'ref',
                  'reference']),
        ('name', ['material name', 'material', 'name', 'material description']),
        ('category', ['category', 'material class', 'class', 'group', 'type']),
        ('description', ['description', 'specification', 'notes']),
        ('manufacturer', ['manufacturer', 'supplier', 'brand', 'make']),
        ('product', ['product reference', 'product', 'product code', 'model', 'product ref']),
        ('approved', ['approved', 'approval', 'status', 'approval status'])]},
}


def map_header(row, schema):
    cells = [norm(c_) for c_ in row]
    cols = {}
    used = set()
    for field, syns in schema['fields']:
        found = None
        for mode in ('exact', 'contains'):
            for syn in syns:
                for i, c in enumerate(cells):
                    if i in used or not c:
                        continue
                    if (mode == 'exact' and c == syn) or (mode == 'contains' and len(syn) > 4 and len(c.split()) <= 5 and
                                                          (c.startswith(syn + ' ') or (' ' in syn and syn in c))):
                        found = i
                        break
                if found is not None:
                    break
            if found is not None:
                break
        if found is not None:
            cols[field] = found
            used.add(found)
    return cols


def find_table(rows, schema_name):
    schema = SCHEMAS[schema_name]
    for hi, row in enumerate(rows[:25]):
        if len([c_ for c_ in row if c_]) < 2:
            continue
        cols = map_header(row, schema)
        if all([r_ in cols for r_ in schema['req']]) and len(cols) >= 2:
            recs = []
            for r in rows[hi + 1:]:
                if not any(r):
                    continue
                rec = {}
                for f, i in cols.items():
                    rec[f] = r[i] if i < len(r) else ''
                if not any(rec.values()):
                    continue
                recs.append(rec)
            return cols, recs, row
    return None, [], None


# ===================================================================== facts (key -> value)
FACT_LABELS = [
    ('project_name', ['project name', 'project title', 'name of project', 'projectname']),
    ('project_number', ['project number', 'project no', 'job number', 'job no', 'project ref', 'project reference']),
    ('project_code', ['project code', 'project identifier']),
    ('client', ['client name', 'client', 'employer', 'owner']),
    ('appointing_party', ['appointing party']),
    ('lead_appointed_party', ['lead appointed party']),
    ('address', ['site address', 'project address', 'address']),
    ('building_name', ['building name', 'facility name', 'building']),
    ('stage', ['project stage', 'current stage', 'riba stage', 'stage']),
    ('originator', ['originator code', 'originator', 'company code', 'organisation code', 'organization code']),
    ('units', ['units', 'unit of measurement', 'measurement units', 'linear units', 'linearunits']),
    ('software', ['authoring software', 'authoring tool', 'software']),
    ('ifc', ['exchange format', 'ifc version', 'ifc schema', 'schema model view', 'model exchange open', 'open format', 'ifc']),
    ('cde', ['cde platform', 'common data environment', 'cde', 'platform']),
    ('clash_tolerance', ['clash tolerance', 'tolerance']),
    ('coordinate_system', ['coordinate reference system', 'project crs', 'coordinate system', 'shared coordinates',
                           'coordinates', 'survey point']),
    ('sheet_size', ['sheet size', 'paper size', 'drawing size']),
    ('title_block', ['title block', 'titleblock']),
]
FACT_TITLE = {'project_name': 'Project name', 'project_number': 'Project number', 'project_code': 'Project code',
              'client': 'Client', 'appointing_party': 'Appointing party', 'lead_appointed_party': 'Lead appointed party',
              'address': 'Site address', 'building_name': 'Building name', 'stage': 'Project stage',
              'originator': 'Originator code', 'units': 'Units', 'software': 'Authoring software',
              'ifc': 'IFC / exchange format', 'cde': 'CDE platform', 'clash_tolerance': 'Clash tolerance',
              'coordinate_system': 'Coordinate system', 'sheet_size': 'Sheet size', 'title_block': 'Title block'}
NO_COLON_OK = set(['client', 'units'])
TABLE_ONLY = set(['platform', 'building', 'owner', 'tolerance', 'coordinates'])


def _label_match(label, text):
    """text starts with the label (as whole words) -> rest, else None"""
    t = text.strip()
    tl = t.lower()
    if not tl.startswith(label):
        return None
    rest = t[len(label):]
    if rest[:1].isalnum():
        return None
    rest = rest.lstrip(' .:-\t=')
    return rest.strip() or None


FACT_CHECK = {'originator': r'^[A-Z0-9]{2,6}$', 'project_code': r'^[A-Za-z0-9][A-Za-z0-9-]{1,14}$',
              'project_number': r'^[A-Za-z0-9][A-Za-z0-9 ./-]{1,24}$'}


def _clean_value(v, from_text, k=''):
    v = _s(v).strip(' .;:-')
    if from_text:
        v = re.split(r'\.\s+(?=[A-Z])', v)[0]                    # first sentence only
    if len(v.split()) > (14 if from_text else 25):
        return ''
    if re.match(r'^[A-L]\.\d+(\s*[-,/]\s*[A-L]?\.?\d+)*$', v):     # a BEP section reference, not a value
        return ''
    if re.match(r'^\d+\s*(-|to)\s*\d+$', v) and k not in ('clash_tolerance',):
        return ''
    if k in FACT_CHECK and not re.match(FACT_CHECK[k], v):
        return ''
    return v


def extract_orgs(d):
    """stakeholder table (Code | Organisation | ISO 19650 role) -> {code: (organisation, role)}"""
    orgs = {}
    for t in d['tables']:
        rows = [r_ for r_ in t['rows'] if any(r_)]
        if len(rows) < 2:
            continue
        hdr = [norm(c_) for c_ in rows[0]]
        ci = next((iter([i_ for i_, h_ in enumerate(hdr) if h_ in ('code', 'organisation code', 'organization code', 'originator')])), None)
        oi = next((iter([i_ for i_, h_ in enumerate(hdr) if h_.startswith('organi') or h_ == 'company' or h_ == 'party'])), None)
        ri = next((iter([i_ for i_, h_ in enumerate(hdr) if 'role' in h_])), None)
        if ci is None or oi is None:
            continue
        for r in rows[1:]:
            code = r[ci].strip() if ci < len(r) else ''
            if re.match(r'^[A-Z0-9]{2,6}$', code):
                role = r[ri] if ri is not None and ri < len(r) else ''
                if code not in orgs or (role and not orgs[code][1]):
                    orgs[code] = (r[oi] if oi < len(r) else '', role)
    return orgs


def extract_facts(d):
    found = {}

    def put(k, v, how):
        v = _clean_value(v, how != 'table', k)
        if not v or len(v) > 160 or k in found:
            return
        found[k] = (v, how)

    # 1  tables: stakeholders first, then label cell + value cell, header row + one data row (COBie Facility), software, units
    for code, (org, role) in extract_orgs(d).items():
        rl = role.lower()
        if 'lead appointed' in rl:
            put('originator', code, 'table')
            put('lead_appointed_party', org, 'table')
        elif 'appointing party' in rl:
            put('appointing_party', org, 'table')
            put('client', org, 'table')
    for t in d['tables']:
        rows = [r_ for r_ in t['rows'] if any(r_)]
        if not rows:
            continue
        hdr = [norm(c_) for c_ in rows[0]]
        if any(['software' in h_ for h_ in hdr]) and any(['version' in h_ for h_ in hdr]):
            si = next(iter([i_ for i_, h_ in enumerate(hdr) if 'software' in h_]))
            vi = next(iter([i_ for i_, h_ in enumerate(hdr) if 'version' in h_]))
            for r in rows[1:]:
                if si < len(r) and 'revit' in r[si].lower():
                    put('software', r[si] + ' ' + (r[vi] if vi < len(r) else ''), 'table')
                    break
        if any(['unit' in h_ for h_ in hdr]):
            for r in rows[1:]:
                if r and norm(r[0]) == 'length' and len(r) > 1:
                    put('units', r[1], 'table')
        valueish = len(hdr) > 1 and hdr[1] in ('value', 'values', 'detail', 'details', 'requirement', 'information',
                                               'description', 'entry', 'data', 'answer')
        for r in rows:
            cells = [c_ for c_ in r if c_]
            if len(cells) == 2 or (len(cells) > 2 and valueish):
                for k, labels in FACT_LABELS:
                    if norm(cells[0]) in labels:
                        put(k, cells[1], 'table')
        data = rows[1:]
        if len(data) == 1:
            for k, labels in FACT_LABELS:
                for i, h in enumerate(hdr):
                    if h in labels and i < len(data[0]) and data[0][i]:
                        put(k, data[0][i], 'table')
    # 2  "Label: value" anywhere in a line
    for line in d['lines']:
        for k, labels in FACT_LABELS:
            for lab in labels:
                if lab in TABLE_ONLY:
                    continue
                m = re.search(r'(?i)(?:^|[\s(])' + re.escape(lab) + r'\s*[:=]\s*(.+?)(?:\s{2,}|\s\|\s|$)', line)
                if m:
                    put(k, m.group(1), 'line')
                    break
    # 3  "Label value" at the start of a line (PDF tables)
    if d['ext'] in ('.pdf', '.txt', '.md'):
        for line in d['lines']:
            if len(line) > 120:
                continue
            for k, labels in FACT_LABELS:
                for lab in labels:
                    if (' ' not in lab and lab not in NO_COLON_OK) or lab in TABLE_ONLY:
                        continue
                    v = _label_match(lab, line)
                    if v:
                        put(k, v, 'pdf line')
                        break
    return found


# ===================================================================== naming convention + code lists
FIELD_WORDS = {
    'project': 'Project', 'project code': 'Project', 'originator': 'Originator', 'originator code': 'Originator',
    'company': 'Originator', 'volume': 'Volume', 'zone': 'Volume', 'system': 'Volume', 'volume system': 'Volume',
    'functional breakdown': 'Volume', 'level': 'Level', 'location': 'Level', 'levels': 'Level',
    'spatial breakdown': 'Level', 'level location': 'Level', 'type': 'Type', 'document type': 'Type',
    'information type': 'Type', 'form': 'Type', 'role': 'Role', 'discipline': 'Role', 'number': 'Number',
    'sequence': 'Number', 'sequential number': 'Number', 'sequence number': 'Number', 'level sequence': 'Number',
    'level and sequence': 'Number', 'levelseq': 'Number', 'level seq': 'Number', 'lvlseq': 'Number', 'stage': 'Stage', 'classification': 'Classification',
    'suitability': 'Suitability', 'status': 'Suitability', 'revision': 'Revision'}
HEAD_FIELD = [('volume', 'Volume'), ('zone', 'Volume'), ('functional breakdown', 'Volume'), ('level', 'Level'),
              ('location', 'Level'), ('spatial', 'Level'), ('document type', 'Type'), ('information type', 'Type'),
              ('type code', 'Type'), ('form', 'Type'), ('type', 'Type'), ('role', 'Role'), ('discipline', 'Role'),
              ('originator', 'Originator'), ('status', 'STATUS'), ('suitability', 'STATUS'), ('revision', 'REVISION'),
              ('workset', 'WORKSETS'), ('level of information', 'LOIN'), ('loin', 'LOIN'), ('lod', 'LOIN')]


def head_field(text):
    t = norm(text)
    t = re.sub(r'^([a-z] )?\d+( \d+)* ', '', t)
    if 'level of information' in t or t.startswith('loin') or 'level of development' in t or 'level of detail' in t             or re.match(r'^(lod|loi)', t):
        return 'LOIN'
    for w, f in HEAD_FIELD:
        if re.search(r'\b' + w + r's?\b', t):
            return f
    return None


CODE_RE = re.compile(r'^([A-Z0-9]{1,5})$')


def _field_name(cell):
    t = norm(cell)
    if t in FIELD_WORDS:
        return FIELD_WORDS[t]
    t2 = re.sub(r'\b(code|codes|field)\b', '', t).strip()
    return FIELD_WORDS.get(t2) or FIELD_WORDS.get(t2.replace(' + ', ' ').replace('  ', ' '))


def _inline_codes(cell):
    """'XX General / whole project; MP Site; PD Podium' -> {code: description}"""
    out = {}
    for part in re.split(r'[;\n]', cell or ''):
        m = re.match(r'^\s*([A-Z0-9]{1,5})\s*[-=:]?\s+(\S.*)$', part.strip())
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def _len_range(cell):
    m = re.match(r'^\s*(\d+)\s*(?:-|to)\s*(\d+)\s*$', _s(cell))
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.match(r'^\s*(\d+)\s*$', _s(cell))
    if m:
        return int(m.group(1)), int(m.group(1))
    return None


def extract_naming(d):
    res = {'fields': None, 'example': None, 'sep': '-', 'codes': {}, 'status': {}, 'status_names': [], 'worksets': [],
           'workset_patterns': [], 'loin': [], 'revision': [], 'digits': None, 'material_rule': None, 'code_param': None,
           'steps': [], 'lengths': {}, 'level_number': False, 'stages': []}
    text = '\n'.join(d['lines'])
    # field order written as text "Project-Originator-Volume-Level-Type-Role-Number"
    for m in re.finditer(r'([A-Za-z][A-Za-z /]{1,24}(?:\s*[-_–]\s*[A-Za-z][A-Za-z /]{1,24}){3,10})', text):
        parts = [norm(p_) for p_ in re.split(r'\s*[-_–]\s*', m.group(1))]
        mapped = [FIELD_WORDS.get(p_) or FIELD_WORDS.get(p_.split(' ')[-1] if p_ else '') for p_ in parts]
        if len(parts) >= 4 and sum([1 for x_ in mapped if x_]) >= len(parts) - 1 and ('Number' in mapped or 'Project' in mapped):
            res['fields'] = [x_ or parts[i_].title() for i_, x_ in enumerate(mapped)]
            res['fields_from_text'] = True
            break
    # example container name
    exs = []
    for line in d['lines']:
        for m in re.finditer(r'\b[A-Z0-9]{2,8}(?:[-_][A-Z0-9]{1,8}){3,9}\b', line):
            exs.append((('example' in line.lower() or 'e.g' in line.lower()), m.group(0)))
    exs.sort(key=lambda x: not x[0])
    for flag, ex in exs:
        n = len(re.split(r'[-_]', ex))
        if res['fields'] is None or n == len(res['fields']):
            if res['fields'] is not None or flag:
                res['example'] = ex
                res['sep'] = '_' if '_' in ex and '-' not in ex else '-'
                break
    m = re.search(r'(?i)number[^.\n]{0,40}?\b(two|three|four|five|six|\d)\s*(?:-\s*)?digits?', text)
    if m:
        w = m.group(1).lower()
        res['digits'] = {'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6}.get(w) or int(w)
    for line in d['lines']:
        if 'revision' in line.lower():
            for r in re.findall(r'\b([A-Z])(\d{2})(?:\.\d+)?\b', line):
                if r[0] not in res['revision']:
                    res['revision'].append(r[0])
    m = re.search(r'(?i)materials?[^.\n]{0,60}named\s*["“]?(<[^>]+>[^"”\n]*)["”]?', text)
    if m:
        res['material_rule'] = m.group(1).strip()
    m = re.search(r'(?i)material code[^.]{0,80}?\b(mark|keywords|description|comments)\b\s+parameter', text)
    if m:
        res['code_param'] = m.group(1).title()

    def add_status(code, desc, state=''):
        res['status'].setdefault(code, desc)
        for n in (desc, state):
            if n and norm(n) not in res['status_names']:
                res['status_names'].append(norm(n))

    head = ''
    for b in d['blocks']:
        if b[0] == 'h':
            head = b[1]
            continue
        if b[0] == 'p':
            line = b[1]
            if d['ext'] in ('.pdf', '.txt', '.md'):
                if d['type'] == 'WORKFLOW' and re.match(r'^\d+[.)]\s+\S', line):
                    res['steps'].append(line)
                    continue
                words = len(line.split())
                numbered = (re.match(r'^\d+(\.\d+)+\.?\s+[A-Za-z]', line) or re.match(r'^\d+\.\s+[A-Za-z]', line) or
                            re.match(r'^[A-L]\.\d+(\.\d+)*\s+[A-Z]', line)) and words <= 9
                keyed = words <= 8 and re.search(r'(?i)\b(codes|worksets|level of information need|loin)\b', line) and \
                    not re.match(r'^[A-Z0-9]{1,4}\s', line)
                if numbered or keyed:
                    head = line
                    continue
                f = head_field(head)
                if f in ('Volume', 'Level', 'Type', 'Role', 'Originator') or (f == 'STATUS' and re.search(r'(?i)status|suitab', head) and re.search(r'(?i)code', head)):
                    m = re.match(r'^([A-Z0-9]{1,4})\s+(\S.*)$', line)
                    if m and not line.lower().startswith(('code ', 'status ')):
                        if f == 'STATUS':
                            add_status(m.group(1), m.group(2).strip())
                        else:
                            res['codes'].setdefault(f, {}).setdefault(m.group(1), m.group(2).strip())
                elif f == 'WORKSETS':
                    m = re.match(r'^([A-Za-z0-9]+_[A-Za-z0-9_\-]+)', line)
                    if m:
                        res['worksets'].append(m.group(1))
                    elif line.lower().startswith('shared levels and grids'):
                        res['worksets'].append('Shared Levels and Grids')
                elif f == 'LOIN':
                    res['loin'].append(line)
            continue
        rows = [r_ for r_ in b[1] if any(r_)]
        if len(rows) < 2:
            continue
        hdr = [norm(c_) for c_ in rows[0]]
        hdr0 = hdr[0] if hdr else ''
        # naming table: Field | Characters | Codes
        if hdr0 in ('field', 'fields', 'naming field', 'element') and len(rows) >= 4 and \
                any([h_ in ('characters', 'length', 'codes', 'chars', 'format', 'no of characters') for h_ in hdr[1:]]):
            names = [_field_name(r_[0]) for r_ in rows[1:]]
            if sum([1 for n_ in names if n_]) >= len(names) - 1 and (res['fields'] is None or res.get('fields_from_text')):
                res['fields_from_text'] = False
                res['fields'] = [n_ or rows[i_ + 1][0].title() for i_, n_ in enumerate(names)]
                li = next((iter([i_ for i_, h_ in enumerate(hdr) if h_ in ('characters', 'length', 'chars', 'no of characters')])), None)
                ki = next((iter([i_ for i_, h_ in enumerate(hdr) if h_ in ('codes', 'code', 'allowed codes', 'values')])), None)
                for i, r in enumerate(rows[1:]):
                    f = res['fields'][i]
                    if 'level' in norm(r[0]) and f == 'Number':
                        res['level_number'] = True
                    if li is not None and li < len(r) and _len_range(r[li]):
                        res['lengths'][f] = _len_range(r[li])
                    if ki is not None and ki < len(r):
                        cs = _inline_codes(r[ki])
                        if cs:
                            res['codes'].setdefault(f, {}).update(cs)
                continue
        # Field | Code | Meaning (container breakdown)
        if hdr0 == 'field' and len(hdr) >= 2 and hdr[1] in ('code', 'codes'):
            for r in rows[1:]:
                f = _field_name(r[0])
                if f and len(r) > 1 and CODE_RE.match(r[1].strip()):
                    res['codes'].setdefault(f, {}).setdefault(r[1].strip(), r[2] if len(r) > 2 else '')
            continue
        # milestones / stages: Code | Stage | ... | Start | End
        if any([h_ in ('stage', 'stage name') for h_ in hdr]) and any([h_ in ('start', 'end', 'date', 'from', 'to') for h_ in hdr]):
            ci = 0 if hdr0 in ('code', 'stage code') else None
            si = next(iter([i_ for i_, h_ in enumerate(hdr) if h_ in ('stage', 'stage name')]))
            st = next((iter([i_ for i_, h_ in enumerate(hdr) if h_ in ('start', 'from')])), None)
            en = next((iter([i_ for i_, h_ in enumerate(hdr) if h_ in ('end', 'to', 'date')])), None)
            for r in rows[1:]:
                res['stages'].append({'code': r[ci].strip() if ci is not None else '', 'name': r[si] if si < len(r) else '',
                                      'start': _date(r[st]) if st is not None and st < len(r) else None,
                                      'end': _date(r[en]) if en is not None and en < len(r) else None})
            continue
        f = head_field(head)
        if hdr0.startswith('workset'):
            f = 'WORKSETS'
        elif hdr0 in ('status', 'status code', 'suitability', 'suitability code') or \
                ('code' in hdr and any([h_ in ('cde state', 'state') for h_ in hdr])):
            f = 'STATUS'
        if f == 'WORKSETS':
            for r in rows[1:]:
                if r and r[0]:
                    (res['workset_patterns'] if '<' in r[0] else res['worksets']).append(r[0].strip())
        elif f == 'LOIN':
            res['loin'].extend(['  '.join([c_ for c_ in r_ if c_]) for r_ in rows[1:]])
        elif f in ('Volume', 'Level', 'Type', 'Role', 'Originator', 'STATUS'):
            ci = next((iter([i_ for i_, h_ in enumerate(hdr) if h_ in ('code', 'status code', 'suitability code')])), None)
            if ci is None:
                ci = next((iter([i_ for i_, h_ in enumerate(hdr) if h_ in ('status', 'suitability')])), 0)
            di = next((iter([i_ for i_, h_ in enumerate(hdr) if h_ in ('meaning', 'description', 'definition', 'use')])), ci + 1)
            data = [r_ for r_ in rows[1:] if len(r_) > ci and r_[ci]]
            if data and sum([1 for r_ in data if CODE_RE.match(r_[ci].strip())]) >= max(1, len(data) * 0.6):
                for r in data:
                    code = r[ci].strip()
                    desc = r[di].strip() if di < len(r) else ''
                    if f == 'STATUS':
                        add_status(code, desc, r[0] if ci != 0 else '')
                    else:
                        res['codes'].setdefault(f, {}).setdefault(code, desc)
    if d['ext'] == '.docx':
        steps, inwf = [], False
        for b in d['blocks']:
            if b[0] == 'h':
                inwf = 'workflow' in b[1].lower() or 'process' in b[1].lower()
            elif b[0] == 'p' and inwf and len(b[1]) < 220:
                steps.append(b[1])
        res['steps'] = res['steps'] or steps[:15]
    return res


def _date(v):
    s = _s(v)
    if not s:
        return None
    if re.match(r'^\d{5}(\.0+)?$', s):
        try:
            return datetime.date(1899, 12, 30) + datetime.timedelta(days=int(float(s)))
        except Exception:
            return None
    for fmt in ('%d-%m-%Y', '%d/%m/%Y', '%Y-%m-%d', '%d.%m.%Y', '%d %b %Y', '%d %B %Y', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.datetime.strptime(s[:19], fmt).date()
        except Exception:
            pass
    return None


# ===================================================================== data types / stages / categories
def norm_dtype(s):
    t = norm(s)
    if not t:
        return None
    for keys, v in ((('yes no', 'yes/no', 'boolean', 'bool', 'y n', 'true false', 'yesno', 'checkbox'), 'YesNo'),
                    (('integer', 'int', 'whole number', 'count'), 'Integer'),
                    (('number', 'real', 'decimal', 'float', 'numeric', 'double'), 'Number'),
                    (('length', 'distance'), 'Length'), (('area',), 'Area'),
                    (('date', 'datetime', 'date time'), 'Date'), (('currency', 'cost', 'money'), 'Currency'),
                    (('url', 'link', 'hyperlink'), 'URL'),
                    (('text', 'string', 'alphanumeric', 'char', 'label', 'list', 'enumeration'), 'Text')):
        for k in keys:
            if t == k or t.startswith(k + ' ') or t.endswith(' ' + k):
                return v
    return 'Text'


STAGE_ORDER = []                                           # [(code, normalised name)] from the milestone table


def stage_num(s):
    t = norm(s)
    if not t:
        return None
    for i, (code, name) in enumerate(STAGE_ORDER):
        if (code and re.search(r'\b' + code.lower() + r'\b', t)) or (name and name in t):
            return i + 1
    m = re.search(r'(\d+)', t)
    if m:
        return int(m.group(1))
    for words, n in ((('handover', 'completion', 'as built', 'operation'), 7), (('construction',), 5), (('tender',), 4),
                     (('technical',), 4), (('developed', 'development'), 3), (('schematic',), 2), (('concept',), 1)):
        if any([w_ in t for w_ in words]):
            return n
    return None


CATEGORY_ALIASES = {
    'door': 'Doors', 'doors': 'Doors', 'doorset': 'Doors', 'doorsets': 'Doors', 'window': 'Windows', 'windows': 'Windows',
    'room': 'Rooms', 'rooms': 'Rooms', 'space': 'Rooms', 'spaces': 'Rooms', 'mep space': 'Spaces',
    'mechanical equipment': 'Mechanical Equipment', 'mechanical': 'Mechanical Equipment', 'hvac equipment': 'Mechanical Equipment',
    'electrical equipment': 'Electrical Equipment', 'electrical': 'Electrical Equipment', 'plumbing fixtures': 'Plumbing Fixtures',
    'plumbing fixture': 'Plumbing Fixtures', 'sanitary': 'Plumbing Fixtures', 'sanitary ware': 'Plumbing Fixtures',
    'sanitaryware': 'Plumbing Fixtures', 'lighting fixtures': 'Lighting Fixtures', 'lighting fixture': 'Lighting Fixtures',
    'luminaires': 'Lighting Fixtures', 'luminaire': 'Lighting Fixtures', 'lights': 'Lighting Fixtures',
    'furniture': 'Furniture', 'ffe': 'Furniture', 'ff e': 'Furniture', 'walls': 'Walls', 'wall': 'Walls',
    'floors': 'Floors', 'floor': 'Floors', 'ceilings': 'Ceilings', 'ceiling': 'Ceilings', 'roofs': 'Roofs', 'roof': 'Roofs',
    'stairs': 'Stairs', 'stair': 'Stairs', 'columns': 'Columns', 'structural columns': 'Structural Columns',
    'structural framing': 'Structural Framing', 'beams': 'Structural Framing', 'generic models': 'Generic Models',
    'casework': 'Casework', 'specialty equipment': 'Specialty Equipment', 'medical equipment': 'Medical Equipment',
    'lifts': 'Generic Models', 'elevators': 'Generic Models', 'sprinklers': 'Sprinklers', 'air terminals': 'Air Terminals',
    'ducts': 'Ducts', 'pipes': 'Pipes', 'cable trays': 'Cable Trays', 'electrical fixtures': 'Electrical Fixtures',
    'fire alarm devices': 'Fire Alarm Devices', 'communication devices': 'Communication Devices',
    'dampers': 'Duct Accessories', 'damper': 'Duct Accessories', 'fire dampers': 'Duct Accessories',
    'valves': 'Pipe Accessories', 'curtain panels': 'Curtain Panels', 'railings': 'Railings', 'parking': 'Parking', 'site': 'Site',
    'project information': 'Project Information', 'project': 'Project Information', 'sheets': 'Sheets', 'materials': 'Materials',
}
ASSET_CATS = ['Mechanical Equipment', 'Electrical Equipment', 'Plumbing Fixtures', 'Lighting Fixtures', 'Specialty Equipment',
              'Sprinklers', 'Fire Alarm Devices', 'Communication Devices', 'Electrical Fixtures', 'Air Terminals']
ELEMENT_CATS = ['Walls', 'Floors', 'Ceilings', 'Roofs', 'Doors', 'Windows', 'Stairs', 'Columns', 'Structural Columns',
                'Structural Framing', 'Furniture', 'Casework', 'Generic Models', 'Curtain Panels', 'Railings'] + ASSET_CATS


def norm_categories(s):
    """category cell -> list of Revit categories ('All maintainable assets', 'Spaces, elements', 'Doors' ...)"""
    t = norm(s)
    if not t:
        return []
    out = []
    if re.search(r'\b(maintainable|asset|assets|equipment|plant)\b', t) and not CATEGORY_ALIASES.get(t):
        out += ASSET_CATS
    if re.search(r'\b(all elements|all model elements|elements|all objects)\b', t):
        out += ELEMENT_CATS
    if re.search(r'\b(space|spaces|room|rooms)\b', t):
        out.append('Rooms')
    if out:
        seen = []
        for c in out:
            if c not in seen:
                seen.append(c)
        return seen
    parts = [p_ for p_ in re.split(r'\s*(?:,|/|;| and )\s*', _s(s)) if p_.strip()] or [_s(s)]
    return [c_ for c_ in ([norm_category(p_) for p_ in parts]) if c_]


def norm_category(s):
    t = norm(s)
    if not t:
        return None
    if t in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[t]
    if t.endswith('s') and t[:-1] in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[t[:-1]]
    w = t.split()
    for i in range(1, len(w)):                                  # 'fire rated walls' -> Walls
        tail = ' '.join(w[i:])
        if tail in CATEGORY_ALIASES:
            return CATEGORY_ALIASES[tail]
    return ' '.join([x_.capitalize() for x_ in w])


def norm_binding(s, category, cobie=''):
    if category in ('Rooms', 'Spaces', 'Areas', 'Sheets', 'Project Information', 'Materials'):
        return 'Instance'
    t = norm(s)
    if 'type' in t and 'instance' not in t:
        return 'Type'
    if 'instance' in t or 'occurrence' in t:
        return 'Instance'
    c = norm(cobie)
    if c.startswith('type '):
        return 'Type'
    if c.startswith('component ') or c.startswith('space '):
        return 'Instance'
    return None


def clean_param_name(s):
    s = _s(s).strip()
    s = re.sub(r'\s*/\s*', ' ', s)
    s = re.sub(r'[\[\]{}:;|<>?`~\\]', '', s)
    s = re.sub(r'\s+', ' ', s)
    return s.strip()


COBIE_SKIP = {
    'Type': ['name', 'createdby', 'createdon', 'category', 'description', 'externalsystem', 'externalobject',
             'externalidentifier', 'extsystem', 'extobject', 'extidentifier'],
    'Component': ['name', 'createdby', 'createdon', 'typename', 'space', 'description', 'externalsystem', 'externalobject',
                  'externalidentifier', 'extsystem', 'extobject', 'extidentifier'],
    'Space': ['name', 'createdby', 'createdon', 'category', 'floorname', 'description', 'grossarea', 'netarea',
              'externalsystem', 'externalobject', 'externalidentifier', 'extsystem', 'extobject', 'extidentifier']}
COBIE_DTYPE = {'warrantydurationparts': 'Number', 'warrantydurationlabor': 'Number', 'replacementcost': 'Number',
               'expectedlife': 'Number', 'nominallength': 'Number', 'nominalwidth': 'Number', 'nominalheight': 'Number',
               'usableheight': 'Number', 'installationdate': 'Date', 'warrantystartdate': 'Date'}
# attributes Revit already has (normalised name -> (Revit name, BuiltInParameter or '', categories or None))
BUILTIN_MAP = {
    'manufacturer': ('Manufacturer', 'ALL_MODEL_MANUFACTURER', None),
    'model': ('Model', 'ALL_MODEL_MODEL', None), 'modelnumber': ('Model', 'ALL_MODEL_MODEL', None),
    'description': ('Description', 'ALL_MODEL_DESCRIPTION', None),
    'mark': ('Mark', 'ALL_MODEL_MARK', None), 'typemark': ('Type Mark', 'ALL_MODEL_TYPE_MARK', None),
    'name': ('Mark', 'ALL_MODEL_MARK', None), 'assetname': ('Mark', 'ALL_MODEL_MARK', None),
    'cost': ('Cost', 'ALL_MODEL_COST', None), 'url': ('URL', 'ALL_MODEL_URL', None),
    'comments': ('Comments', 'ALL_MODEL_INSTANCE_COMMENTS', None), 'keynote': ('Keynote', 'KEYNOTE_PARAM', None),
    'level': ('Level', '', None), 'assettype': ('Type', '', None), 'type': ('Type', '', None),
    'modelelementguid': ('IfcGUID', '', None), 'guid': ('IfcGUID', '', None), 'ifcguid': ('IfcGUID', '', None),
    'classificationcode': ('Assembly Code', '', None), 'classification': ('Assembly Code', '', None),
    'site': ('Project Information', '', None), 'building': ('Project Information', '', None),
    'spaceroom': ('Room', '', None), 'space': ('Room', '', None), 'room': ('Room', '', None),
    'firerating': ('Fire Rating', 'DOOR_FIRE_RATING', ['Doors']),
    'floorfinish': ('Floor Finish', 'ROOM_FINISH_FLOOR', ['Rooms']),
    'ceilingfinish': ('Ceiling Finish', 'ROOM_FINISH_CEILING', ['Rooms']),
    'wallfinish': ('Wall Finish', 'ROOM_FINISH_WALL', ['Rooms']), 'basefinish': ('Base Finish', 'ROOM_FINISH_BASE', ['Rooms']),
}


def builtin_for(attr, category):
    b = BUILTIN_MAP.get(key(attr))
    if b and (b[2] is None or category in b[2]):
        return b
    return None


# ===================================================================== analysis
def _has_any(d, keys):
    """plain loop: IronPython (pyRevit tracing) cannot compile a generator over a tuple literal"""
    for k in keys:
        if k in d:
            return True
    return False


def _issue(issues, sev, area, detail, action='', source=''):
    issues.append({'severity': sev, 'area': area, 'detail': detail, 'action': action, 'source': source})


IMPORT_SLOTS = ['BEP', 'MIDP', 'AIR', 'COBIE', 'FM', 'CHECKLIST', 'WORKFLOW', 'MATERIALS']


def _manual(req_manual, item, why, how, source=''):
    for m in req_manual:
        if m['item'] == item:
            return
    req_manual.append({'item': item, 'why': why, 'how': how, 'source': source})


def merge_manual(a, b):
    out = list(a)
    have = [m_['item'] for m_ in a]
    for m in b:
        if m['item'] not in have:
            out.append(m)
            have.append(m['item'])
    return out


def _better_copy(p):
    """a PDF with a Word / Excel copy of the same name beside it -> read the copy (tables survive)"""
    if not p.lower().endswith('.pdf'):
        return p
    stem = os.path.splitext(p)[0]
    for ext in ('.docx', '.xlsx', '.xlsm'):
        if os.path.isfile(stem + ext):
            return stem + ext
    return p


def sheet_wanted(s, req, roles):
    """-> (create?, reason).  roles '' = our originator, 'AR,ST' = these disciplines, 'ALL' = every sheet"""
    if not s['is_sheet']:
        return False, 'not a sheet (' + (s['type'] or '?') + ')'
    rl = [r_.strip().upper() for r_ in (roles or '').split(',') if r_.strip()]
    if 'ALL' not in rl:
        if rl:
            if s['role'] and s['role'] not in rl:
                return False, 'other discipline ' + s['role']
        else:
            own = (req['project'].get('originator') or '').upper()
            if own and s.get('originator') and s['originator'].upper() != own:
                return False, 'other originator ' + s['originator']
    cur = req.get('current_stage_code')
    if cur and s.get('stage_code') and s['stage_code'] != cur:
        return False, 'later / other stage ' + s['stage_code']
    if not s['valid']:
        return False, 'SKIPPED - fix number'
    return True, ''


SHEET_WORDS = r'drawing|plan|section|elevation|detail|sheet|layout|schedule|diagram|sketch|presentation|general arrangement'
NOT_SHEET_WORDS = r'model|report|register|specification|calculation|schedule of|minutes|programme|data|cobie|ifc'


def analyse(inputs):
    """inputs = list of (document type, file path) - one import slot per client document.
    Reads each file, cross-checks them and builds one coordinated requirements set + issues + manual inputs."""
    issues = []
    manual = []
    docs = []
    for typ, p in inputs:
        if not os.path.isfile(p):
            _issue(issues, 'HIGH', 'Documents', '%s file not found: %s' % (TYPE_LABEL.get(typ, typ), p), 'Pick the file again', '')
            continue
        use = _better_copy(p)
        d = load_document(use)
        d['type'] = typ
        if use != p:
            d['method'] += ' (Word/Excel copy of the PDF)'
        guess = classify(d) if not d['error'] else 'OTHER'
        if guess not in ('OTHER', typ) and not (typ == 'BEP' and guess == 'EIR') and not (typ in ('AIR', 'FM') and guess in ('AIR', 'FM')):
            _issue(issues, 'LOW', 'Documents', '%s was imported as %s but looks like %s' % (
                d['name'], TYPE_LABEL[typ], TYPE_LABEL[guess]), 'Check the import slot', d['name'])
        docs.append(d)
        if d['error']:
            _issue(issues, 'HIGH', 'Documents', d['name'] + ': ' + d['error'], 'Fix the file and run again', d['name'])
        elif not d['lines'] and not d['tables']:
            _issue(issues, 'HIGH', 'Documents', d['name'] + ': no text found (scanned PDF?)',
                   'Ask the client for a text PDF / Excel version', d['name'])
        elif 'basic reader' in d['method']:
            _issue(issues, 'MEDIUM', 'Documents', d['name'] + ': PDF read with the basic reader',
                   'Check the extracted values in the report', d['name'])
    if not docs:
        raise Exception('No document imported - pick at least one file (BEP, schedule, AIR, COBie, FM, checklist, '
                        'workflow or material register).')
    present = set([d_['type'] for d_ in docs])
    folder = os.path.dirname(docs[0]['path'])
    bep_name = ', '.join([d_['name'] for d_ in docs if d_['type'] == 'BEP']) or 'no BEP imported'

    # ---------------- facts with precedence
    facts_all = {}
    orgs = {}
    for d in docs:
        for k, (v, how) in extract_facts(d).items():
            facts_all.setdefault(k, []).append({'value': v, 'doc': d['name'], 'type': d['type']})
        for c, o in extract_orgs(d).items():
            orgs.setdefault(c, o)
    project = {}
    for k, vals in facts_all.items():
        vals.sort(key=lambda x: PRECEDENCE_FACTS.get(x['type'], 10))
        project[k] = vals[0]['value']
        distinct = {}
        for v in vals:
            distinct.setdefault(norm_spell(v['value']) if k != 'units' else _unit_key(v['value']), []).append(v)
        if len(distinct) > 1:
            listing = '; '.join(['"%s" (%s)' % (v_['value'], v_['doc']) for v_ in vals])
            _issue(issues, 'HIGH' if k in ('project_number', 'project_code', 'originator', 'project_name') else 'MEDIUM',
                   'Consistency', FACT_TITLE.get(k, k) + ' differs between documents: ' + listing,
                   'Using "%s" from %s - confirm with the client' % (vals[0]['value'], vals[0]['doc']), vals[0]['doc'])
        elif len(set([norm(v_['value']) for v_ in vals])) > 1 and k != 'units':
            listing = '; '.join(['"%s" (%s)' % (v_['value'], v_['doc']) for v_ in vals])
            _issue(issues, 'LOW', 'Consistency', FACT_TITLE.get(k, k) + ' spelled differently: ' + listing,
                   'Using "%s" - ask the client for one spelling' % vals[0]['value'], vals[0]['doc'])
    if not project.get('project_number') and project.get('project_code'):
        project['project_number'] = project['project_code']
        _issue(issues, 'LOW', 'BEP content', 'No separate project number - project code %s used as Project Number'
               % project['project_code'], 'Confirm with the client', bep_name)

    # ---------------- naming + codes (BEP first)
    order = sorted(docs, key=lambda d: PRECEDENCE_FACTS.get(d['type'], 10))
    naming = {'fields': None, 'example': None, 'sep': '-', 'codes': {}, 'digits': None, 'source': '', 'lengths': {},
              'level_number': False}
    status_sets = []
    status_names = []
    worksets, ws_patterns, loin, revision, steps, stages = [], [], [], [], [], []
    material_rule, code_param = None, None
    for d in order:
        n = extract_naming(d)
        if n['fields'] and not naming['fields']:
            naming['fields'], naming['source'] = n['fields'], d['name']
            naming['lengths'], naming['level_number'] = n['lengths'], n['level_number']
        if n['example'] and not naming['example']:
            naming['example'], naming['sep'] = n['example'], n['sep']
        if n['digits'] and not naming['digits']:
            naming['digits'] = n['digits']
        for f, codes in n['codes'].items():
            if not codes:
                continue
            if f not in naming['codes']:
                naming['codes'][f] = {'codes': dict(codes), 'source': d['name']}
            elif naming['codes'][f]['source'] == d['name']:
                naming['codes'][f]['codes'].update(codes)
            else:
                extra = set(codes) - set(naming['codes'][f]['codes'])
                if extra:
                    _issue(issues, 'MEDIUM', 'Consistency', '%s codes %s in %s are not in %s' % (
                        f, ', '.join(sorted(extra)), d['name'], naming['codes'][f]['source']), 'Both accepted - confirm', d['name'])
                    naming['codes'][f]['codes'].update(codes)
        if n['status']:
            status_sets.append((d['name'], n['status']))
            status_names += [x_ for x_ in n['status_names'] if x_ not in status_names]
        if n['worksets'] and not worksets:
            worksets = [w_.strip() for w_ in n['worksets'] if w_.strip()]
        ws_patterns += [p_ for p_ in n['workset_patterns'] if p_ not in ws_patterns]
        if n['loin'] and not loin:
            loin = n['loin']
        for r in n['revision']:
            if r not in revision:
                revision.append(r)
        if n['steps'] and d['type'] == 'WORKFLOW':
            steps.extend(n['steps'])
        if n['stages'] and not stages:
            stages = n['stages']
        material_rule = material_rule or n['material_rule']
        code_param = code_param or n['code_param']
    if orgs:                                                    # every stakeholder code is a valid originator
        oc = naming['codes'].setdefault('Originator', {'codes': {}, 'source': 'stakeholder table'})
        for c, (org, role) in orgs.items():
            oc['codes'].setdefault(c, org)
    if not naming['fields'] and naming['example']:
        if len(re.split(r'[-_]', naming['example'])) == 7:
            naming['fields'] = ['Project', 'Originator', 'Volume', 'Level', 'Type', 'Role', 'Number']
            _issue(issues, 'MEDIUM', 'Naming', 'Naming field names not stated - assumed ISO 19650 order from the example '
                   + naming['example'], 'Confirm the field order', naming['source'])
    if naming['example'] and not naming['digits']:
        last = re.split(r'[-_]', naming['example'])[-1]
        if last.isdigit():
            naming['digits'] = len(last)
    status = {}
    if status_sets:
        base_name, base = status_sets[0]
        status = dict(base)
        for nm, st in status_sets[1:]:
            a, b = set(base), set(st)
            if a != b:
                msg = []
                if b - a:
                    msg.append('%s has %s not in %s' % (nm, ', '.join(sorted(b - a)), base_name))
                if a - b:
                    msg.append('%s has %s not in %s' % (base_name, ', '.join(sorted(a - b)), nm))
                _issue(issues, 'MEDIUM', 'Consistency', 'Status codes differ: ' + '; '.join(msg),
                       'Both lists accepted for checking - confirm with the client', nm)
            for c, v in st.items():
                status.setdefault(c, v)
    if not revision:
        revision = ['P', 'C']
    naming['regex'], naming['rules'] = build_naming_rules(naming, project)

    # ---------------- stages: order + current stage (from milestone dates)
    del STAGE_ORDER[:]
    for s in stages:
        STAGE_ORDER.append((s['code'], norm(s['name'])))
    current_code, current_note = None, ''
    today = datetime.date.today()
    if stages:
        cur = None
        for s in stages:
            if s['start'] and s['end'] and s['start'] <= today <= s['end']:
                cur = s
                break
        if cur is None:
            future = [s_ for s_ in stages if (s_['end'] or s_['start']) and (s_['end'] or s_['start']) >= today]
            cur = future[0] if future else stages[-1]
        current_code = cur['code'] or None
        current_note = '%s %s' % (cur['code'], cur['name'])
        if not project.get('stage'):
            project['stage'] = current_note.strip() + ' (from the milestone dates)'
    current_stage = stage_num(project.get('stage', ''))

    # ---------------- BEP mandatory content (ISO 19650-2 5.3.2 / 5.4.1 / 5.1.4)
    need = [('project_name', 'Project name'), ('project_number', 'Project number'), ('client', 'Client / appointing party'),
            ('originator', 'Originator code'), ('units', 'Units'), ('coordinate_system', 'Shared coordinate system (5.1.4)'),
            ('cde', 'CDE solution (5.1.7)'), ('software', 'Authoring software / version'), ('ifc', 'Open exchange format'),
            ('stage', 'Current project stage')]
    for k, title in need:
        if not project.get(k):
            _issue(issues, 'HIGH' if k in ('project_number', 'originator', 'coordinate_system') else 'MEDIUM', 'BEP content',
                   title + ' not found in the imported documents', 'Ask the client / add it to the BEP', bep_name)
            _manual(manual, title, 'Not stated in the imported documents (%s)' % bep_name,
                    'Get it from the client; enter it in Revit (Manage > Project Information)' if k in (
                        'project_name', 'project_number', 'client', 'stage') else 'Get it from the client', bep_name)
    if project.get('coordinate_system'):
        _manual(manual, 'Shared coordinates / survey point', 'Revit cannot set survey coordinates from a document: '
                + project['coordinate_system'], 'Acquire coordinates from the survey / site model (Manage > Coordinates)',
                bep_name)
    if not naming['fields']:
        _issue(issues, 'HIGH', 'BEP content', 'File / container naming convention not found',
               'Ask the client for the naming convention (ISO 19650-2 5.1.4)', bep_name)
        _manual(manual, 'Naming convention', 'Not found - sheet numbers and names cannot be checked', 'Ask the client', bep_name)
    for f in ('Volume', 'Level', 'Type', 'Role'):
        if naming['fields'] and f in naming['fields'] and f not in naming['codes']:
            _issue(issues, 'MEDIUM', 'BEP content', '%s code list not found - %s field only checked for length' % (f, f),
                   'Ask for the ' + f.lower() + ' code list', bep_name)
    if not status:
        _issue(issues, 'MEDIUM', 'BEP content', 'Status / suitability codes not found', 'Ask for the status code list', bep_name)
    if not worksets and 'BEP' in present:
        _issue(issues, 'LOW', 'BEP content', 'No workset list found', 'Office standard worksets can be used', bep_name)
    if ws_patterns:
        _manual(manual, 'Worksets by pattern ' + ', '.join(ws_patterns), 'The BEP gives a naming pattern, not names',
                'Create them per discipline / zone (Collaborate > Worksets)', bep_name)
    if not loin and 'BEP' in present:
        _issue(issues, 'MEDIUM', 'BEP content', 'Level of information need (LOIN) not found', 'Ask for the LOIN table', bep_name)
    if not material_rule and 'MATERIALS' in present:
        _issue(issues, 'LOW', 'BEP content', 'No material naming rule found - using "<Code> <Name>"', '', bep_name)
    if 'BEP' in present and not any(['responsib' in norm(' '.join(d_['lines'])) for d_ in docs if d_['type'] == 'BEP']):
        _issue(issues, 'MEDIUM', 'BEP content', 'No responsibility matrix found (ISO 19650-2 5.3.3)', 'Ask for it', bep_name)
        _manual(manual, 'Responsibility matrix', 'Not in the BEP (ISO 19650-2 5.3.3)', 'Ask the client', bep_name)

    # ---------------- deliverables (execution schedule only)
    type_desc = dict([(c_, norm(v_)) for c_, v_ in naming['codes'].get('Type', {}).get('codes', {}).items()])
    allowed_status = set(status) | set(status_names)
    sheets = []
    seen = {}
    for d in docs:
        if d['type'] != 'MIDP':
            continue
        tables = d['tables']
        master = [t_ for t_ in tables if re.search(r'\b(midp|master)\b', norm(t_['title']))]
        for t in (master or tables):
            cols, recs, hdr = find_table(t['rows'], 'deliverables')
            if not cols or not _has_any(cols, ['type', 'scale', 'due', 'status', 'stage']):
                continue
            for r in recs:
                num = _s(r.get('number')).replace(' ', '')
                if not num or not re.search(r'[-_]', num):
                    continue
                fields = split_name(num, naming) or {}
                s = {'number': num, 'name': _s(r.get('title')), 'type': (_s(r.get('type')) or fields.get('Type', '')).upper(),
                     'role': (fields.get('Role') or _s(r.get('role'))).upper(),
                     'originator': (_s(r.get('originator')) or fields.get('Originator', '')).upper(),
                     'scale': _s(r.get('scale')), 'size': _s(r.get('size')),
                     'stage': _s(r.get('stage')) or fields.get('Stage', ''), 'status': _s(r.get('status')).upper(),
                     'revision': _s(r.get('revision')).upper(), 'due': _xl_date(r.get('due')),
                     'responsible': _s(r.get('responsible')) or _s(r.get('originator')), 'source': d['name'], 'problems': []}
                s['stage_code'] = (fields.get('Stage') or s['stage']).upper() if (fields.get('Stage') or s['stage']) else ''
                if len(s['stage_code']) > 4:
                    s['stage_code'] = ''
                ok, probs = check_name(num, naming)
                s['problems'].extend(probs)
                if fields and r.get('type') and fields.get('Type') and fields.get('Type') != _s(r.get('type')).upper():
                    s['problems'].append('Type column %s but number says %s' % (_s(r.get('type')).upper(), fields.get('Type')))
                if s['status'] and allowed_status and s['status'] not in allowed_status and norm(s['status']) not in allowed_status:
                    s['problems'].append('status %s not in the status code list' % s['status'])
                if s['revision'] and not re.match(r'^(' + '|'.join(revision) + r')\d{2}(\.\d+)?$', s['revision']):
                    s['problems'].append('revision %s not in format %s' % (s['revision'], '/'.join([r_ + '01' for r_ in revision])))
                base = s['name'].rsplit(' - ', 1)[0].strip().lower() if ' - ' in s['name'] else s['name'].strip().lower()
                when = (_s(r.get('milestone')), s['due'])
                if num in seen:
                    first = seen[num]
                    if first[1] != base or first[2] == when:
                        s['problems'].append('duplicate number (also "%s")' % first[0])
                        s['duplicate'] = True
                    else:
                        s['repeat'] = True                      # same container at a later milestone (new revision)
                else:
                    seen[num] = (s['name'], base, when)
                if not s['name']:
                    s['problems'].append('no title')
                if 'due' in cols and not s['due']:
                    s['problems'].append('no due date')
                td = type_desc.get(s['type'], '')
                s['is_sheet'] = bool((td and re.search(SHEET_WORDS, td) and not re.search(NOT_SHEET_WORDS, td)) or
                                     (not td and s['type'] in ('DR', 'SH', 'DW', 'SK', 'GA', 'SE', 'EL', 'DT', 'PP')) or
                                     (not s['type'] and bool(s['scale'])))
                if s['is_sheet'] and 'scale' in cols and not s['scale']:
                    s['problems'].append('no scale')
                s['valid'] = ok and not s.get('duplicate')
                sheets.append(s)
                if s['problems']:
                    _issue(issues, 'HIGH' if not s['valid'] else 'LOW', 'Deliverables',
                           '%s "%s": %s' % (num, s['name'], '; '.join(s['problems'])),
                           'Correct the schedule' if not s['valid'] else 'Complete the schedule row', d['name'])
    if not sheets and 'MIDP' in present:
        _issue(issues, 'HIGH', 'Deliverables', 'Execution schedule found but no deliverable table recognised',
               'Columns needed: Document Number / Container ID + Title (+ Type / Due Date)', '')
    bad = [s_ for s_ in sheets if not s_['valid']]
    if bad:
        _manual(manual, 'Deliverable numbers to correct (%d)' % len(bad),
                'Not created as sheets - number breaks the naming convention or is a duplicate: ' +
                ', '.join([s_['number'] for s_ in bad[:8]]), 'Ask for a corrected schedule, then import it again',
                bad[0]['source'])
    nodue = [s_ for s_ in sheets if 'no due date' in s_['problems']]
    if nodue:
        _manual(manual, 'Deliverables without due date (%d)' % len(nodue),
                ', '.join([s_['number'] for s_ in nodue[:8]]), 'Complete the execution schedule', nodue[0]['source'])

    # ---------------- parameters: AIR, FM, BEP / EIR tables + COBie columns
    plist = {}                                        # (category, key(attr)) -> param record
    no_dtype, no_cat = {}, {}

    def add_param(attr, cat, dtype, unit, stage, binding, required, desc, src_doc, src_type, group, cobie):
        k = (cat or '', key(attr))
        rec = plist.get(k)
        entry = {'doc': src_doc, 'type': src_type, 'datatype': dtype, 'binding': binding, 'stage': stage}
        if rec is None:
            plist[k] = {'name': attr, 'category': cat, 'datatype': dtype, 'unit': unit, 'stage': stage,
                        'binding': binding, 'required': required, 'description': desc, 'group': group, 'sources': [entry],
                        'builtin': None, 'cobie': cobie}
            return
        rec['sources'].append(entry)
        pr_new = PRECEDENCE_PARAMS.get(src_type, 9)
        pr_old = min([PRECEDENCE_PARAMS.get(s_['type'], 9) for s_ in rec['sources'][:-1]])
        if dtype and rec['datatype'] and dtype != rec['datatype']:
            win = rec['datatype'] if pr_old <= pr_new else dtype
            _issue(issues, 'MEDIUM', 'Parameters', '%s (%s): data type %s in %s, but %s in %s' % (
                rec['name'], cat or 'all', dtype, src_doc, rec['datatype'],
                ', '.join(sorted(set([s_['doc'] for s_ in rec['sources'][:-1]])))),
                'Using %s (precedence AIR > FM > BEP > COBie) - confirm with the client' % win, src_doc)
            rec['datatype'] = win
        elif dtype and not rec['datatype']:
            rec['datatype'] = dtype
        if binding and rec['binding'] and binding != rec['binding']:
            _issue(issues, 'LOW', 'Parameters', '%s (%s): %s in one document, %s in another' % (
                rec['name'], cat, rec['binding'], binding), 'Using ' + rec['binding'], src_doc)
        rec['binding'] = rec['binding'] or binding
        if stage is not None and (rec['stage'] is None or stage < rec['stage']):
            rec['stage'] = stage
        rec['unit'] = rec['unit'] or unit
        rec['description'] = rec['description'] or desc
        rec['cobie'] = rec['cobie'] or cobie

    for d in sorted(docs, key=lambda d: PRECEDENCE_PARAMS.get(d['type'], 9)):
        if d['type'] not in ('AIR', 'FM', 'BEP', 'EIR'):
            continue
        for t in d['tables']:
            cols, recs, hdr = find_table(t['rows'], 'params')
            if not cols or not _has_any(cols, ['datatype', 'category', 'cobie']):
                continue
            if d['type'] == 'BEP' and 'datatype' not in cols:
                continue
            for r in recs:
                attr = clean_param_name(r.get('attribute'))
                if not attr or len(attr) > 60 or '*' in attr or attr.lower().startswith(('pset_', 'qto_')):
                    continue
                req_flag = norm(r.get('required', ''))
                if req_flag in ('no', 'n', 'optional', 'false'):
                    continue
                dt = norm_dtype(r.get('datatype', ''))
                cobie = _s(r.get('cobie'))
                cats = norm_categories(r.get('category', '')) if r.get('category') else []
                if not cats:
                    # a COBie Space.* field belongs to rooms; otherwise wait for another document to give the category
                    cats = ['Rooms'] if norm(cobie).startswith('space ') else [None]
                for cat in cats:
                    add_param(attr, cat, dt, _s(r.get('unit')), stage_num(r.get('stage', '')),
                              norm_binding(r.get('binding', ''), cat, cobie), req_flag or 'yes', _s(r.get('description')),
                              d['name'], d['type'], {'AIR': 'AIR', 'FM': 'FM'}.get(d['type'], 'BEP'), cobie)
    # attributes listed without category in one document but with categories in another -> drop the empty one
    for k in list(plist.keys()):
        if k[0] == '' and any([kk_[1] == k[1] and kk_[0] for kk_ in plist]):
            rec = plist.pop(k)
            for kk, other in plist.items():
                if kk[1] == k[1]:
                    other['sources'] += [s_ for s_ in rec['sources'] if s_ not in other['sources']]
                    other['datatype'] = other['datatype'] or rec['datatype']
                    other['cobie'] = other['cobie'] or rec['cobie']
                    if rec['stage'] is not None and (other['stage'] is None or rec['stage'] < other['stage']):
                        other['stage'] = rec['stage']
    air_cats = sorted(set([p_['category'] for p_ in plist.values() if p_['category'] and p_['category'] not in
                          ('Rooms', 'Spaces', 'Project Information', 'Sheets', 'Materials')]))
    if 'AIR' in present:
        seen_fm = set()
        for p in plist.values():
            types = set([s_['type'] for s_ in p['sources']])
            if 'AIR' not in types and types & set(['FM', 'EIR', 'BEP']) and key(p['name']) not in seen_fm:
                seen_fm.add(key(p['name']))
                _issue(issues, 'LOW', 'Parameters', '%s is required by %s but not in the AIR' % (
                    p['name'], p['sources'][0]['doc']), 'Added to the setup - ask the client to add it to the AIR',
                    p['sources'][0]['doc'])
    # COBie
    cobie = {'sheets': [], 'params': [], 'source': ''}
    for d in docs:
        if d['type'] != 'COBIE':
            continue
        cobie['source'] = d['name']
        for t in d['tables']:
            title = t['title'].strip()
            cobie['sheets'].append(title)
            if title not in COBIE_SKIP or not t['rows']:
                continue
            hdr = [c_ for c_ in t['rows'][0] if c_]
            for col in hdr:
                kc = key(col)
                if kc in COBIE_SKIP[title]:
                    continue
                if title == 'Space':
                    cats, binding = ['Rooms'], 'Instance'
                else:
                    cats, binding = air_cats or ASSET_CATS, ('Type' if title == 'Type' else 'Instance')
                dtype = COBIE_DTYPE.get(kc, 'Text')
                ref = key(title + '.' + col)
                same = [p_ for p_ in plist.values() if key(p_['name']) == kc or key(p_.get('cobie')) == ref]
                for p in same:
                    if p['datatype'] and p['datatype'] != dtype and not (p['datatype'] == 'Integer' and dtype == 'Number'):
                        _issue(issues, 'MEDIUM', 'Parameters', 'COBie %s.%s is %s, but %s (%s) is %s in %s' % (
                            title, col, dtype, p['name'], p['category'], p['datatype'], p['sources'][0]['doc']),
                            'AIR/FM value kept - COBie export must convert', d['name'])
                covered = set([p_['category'] for p_ in same])
                rest = [c_ for c_ in cats if c_ not in covered]
                names = []
                for p in same:
                    if p['name'] not in names:
                        names.append(p['name'])
                cobie['params'].append({'sheet': title, 'column': col, 'name': 'COBie.%s.%s' % (title, col),
                                        'datatype': dtype, 'binding': binding, 'categories': rest,
                                        'mapped_to': names, 'builtin': (BUILTIN_MAP.get(kc) or [None])[0]})
        fac = [t_ for t_ in d['tables'] if t_['title'].strip().lower() == 'facility']
        if fac and len([r_ for r_ in fac[0]['rows'] if any(r_)]) < 2:
            _issue(issues, 'LOW', 'COBie', 'COBie Facility sheet is empty', 'Filled from the model at handover', d['name'])
    params = []
    for p in plist.values():
        if not p['category']:
            no_cat.setdefault(p['name'], p['sources'][0]['doc'])
            continue
        if not p['datatype']:
            no_dtype.setdefault(p['name'], p['sources'][0]['doc'])
            p['datatype'] = 'Text'
        if not p['binding']:
            p['binding'] = 'Instance' if p['category'] in ('Rooms', 'Spaces') else 'Type'
        b = builtin_for(p['name'], p['category'])
        if b:
            p['builtin'] = b[0]
            p['builtin_id'] = b[1]
        p['required_now'] = bool(current_stage and p['stage'] and p['stage'] <= current_stage)
        params.append(p)
    params.sort(key=lambda p: (p['category'] or '', p['name']))
    if no_dtype:
        _issue(issues, 'MEDIUM', 'Parameters', 'No data type for %d attribute(s): %s' % (len(no_dtype), ', '.join(sorted(no_dtype))),
               'Created as Text - ask the client', list(no_dtype.values())[0])
        _manual(manual, 'Data type of %d attribute(s)' % len(no_dtype), ', '.join(sorted(no_dtype)) + ' - created as Text',
                'Ask the client; change the parameter type if needed', list(no_dtype.values())[0])
    if no_cat:
        _issue(issues, 'MEDIUM', 'Parameters', 'No category for %d attribute(s): %s' % (len(no_cat), ', '.join(sorted(no_cat))),
               'Not created - add the category / "applies to"', list(no_cat.values())[0])
        _manual(manual, 'Category of %d attribute(s)' % len(no_cat), ', '.join(sorted(no_cat)) + ' - not created',
                'Ask the client which Revit categories they apply to', list(no_cat.values())[0])

    # ---------------- ISO 19650 checklist (checklist document only)
    checklist = []
    counts = {}
    for d in docs:
        if d['type'] != 'CHECKLIST':
            continue
        for t in d['tables']:
            cols, recs, hdr = find_table(t['rows'], 'checklist')
            if not cols or not _has_any(cols, ['status', 'closed', 'action']):
                continue
            open_list = bool(re.search(r'\bopen\b', norm(t['title'])))
            for r in recs:
                if not r.get('requirement'):
                    continue
                if norm(r.get('applicability', '')) in ('not applicable', 'n a', 'na'):
                    continue
                st = norm(r.get('status', ''))
                if open_list:
                    cls = 'closed' if _s(r.get('closed')) else 'open'
                elif st in ('yes', 'y', 'complete', 'completed', 'compliant', 'done', 'closed', 'pass', 'met'):
                    cls = 'compliant'
                elif st in ('no', 'n', 'open', 'not started', 'pending', 'non compliant', 'not compliant', 'fail', 'false', 'x'):
                    cls = 'open'
                elif st in ('partial', 'partially', 'in progress', 'ongoing', 'partly compliant'):
                    cls = 'partial'
                elif st in ('n a', 'na', 'not applicable'):
                    continue
                else:
                    cls = 'not assessed'
                item = {'ref': _s(r.get('ref')), 'requirement': _s(r.get('requirement')), 'clause': _s(r.get('clause')),
                        'status': _s(r.get('status')) or ('open item' if open_list else ''), 'comment': _s(r.get('comment') or r.get('action')),
                        'class': cls, 'source': d['name'] + ' / ' + t['title']}
                checklist.append(item)
                counts[cls] = counts.get(cls, 0) + 1
                if cls in ('open', 'partial'):
                    _issue(issues, 'HIGH' if cls == 'open' else 'MEDIUM', 'ISO 19650 checklist', '%s %s - %s%s' % (
                        item['ref'], item['requirement'], cls, (' (' + item['comment'][:120] + ')') if item['comment'] else ''),
                        'Close before the next information exchange', d['name'])
    if counts.get('not assessed'):
        _issue(issues, 'MEDIUM', 'ISO 19650 checklist', '%d checklist items not assessed yet (%d compliant)' % (
            counts['not assessed'], counts.get('compliant', 0)), 'Assess them with the BIM manager', '')
    open_items = [c_ for c_ in checklist if c_['class'] in ('open', 'partial')]
    if open_items:
        _manual(manual, 'ISO 19650 checklist items open (%d)' % len(open_items),
                '; '.join(['%s %s' % (c_['ref'], c_['requirement'][:60]) for c_ in open_items[:6]]),
                'Close with the client / delivery team - cannot be done in Revit', open_items[0]['source'])

    # ---------------- material register (material register document only)
    register = []
    for d in docs:
        if d['type'] != 'MATERIALS':
            continue
        for t in d['tables']:
            cols, recs, hdr = find_table(t['rows'], 'materials')
            if not cols:
                continue
            for r in recs:
                code, name = _s(r.get('code')), _s(r.get('name'))
                if not code and not name:
                    continue
                appr = norm(r.get('approved', ''))
                register.append({'code': code, 'name': name, 'category': _s(r.get('category')),
                                 'description': _s(r.get('description')), 'manufacturer': _s(r.get('manufacturer')),
                                 'product': _s(r.get('product')),
                                 'approved': not (appr in ('n', 'no', 'rejected', 'not approved', 'false', 'pending', 'withdrawn')),
                                 'source': d['name']})
            if register:
                break
    codes = {}
    names = {}
    for m in register:
        if not m['code']:
            _issue(issues, 'HIGH', 'Material register', 'Material "%s" has no code' % m['name'], 'Ask the client', m['source'])
        if not m['name']:
            _issue(issues, 'HIGH', 'Material register', 'Code %s has no name' % m['code'], 'Ask the client', m['source'])
        if m['code']:
            codes.setdefault(m['code'].upper(), []).append(m)
        if m['name']:
            names.setdefault(norm(m['name']), []).append(m)
        if not m['approved']:
            _issue(issues, 'MEDIUM', 'Material register', '%s %s is NOT approved' % (m['code'], m['name']),
                   'Must not be used in the model', m['source'])
        miss = [f_ for f_ in ('description', 'manufacturer') if not m[f_]]
        if miss and m['code']:
            _issue(issues, 'LOW', 'Material register', '%s %s: no %s' % (m['code'], m['name'], ' / '.join(miss)),
                   'Ask the client to complete the register', m['source'])
    for c, ms in codes.items():
        if len(ms) > 1:
            _issue(issues, 'HIGH', 'Material register', 'Code %s used for %d materials: %s' % (
                c, len(ms), '; '.join([m_['name'] for m_ in ms])), 'Ask the client for unique codes - only the first is used',
                ms[0]['source'])
            for m in ms[1:]:
                m['duplicate'] = True
    for n, ms in names.items():
        if len(ms) > 1 and len(set([m_['code'] for m_ in ms])) > 1:
            _issue(issues, 'MEDIUM', 'Material register', 'Material name "%s" has codes %s' % (
                ms[0]['name'], ', '.join([m_['code'] for m_ in ms])), 'Ask the client', ms[0]['source'])
    pats = {}
    for m in register:
        if m['code']:
            pats.setdefault(_shape(m['code']), []).append(m['code'])
    code_regex = None
    if pats:
        main = max(pats.items(), key=lambda kv: len(kv[1]))
        code_regex = _shape_regex(main[1][0])
        for sh, cs in pats.items():
            if sh != main[0] and len(cs) < len(main[1]):
                _issue(issues, 'LOW', 'Material register', 'Code format differs: %s (most codes look like %s)' % (
                    ', '.join(cs), main[1][0]), 'Check with the client', '')
    dup = [m_ for m_ in register if m_.get('duplicate')]
    if dup:
        _manual(manual, 'Duplicate material codes (%d)' % len(dup), ', '.join(['%s %s' % (m_['code'], m_['name']) for m_ in dup]),
                'Ask the client for unique codes - these materials were not created', dup[0]['source'])

    req = {
        'tool': 'SD Tools A09', 'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'folder': folder,
        'imported': sorted(present, key=lambda t: IMPORT_SLOTS.index(t) if t in IMPORT_SLOTS else 99),
        'manual': manual,
        'documents': [{'name': d_['name'], 'type': d_['type'], 'type_label': TYPE_LABEL[d_['type']], 'read_by': d_['method'],
                       'error': d_['error'], 'lines': len(d_['lines']), 'tables': len(d_['tables'])} for d_ in docs],
        'project': project, 'facts_all': facts_all, 'current_stage': current_stage, 'current_stage_code': current_code,
        'stages': [{'code': s_['code'], 'name': s_['name'], 'start': _s(s_['start']), 'end': _s(s_['end'])} for s_ in stages],
        'naming': naming, 'status_codes': status, 'status_names': status_names, 'revision_prefixes': revision,
        'worksets': worksets, 'loin': loin, 'workflow_steps': steps[:20], 'sheets': sheets, 'parameters': params,
        'cobie': cobie, 'checklist': checklist, 'checklist_counts': counts,
        'materials': {'register': register, 'rule': material_rule or '<Code> <Name>', 'code_param': code_param or 'Mark',
                      'code_regex': code_regex},
        'issues': issues,
    }
    req['project_parameters'] = project_parameter_list(req)
    req['sheet_parameters'] = [{'name': n_, 'datatype': 'Text'} for n_ in
                               ('BEP_StatusCode', 'BEP_RevisionCode', 'BEP_DueDate', 'BEP_Responsible', 'BEP_Stage')]
    return req, docs


def _unit_key(v):
    t = norm_spell(v)
    for u, k in (('millimeter', 'mm'), (' mm', 'mm'), ('mm', 'mm'), ('centimeter', 'cm'), ('meter', 'm'),
                 ('feet', 'ft'), ('foot', 'ft'), ('inch', 'ft')):
        if u in ' ' + t:
            return k
    return t


def _xl_date(v):
    s = _s(v)
    if re.match(r'^\d{5}(\.0+)?$', s):
        try:
            return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(float(s)))).isoformat()
        except Exception:
            return s
    return s


def _shape(code):
    return re.sub(r'[0-9]', '9', re.sub(r'[A-Za-z]', 'A', code))


def _shape_regex(code):
    out = ''
    for part in re.findall(r'[A-Za-z]+|[0-9]+|[^A-Za-z0-9]+', code):
        if part[0].isalpha():
            out += '[A-Z]{%d}' % len(part)
        elif part[0].isdigit():
            out += '[0-9]{%d}' % len(part)
        else:
            out += re.escape(part)
    return out


def build_naming_rules(naming, project):
    """-> (regex string, per-field rules)"""
    fields = naming.get('fields')
    if not fields:
        return None, []
    ex = re.split(r'[-_]', naming['example']) if naming.get('example') else []
    lengths = naming.get('lengths') or {}
    rules = []
    for i, f in enumerate(fields):
        r = {'field': f, 'codes': None, 'fixed': None, 'length': None, 'minlen': None, 'maxlen': None, 'level_codes': None}
        if f in naming['codes'] and f != 'Number':
            r['codes'] = sorted(naming['codes'][f]['codes'].keys())
        if f == 'Project' and project.get('project_code'):
            r['fixed'] = project['project_code']
        if f in lengths:
            r['minlen'], r['maxlen'] = lengths[f]
        if f == 'Number':
            if naming.get('level_number') and 'Level' in naming['codes']:
                r['level_codes'] = sorted(naming['codes']['Level']['codes'].keys())
                r['digits'] = (lengths.get('Number', (4, 4))[1] - 2) if lengths.get('Number') else 2
            else:
                r['digits'] = naming.get('digits') or (len(ex[i]) if i < len(ex) and ex[i].isdigit() else None) or \
                    (lengths['Number'][1] if 'Number' in lengths and lengths['Number'][0] == lengths['Number'][1] else None)
        if i < len(ex):
            r['length'] = len(ex[i])
        rules.append(r)
    parts = []
    for r in rules:
        if r['field'] == 'Number' and r.get('level_codes'):
            parts.append('(?:' + '|'.join([re.escape(c_) for c_ in r['level_codes']]) + ')[0-9]{%d}' % r['digits'])
        elif r['field'] == 'Number' and r.get('digits'):
            parts.append('[0-9]{%d}' % r['digits'])
        elif r['codes']:
            parts.append('(?:' + '|'.join([re.escape(c_) for c_ in r['codes']]) + ')')
        elif r['fixed']:
            parts.append(re.escape(r['fixed']))
        elif r['minlen']:
            parts.append('[A-Z0-9]{%d,%d}' % (r['minlen'], r['maxlen']))
        else:
            parts.append('[A-Z0-9]{1,8}')
    return '^' + re.escape(naming.get('sep') or '-').join(parts) + '$', rules


def split_name(num, naming):
    fields = naming.get('fields')
    if not fields:
        return None
    parts = re.split(r'[-_]', num)
    if len(parts) != len(fields):
        return None
    return dict(zip(fields, parts))


def check_name(num, naming):
    """-> (ok, [problems]) for a container name / sheet number"""
    fields = naming.get('fields')
    if not fields:
        return True, []
    sep = naming.get('sep') or '-'
    parts = num.split(sep)
    probs = []
    if len(parts) != len(fields):
        return False, ['%d fields, the BEP needs %d (%s)' % (len(parts), len(fields), sep.join(fields))]
    for p, r in zip(parts, naming.get('rules') or []):
        f = r['field']
        if r.get('fixed') and p != r['fixed']:
            probs.append('%s "%s" should be %s' % (f, p, r['fixed']))
        elif r.get('codes') and p not in r['codes']:
            probs.append('%s code "%s" not in the BEP list (%s)' % (f, p, ', '.join(r['codes'][:12])))
        elif f == 'Number' and r.get('level_codes'):
            dg = r['digits']
            if not (p[-dg:].isdigit() and p[:-dg] in r['level_codes']):
                probs.append('Number "%s" should be a level code + %d digits (e.g. %s01)' % (p, dg, r['level_codes'][0]))
        elif f == 'Number' and r.get('digits') and not (p.isdigit() and len(p) == r['digits']):
            probs.append('Number "%s" should be %d digits' % (p, r['digits']))
        elif r.get('minlen') and not (r['minlen'] <= len(p) <= r['maxlen']):
            probs.append('%s "%s" should be %d-%d characters' % (f, p, r['minlen'], r['maxlen']))
        elif p != p.upper():
            probs.append('%s "%s" should be upper case' % (f, p))
    return (not probs), probs


def project_parameter_list(req):
    p = req['project']
    rows = []
    for name, k in (('BEP_ProjectCode', 'project_code'), ('BEP_OriginatorCode', 'originator'),
                    ('BEP_AppointingParty', 'appointing_party'), ('BEP_LeadAppointedParty', 'lead_appointed_party'),
                    ('BEP_ProjectStage', 'stage'), ('BEP_CDEPlatform', 'cde'), ('BEP_ExchangeFormat', 'ifc'),
                    ('BEP_AuthoringSoftware', 'software'), ('BEP_CoordinateSystem', 'coordinate_system'),
                    ('BEP_ClashTolerance', 'clash_tolerance'), ('BEP_Units', 'units')):
        rows.append({'name': name, 'datatype': 'Text', 'value': p.get(k, '')})
    rows.append({'name': 'BEP_NamingConvention', 'datatype': 'Text',
                 'value': (req['naming'].get('sep') or '-').join(req['naming']['fields']) if req['naming'].get('fields') else ''})
    return rows


# ===================================================================== report (xlsx, no libraries)
def _xml(s):
    s = _s(s)
    s = re.sub(u'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', s)
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def _colname(i):
    s = ''
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx(path, sheets):
    """sheets = [(title, header list, rows list, widths list or None)].  Bold header row, frozen, auto filter."""
    def sheet_xml(header, rows, widths):
        allrows = [header] + rows
        out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
               '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
               '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
               'state="frozen"/></sheetView></sheetViews>']
        if widths:
            out.append('<cols>' + ''.join(['<col min="%d" max="%d" width="%s" customWidth="1"/>' % (i_ + 1, i_ + 1, w_)
                                          for i_, w_ in enumerate(widths)]) + '</cols>')
        out.append('<sheetData>')
        for ri, r in enumerate(allrows):
            cells = []
            for ci, v in enumerate(r):
                ref = _colname(ci) + str(ri + 1)
                style = ' s="1"' if ri == 0 else (' s="2"' if _s(v) in ('HIGH', 'FAIL', 'MISMATCH') else
                                                  (' s="3"' if _s(v) in ('MEDIUM', 'WARN') else
                                                   (' s="4"' if _s(v) in ('OK', 'PASS', 'DONE', 'CREATED') else '')))
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    cells.append('<c r="%s"%s><v>%s</v></c>' % (ref, style, v))
                else:
                    cells.append('<c r="%s" t="inlineStr"%s><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, _xml(v)))
            out.append('<row r="%d">%s</row>' % (ri + 1, ''.join(cells)))
        out.append('</sheetData>')
        if header:
            out.append('<autoFilter ref="A1:%s%d"/>' % (_colname(len(header) - 1), len(allrows)))
        out.append('</worksheet>')
        return '\n'.join(out)

    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<fonts count="2"><font><sz val="10"/><name val="Arial"/></font><font><b/><sz val="10"/><color rgb="FFFFFFFF"/>'
              '<name val="Arial"/></font></fonts>'
              '<fills count="6"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FF1F4E79"/></patternFill></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FFF8CBAD"/></patternFill></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FFFFE699"/></patternFill></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FFC6EFCE"/></patternFill></fill></fills>'
              '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
              '<cellXfs count="5"><xf fontId="0" fillId="0"><alignment vertical="top" wrapText="1"/></xf>'
              '<xf fontId="1" fillId="2" applyFont="1" applyFill="1"><alignment vertical="top" wrapText="1"/></xf>'
              '<xf fontId="0" fillId="3" applyFill="1"><alignment vertical="top" wrapText="1"/></xf>'
              '<xf fontId="0" fillId="4" applyFill="1"><alignment vertical="top" wrapText="1"/></xf>'
              '<xf fontId="0" fillId="5" applyFill="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>'
              '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
    tmp = path + '.tmp'
    z = zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED)
    n = len(sheets)
    z.writestr('[Content_Types].xml',
               '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
               '<Default Extension="xml" ContentType="application/xml"/>'
               '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
               '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
               + ''.join(['<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % (i_ + 1) for i_ in range(n)])
               + '</Types>')
    z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    used = set()
    titles = []
    for t, _, _, _ in sheets:
        tt = re.sub(r'[\[\]:*?/\\]', '', t)[:31] or 'Sheet'
        while tt in used:
            tt = tt[:28] + str(len(used))
        used.add(tt)
        titles.append(tt)
    z.writestr('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
               + ''.join(['<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (_xml(t_), i_ + 1, i_ + 1) for i_, t_ in enumerate(titles)])
               + '</sheets></workbook>')
    z.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               + ''.join(['<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i_ + 1, i_ + 1) for i_ in range(n)])
               + '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>' % (n + 1))
    z.writestr('xl/styles.xml', styles)
    for i, (t, header, rows, widths) in enumerate(sheets):
        data = sheet_xml(header, rows, widths)
        z.writestr('xl/worksheets/sheet%d.xml' % (i + 1), data.encode('utf-8') if not isinstance(data, bytes) else data)
    z.close()
    try:
        if os.path.exists(path):
            os.remove(path)
        os.rename(tmp, path)
        return path
    except Exception:
        alt = os.path.splitext(path)[0] + '_' + datetime.datetime.now().strftime('%H%M%S') + '.xlsx'
        os.rename(tmp, alt)
        log('report was open (locked) - saved as ' + alt)
        return alt


SEV_ORDER = {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2, 'INFO': 3}


def report_sheets(req, revit=None):
    """Build the report sheets from the requirements (+ Revit results when given)."""
    sh = []
    iss = sorted(req['issues'] + (revit or {}).get('issues', []), key=lambda i: SEV_ORDER.get(i['severity'], 9))
    cnt = {}
    for i in iss:
        cnt[i['severity']] = cnt.get(i['severity'], 0) + 1
    p = req['project']
    summary = [['Generated', req['generated']], ['Documents folder', req['folder']],
               ['Documents read', len(req['documents'])],
               ['Issues HIGH / MEDIUM / LOW', '%d / %d / %d' % (cnt.get('HIGH', 0), cnt.get('MEDIUM', 0), cnt.get('LOW', 0))],
               ['Current stage', req.get('current_stage') or 'not found']]
    for k in ('project_name', 'project_number', 'project_code', 'client', 'originator', 'stage', 'units'):
        summary.append([FACT_TITLE[k], p.get(k, '- not found -')])
    nm = req['naming']
    summary.append(['Naming convention', (nm.get('sep') or '-').join(nm['fields']) if nm.get('fields') else '- not found -'])
    summary.append(['Naming example', nm.get('example') or ''])
    summary.append(['Deliverables (MIDP rows)', len(req['sheets'])])
    summary.append(['Parameters (AIR/FM)', len(req['parameters'])])
    summary.append(['COBie parameters', len(req['cobie']['params'])])
    summary.append(['Material register items', len(req['materials']['register'])])
    if revit:
        for line in revit.get('summary', []):
            summary.append(['Revit', line])
    sh.append(('Summary', ['Item', 'Value'], summary, [34, 110]))
    man = merge_manual(req.get('manual', []), (revit or {}).get('manual', []))
    sh.append(('MANUAL INPUT REQUIRED', ['#', 'What is needed', 'Why', 'How / where', 'Source'],
               [[i_ + 1, m_['item'], m_['why'], m_['how'], m_['source']] for i_, m_ in enumerate(man)], [5, 40, 70, 55, 36]))
    sh.append(('Issues', ['Severity', 'Area', 'Issue', 'Action / decision', 'Source'],
               [[i_['severity'], i_['area'], i_['detail'], i_['action'], i_['source']] for i_ in iss], [10, 18, 90, 55, 38]))
    sh.append(('Documents', ['File', 'Recognised as', 'Read by', 'Lines', 'Tables', 'Problem'],
               [[d_['name'], d_['type_label'], d_['read_by'], d_['lines'], d_['tables'], d_['error']] for d_ in req['documents']],
               [52, 34, 26, 8, 8, 40]))
    rows = []
    for k, vals in sorted(req['facts_all'].items()):
        for i, v in enumerate(vals):
            rows.append([FACT_TITLE.get(k, k), v['value'], v['doc'], 'USED' if i == 0 else ''])
    sh.append(('Project data', ['Item', 'Value', 'Document', 'Used'], rows, [26, 50, 50, 8]))
    rows = []
    for r in nm.get('rules') or []:
        rows.append(['Field', r['field'], ', '.join(r['codes']) if r['codes'] else (r['fixed'] or ''),
                     r.get('digits') or r.get('length') or ''])
    for f, c in sorted(nm['codes'].items()):
        for code, desc in sorted(c['codes'].items()):
            rows.append([f + ' code', code, desc, c['source']])
    for code, desc in sorted(req['status_codes'].items()):
        rows.append(['Status code', code, desc, ''])
    for w in req['worksets']:
        rows.append(['Workset', w, '', ''])
    for l in req['loin']:
        rows.append(['LOIN', l, '', ''])
    for l in req['workflow_steps']:
        rows.append(['Workflow step', l, '', ''])
    sh.append(('Standards', ['Kind', 'Value', 'Description / allowed', 'Source / digits'], rows, [16, 34, 70, 40]))
    sh.append(('Deliverables', ['Number', 'Title', 'Type', 'Role', 'Scale', 'Size', 'Status', 'Rev', 'Due', 'Responsible',
                                'Naming OK', 'Problems', 'In Revit'],
               [[s_['number'], s_['name'], s_['type'], s_['role'], s_['scale'], s_['size'], s_['status'], s_['revision'], s_['due'],
                 s_['responsible'], 'OK' if s_['valid'] else 'FAIL', '; '.join(s_['problems']), s_.get('revit', '')]
                for s_ in req['sheets']], [30, 32, 6, 6, 8, 6, 7, 6, 11, 20, 9, 60, 18]))
    sh.append(('Parameters', ['Name', 'Category', 'Data type', 'Unit', 'Stage', 'Instance/Type', 'Built-in used', 'Group',
                              'Sources', 'Required now', 'In Revit'],
               [[pp_['name'], pp_['category'] or '', pp_['datatype'], pp_['unit'], pp_['stage'] or '', pp_['binding'],
                 pp_.get('builtin') or '', pp_['group'], ', '.join(sorted(set([s_['doc'] for s_ in pp_['sources']]))),
                 'YES' if pp_.get('required_now') else '', pp_.get('revit', '')] for pp_ in req['parameters']]
               + [[c_['name'], ', '.join(c_['categories']), c_['datatype'], '', '', c_['binding'], c_.get('builtin') or '',
                   'COBie', req['cobie']['source'], '', c_.get('revit', '')] for c_ in req['cobie']['params']]
               + [[pp_['name'], 'Project Information', 'Text', '', '', 'Instance', '', 'BEP', 'BEP', '', pp_.get('revit', '')]
                  for pp_ in req['project_parameters']]
               + [[pp_['name'], 'Sheets', 'Text', '', '', 'Instance', '', 'BEP', 'MIDP', '', pp_.get('revit', '')]
                  for pp_ in req['sheet_parameters']],
               [30, 24, 10, 8, 6, 12, 14, 8, 50, 10, 18]))
    sh.append(('Material register', ['Code', 'Name', 'Category', 'Description', 'Manufacturer', 'Product', 'Approved',
                                     'Source', 'In Revit'],
               [[m_['code'], m_['name'], m_['category'], m_['description'], m_['manufacturer'], m_['product'],
                 'YES' if m_['approved'] else 'NO', m_['source'], m_.get('revit', '')] for m_ in req['materials']['register']],
               [14, 30, 14, 30, 18, 14, 9, 40, 22]))
    if req['checklist']:
        sh.append(('ISO 19650 checklist', ['Ref', 'Requirement', 'Clause', 'Status', 'Comment'],
                   [[c_['ref'], c_['requirement'], c_['clause'], c_['status'], c_['comment']] for c_ in req['checklist']],
                   [8, 60, 18, 10, 40]))
    if revit:
        for title, header, rows, widths in revit.get('sheets', []):
            sh.append((title, header, rows, widths))
    sh.append(('Log', ['Line'], [[l_] for l_ in LOG[-400:]], [140]))
    return sh


# =====================================================================
#  A09  Part 2: apply the imported documents to the open Revit project + checks
#  One step per import slot:
#    BEP        project information, BEP parameters, units, worksets, view templates
#    SCHEDULE   sheet parameters, sheets from the deliverables list, drawing register
#    AIR / FM   shared parameters bound to their categories, asset data schedules
#    COBIE      COBie parameters, COBie Type / Component / Space schedules
#    CHECKLIST  ISO 19650 status + model checks (coordinates, worksharing)
#    WORKFLOW   status codes -> sheet status check
#    MATERIALS  approved materials created / codes + names fixed, material register schedule, material check
# =====================================================================
A09_PREFIX = 'A09 '


def _cats_by_name(doc):
    out = {}
    for c in doc.Settings.Categories:
        try:
            out[c.Name.lower()] = c
        except Exception:
            pass
    return out


def _find_cat(doc, cats, name):
    from Autodesk.Revit.DB import Category, BuiltInCategory
    if not name:
        return None
    special = {'project information': BuiltInCategory.OST_ProjectInformation, 'sheets': BuiltInCategory.OST_Sheets,
               'materials': BuiltInCategory.OST_Materials, 'rooms': BuiltInCategory.OST_Rooms}
    if name.lower() in special:
        try:
            return Category.GetCategory(doc, special[name.lower()])
        except Exception:
            pass
    for n in (name.lower(), name.lower() + 's', name.lower().rstrip('s')):
        if n in cats:
            return cats[n]
    return None


def _spec(dt):
    from Autodesk.Revit.DB import SpecTypeId
    m = {'Number': SpecTypeId.Number, 'Integer': SpecTypeId.Int.Integer, 'Length': SpecTypeId.Length,
         'Area': SpecTypeId.Area, 'YesNo': SpecTypeId.Boolean.YesNo, 'URL': SpecTypeId.String.Url,
         'Currency': SpecTypeId.Currency}
    return m.get(dt, SpecTypeId.String.Text)


def _pval(p):
    """parameter -> display string ('' when empty)"""
    if p is None:
        return ''
    try:
        if not p.HasValue:
            return ''
    except Exception:
        pass
    try:
        from Autodesk.Revit.DB import StorageType
        st = p.StorageType
        if st == StorageType.String:
            return p.AsString() or ''
        v = p.AsValueString()
        if v:
            return v
        if st == StorageType.Integer:
            return str(p.AsInteger())
        if st == StorageType.Double:
            return str(p.AsDouble())
    except Exception:
        pass
    return ''


def _pset(p, value):
    if p is None or p.IsReadOnly:
        return False
    from Autodesk.Revit.DB import StorageType
    try:
        if p.StorageType == StorageType.String:
            return p.Set(_s(value))
        if p.StorageType == StorageType.Integer:
            return p.Set(int(float(value)))
        if p.StorageType == StorageType.Double:
            return p.SetValueString(_s(value)) if not re.match(r'^-?[\d.]+$', _s(value)) else p.Set(float(value))
    except Exception:
        return False
    return False


class _Step(object):
    """one Transaction per step; errors are logged, the next step still runs"""
    def __init__(self, doc, name, run):
        self.doc, self.name, self.run, self.t = doc, name, run, None

    def __enter__(self):
        if self.run:
            from Autodesk.Revit.DB import Transaction
            self.t = Transaction(self.doc, 'A09 ' + self.name)
            self.t.Start()
        return self

    def __exit__(self, et, ev, tb):
        if self.t is not None:
            if et is None:
                self.t.Commit()
            else:
                try:
                    self.t.RollBack()
                except Exception:
                    pass
        if et is not None:
            log('STEP %s FAILED: %s' % (self.name, ev))
            log(''.join(traceback.format_exception(et, ev, tb))[-1500:])
            RES['issues'].append({'severity': 'HIGH', 'area': 'Revit', 'detail': 'Step "%s" failed: %s' % (self.name, ev),
                                  'action': 'See the Log sheet', 'source': 'Revit'})
            RES['steps'].append('%s: FAILED - %s' % (self.name, ev))
            return True
        return False


RES = {}


def _rissue(sev, area, detail, action=''):
    RES['issues'].append({'severity': sev, 'area': area, 'detail': detail, 'action': action, 'source': 'Revit model'})


def _rmanual(item, why, how):
    for m in RES['manual']:
        if m['item'] == item:
            return
    RES['manual'].append({'item': item, 'why': why, 'how': how, 'source': 'Revit model'})


def _qc(check, result, detail):
    RES['qc'].append([check, result, detail])
    if result == 'FAIL':
        _rissue('HIGH', 'Revit check', check + ': ' + detail)
    elif result == 'WARN':
        _rissue('MEDIUM', 'Revit check', check + ': ' + detail)


# --------------------------------------------------------------------- shared parameters
class SharedParams(object):
    def __init__(self, doc, path, run):
        self.doc, self.app, self.path, self.run = doc, doc.Application, path, run
        self.file = None
        self.old = None
        self.bound = {}
        it = doc.ParameterBindings.ForwardIterator()
        it.Reset()
        while it.MoveNext():
            try:
                self.bound[it.Key.Name] = (it.Key, it.Current)
            except Exception:
                pass

    def open(self):
        if self.file is not None or not self.run:
            return self.file
        d = os.path.dirname(self.path)
        if not os.path.isdir(d):
            os.makedirs(d)
        if not os.path.isfile(self.path):
            open(self.path, 'w').close()                       # empty file: Revit writes the header itself
        self.old = self.app.SharedParametersFilename
        self.app.SharedParametersFilename = self.path
        try:
            self.file = self.app.OpenSharedParameterFile()
        except Exception:
            self.file = None
        if self.file is None:                                  # unreadable A09 file -> start a new one
            bad = self.path + '.unreadable'
            if os.path.exists(bad):
                os.remove(bad)
            os.rename(self.path, bad)
            open(self.path, 'w').close()
            self.app.SharedParametersFilename = self.path
            self.file = self.app.OpenSharedParameterFile()
            log('shared parameter file was unreadable - new file started, old one kept as ' + bad)
        return self.file

    def close(self):
        if self.old is not None:
            try:
                self.app.SharedParametersFilename = self.old
            except Exception:
                pass

    def definition(self, group, name, dtype, desc=''):
        from Autodesk.Revit.DB import ExternalDefinitionCreationOptions
        f = self.open()
        for g in f.Groups:
            d = g.Definitions.get_Item(name)
            if d is not None:
                return d
        g = f.Groups.get_Item(group) or f.Groups.Create(group)
        opt = ExternalDefinitionCreationOptions(name, _spec(dtype))
        try:
            opt.Description = desc[:250] if desc else ''
        except Exception:
            pass
        return g.Definitions.Create(opt)

    def bind(self, group, name, dtype, categories, binding, desc=''):
        """-> status text.  Adds missing categories to an existing binding."""
        from Autodesk.Revit.DB import InstanceBinding, TypeBinding, GroupTypeId
        cats = [c_ for c_ in categories if c_ is not None and c_.AllowsBoundParameters]
        if not cats:
            return 'NO CATEGORY'
        if name in self.bound:
            defn, b = self.bound[name]
            have = set()
            try:
                for c in b.Categories:
                    have.add(c.Id.IntegerValue if hasattr(c.Id, 'IntegerValue') else c.Id.Value)
            except Exception:
                pass
            miss = [c_ for c_ in cats if (c_.Id.IntegerValue if hasattr(c_.Id, 'IntegerValue') else c_.Id.Value) not in have]
            kind = 'Type' if b.GetType().Name == 'TypeBinding' else 'Instance'
            if kind != binding:
                _rissue('LOW', 'Parameters', '%s already in the project as %s parameter (document says %s)' % (name, kind, binding),
                        'Kept as ' + kind)
            if not miss:
                return 'EXISTS'
            if not self.run:
                return 'ADD %d CAT' % len(miss)
            cs = b.Categories
            for c in miss:
                cs.Insert(c)
            b.Categories = cs
            self.doc.ParameterBindings.ReInsert(defn, b, GroupTypeId.Data)
            return 'CATEGORIES ADDED'
        if not self.run:
            return 'TO CREATE'
        defn = self.definition(group, name, dtype, desc)
        cs = self.app.Create.NewCategorySet()
        for c in cats:
            cs.Insert(c)
        b = self.app.Create.NewTypeBinding(cs) if binding == 'Type' else self.app.Create.NewInstanceBinding(cs)
        gid = GroupTypeId.IdentityData if group == 'BEP' else GroupTypeId.Data
        if not self.doc.ParameterBindings.Insert(defn, b, gid):
            self.doc.ParameterBindings.ReInsert(defn, b, gid)
        self.bound[name] = (defn, b)
        return 'CREATED'


# --------------------------------------------------------------------- schedules
def _schedule(doc, name, kind, cat, fields, run):
    """kind = 'cat' (one category) / 'multi' / 'sheets' / 'material'.  Replaces an earlier A09 schedule of that name."""
    from Autodesk.Revit.DB import ViewSchedule, FilteredElementCollector, ElementId
    old = [v_ for v_ in FilteredElementCollector(doc).OfClass(ViewSchedule) if v_.Name == name]
    if not run:
        return 'TO UPDATE' if old else 'TO CREATE', []
    for v in old:
        doc.Delete(v.Id)
    if kind == 'sheets':
        vs = ViewSchedule.CreateSheetList(doc)
    elif kind == 'material':
        vs = ViewSchedule.CreateMaterialTakeoff(doc, ElementId.InvalidElementId)
    elif kind == 'multi':
        vs = ViewSchedule.CreateSchedule(doc, ElementId.InvalidElementId)
    else:
        vs = ViewSchedule.CreateSchedule(doc, cat.Id)
    vs.Name = name
    sd = vs.Definition
    avail = {}
    for sf in sd.GetSchedulableFields():
        try:
            avail.setdefault(sf.GetName(doc).lower(), sf)
        except Exception:
            pass
    missing = []
    for f in fields:
        sf = avail.get(f.lower())
        if sf is None:
            missing.append(f)
            continue
        try:
            sd.AddField(sf)
        except Exception:
            missing.append(f)
    return ('UPDATED' if old else 'CREATED'), missing


# --------------------------------------------------------------------- material helpers
def _mat_name(rule, code, name):
    out = re.sub(r'(?i)<[^>]*code[^>]*>', code, rule or '<Code> <Name>')
    out = re.sub(r'<[^>]+>', name, out)
    return re.sub(r'\s+', ' ', out).strip()


def _used_material_ids(doc):
    from Autodesk.Revit.DB import FilteredElementCollector, CategoryType
    ids = set()
    for e in FilteredElementCollector(doc).WhereElementIsNotElementType():
        try:
            c = e.Category
            if c is None or c.CategoryType != CategoryType.Model:
                continue
            for flag in (False, True):
                for i in e.GetMaterialIds(flag):
                    ids.add(i.IntegerValue if hasattr(i, 'IntegerValue') else i.Value)
        except Exception:
            continue
    return ids


def _eid(e):
    i = e.Id
    return i.IntegerValue if hasattr(i, 'IntegerValue') else i.Value


# ===================================================================== main Revit step
def apply_revit(doc, req, opts, run):
    """opts: title_block, roles, mat_mode (FIX/CHECK), mat_scope (USED/ALL), sp_path"""
    from Autodesk.Revit.DB import (FilteredElementCollector, ViewSheet, FamilySymbol, BuiltInCategory, BuiltInParameter,
                                   Material, Workset, WorksetTable, WorksetKind, FilteredWorksetCollector, ViewPlan,
                                   ViewFamilyType, ViewFamily, View3D, Level, View, ViewDetailLevel, ViewType,
                                   FormatOptions, UnitTypeId, SpecTypeId, BasePoint, ElementId, TransactionGroup)
    RES.clear()
    RES.update({'issues': [], 'manual': [], 'qc': [], 'steps': [], 'summary': [], 'sheets': [], 'materials': []})
    imp = set(req.get('imported', []))
    cats = _cats_by_name(doc)
    proj = req['project']
    code = proj.get('project_code') or ''
    sp = SharedParams(doc, opts['sp_path'], run)
    tg = None
    if run:
        tg = TransactionGroup(doc, 'A09 Client BIM setup')
        tg.Start()
    try:
        # ------------------------------------------------------------ BEP
        if 'BEP' in imp:
            with _Step(doc, 'BEP project information', run):
                pi = doc.ProjectInformation
                pairs = [('Project Name', 'project_name', BuiltInParameter.PROJECT_NAME),
                         ('Project Number', 'project_number', BuiltInParameter.PROJECT_NUMBER),
                         ('Client Name', 'client', BuiltInParameter.CLIENT_NAME),
                         ('Project Address', 'address', BuiltInParameter.PROJECT_ADDRESS),
                         ('Building Name', 'building_name', BuiltInParameter.PROJECT_BUILDING_NAME),
                         ('Organization Name', 'lead_appointed_party', BuiltInParameter.PROJECT_ORGANIZATION_NAME),
                         ('Project Status', 'stage', BuiltInParameter.PROJECT_STATUS)]
                n = 0
                for title, k, bip in pairs:
                    v = proj.get(k)
                    if not v:
                        continue
                    p = pi.get_Parameter(bip)
                    if _pval(p) != v:
                        n += 1
                        if run:
                            _pset(p, v)
                RES['steps'].append('BEP: project information %d value(s) %s' % (n, 'set' if run else 'to set'))
            with _Step(doc, 'BEP parameters', run):
                pi = doc.ProjectInformation
                pcat = [_find_cat(doc, cats, 'Project Information')]
                made = 0
                for pp in req['project_parameters']:
                    st = sp.bind('BEP', pp['name'], 'Text', pcat, 'Instance', 'From the client BEP')
                    pp['revit'] = st
                    made += st in ('CREATED', 'TO CREATE')
                if run:
                    doc.Regenerate()
                    for pp in req['project_parameters']:
                        if pp['value']:
                            _pset(pi.LookupParameter(pp['name']), pp['value'])
                RES['steps'].append('BEP: %d BEP parameter(s) %s' % (made, 'created' if run else 'to create'))
            with _Step(doc, 'BEP units', run):
                uk = _unit_key(proj.get('units', '')) if proj.get('units') else None
                target = {'mm': UnitTypeId.Millimeters, 'cm': UnitTypeId.Centimeters, 'm': UnitTypeId.Meters,
                          'ft': UnitTypeId.FeetFractionalInches}.get(uk)
                if target is not None:
                    units = doc.GetUnits()
                    cur = units.GetFormatOptions(SpecTypeId.Length).GetUnitTypeId()
                    if cur.TypeId != target.TypeId:                # compare ids as text (CPython3 has no ForgeTypeId ==)
                        if run:
                            units.SetFormatOptions(SpecTypeId.Length, FormatOptions(target))
                            if uk in ('mm', 'cm', 'm'):
                                units.SetFormatOptions(SpecTypeId.Area, FormatOptions(UnitTypeId.SquareMeters))
                            doc.SetUnits(units)
                        RES['steps'].append('BEP: length units %s -> %s' % ('changed' if run else 'to change', uk))
                    else:
                        RES['steps'].append('BEP: units already ' + uk)
            with _Step(doc, 'BEP worksets', run):
                want = req.get('worksets') or []
                if want and doc.IsWorkshared:
                    have = set([w_.Name.lower() for w_ in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset)])
                    miss = [w_ for w_ in want if w_.lower() not in have]
                    if run:
                        for w in miss:
                            if WorksetTable.IsWorksetNameUnique(doc, w):
                                Workset.Create(doc, w)
                    RES['steps'].append('BEP: %d workset(s) %s' % (len(miss), 'created' if run else 'to create'))
                elif want:
                    _rmanual('Enable worksharing', 'The BEP lists %d worksets but this model is not workshared' % len(want),
                             'Collaborate > Worksharing (with the BIM lead), then run A09 again to create: ' + ', '.join(want))
            with _Step(doc, 'BEP view templates', run):
                views = list(FilteredElementCollector(doc).OfClass(View))
                tnames = set([v_.Name for v_ in views if v_.IsTemplate])
                rl = [r_.strip().upper() for r_ in (opts.get('roles') or '').split(',') if r_.strip() and r_.strip().upper() != 'ALL']
                own = (proj.get('originator') or '').upper()
                mine = [s_['role'] for s_ in req['sheets'] if s_['role'] and (not own or s_.get('originator', '').upper() == own)]
                role = rl[0] if rl else (max(set(mine), key=mine.count) if mine else 'A')
                pre = (code + '_' if code else '') + role + '_'
                scales = sorted(set([int(s_['scale'].split(':')[-1]) for s_ in req['sheets']
                                    if re.match(r'^1\s*:\s*\d+$', s_.get('scale') or '')]) | set([100]), reverse=True)
                plan_list = [('FloorPlan', ViewFamily.FloorPlan, sc_) for sc_ in scales] + [('CeilingPlan', ViewFamily.CeilingPlan, 100)]
                vft = {}
                for t in FilteredElementCollector(doc).OfClass(ViewFamilyType):
                    vft.setdefault(int(t.ViewFamily), t)
                level = next(iter(sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)), None)
                made = []
                for kind, fam, sc in plan_list:
                    nm = '%s%s_1-%d' % (pre, kind, sc)
                    if nm in tnames or int(fam) not in vft or level is None:
                        continue
                    made.append(nm)
                    if run:
                        v = ViewPlan.Create(doc, vft[int(fam)].Id, level.Id)
                        t = v.CreateViewTemplate()
                        t.Name = nm
                        t.Scale = sc
                        t.DetailLevel = ViewDetailLevel.Fine if sc <= 50 else ViewDetailLevel.Medium
                        doc.Delete(v.Id)
                for kind, vt, sc in (('Elevation', ViewType.Elevation, 100), ('Section', ViewType.Section, 50)):
                    nm = '%s%s_1-%d' % (pre, kind, sc)
                    src = [v_ for v_ in views if not v_.IsTemplate and int(v_.ViewType) == int(vt)]
                    if nm in tnames or not src:
                        continue
                    made.append(nm)
                    if run:
                        t = src[0].CreateViewTemplate()
                        t.Name = nm
                        t.Scale = sc
                        t.DetailLevel = ViewDetailLevel.Fine if sc <= 50 else ViewDetailLevel.Medium
                nm = pre + '3D_Coordination'
                if nm not in tnames and int(ViewFamily.ThreeDimensional) in vft:
                    made.append(nm)
                    if run:
                        v = View3D.CreateIsometric(doc, vft[int(ViewFamily.ThreeDimensional)].Id)
                        t = v.CreateViewTemplate()
                        t.Name = nm
                        t.DetailLevel = ViewDetailLevel.Medium
                        doc.Delete(v.Id)
                RES['steps'].append('BEP: %d view template(s) %s%s' % (len(made), 'created' if run else 'to create',
                                                                       (': ' + ', '.join(made)) if made else ''))
        # ------------------------------------------------------------ BIM execution schedule -> sheets
        if 'MIDP' in imp:
            with _Step(doc, 'Schedule sheets', run):
                scat = [_find_cat(doc, cats, 'Sheets')]
                for pp in req['sheet_parameters']:
                    pp['revit'] = sp.bind('BEP', pp['name'], 'Text', scat, 'Instance', 'From the BIM execution schedule')
                if run:
                    doc.Regenerate()
                tbs = list(FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).OfClass(FamilySymbol))
                want = (opts.get('title_block') or proj.get('title_block') or '').lower()
                size = (proj.get('sheet_size') or '').lower()
                tb = None
                for t in tbs:
                    full = (t.FamilyName + ' ' + Element_name(t)).lower()
                    if want and want in full:
                        tb = t
                        break
                if tb is None and size:
                    tb = next((iter([t_ for t_ in tbs if re.search(r'\b' + re.escape(size) + r'\b', (t_.FamilyName + ' ' + Element_name(t_)).lower())])), None)
                if tb is None and tbs:
                    tb = tbs[0]
                    if want:
                        _rmanual('Title block "%s"' % (opts.get('title_block') or proj.get('title_block')),
                                 'Named in the BEP but not loaded - sheets use "%s"' % tb.FamilyName,
                                 'Load the client title block (Insert > Load Family), then change the sheets\' title block')
                if tb is None:
                    _rmanual('Title block', 'No title block family is loaded - sheets were made without one',
                             'Load the title block (Insert > Load Family)')
                if tb is not None and run and not tb.IsActive:
                    tb.Activate()
                existing = dict([(s_.SheetNumber, s_) for s_ in FilteredElementCollector(doc).OfClass(ViewSheet)])
                made, upd = 0, 0
                done = set()
                for s in req['sheets']:
                    ok, why = sheet_wanted(s, req, opts.get('roles'))
                    if not ok:
                        s['revit'] = why
                        continue
                    if s['number'] in done:
                        continue
                    done.add(s['number'])
                    sh = existing.get(s['number'])
                    if sh is None:
                        made += 1
                        s['revit'] = 'CREATED' if run else 'TO CREATE'
                        if not run:
                            continue
                        sh = ViewSheet.Create(doc, tb.Id if tb is not None else ElementId.InvalidElementId)
                        sh.SheetNumber = s['number']
                        sh.Name = s['name'] or s['number']
                    else:
                        s['revit'] = 'EXISTS'
                        if s['name'] and sh.Name != s['name']:
                            _rissue('MEDIUM', 'Sheets', 'Sheet %s is named "%s" - schedule says "%s"' % (s['number'], sh.Name, s['name']),
                                    'Rename the sheet or correct the schedule')
                        upd += 1
                    if run:
                        for pname, k in (('BEP_StatusCode', 'status'), ('BEP_RevisionCode', 'revision'), ('BEP_DueDate', 'due'),
                                         ('BEP_Responsible', 'responsible'), ('BEP_Stage', 'stage')):
                            if s.get(k):
                                _pset(sh.LookupParameter(pname), s[k])
                RES['steps'].append('SCHEDULE: %d sheet(s) %s, %d existing updated%s' % (
                    made, 'created' if run else 'to create', upd,
                    (' (title block ' + tb.FamilyName + ')') if tb is not None else ' (NO title block)'))
            with _Step(doc, 'Drawing register', run):
                st, miss = _schedule(doc, A09_PREFIX + 'Drawing Register', 'sheets', None,
                                     ['Sheet Number', 'Sheet Name', 'BEP_StatusCode', 'BEP_RevisionCode', 'BEP_DueDate',
                                      'BEP_Responsible', 'BEP_Stage'], run)
                RES['steps'].append('SCHEDULE: drawing register schedule ' + st.lower())
        # ------------------------------------------------------------ AIR + FM parameters
        asset_params = [p_ for p_ in req['parameters'] if
                        (('AIR' in imp and any([s_['type'] == 'AIR' for s_ in p_['sources']])) or
                         ('FM' in imp and any([s_['type'] == 'FM' for s_ in p_['sources']])) or
                         any([s_['type'] in ('BEP', 'EIR') for s_ in p_['sources']]))]
        if asset_params:
            with _Step(doc, 'AIR/FM parameters', run):
                byname = {}
                for p in asset_params:
                    if not p['category']:
                        p['revit'] = 'NO CATEGORY'
                        continue
                    if p.get('builtin'):
                        p['revit'] = 'BUILT-IN ' + p['builtin']
                        continue
                    c = _find_cat(doc, cats, p['category'])
                    if c is None:
                        p['revit'] = 'CATEGORY NOT IN REVIT'
                        _rmanual('Category "%s"' % p['category'], 'Not a Revit category - %s not created' % p['name'],
                                 'Tell A09 which Revit category to use (edit the AIR)')
                        continue
                    byname.setdefault(p['name'], []).append((p, c))
                counts = {}
                for name, lst in byname.items():
                    p0 = lst[0][0]
                    st = sp.bind(p0['group'] if p0['group'] in ('AIR', 'FM') else 'AIR', name, p0['datatype'],
                                 [c_ for _, c_ in lst], p0['binding'], p0.get('description', ''))
                    for p, _ in lst:
                        p['revit'] = st
                    counts[st] = counts.get(st, 0) + 1
                RES['steps'].append('AIR/FM: parameters ' + ', '.join(['%d %s' % (v_, k_.lower()) for k_, v_ in sorted(counts.items())]))
            with _Step(doc, 'Asset data schedules', run):
                bycat = {}
                for p in asset_params:
                    if p['category'] and p['category'] not in ('Project Information', 'Sheets', 'Materials'):
                        if p.get('builtin') in ('Room', 'Project Information'):
                            continue
                        bycat.setdefault(p['category'], []).append(p.get('builtin') or p['name'])
                made = []
                others = [c_ for c_ in bycat if c_ not in ('Rooms', 'Spaces')]
                groups = []                                     # (schedule name, category or None = multi-category, fields)
                if len(others) > 8:                             # many categories -> one multi-category asset schedule
                    allf = []
                    for c_ in sorted(others):
                        allf += bycat.pop(c_)
                    groups.append(('All Assets', None, ['Category', 'Family and Type', 'Mark', 'Level'] + allf))
                for catname, fields in sorted(bycat.items()):
                    first = ['Number', 'Name', 'Level', 'Area'] if catname in ('Rooms', 'Spaces') else ['Family and Type', 'Mark', 'Level']
                    groups.append((catname, catname, first + fields))
                for title, catname, fields in groups:
                    c = _find_cat(doc, cats, catname) if catname else None
                    if catname and c is None:
                        continue
                    seen = []
                    for f in fields:
                        if f not in seen:
                            seen.append(f)
                    st, miss = _schedule(doc, A09_PREFIX + 'Asset Data - ' + title, 'cat' if c else 'multi', c, seen, run)
                    made.append(title)
                    if miss and run:
                        log('schedule %s: fields not found %s' % (title, miss))
                RES['steps'].append('AIR/FM: %d asset data schedule(s) %s' % (len(made), 'made' if run else 'to make'))
        # ------------------------------------------------------------ COBie
        if 'COBIE' in imp and req['cobie']['params']:
            with _Step(doc, 'COBie parameters', run):
                n = 0
                for cp in req['cobie']['params']:
                    if cp.get('builtin'):
                        cp['revit'] = 'BUILT-IN ' + cp['builtin']
                        continue
                    cs = [_find_cat(doc, cats, c_) for c_ in cp['categories']]
                    cs = [c_ for c_ in cs if c_ is not None]
                    if not cs:
                        cp['revit'] = 'MAPPED to ' + ', '.join(cp['mapped_to']) if cp['mapped_to'] else 'NO ASSET CATEGORY'
                        continue
                    cp['revit'] = sp.bind('COBie', cp['name'], cp['datatype'], cs, cp['binding'], 'COBie 2.4 ' + cp['sheet'])
                    n += cp['revit'] in ('CREATED', 'TO CREATE')
                RES['steps'].append('COBIE: %d COBie parameter(s) %s' % (n, 'created' if run else 'to create'))
                if not any([p_['category'] for p_ in req['parameters']]):
                    _rmanual('COBie asset categories', 'No AIR/FM imported - COBie Type/Component parameters have no category',
                             'Import the AIR (or FM package) together with the COBie template')
            with _Step(doc, 'COBie schedules', run):
                tf = ['Category', 'Family and Type', 'Description', 'Manufacturer', 'Model'] + \
                     [c_['name'] for c_ in req['cobie']['params'] if c_['sheet'] == 'Type' and not c_.get('builtin')]
                cf = ['Category', 'Family and Type', 'Mark', 'Level'] + \
                     [c_['name'] for c_ in req['cobie']['params'] if c_['sheet'] == 'Component']
                _schedule(doc, A09_PREFIX + 'COBie - Type', 'multi', None, tf, run)
                _schedule(doc, A09_PREFIX + 'COBie - Component', 'multi', None, cf, run)
                rc = _find_cat(doc, cats, 'Rooms')
                if rc is not None:
                    _schedule(doc, A09_PREFIX + 'COBie - Space', 'cat', rc, ['Number', 'Name', 'Level', 'Area'] +
                              [c_['name'] for c_ in req['cobie']['params'] if c_['sheet'] == 'Space'], run)
                RES['steps'].append('COBIE: Type / Component / Space schedules ' + ('made' if run else 'to make'))
        # ------------------------------------------------------------ materials
        if 'MATERIALS' in imp and req['materials']['register']:
            with _Step(doc, 'Materials', run):
                material_step(doc, req, opts, run)
            with _Step(doc, 'Material register schedule', run):
                st, miss = _schedule(doc, A09_PREFIX + 'Material Register', 'material', None,
                                     ['Material: Name', 'Material: Mark', 'Material: Description', 'Material: Manufacturer',
                                      'Material: Model', 'Material: Area', 'Material: Volume'], run)
                RES['steps'].append('MATERIALS: material register schedule ' + st.lower())
        if tg is not None:
            tg.Assimilate()
            tg = None
    finally:
        if tg is not None:
            try:
                tg.RollBack()
            except Exception:
                pass
        sp.close()
    try:
        checks(doc, req, opts, run)
    except Exception as ex:
        log('checks failed: ' + str(ex))
        log(traceback.format_exc())
    RES['summary'] = list(RES['steps'])
    RES['sheets'].append(('Revit checks', ['Check', 'Result', 'Detail'], RES['qc'], [40, 10, 110]))
    if RES['materials']:
        RES['sheets'].append(('Model materials', ['Material', 'Code', 'Status', 'Register name', 'Action'],
                              RES['materials'], [40, 14, 26, 34, 50]))
    return RES


def Element_name(e):
    try:
        from Autodesk.Revit.DB import BuiltInParameter
        p = e.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    try:
        return e.Name
    except Exception:
        return ''


def material_step(doc, req, opts, run):
    from Autodesk.Revit.DB import FilteredElementCollector, Material, BuiltInParameter
    reg = req['materials']['register']
    rule = req['materials']['rule']
    cparam = req['materials']['code_param'] or 'Mark'
    cre = re.compile(req['materials']['code_regex']) if req['materials'].get('code_regex') else None
    fix = (opts.get('mat_mode') or 'FIX').upper() == 'FIX'
    bycode = {}
    for m in reg:
        if m['code'] and not m.get('duplicate'):
            bycode.setdefault(m['code'].upper(), m)
    mats = list(FilteredElementCollector(doc).OfClass(Material))
    allnames = set([m_.Name for m_ in mats])
    scope = (opts.get('mat_scope') or 'USED').upper()
    if scope == 'USED':
        used = _used_material_ids(doc)
        check = [m_ for m_ in mats if _eid(m_) in used]
    else:
        check = mats

    def cparam_of(m):
        bip = {'Mark': BuiltInParameter.ALL_MODEL_MARK, 'Description': BuiltInParameter.ALL_MODEL_DESCRIPTION,
               'Comments': BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS}.get(cparam)
        p = m.get_Parameter(bip) if bip is not None else None
        return p or m.LookupParameter(cparam)

    in_model = {}
    stats = {}
    for m in check:
        nm = m.Name
        pc = cparam_of(m)
        code = _pval(pc).strip().upper()
        if code not in bycode:
            code = ''
            if cre is not None:
                mm = cre.search(nm.upper())
                if mm:
                    code = mm.group(0)
        status, action, rname = 'OK', '', ''
        r = bycode.get(code) if code else None
        if code and r is None:
            status, action = 'CODE NOT IN REGISTER', 'Use an approved material'
        elif r is not None:
            rname = r['name']
            in_model.setdefault(code, []).append(nm)
            want = _mat_name(rule, r['code'], r['name'])
            todo = []
            if not r['approved']:
                status, action = 'NOT APPROVED', 'Replace with an approved material'
            else:
                if nm != want:
                    todo.append('rename to "%s"' % want)
                if _pval(pc).strip().upper() != r['code'].upper():
                    todo.append('%s = %s' % (cparam, r['code']))
                for bip, k in ((BuiltInParameter.ALL_MODEL_DESCRIPTION, 'description'),
                               (BuiltInParameter.ALL_MODEL_MANUFACTURER, 'manufacturer'),
                               (BuiltInParameter.ALL_MODEL_MODEL, 'product')):
                    if r[k] and _pval(m.get_Parameter(bip)) != r[k]:
                        todo.append(k)
                if todo:
                    status = 'NAME MISMATCH' if todo[0].startswith('rename') else 'DATA MISSING'
                    action = ('FIXED: ' if fix and run else ('FIX: ' if fix else 'needs: ')) + ', '.join(todo)
                    if fix and run:
                        if nm != want and want not in allnames:
                            m.Name = want
                            allnames.add(want)
                        _pset(pc, r['code'])
                        for bip, k in ((BuiltInParameter.ALL_MODEL_DESCRIPTION, 'description'),
                                       (BuiltInParameter.ALL_MODEL_MANUFACTURER, 'manufacturer'),
                                       (BuiltInParameter.ALL_MODEL_MODEL, 'product')):
                            if r[k]:
                                _pset(m.get_Parameter(bip), r[k])
                        if r['category']:
                            try:
                                m.MaterialClass = r['category']
                            except Exception:
                                pass
        else:
            base = norm(nm)
            best, score = None, 0.0
            for rr in reg:
                if not rr['approved'] or rr.get('duplicate'):
                    continue
                sc = difflib.SequenceMatcher(None, base, norm(rr['name'])).ratio()
                if sc > score:
                    best, score = rr, sc
            if best is not None and score >= 0.82:
                rname = best['name']
                status = 'NO CODE'
                want = _mat_name(rule, best['code'], best['name'])
                action = ('FIXED: ' if fix and run else 'FIX: ') + 'is %s (%d%% match) -> "%s"' % (best['code'], score * 100, want) \
                    if fix else 'probably %s %s - add the code' % (best['code'], best['name'])
                in_model.setdefault(best['code'].upper(), []).append(nm)
                if fix and run:
                    if want not in allnames:
                        m.Name = want
                        allnames.add(want)
                    _pset(pc, best['code'])
                    _pset(m.get_Parameter(BuiltInParameter.ALL_MODEL_DESCRIPTION), best['description'])
                    _pset(m.get_Parameter(BuiltInParameter.ALL_MODEL_MANUFACTURER), best['manufacturer'])
            else:
                status = 'NOT IN REGISTER'
                action = 'Replace with an approved material' + (
                    (' (closest: %s %s)' % (best['code'], best['name'])) if best is not None and score > 0.5 else '')
        stats[status] = stats.get(status, 0) + 1
        RES['materials'].append([nm, code, status, rname, action])
        if status in ('CODE NOT IN REGISTER', 'NOT APPROVED', 'NOT IN REGISTER'):
            _rissue('HIGH', 'Materials', 'Material "%s": %s' % (nm, status.lower()), action)
    for c, names in in_model.items():
        if len(names) > 1:
            _rissue('MEDIUM', 'Materials', 'Code %s is on %d materials: %s' % (c, len(names), ', '.join(names)), 'Merge them')
    bad = [r_ for r_ in RES['materials'] if r_[2] in ('CODE NOT IN REGISTER', 'NOT APPROVED', 'NOT IN REGISTER')]
    if bad:
        _rmanual('Materials not in the approved register (%d)' % len(bad), ', '.join([r_[0] for r_ in bad[:10]]),
                 'Swap them for approved materials in the element types (cannot be decided automatically)')
    # approved register materials missing in the model -> create
    allmats = dict([(_pval(cparam_of(m_)).strip().upper(), m_) for m_ in mats])
    created = 0
    for r in reg:
        if not r['code'] or r.get('duplicate'):
            continue
        cu = r['code'].upper()
        want = _mat_name(rule, r['code'], r['name'])
        if cu in allmats or want in allnames or cu in in_model:
            r['revit'] = 'IN MODEL'
            continue
        if not r['approved']:
            r['revit'] = 'not approved - not created'
            continue
        if fix:
            created += 1
            r['revit'] = 'CREATED' if run else 'TO CREATE'
            if run:
                mid = Material.Create(doc, want)
                m = doc.GetElement(mid)
                allnames.add(want)
                _pset(cparam_of(m), r['code'])
                _pset(m.get_Parameter(BuiltInParameter.ALL_MODEL_DESCRIPTION), r['description'])
                _pset(m.get_Parameter(BuiltInParameter.ALL_MODEL_MANUFACTURER), r['manufacturer'])
                _pset(m.get_Parameter(BuiltInParameter.ALL_MODEL_MODEL), r['product'])
                if r['category']:
                    try:
                        m.MaterialClass = r['category']
                    except Exception:
                        pass
        else:
            r['revit'] = 'MISSING'
    RES['steps'].append('MATERIALS: %d checked (%s) - %s; %d approved material(s) %s' % (
        len(check), scope.lower(), ', '.join(['%d %s' % (v_, k_.lower()) for k_, v_ in sorted(stats.items())]) or 'none used',
        created, 'created' if run else ('to create' if fix else 'missing')))


def checks(doc, req, opts, run):
    """compliance checks of the model against the imported documents (read only)"""
    from Autodesk.Revit.DB import (FilteredElementCollector, ViewSheet, BuiltInParameter, SpecTypeId, UnitTypeId, BasePoint,
                                   WorksetKind, FilteredWorksetCollector)
    imp = set(req.get('imported', []))
    proj = req['project']
    nm = req['naming']
    if 'BEP' in imp:
        pi = doc.ProjectInformation
        for title, k, bip in (('Project name', 'project_name', BuiltInParameter.PROJECT_NAME),
                              ('Project number', 'project_number', BuiltInParameter.PROJECT_NUMBER),
                              ('Client', 'client', BuiltInParameter.CLIENT_NAME)):
            have = _pval(pi.get_Parameter(bip))
            want = proj.get(k, '')
            if not want:
                _qc('Project information: ' + title, 'WARN', 'not given in the BEP - model has "%s"' % have)
            elif have == want:
                _qc('Project information: ' + title, 'PASS', have)
            else:
                _qc('Project information: ' + title, 'FAIL' if run else 'WARN', 'model "%s", BEP "%s"%s' % (
                    have, want, '' if run else ' (set by RUN)'))
        if proj.get('units'):
            uk = _unit_key(proj['units'])
            cur = doc.GetUnits().GetFormatOptions(SpecTypeId.Length).GetUnitTypeId()
            want_u = {'mm': UnitTypeId.Millimeters, 'cm': UnitTypeId.Centimeters, 'm': UnitTypeId.Meters}.get(uk)
            ok = want_u is not None and want_u.TypeId == cur.TypeId
            _qc('Length units', 'PASS' if ok else 'WARN', 'BEP: ' + proj['units'] + ('' if ok else ' - model differs'))
        if nm.get('fields'):
            title = doc.Title
            okn, probs = check_name(re.sub(r'\.rvt$', '', title, flags=re.I).split('_')[0], nm)
            _qc('Model file name', 'PASS' if okn else 'WARN',
                title + ('' if okn else ' - ' + '; '.join(probs) + ' (rename only by Save As of a new central, with the BIM lead)'))
        if doc.IsWorkshared and req.get('worksets'):
            have = set([w_.Name.lower() for w_ in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset)])
            miss = [w_ for w_ in req['worksets'] if w_.lower() not in have]
            _qc('Worksets', 'PASS' if not miss else 'WARN', 'missing: ' + ', '.join(miss) if miss else 'all %d present' % len(req['worksets']))
        elif req.get('worksets'):
            _qc('Worksets', 'WARN', 'model not workshared - %d BEP worksets not created' % len(req['worksets']))
    if 'CHECKLIST' in imp or 'BEP' in imp:
        try:
            sp = BasePoint.GetSurveyPoint(doc)
            pos = sp.SharedPosition if hasattr(sp, 'SharedPosition') else sp.Position
            at0 = abs(sp.Position.X) < 1e-6 and abs(sp.Position.Y) < 1e-6 and abs(sp.Position.Z) < 1e-6
            pbp = BasePoint.GetProjectBasePoint(doc)
            ang = pbp.get_Parameter(BuiltInParameter.BASEPOINT_ANGLETON_PARAM)
            rot = ang.AsDouble() if ang is not None else 0.0
            if at0 and abs(rot) < 1e-9:
                _qc('Shared coordinates', 'WARN', 'survey point at the internal origin and no true north - coordinates not set')
                _rmanual('Shared coordinates / survey point', 'The model has no survey coordinates yet (ISO 19650-2 5.1.4)',
                         'Acquire coordinates from the survey / site model (Manage > Coordinates > Acquire)')
            else:
                _qc('Shared coordinates', 'PASS', 'survey point / true north set')
        except Exception as ex:
            log('coordinate check: ' + str(ex))
    sheets = list(FilteredElementCollector(doc).OfClass(ViewSheet))
    if nm.get('fields') and sheets:
        bad = []
        for s in sheets:
            if s.IsPlaceholder:
                continue
            okn, probs = check_name(s.SheetNumber, nm)
            if not okn:
                bad.append('%s (%s)' % (s.SheetNumber, probs[0]))
        _qc('Sheet numbers follow the naming convention', 'PASS' if not bad else 'FAIL',
            '%d of %d sheets OK' % (len(sheets) - len(bad), len(sheets)) + ((' - wrong: ' + '; '.join(bad[:10])) if bad else ''))
    if 'MIDP' in imp:
        have = set([s_.SheetNumber for s_ in sheets])
        want = [s_ for s_ in req['sheets'] if sheet_wanted(s_, req, opts.get('roles'))[0]]
        miss = [s_['number'] for s_ in want if s_['number'] not in have]
        extra = [n_ for n_ in have if n_ not in set([s_['number'] for s_ in req['sheets']])]
        _qc('Deliverable sheets in the model', 'PASS' if not miss else ('WARN' if not run else 'FAIL'),
            '%d of %d present%s' % (len(want) - len(miss), len(want), (' - missing: ' + ', '.join(miss[:10])) if miss else ''))
        if extra:
            _qc('Sheets not in the execution schedule', 'WARN', ', '.join(sorted(extra)[:15]))
        empty = [s_.SheetNumber for s_ in sheets if not s_.IsPlaceholder and not list(s_.GetAllPlacedViews())]
        if empty:
            _qc('Sheets without views', 'INFO', '%d sheet(s) have no views yet - place the drawings' % len(empty))
    if 'WORKFLOW' in imp or 'MIDP' in imp:
        codes = set(req.get('status_codes') or {})
        if codes:
            bad = []
            for s in sheets:
                v = _pval(s.LookupParameter('BEP_StatusCode'))
                if v and v not in codes:
                    bad.append('%s=%s' % (s.SheetNumber, v))
            _qc('Sheet status codes', 'PASS' if not bad else 'FAIL', 'allowed: ' + ', '.join(sorted(codes)) +
                ((' - wrong: ' + ', '.join(bad[:10])) if bad else ''))
    # required asset data filled in?
    stage = req.get('current_stage')
    cats = _cats_by_name(doc)
    for p in req['parameters']:
        if not p.get('required_now') or not p['category'] or p['category'] in ('Project Information', 'Sheets'):
            continue
        c = _find_cat(doc, cats, p['category'])
        if c is None:
            continue
        els = list(FilteredElementCollector(doc).OfCategoryId(c.Id).WhereElementIsNotElementType())
        if not els:
            continue
        if p.get('builtin') and not p.get('builtin_id'):
            continue                                            # Level, Type, Room ... come from the model itself
        pname = p.get('builtin') or p['name']
        empty = 0
        for e in els:
            src = e
            if p['binding'] == 'Type' and p['category'] not in ('Rooms', 'Spaces'):
                t = doc.GetElement(e.GetTypeId())
                src = t if t is not None else e
            if not _pval(src.LookupParameter(pname)):
                empty += 1
        res = 'PASS' if empty == 0 else 'WARN'
        _qc('Stage %s data: %s %s' % (stage, p['category'], pname), res, '%d of %d empty' % (empty, len(els)))
        if empty:
            _rmanual('Fill %s on %s (%d empty)' % (pname, p['category'], empty),
                     'Required at stage %s by %s' % (p['stage'], p['sources'][0]['doc']),
                     'Enter the values (A09 "Asset Data - %s" schedule)' % p['category'])


# =====================================================================
#  A13  BIM STANDARDS FROM PPT + BEP          Svarda Design - SD Tools
#  Part 1 (no Revit): reads the project presentation (.pptx) and the BEP (.pdf / .docx / .xlsx), and builds the
#  PROJECT STANDARDS from what the two documents actually say:
#    project information, naming rules per element kind, level list, view template list, materials, parameters,
#    worksets, title block - each with its source (document + slide / heading).
#  Nothing is assumed: a value that is missing, unclear, or different in the PPT and the BEP goes to REVIEW and is
#  not applied.  Built on the A09 reader (this file is placed after a09_core_read.py + a09_core_revit.py).
#  Runs in Dynamo CPython3 and pyRevit IronPython 2.7: no f-strings, no generator expressions.
# =====================================================================
A13_TITLE = 'A13 BIM Standards'
PRECEDENCE_FACTS['PPT'] = 2                               # noqa - from a09_core_read
PRECEDENCE_PARAMS['PPT'] = 6                              # noqa
TYPE_LABEL['PPT'] = 'Project presentation (PPT)'          # noqa
A13_NS_A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
A13_NS_P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
A13_NS_REL = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


# ===================================================================== PowerPoint reader
def _a13_ptext(el):
    out = []
    for n in el.iter():
        if n.tag == A13_NS_A + 't':
            out.append(n.text or '')
        elif n.tag == A13_NS_A + 'br':
            out.append('\n')
    return ''.join(out).strip()


def _a13_rels(z, part):
    d, f = part.rsplit('/', 1)
    rp = d + '/_rels/' + f + '.rels'
    out = {}
    if rp in z.namelist():
        for r in ET.fromstring(z.read(rp)):
            t = r.get('Target') or ''
            if r.get('TargetMode') == 'External':
                continue
            full = t.lstrip('/') if t.startswith('/') else os.path.normpath(d + '/' + t).replace('\\', '/')
            out[r.get('Id')] = (full, r.get('Type') or '')
    return out


def _a13_shapes(node, sl):
    for ch in list(node):
        if ch.tag == A13_NS_P + 'sp':
            ph = ch.find(A13_NS_P + 'nvSpPr/' + A13_NS_P + 'nvPr/' + A13_NS_P + 'ph')
            ptype = (ph.get('type') or '') if ph is not None else ''
            if ptype in ('sldNum', 'dt', 'ftr'):
                continue
            body = ch.find(A13_NS_P + 'txBody')
            if body is None:
                continue
            for p in body.findall(A13_NS_A + 'p'):
                for piece in _a13_ptext(p).split('\n'):
                    piece = piece.strip()
                    if not piece:
                        continue
                    if ptype in ('title', 'ctrTitle'):
                        if not sl['title']:
                            sl['title'] = piece
                        sl['blocks'].append(('h', piece))
                    else:
                        sl['blocks'].append(('p', piece))
        elif ch.tag == A13_NS_P + 'graphicFrame':
            for tbl in ch.iter(A13_NS_A + 'tbl'):
                rows = []
                for tr in tbl.findall(A13_NS_A + 'tr'):
                    row = []
                    for tc in tr.findall(A13_NS_A + 'tc'):
                        cell = [_a13_ptext(p_) for p_ in tc.iter(A13_NS_A + 'p')]
                        row.append(' '.join([c_ for c_ in cell if c_]).replace('\n', ' ').strip())
                    rows.append(row)
                if rows:
                    sl['blocks'].append(('t', rows))
        elif ch.tag == A13_NS_P + 'grpSp':
            _a13_shapes(ch, sl)


def read_pptx(path):
    """-> slides in presentation order: {'n', 'title', 'blocks': ('h' | 'p', text) / ('t', rows), 'notes': [text]}"""
    z = zipfile.ZipFile(path)
    try:
        names = set(z.namelist())
        if 'ppt/presentation.xml' not in names:
            raise Exception('not a PowerPoint .pptx file')
        pres = ET.fromstring(z.read('ppt/presentation.xml'))
        rels = _a13_rels(z, 'ppt/presentation.xml')
        order = []
        for sid in pres.iter(A13_NS_P + 'sldId'):
            t = rels.get(sid.get(A13_NS_REL + 'id'))
            if t and t[0] in names:
                order.append(t[0])
        if not order:
            order = sorted([n_ for n_ in names if re.match(r'ppt/slides/slide\d+\.xml$', n_)],
                           key=lambda s: int(re.findall(r'\d+', s)[-1]))
        slides = []
        for i, part in enumerate(order):
            root = ET.fromstring(z.read(part))
            sl = {'n': i + 1, 'title': '', 'blocks': [], 'notes': []}
            tree = root.find(A13_NS_P + 'cSld/' + A13_NS_P + 'spTree')
            if tree is not None:
                _a13_shapes(tree, sl)
            for rid, tt in _a13_rels(z, part).items():
                if tt[1].endswith('/notesSlide') and tt[0] in names:
                    for sp in ET.fromstring(z.read(tt[0])).iter(A13_NS_P + 'sp'):
                        ph = sp.find(A13_NS_P + 'nvSpPr/' + A13_NS_P + 'nvPr/' + A13_NS_P + 'ph')
                        if ph is not None and ph.get('type') in ('sldNum', 'sldImg', 'dt', 'hdr', 'ftr'):
                            continue
                        for p in sp.iter(A13_NS_A + 'p'):
                            for piece in _a13_ptext(p).split('\n'):
                                if piece.strip():
                                    sl['notes'].append(piece.strip())
            slides.append(sl)
        return slides
    finally:
        z.close()


_a13_a09_load_document = load_document                    # noqa - the A09 loader (pdf / docx / xlsx / csv / txt)


def load_document(path):                                  # noqa - replaces the A09 loader: adds PowerPoint
    ext = os.path.splitext(path)[1].lower()
    if ext not in ('.pptx', '.pptm', '.ppsx', '.ppt', '.pps'):
        d = _a13_a09_load_document(path)
        d.setdefault('where', [])
        return d
    d = {'path': path, 'name': os.path.basename(path), 'ext': ext, 'lines': [], 'where': [], 'tables': [], 'blocks': [],
         'method': '', 'error': ''}
    if ext in ('.ppt', '.pps'):
        d['error'] = 'old PowerPoint format - open it and Save As .pptx, then import that file'
        return d
    try:
        for sl in read_pptx(path):
            w = 'slide %d' % sl['n']
            for b in sl['blocks']:
                d['blocks'].append(b)
                if b[0] == 't':
                    d['tables'].append({'title': w + (': ' + sl['title'] if sl['title'] else ''), 'heading': sl['title'] or w,
                                        'rows': b[1], 'where': w})
                    for r in b[1]:
                        cells = [c_ for c_ in r if c_]
                        if cells:
                            d['lines'].append('  '.join(cells))
                            d['where'].append(w)
                else:
                    d['lines'].append(b[1])
                    d['where'].append(w)
            for t in sl['notes']:
                d['blocks'].append(('p', t))
                d['lines'].append(t)
                d['where'].append(w + ' notes')
        d['method'] = 'pptx'
    except Exception as ex:
        d['error'] = 'could not read: ' + str(ex)
    return d


def a13_src(d, where=''):
    return d['name'] + ((' (' + where + ')') if where else '')


# ===================================================================== naming rules per element kind
A13_KINDS = [  # kind, title, key words (longest first inside the list)
    ('VIEW_TEMPLATES', 'View templates', ['view templates', 'view template']),
    ('PARAMETERS', 'Parameters', ['shared parameters', 'shared parameter', 'project parameters', 'project parameter',
                                  'parameters', 'parameter']),
    ('TYPES', 'Family types', ['family types', 'family type', 'type names', 'type name', 'types', 'type']),
    ('FAMILIES', 'Families', ['loadable families', 'families', 'family']),
    ('SCHEDULES', 'Schedules', ['schedules', 'schedule']),
    ('SHEETS', 'Sheets', ['drawing sheets', 'sheet numbers', 'sheet number', 'sheets', 'sheet', 'drawings', 'drawing']),
    ('VIEWS', 'Views', ['views', 'view']),
    ('LEVELS', 'Levels', ['levels', 'level', 'storeys', 'storey']),
    ('GRIDS', 'Grids', ['grid lines', 'gridlines', 'grids', 'grid']),
    ('MATERIALS', 'Materials', ['materials', 'material']),
    ('WORKSETS', 'Worksets', ['worksets', 'workset']),
    ('FILTERS', 'View filters', ['view filters', 'view filter', 'filters', 'filter']),
    ('MODEL_FILES', 'Model files', ['model files', 'model file', 'file naming', 'file names', 'file name', 'files']),
]
A13_KIND_TITLE = dict([(k_[0], k_[1]) for k_ in A13_KINDS])
A13_KIND_ORDER = [k_[0] for k_ in A13_KINDS]
A13_FILLER = set(['naming', 'convention', 'conventions', 'name', 'names', 'format', 'standard', 'standards', 'revit', 'rule',
                  'rules', 'for', 'of', 'the', 'element', 'elements', 'nomenclature', 'syntax', 'structure'])
A13_PH_RE = re.compile(r'<[^<>]{1,40}>|\[[^\[\]]{1,40}\]|\{[^{}]{1,40}\}')
A13_EX_SPLIT = re.compile(r'(?i)(?:\(|\b)(?:e\.\s?g\.?|eg\.?|examples?|for example|such as|ex\.)\s*[:\-]?\s*')
A13_NUM_WORDS = set(['number', 'num', 'no', 'nr', 'seq', 'sequence', 'sequential', 'digits', 'digit', 'index', 'numeric'])
A13_CODE_WORDS = set(['code', 'abbreviation', 'abbr', 'acronym', 'initials'])


def a13_kind_of(text):
    """'Level naming convention' -> 'LEVELS'; None when the text does not name one element kind"""
    for part in re.split(r'\s*/\s*|\s*,\s*|\s+and\s+|\s*\(', _s(text)):   # 'Family / object' -> 'Family'   # noqa
        toks = [t_ for t_ in norm(part).split() if t_ not in A13_FILLER]  # noqa - norm from a09
        t = ' '.join(toks)
        if not t or len(toks) > 4:
            continue
        for kind, title, words in A13_KINDS:
            for w in words:
                if t == w:
                    return kind
    return None


def _a13_lit_regex(lit):
    out = ''.join([r'\s*' if c_ == ' ' else re.escape(c_) for c_ in lit])
    return re.sub(r'(?:\\s\*)+', r'\\s*', out)


def _a13_field_regex(name, stop):
    raw = name.strip()
    if re.match(r'^[nN#0]{1,6}$', raw):
        return r'\d{%d}' % len(raw)
    if re.match(r'^[xX]{1,6}$', raw):
        return r'[A-Z0-9]{%d}' % len(raw)
    toks = norm(raw).split()                                              # noqa
    if any([t_ in A13_NUM_WORDS for t_ in toks]):
        return r'\d+'
    if any([t_ in A13_CODE_WORDS for t_ in toks]):
        return r'[A-Za-z0-9]+'
    chars = 'A-Za-z0-9' + ''.join([c_ for c_ in " .,()+&/'%#:=_" if c_ != stop]) + ('' if stop == '-' else '-')
    return '[A-Za-z0-9][' + chars + ']*'


def _a13_shape_of(ex):
    out = []
    for tok in re.split(r'([_\-. ])', ex):
        if tok == '':
            continue
        if tok in '_-. ':
            out.append(re.escape(tok) if tok != ' ' else ' ')
        elif tok.isdigit():
            out.append(r'\d+')
        elif tok.isalpha():
            out.append('[A-Z]+' if tok.isupper() else '[A-Za-z]+')
        elif re.match(r'^[A-Za-z0-9]+$', tok):
            out.append('[A-Z0-9]+' if tok.upper() == tok else '[A-Za-z0-9]+')
        else:
            out.append(re.escape(tok))
    return ''.join(out)


def a13_compile_rule(pattern, examples):
    """pattern text + examples from the document -> rule dict.  basis 'pattern' (placeholders like <NN>, [Level],
    {Description} found) can be checked AND auto-corrected; basis 'example' (only examples given) is check only."""
    r = {'pattern': (pattern or '').strip(), 'examples': [e_ for e_ in examples if e_], 'regex': '', 'basis': '', 'prefix': '',
         'sep': '', 'case': '', 'no_space': False, 'problem': '', 'core': '', 'allowed': [], 'xref': False}
    text = r['pattern']
    low = text.lower()
    if not A13_PH_RE.search(text) and re.match(r'^\s*(as\s+)?(per|see|refer|in accordance with|according to)\b', low):
        r['xref'] = True                                  # 'Per E.64' = the format is written somewhere else
    if re.search(r'upper\s*case|capital letters|all caps|in capitals', low):
        r['case'] = 'UPPER'
    if re.search(r'no spaces|without spaces', low):
        r['no_space'] = True
    phs = list(A13_PH_RE.finditer(text))
    if phs:
        start = phs[0].start()
        m = re.search(r'(\S+)$', text[:start])
        if m:
            start = m.start()
        end = phs[-1].end()
        m2 = re.match(r'([A-Za-z0-9_\-.:]+)', text[end:])
        if m2 and not m2.group(1).endswith(('.', ':')):
            end += len(m2.group(1))
        core = text[start:end]
        ms = list(A13_PH_RE.finditer(core))
        parts, lits, pos = [], [], 0
        for i, m in enumerate(ms):
            lit = core[pos:m.start()]
            nxt = core[m.end():ms[i + 1].start()] if i + 1 < len(ms) else core[m.end():]
            stop = nxt.strip()[:1]
            if lit:
                parts.append(_a13_lit_regex(lit))
                lits.append(lit)
            parts.append('(' + _a13_field_regex(m.group(0)[1:-1], stop) + ')')
            pos = m.end()
        if core[pos:]:
            parts.append(_a13_lit_regex(core[pos:]))
            lits.append(core[pos:])
        r['regex'] = '^' + ''.join(parts) + '$'
        r['basis'] = 'pattern'
        r['core'] = core
        first = core[:ms[0].start()]
        if re.search(r'[A-Za-z0-9]', first):
            r['prefix'] = first
        seps = [c_ for l_ in lits for c_ in l_ if c_ in '_-.']
        if seps:
            r['sep'] = max(sorted(set(seps)), key=seps.count)
    elif r['examples']:
        shapes = []
        for ex in r['examples']:
            sh = _a13_shape_of(ex)
            if sh not in shapes:
                shapes.append(sh)
        r['regex'] = '^(?:' + '|'.join(shapes) + ')$'
        r['basis'] = 'example'
        seps = [c_ for e_ in r['examples'] for c_ in e_ if c_ in '_-.']
        if seps:
            r['sep'] = max(sorted(set(seps)), key=seps.count)
    if r['regex']:
        try:
            cre = re.compile(r['regex'])
            bad = [e_ for e_ in r['examples'] if not cre.match(e_)]
            if bad and r['basis'] == 'pattern':
                r['problem'] = 'the example "%s" does not fit the stated format "%s"' % (bad[0], r['core'])
        except Exception as ex:
            r['problem'] = 'the format could not be understood (%s)' % ex
            r['regex'] = ''
    else:
        r['problem'] = 'no format with placeholders and no example given - cannot be checked'
    if r['basis'] == 'example' and len(r['examples']) < 2 and not r['problem']:
        r['problem'] = ('the format is only referred to ("%s") and there is one example' % text if r['xref'] else
                        'only one example and no format with placeholders') + ' - not enough to check names'
    return r


def a13_split_pattern(rest):
    """'L<NN>_<Name> e.g. L01_First Floor, L02_Second Floor' -> (pattern text, [examples])"""
    parts = A13_EX_SPLIT.split(rest, 1)
    pat = parts[0].strip(' ;,-(')
    exs = []
    if len(parts) > 1:
        tail = parts[1].strip().rstrip(').')
        for e in re.split(r'\s*[;,]\s*|\s+or\s+|\s*/\s*', tail):
            e = e.strip().strip('"\'')
            if e and len(e) <= 80:
                exs.append(e)
    return pat, exs


def a13_examples_cell(cell):
    out = []
    for e in re.split(r'\s*[;,\n]\s*|\s+or\s+', cell or ''):
        e = e.strip().strip('"\'')
        if e and len(e) <= 80 and not A13_PH_RE.search(e):
            out.append(e)
    return out


A13_LINE_RE = re.compile(r'^\s*(?:[-*•\d.)]+\s*)?([A-Za-z][A-Za-z /&]{2,48}?)\s*[:=–—]\s*(.+)$')


def a13_extract_naming(d):
    """-> list of {'kind', 'pattern', 'examples', 'source'} found in one document (tables first, then lines)"""
    out = []
    for t in d['tables']:
        rows = t['rows']
        head_naming = 'naming' in norm(t.get('heading') or t.get('title') or '')          # noqa
        for hi, row in enumerate(rows[:2]):               # the header is the first (or second) row, with short cells
            hdr = [norm(c_) for c_ in row]                                # noqa
            if any([len(h_.split()) > 5 for h_ in hdr]):
                continue
            c_pat = [i_ for i_, h_ in enumerate(hdr) if (re.search(r'convention|naming|pattern|syntax|nomenclature', h_) or
                                                        (head_naming and re.search(r'^(name )?(format|structure|rule|rules)$', h_)))
                     and not re.search(r'example|sample', h_)]
            c_ex = [i_ for i_, h_ in enumerate(hdr) if re.search(r'example|sample|e g', h_)]
            if not c_pat:
                continue
            c_kind = [i_ for i_ in range(len(hdr)) if i_ not in c_pat and i_ not in c_ex]
            hits = []
            for r in rows[hi + 1:]:
                kind = None
                for i in c_kind:
                    if i < len(r) and a13_kind_of(r[i]):
                        kind = a13_kind_of(r[i])
                        break
                if kind is None:
                    continue
                pat = r[c_pat[0]] if c_pat[0] < len(r) else ''
                exs = a13_examples_cell(r[c_ex[0]]) if c_ex and c_ex[0] < len(r) else []
                p2, e2 = a13_split_pattern(pat)
                hits.append({'kind': kind, 'pattern': p2, 'examples': exs + [e_ for e_ in e2 if e_ not in exs],
                             'source': a13_src(d, t.get('where') or t.get('heading') or '')})
            if len(set([h_['kind'] for h_ in hits])) >= 2:    # a real naming table names several kinds of element
                out += hits
                break
    where = d.get('where') or []
    for i, line in enumerate(d['lines']):
        m = A13_LINE_RE.match(line)
        if not m:
            continue
        kind = a13_kind_of(m.group(1))
        if kind is None:
            continue
        rest = m.group(2)
        if not (A13_PH_RE.search(rest) or A13_EX_SPLIT.search(rest)):
            continue
        pat, exs = a13_split_pattern(rest)
        w = where[i] if i < len(where) else ''
        if not any([o_['kind'] == kind and norm(o_['pattern']) == norm(pat) for o_ in out]):        # noqa
            out.append({'kind': kind, 'pattern': pat, 'examples': exs, 'source': a13_src(d, w)})
    return out


def a13_suggest(name, rule, taken):
    """-> a corrected name that fits the rule, or None.  Only these edits, and only when the result fits the format:
    trim; add the format's fixed prefix (or fix its case); and - ONLY where the document says so in words -
    spaces -> the separator ('no spaces') and UPPER CASE ('upper case').  Never guesses from the examples, never
    swaps characters inside a name, never invents a missing part."""
    if not rule.get('regex') or rule.get('basis') != 'pattern' or rule.get('problem'):
        return None
    cre = re.compile(rule['regex'])
    base = re.sub(r'\s+', ' ', name.strip())
    cands = [base]
    if rule.get('no_space') and rule.get('sep'):
        cands.append(re.sub(r'\s*[ ]\s*', rule['sep'], base))
    if rule.get('case') == 'UPPER':
        cands += [c_.upper() for c_ in list(cands)]
    if rule.get('prefix'):
        pre = rule['prefix']
        more = []
        for c in cands:
            if not c.upper().startswith(pre.upper()):
                more.append(pre + c)
            elif not c.startswith(pre):
                more.append(pre + c[len(pre):])
        cands += more
    for c in cands:
        if c != name and cre.match(c) and c not in taken:
            return c
    return None


# ===================================================================== explicit lists (levels, view templates)
def _a13_num(s):
    m = re.search(r'[-+]?\d[\d,]*\.?\d*', s or '')
    if not m:
        return None
    try:
        return float(m.group(0).replace(',', ''))
    except Exception:
        return None


def a13_extract_levels(d, unit_hint):
    """level table (name | elevation) -> ([{'name', 'elev_mm', 'source'}], [review notes])"""
    out, notes = [], []
    num_cell = re.compile(r'^\s*[-+]?\d[\d,]*\.?\d*\s*(mm|m|cm)?\s*$', re.I)
    for t in d['tables']:
        for hi, row in enumerate(t['rows'][:2]):
            hdr = [norm(c_) for c_ in row]                                # noqa
            if any([len(h_.split()) > 5 for h_ in hdr]):
                continue
            c_el = [i_ for i_, h_ in enumerate(hdr) if re.search(r'\belevation\b|\bffl\b|\bssl\b|\bheight\b', h_)]
            c_nm = [i_ for i_, h_ in enumerate(hdr) if re.search(r'\blevel\b|\blevels\b|\bstorey\b|\bfloor\b', h_) and i_ not in c_el]
            if not c_el or not c_nm:
                continue
            body = [r_ for r_ in t['rows'][hi + 1:] if c_el[0] < len(r_) and r_[c_el[0]].strip()]
            if len(body) < 2 or len([r_ for r_ in body if num_cell.match(r_[c_el[0]])]) < len(body):
                continue                                  # every elevation cell must be a plain number
            raw_h = row[c_el[0]].lower()
            unit = 'mm' if re.search(r'\bmm\b|millimet', raw_h) else ('m' if re.search(r'\(m\)|\bm\b|\bmetres?\b|\bmeters?\b', raw_h) else '')
            src = a13_src(d, t.get('where') or t.get('heading') or '')
            for r in t['rows'][hi + 1:]:
                nm = r[c_nm[0]].strip() if c_nm[0] < len(r) else ''
                ev = r[c_el[0]].strip() if c_el[0] < len(r) else ''
                v = _a13_num(ev)
                if not nm or v is None:
                    continue
                u = unit
                if re.search(r'\d\s*mm\b', ev.lower()):
                    u = 'mm'
                elif re.search(r'\d\s*m\b', ev.lower()):
                    u = 'm'
                if not u:
                    u = unit_hint or ''
                if not u:
                    notes.append({'item': 'Level "%s" elevation %s' % (nm, ev), 'why': 'the unit (m or mm) is not stated',
                                  'source': src})
                    continue
                out.append({'name': nm, 'elev_mm': round(v * (1000.0 if u == 'm' else (10.0 if u == 'cm' else 1.0)), 1), 'source': src})
            if out:
                return out, notes
    return out, notes


def a13_extract_templates(d):
    """view templates named in a table ('View template' column) -> [{'name', 'scale', 'source'}]"""
    out = []
    for t in d['tables']:
        for hi, row in enumerate(t['rows'][:5]):
            hdr = [norm(c_) for c_ in row]                                # noqa
            c_nm = [i_ for i_, h_ in enumerate(hdr) if re.search(r'\bview template\b|\btemplate name\b|\bview templates\b', h_)]
            if not c_nm:
                continue
            c_sc = [i_ for i_, h_ in enumerate(hdr) if re.search(r'\bscale\b', h_)]
            for r in t['rows'][hi + 1:]:
                nm = r[c_nm[0]].strip() if c_nm[0] < len(r) else ''
                if not nm or A13_PH_RE.search(nm) or a13_kind_of(nm):
                    continue
                sc = r[c_sc[0]].strip() if c_sc and c_sc[0] < len(r) else ''
                m = re.search(r'1\s*[:\-]\s*(\d+)', sc) or re.search(r'1\s*[:\-]\s*(\d+)', nm)
                out.append({'name': nm, 'scale': int(m.group(1)) if m else None,
                            'source': a13_src(d, t.get('where') or t.get('heading') or '')})
            if out:
                return out
    return out


def a13_extract_worksets(d):
    """worksets listed by name: a line 'Worksets: A, B, C' or a table with a 'Workset' column -> [names]"""
    out = []
    for line in d['lines']:
        m = re.match(r'(?i)^\s*(?:[-*•]\s*)?worksets?(?: names?| list)?\s*[:–—]\s*(.+)$', line)
        if m and not A13_PH_RE.search(m.group(1)) and not A13_EX_SPLIT.search(m.group(1)):
            for w in re.split(r'\s*[;,]\s*', m.group(1)):
                w = w.strip().rstrip('.')
                if w and len(w) <= 60 and w not in out:
                    out.append(w)
    for t in d['tables']:
        for hi, row in enumerate(t['rows'][:4]):
            hdr = [norm(c_) for c_ in row]                                # noqa
            cw = [i_ for i_, h_ in enumerate(hdr) if h_ in ('workset', 'worksets', 'workset name')]
            if not cw:
                continue
            for r in t['rows'][hi + 1:]:
                w = r[cw[0]].strip() if cw[0] < len(r) else ''
                if w and not A13_PH_RE.search(w) and w not in out:
                    out.append(w)
            break
    return out


# ===================================================================== the project standards
A13_NEED = ['project_name', 'project_number', 'client']


def a13_analyse(ppt, bep, extra):
    """ppt / bep / extra = file paths ('' = not imported).  -> (req from the A09 analysis, docs, standards dict)"""
    inputs = []
    if bep:
        inputs.append(('BEP', bep))
    if ppt:
        inputs.append(('PPT', ppt))
    if not inputs:
        raise Exception('Import the PPT and the BEP first (at least one of them).')
    missing = [p_ for t_, p_ in inputs if not os.path.isfile(p_)]
    if len(missing) == len(inputs):
        raise Exception('File not found: ' + ' ; '.join(missing) + '  - pick the PPT / BEP again.')
    loaded = {}
    for typ, p in list(inputs):                           # a material table inside the PPT / BEP is a register too
        if not os.path.isfile(p):
            continue
        d = load_document(_better_copy(p))                # noqa
        loaded[typ] = d
        if not d['error'] and any([find_table(t_['rows'], 'materials')[0] for t_ in d['tables']]) and \
                not any([i_[0] == 'MATERIALS' for i_ in inputs]):                                # noqa
            inputs.append(('MATERIALS', p))
    if extra and os.path.isfile(extra):
        de = load_document(_better_copy(extra))           # noqa
        guess = classify(de) if not de['error'] else 'OTHER'                                     # noqa
        inputs = [i_ for i_ in inputs if not (i_[0] == guess and guess == 'MATERIALS')]
        inputs.append((guess if guess not in ('OTHER', 'BEP', 'EIR') else 'MATERIALS' if
                       any([find_table(t_['rows'], 'materials')[0] for t_ in de['tables']]) else 'AIR', extra))   # noqa
    req, docs = analyse(inputs)                           # noqa
    req['issues'] = [i_ for i_ in req['issues'] if 'was imported as' not in i_['detail']]
    std = a13_standards(req, docs)
    return req, docs, std


def a13_standards(req, docs):
    std = {'project': [], 'naming': [], 'levels': [], 'templates': [], 'review': [], 'documents': [],
           'materials_rule_stated': False}
    seen_docs = set()
    for d in docs:
        if d['name'] in seen_docs and d['type'] == 'MATERIALS':
            continue
        seen_docs.add(d['name'])
        std['documents'].append({'type': TYPE_LABEL.get(d['type'], d['type']), 'name': d['name'], 'read': d['method'] or '-',   # noqa
                                 'lines': len(d['lines']), 'tables': len(d['tables']), 'error': d['error']})
        if d['error']:
            std['review'].append({'item': d['name'], 'why': 'could not be read: ' + d['error'], 'source': d['name']})
    main = [d_ for d_ in docs if d_['type'] in ('BEP', 'PPT') and not d_['error']]
    # ---- project information: PPT and BEP must agree
    for k, title in [(f_[0], FACT_TITLE.get(f_[0], f_[0])) for f_ in FACT_LABELS]:                # noqa
        vals = [v_ for v_ in req['facts_all'].get(k, []) if v_['type'] in ('BEP', 'PPT')]
        if not vals:
            if k in A13_NEED:
                why = 'not found in the PPT or the BEP'
                if k == 'project_name':                   # a title slide is not a labelled project name: quote it, do not use it
                    for d in main:
                        if d['type'] == 'PPT' and d.get('where'):
                            first = [l_ for i_, l_ in enumerate(d['lines']) if d['where'][i_] == 'slide 1'][:4]
                            if first:
                                why = ('no line says "Project name: ...". Slide 1 of the presentation reads: ' +
                                       ' / '.join(['"%s"' % l_[:70] for l_ in first]) +
                                       ' - confirm which of these is the project name (not set in the model)')
                if k == 'project_number' and req['facts_all'].get('project_code'):
                    why = 'the documents give a project code (%s) but no project number - Project Number is not set' % \
                        req['facts_all']['project_code'][0]['value']
                std['review'].append({'item': title, 'why': why, 'source': ''})
            continue
        distinct = {}
        for v in vals:
            distinct.setdefault(_unit_key(v['value']) if k == 'units' else norm_spell(v['value']), []).append(v)   # noqa
        status = 'OK' if len(distinct) == 1 else 'CONFLICT'
        row = {'key': k, 'title': title, 'value': vals[0]['value'] if status == 'OK' else '', 'status': status,
               'sources': '; '.join(['"%s" - %s' % (v_['value'], v_['doc']) for v_ in vals])}
        std['project'].append(row)
        if status == 'CONFLICT':
            std['review'].append({'item': title, 'why': 'the PPT and the BEP give different values: ' + row['sources'],
                                  'source': ', '.join(sorted(set([v_['doc'] for v_ in vals])))})
    # ---- naming rules per element kind
    found = {}
    for d in main:
        for n in a13_extract_naming(d):
            found.setdefault(n['kind'], []).append(n)
    for kind in A13_KIND_ORDER:
        lst = found.get(kind, [])
        if not lst:
            continue
        groups = {}
        for n in lst:
            groups.setdefault(re.sub(r'\s+', '', n['pattern']).lower(), []).append(n)
        if len(groups) > 1 and len(set([n_['source'].split(' (')[0] for n_ in lst])) > 1:
            std['naming'].append({'kind': kind, 'title': A13_KIND_TITLE[kind], 'status': 'CONFLICT', 'rule': None,
                                  'pattern': ' | '.join(['"%s" - %s' % (n_['pattern'], n_['source']) for n_ in lst]),
                                  'source': '; '.join(sorted(set([n_['source'] for n_ in lst])))})
            std['review'].append({'item': A13_KIND_TITLE[kind] + ' naming', 'why': 'the documents give different formats: ' +
                                  ' | '.join(['"%s" (%s)' % (n_['pattern'], n_['source']) for n_ in lst]),
                                  'source': '; '.join(sorted(set([n_['source'] for n_ in lst])))})
            continue
        n0 = lst[0]
        exs = []
        for n in lst:
            for e in n['examples']:
                if e not in exs:
                    exs.append(e)
        rule = a13_compile_rule(n0['pattern'], exs)
        if kind == 'SHEETS' and rule['basis'] != 'pattern' and req['naming'].get('fields'):
            continue                                      # 'Container ID per D.47': the container naming below covers sheets
        if kind == 'WORKSETS':
            wpat = []
            for d in main:
                for w in extract_naming(d).get('workset_patterns') or []:                         # noqa
                    if w not in wpat:
                        wpat.append(w)
            if rule['basis'] != 'pattern' and wpat:       # 'Per E.64' -> the format row of the workset table
                rule = a13_compile_rule(wpat[0], exs)
                n0 = dict(n0)
                n0['pattern'] = wpat[0]
        status = 'REVIEW' if rule['problem'] else ('OK' if rule['basis'] == 'pattern' else 'CHECK ONLY')
        std['naming'].append({'kind': kind, 'title': A13_KIND_TITLE[kind], 'status': status, 'rule': rule,
                              'pattern': n0['pattern'], 'source': '; '.join(sorted(set([n_['source'] for n_ in lst])))})
        if rule['problem']:
            std['review'].append({'item': A13_KIND_TITLE[kind] + ' naming', 'why': rule['problem'], 'source': n0['source']})
    have = set([n_['kind'] for n_ in std['naming']])
    for kind in ('LEVELS', 'GRIDS', 'VIEWS', 'SHEETS', 'FAMILIES', 'TYPES', 'MATERIALS', 'PARAMETERS', 'SCHEDULES'):
        if kind not in have and not (kind == 'SHEETS' and req['naming'].get('fields')):
            std['review'].append({'item': A13_KIND_TITLE[kind] + ' naming', 'why': 'no naming format found in the PPT or the BEP '
                                  '- these names are left as they are', 'source': ''})
    # ---- explicit lists
    unit_hint = ''
    for p in std['project']:
        if p['key'] == 'units' and p['status'] == 'OK':
            unit_hint = _unit_key(p['value']) or ''                       # noqa
    per_doc = []
    for d in main:
        lv, notes = a13_extract_levels(d, unit_hint if unit_hint in ('m', 'mm', 'cm') else '')
        std['review'] += notes
        if lv:
            per_doc.append(lv)
        if not std['templates']:
            std['templates'] = a13_extract_templates(d)
    if per_doc:
        std['levels'] = per_doc[0]
        if len(per_doc) > 1:
            a = dict([(l_['elev_mm'], l_['name']) for l_ in per_doc[0]])
            for l in per_doc[1]:
                if l['elev_mm'] in a and norm(a[l['elev_mm']]) != norm(l['name']):                # noqa
                    std['review'].append({'item': 'Level at %s mm' % l['elev_mm'], 'why': 'named "%s" in one document and "%s" in '
                                          'the other' % (a[l['elev_mm']], l['name']), 'source': l['source']})
                    std['levels'] = [x_ for x_ in std['levels'] if x_['elev_mm'] != l['elev_mm']]
    if not req.get('worksets'):
        ws = []
        for d in main:
            for w in a13_extract_worksets(d):
                if w not in ws:
                    ws.append(w)
        req['worksets'] = ws
    for n in std['naming']:                               # worksets the documents list by name are right as they are
        if n['kind'] == 'WORKSETS' and n['rule']:
            n['rule']['allowed'] = list(req.get('worksets') or [])
    # ---- browser organisation: Revit has no script access to it -> quoted for the manual list
    std['browser'] = None
    for d in main:
        where = d.get('where') or []
        for i, line in enumerate(d['lines']):
            if re.search(r'(?i)browser\s+organi[sz]ation|project browser', line) and len(line) > 30 and not std['browser']:
                std['browser'] = {'text': line, 'source': a13_src(d, where[i] if i < len(where) else '')}
    # ---- materials: only a naming rule that the documents state is used
    for d in docs:
        if extract_naming(d).get('material_rule'):                        # noqa
            std['materials_rule_stated'] = True
    mrule = [n_ for n_ in std['naming'] if n_['kind'] == 'MATERIALS' and n_['status'] == 'OK' and n_['rule']]
    if mrule:                                             # the material format of the naming table, e.g. <Code>_<Description>
        core = re.sub(r'[\[{]', '<', re.sub(r'[\]}]', '>', mrule[0]['rule']['core']))
        phs = re.findall(r'<[^<>]+>', core)
        if len(phs) == 2 and len([p_ for p_ in phs if 'code' in p_.lower()]) == 1:
            req['materials']['rule'] = core
            std['materials_rule_stated'] = True
        elif req['materials']['register']:
            std['review'].append({'item': 'Materials naming', 'why': 'the format "%s" cannot be filled from a register of code + name'
                                  % mrule[0]['rule']['core'], 'source': mrule[0]['source']})
    if not std['materials_rule_stated']:
        req['materials']['rule'] = '<Name>'               # name exactly as the register writes it
    if not req['materials']['register']:
        std['review'].append({'item': 'Materials', 'why': 'no material table (code + name) found in the PPT or the BEP - '
                              'import the material register as the extra document', 'source': ''})
    for i in req['issues']:
        if i['severity'] == 'HIGH' and i['area'] not in ('Consistency',):
            std['review'].append({'item': i['area'], 'why': i['detail'], 'source': i.get('source', '')})
    return std


def a13_std_text(req, std):
    """short text of what was understood from the documents"""
    out = ['DOCUMENTS']
    for d in std['documents']:
        out.append('  %-28s %s  (%d lines, %d tables%s)' % (d['type'], d['name'], d['lines'], d['tables'],
                                                            (', !! ' + d['error']) if d['error'] else ''))
    out += ['', 'PROJECT INFORMATION']
    for p in std['project']:
        out.append('  %-22s %s' % (p['title'], p['value'] if p['status'] == 'OK' else 'CONFLICT - ' + p['sources']))
    if not std['project']:
        out.append('  nothing found')
    out += ['', 'NAMING RULES']
    for n in std['naming']:
        out.append('  %-15s %-10s %s' % (n['title'], n['status'], n['pattern'][:90]))
    if req['naming'].get('fields'):
        out.append('  %-15s %-10s %s' % ('Sheet numbers', 'OK', (req['naming'].get('example') or '') + '  (' +
                                         req['naming'].get('sep', '-').join(['<%s>' % f_ for f_ in req['naming']['fields']]) + ')'))
    if not std['naming'] and not req['naming'].get('fields'):
        out.append('  none found')
    out += ['', 'LISTS', '  levels: %d   view templates: %d   materials: %d   parameters: %d   worksets: %d' % (
        len(std['levels']), len(std['templates']), len(req['materials']['register']),
        len(req['parameters']) + len(req['project_parameters']), len(req.get('worksets') or []))]
    out += ['', 'REVIEW NEEDED (%d) - not applied until the documents are clear' % len(std['review'])]
    for r in std['review'][:14]:
        out.append('  - %s: %s' % (r['item'], r['why'][:150]))
    if len(std['review']) > 14:
        out.append('  ... %d more in the standards file' % (len(std['review']) - 14))
    return out


def a13_standards_sheets(req, std):
    """sheets for write_xlsx: the generated project standards"""
    sh = []
    sh.append(('Documents', ['Type', 'File', 'Read with', 'Lines', 'Tables', 'Problem'],
               [[d_['type'], d_['name'], d_['read'], d_['lines'], d_['tables'], d_['error']] for d_ in std['documents']],
               [30, 46, 22, 8, 8, 50]))
    sh.append(('Project information', ['Item', 'Value used', 'Status', 'Found in'],
               [[p_['title'], p_['value'], p_['status'], p_['sources']] for p_ in std['project']], [24, 40, 12, 90]))
    rows = []
    for n in std['naming']:
        r = n['rule'] or {}
        rows.append([n['title'], n['pattern'], ', '.join(r.get('examples', [])), n['status'],
                     {'pattern': 'check + auto-correct', 'example': 'check only (from the examples)'}.get(r.get('basis'), 'not applied'),
                     r.get('problem', ''), n['source']])
    if req['naming'].get('fields'):
        rows.append(['Sheet numbers / containers', req['naming'].get('sep', '-').join(['<%s>' % f_ for f_ in req['naming']['fields']]),
                     req['naming'].get('example') or '', 'OK', 'check', '', req['naming'].get('source', '')])
    sh.append(('Naming rules', ['Element', 'Format in the document', 'Examples', 'Status', 'Used for', 'Problem', 'Found in'],
               rows, [20, 46, 40, 12, 26, 44, 44]))
    sh.append(('Levels', ['Level name', 'Elevation mm', 'Found in'],
               [[l_['name'], l_['elev_mm'], l_['source']] for l_ in std['levels']], [34, 14, 50]))
    sh.append(('View templates', ['View template', 'Scale 1:', 'Found in'],
               [[t_['name'], t_['scale'] or '', t_['source']] for t_ in std['templates']], [44, 10, 50]))
    sh.append(('Materials', ['Code', 'Name', 'Class', 'Description', 'Manufacturer', 'Product', 'Approved', 'Found in'],
               [[m_['code'], m_['name'], m_['category'], m_['description'], m_['manufacturer'], m_['product'],
                 'YES' if m_['approved'] else 'NO', m_.get('source', '')] for m_ in req['materials']['register']],
               [14, 34, 18, 40, 22, 22, 10, 30]))
    sh.append(('Parameters', ['Parameter', 'Category', 'Data type', 'Instance / Type', 'Group', 'Found in'],
               [[p_['name'], 'Project Information', 'Text', 'Instance', 'BEP', 'BEP'] for p_ in req['project_parameters']] +
               [[p_['name'], p_['category'], p_['datatype'], p_['binding'], p_['group'],
                 ', '.join(sorted(set([s_['doc'] for s_ in p_['sources']])))] for p_ in req['parameters']], [34, 26, 14, 16, 10, 40]))
    sh.append(('Worksets', ['Workset'], [[w_] for w_ in (req.get('worksets') or [])], [44]))
    sh.append(('Review needed', ['Item', 'Why it was not applied', 'Found in'],
               [[r_['item'], r_['why'], r_['source']] for r_ in std['review']], [30, 110, 44]))
    return sh


# =====================================================================
#  A13  BIM STANDARDS FROM PPT + BEP - Part 2: the Revit model
#  Every step has a CHECK side (run = False: compares the model with the project standards, changes nothing) and a
#  FIX side (run = True).  Each change is written to the change log (old -> new + where the rule comes from).
#  Findings: [area, item, status, detail, fix, source]   status PASS / FAIL / REVIEW / INFO,  fix AUTO / MANUAL / ''
# =====================================================================
A13_LOG = []
A13_RENAMABLE = ('LEVELS', 'GRIDS', 'VIEWS', 'VIEW_TEMPLATES', 'SCHEDULES', 'MATERIALS', 'FAMILIES', 'TYPES', 'FILTERS', 'WORKSETS')


def a13_change(action, kind, eid, old, new, source=''):
    A13_LOG.append([datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), action, kind, _s(eid), _s(old), _s(new), _s(source)])   # noqa


def a13_res_reset():
    RES.clear()                                           # noqa - A09 result store (material_step / SharedParams write to it)
    RES.update({'issues': [], 'manual': [], 'qc': [], 'steps': [], 'summary': [], 'sheets': [], 'materials': []})   # noqa


class A13Tx(object):
    """one named Transaction (only when run); an error rolls this step back and is reported, the next step still runs"""
    def __init__(self, doc, name, run, findings):
        self.doc, self.name, self.run, self.t, self.f = doc, name, run, None, findings

    def __enter__(self):
        self.n = len(A13_LOG)
        if self.run:
            from Autodesk.Revit.DB import Transaction
            self.t = Transaction(self.doc, 'A13 ' + self.name)
            self.t.Start()
        return self

    def __exit__(self, et, ev, tb):
        if self.t is not None:
            try:
                if et is None:
                    self.t.Commit()
                else:
                    self.t.RollBack()
            except Exception:
                pass
        if et is not None:
            del A13_LOG[self.n:]                          # the step was undone: its changes do not go into the change log
            log('A13 step %s failed: %s' % (self.name, ev))                                       # noqa
            log(''.join(traceback.format_exception(et, ev, tb))[-1500:])                          # noqa
            self.f.append([self.name, 'step', 'FAIL', 'the step failed and was undone: %s' % ev, 'MANUAL', ''])
            return True
        return False


def _a13_id(e):
    try:
        i = e.Id
        return i.IntegerValue if hasattr(i, 'IntegerValue') else i.Value
    except Exception:
        return ''


def _a13_model_cat(cat):
    from Autodesk.Revit.DB import CategoryType
    if cat is None:
        return False
    try:
        return cat.CategoryType == CategoryType.Model or int(cat.CategoryType) == int(CategoryType.Model)
    except Exception:
        return False


def a13_items(doc, kind):
    """named things of one kind in the model -> [{'el', 'id', 'name'}]"""
    from Autodesk.Revit.DB import (FilteredElementCollector, Level, Grid, View, ViewSchedule, ViewSheet, Material, Family,
                                   FamilySymbol, ParameterFilterElement, FilteredWorksetCollector, WorksetKind)
    out = []

    def add(e, name=None):
        nm = name if name is not None else Element_name(e)                                         # noqa
        if nm:
            out.append({'el': e, 'id': _a13_id(e), 'name': nm})

    view_types = ('ViewPlan', 'ViewSection', 'View3D', 'ViewDrafting')
    if kind == 'LEVELS':
        for e in FilteredElementCollector(doc).OfClass(Level):
            add(e)
    elif kind == 'GRIDS':
        for e in FilteredElementCollector(doc).OfClass(Grid):
            add(e)
    elif kind in ('VIEWS', 'VIEW_TEMPLATES'):
        for v in FilteredElementCollector(doc).OfClass(View):
            tn = v.GetType().Name
            if kind == 'VIEWS':
                if v.IsTemplate or tn not in view_types or v.Name.startswith('{'):
                    continue
            elif not v.IsTemplate or tn not in view_types + ('ViewSchedule',):
                continue
            add(v, v.Name)
    elif kind == 'SCHEDULES':
        for v in FilteredElementCollector(doc).OfClass(ViewSchedule):
            try:
                if v.IsTemplate or v.IsTitleblockRevisionSchedule or v.Name.startswith('<'):
                    continue
            except Exception:
                pass
            add(v, v.Name)
    elif kind == 'SHEETS':
        for s in FilteredElementCollector(doc).OfClass(ViewSheet):
            if not s.IsPlaceholder:
                add(s, s.SheetNumber)
    elif kind == 'MATERIALS':
        for m in FilteredElementCollector(doc).OfClass(Material):
            add(m, m.Name)
    elif kind == 'FAMILIES':                              # loadable model families only (no tags, symbols, title blocks)
        for f in FilteredElementCollector(doc).OfClass(Family):
            try:
                if not f.IsEditable or f.IsInPlace or not _a13_model_cat(f.FamilyCategory):
                    continue
            except Exception:
                continue
            add(f, f.Name)
    elif kind == 'TYPES':
        for s in FilteredElementCollector(doc).OfClass(FamilySymbol):
            try:
                if not s.Family.IsEditable or s.Family.IsInPlace or not _a13_model_cat(s.Family.FamilyCategory):
                    continue
            except Exception:
                continue
            add(s)
    elif kind == 'FILTERS':
        for f in FilteredElementCollector(doc).OfClass(ParameterFilterElement):
            add(f, f.Name)
    elif kind == 'WORKSETS':
        if doc.IsWorkshared:
            for w in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset):
                out.append({'el': w, 'id': w.Id.IntegerValue, 'name': w.Name})
    elif kind == 'PARAMETERS':
        it = doc.ParameterBindings.ForwardIterator()
        it.Reset()
        while it.MoveNext():
            try:
                out.append({'el': None, 'id': '', 'name': it.Key.Name})
            except Exception:
                pass
    return out


def a13_rename(doc, kind, it, new):
    if kind == 'WORKSETS':
        from Autodesk.Revit.DB import WorksetTable
        WorksetTable.RenameWorkset(doc, it['el'].Id, new)
    else:
        it['el'].Name = new


# --------------------------------------------------------------------- naming
def a13_step_naming(doc, req, std, run, F):
    plan = []                                             # (kind, item, new name, source)
    # 1 the level list of the documents (exact names by elevation)
    done_levels = set()
    if std['levels']:
        levels = a13_items(doc, 'LEVELS')
        taken = set([l_['name'] for l_ in levels])
        byel = {}
        for l in levels:
            byel[round(l['el'].Elevation * 304.8, 0)] = l
        seen = set()
        for dl in std['levels']:
            ml = byel.get(round(dl['elev_mm'], 0))
            if ml is None:
                F.append(['Levels', dl['name'], 'FAIL', 'level at %s mm is in the documents but not in the model' % dl['elev_mm'],
                          'MANUAL', dl['source']])
                continue
            seen.add(ml['id'])
            done_levels.add(ml['id'])
            if ml['name'] == dl['name']:
                F.append(['Levels', dl['name'], 'PASS', 'at %s mm' % dl['elev_mm'], '', dl['source']])
            elif dl['name'] in taken:
                F.append(['Levels', ml['name'], 'FAIL', 'should be "%s" (at %s mm) but another level already has that name'
                          % (dl['name'], dl['elev_mm']), 'MANUAL', dl['source']])
            else:
                F.append(['Levels', ml['name'], 'FAIL', 'rename to "%s" (level at %s mm)' % (dl['name'], dl['elev_mm']), 'AUTO', dl['source']])
                plan.append(('LEVELS', ml, dl['name'], dl['source']))
                taken.add(dl['name'])
        for l in levels:
            if l['id'] not in seen:
                F.append(['Levels', l['name'], 'REVIEW', 'level at %.0f mm is not in the level list of the documents'
                          % (l['el'].Elevation * 304.8), 'MANUAL', std['levels'][0]['source']])
    # 2 naming formats per element kind
    for n in std['naming']:
        kind, rule = n['kind'], n['rule']
        if kind == 'MODEL_FILES':
            continue
        if n['status'] in ('CONFLICT', 'REVIEW') or not rule or not rule.get('regex'):
            F.append([n['title'] + ' names', 'format', 'REVIEW', 'not checked - ' + (
                'the PPT and the BEP disagree' if n['status'] == 'CONFLICT' else (rule or {}).get('problem', 'no usable format')),
                'MANUAL', n['source']])
            continue
        if kind == 'SHEETS' and req['naming'].get('fields'):
            continue                                      # sheet numbers: the container naming check below is stricter
        if kind == 'MATERIALS' and req['materials']['register']:
            continue                                      # materials: named from the register by the materials step
        items = a13_items(doc, kind)
        if kind == 'WORKSETS' and not doc.IsWorkshared:
            continue
        cre = re.compile(rule['regex'])
        taken = set([i_['name'] for i_ in items])
        allowed = set([a_.lower() for a_ in rule.get('allowed') or []])
        ok = 0
        for it in items:
            if kind == 'LEVELS' and it['id'] in done_levels:
                continue
            if cre.match(it['name']) or it['name'].lower() in allowed:
                ok += 1
                continue
            sug = a13_suggest(it['name'], rule, taken) if kind in A13_RENAMABLE else None
            if sug:
                taken.add(sug)
                plan.append((kind, it, sug, n['source']))
                F.append([n['title'] + ' names', it['name'], 'FAIL', 'rename to "%s"' % sug, 'AUTO', n['source']])
            else:
                why = 'does not fit "%s"' % (rule.get('core') or n['pattern'])
                if rule.get('basis') == 'example':
                    why += ' (format read from the examples only - check by eye)'
                elif kind not in A13_RENAMABLE:
                    why += ' (Revit cannot rename this)'
                else:
                    why += ' - a part of the name is missing, it cannot be made up'
                F.append([n['title'] + ' names', it['name'], 'FAIL', why, 'MANUAL', n['source']])
        F.append([n['title'] + ' names', 'summary', 'PASS' if ok == len(items) else 'INFO',
                  '%d of %d follow "%s"' % (ok, len(items), rule.get('core') or n['pattern']), '', n['source']])
    # 3 sheet numbers against the container naming of the BEP (A09 rule)
    if req['naming'].get('fields'):
        sheets = a13_items(doc, 'SHEETS')
        bad = 0
        for s in sheets:
            okn, probs = check_name(s['name'], req['naming'])                                       # noqa
            if not okn:
                bad += 1
                F.append(['Sheet numbers', s['name'], 'FAIL', '; '.join(probs[:2]), 'MANUAL', req['naming'].get('source', '')])
        F.append(['Sheet numbers', 'summary', 'PASS' if not bad else 'INFO', '%d of %d follow the container naming'
                  % (len(sheets) - bad, len(sheets)), '', req['naming'].get('source', '')])
    # apply
    if run and plan:
        kinds = []
        for p in plan:
            if p[0] not in kinds:
                kinds.append(p[0])
        for kind in kinds:
            with A13Tx(doc, 'naming ' + A13_KIND_TITLE[kind], run, F):                             # noqa
                for k, it, new, src in plan:
                    if k != kind:
                        continue
                    try:
                        a13_rename(doc, kind, it, new)
                        a13_change('RENAME', A13_KIND_TITLE[kind], it['id'], it['name'], new, src)  # noqa
                    except Exception as ex:
                        F.append([A13_KIND_TITLE[kind] + ' names', it['name'], 'FAIL', 'could not be renamed to "%s": %s'   # noqa
                                  % (new, (str(ex).splitlines() or ['?'])[0][:120]), 'MANUAL', src])
    return len(plan)


# --------------------------------------------------------------------- project information, units, parameters
def a13_step_project(doc, req, std, sp, run, F):
    from Autodesk.Revit.DB import BuiltInParameter, FormatOptions, UnitTypeId, SpecTypeId
    pi = doc.ProjectInformation
    pairs = {'project_name': ('Project Name', BuiltInParameter.PROJECT_NAME), 'project_number': ('Project Number', BuiltInParameter.PROJECT_NUMBER),
             'client': ('Client Name', BuiltInParameter.CLIENT_NAME), 'address': ('Project Address', BuiltInParameter.PROJECT_ADDRESS),
             'building_name': ('Building Name', BuiltInParameter.PROJECT_BUILDING_NAME),
             'lead_appointed_party': ('Organization Name', BuiltInParameter.PROJECT_ORGANIZATION_NAME),
             'stage': ('Project Status', BuiltInParameter.PROJECT_STATUS)}
    todo = []
    for p in std['project']:
        if p['status'] != 'OK':
            if p['key'] in pairs:
                F.append(['Project information', pairs[p['key']][0], 'REVIEW', 'not set - the PPT and the BEP disagree: ' + p['sources'],
                          'MANUAL', p['sources']])
            continue
        if p['key'] == 'units':
            uk = _unit_key(p['value'])                                                             # noqa
            target = {'mm': UnitTypeId.Millimeters, 'cm': UnitTypeId.Centimeters, 'm': UnitTypeId.Meters,
                      'ft': UnitTypeId.FeetFractionalInches}.get(uk)
            if target is None:
                F.append(['Project settings', 'Length units', 'REVIEW', 'units "%s" not understood' % p['value'], 'MANUAL', p['sources']])
                continue
            cur = doc.GetUnits().GetFormatOptions(SpecTypeId.Length).GetUnitTypeId()
            if cur.TypeId == target.TypeId:
                F.append(['Project settings', 'Length units', 'PASS', uk, '', p['sources']])
            else:
                F.append(['Project settings', 'Length units', 'FAIL', 'model is not in %s' % uk, 'AUTO', p['sources']])
                todo.append(('units', uk, target, p['sources']))
            continue
        if p['key'] not in pairs:
            continue
        title, bip = pairs[p['key']]
        par = pi.get_Parameter(bip)
        have = _pval(par)                                                                          # noqa
        if have == p['value']:
            F.append(['Project information', title, 'PASS', have, '', p['sources']])
        else:
            F.append(['Project information', title, 'FAIL', 'model "%s" - documents "%s"' % (have, p['value']), 'AUTO', p['sources']])
            todo.append(('info', title, par, p['value'], have, p['sources']))
    pcat = [_find_cat(doc, _cats_by_name(doc), 'Project Information')]                              # noqa
    newp = []
    if not run:
        for pp in req['project_parameters']:
            st = sp.bind('BEP', pp['name'], 'Text', pcat, 'Instance', 'From the BEP')
            if st == 'TO CREATE':
                F.append(['BIM parameters', pp['name'], 'FAIL', 'project parameter missing', 'AUTO', 'BEP'])
            elif st == 'EXISTS':
                F.append(['BIM parameters', pp['name'], 'PASS', 'in the project', '', 'BEP'])
            else:
                F.append(['BIM parameters', pp['name'], 'REVIEW', 'project parameter: ' + st.lower(), 'MANUAL', 'BEP'])
    else:
        newp = list(req['project_parameters'])
    if run and todo:
        with A13Tx(doc, 'project information', run, F):
            for t in todo:
                if t[0] == 'info':
                    if _pset(t[2], t[3]):                                                          # noqa
                        a13_change('SET', 'Project information', '', t[1] + ' = ' + t[4], t[1] + ' = ' + t[3], t[5])
                else:
                    units = doc.GetUnits()
                    units.SetFormatOptions(SpecTypeId.Length, FormatOptions(t[2]))
                    if t[1] in ('mm', 'cm', 'm'):
                        units.SetFormatOptions(SpecTypeId.Area, FormatOptions(UnitTypeId.SquareMeters))
                    doc.SetUnits(units)
                    a13_change('SET', 'Project settings', '', 'length units', t[1], t[3])
    if run and newp:
        with A13Tx(doc, 'project parameters', run, F):
            for pp in req['project_parameters']:
                st = sp.bind('BEP', pp['name'], 'Text', pcat, 'Instance', 'From the BEP')
                if st == 'CREATED':
                    a13_change('CREATE', 'Project parameter', '', '', pp['name'], 'BEP')
            doc.Regenerate()
            for pp in req['project_parameters']:
                if pp.get('value'):
                    par = pi.LookupParameter(pp['name'])
                    old = _pval(par)                                                               # noqa
                    if par is not None and old != pp['value'] and _pset(par, pp['value']):          # noqa
                        a13_change('SET', 'Project parameter', '', pp['name'] + ' = ' + old, pp['name'] + ' = ' + pp['value'], 'BEP')


def a13_step_parameters(doc, req, std, sp, run, F):
    cats = _cats_by_name(doc)                                                                      # noqa
    byname = {}
    for p in req['parameters']:
        src = ', '.join(sorted(set([s_['doc'] for s_ in p['sources']])))
        if not p['category']:
            F.append(['BIM parameters', p['name'], 'REVIEW', 'the documents do not say which element category it belongs to',
                      'MANUAL', src])
            continue
        if p.get('builtin'):
            F.append(['BIM parameters', p['name'], 'PASS', 'Revit built-in parameter "%s"' % p['builtin'], '', src])
            continue
        c = _find_cat(doc, cats, p['category'])                                                    # noqa
        if c is None:
            F.append(['BIM parameters', p['name'], 'REVIEW', '"%s" is not a Revit category' % p['category'], 'MANUAL', src])
            continue
        byname.setdefault(p['name'], []).append((p, c, src))
    with A13Tx(doc, 'BIM parameters', run, F):
        for name in sorted(byname):
            lst = byname[name]
            p0 = lst[0][0]
            st = sp.bind(p0['group'] if p0['group'] in ('AIR', 'FM') else 'BEP', name, p0['datatype'], [x_[1] for x_ in lst],
                         p0['binding'], p0.get('description', ''))
            cs = ', '.join(sorted(set([x_[0]['category'] for x_ in lst])))
            if st in ('EXISTS',):
                F.append(['BIM parameters', name, 'PASS', cs, '', lst[0][2]])
            elif st == 'TO CREATE' or st.startswith('ADD '):
                F.append(['BIM parameters', name, 'FAIL', ('missing on some of: ' if st.startswith('ADD ') else 'missing - for: ') + cs,
                          'AUTO', lst[0][2]])
            elif st in ('CREATED', 'CATEGORIES ADDED'):
                a13_change('CREATE' if st == 'CREATED' else 'ADD CATEGORY', 'Shared parameter', '', '', '%s (%s, %s) on %s'
                           % (name, p0['datatype'], p0['binding'], cs), lst[0][2])
            else:
                F.append(['BIM parameters', name, 'REVIEW', st.lower(), 'MANUAL', lst[0][2]])


# --------------------------------------------------------------------- materials
def a13_step_materials(doc, req, std, run, F):
    reg = req['materials']['register']
    if not reg:
        F.append(['Materials', 'register', 'REVIEW', 'no material table in the documents - materials not checked', 'MANUAL', ''])
        return
    a13_res_reset()
    src = reg[0].get('source', '')
    with A13Tx(doc, 'materials', run, F):
        material_step(doc, req, {'mat_mode': 'FIX', 'mat_scope': 'USED'}, run)                      # noqa
    for nm, code, status, rname, action in RES['materials']:                                       # noqa
        if status == 'OK':
            F.append(['Materials', nm, 'PASS', code, '', src])
        elif status in ('NAME MISMATCH', 'DATA MISSING', 'NO CODE'):
            if run:
                a13_change('UPDATE', 'Material', '', nm, action.replace('FIXED: ', ''), src)
            else:
                F.append(['Materials', nm, 'FAIL', action.replace('FIX: ', ''), 'AUTO', src])
        else:
            F.append(['Materials', nm, 'FAIL', status.lower() + ' - ' + action, 'MANUAL', src])
    for r in reg:
        if r.get('revit') == 'TO CREATE':
            F.append(['Materials', _mat_name(req['materials']['rule'], r['code'], r['name']), 'FAIL',                # noqa
                      'approved material %s is not in the model' % r['code'], 'AUTO', r.get('source', src)])
        elif r.get('revit') == 'CREATED':
            a13_change('CREATE', 'Material', '', '', _mat_name(req['materials']['rule'], r['code'], r['name']), r.get('source', src))   # noqa
        elif r.get('duplicate'):
            F.append(['Materials', r['code'], 'REVIEW', 'code is twice in the register', 'MANUAL', r.get('source', src)])
    if not std['materials_rule_stated']:
        F.append(['Materials', 'naming', 'INFO', 'no material name format in the documents - materials are named exactly as the '
                  'register writes them', '', src])


# --------------------------------------------------------------------- templates, title block, worksets, browser
def a13_step_templates(doc, req, std, run, F):
    from Autodesk.Revit.DB import (FilteredElementCollector, View, ViewPlan, View3D, ViewFamilyType, ViewFamily, Level, ViewType,
                                   ViewDetailLevel, FamilySymbol, BuiltInCategory, Workset, WorksetTable, WorksetKind,
                                   FilteredWorksetCollector)
    views = list(FilteredElementCollector(doc).OfClass(View))
    tnames = set([v_.Name for v_ in views if v_.IsTemplate])
    vft = {}
    for t in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        vft.setdefault(int(t.ViewFamily), t)
    levels = sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)
    level = levels[0] if levels else None
    make = []
    for t in std['templates']:
        if t['name'] in tnames:
            F.append(['View templates', t['name'], 'PASS', 'in the project', '', t['source']])
            continue
        low = t['name'].lower()
        kind = None
        if re.search(r'rcp|ceiling', low):
            kind = ('plan', ViewFamily.CeilingPlan)
        elif re.search(r'plan|layout|ga\b', low):
            kind = ('plan', ViewFamily.FloorPlan)
        elif re.search(r'section', low):
            kind = ('copy', ViewType.Section)
        elif re.search(r'elev', low):
            kind = ('copy', ViewType.Elevation)
        elif re.search(r'3d|coordination|isometric', low):
            kind = ('3d', ViewFamily.ThreeDimensional)
        src_view = None
        if kind and kind[0] == 'copy':
            cands = [v_ for v_ in views if not v_.IsTemplate and int(v_.ViewType) == int(kind[1])]
            src_view = cands[0] if cands else None
        if kind is None:
            F.append(['View templates', t['name'], 'FAIL', 'missing - the name does not say if it is a plan, section, elevation or 3D',
                      'MANUAL', t['source']])
        elif (kind[0] == 'plan' and (int(kind[1]) not in vft or level is None)) or (kind[0] == 'copy' and src_view is None) or \
                (kind[0] == '3d' and int(kind[1]) not in vft):
            F.append(['View templates', t['name'], 'FAIL', 'missing - the project has no view of that kind to make it from',
                      'MANUAL', t['source']])
        else:
            F.append(['View templates', t['name'], 'FAIL', 'missing' + ((' (scale 1:%d)' % t['scale']) if t['scale'] else ''),
                      'AUTO', t['source']])
            make.append((t, kind, src_view))
    if run and make:
        with A13Tx(doc, 'view templates', run, F):
            for t, kind, src_view in make:
                tmp = None
                if kind[0] == 'plan':
                    tmp = ViewPlan.Create(doc, vft[int(kind[1])].Id, level.Id)
                    vt = tmp.CreateViewTemplate()
                elif kind[0] == '3d':
                    tmp = View3D.CreateIsometric(doc, vft[int(kind[1])].Id)
                    vt = tmp.CreateViewTemplate()
                else:
                    vt = src_view.CreateViewTemplate()
                vt.Name = t['name']
                if t['scale'] and kind[0] != '3d':
                    vt.Scale = t['scale']
                    vt.DetailLevel = ViewDetailLevel.Fine if t['scale'] <= 50 else ViewDetailLevel.Medium
                if tmp is not None:
                    doc.Delete(tmp.Id)
                a13_change('CREATE', 'View template', _a13_id(vt), '', t['name'], t['source'])
    # title block named in the documents
    tb = [p_ for p_ in std['project'] if p_['key'] == 'title_block']
    if tb and tb[0]['status'] == 'OK':
        want = tb[0]['value'].lower()
        have = [(s_.FamilyName + ' ' + Element_name(s_)) for s_ in                                 # noqa
                FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).OfClass(FamilySymbol)]
        hit = [h_ for h_ in have if want in h_.lower() or norm(want) in norm(h_)]                    # noqa
        if hit:
            F.append(['Title block', tb[0]['value'], 'PASS', 'loaded: ' + hit[0], '', tb[0]['sources']])
        else:
            F.append(['Title block', tb[0]['value'], 'FAIL', 'not loaded in the project (loaded: %s)' % (', '.join(have[:4]) or 'none'),
                      'MANUAL', tb[0]['sources']])
    elif tb:
        F.append(['Title block', 'title block', 'REVIEW', 'the PPT and the BEP disagree: ' + tb[0]['sources'], 'MANUAL', tb[0]['sources']])
    # worksets listed in the BEP
    want = req.get('worksets') or []
    if want and doc.IsWorkshared:
        have = set([w_.Name.lower() for w_ in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset)])
        miss = [w_ for w_ in want if w_.lower() not in have]
        for w in want:
            if w.lower() in have:
                F.append(['Worksets', w, 'PASS', 'in the project', '', 'BEP'])
            else:
                F.append(['Worksets', w, 'FAIL', 'missing', 'AUTO', 'BEP'])
        if run and miss:
            with A13Tx(doc, 'worksets', run, F):
                for w in miss:
                    if WorksetTable.IsWorksetNameUnique(doc, w):
                        Workset.Create(doc, w)
                        a13_change('CREATE', 'Workset', '', '', w, 'BEP')
    elif want:
        F.append(['Worksets', '%d worksets' % len(want), 'FAIL', 'the model is not workshared: ' + ', '.join(want[:8]), 'MANUAL', 'BEP'])
    if std.get('browser'):
        F.append(['Browser organisation', 'Project Browser', 'INFO', 'Revit cannot set this by script - set it once by hand: "%s"'
                  % std['browser']['text'][:160], 'MANUAL', std['browser']['source']])


# --------------------------------------------------------------------- run
A13_ACTIONS = ['ANALYSE', 'STANDARDS', 'NAMING', 'MATERIALS', 'TEMPLATES', 'PARAMETERS', 'CHECK', 'FIX', 'REPORT']
A13_STEPS = {'NAMING': ['naming'], 'MATERIALS': ['materials'], 'TEMPLATES': ['templates'], 'PARAMETERS': ['project', 'parameters'],
             'CHECK': ['project', 'parameters', 'naming', 'materials', 'templates'],
             'FIX': ['project', 'parameters', 'naming', 'materials', 'templates'],
             'REPORT': ['project', 'parameters', 'naming', 'materials', 'templates']}


def a13_out_folder(req, doc):
    base = os.path.join(os.path.expanduser('~'), 'Documents', 'SD_Tools_A13')
    nm = req['project'].get('project_code') or req['project'].get('project_number') or \
        (re.sub(r'\.rvt$', '', doc.Title, flags=re.I) if doc is not None else 'project')
    nm = re.sub(r'[^A-Za-z0-9 _.-]', '', nm).strip() or 'project'
    d = os.path.join(base, nm)
    if not os.path.isdir(d):
        os.makedirs(d)
    return d, nm


def a13_log_file(folder, nm):
    return os.path.join(folder, nm + '_A13_Change_Log.csv')


def a13_save_log(folder, nm, model):
    """append this run's changes to the project's change log file; -> all rows of the file"""
    path = a13_log_file(folder, nm)
    new = not os.path.isfile(path)
    if A13_LOG:
        f = io.open(path, 'a', encoding='utf-8', newline='')                                        # noqa
        try:
            if new:                                       # one byte-order mark so Excel reads it as UTF-8 (IronPython's
                f.write(u'﻿Time,Model,Action,Kind,Element id,Old,New,Rule found in\r\n')        # 'utf-8-sig' repeats it)
            for r in A13_LOG:
                row = [r[0], model] + r[1:]
                f.write(u','.join([u'"' + _s(c_).replace(u'"', u'""') + u'"' for c_ in row]) + u'\r\n')   # noqa
        finally:
            f.close()
    rows = []
    if os.path.isfile(path):
        import csv
        try:
            raw = io.open(path, 'r', encoding='utf-8').read().replace(u'﻿', u'')               # noqa
            rows = [r_ for r_ in csv.reader(raw.splitlines())][1:]
        except Exception as ex:
            log('change log not read: %s' % ex)                                                    # noqa
    return rows


def a13_counts(F):
    c = {'PASS': 0, 'AUTO': 0, 'MANUAL': 0, 'REVIEW': 0}
    for f in F:
        if f[1] in ('summary', 'step') and f[2] != 'FAIL':
            continue
        if f[2] == 'PASS':
            c['PASS'] += 1
        elif f[2] == 'FAIL':
            c['AUTO' if f[4] == 'AUTO' else 'MANUAL'] += 1
        elif f[2] == 'REVIEW':
            c['REVIEW'] += 1
    return c


def a13_report_sheets(req, std, F, logrows, title):
    c = a13_counts(F)
    areas = []
    for f in F:
        if f[0] not in areas:
            areas.append(f[0])
    summ = [['Report', title], ['Generated', datetime.datetime.now().strftime('%Y-%m-%d %H:%M')],                      # noqa
            ['Checks passed', c['PASS']], ['Not compliant - can be fixed automatically', c['AUTO']],
            ['Not compliant - needs a person', c['MANUAL']], ['Review needed (documents unclear / contradictory)', c['REVIEW'] + len(std['review'])],
            ['Changes in the change log', len(logrows)], ['', '']]
    for a in areas:
        fa = [f_ for f_ in F if f_[0] == a and f_[1] not in ('summary',)]
        summ.append([a, '%d pass, %d fail (auto fix), %d fail (manual), %d review' % (
            len([f_ for f_ in fa if f_[2] == 'PASS']), len([f_ for f_ in fa if f_[2] == 'FAIL' and f_[4] == 'AUTO']),
            len([f_ for f_ in fa if f_[2] == 'FAIL' and f_[4] != 'AUTO']), len([f_ for f_ in fa if f_[2] == 'REVIEW']))])
    order = {'FAIL': 0, 'REVIEW': 1, 'INFO': 2, 'PASS': 3}
    Fs = sorted(F, key=lambda f: (order.get(f[2], 9), f[0]))
    sh = [('Summary', ['Item', 'Result'], summ, [52, 80]),
          ('Compliance', ['Area', 'Item', 'Status', 'Detail', 'Fix', 'Rule found in'], [list(f_) for f_ in Fs], [24, 44, 10, 90, 10, 44]),
          ('Manual actions', ['Area', 'Item', 'What to do', 'Rule found in'],
           [[f_[0], f_[1], f_[3], f_[5]] for f_ in Fs if f_[4] == 'MANUAL'], [24, 44, 100, 44]),
          ('Change log', ['Time', 'Model', 'Action', 'Kind', 'Element id', 'Old', 'New', 'Rule found in'], logrows,
           [19, 28, 12, 20, 12, 44, 44, 44])]
    return sh + a13_standards_sheets(req, std)


def a13_run(doc, ppt, bep, extra, action, run):
    """-> (text lines, file to open or '')"""
    action = (action or 'ANALYSE').strip().upper()
    if action not in A13_ACTIONS:
        raise Exception('ACTION must be one of: ' + ', '.join(A13_ACTIONS))
    del LOG[:]                                                                                     # noqa
    del A13_LOG[:]
    req, docs, std = a13_analyse(ppt, bep, extra)
    folder, nm = a13_out_folder(req, doc)
    out, rpt = [], ''
    if action == 'ANALYSE':
        return ['ANALYSED - nothing in the model is changed'] + a13_std_text(req, std), ''
    if action == 'STANDARDS':
        rpt = write_xlsx(os.path.join(folder, nm + '_A13_Project_Standards.xlsx'), a13_standards_sheets(req, std))   # noqa
        js = {'project': std['project'], 'naming': [dict([(k_, v_) for k_, v_ in n_.items()]) for n_ in std['naming']],
              'levels': std['levels'], 'templates': std['templates'], 'review': std['review'], 'documents': std['documents'],
              'materials': req['materials'], 'worksets': req.get('worksets') or []}
        io.open(os.path.join(folder, nm + '_A13_Project_Standards.json'), 'w', encoding='utf-8').write(             # noqa
            unicode(json.dumps(js, indent=1, ensure_ascii=False, default=str)))                                      # noqa
        return ['PROJECT STANDARDS written - nothing in the model is changed', 'File: ' + rpt, ''] + a13_std_text(req, std), rpt
    if doc is None:
        raise Exception('No Revit model connected - open a project first.')
    if action in ('CHECK', 'REPORT'):
        run = False
    F = []
    a13_res_reset()
    sp = SharedParams(doc, os.path.join(folder, nm + '_A13_SharedParameters.txt'), run)             # noqa
    tg = None
    if run:
        from Autodesk.Revit.DB import TransactionGroup
        tg = TransactionGroup(doc, 'A13 ' + action.title())
        tg.Start()
    def steps(sp_, run_, F_):
        for step in A13_STEPS[action]:
            try:
                if step == 'project':
                    a13_step_project(doc, req, std, sp_, run_, F_)
                elif step == 'parameters':
                    a13_step_parameters(doc, req, std, sp_, run_, F_)
                elif step == 'naming':
                    a13_step_naming(doc, req, std, run_, F_)
                elif step == 'materials':
                    a13_step_materials(doc, req, std, run_, F_)
                elif step == 'templates':
                    a13_step_templates(doc, req, std, run_, F_)
            except Exception as ex:
                F_.append([step, 'step', 'FAIL', 'could not run: %s' % ex, 'MANUAL', ''])
                log(traceback.format_exc())                                                        # noqa

    try:
        steps(sp, run, F)
        if tg is not None:
            tg.Assimilate()
            tg = None
    finally:
        if tg is not None:
            try:
                tg.RollBack()
            except Exception:
                pass
        sp.close()
    if run:                                               # look at the model again: what is still open after the changes
        failed = [f_ for f_ in F if f_[1] == 'step']
        F = list(failed)
        for r in req['materials']['register']:
            r.pop('revit', None)
        try:
            doc.Regenerate()
        except Exception:
            pass
        steps(SharedParams(doc, os.path.join(folder, nm + '_A13_SharedParameters.txt'), False), False, F)   # noqa
    title = re.sub(r'\.rvt$', '', doc.Title, flags=re.I)
    logrows = a13_save_log(folder, nm, title)
    c = a13_counts(F)
    label = {'NAMING': 'NAMING CONVENTIONS', 'MATERIALS': 'MATERIALS', 'TEMPLATES': 'TEMPLATES', 'PARAMETERS': 'BIM PARAMETERS + PROJECT INFORMATION',
             'CHECK': 'COMPLIANCE CHECK', 'FIX': 'FIX IDENTIFIED ERRORS', 'REPORT': 'COMPLIANCE REPORT'}[action]
    if run:
        out.append('%s - DONE: %d change(s) made (Ctrl+Z undoes them in one step)' % (label, len(A13_LOG)))
    else:
        out.append('%s - CHECK ONLY, nothing changed' % label)
    out.append('%d pass   |   %d can be fixed automatically   |   %d need a person   |   %d review'
               % (c['PASS'], c['AUTO'], c['MANUAL'], c['REVIEW']))
    if run and A13_LOG:
        out += ['', 'CHANGES MADE']
        for r in A13_LOG[:25]:
            out.append('  %-8s %-18s %s -> %s' % (r[1], r[2], r[4] or '-', r[5]))
        if len(A13_LOG) > 25:
            out.append('  ... %d more in the change log' % (len(A13_LOG) - 25))
    shown = [f_ for f_ in F if f_[2] in ('FAIL', 'REVIEW') and f_[1] != 'summary']
    if shown:
        out += ['', 'STILL OPEN' if run else 'FOUND']
        areas = []
        for f in shown:
            if f[0] not in areas:
                areas.append(f[0])
        for a in areas:                                   # per area: the count, then the first few
            fa = [f_ for f_ in shown if f_[0] == a]
            fa.sort(key=lambda f: {'AUTO': 0}.get(f[4], 1 if f[2] == 'FAIL' else 2))
            out.append('  %s (%d)' % (a, len(fa)))
            for f in fa[:6]:
                out.append('  [%s] %s: %s' % ('auto' if f[4] == 'AUTO' else ('review' if f[2] == 'REVIEW' else 'manual'),
                                              f[1][:50], f[3][:140]))
            if len(fa) > 6:
                out.append('      ... %d more in the compliance report' % (len(fa) - 6))
    for f in [f_ for f_ in F if f_[1] == 'summary']:
        out.append('  %s: %s' % (f[0], f[3]))
    if std['review']:
        out += ['', 'REVIEW NEEDED IN THE DOCUMENTS (%d) - not applied' % len(std['review'])]
        for r in std['review'][:8]:
            out.append('  - %s: %s' % (r['item'], r['why'][:150]))
    if action == 'REPORT' or run:
        rpt = write_xlsx(os.path.join(folder, nm + '_A13_Compliance_Report.xlsx'),                   # noqa
                         a13_report_sheets(req, std, F, logrows, label + ' - ' + title))
        out += ['', 'Report: ' + rpt]
    out.append('Change log: ' + a13_log_file(folder, nm) + ('' if logrows else '  (no changes yet)'))
    return out, rpt
