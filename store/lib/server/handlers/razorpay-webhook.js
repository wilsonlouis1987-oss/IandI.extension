// POST /api/razorpay-webhook   (set this URL in Razorpay > Settings > Webhooks, event: payment.captured)
// Checks Razorpay's signature, makes the licence key once per order and emails it.
// What was bought comes only from the order that create-order made on the server. The payment's own notes
// are set by the buyer's browser, so they are never read.
import { product } from '../catalog.js';
import {
  json,
  getJSON,
  putJSON,
  claimJSON,
  newLicence,
  sendKeyEmail,
  webhookSignatureOk,
  cleanEmail,
  razorpayAuth,
} from '../core.js';

// Logged for manual follow-up in /admin (Problems); answered 200 so that Razorpay does not send it again.
async function problem(id, reason, payment) {
  await putJSON('problem/' + id, { at: new Date().toISOString(), reason, payment });
  return json(200, { ok: false, reason: reason + ' (logged)' });
}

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

  // Razorpay may send the same event more than once.
  const seen = await getJSON('pay/' + pay.id);
  if (seen) return json(200, { ok: true, key: seen.key, repeat: true });

  if (!pay.order_id) return problem(pay.id, 'payment without an order', pay);
  const r = await fetch('https://api.razorpay.com/v1/orders/' + encodeURIComponent(pay.order_id), {
    headers: { Authorization: razorpayAuth() },
  });
  // Not a 2xx answer, so Razorpay sends the event again later.
  if (!r.ok) return json(502, { error: 'Could not read order ' + pay.order_id + ': Razorpay ' + r.status });
  const order = await r.json();
  const n = order.notes || {};
  const p = product(n.sku);
  const email = cleanEmail(n.email);
  if (!p || !email) return problem(pay.id, 'order without product or email', pay);
  // Compared with the order, which was made at the catalogue price when the buyer started paying, so a price
  // change in between (e.g. the launch price ending) does not refuse a correct payment.
  if (pay.currency !== order.currency || Number(pay.amount) < Number(order.amount))
    return problem(pay.id, 'amount below the order', pay);

  const lic = newLicence({
    sku: n.sku,
    revit: n.revit,
    tool: n.tool,
    email,
    name: n.name,
    company: n.company,
    source: 'razorpay',
    paymentId: pay.id,
    orderId: order.id,
    userId: n.user_id,
    paid: { amount: Number(pay.amount), currency: pay.currency, method: pay.method || '' },
  });
  // One licence per order. Only one request can claim the order, even when Razorpay sends the event twice at
  // the same moment. A second payment on the same order (a retry, a late UPI success) is logged for a refund.
  if (!(await claimJSON('order/' + order.id, { payment: pay.id, key: lic.key, at: lic.issued }))) {
    const first = await getJSON('order/' + order.id);
    if (!first) return json(500, { error: 'Order claimed but not readable, send again' });
    if (first.payment !== pay.id)
      return problem(
        'dup-' + pay.id,
        `second payment for order ${order.id}, already licensed as ${first.key} (payment ${first.payment}): refund it`,
        pay,
      );
    if (await getJSON('lic/' + first.key)) return json(200, { ok: true, key: first.key, repeat: true });
    // Claimed moments ago: that request is still saving the licence. Not 2xx, so Razorpay sends this again later.
    if (Date.now() - Date.parse(first.at) < 60000)
      return json(409, { error: 'This payment is being handled, send again later' });
    // An earlier attempt claimed the order but stopped before saving the licence: finish it with that key.
    lic.key = first.key;
  }
  // Everything is saved before the email goes out: if a save fails, no email is sent and Razorpay tries again.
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
  return json(200, { ok: true, key: lic.key });
};
