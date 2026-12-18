# -*- coding: utf-8 -*-
"""I&I BIM Tools - customer licence check (the 'Licence' button and the guard at the top of every tool).

How it works
  * Activate: the key and this computer's id go to the licence server, which answers with a licence file
    signed by the I&I private key.  The file is kept in %APPDATA%\\IandI\\licence.json.
  * Every tool calls allowed(code, group) before it runs.  The file is checked with the I&I PUBLIC key, so it
    works offline and cannot be edited by hand.
  * Every 7 days the file is refreshed in the background.  Without internet the tools keep working for
    GRACE_DAYS more, then ask for a connection.
  * Trial: the ten TRIAL_TOOLS run fully for 30 days from the first run; every other tool needs a licence
    (all tools check with dyn_guard() / require(), which stop; guard() also offers a preview mode, used by none).
  * Owner computers: an owner file signed with the I&I private key, made for one computer
    (store/: npm run make-owner-file -- <computer id>) and saved as %APPDATA%\\IandI\\owner.json, lets every
    tool run on that computer.  It cannot be made without the private key or copied to another computer.

Works in pyRevit IronPython 2.7 and CPython 3 (uses .NET for web and crypto, nothing to install).
"""
import io
import json
import os
import datetime as _dt

try:
    unicode
except NameError:  # CPython 3
    unicode = str

import clr
clr.AddReference('System')
clr.AddReference('System.Security')
import System
from System.Text import Encoding
from System.Security.Cryptography import RSACryptoServiceProvider, SHA256Managed, CryptoConfig

# ------------------------------------------------------------------ settings
SERVER = u'https://store.i-and-i-bim.com'           # the store's licence server (store/ in this repository)
SHOP = SERVER + u'/buy.html'
# Public half of the licence signing key (store/: npm run make-keys, public_key.xml). Safe to publish.
PUBLIC_KEY_XML = u'<RSAKeyValue><Modulus>k7CMaBEcxXeifUSE55nKNB3+gYD/HT6mfBxVSXS0SfrrbDmEnDmbLq3J9f8y0VTeZTh+KT8TKfWf9bT5VsSjMdkDaFovJ043LXVrtl+OyF5qL4zIwyVfDsNnjoHJY8aU3xqx22y8XF6kb3ta7T0DmJbYFkBWjBMkRkWU+rc2Cty5119Qy5+QjQBrMYR4erRqrSnt5bCeF/ucBewXplzNCTKiy35TLpWkW3WRMYi2Mxy1/ggSpy7OGlPDDxUQ/zT00tDF73P8T5wLoFyHL/SzJhPd/1B0kQYGh22cHjm2GYwyu5Sri013RBWO6Vraf64uq0g1AM5NlDLk9Vk6wgS2iw==</Modulus><Exponent>AQAB</Exponent></RSAKeyValue>'
TRIAL_DAYS = 30
GRACE_DAYS = 23                                     # offline days allowed after the 7-day re-check is due
TRIAL_TOOLS = (u'A02', u'A07', u'B01', u'B12', u'B15', u'B16', u'B22', u'C03', u'D09', u'D13')

FOLDER = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'IandI')
LIC_FILE = os.path.join(FOLDER, 'licence.json')
TRIAL_FILE = os.path.join(FOLDER, 'trial.json')
OWNER_FILE = os.path.join(FOLDER, 'owner.json')     # owner computers only, see owner()
LOG_FILE = os.path.join(FOLDER, 'licence_log.txt')


# ------------------------------------------------------------------ small helpers
def _now():
    return _dt.datetime.utcnow()


def _parse(ts):
    """ISO time from the server ('2026-12-10T17:00:12.345Z') -> datetime (UTC)."""
    if not ts:
        return None
    ts = ts.rstrip('Z').split('.')[0]
    return _dt.datetime.strptime(ts, '%Y-%m-%dT%H:%M:%S')


def _log(text):
    try:
        if not os.path.isdir(FOLDER):
            os.makedirs(FOLDER)
        with io.open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(u'%s  %s\n' % (_now().strftime('%Y-%m-%d %H:%M:%S'), unicode(text)))
    except Exception:
        pass


def _read(path):
    try:
        with io.open(path, 'r', encoding='utf-8') as f:
            return json.loads(f.read())
    except Exception:
        return None


def _write(path, data):
    if not os.path.isdir(FOLDER):
        os.makedirs(FOLDER)
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(unicode(json.dumps(data)))


def machine_id():
    """A stable id for this Windows computer (hash of the Windows MachineGuid)."""
    guid = u''
    try:
        from Microsoft.Win32 import Registry, RegistryKey, RegistryHive, RegistryView
        base = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64)
        k = base.OpenSubKey(u'SOFTWARE\\Microsoft\\Cryptography')
        guid = unicode(k.GetValue(u'MachineGuid'))
    except Exception as ex:
        _log(u'machine guid: %s' % ex)
        guid = unicode(System.Environment.MachineName)
    raw = u'iandi|' + guid          # the computer, not the Windows user: a new user does not get a new trial
    digest = SHA256Managed().ComputeHash(Encoding.UTF8.GetBytes(raw))
    return u''.join(u'%02x' % int(b) for b in digest)


def revit_version(uiapp=None):
    try:
        if uiapp is None:
            uiapp = __revit__  # noqa: F821  (pyRevit provides it)
        return unicode(uiapp.Application.VersionNumber)
    except Exception:
        pass
    try:  # inside a Dynamo graph
        clr.AddReference('RevitServices')
        from RevitServices.Persistence import DocumentManager
        return unicode(DocumentManager.Instance.CurrentUIApplication.Application.VersionNumber)
    except Exception:
        return u''


# ------------------------------------------------------------------ talking to the licence server
def _post(path, body):
    """POST JSON -> (status, dict).  Uses .NET so it works in IronPython and CPython alike."""
    from System.Net import WebClient, WebException, ServicePointManager, SecurityProtocolType
    try:
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12
    except Exception:
        pass
    wc = WebClient()
    wc.Headers.Add(u'Content-Type', u'application/json')
    wc.Encoding = Encoding.UTF8
    try:
        text = wc.UploadString(SERVER + path, u'POST', unicode(json.dumps(body)))
        return 200, json.loads(text)
    except WebException as ex:
        resp = ex.Response
        if resp is None:
            return 0, {u'error': u'No connection to the licence server. Check the internet connection.'}
        status = int(resp.StatusCode)
        try:
            from System.IO import StreamReader
            text = StreamReader(resp.GetResponseStream()).ReadToEnd()
            return status, json.loads(text)
        except Exception:
            return status, {u'error': u'Licence server error %s' % status}


def _verify(file_obj):
    """The signed file -> payload dict, or None when the signature is wrong."""
    try:
        payload = System.Convert.FromBase64String(file_obj[u'payload'])
        sig = System.Convert.FromBase64String(file_obj[u'sig'])
        rsa = RSACryptoServiceProvider()
        rsa.FromXmlString(PUBLIC_KEY_XML)
        if not rsa.VerifyData(payload, CryptoConfig.MapNameToOID(u'SHA256'), sig):
            return None
        return json.loads(Encoding.UTF8.GetString(payload))
    except Exception as ex:
        _log(u'verify: %s' % ex)
        return None


def activate(key, uiapp=None):
    """-> (True, message) or (False, message)"""
    key = u''.join(unicode(key).split()).upper()
    status, d = _post(u'/api/licence', {
        u'action': u'activate', u'key': key, u'machine': machine_id(),
        u'revit': revit_version(uiapp), u'pc': unicode(System.Environment.MachineName),
    })
    if status != 200 or not d.get(u'ok'):
        return False, d.get(u'error', u'Activation failed.')
    payload = _verify(d[u'file'])
    if payload is None:
        return False, u'The licence file could not be checked. Please contact us.'
    _write(LIC_FILE, d[u'file'])
    _MEM.clear()
    msg = u'%s activated.\nComputers used: %s of %s.' % (d.get(u'product'), d.get(u'used'), d.get(u'seats'))
    if d.get(u'expires'):
        msg += u'\nValid until %s.' % d[u'expires'][:10]
    return True, msg


def deactivate():
    """Frees this computer's place on the licence, then removes the local file."""
    lic = _read(LIC_FILE)
    payload = _verify(lic) if lic else None
    if payload is None:
        _remove_local()
        return True, u'No licence on this computer.'
    status, d = _post(u'/api/licence', {u'action': u'deactivate', u'key': payload[u'key'], u'machine': machine_id()})
    if status != 200:
        return False, d.get(u'error', u'Could not reach the licence server. Try again when online.')
    _remove_local()
    return True, u'This computer was removed from the licence. You can now activate it on another computer.'


def _remove_local():
    try:
        if os.path.exists(LIC_FILE):
            os.remove(LIC_FILE)
    except Exception:
        pass
    _MEM.clear()


def refresh(uiapp=None):
    """Re-check with the server (called when the 7 days are up).  Keeps the old file when offline."""
    lic = _read(LIC_FILE)
    payload = _verify(lic) if lic else None
    if payload is None:
        return False
    status, d = _post(u'/api/licence', {
        u'action': u'refresh', u'key': payload[u'key'], u'machine': machine_id(),
        u'revit': revit_version(uiapp), u'pc': unicode(System.Environment.MachineName),
    })
    if status == 200 and d.get(u'ok') and _verify(d[u'file']) is not None:
        _write(LIC_FILE, d[u'file'])
        _MEM.clear()
        return True
    if status in (401, 403, 404):          # cancelled, expired, removed: stop now
        _log(u'refresh refused: %s' % d.get(u'error'))
        _remove_local()
        _write(os.path.join(FOLDER, 'last_refusal.json'), {u'error': d.get(u'error', u''), u'at': _now().isoformat()})
    return False


# ------------------------------------------------------------------ what may run
_MEM = {}


def licence(uiapp=None):
    """The valid licence payload for this computer, or None."""
    if u'lic' in _MEM:
        return _MEM[u'lic']
    result = None
    lic = _read(LIC_FILE)
    payload = _verify(lic) if lic else None
    if payload is not None and payload.get(u'type', u'licence') == u'licence' and payload.get(u'machine') == machine_id():
        now = _now()
        check_after = _parse(payload.get(u'check_after'))
        if check_after and now > check_after:
            if refresh(uiapp):
                payload = _verify(_read(LIC_FILE))
            elif os.path.exists(LIC_FILE) and now > check_after + _dt.timedelta(days=GRACE_DAYS):
                payload = None   # offline too long
            elif not os.path.exists(LIC_FILE):
                payload = None   # refused by the server
        if payload is not None:
            exp = _parse(payload.get(u'expires'))
            if exp and (now > exp or not _clock_ok(payload.get(u'issued'))):
                payload = None
        if payload is not None:
            ver = revit_version(uiapp)
            if payload.get(u'revit') not in (u'*', u'', None) and ver and payload.get(u'revit') != ver:
                payload = None
        result = payload
    _MEM[u'lic'] = result
    return result


SEEN_FILE = os.path.join(FOLDER, 'seen.json')


def _clock_ok(server_time=None):
    """False when the PC clock was turned back (to stretch the trial).  Remembers the latest time seen."""
    now = _now()
    seen = _read(SEEN_FILE) or {}
    latest = _parse(seen.get(u'latest')) or now
    st = _parse(server_time)
    if st and st > latest:
        latest = st
    if now > latest:
        latest = now
    try:
        _write(SEEN_FILE, {u'latest': latest.strftime('%Y-%m-%dT%H:%M:%S')})
    except Exception:
        pass
    return now >= latest - _dt.timedelta(days=1)


def _trial():
    """The signed trial payload for this computer.  The start date lives on the server:
    deleting this file, reinstalling or a new Windows user does not restart the trial."""
    if u'trial' in _MEM:
        return _MEM[u'trial']
    t = _read(TRIAL_FILE)
    payload = _verify(t) if t else None
    if payload is None or payload.get(u'type') != u'trial' or payload.get(u'machine') != machine_id():
        status, d = _post(u'/api/licence', {
            u'action': u'trial', u'machine': machine_id(),
            u'revit': revit_version(), u'pc': unicode(System.Environment.MachineName),
        })
        payload = _verify(d[u'file']) if status == 200 and d.get(u'ok') else None
        if payload is not None:
            _write(TRIAL_FILE, d[u'file'])
    _MEM[u'trial'] = payload
    return payload


def trial_days_left():
    """Days left in the 30-day trial; 0 when ended; None when the trial could not be started (offline, first run)."""
    t = _trial()
    if t is None:
        return None
    if not _clock_ok(t.get(u'server_time')):
        return 0
    now = _now()
    start, ends = _parse(t.get(u'start')), _parse(t.get(u'ends'))
    if start and now < start - _dt.timedelta(days=1):
        return 0                                     # clock set before the trial began
    if not ends or now >= ends:
        return 0
    return max(1, (ends - now).days + (1 if (ends - now).seconds else 0))


def owner():
    """The owner payload when this computer has a valid owner file, else None.
    The file must be signed with the I&I private key and name this computer's id, so it cannot be
    written by hand or copied to another computer.  Licence and trial files are not accepted here."""
    if u'owner' in _MEM:
        return _MEM[u'owner']
    data = _read(OWNER_FILE)
    payload = _verify(data) if data else None
    if payload is None or payload.get(u'type') != u'owner' or payload.get(u'machine') != machine_id():
        payload = None
    _MEM[u'owner'] = payload
    return payload


def allowed(code, group=None, uiapp=None):
    """code: the tool code ('B14') or button name ('Column Control'); group: 'A'..'F'.
    -> 'full' (run normally), 'preview' (show the result, do not change the model) or 'locked'."""
    if owner() is not None:
        return u'full'
    code = unicode(code)
    group = unicode(group or code[:1]).upper()
    lic = licence(uiapp)
    if lic is not None:
        if group in (lic.get(u'groups') or u''):
            return u'full'
        if code in (lic.get(u'tools') or []):
            return u'full'
    if code in TRIAL_TOOLS:
        left = trial_days_left()
        if left is None:
            return u'offline'      # the trial starts at the first run with internet
        return u'full' if left > 0 else u'locked'
    return u'preview'


def status_text(uiapp=None):
    computer = u'\n\nThis computer\'s ID: %s' % machine_id()
    own = owner()
    if own is not None:
        return u'Owner computer%s: every tool runs fully.%s' % (
            (u' (%s)' % own[u'label']) if own.get(u'label') else u'', computer)
    lic = licence(uiapp)
    if lic is not None:
        lines = [u'Licensed: %s' % lic.get(u'product'),
                 u'Key: %s' % lic.get(u'key'),
                 u'Email: %s' % lic.get(u'email'),
                 u'Revit: %s' % (u'all versions' if lic.get(u'revit') == u'*' else lic.get(u'revit'))]
        lines.append(u'Valid until: %s' % lic[u'expires'][:10] if lic.get(u'expires') else u'Valid: no end date')
        lines.append(u'Next online check: %s' % (lic.get(u'check_after') or u'')[:10])
        return u'\n'.join(lines) + computer
    refusal = _read(os.path.join(FOLDER, 'last_refusal.json'))
    extra = (u'\n\nLast message from the licence server:\n' + refusal[u'error']) if refusal and refusal.get(u'error') else u''
    left = trial_days_left()
    if left is None:
        trial = u'Trial: not started yet - connect to the internet once to start the 30-day trial.'
    elif left > 0:
        trial = u'Trial: %s days left for the 10 free tools.' % left
    else:
        trial = u'Trial: ended. The 10 free tools are locked until you activate a licence.'
    return u'%s\nThe other tools need a licence key.\n\nBuy a licence: %s%s%s' % (trial, SHOP, extra, computer)


# ------------------------------------------------------------------ the guard used at the top of every tool
def guard(code, group=None, title=None):
    """Put these two lines at the top of a tool's script.py:

        from iilic_core import guard
        MODE = guard('B14', 'B')      # stops here when locked; MODE is 'full' or 'preview'

    In preview a tool should show what it would do (its preview table / message) and not change the model.
    """
    mode = allowed(code, group)
    if mode == u'full':
        return mode
    name = title or code
    if mode == u'offline':
        _alert(u'%s: connect this computer to the internet once to start your free 30-day trial.\n\n'
               u'Until then it runs in PREVIEW (the model is not changed).' % name, u'I&I BIM Tools - start trial')
        return u'preview'
    if mode == u'locked':
        msg = (u'%s: the 30-day trial has ended.\n\nBuy a licence to keep using it:\n%s\n\n'
               u'Already bought? Click Licence on the I&I BIM Tools tab and paste your key.' % (name, SHOP))
        _alert(msg, u'I&I BIM Tools - licence needed')
        import sys
        sys.exit()
    _alert(u'%s runs in PREVIEW: you will see the result, but the model is not changed.\n\n'
           u'Unlock it with All Access, or the pack for group %s:\n%s' % (name, group or code[:1], SHOP),
           u'I&I BIM Tools - preview')
    return mode


def _alert(text, title):
    try:
        from pyrevit import forms
        forms.alert(text, title=title)
        return
    except Exception:
        pass
    try:
        clr.AddReference('System.Windows.Forms')
        from System.Windows.Forms import MessageBox
        MessageBox.Show(text, title)
    except Exception:
        _log(text)


# ------------------------------------------------------------------ the guard used inside the Dynamo graphs (script.dyn buttons)
_LAST_ALERT = {}


class LicenceNeeded(Exception):
    pass


def dyn_guard(code, group=None, title=None):
    """Called by the first lines of every I&I Dynamo graph.  Runs on: full licence or free trial tool.
    Otherwise shows why and stops the graph (Dynamo graphs have no separate preview mode here)."""
    _MEM.clear()                          # Dynamo keeps Python alive between runs: always read the files fresh
    mode = allowed(code, group)
    if mode == u'full':
        return mode
    name = title or code
    if mode == u'offline':
        text = (u'%s: connect this computer to the internet once to start your free 30-day trial.' % name)
    elif mode == u'locked':
        text = (u'%s: the 30-day trial has ended.\n\nBuy a licence: %s\n\n'
                u'Already bought? Click Licence on the I&I BIM Tools tab and paste your key.' % (name, SHOP))
    else:
        text = (u'%s is part of I&I BIM Tools (group %s).\n\nUnlock it with All Access or the group %s pack:\n%s\n\n'
                u'Already bought? Click Licence on the I&I BIM Tools tab and paste your key.'
                % (name, group or code[:1], group or code[:1], SHOP))
    import time
    if time.time() - _LAST_ALERT.get(code, 0) > 5:
        _LAST_ALERT[code] = time.time()
        _alert(text, u'I&I BIM Tools - licence needed')
    raise LicenceNeeded(u'I&I licence needed for %s' % name)


def require(code, group=None, title=None):
    """For pyRevit script.py buttons: runs on when licensed / free trial tool, else explains and stops quietly."""
    try:
        return dyn_guard(code, group, title)
    except LicenceNeeded:
        import sys
        sys.exit()
