'use client';

import { useEffect, useState } from 'react';
import { supabase } from '@/lib/store/supabase-browser';
import { computers } from '@/lib/server/catalog';

function money(p, cur) {
  const v = cur === 'USD' ? p.usd / 100 : p.inr / 100;
  return cur === 'USD' ? '$' + v.toLocaleString('en-US') : '₹' + v.toLocaleString('en-IN');
}

// The checkout form: prices come from /api/catalog, the order from /api/create-order (the server sets the
// price), then Razorpay's window takes the payment. The licence key is emailed by /api/razorpay-webhook.
// Customers sign in with Google (Supabase Auth) before they can pay; the licence goes to that Google email.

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
export default function Checkout() {
  const [catalog, setCatalog] = useState(null); // { products, revits, bySku }
  const [form, setForm] = useState({
    sku: '',
    revit: '',
    tool: '',
    currency: 'INR',
    name: '',
    company: '',
  });
  const [msg, setMsg] = useState(null); // { text, ok }
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null); // { email, paymentId }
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

  useEffect(() => {
    fetch('/api/catalog')
      .then((r) => r.json())
      .then((d) => {
        const bySku = Object.fromEntries(d.products.map((p) => [p.sku, p]));
        const revits = d.revit.slice().reverse();
        const q = new URLSearchParams(window.location.search);
        setCatalog({ products: d.products, revits, bySku });
        setForm((f) => ({
          ...f,
          sku: q.get('sku') && bySku[q.get('sku')] ? q.get('sku') : d.products[0]?.sku || '',
          revit: q.get('revit') && revits.includes(q.get('revit')) ? q.get('revit') : revits[0] || '',
          tool: q.get('tool') || f.tool,
          currency: q.get('currency') === 'USD' ? 'USD' : f.currency,
        }));
      })
      .catch(() => setMsg({ text: 'Could not load prices. Please refresh the page.', ok: false }));
  }, []);

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));
  const p = catalog?.bySku[form.sku];

  async function signIn() {
    // Come back to this page with the same product, version and currency chosen.
    const q = new URLSearchParams({ sku: form.sku, currency: form.currency });
    if (p?.perVersion) q.set('revit', form.revit);
    if (form.tool.trim()) q.set('tool', form.tool.trim());
    setBusy(true);
    setMsg({ text: 'Opening Google sign-in...', ok: true });
    const { error } = await supabase().auth.signInWithOAuth({
      provider: 'google',
      options: { redirectTo: window.location.origin + '/buy?' + q.toString() },
    });
    if (error) {
      setBusy(false);
      setMsg({ text: 'Could not open Google sign-in: ' + error.message, ok: false });
    }
  }

  async function signOut() {
    await supabase().auth.signOut();
    setMsg(null);
  }

  async function pay() {
    const body = {
      sku: form.sku,
      revit: form.revit,
      tool: form.tool.trim().toUpperCase(),
      name: form.name.trim(),
      company: form.company.trim(),
      currency: form.currency,
    };
    setBusy(true);
    setMsg({ text: 'Opening secure checkout...', ok: true });
    try {
      const { data } = await supabase().auth.getSession();
      const token = data.session?.access_token;
      if (!token) {
        setAuth({ status: 'out', user: null });
        throw new Error('Please sign in with Google first.');
      }
      const r = await fetch('/api/create-order', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
        body: JSON.stringify(body),
      });
      const o = await r.json().catch(() => ({}));
      if (r.status === 401) {
        await supabase().auth.signOut();
        throw new Error('Your sign-in has expired. Please sign in with Google again.');
      }
      if (!r.ok) throw new Error(o.error || 'Could not start the payment.');
      if (!window.Razorpay) throw new Error('The payment window could not load. Please refresh the page.');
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
        handler: (resp) => setDone({ email: o.email, paymentId: resp.razorpay_payment_id }),
        modal: {
          ondismiss: () => {
            setBusy(false);
            setMsg({ text: 'Payment was not completed. You can try again.', ok: false });
          },
        },
      });
      rz.on('payment.failed', (e) => {
        setBusy(false);
        setMsg({
          text: 'Payment failed: ' + ((e.error && e.error.description) || 'please try again.'),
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

  return (
    <>
      <div className={'card' + (done ? ' hide' : '')} id="form">
        <h1>Buy I&amp;I BIM Tools</h1>
        <label>
          Product
          <select id="sku" value={form.sku} onChange={set('sku')}>
            {catalog?.products.map((x) => (
              <option key={x.sku} value={x.sku}>
                {x.name}
              </option>
            ))}
          </select>
        </label>
        <div className="row">
          <label id="revitWrap" className={p && !p.perVersion ? 'hide' : undefined}>
            Revit version
            <select id="revit" value={form.revit} onChange={set('revit')}>
              {catalog?.revits.map((v) => (
                <option key={v} value={v}>
                  {'Revit ' + v}
                </option>
              ))}
            </select>
          </label>
          <label id="toolWrap" className={p?.sku === 'TOOL' ? undefined : 'hide'}>
            Tool code (for example B14)
            <input id="tool" maxLength={40} placeholder="B14" value={form.tool} onChange={set('tool')} />
          </label>
          <label>
            Pay in
            <select id="currency" value={form.currency} onChange={set('currency')}>
              <option value="INR">₹ INR (India)</option>
              <option value="USD">$ USD (outside India)</option>
            </select>
          </label>
        </div>
        {auth.status === 'in' && (
          <div className="account" id="account">
            <span>
              Signed in with Google as <b>{auth.user.email}</b>. Your licence key is sent to this email.
            </span>
            <button type="button" className="link" onClick={signOut} disabled={busy}>
              Sign out
            </button>
          </div>
        )}
        <div className={'row' + (auth.status === 'in' ? '' : ' hide')}>
          <label>
            Your name
            <input id="name" autoComplete="name" value={form.name} onChange={set('name')} />
          </label>
          <label>
            Company (optional)
            <input id="company" autoComplete="organization" value={form.company} onChange={set('company')} />
          </label>
        </div>
        <div className="price">
          <span id="pname">{p ? p.name + (p.years ? ' (per year)' : '') : '-'}</span>
          <b id="pprice">{p ? money(p, form.currency) : '-'}</b>
        </div>
        <p className="small" id="pnote">
          {p
            ? (p.perVersion
                ? 'One-time payment for the Revit version you choose. '
                : 'Every supported Revit version for one year. ') + `Use on ${computers(p.seats)}.`
            : ''}
        </p>
        {auth.status === 'in' ? (
          <button id="pay" type="button" disabled={busy} onClick={pay}>
            Pay securely with Razorpay
          </button>
        ) : auth.status === 'out' ? (
          <>
            <button id="signin" type="button" className="google" disabled={busy} onClick={signIn}>
              <GoogleIcon /> Sign in with Google to continue
            </button>
            <p className="small">
              Sign in with your Google (Gmail) account to buy. New here? Signing in creates your I&amp;I BIM
              account, and your licence key is sent to that Google email.
            </p>
          </>
        ) : auth.status === 'off' ? (
          <p className="small">Online purchase is being set up. Please contact us to buy a licence.</p>
        ) : (
          <p className="small">Checking sign-in...</p>
        )}
        <div
          className={'msg' + (msg ? (msg.ok ? ' ok' : ' err') : '')}
          id="msg"
          role="status"
          aria-live="polite"
        >
          {msg?.text}
        </div>
        <p className="small">
          UPI, cards and net banking. Your licence key is emailed as soon as the payment succeeds. Prices
          include launch discounts. <a href="/refund">Refund policy</a>
        </p>
      </div>
      <div className={'card' + (done ? '' : ' hide')} id="done">
        <h1>Thank you!</h1>
        <p>
          Your payment was received. Your licence key is on its way to <b id="doneEmail">{done?.email}</b>{' '}
          (check spam if it is not there in 5 minutes).
        </p>
        <p>
          <b>To activate:</b> in Revit open the I&amp;I BIM Tools tab, click <b>Licence</b>, paste the key and
          click <b>Activate</b>.
        </p>
        <p className="small">
          Payment ID: <span id="payId">{done?.paymentId}</span>. Keep it in case you need to contact us.
        </p>
      </div>
    </>
  );
}
