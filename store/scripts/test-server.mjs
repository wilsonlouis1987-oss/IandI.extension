// Offline test of the whole flow with fake Razorpay / Resend / storage:  npm test
import crypto from 'node:crypto';
import assert from 'node:assert/strict';
import { setStore, signedOwner, supabaseStore, setInserter, supabaseInserter, getJSON } from '../lib/server/core.js';
import createOrder from '../lib/server/handlers/create-order.js';
import webhook from '../lib/server/handlers/razorpay-webhook.js';
import licence from '../lib/server/handlers/licence.js';
import admin from '../lib/server/handlers/admin.js';
import catalog from '../lib/server/handlers/catalog.js';
import contact from '../lib/server/handlers/contact.js';
import enquiry from '../lib/server/handlers/enquiry.js';
import { CATALOG } from '../lib/server/catalog.js';
import { existsSync, readFileSync } from 'node:fs';
import { readToolIds, ribbonButtons, TAB } from './tool-ids.mjs';
import { TOOL_IDS } from '../lib/server/tool-ids.js';

// ---- fake storage
const mem = new Map();
const memStore = {
  async get(k) {
    return mem.has(k) ? JSON.parse(mem.get(k)) : null;
  },
  async setJSON(k, v) {
    mem.set(k, JSON.stringify(v));
  },
  async claim(k, v) {
    if (mem.has(k)) return false;
    mem.set(k, JSON.stringify(v));
    return true;
  },
  async replace(k, v, was) {
    if (!mem.has(k) || (JSON.parse(mem.get(k))._v || 0) !== was) return false;
    mem.set(k, JSON.stringify(v));
    return true;
  },
  async list({ prefix }) {
    const keys = [...mem.keys()].filter((k) => k.startsWith(prefix));
    return { blobs: keys.map((key) => ({ key, value: JSON.parse(mem.get(key)) })) };
  },
};
setStore(memStore);
// Runs `meanwhile` right after the next read of key, before the request that read it saves: the moment
// where another request's change used to be lost.
function onNextRead(key, meanwhile) {
  const get = memStore.get;
  memStore.get = async (k) => {
    const v = await get(k);
    if (k === key) {
      memStore.get = get;
      await meanwhile();
    }
    return v;
  };
}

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
const mailedBeforeSaved = [];
let lastOrder;
const orders = new Map();
globalThis.fetch = async (url, opt = {}) => {
  if (url === 'https://api.razorpay.com/v1/orders') {
    lastOrder = Object.assign({ id: 'order_' + (orders.size + 1) }, JSON.parse(opt.body));
    orders.set(lastOrder.id, lastOrder);
    return new Response(JSON.stringify(lastOrder), { status: 200 });
  }
  if (url.startsWith('https://api.razorpay.com/v1/orders/')) {
    const o = orders.get(decodeURIComponent(url.split('/').pop()));
    return o ? Response.json(o) : new Response('{"error":"not found"}', { status: 404 });
  }
  if (url === 'https://api.resend.com/emails') {
    const m = JSON.parse(opt.body);
    // a licence email may go out only once its licence is saved in the database (checked at the end:
    // an error thrown here would be caught by the code that sends the email)
    const k = m.subject.includes('licence key') && m.text.match(/IIBT-[A-Z0-9-]+/)[0];
    if (k && !(await getJSON('lic/' + k))) mailedBeforeSaved.push(k);
    mails.push(m);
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
// single tools: the order (and so the licence) carries the exact ID the Revit extension checks
const toolOrder = async (tool) => J(await post(createOrder, { sku: 'TOOL', revit: '2026', tool }, BUYER));
for (const [typed, id] of [
  ['d03a', 'D03a'],
  ['D03A', 'D03a'],
  [' Ceiling From Rooms ', 'Ceiling from Rooms'],
  ['A14.05', 'A14'],
  ['door schedule', 'Door Schedule'],
]) {
  r = await toolOrder(typed);
  assert.equal(r.status, 200, typed);
  assert.equal(lastOrder.notes.tool, id, typed + ' -> ' + id);
}
r = await toolOrder('B99');
assert.equal(r.status, 400);
assert.match(r.body.error, /No tool has the code "B99"/, 'unknown code refused before paying');
r = await toolOrder('MGR');
assert.match(r.body.error, /shared by several tools/, 'a code several tools share needs the name');
r = await toolOrder('e05');
assert.equal(lastOrder.notes.tool, 'Revit Version Converter', 'a tool checked by its button name');
r = await toolOrder('Folder Structure');
assert.match(r.body.error, /Folder System/, 'Folder Structure has its own price');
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
        // set by the buyer's browser, so it can be anything: never used
        notes: { sku: 'TOOL', tool: 'A00', revit: '2027', email: 'thief@evil.in' },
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
const lic1 = JSON.parse(mem.get('lic/' + key));
assert.equal(lic1.userId, 'user-1', 'licence linked to the Google account');
assert.deepEqual(
  [lic1.sku, lic1.revit, lic1.email, lic1.tools.length, lic1.paymentId, lic1.orderId],
  ['PRO', '2026', 'buyer@firm.in', 0, 'pay_1', lastOrder.id],
  "the browser's payment notes are ignored: what was bought comes from the order",
);
assert.equal(mails[0].to[0], 'buyer@firm.in');
assert.equal(mails[0].reply_to, 'info@i-and-i-bim.com', 'replies to the licence email reach the company inbox');
assert.deepEqual(lic1.paid, { amount: 1499900, currency: 'INR', method: '' }, 'amount paid saved on the licence');

// webhook edge cases. hook() sends a signed event; paid() is a captured payment of a whole order.
const hook = async (ev) => {
  const s = JSON.stringify(ev);
  return J(await post(webhook, s, { 'x-razorpay-signature': crypto.createHmac('sha256', 'whsec').update(s).digest('hex') }));
};
const paid = (id, o, extra = {}) => ({
  event: 'payment.captured',
  payload: { payment: { entity: { id, order_id: o.id, amount: o.amount, currency: o.currency, notes: {}, ...extra } } },
});
const licsFor = (payId) => [...mem.keys()].filter((k) => k.startsWith('lic/') && JSON.parse(mem.get(k)).paymentId === payId);
const newOrder = async (b) => {
  const res = await J(await post(createOrder, b, BUYER));
  assert.equal(res.status, 200);
  return orders.get(res.body.order_id);
};

// underpaid, wrong currency, no order: logged, no licence
const o2 = await newOrder({ sku: 'PRO', revit: '2026' });
r = await hook(paid('pay_low', o2, { amount: 100 }));
assert.equal(r.body.ok, false);
assert.match(JSON.parse(mem.get('problem/pay_low')).reason, /below the order/);
r = await hook(paid('pay_usd', o2, { currency: 'USD' }));
assert.equal(r.body.ok, false, 'paid in another currency than the order');
r = await hook(paid('pay_noorder', { id: undefined, amount: 1499900, currency: 'INR' }));
assert.equal(r.body.ok, false);
assert.equal(licsFor('pay_low').length + licsFor('pay_usd').length + licsFor('pay_noorder').length, 0);

// the price changes after the order was made (e.g. launch price ends): the buyer still gets the licence
CATALOG.PRO.inr = 1999900;
r = await hook(paid('pay_old_price', o2));
CATALOG.PRO.inr = 1499900;
assert.equal(r.body.ok, true, 'paid the price of the order');
assert.equal(licsFor('pay_old_price').length, 1);

// a second payment on the same order: no second licence, logged for a refund
r = await hook(paid('pay_second', o2));
assert.equal(r.body.ok, false);
assert.equal(licsFor('pay_second').length, 0);
assert.match(JSON.parse(mem.get('problem/dup-pay_second')).reason, /second payment.*refund/);

// Razorpay sends the same event twice at the same moment: one licence, one email
const o3 = await newOrder({ sku: 'PACK_E', revit: '2026', currency: 'USD' });
const mailsBeforeRace = mails.length;
const race = await Promise.all([hook(paid('pay_race', o3)), hook(paid('pay_race', o3))]);
assert.ok(race.some((x) => x.status === 200 && x.body.ok));
assert.ok(race.every((x) => x.status === 200 || x.status === 409), 'the other one: done already, or "send again later"');
assert.equal(licsFor('pay_race').length, 1, 'one licence for one payment');
assert.equal(mails.length, mailsBeforeRace + 1, 'one email');
r = await hook(paid('pay_race', o3));
assert.equal(r.body.repeat, true, "Razorpay's later resend: already done");

// an earlier attempt claimed the order and stopped before saving the licence: a later resend finishes it
const o4 = await newOrder({ sku: 'PACK_C', revit: '2025' });
const claimed = { payment: 'pay_crash', key: 'IIBT-CRASH-00000-00000-00000', at: new Date().toISOString() };
mem.set('order/' + o4.id, JSON.stringify(claimed));
r = await hook(paid('pay_crash', o4));
assert.equal(r.status, 409, 'claimed seconds ago: maybe still running, so wait');
mem.set('order/' + o4.id, JSON.stringify({ ...claimed, at: '2026-12-17T00:00:00Z' }));
r = await hook(paid('pay_crash', o4));
assert.equal(r.body.ok, true);
assert.equal(JSON.parse(mem.get('lic/IIBT-CRASH-00000-00000-00000')).sku, 'PACK_C', 'licence saved with the claimed key');

// Razorpay cannot be reached for the order: not 2xx, so Razorpay sends the event again later
const fetchOk = globalThis.fetch;
globalThis.fetch = async (u, o) => (String(u).includes('/v1/orders/') ? new Response('', { status: 503 }) : fetchOk(u, o));
r = await hook(paid('pay_later', o4));
globalThis.fetch = fetchOk;
assert.equal(r.status, 502);
assert.equal(mem.has('pay/pay_later'), false, 'nothing saved, so the retry starts clean');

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
assert.equal(r.body.seats, 1, 'a single-user licence is one computer');
r = await J(await post(licence, { action: 'activate', key, machine: m2, revit: '2026' }));
assert.equal(r.status, 403, 'second PC refused');
assert.match(r.body.error, /already active on another computer.*Deactivate/);
r = await J(await post(licence, { action: 'activate', key, machine: m1, revit: '2025' }));
assert.equal(r.status, 403, 'wrong Revit refused');
r = await J(await post(licence, { action: 'deactivate', key, machine: m1 }));
assert.equal(r.body.used, 0);
r = await J(await post(licence, { action: 'activate', key, machine: m2, revit: '2026' }));
assert.equal(r.status, 200, 'moved to the other PC after deactivating');
r = await J(await post(licence, { action: 'activate', key: 'IIBT-NOPE0-NOPE0-NOPE0-NOPE0', machine: m1 }));
assert.equal(r.status, 404);
// two computers activating at the same moment cannot pass the computer limit
r = await J(await post(licence, { action: 'deactivate', key, machine: m2 }));
assert.equal(r.body.used, 0, 'computer free');
const m4 = 'e'.repeat(64),
  m5 = 'f'.repeat(64);
let other;
onNextRead('lic/' + key, async () => {
  other = await J(await post(licence, { action: 'activate', key, machine: m4, revit: '2026' }));
});
r = await J(await post(licence, { action: 'activate', key, machine: m5, revit: '2026' }));
assert.equal(other.status, 200, 'the one that saved first gets the free computer');
assert.equal(r.status, 403, 'the other is told the key is full, not let in');
assert.deepEqual(
  JSON.parse(mem.get('lic/' + key)).machines.map((m) => m.id),
  [m4],
  'one computer, the limit kept',
);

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
const mailsBeforeAdmin = mails.length;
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
assert.equal(r.body.licence.seats, 5, 'Office: 5 users, one computer each');
assert.equal(mails.length, mailsBeforeAdmin + 1);
r = await J(await post(admin, { action: 'create', sku: 'YEAR', email: 'y@y.in' }, A));
assert.equal(r.body.licence.revit, '*');
assert.ok(r.body.licence.expires);
r = await J(await post(admin, { action: 'list' }, A));
assert.equal(r.body.licences.length, [...mem.keys()].filter((k) => k.startsWith('lic/')).length, 'every licence');
// a revoke saved while that computer is checking in: the check-in does not undo it
let revoked;
onNextRead('lic/' + key, async () => {
  revoked = await J(await post(admin, { action: 'revoke', key }, A));
});
r = await J(await post(licence, { action: 'refresh', key, machine: m4, revit: '2026' }));
assert.equal(revoked.body.licence.status, 'revoked');
assert.equal(r.status, 403, 'the check-in sees the revoke');
assert.equal(JSON.parse(mem.get('lic/' + key)).status, 'revoked', 'and the licence stays revoked');
r = await J(await post(licence, { action: 'refresh', key, machine: m4, revit: '2026' }));
assert.equal(r.status, 403, 'cancelled key stops');
r = await J(await post(admin, { action: 'reset', key: 'IIBT-NOPE0-NOPE0-NOPE0-NOPE0' }, A));
assert.equal(r.status, 404, 'unknown key');
r = await J(await post(admin, { action: 'problems' }, A));
assert.equal(r.body.problems.length, 4, 'underpaid, wrong currency, no order, second payment');
assert.match(JSON.stringify(r.body.problems), /below the order.*refund it|refund it.*below the order/s);

// the signing key works however it was pasted into Vercel; a wrong value gets a clear answer, not an empty 500
const keyLine = process.env.LICENCE_PRIVATE_KEY; // LICENCE_PRIVATE_KEY.txt: one line, line breaks written as \n
const keyPem = keyLine.replace(/\\n/g, '\n');
const pastes = {
  'one line (LICENCE_PRIVATE_KEY.txt)': keyLine,
  'the .pem file': keyPem,
  'Windows line breaks': keyPem.replace(/\n/g, '\r\n'),
  'in quotes, with spaces': '  "' + keyLine + '"  ',
  'line breaks became spaces': keyPem.replace(/\n/g, ' '),
  'line breaks lost': keyPem.replace(/\n/g, ''),
  // as Vercel's dashboard saved it once: the BEGIN/END text gone, everything between kept
  'BEGIN and END lines lost': keyLine.replace('-----BEGIN PRIVATE KEY-----', '').replace('-----END PRIVATE KEY-----', ''),
};
for (const [how, value] of Object.entries(pastes)) {
  process.env.LICENCE_PRIVATE_KEY = value;
  r = await J(await post(licence, { action: 'trial', machine: '9'.repeat(64) }));
  assert.equal(r.status, 200, how);
  const signed = Buffer.from(r.body.file.payload, 'base64');
  assert.ok(crypto.verify('sha256', signed, publicKey, Buffer.from(r.body.file.sig, 'base64')), how);
}
process.env.LICENCE_PRIVATE_KEY = '<RSAKeyValue><Modulus>AQAB</Modulus></RSAKeyValue>'; // the public key by mistake
r = await J(await post(licence, { action: 'trial', machine: '9'.repeat(64) }));
assert.equal(r.status, 503, 'a wrong key setting: a clear answer');
assert.match(r.body.error, /not ready/);
process.env.LICENCE_PRIVATE_KEY = keyLine;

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
      const b = JSON.parse(init.body);
      if (!String(h.Prefer).includes('resolution=merge-duplicates')) {
        // plain insert: the primary key refuses an existing key, as Postgres does
        if (rows.has(b.key)) return Response.json({ code: '23505' }, { status: 409 });
        rows.set(b.key, b.value);
        return new Response(null, { status: 201 });
      }
      assert.equal(u.searchParams.get('on_conflict'), 'key', 'upsert');
      rows.set(b.key, b.value);
      return new Response(null, { status: 201 });
    }
    if (init.method === 'PATCH') {
      // update only the row whose value->>_v matches, and answer the rows changed (return=representation)
      assert.equal(h.Prefer, 'return=representation');
      const key = u.searchParams.get('key').slice(3);
      const want = u.searchParams.get('value->>_v');
      const cur = rows.get(key);
      const ok = cur && (want === 'is.null' ? cur._v == null : want === 'eq.' + cur._v);
      if (!ok) return Response.json([]);
      rows.set(key, JSON.parse(init.body).value);
      return Response.json([{ key }]);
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
    assert.equal(u.searchParams.get('select'), 'key,value', 'a list reads the values in the same request');
    return Response.json(keys.slice(offset, offset + limit).map((key) => ({ key, value: rows.get(key) })));
  };
  return { rows, seen, fetchFn };
}
let fsb = fakeSupabase();
let sb = supabaseStore({ url: 'https://abc.supabase.co/', key: 'sb_secret_test', fetch: fsb.fetchFn });
await sb.setJSON('lic/A', { key: 'A' });
await sb.setJSON('lic/A', { key: 'A', status: 'revoked' }); // same key again = update
assert.deepEqual(await sb.get('lic/A'), { key: 'A', status: 'revoked' });
assert.equal(await sb.get('lic/none'), null);
assert.equal(await sb.claim('order/1', { payment: 'p1' }), true, 'claim a new key');
assert.equal(await sb.claim('order/1', { payment: 'p2' }), false, 'a second claim is refused');
assert.deepEqual(await sb.get('order/1'), { payment: 'p1' }, 'and changes nothing');
assert.equal(fsb.seen[0].h.apikey, 'sb_secret_test');
assert.equal(fsb.seen[0].h.Authorization, undefined, 'new secret keys go in apikey only');
for (let i = 0; i < 2005; i++) await sb.setJSON('trial/' + String(i).padStart(4, '0'), { i });
await sb.setJSON('pay/x', { key: 'A' });
assert.equal((await sb.list({ prefix: 'trial/' })).blobs.length, 2005, 'listing reads every page');
assert.deepEqual((await sb.list({ prefix: 'lic/' })).blobs, [{ key: 'lic/A', value: { key: 'A', status: 'revoked' } }]);
await sb.setJSON('x/B', { n: 0 });
assert.equal(await sb.replace('x/B', { n: 1, _v: 1 }, 0), true, 'saved: nobody changed it since it was read');
assert.equal(await sb.replace('x/B', { n: 9, _v: 1 }, 0), false, 'refused: it changed since it was read');
assert.deepEqual(await sb.get('x/B'), { n: 1, _v: 1 });
assert.equal(await sb.replace('x/B', { n: 2, _v: 2 }, 1), true);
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
for (let i = 0; i < 1200; i++) fsb.rows.set('lic/IIBT-BULK-' + String(i).padStart(5, '0'), { key: 'B' + i, machines: [], issued: '' });
const readsBefore = fsb.seen.length;
r = await J(await post(admin, { action: 'list' }, A));
assert.equal(r.body.licences.length, 1201, 'every licence listed');
assert.equal(fsb.seen.length - readsBefore, 2, '1201 licences in 2 requests (1000 per page), not one request each');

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
  { name: 'B', contact: '9876543210', message: 'Hi' },
  { origin: 'https://www.i-and-i-bim.com' },
);
assert.deepEqual(saved[1].row, {
  name: 'B',
  contact: '9876543210',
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
await post(enquiry, { ...goodEnquiry, contact: '+91 98765 43210' }, SITE);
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

assert.deepEqual(mailedBeforeSaved, [], 'every licence was saved before its email was sent');
// lib/server/tool-ids.js matches the Revit extension (checked wherever the extension is there, as on GitHub)
const tab = process.env.TOOL_TAB || TAB;
if (existsSync(tab)) {
  const { ids, missing } = readToolIds(tab);
  assert.deepEqual(missing, [], 'every tool in the store list has its script in the extension');
  assert.deepEqual(ids, TOOL_IDS, 'lib/server/tool-ids.js is out of date: run npm run tool-ids');
  console.log('tool IDs match the extension:', Object.keys(ids).length, 'tools');
} else console.log('tool IDs: the Revit extension is not here, comparison skipped');
// ---- the user guide (/guide) says what the product really does
if (existsSync(tab)) {
  const { FREE_TOOLS, PROBLEMS, OFFLINE_DAYS } = await import('../lib/store/guide.js');
  const { TRIAL_TOOLS } = await import('../lib/server/catalog.js');
  const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
  const core = readFileSync(
    new URL('../../revit/IandI.extension/lib/iilic_core.py', import.meta.url),
    'utf8',
  );
  assert.deepEqual(
    FREE_TOOLS.map((t) => t.code).sort(),
    [...TRIAL_TOOLS].sort(),
    'steps for each trial tool',
  );
  // every "where" is a real button: Setup > Levels, Model > More Model > B01 Grids from CAD
  const buttons = ribbonButtons();
  for (const t of FREE_TOOLS)
    assert.ok(buttons.has(t.where.join(' > ')), `${t.code}: no button ${t.where.join(' > ')}`);
  // every message quoted from Revit is in the add-in or the licence server
  const source = core + read('../lib/server/handlers/licence.js');
  for (const { message } of PROBLEMS)
    if (message) assert.ok(source.includes(message.replaceAll('…', '')), `not in the code: ${message}`);
  assert.equal(OFFLINE_DAYS, 7 + Number(core.match(/GRACE_DAYS = (\d+)/)[1]), 'offline days');
  assert.match(read('../components/store/Docs.jsx'), /href="\/guide"/, 'Documentation links to the guide');
  assert.match(read('../app/sitemap.js'), /\/guide'/, 'the guide is in the sitemap');
  // the FAQ: no unwritten answer, and "no admin rights" is still how the installer is made
  assert.doesNotMatch(read('../components/store/Faq.jsx'), /\[To be/, 'an FAQ answer is not written');
  const setup = readFileSync(new URL('../../revit/IandI.extension/setup.iss', import.meta.url), 'utf8');
  assert.match(setup, /^PrivilegesRequired=lowest/m, 'the FAQ and guide say: no admin rights');
}

console.log('ALL SERVER TESTS PASSED');
