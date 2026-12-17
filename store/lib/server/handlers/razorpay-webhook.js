// POST /api/razorpay-webhook   (set this URL in Razorpay > Settings > Webhooks, event: payment.captured)
// Checks Razorpay's signature, makes the licence key once per payment and emails it.
import { product } from '../catalog.js';
import {
  json,
  getJSON,
  putJSON,
  newLicence,
  sendKeyEmail,
  webhookSignatureOk,
  cleanEmail,
  razorpayAuth,
} from '../core.js';

export default async (req) => {
  if (req.method !== 'POST') return json(405, { error: 'POST only' });
  const raw = await req.text();
  if (!webhookSignatureOk(raw, req.headers.get('x-razorpay-signature')))
    return json(401, { error: 'Bad signature' });

  let ev;
  try {
    ev = JSON.parse(raw);
  } catch (e) {
    return json(400, { error: 'Bad JSON' });
  }
  if (ev.event !== 'payment.captured') return json(200, { ignored: ev.event });

  const pay = ev.payload && ev.payload.payment && ev.payload.payment.entity;
  if (!pay || !pay.id) return json(400, { error: 'No payment' });

  // Razorpay may send the same event more than once: one key per payment.
  const seen = await getJSON('pay/' + pay.id);
  if (seen) return json(200, { ok: true, key: seen.key, repeat: true });

  let n = pay.notes || {};
  if (!n.sku && pay.order_id) {
    // The order made by create-order always carries the notes.
    const r = await fetch('https://api.razorpay.com/v1/orders/' + encodeURIComponent(pay.order_id), {
      headers: { Authorization: razorpayAuth() },
    });
    if (r.ok) n = (await r.json()).notes || {};
  }
  const p = product(n.sku);
  const email = cleanEmail(n.email || pay.email);
  if (!p || !email) {
    await putJSON('problem/' + pay.id, {
      at: new Date().toISOString(),
      reason: 'missing sku or email',
      payment: pay,
    });
    return json(200, { ok: false, reason: 'logged for manual follow-up' });
  }
  // Price check: the amount paid must match the catalogue.
  const want = pay.currency === 'USD' ? p.usd : p.inr;
  if (Number(pay.amount) < want) {
    await putJSON('problem/' + pay.id, {
      at: new Date().toISOString(),
      reason: 'amount below price',
      payment: pay,
    });
    return json(200, { ok: false, reason: 'amount below price, logged' });
  }

  const lic = newLicence({
    sku: n.sku,
    revit: n.revit,
    tool: n.tool,
    email,
    name: n.name,
    company: n.company,
    source: 'razorpay',
    paymentId: pay.id,
    orderId: pay.order_id,
    userId: n.user_id,
  });
  await putJSON('lic/' + lic.key, lic);
  await putJSON('pay/' + pay.id, { key: lic.key, at: lic.issued });

  try {
    await sendKeyEmail(lic);
  } catch (e) {
    await putJSON('problem/mail-' + lic.key, {
      at: new Date().toISOString(),
      reason: String(e.message || e),
    });
  }
  return json(200, { ok: true });
};
