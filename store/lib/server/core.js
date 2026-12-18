// Moved from netlify/functions/lib/core.mjs of the handover. Used by the API routes in app/api/.
// I&I BIM Tools licence server - shared code for every function.
import crypto from 'node:crypto';
import { product, INSTALLER, computers } from './catalog.js';

// ------------------------------------------------------------------ settings (environment variables, set in the Vercel project)
export function env(name, fallback) {
  const v = process.env[name];
  if (v === undefined || v === '') {
    if (fallback !== undefined) return fallback;
    throw new Error('Missing environment variable ' + name);
  }
  return v;
}

// ------------------------------------------------------------------ storage
// Supabase (Postgres) in production: table iilicence_records (key text primary key, value jsonb), made by
// supabase/schema.sql. Reached through Supabase's REST API with the server-only secret key, so no database
// library is needed. Keys look like "lic/IIBT-...", "trial/<computer>", "pay/<payment id>", "problem/...".
// Tests pass their own store through setStore().
const TABLE = 'iilicence_records';
let _store = null;
export function setStore(s) {
  _store = s;
}
export function supabaseStore({ url, key, fetch: fetchFn = (...a) => fetch(...a) }) {
  const base = restBase(url) + TABLE;
  const headers = supabaseHeaders(key);
  async function call(query, init = {}) {
    const res = await fetchFn(base + query, { ...init, headers: { ...headers, ...(init.headers || {}) } });
    if (!res.ok) throw new Error('Supabase ' + res.status + ': ' + (await res.text()).slice(0, 200));
    return res.status === 204 || init.method === 'POST' ? null : res.json();
  }
  return {
    async get(k) {
      const rows = await call('?select=value&key=eq.' + encodeURIComponent(k));
      return rows.length ? rows[0].value : null;
    },
    async setJSON(k, value) {
      await call('?on_conflict=key', {
        method: 'POST',
        headers: { Prefer: 'resolution=merge-duplicates,return=minimal' },
        body: JSON.stringify({ key: k, value, updated_at: new Date().toISOString() }),
      });
    },
    // Insert only: the primary key refuses a key that exists (409), so of two racing requests one wins.
    async claim(k, value) {
      const res = await fetchFn(base, {
        method: 'POST',
        headers: { ...headers, Prefer: 'return=minimal' },
        body: JSON.stringify({ key: k, value, updated_at: new Date().toISOString() }),
      });
      if (res.status === 409) return false;
      if (!res.ok) throw new Error('Supabase ' + res.status + ': ' + (await res.text()).slice(0, 200));
      return true;
    },
    // Saves value only if the stored record is still at version `was` (its _v field; none = 0). The update
    // and the check are one SQL statement, so of two requests that read the same version only one saves.
    async replace(k, value, was) {
      const rows = await call(
        '?select=key&key=eq.' + encodeURIComponent(k) + '&value->>_v=' + (was ? 'eq.' + was : 'is.null'),
        {
          method: 'PATCH',
          headers: { Prefer: 'return=representation' },
          body: JSON.stringify({ value, updated_at: new Date().toISOString() }),
        },
      );
      return rows.length === 1;
    },
    // Every record whose key starts with prefix, with its value: one request per 1000 records.
    async list({ prefix }) {
      const blobs = [];
      const pageSize = 1000;
      for (let offset = 0; ; offset += pageSize) {
        const rows = await call(
          '?select=key,value&key=like.' +
            encodeURIComponent(prefix + '*') +
            '&order=key&limit=' +
            pageSize +
            '&offset=' +
            offset,
        );
        for (const r of rows) blobs.push({ key: r.key, value: r.value });
        if (rows.length < pageSize) break;
      }
      return { blobs };
    },
  };
}
function restBase(url) {
  return String(url).replace(/\/+$/, '') + '/rest/v1/';
}
function supabaseHeaders(key) {
  const headers = { apikey: key, 'Content-Type': 'application/json' };
  // Legacy service_role keys are JWTs and also go in Authorization; new sb_secret_ keys go in apikey only.
  if (String(key).startsWith('eyJ')) headers.Authorization = 'Bearer ' + key;
  return headers;
}
function supabaseSettings() {
  return {
    url: env('SUPABASE_URL', process.env.NEXT_PUBLIC_SUPABASE_URL),
    key: process.env.SUPABASE_SECRET_KEY || env('SUPABASE_SERVICE_ROLE_KEY'),
  };
}
async function store() {
  if (_store) return _store;
  _store = supabaseStore(supabaseSettings());
  return _store;
}

// Plain tables (not key/value): website enquiries go in table "enquiries", one row each.
// Tests pass their own inserter through setInserter().
let _insert = null;
export function setInserter(fn) {
  _insert = fn;
}
export function supabaseInserter({ url, key, fetch: fetchFn = (...a) => fetch(...a) }) {
  return async (table, row) => {
    const res = await fetchFn(restBase(url) + table, {
      method: 'POST',
      headers: { ...supabaseHeaders(key), Prefer: 'return=minimal' },
      body: JSON.stringify(row),
    });
    if (!res.ok) throw new Error('Supabase ' + res.status + ': ' + (await res.text()).slice(0, 200));
  };
}
export async function insertRow(table, row) {
  if (!_insert) _insert = supabaseInserter(supabaseSettings());
  await _insert(table, row);
}
export async function getJSON(key) {
  const s = await store();
  const v = await s.get(key, { type: 'json' });
  return v || null;
}
export async function putJSON(key, value) {
  const s = await store();
  await s.setJSON(key, value);
}
// Saves value only if key is new: true for the one request that saved it, false when the key existed.
export async function claimJSON(key, value) {
  const s = await store();
  return s.claim(key, value);
}
// Read, change and save a record without losing a change that another request saved in between (two
// computers activating at once, a revoke during a check-in). The save lands only if the record is still the
// version that was read; otherwise it is read again and changed again. change(value) edits value in place
// and returns true to save it; it may run more than once. Returns false if the key does not exist.
export async function updateJSON(key, change) {
  const s = await store();
  for (let i = 0; i < 5; i++) {
    const value = await s.get(key);
    if (!value) return false;
    const was = value._v || 0;
    if (!change(value)) return true;
    value._v = was + 1;
    if (await s.replace(key, value, was)) return true;
  }
  throw new Error('Too many changes at once to ' + key + ', try again');
}
// [{ key, value }] of every record whose key starts with prefix, read in one go (not one request per record).
export async function listJSON(prefix) {
  const s = await store();
  return (await s.list({ prefix })).blobs;
}

// ------------------------------------------------------------------ customer sign-in (Supabase Auth, Google)
// The checkout sends the customer's Supabase session token as "Authorization: Bearer <token>". Supabase checks
// it and returns the account, so the licence email is the customer's Google address, never typed into a form.
// Returns null when there is no valid sign-in; throws when Supabase itself cannot be reached.
export async function signedInUser(req) {
  const m = /^Bearer\s+(\S+)$/i.exec(req.headers.get('authorization') || '');
  if (!m) return null;
  const { url, key } = supabaseSettings();
  const res = await fetch(String(url).replace(/\/+$/, '') + '/auth/v1/user', {
    headers: { apikey: key, Authorization: 'Bearer ' + m[1] },
  });
  if (res.status >= 500) throw new Error('Supabase auth ' + res.status);
  if (!res.ok) return null;
  const u = await res.json().catch(() => ({}));
  const email = cleanEmail(u.email);
  if (!u.id || !email || !(u.email_confirmed_at || u.confirmed_at)) return null;
  const meta = u.user_metadata || {};
  return { id: String(u.id), email, name: cleanText(meta.full_name || meta.name, 80) };
}

// ------------------------------------------------------------------ HTTP helpers
export function json(status, body, extraHeaders) {
  return new Response(JSON.stringify(body), {
    status,
    headers: Object.assign(
      { 'content-type': 'application/json', 'cache-control': 'no-store' },
      extraHeaders || {},
    ),
  });
}
export async function readJSON(req) {
  try {
    return await req.json();
  } catch (e) {
    return null;
  }
}
export function cleanEmail(e) {
  e = String(e || '')
    .trim()
    .toLowerCase();
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e) && e.length <= 200 ? e : '';
}
export function cleanText(t, max) {
  return String(t || '')
    .replace(/[\u0000-\u001f<>]/g, ' ')
    .trim()
    .slice(0, max || 120);
}

export function cleanMessage(t) {
  // like cleanText, but keeps line breaks; at most 5000 characters
  return String(t || '')
    .replace(/\r\n?/g, '\n')
    .replace(/[\u0000-\u0009\u000b-\u001f<>]/g, ' ')
    .trim()
    .slice(0, 5000);
}

// ------------------------------------------------------------------ licence keys
const ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; // no 0/O or 1/I
export function newKey() {
  const bytes = crypto.randomBytes(20);
  let s = '';
  for (let i = 0; i < 20; i++) s += ALPHABET[bytes[i] % ALPHABET.length];
  return 'IIBT-' + s.match(/.{5}/g).join('-');
}
export function normKey(k) {
  return String(k || '')
    .trim()
    .toUpperCase()
    .replace(/\s+/g, '');
}

// One licence record, stored at "lic/<KEY>".
// paid: { amount (paise or cents), currency, method } of the Razorpay payment; none for keys made in /admin.
export function newLicence({ sku, revit, tool, email, name, company, source, paymentId, orderId, userId, paid }) {
  const p = product(sku);
  if (!p) throw new Error('Unknown product ' + sku);
  const now = new Date();
  let expires = null;
  if (p.years) {
    const d = new Date(now);
    d.setUTCFullYear(d.getUTCFullYear() + p.years);
    expires = d.toISOString();
  }
  return {
    key: newKey(),
    sku,
    product: p.name,
    groups: p.groups,
    tools: tool ? [tool] : p.tools.slice(),
    revit: p.perVersion ? String(revit || '') : '*',
    seats: p.seats,
    machines: [],
    email,
    name: name || '',
    company: company || '',
    status: 'active',
    issued: now.toISOString(),
    expires,
    source: source || 'shop',
    paymentId: paymentId || '',
    orderId: orderId || '',
    userId: userId || '',
    paid: paid || null,
  };
}

// ------------------------------------------------------------------ signed licence file (checked offline by Revit)
// RSA-SHA256 (PKCS#1 v1.5), so .NET RSACryptoServiceProvider.VerifyData can check it inside Revit.
// The licence signing key from the LICENCE_PRIVATE_KEY setting, however it was pasted into Vercel: the one-line
// LICENCE_PRIVATE_KEY.txt (line breaks written as \n), the private_key.pem file (real line breaks), or a paste
// whose line breaks became spaces or vanished, that gained quotes or spaces around it, or that lost its BEGIN/END
// lines. The PEM is rebuilt from the base64 of the key. Never logs or returns the key.
let _key = { raw: null, key: null };
export function signingKey() {
  const raw = env('LICENCE_PRIVATE_KEY');
  if (_key.raw === raw) return _key.key;
  const s = raw.replace(/\\r/g, '').replace(/\\n/g, '\n');
  const m = /-----BEGIN ([A-Z ]+)-----([\s\S]*?)-----END \1-----/.exec(s);
  // Saved without its BEGIN/END lines (Vercel's dashboard did this once): what is left is still the key.
  const label = m ? m[1] : 'PRIVATE KEY';
  const body = (m ? m[2] : s).replace(/[^A-Za-z0-9+/=]/g, '');
  if (body.length < 100) {
    // Only the shape, never the content: enough to tell a wrong or cut-off paste.
    const shape = `${raw.length} characters, BEGIN line ${/-----BEGIN/.test(s) ? 'found' : 'missing'}, END line ${/-----END/.test(s) ? 'found' : 'missing'}`;
    throw new Error(`LICENCE_PRIVATE_KEY is not a private key (${shape}): paste the whole of LICENCE_PRIVATE_KEY.txt into Vercel`);
  }
  try {
    const pem = `-----BEGIN ${label}-----\n${body.match(/.{1,64}/g).join('\n')}\n-----END ${label}-----\n`;
    _key = { raw, key: crypto.createPrivateKey(pem) };
  } catch (e) {
    throw new Error('LICENCE_PRIVATE_KEY could not be read as a private key (' + e.message + '): paste LICENCE_PRIVATE_KEY.txt again');
  }
  return _key.key;
}

export const RECHECK_DAYS = 7;
export function signedFile(lic, machine) {
  const now = new Date();
  const checkAfter = new Date(now.getTime() + RECHECK_DAYS * 86400000).toISOString();
  const payload = {
    v: 1,
    type: 'licence',
    key: lic.key,
    sku: lic.sku,
    product: lic.product,
    groups: lic.groups,
    tools: lic.tools,
    revit: lic.revit,
    machine,
    email: lic.email,
    company: lic.company,
    expires: lic.expires,
    issued: now.toISOString(),
    check_after: checkAfter,
  };
  const body = Buffer.from(JSON.stringify(payload), 'utf8');
  const sig = crypto.sign('sha256', body, signingKey());
  return { payload: body.toString('base64'), sig: sig.toString('base64') };
}

// Trial file: signed like a licence, so the PC cannot change its dates.
export const TRIAL_DAYS = 30;
export function signedTrial(t) {
  const payload = {
    v: 1,
    type: 'trial',
    machine: t.machine,
    start: t.start,
    ends: t.ends,
    server_time: new Date().toISOString(),
  };
  const body = Buffer.from(JSON.stringify(payload), 'utf8');
  const sig = crypto.sign('sha256', body, signingKey());
  return { payload: body.toString('base64'), sig: sig.toString('base64') };
}

// Owner file: lets every tool run on one of the owner's own computers (checked by owner() in iilic_core.py).
// Made only on the owner's PC with scripts/make-owner-file.mjs; no API route ever issues one.
export const MACHINE_RE = /^[a-f0-9]{64}$/;
export function signedOwner(machine, label) {
  machine = String(machine || '')
    .trim()
    .toLowerCase();
  if (!MACHINE_RE.test(machine)) throw new Error('A computer ID is 64 characters, 0-9 and a-f.');
  const payload = {
    v: 1,
    type: 'owner',
    machine,
    label: cleanText(label, 60),
    issued: new Date().toISOString(),
  };
  const body = Buffer.from(JSON.stringify(payload), 'utf8');
  const sig = crypto.sign('sha256', body, signingKey());
  return { payload: body.toString('base64'), sig: sig.toString('base64') };
}

// ------------------------------------------------------------------ email (Resend)
export async function sendKeyEmail(lic) {
  const apiKey = process.env.RESEND_API_KEY;
  if (!apiKey) return { skipped: true };
  const from = env('MAIL_FROM', 'I&I BIM Tools <licence@i-and-i-bim.com>');
  const store = env('SHOP_URL', 'https://store.i-and-i-bim.com').trim().replace(/\/+$/, '');
  // A link, not an attachment: Gmail and most company mail servers block .exe attachments.
  const download = store + INSTALLER;
  const ver = lic.revit === '*' ? 'every supported Revit version' : 'Revit ' + lic.revit;
  const until = lic.expires
    ? 'Valid until ' + lic.expires.slice(0, 10) + '.'
    : 'This licence does not expire.';
  const text = [
    'Thank you for buying ' + lic.product + '.',
    '',
    'Your licence key:',
    '    ' + lic.key,
    '',
    'For: ' + ver + '. Use on ' + computers(lic.seats) + ' at a time. ' + until,
    '',
    '1. Install: download the I&I BIM Tools installer and run it. It needs pyRevit (free) in Revit.',
    '    ' + download,
    '2. Activate: in Revit open the I&I BIM Tools tab, click Licence, paste the key and click Activate.',
    'Moving to a new computer? Click Licence > Deactivate on the old one first.',
    '',
    'Keep this email: it is your proof of purchase.',
    'Help: ' + store,
    '',
    'I&I BIM Engineering Consultant, Kochi',
  ].join('\n');
  const html =
    '<div style="font-family:Arial,sans-serif;font-size:15px;color:#0E1A2B;line-height:1.5">' +
    '<p>Thank you for buying <b>' +
    esc(lic.product) +
    '</b>.</p>' +
    '<p>Your licence key:</p>' +
    '<p style="font-family:Consolas,monospace;font-size:20px;font-weight:bold;background:#F4F6F9;padding:12px 16px;border-radius:8px;display:inline-block">' +
    esc(lic.key) +
    '</p>' +
    '<p>For: ' +
    esc(ver) +
    '. Use on ' +
    computers(lic.seats) +
    ' at a time. ' +
    esc(until) +
    '</p>' +
    '<p><b>1. Install:</b> download the installer and run it. It needs pyRevit (free) in Revit.</p>' +
    '<p><a href="' +
    esc(download) +
    '" style="display:inline-block;background:#0E1A2B;color:#FFFFFF;text-decoration:none;font-weight:bold;padding:10px 18px;border-radius:8px">Download I&amp;I BIM Tools</a></p>' +
    '<p><b>2. Activate:</b> in Revit open the I&amp;I BIM Tools tab, click <b>Licence</b>, paste the key and click <b>Activate</b>.<br>' +
    'Moving to a new computer? Click Licence &gt; Deactivate on the old one first.</p>' +
    '<p>Keep this email: it is your proof of purchase.</p>' +
    '<p>Help: <a href="' + esc(store) + '">' + esc(store) + '</a></p>' +
    '<p style="color:#4A5568">I&amp;I BIM Engineering Consultant, Kochi</p></div>';
  const res = await fetch('https://api.resend.com/emails', {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
    // Replies go to the company inbox (Zoho), not to the sending address, which has no mailbox.
    body: JSON.stringify({
      from,
      to: [lic.email],
      reply_to: env('REPLY_TO', 'info@i-and-i-bim.com'),
      subject: 'Your I&I BIM Tools licence key',
      text,
      html,
    }),
  });
  if (!res.ok) throw new Error('Resend ' + res.status + ': ' + (await res.text()).slice(0, 200));
  return { sent: true };
}
// Sends a plain-text email to the team (CONTACT_TO, comma-separated) through Resend.
// Returns { skipped: true } when Resend or CONTACT_TO is not set up; throws if Resend refuses.
export async function emailTeam({ subject, text, replyTo }) {
  const apiKey = process.env.RESEND_API_KEY;
  const to = String(process.env.CONTACT_TO || '')
    .split(',')
    .map((x) => x.trim())
    .filter(Boolean);
  if (!apiKey || !to.length) return { skipped: true };
  const res = await fetch('https://api.resend.com/emails', {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      from: env('MAIL_FROM', 'I&I BIM Tools <licence@i-and-i-bim.com>'),
      to,
      ...(replyTo ? { reply_to: replyTo } : {}),
      subject,
      text,
    }),
  });
  if (!res.ok) throw new Error('Resend ' + res.status + ': ' + (await res.text()).slice(0, 200));
  return { sent: true };
}
function esc(s) {
  return String(s).replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
}

// ------------------------------------------------------------------ Razorpay
export function razorpayAuth() {
  return (
    'Basic ' +
    Buffer.from(env('RAZORPAY_KEY_ID').trim() + ':' + env('RAZORPAY_KEY_SECRET').trim()).toString('base64')
  );
}
export function webhookSignatureOk(rawBody, signature) {
  if (!signature) return false;
  const expected = crypto
    .createHmac('sha256', env('RAZORPAY_WEBHOOK_SECRET').trim()) // spaces copied around the setting are ignored
    .update(rawBody)
    .digest('hex');
  const a = Buffer.from(expected, 'utf8');
  const b = Buffer.from(String(signature), 'utf8');
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}
export function adminOk(req) {
  // Spaces or line breaks copied around the password (in the form or in the Vercel setting) are ignored.
  const given = (req.headers.get('x-admin-token') || '').trim();
  const want = env('ADMIN_TOKEN').trim();
  const a = crypto.createHash('sha256').update(given).digest();
  const b = crypto.createHash('sha256').update(want).digest();
  return want.length >= 16 && crypto.timingSafeEqual(a, b);
}
// Says what is wrong with the ADMIN_TOKEN setting itself (never its value), so a bad setting is not
// mistaken for a mistyped password.
export function adminSettingProblem() {
  const want = String(process.env.ADMIN_TOKEN || '').trim();
  if (!want) return 'The ADMIN_TOKEN setting is missing on the server.';
  if (want.length < 16)
    return 'The ADMIN_TOKEN setting is shorter than 16 characters, so it is not accepted. Set a longer one.';
  return '';
}
