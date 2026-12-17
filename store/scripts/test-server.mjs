// Offline test of the whole flow with fake Razorpay / Resend / storage:  npm test
import crypto from 'node:crypto';
import assert from 'node:assert/strict';
import { setStore, signedOwner, supabaseStore, setInserter, supabaseInserter } from '../lib/server/core.js';
import createOrder from '../lib/server/handlers/create-order.js';
import webhook from '../lib/server/handlers/razorpay-webhook.js';
import licence from '../lib/server/handlers/licence.js';
import admin from '../lib/server/handlers/admin.js';
import catalog from '../lib/server/handlers/catalog.js';
import contact from '../lib/server/handlers/contact.js';
import enquiry from '../lib/server/handlers/enquiry.js';

// ---- fake storage
const mem = new Map();
setStore({
  async get(k) {
    return mem.has(k) ? JSON.parse(mem.get(k)) : null;
  },
  async setJSON(k, v) {
    mem.set(k, JSON.stringify(v));
  },
  async list({ prefix }) {
    return { blobs: [...mem.keys()].filter((k) => k.startsWith(prefix)).map((key) => ({ key })) };
  },
});

// ---- keys and env
const { privateKey, publicKey } = crypto.generateKeyPairSync('rsa', { modulusLength: 2048 });
process.env.LICENCE_PRIVATE_KEY = privateKey.export({ type: 'pkcs8', format: 'pem' }).replace(/\n/g, '\\n');
process.env.RAZORPAY_KEY_ID = 'rzp_test_abc';
process.env.RAZORPAY_KEY_SECRET = 'secret';
process.env.RAZORPAY_WEBHOOK_SECRET = 'whsec';
process.env.RESEND_API_KEY = 're_test';
process.env.ADMIN_TOKEN = 'a-very-long-admin-password';
process.env.SUPABASE_URL = 'https://abc.supabase.co';
process.env.SUPABASE_SECRET_KEY = 'sb_secret_test';

// ---- fake Supabase sign-in: token -> account (as /auth/v1/user answers)
const ACCOUNTS = {
  'tok-buyer': {
    id: 'user-1',
    email: 'Buyer@Firm.in',
    email_confirmed_at: '2026-12-01T00:00:00Z',
    user_metadata: { full_name: 'Anu Buyer' },
  },
  'tok-unconfirmed': { id: 'user-2', email: 'new@firm.in', email_confirmed_at: null },
};
let authDown = false;
const authSeen = [];
const BUYER = { authorization: 'Bearer tok-buyer' };

// ---- fake fetch
const mails = [];
let lastOrder;
globalThis.fetch = async (url, opt = {}) => {
  if (url === 'https://api.razorpay.com/v1/orders') {
    lastOrder = Object.assign({ id: 'order_' + Date.now() }, JSON.parse(opt.body));
    return new Response(JSON.stringify(lastOrder), { status: 200 });
  }
  if (url.startsWith('https://api.razorpay.com/v1/orders/'))
    return new Response(JSON.stringify(lastOrder), { status: 200 });
  if (url === 'https://api.resend.com/emails') {
    mails.push(JSON.parse(opt.body));
    return new Response('{"id":"m1"}', { status: 200 });
  }
  if (url === 'https://abc.supabase.co/auth/v1/user') {
    authSeen.push(opt.headers);
    if (authDown) return new Response('{}', { status: 503 });
    const a = ACCOUNTS[String(opt.headers.Authorization).replace('Bearer ', '')];
    return a ? Response.json(a) : new Response('{"msg":"invalid JWT"}', { status: 401 });
  }
  throw new Error('unexpected fetch ' + url);
};
const post = (fn, body, headers = {}) =>
  fn(
    new Request('https://x/api', {
      method: 'POST',
      headers: Object.assign({ 'content-type': 'application/json' }, headers),
      body: typeof body === 'string' ? body : JSON.stringify(body),
    }),
  );
const J = async (r) => ({ status: r.status, body: await r.json() });

// 1 catalog
let r = await J(await catalog(new Request('https://x/api/catalog')));
assert.equal(r.status, 200);
assert.ok(r.body.products.find((p) => p.sku === 'PRO'));

// 2 order: needs a Google sign-in; browser cannot choose the price or the licence email
r = await J(await post(createOrder, { sku: 'PRO', revit: '2026', email: 'buyer@firm.in' }));
assert.equal(r.status, 401, 'not signed in');
assert.match(r.body.error, /sign in/i);
r = await J(await post(createOrder, { sku: 'PRO', revit: '2026' }, { authorization: 'Bearer forged' }));
assert.equal(r.status, 401, 'token Supabase does not know');
r = await J(
  await post(createOrder, { sku: 'PRO', revit: '2026' }, { authorization: 'Bearer tok-unconfirmed' }),
);
assert.equal(r.status, 401, 'account without a confirmed email');
authDown = true;
r = await J(await post(createOrder, { sku: 'PRO', revit: '2026' }, BUYER));
authDown = false;
assert.equal(r.status, 502, 'Supabase down is not "not signed in"');
r = await J(await post(createOrder, { sku: 'PRO', revit: '2024' }, BUYER));
assert.equal(r.status, 200, 'Revit 2024 on sale');
// tools with their own price: sold at that price, and not as "any other single tool" at $19
r = await J(await post(createOrder, { sku: 'TOOL_BEP', revit: '2026', currency: 'USD' }, BUYER));
assert.equal(r.status, 200);
assert.equal(r.body.amount, 4900, 'BEP tool $49');
r = await J(await post(createOrder, { sku: 'TOOL', revit: '2026', tool: 'a00' }, BUYER));
assert.equal(r.status, 400, 'A00 not sold as a $19 single tool');
assert.ok(r.body.error.includes('BEP tool'));
r = await J(await post(createOrder, { sku: 'TOOL', revit: '2026', tool: 'B14', currency: 'USD' }, BUYER));
assert.equal(r.body.amount, 1900, 'any other tool $19');
r = await J(
  await post(
    createOrder,
    { sku: 'PRO', revit: '2026', email: 'someone-else@evil.in', name: '', currency: 'INR', amount: 1 },
    BUYER,
  ),
);
assert.equal(r.status, 200);
assert.equal(r.body.amount, 1499900);
assert.equal(r.body.email, 'buyer@firm.in', 'email from the Google account, not the form');
assert.equal(lastOrder.notes.email, 'buyer@firm.in');
assert.equal(lastOrder.notes.user_id, 'user-1');
assert.equal(lastOrder.notes.name, 'Anu Buyer', 'name from Google when the form has none');
const authCall = authSeen[authSeen.length - 1];
assert.equal(authCall.apikey, 'sb_secret_test');
assert.equal(authCall.Authorization, 'Bearer tok-buyer');
r = await J(await post(createOrder, { sku: 'PRO', email: 'x@y.in' }, BUYER));
assert.equal(r.status, 400, 'needs revit version');
r = await J(await post(createOrder, { sku: 'NOPE', email: 'x@y.in' }, BUYER));
assert.equal(r.status, 400);
const fetchBefore = globalThis.fetch;
globalThis.fetch = async (url, opt) => {
  if (url === 'https://api.razorpay.com/v1/orders') throw new TypeError('fetch failed');
  return fetchBefore(url, opt);
};
r = await J(await post(createOrder, { sku: 'PRO', revit: '2026' }, BUYER));
globalThis.fetch = fetchBefore;
assert.equal(r.status, 502, 'Razorpay unreachable: a clear error, not a crash');

// 3 webhook: bad signature refused, good one makes one key and one email
const event = JSON.stringify({
  event: 'payment.captured',
  payload: {
    payment: {
      entity: {
        id: 'pay_1',
        order_id: lastOrder.id,
        amount: 1499900,
        currency: 'INR',
        email: 'buyer@firm.in',
        notes: {},
      },
    },
  },
});
process.env.RAZORPAY_WEBHOOK_SECRET = ' whsec\n'; // spaces / line break copied into the setting
r = await J(await post(webhook, event, { 'x-razorpay-signature': 'bad' }));
assert.equal(r.status, 401);
const sig = crypto.createHmac('sha256', 'whsec').update(event).digest('hex');
r = await J(await post(webhook, event, { 'x-razorpay-signature': sig }));
assert.equal(r.status, 200);
assert.equal(r.body.ok, true);
r = await J(await post(webhook, event, { 'x-razorpay-signature': sig }));
assert.equal(r.body.repeat, true, 'same payment twice = one key');
assert.equal(mails.length, 1);
const key = mails[0].text.match(/IIBT-[A-Z0-9-]+/)[0];
console.log('key emailed:', key, 'to', mails[0].to[0]);
const dl = 'https://store.i-and-i-bim.com/downloads/I_and_I_BIM_Tools_Installer_2.0.0.exe';
assert.ok(mails[0].text.includes(dl) && mails[0].html.includes('href="' + dl + '"'), 'licence email links the installer');
assert.equal(JSON.parse(mem.get('lic/' + key)).userId, 'user-1', 'licence linked to the Google account');

// underpaid payment is not licensed
const low = JSON.stringify({
  event: 'payment.captured',
  payload: {
    payment: {
      entity: {
        id: 'pay_low',
        amount: 100,
        currency: 'INR',
        notes: { sku: 'PRO', email: 'a@b.in', revit: '2026' },
      },
    },
  },
});
r = await J(
  await post(webhook, low, {
    'x-razorpay-signature': crypto.createHmac('sha256', 'whsec').update(low).digest('hex'),
  }),
);
assert.equal(r.body.ok, false);

// 4 activation, offline signature check, seats, wrong Revit, deactivate
const m1 = 'a'.repeat(64),
  m2 = 'b'.repeat(64),
  m3 = 'c'.repeat(64);
r = await J(await post(licence, { action: 'activate', key, machine: m1, revit: '2026', pc: 'PC1' }));
assert.equal(r.status, 200);
const file = r.body.file;
assert.ok(
  crypto.verify('sha256', Buffer.from(file.payload, 'base64'), publicKey, Buffer.from(file.sig, 'base64')),
  'signature ok',
);
const tampered = JSON.parse(Buffer.from(file.payload, 'base64'));
tampered.groups = 'ABCDEF';
tampered.expires = null;
tampered.machine = m3;
assert.ok(
  !crypto.verify('sha256', Buffer.from(JSON.stringify(tampered)), publicKey, Buffer.from(file.sig, 'base64')),
  'edited file rejected',
);
r = await J(await post(licence, { action: 'activate', key, machine: m1, revit: '2026' }));
assert.equal(r.body.used, 1, 'same PC again uses no extra seat');
r = await J(await post(licence, { action: 'activate', key, machine: m2, revit: '2026' }));
assert.equal(r.body.used, 2);
r = await J(await post(licence, { action: 'activate', key, machine: m3, revit: '2026' }));
assert.equal(r.status, 403, 'third PC refused');
r = await J(await post(licence, { action: 'activate', key, machine: m1, revit: '2025' }));
assert.equal(r.status, 403, 'wrong Revit refused');
r = await J(await post(licence, { action: 'deactivate', key, machine: m2 }));
assert.equal(r.body.used, 1);
r = await J(await post(licence, { action: 'activate', key, machine: m3, revit: '2026' }));
assert.equal(r.status, 200, 'seat freed');
r = await J(await post(licence, { action: 'activate', key: 'IIBT-NOPE0-NOPE0-NOPE0-NOPE0', machine: m1 }));
assert.equal(r.status, 404);

// 5 admin
r = await J(await post(admin, { action: 'list' }, { 'x-admin-token': 'wrong' }));
assert.equal(r.status, 401);
const A = { 'x-admin-token': 'a-very-long-admin-password' };
r = await J(await post(admin, { action: 'list' }, { 'x-admin-token': '  a-very-long-admin-password ' }));
assert.equal(r.status, 200, 'spaces around the typed password are ignored');
process.env.ADMIN_TOKEN = 'a-very-long-admin-password\n';
r = await J(await post(admin, { action: 'list' }, A));
assert.equal(r.status, 200, 'a line break saved after the password in the setting is ignored');
process.env.ADMIN_TOKEN = 'a-very-long-admin-password';
process.env.ADMIN_TOKEN = 'short';
r = await J(await post(admin, { action: 'list' }, { 'x-admin-token': 'short' }));
assert.equal(r.status, 500);
assert.match(r.body.error, /shorter than 16/, 'too-short setting is reported, not wrong password');
process.env.ADMIN_TOKEN = 'a-very-long-admin-password';
r = await J(
  await post(
    admin,
    {
      action: 'create',
      sku: 'OFFICE',
      revit: '2026',
      email: 'bim@office.in',
      company: 'Office Ltd',
      send: true,
    },
    A,
  ),
);
assert.equal(r.status, 200);
assert.equal(r.body.licence.seats, 10);
assert.equal(mails.length, 2);
r = await J(await post(admin, { action: 'create', sku: 'YEAR', email: 'y@y.in' }, A));
assert.equal(r.body.licence.revit, '*');
assert.ok(r.body.licence.expires);
r = await J(await post(admin, { action: 'list' }, A));
assert.equal(r.body.licences.length, 3);
r = await J(await post(admin, { action: 'revoke', key }, A));
assert.equal(r.body.licence.status, 'revoked');
r = await J(await post(licence, { action: 'refresh', key, machine: m1, revit: '2026' }));
assert.equal(r.status, 403, 'cancelled key stops');
r = await J(await post(admin, { action: 'problems' }, A));
assert.equal(r.body.problems.length, 1, 'underpaid payment logged');

// 6 trial registered on the server: same start date however often it is asked for
const tm = 'd'.repeat(64);
r = await J(await post(licence, { action: 'trial', machine: tm, pc: 'PC9' }));
assert.equal(r.status, 200);
const t1 = JSON.parse(Buffer.from(r.body.file.payload, 'base64'));
assert.ok(
  crypto.verify(
    'sha256',
    Buffer.from(r.body.file.payload, 'base64'),
    publicKey,
    Buffer.from(r.body.file.sig, 'base64'),
  ),
);
assert.equal(t1.type, 'trial');
assert.equal(Math.round((new Date(t1.ends) - new Date(t1.start)) / 86400000), 30);
await new Promise((res) => setTimeout(res, 20));
r = await J(await post(licence, { action: 'trial', machine: tm })); // file deleted on the PC, asks again
const t2 = JSON.parse(Buffer.from(r.body.file.payload, 'base64'));
assert.equal(t2.start, t1.start, 'trial does not restart');
assert.equal(t2.ends, t1.ends);
const fake = Object.assign({}, t1, { ends: '2099-01-01T00:00:00Z' });
assert.ok(
  !crypto.verify(
    'sha256',
    Buffer.from(JSON.stringify(fake)),
    publicKey,
    Buffer.from(r.body.file.sig, 'base64'),
  ),
  'edited trial end rejected',
);
r = await J(await post(licence, { action: 'trial', machine: 'short' }));
assert.equal(r.status, 400);

// 7 owner file: signed for one computer, cannot be edited, never handed out by the API
const om = 'e'.repeat(64);
const owner = signedOwner(om.toUpperCase(), 'Office PC 1');
const op = JSON.parse(Buffer.from(owner.payload, 'base64'));
assert.equal(op.type, 'owner');
assert.equal(op.machine, om, 'computer id stored in lower case');
assert.equal(op.label, 'Office PC 1');
assert.ok(
  crypto.verify('sha256', Buffer.from(owner.payload, 'base64'), publicKey, Buffer.from(owner.sig, 'base64')),
);
const moved = Object.assign({}, op, { machine: 'f'.repeat(64) });
assert.ok(
  !crypto.verify('sha256', Buffer.from(JSON.stringify(moved)), publicKey, Buffer.from(owner.sig, 'base64')),
  'owner file for another computer rejected',
);
assert.throws(() => signedOwner('short'), /64 characters/);
assert.throws(() => signedOwner(''), /64 characters/);
for (const action of ['owner', 'activate', 'trial']) {
  r = await J(await post(licence, { action, machine: om, key }));
  if (r.body.file)
    assert.notEqual(
      JSON.parse(Buffer.from(r.body.file.payload, 'base64')).type,
      'owner',
      'API never issues owner files',
    );
}

// 8 contact form: emails the owner with Reply-To = customer; spam trap; validation; not set up
process.env.CONTACT_TO = 'owner@i-and-i-bim.com';
const before = mails.length;
r = await J(
  await post(contact, {
    name: 'Anu',
    email: 'Anu@Firm.in',
    company: 'Firm',
    topic: 'Office licence quote',
    message: 'Line 1\nLine 2',
    'bot-field': '',
  }),
);
assert.equal(r.status, 200);
const m = mails[mails.length - 1];
assert.deepEqual(m.to, ['owner@i-and-i-bim.com']);
assert.equal(m.reply_to, 'anu@firm.in');
assert.ok(m.text.includes('Line 1\nLine 2') && m.subject.includes('Office licence quote'));
r = await J(await post(contact, { name: 'Bot', email: 'b@b.in', message: 'spam', 'bot-field': 'x' }));
assert.equal(r.status, 200);
assert.equal(mails.length, before + 1, 'spam trap: no email');
r = await J(await post(contact, { name: 'Anu', email: 'not-an-email', message: 'hi' }));
assert.equal(r.status, 400);
r = await J(await post(contact, { name: '', email: 'a@b.in', message: 'hi' }));
assert.equal(r.status, 400);
r = await J(await post(contact, { name: 'Anu', email: 'a@b.in', message: '' }));
assert.equal(r.status, 400);
delete process.env.CONTACT_TO;
r = await J(await post(contact, { name: 'Anu', email: 'a@b.in', message: 'hi' }));
assert.equal(r.status, 503, 'not set up yet');

// 9 Supabase store: REST calls against a stand-in for Supabase's API (PostgREST)
function fakeSupabase() {
  const rows = new Map();
  const seen = [];
  const fetchFn = async (url, init = {}) => {
    const u = new URL(url);
    const h = init.headers || {};
    seen.push({ method: init.method || 'GET', path: u.pathname, h });
    assert.equal(u.pathname, '/rest/v1/iilicence_records');
    if ((init.method || 'GET') === 'POST') {
      assert.ok(String(h.Prefer).includes('resolution=merge-duplicates'), 'upsert');
      assert.equal(u.searchParams.get('on_conflict'), 'key');
      const b = JSON.parse(init.body);
      rows.set(b.key, b.value);
      return new Response(null, { status: 201 });
    }
    const k = u.searchParams.get('key');
    if (k.startsWith('eq.')) {
      const key = k.slice(3);
      return Response.json(rows.has(key) ? [{ value: rows.get(key) }] : []);
    }
    assert.ok(k.startsWith('like.') && k.endsWith('*'));
    const prefix = k.slice(5, -1);
    const limit = Number(u.searchParams.get('limit'));
    const offset = Number(u.searchParams.get('offset'));
    const keys = [...rows.keys()].filter((x) => x.startsWith(prefix)).sort();
    return Response.json(keys.slice(offset, offset + limit).map((key) => ({ key })));
  };
  return { rows, seen, fetchFn };
}
let fsb = fakeSupabase();
let sb = supabaseStore({ url: 'https://abc.supabase.co/', key: 'sb_secret_test', fetch: fsb.fetchFn });
await sb.setJSON('lic/A', { key: 'A' });
await sb.setJSON('lic/A', { key: 'A', status: 'revoked' }); // same key again = update
assert.deepEqual(await sb.get('lic/A'), { key: 'A', status: 'revoked' });
assert.equal(await sb.get('lic/none'), null);
assert.equal(fsb.seen[0].h.apikey, 'sb_secret_test');
assert.equal(fsb.seen[0].h.Authorization, undefined, 'new secret keys go in apikey only');
for (let i = 0; i < 2005; i++) await sb.setJSON('trial/' + String(i).padStart(4, '0'), { i });
await sb.setJSON('pay/x', { key: 'A' });
assert.equal((await sb.list({ prefix: 'trial/' })).blobs.length, 2005, 'listing reads every page');
assert.deepEqual((await sb.list({ prefix: 'lic/' })).blobs, [{ key: 'lic/A' }]);
fsb = fakeSupabase();
sb = supabaseStore({ url: 'https://abc.supabase.co', key: 'eyJhbGciOi.legacy', fetch: fsb.fetchFn });
await sb.get('lic/A');
assert.equal(
  fsb.seen[0].h.Authorization,
  'Bearer eyJhbGciOi.legacy',
  'legacy service_role JWT also in Authorization',
);
// the whole licence flow on the Supabase store: buy -> webhook -> activate
fsb = fakeSupabase();
setStore(supabaseStore({ url: 'https://abc.supabase.co', key: 'sb_secret_test', fetch: fsb.fetchFn }));
r = await J(await post(admin, { action: 'create', sku: 'PRO', revit: '2026', email: 's@b.in' }, A));
const sbKey = r.body.licence.key;
assert.ok(fsb.rows.has('lic/' + sbKey), 'licence stored as a row');
r = await J(await post(licence, { action: 'activate', key: sbKey, machine: m1, revit: '2026' }));
assert.equal(r.status, 200);
assert.equal(fsb.rows.get('lic/' + sbKey).machines.length, 1);
r = await J(await post(admin, { action: 'list' }, A));
assert.equal(r.body.licences.length, 1);

// 10 website enquiries: saved as rows; only from the company website; spam trap; validation; email is extra
const saved = [];
let failInsert = false;
setInserter(async (table, row) => {
  if (failInsert) throw new Error('Supabase 404: relation "public.enquiries" does not exist');
  saved.push({ table, row });
});
const SITE = { origin: 'https://i-and-i-bim.com' };
const goodEnquiry = {
  name: ' Anu ',
  contact: 'Anu@Firm.in',
  company: 'Firm',
  service: 'MEP coordination',
  project: 'Office, Kochi',
  message: 'Need clash detection\nfor 3 floors <b>',
  page: 'https://i-and-i-bim.com/#contact',
  website: '',
};
let res = await post(enquiry, goodEnquiry, SITE);
assert.equal(res.status, 200);
assert.equal(res.headers.get('access-control-allow-origin'), 'https://i-and-i-bim.com');
assert.equal(saved.length, 1);
assert.equal(saved[0].table, 'enquiries');
assert.deepEqual(saved[0].row, {
  name: 'Anu',
  contact: 'Anu@Firm.in',
  company: 'Firm',
  service: 'MEP coordination',
  project: 'Office, Kochi',
  message: 'Need clash detection\nfor 3 floors  b',
  page: 'https://i-and-i-bim.com/#contact',
});
// optional fields left empty are saved as empty (null), not as ""
await post(
  enquiry,
  { name: 'B', contact: '9526004440', message: 'Hi' },
  { origin: 'https://www.i-and-i-bim.com' },
);
assert.deepEqual(saved[1].row, {
  name: 'B',
  contact: '9526004440',
  company: null,
  service: null,
  project: null,
  message: 'Hi',
  page: null,
});
// the browser's cross-site check before the POST
res = await enquiry(new Request('https://x/api/enquiry', { method: 'OPTIONS', headers: SITE }));
assert.equal(res.status, 204);
assert.equal(res.headers.get('access-control-allow-origin'), 'https://i-and-i-bim.com');
assert.match(res.headers.get('access-control-allow-headers'), /content-type/);
// other sites, and requests with no site at all, are refused and nothing is saved
for (const h of [{ origin: 'https://evil.example' }, {}]) {
  res = await post(enquiry, goodEnquiry, h);
  assert.equal(res.status, 403);
  assert.equal(res.headers.get('access-control-allow-origin'), null);
}
res = await enquiry(
  new Request('https://x/api/enquiry', { method: 'OPTIONS', headers: { origin: 'https://evil.example' } }),
);
assert.equal(res.status, 403);
process.env.ENQUIRY_ORIGINS = 'http://localhost:3000';
assert.equal(
  (await post(enquiry, goodEnquiry, { origin: 'http://localhost:3000' })).status,
  200,
  'extra origin',
);
delete process.env.ENQUIRY_ORIGINS;
assert.equal(saved.length, 3);
// spam trap and missing fields: nothing saved
assert.equal((await post(enquiry, { ...goodEnquiry, website: 'http://spam' }, SITE)).status, 200);
for (const miss of ['name', 'contact', 'message'])
  assert.equal((await post(enquiry, { ...goodEnquiry, [miss]: '  ' }, SITE)).status, 400, 'needs ' + miss);
assert.equal((await post(enquiry, 'not json', SITE)).status, 400);
assert.equal(saved.length, 3);
// email to the team when Resend is set up, with Reply-To only when the contact is an email address
process.env.CONTACT_TO = 'info@i-and-i-bim.com, owner@i-and-i-bim.com';
const mailsBefore = mails.length;
await post(enquiry, goodEnquiry, SITE);
let em = mails[mails.length - 1];
assert.equal(mails.length, mailsBefore + 1);
assert.deepEqual(em.to, ['info@i-and-i-bim.com', 'owner@i-and-i-bim.com']);
assert.equal(em.reply_to, 'anu@firm.in');
assert.ok(em.subject.includes('MEP coordination') && em.text.includes('Need clash detection\nfor 3 floors'));
await post(enquiry, { ...goodEnquiry, contact: '+91 95260 04440' }, SITE);
assert.equal(mails[mails.length - 1].reply_to, undefined, 'phone number: no Reply-To');
// a refused email does not fail the enquiry: it is already saved
const realFetch = globalThis.fetch;
globalThis.fetch = async () => new Response('domain not verified', { status: 403 });
res = await post(enquiry, goodEnquiry, SITE);
globalThis.fetch = realFetch;
assert.equal(res.status, 200);
assert.equal(saved.length, 6);
delete process.env.CONTACT_TO;
// no email when Resend is not set up; the row is still saved
const mailsNow = mails.length;
assert.equal((await post(enquiry, goodEnquiry, SITE)).status, 200);
assert.equal(mails.length, mailsNow);
assert.equal(saved.length, 7);
// Supabase down or the table missing: the visitor is told it was not saved
failInsert = true;
res = await post(enquiry, goodEnquiry, SITE);
assert.equal(res.status, 502);
assert.equal(
  res.headers.get('access-control-allow-origin'),
  'https://i-and-i-bim.com',
  'site can read the error',
);
failInsert = false;
// the real inserter: one POST to /rest/v1/enquiries with the secret key
const sentRows = [];
const ins = supabaseInserter({
  url: 'https://abc.supabase.co/',
  key: 'sb_secret_test',
  fetch: async (url, init) => {
    sentRows.push({ url, init });
    return new Response(null, { status: 201 });
  },
});
await ins('enquiries', { name: 'A' });
assert.equal(sentRows[0].url, 'https://abc.supabase.co/rest/v1/enquiries');
assert.equal(sentRows[0].init.method, 'POST');
assert.equal(sentRows[0].init.headers.apikey, 'sb_secret_test');
assert.equal(sentRows[0].init.headers.Prefer, 'return=minimal');
assert.deepEqual(JSON.parse(sentRows[0].init.body), { name: 'A' });
const badIns = supabaseInserter({
  url: 'https://abc.supabase.co',
  key: 'k',
  fetch: async () => new Response('{"message":"relation does not exist"}', { status: 404 }),
});
await assert.rejects(badIns('enquiries', {}), /Supabase 404/);

console.log('ALL SERVER TESTS PASSED');
