// POST /api/create-order  {sku, revit, tool, name, company, currency: "INR"|"USD"}
// Header: Authorization: Bearer <Supabase session token> (the customer signed in with Google).
// Makes a Razorpay order at the catalogue price (the browser never sets the price). The licence goes to the
// signed-in customer's Google email, and the order carries their account id.
import { CATALOG, product, REVIT_VERSIONS } from '../catalog.js';
import { json, readJSON, cleanText, env, razorpayAuth, signedInUser } from '../core.js';

export default async (req) => {
  if (req.method !== 'POST') return json(405, { error: 'POST only' });
  const b = await readJSON(req);
  if (!b) return json(400, { error: 'Bad request' });

  const sku = String(b.sku || '');
  const p = product(sku);
  if (!p) return json(400, { error: 'Unknown product' });

  let user;
  try {
    user = await signedInUser(req);
  } catch (e) {
    console.error('create-order: ' + e.message);
    return json(502, { error: 'Sign-in service error. Please try again.' });
  }
  if (!user) return json(401, { error: 'Please sign in with Google to buy.' });
  const email = user.email;

  const revit = String(b.revit || '');
  if (p.perVersion && !REVIT_VERSIONS.includes(revit))
    return json(400, { error: 'Please choose your Revit version' });

  const tool = sku === 'TOOL' ? cleanText(b.tool, 40) : '';
  if (sku === 'TOOL' && !tool) return json(400, { error: 'Please choose the tool' });
  // A tool sold on its own at its own price (e.g. BEP $49) cannot be bought as "any other single tool".
  const own = Object.values(CATALOG).find(
    (x) => sku === 'TOOL' && x.tools.length === 1 && x.tools[0].toUpperCase() === tool.toUpperCase(),
  );
  if (own) return json(400, { error: `${tool} has its own price: choose "${own.name}" in the product list` });

  const currency = b.currency === 'USD' ? 'USD' : 'INR';
  const amount = currency === 'USD' ? p.usd : p.inr;

  const notes = {
    sku,
    revit: p.perVersion ? revit : '*',
    tool,
    email,
    name: cleanText(b.name, 80) || user.name,
    company: cleanText(b.company, 120),
    user_id: user.id,
  };

  let res;
  try {
    res = await fetch('https://api.razorpay.com/v1/orders', {
      method: 'POST',
      headers: { Authorization: razorpayAuth(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ amount, currency, receipt: 'iibt_' + Date.now(), notes }),
    });
  } catch (e) {
    console.error('create-order: Razorpay unreachable: ' + e.message);
    return json(502, { error: 'Payment service error. Please try again.' });
  }
  const order = await res.json().catch(() => ({}));
  if (!res.ok)
    return json(502, {
      error: 'Payment service error. Please try again.',
      detail: order && order.error && order.error.description,
    });

  return json(200, {
    order_id: order.id,
    amount,
    currency,
    key_id: env('RAZORPAY_KEY_ID').trim(),
    product: p.name,
    email,
    name: notes.name,
  });
};
