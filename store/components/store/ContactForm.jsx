'use client';

import { useState } from 'react';

const MESSAGES = {
  sending: { text: 'Sending…', color: '#4A5568' },
  sent: {
    text: 'Thank you. Your message was sent; we usually reply within one working day.',
    color: '#166534',
  },
  error: { text: 'Sorry, the message could not be sent. Please try again or call us.', color: '#991B1B' },
};

// The contact form, sent to Netlify Forms. Netlify learns the form's fields from public/__forms.html
// at build time (Next.js pages are not scanned), so the form posts there with fetch.
export default function ContactForm({ style, children }) {
  const [status, setStatus] = useState('idle');

  async function onSubmit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    setStatus('sending');
    try {
      const res = await fetch('/__forms.html', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams(new FormData(form)).toString(),
      });
      if (!res.ok) throw new Error(`Form service answered ${res.status}`);
      form.reset();
      setStatus('sent');
    } catch (error) {
      console.error(error);
      setStatus('error');
    }
  }

  const msg = MESSAGES[status];
  return (
    <form name="contact" method="POST" style={style} onSubmit={onSubmit}>
      {children}
      {msg && (
        <p role="status" style={{ gridColumn: '1 / -1', margin: '0', fontSize: '14px', color: msg.color }}>
          {msg.text}
        </p>
      )}
    </form>
  );
}
