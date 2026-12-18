// POST /api/create-order  {sku, revit, tool, name, company, currency: "INR"|"USD"}
// Header: Authorization: Bearer <Supabase session token> (the customer signed in with Google).
// Makes a Razorpay order at the catalogue price (the browser never sets the price). The licence goes to the
// signed-in customer's Google email, and the order carries their account id.
import { CATALOG, product, REVIT_VERSIONS } from '../catalog.js';
import { json, readJSON, cleanText, env, razorpayAuth, signedInUser } from '../core.js';
import { singleTool } from '../single-tool.js';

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

  // Any other single tool: the licence gets the exact ID the Revit extension checks, never the typed text.
  let tool = '';
  if (sku === 'TOOL') {
    const t = singleTool(b.tool);
    if (t.error) return json(400, { error: t.error });
    tool = t.id;
    // A tool sold on its own at its own price (e.g. BEP $49) cannot be bought here at the single-tool price.
    const own = Object.values(CATALOG).find((x) => x.tools.length === 1 && x.tools[0] === tool);
    if (own) return json(400, { error: `${t.name} has its own price: choose "${own.name}" in the product list` });
  }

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
