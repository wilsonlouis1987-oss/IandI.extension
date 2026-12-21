'use client';

import { useEffect, useState } from 'react';
import { supabase } from '@/lib/store/supabase-browser';
import { computers } from '@/lib/server/catalog';

// Checkout in four steps (sign in, licence, your details, payment) beside a price details panel.
// Products come from app/buy/page.jsx; /api/create-order makes the order at the catalogue price (the browser
// never sets it), then Razorpay's window takes the payment and /api/razorpay-webhook emails the licence key.
// Customers sign in with Google (Supabase Auth) first; the licence goes to that Google email.

const fmt = (amount, cur) =>
  cur === 'USD' ? '$' + (amount / 100).toLocaleString('en-US') : '₹' + (amount / 100).toLocaleString('en-IN');
const price = (p, cur) => (cur === 'USD' ? p.usd : p.inr);
const regular = (p, cur) => (p.regular && (cur === 'USD' ? p.regular.usd : p.regular.inr)) || 0;

// What the licence covers, in one line.
function about(p) {
  const what =
    p.groups === 'ABCDEF'
      ? 'All 167 tools'
      : p.groups
        ? 'Every tool in pack ' + p.groups
        : p.tools > 1
          ? p.tools + ' tools'
          : 'One tool';
  const term = p.years ? 'every supported Revit version for one year' : 'one-time payment, one Revit version';
  return `${what}, on ${computers(p.seats)}, ${term}`;
}

function GoogleIcon() {
  return (
    <svg aria-hidden="true" width="18" height="18" viewBox="0 0 48 48">
      <path
        fill="#EA4335"
        d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.6 5.4 2.6 13.3l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.4c-.5 2.9-2.2 5.3-4.6 6.9l7.4 5.7c4.3-4 6.9-9.9 6.9-17.1z"
      />
      <path
        fill="#FBBC05"
        d="M10.5 28.6c-.5-1.4-.8-2.9-.8-4.6s.3-3.2.8-4.6l-7.9-6.1C.9 16.6 0 20.2 0 24s.9 7.4 2.6 10.7l7.9-6.1z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.4-5.7c-2.1 1.4-4.8 2.3-8.5 2.3-6.3 0-11.6-4.1-13.5-9.9l-7.9 6.1C6.6 42.6 14.6 48 24 48z"
      />
    </svg>
  );
}
const Check = () => (
  <svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16">
    <path d="M3 8.5l3.2 3L13 4.5" fill="none" stroke="currentColor" strokeWidth="2.2" />
  </svg>
);
const Lock = () => (
  <svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16">
    <rect x="3" y="7" width="10" height="7.5" rx="1.5" fill="currentColor" />
    <path d="M5.2 7V5a2.8 2.8 0 015.6 0v2" fill="none" stroke="currentColor" strokeWidth="1.6" />
  </svg>
);
const Shield = () => (
  <svg aria-hidden="true" width="28" height="28" viewBox="0 0 24 24">
    <path d="M12 2.5l8 3v6c0 5-3.4 8.7-8 10-4.6-1.3-8-5-8-10v-6z" fill="#E3E7EC" />
    <path d="M8.2 12.2l2.6 2.5 5-5.2" fill="none" stroke="#1A7F37" strokeWidth="2" />
  </svg>
);

// One step of the checkout. state: 'active' (open), 'done' (closed, with a summary) or 'todo' (closed).
function Step({ n, title, state, summary, onChange, children }) {
  return (
    <section className={'co-step ' + state} aria-current={state === 'active' ? 'step' : undefined}>
      <div className="co-step-head">
        <span className="co-num">{state === 'done' ? <Check /> : n}</span>
        <div className="co-step-text">
          <h2>{title}</h2>
          {state === 'done' && summary ? <p>{summary}</p> : null}
        </div>
        {state === 'done' && onChange ? (
          <button type="button" className="co-change" onClick={onChange}>
            Change
          </button>
        ) : null}
      </div>
      {state === 'active' ? <div className="co-step-body">{children}</div> : null}
    </section>
  );
}

export default function Checkout({ products, revits, installer, initial }) {
  const bySku = Object.fromEntries(products.map((x) => [x.sku, x]));
  const [form, setForm] = useState({ ...initial, name: '', company: '' });
  const [open, setOpen] = useState('licence'); // the open step once signed in: licence | details | pay
  const [msg, setMsg] = useState(null); // { text, ok }
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null); // { email, paymentId, product, amount }
  // auth.status: 'loading' | 'out' | 'in' | 'off' (sign-in not set up); auth.user when signed in
  const [auth, setAuth] = useState({ status: 'loading', user: null });

  // Sign-in state. Coming back from Google, the URL carries ?code=..., which the Supabase client swaps for a
  // session on its own; then the code is taken out of the address bar.
  useEffect(() => {
    const sb = supabase();
    if (!sb) {
      setAuth({ status: 'off', user: null });
      return;
    }
    const show = (session) => {
      const u = session?.user;
      setAuth(u ? { status: 'in', user: u } : { status: 'out', user: null });
      if (u) {
        const full = u.user_metadata?.full_name || u.user_metadata?.name || '';
        setForm((f) => (f.name ? f : { ...f, name: full }));
      }
    };
    sb.auth.getSession().then(({ data }) => {
      show(data.session);
      const q = new URLSearchParams(window.location.search);
      if (q.get('error_description'))
        setMsg({ text: 'Google sign-in did not finish: ' + q.get('error_description'), ok: false });
      if (q.has('code') || q.has('error') || q.has('error_description')) {
        ['code', 'error', 'error_code', 'error_description'].forEach((k) => q.delete(k));
        const rest = q.toString();
        window.history.replaceState(null, '', window.location.pathname + (rest ? '?' + rest : ''));
      }
    });
    const { data } = sb.auth.onAuthStateChange((_event, session) => show(session));
    return () => data.subscription.unsubscribe();
  }, []);

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));
  const p = bySku[form.sku];
  const total = price(p, form.currency);
  const was = regular(p, form.currency);
  const saving = was > total ? was - total : 0;
  const signedIn = auth.status === 'in';
  const order = ['licence', 'details', 'pay'];
  const stateOf = (s) =>
    !signedIn ? 'todo' : s === open ? 'active' : order.indexOf(s) < order.indexOf(open) ? 'done' : 'todo';
  const toolMissing = p.sku === 'TOOL' && !form.tool.trim();
  const licenceLine = (p.perVersion ? 'Revit ' + form.revit + ', ' : 'Every Revit version, ') + computers(p.seats);
  const productName = p.name + (p.sku === 'TOOL' && form.tool.trim() ? ' (' + form.tool.trim() + ')' : '');

  function go(step) {
    setMsg(null);
    setOpen(step);
  }

  async function signIn() {
    // Come back to this page with the same product, version and currency chosen.
    const q = new URLSearchParams({ sku: form.sku, currency: form.currency });
    if (p.perVersion) q.set('revit', form.revit);
    if (form.tool.trim()) q.set('tool', form.tool.trim());
    setBusy(true);
    setMsg({ text: 'Opening Google sign-in…', ok: true });
    const { error } = await supabase().auth.signInWithOAuth({
      provider: 'google',
      options: { redirectTo: window.location.origin + '/buy?' + q.toString() },
    });
    if (error) {
      setBusy(false);
      setMsg({ text: 'Google sign-in could not open: ' + error.message, ok: false });
    }
  }

  async function signOut() {
    await supabase().auth.signOut();
    setOpen('licence');
    setMsg(null);
  }

  async function pay() {
    const body = {
      sku: form.sku,
      revit: form.revit,
      tool: form.tool.trim(), // the server finds the tool and saves the exact ID Revit checks
      name: form.name.trim(),
      company: form.company.trim(),
      currency: form.currency,
    };
    setBusy(true);
    setMsg({ text: 'Opening the secure payment window…', ok: true });
    try {
      const { data } = await supabase().auth.getSession();
      const token = data.session?.access_token;
      if (!token) {
        setAuth({ status: 'out', user: null });
        throw new Error('Your sign-in has ended. Sign in with Google again to pay.');
      }
      const r = await fetch('/api/create-order', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
        body: JSON.stringify(body),
      });
      const o = await r.json().catch(() => ({}));
      if (r.status === 401) {
        await supabase().auth.signOut();
        throw new Error('Your sign-in has ended. Sign in with Google again to pay.');
      }
      if (!r.ok) throw new Error(o.error || 'The payment could not start. Try again in a minute.');
      if (!window.Razorpay) throw new Error('The payment window did not load. Refresh the page and try again.');
      const rz = new window.Razorpay({
        key: o.key_id,
        order_id: o.order_id,
        amount: o.amount,
        currency: o.currency,
        name: 'I&I BIM Tools',
        description: o.product,
        prefill: { email: o.email, name: o.name },
        readonly: { email: true },
        // No notes here: the order made on the server carries what was bought (see razorpay-webhook.js).
        theme: { color: '#D8AD58' },
        handler: (resp) =>
          setDone({
            email: o.email,
            paymentId: resp.razorpay_payment_id,
            product: o.product,
            amount: fmt(o.amount, o.currency),
          }),
        modal: {
          ondismiss: () => {
            setBusy(false);
            setMsg({ text: 'The payment window was closed before paying. Nothing was charged.', ok: false });
          },
        },
      });
      rz.on('payment.failed', (e) => {
        setBusy(false);
        setMsg({
          text: 'Payment failed: ' + ((e.error && e.error.description) || 'try another method.'),
          ok: false,
        });
      });
      rz.open();
      setMsg(null);
    } catch (e) {
      setBusy(false);
      setMsg({ text: e.message, ok: false });
    }
  }

  const message = msg ? (
    <p className={'co-msg ' + (msg.ok ? 'ok' : 'err')} role="status">
      {msg.text}
    </p>
  ) : null;

  return (
    <div className="co">
      <header className="co-bar">
        <a href="/" className="co-brand">
          <img src="/img/logo-header.png" alt="I&amp;I BIM Engineering Consultant" width="400" height="136" />
          <span>
            I&amp;I BIM Tools
            <small>for Autodesk Revit</small>
          </span>
        </a>
        <span className="co-secure">
          <Lock /> Secure checkout
        </span>
      </header>

      <main className="co-main">
        {done ? (
          <section className="co-done" aria-labelledby="done-title">
            <div className="co-done-head">
              <span className="co-done-tick">
                <Check />
              </span>
              <div>
                <h1 id="done-title">Payment received</h1>
                <p>
                  Your licence key is on its way to <b>{done.email}</b>. Not there in 5 minutes? Check spam.
                </p>
              </div>
            </div>
            <dl className="co-done-list">
              <div>
                <dt>Licence</dt>
                <dd>{done.product}</dd>
              </div>
              <div>
                <dt>Paid</dt>
                <dd>{done.amount}</dd>
              </div>
              <div>
                <dt>Payment ID</dt>
                <dd>{done.paymentId}</dd>
              </div>
            </dl>
            <h2>Next steps</h2>
            <ol className="co-next">
              <li>Download and run the installer. It needs pyRevit (free) in Revit.</li>
              <li>
                In Revit, open the I&amp;I BIM Tools tab, click <b>Licence</b>, paste the key from the email and
                click <b>Activate</b>.
              </li>
            </ol>
            <div className="co-done-actions">
              <a className="co-btn" href={installer}>
                Download installer
              </a>
              <a className="co-link" href="/">
                Back to the store
              </a>
            </div>
          </section>
        ) : (
          <div className="co-grid">
            <div className="co-steps">
              <Step
                n={1}
                title="Sign in"
                state={signedIn ? 'done' : 'active'}
                summary={signedIn ? auth.user.email : ''}
                onChange={signedIn ? signOut : undefined}
              >
                {auth.status === 'out' ? (
                  <>
                    <p className="co-lead">
                      Sign in with your Google account to buy. Your licence key is sent to its email address.
                    </p>
                    <button type="button" className="co-google" disabled={busy} onClick={signIn}>
                      <GoogleIcon /> Continue with Google
                    </button>
                    <p className="co-fine">
                      New here? Signing in creates your I&amp;I BIM account. <a href="/privacy">Privacy policy</a>
                    </p>
                  </>
                ) : auth.status === 'off' ? (
                  <p className="co-lead">
                    Online payment is being set up. To buy now, <a href="/#contact">send us a message</a>.
                  </p>
                ) : (
                  <p className="co-lead">Checking whether you are signed in…</p>
                )}
                {message}
              </Step>

              <Step
                n={2}
                title="Licence"
                state={stateOf('licence')}
                summary={productName + ', ' + licenceLine}
                onChange={() => go('licence')}
              >
                <label className="co-field">
                  <span>Product</span>
                  <select value={form.sku} onChange={set('sku')}>
                    {products.map((x) => (
                      <option key={x.sku} value={x.sku}>
                        {x.name}
                      </option>
                    ))}
                  </select>
                  <small>{about(p)}</small>
                </label>
                {p.perVersion ? (
                  <fieldset className="co-choice">
                    <legend>Revit version</legend>
                    {revits.map((v) => (
                      <label key={v}>
                        <input
                          type="radio"
                          name="revit"
                          value={v}
                          checked={form.revit === v}
                          onChange={set('revit')}
                        />
                        <span>Revit {v}</span>
                      </label>
                    ))}
                  </fieldset>
                ) : null}
                {p.sku === 'TOOL' ? (
                  <label className="co-field">
                    <span>Tool code or name</span>
                    <input maxLength={40} placeholder="For example B14" value={form.tool} onChange={set('tool')} />
                    <small>As shown in the store&apos;s tool list, for example B14 or Door Schedule.</small>
                  </label>
                ) : null}
                <fieldset className="co-choice">
                  <legend>Pay in</legend>
                  <label>
                    <input
                      type="radio"
                      name="currency"
                      value="INR"
                      checked={form.currency === 'INR'}
                      onChange={set('currency')}
                    />
                    <span>₹ Rupees, in India</span>
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="currency"
                      value="USD"
                      checked={form.currency === 'USD'}
                      onChange={set('currency')}
                    />
                    <span>$ US dollars, outside India</span>
                  </label>
                </fieldset>
                <button type="button" className="co-btn" disabled={toolMissing} onClick={() => go('details')}>
                  Continue
                </button>
                {toolMissing ? <p className="co-fine">Enter the tool code to continue.</p> : null}
              </Step>

              <Step
                n={3}
                title="Your details"
                state={stateOf('details')}
                summary={form.name.trim() + (form.company.trim() ? ', ' + form.company.trim() : '')}
                onChange={() => go('details')}
              >
                <div className="co-email">
                  <span>Licence key sent to</span>
                  <b>{auth.user?.email}</b>
                </div>
                <div className="co-row">
                  <label className="co-field">
                    <span>Your name</span>
                    <input autoComplete="name" value={form.name} onChange={set('name')} />
                  </label>
                  <label className="co-field">
                    <span>Company (optional)</span>
                    <input autoComplete="organization" value={form.company} onChange={set('company')} />
                  </label>
                </div>
                <button type="button" className="co-btn" onClick={() => go('pay')}>
                  Continue
                </button>
              </Step>

              <Step n={4} title="Payment" state={stateOf('pay')}>
                <p className="co-lead">
                  Pay with UPI, a card or net banking in Razorpay&apos;s secure window. Your licence key is emailed
                  as soon as the payment goes through.
                </p>
                <button type="button" className="co-btn co-pay" disabled={busy} onClick={pay}>
                  Pay {fmt(total, form.currency)}
                </button>
                {message}
                <p className="co-fine">
                  By paying you accept our <a href="/terms">terms</a> and{' '}
                  <a href="/refund">refund policy</a>. <a href="/privacy">Privacy</a>
                </p>
              </Step>
            </div>

            <aside className="co-side" id="price-details" aria-label="Price details">
              <div className="co-card">
                <div className="co-item">
                  <b>{productName}</b>
                  <span>{licenceLine}</span>
                </div>
                <h2>Price details</h2>
                <dl className="co-prices">
                  <div>
                    <dt>Price (1 licence)</dt>
                    <dd>{fmt(was || total, form.currency)}</dd>
                  </div>
                  {saving ? (
                    <div className="co-off">
                      <dt>Launch discount</dt>
                      <dd>−{fmt(saving, form.currency)}</dd>
                    </div>
                  ) : null}
                  <div className="co-total">
                    <dt>Total amount</dt>
                    <dd>{fmt(total, form.currency)}</dd>
                  </div>
                </dl>
                {saving ? <p className="co-save">You save {fmt(saving, form.currency)} on this order</p> : null}
              </div>
              <div className="co-trust">
                <Shield />
                <p>
                  Secure payments by Razorpay. Licence key by email right after payment.{' '}
                  <a href="/refund">Refund policy</a>
                </p>
              </div>
            </aside>

            <div className="co-mbar">
              <div>
                <b>{fmt(total, form.currency)}</b>
                <a href="#price-details">View price details</a>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
