'use client';

import { useEffect, useRef, useState } from 'react';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function money(p, cur) {
  const v = cur === 'USD' ? p.usd / 100 : p.inr / 100;
  return cur === 'USD' ? '$' + v.toLocaleString('en-US') : '₹' + v.toLocaleString('en-IN');
}

// The checkout form: prices come from /api/catalog, the order from /api/create-order (the server sets the
// price), then Razorpay's window takes the payment. The licence key is emailed by /api/razorpay-webhook.
export default function Checkout() {
  const [catalog, setCatalog] = useState(null); // { products, revits, bySku }
  const [form, setForm] = useState({
    sku: '',
    revit: '',
    tool: '',
    currency: 'INR',
    email: '',
    name: '',
    company: '',
  });
  const [msg, setMsg] = useState(null); // { text, ok }
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null); // { email, paymentId }
  const emailRef = useRef(null);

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

  async function pay() {
    const body = {
      sku: form.sku,
      revit: form.revit,
      tool: form.tool.trim().toUpperCase(),
      email: form.email.trim(),
      name: form.name.trim(),
      company: form.company.trim(),
      currency: form.currency,
    };
    if (!EMAIL_RE.test(body.email)) {
      setMsg({ text: 'Please enter a valid email address.', ok: false });
      emailRef.current?.focus();
      return;
    }
    setBusy(true);
    setMsg({ text: 'Opening secure checkout...', ok: true });
    try {
      const r = await fetch('/api/create-order', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const o = await r.json();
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
        notes: { sku: body.sku, revit: body.revit, tool: body.tool, email: body.email },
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
        <label>
          Email (your licence key is sent here)
          <input
            id="email"
            ref={emailRef}
            type="email"
            autoComplete="email"
            required
            value={form.email}
            onChange={set('email')}
          />
        </label>
        <div className="row">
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
                : 'Every supported Revit version, renews yearly. ') + `Use on up to ${p.seats} computers.`
            : ''}
        </p>
        <button id="pay" type="button" disabled={busy} onClick={pay}>
          Pay securely with Razorpay
        </button>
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
          include launch discounts.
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
