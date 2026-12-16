'use client';

import { useEffect, useState } from 'react';

const TOKEN_KEY = 'iiAdmin';

function readToken() {
  try {
    return sessionStorage.getItem(TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

function saveToken(token) {
  try {
    sessionStorage.setItem(TOKEN_KEY, token);
  } catch {
    // private window or storage blocked: the password just is not remembered
  }
}

// Licence admin: list and search licences, create keys, resend emails, free computers, cancel or restore keys,
// and show payments that need manual follow-up. Talks to POST /api/admin with the admin password.
export default function Admin() {
  const [token, setToken] = useState('');
  const [msg, setMsg] = useState('');
  const [licences, setLicences] = useState([]);
  const [query, setQuery] = useState('');
  const [catalog, setCatalog] = useState({ products: [], revits: [] });
  const [create, setCreate] = useState({
    sku: '',
    revit: '',
    tool: '',
    email: '',
    name: '',
    company: '',
    send: true,
  });

  useEffect(() => {
    setToken(readToken());
    fetch('/api/catalog')
      .then((r) => r.json())
      .then((d) => {
        const revits = d.revit.slice().reverse();
        setCatalog({ products: d.products, revits });
        setCreate((c) => ({ ...c, sku: d.products[0]?.sku || '', revit: revits[0] || '' }));
      })
      .catch(() => {});
  }, []);

  async function api(body) {
    saveToken(token);
    const r = await fetch('/api/admin', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-admin-token': token.trim() },
      body: JSON.stringify(body),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || r.status);
    return d;
  }

  async function load() {
    try {
      const d = await api({ action: 'list' });
      setLicences(d.licences);
      setMsg(d.licences.length + ' licences');
    } catch (e) {
      setMsg(e.message);
    }
  }

  async function showProblems() {
    try {
      const d = await api({ action: 'problems' });
      setMsg(d.problems.length ? JSON.stringify(d.problems, null, 2) : 'No problems logged.');
    } catch (e) {
      setMsg(e.message);
    }
  }

  async function createKey() {
    try {
      const d = await api({
        action: 'create',
        sku: create.sku,
        revit: create.revit,
        tool: create.tool.trim().toUpperCase(),
        email: create.email.trim(),
        name: create.name.trim(),
        company: create.company.trim(),
        send: create.send,
      });
      const mail = d.mail || {};
      setMsg(
        'Created ' +
          d.licence.key +
          (mail.sent ? ' and emailed it.' : mail.error ? '. Email failed: ' + mail.error : '.'),
      );
      load();
    } catch (e) {
      setMsg(e.message);
    }
  }

  async function act(l, action, label) {
    if (action === 'revoke' && !window.confirm('Cancel ' + l.key + '? It stops working at its next check.'))
      return;
    try {
      await api({ action, key: l.key });
      setMsg(label + ': done for ' + l.key);
      load();
    } catch (e) {
      setMsg(e.message);
    }
  }

  const setC = (field) => (e) => setCreate((c) => ({ ...c, [field]: e.target.value }));
  const q = query.trim().toLowerCase();
  const rows = licences.filter(
    (l) => !q || (l.key + ' ' + l.email + ' ' + l.company).toLowerCase().includes(q),
  );

  return (
    <main>
      <div className="card">
        <div className="row">
          <label>
            Admin password
            <input
              id="tok"
              type="password"
              autoComplete="current-password"
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
          </label>
          <button id="load" type="button" onClick={load}>
            Load licences
          </button>
          <button id="probs" className="sec" type="button" onClick={showProblems}>
            Show problems
          </button>
        </div>
        <div className={'msg' + (msg ? ' on' : '')} id="msg" role="status" aria-live="polite">
          {msg}
        </div>
      </div>

      <div className="card">
        <h2>Create a licence (office quotes, free keys, replacements)</h2>
        <div className="row">
          <label>
            Product
            <select id="cSku" value={create.sku} onChange={setC('sku')}>
              {catalog.products.map((p) => (
                <option key={p.sku} value={p.sku}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Revit version
            <select id="cRevit" value={create.revit} onChange={setC('revit')}>
              {catalog.revits.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label>
            Tool code (single tool only)
            <input id="cTool" placeholder="B14" value={create.tool} onChange={setC('tool')} />
          </label>
        </div>
        <div className="row">
          <label>
            Customer email
            <input id="cEmail" type="email" value={create.email} onChange={setC('email')} />
          </label>
          <label>
            Name
            <input id="cName" value={create.name} onChange={setC('name')} />
          </label>
          <label>
            Company
            <input id="cCompany" value={create.company} onChange={setC('company')} />
          </label>
          <label style={{ flex: '0 0 auto', flexDirection: 'row', alignItems: 'center', gap: '6px' }}>
            <input
              id="cSend"
              type="checkbox"
              checked={create.send}
              onChange={(e) => setCreate((c) => ({ ...c, send: e.target.checked }))}
              style={{ minHeight: 'auto' }}
            />{' '}
            Email the key
          </label>
          <button id="create" type="button" onClick={createKey}>
            Create key
          </button>
        </div>
      </div>

      <div className="card">
        <div className="row">
          <h2 style={{ flex: '1' }}>Licences</h2>
          <label style={{ flex: '0 1 260px' }}>
            Search
            <input
              id="q"
              placeholder="email, company or key"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
        </div>
        <div className="wrap">
          <table>
            <thead>
              <tr>
                <th>Key</th>
                <th>Product</th>
                <th>Revit</th>
                <th>Customer</th>
                <th>Computers</th>
                <th>Issued</th>
                <th>Expires</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody id="rows">
              {rows.map((l) => (
                <tr key={l.key}>
                  <td>
                    <code>{l.key}</code>
                  </td>
                  <td>{l.product}</td>
                  <td>{l.revit === '*' ? 'all' : l.revit}</td>
                  <td>{l.email + (l.company ? ' · ' + l.company : '')}</td>
                  <td>{l.used + ' / ' + l.seats}</td>
                  <td>{(l.issued || '').slice(0, 10)}</td>
                  <td>{l.expires ? l.expires.slice(0, 10) : 'never'}</td>
                  <td className={l.status === 'revoked' ? 'revoked' : undefined}>{l.status}</td>
                  <td>
                    {[
                      ['resend', 'Resend email'],
                      ['reset', 'Free computers'],
                      l.status === 'revoked' ? ['restore', 'Restore'] : ['revoke', 'Cancel key'],
                    ].map(([action, label]) => (
                      <button
                        key={action}
                        type="button"
                        className="sec"
                        style={{ margin: '2px' }}
                        onClick={() => act(l, action, label)}
                      >
                        {label}
                      </button>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </main>
  );
}
