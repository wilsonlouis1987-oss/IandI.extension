'use client';

import { useState } from 'react';

const COLORS = { sending: '#4A5568', sent: '#166534', error: '#991B1B' };

// The contact form. Posts to /api/contact, which emails the message to the owner (lib/server/handlers/contact.js).
export default function ContactForm({ style, children }) {
  const [status, setStatus] = useState({ kind: 'idle', text: '' });

  async function onSubmit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    setStatus({ kind: 'sending', text: 'Sending…' });
    try {
      const res = await fetch('/api/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      });
      const d = await res.json().catch(() => ({}));
      if (!res.ok)
        throw new Error(d.error || 'Sorry, the message could not be sent. Please try again or call us.');
      form.reset();
      setStatus({
        kind: 'sent',
        text: 'Thank you. Your message was sent; we usually reply within one working day.',
      });
    } catch (error) {
      setStatus({ kind: 'error', text: error.message });
    }
  }

  return (
    <form name="contact" method="POST" style={style} onSubmit={onSubmit}>
      {children}
      {status.kind !== 'idle' && (
        <p
          role="status"
          style={{ gridColumn: '1 / -1', margin: '0', fontSize: '14px', color: COLORS[status.kind] }}
        >
          {status.text}
        </p>
      )}
    </form>
  );
}
