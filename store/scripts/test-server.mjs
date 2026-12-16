// Offline test of the whole flow with fake Razorpay / Resend / storage:  npm test
import crypto from 'node:crypto';
import assert from 'node:assert/strict';
import { setStore, signedOwner, redisStore } from '../lib/server/core.js';
import createOrder from '../lib/server/handlers/create-order.js';
import webhook from '../lib/server/handlers/razorpay-webhook.js';
import licence from '../lib/server/handlers/licence.js';
import admin from '../lib/server/handlers/admin.js';
import catalog from '../lib/server/handlers/catalog.js';
import contact from '../lib/server/handlers/contact.js';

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

// 2 order: browser cannot choose the price
r = await J(
  await post(createOrder, {
    sku: 'PRO',
    revit: '2026',
    email: 'Buyer@Firm.in',
    name: 'Anu',
    currency: 'INR',
    amount: 1,
  }),
);
assert.equal(r.status, 200);
assert.equal(r.body.amount, 1499900);
assert.equal(lastOrder.notes.email, 'buyer@firm.in');
r = await J(await post(createOrder, { sku: 'PRO', email: 'x@y.in' }));
assert.equal(r.status, 400, 'needs revit version');
r = await J(await post(createOrder, { sku: 'NOPE', email: 'x@y.in' }));
assert.equal(r.status, 400);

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

// 9 Redis store adapter: namespaced keys, JSON values, prefix listing across scan pages
const redisData = new Map();
const rs = redisStore({
  async get(k) {
    return redisData.has(k) ? JSON.parse(redisData.get(k)) : null;
  },
  async set(k, v) {
    redisData.set(k, JSON.stringify(v));
  },
  async scan(cursor, { match, count }) {
    const re = new RegExp('^' + match.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*') + '$');
    const all = [...redisData.keys()].filter((k) => re.test(k)).sort();
    const start = Number(cursor);
    const page = all.slice(start, start + 2);
    return [start + 2 >= all.length ? '0' : String(start + 2), page];
  },
});
await rs.setJSON('lic/A', { key: 'A' });
await rs.setJSON('lic/B', { key: 'B' });
await rs.setJSON('lic/C', { key: 'C' });
await rs.setJSON('trial/x', { t: 1 });
assert.ok(redisData.has('iilicence:lic/A'), 'keys are namespaced');
assert.deepEqual(await rs.get('lic/B'), { key: 'B' });
assert.equal(await rs.get('lic/none'), null);
assert.deepEqual(
  (await rs.list({ prefix: 'lic/' })).blobs.map((b) => b.key).sort(),
  ['lic/A', 'lic/B', 'lic/C'],
  'all pages listed',
);
assert.deepEqual(
  (await rs.list({ prefix: 'trial/' })).blobs.map((b) => b.key),
  ['trial/x'],
);

console.log('ALL SERVER TESTS PASSED');
