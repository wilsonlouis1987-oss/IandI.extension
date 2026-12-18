'use client';

import { useEffect } from 'react';

// On a computer, an email link opens a Gmail message in a new tab (mailto: there opens a desktop
// mail app, often none). Phones keep mailto:, which opens the phone's mail app, usually Gmail.
// The website has the same code in lib/home/mail-links.js.
export default function MailLinks() {
  useEffect(() => {
    if (!matchMedia('(hover: hover) and (pointer: fine)').matches) return;
    const open = (e) => {
      const a = e.target.closest('a[href^="mailto:"]');
      if (!a) return;
      e.preventDefault();
      const mail = new URL(a.href);
      const subject = mail.searchParams.get('subject');
      window.open(
        'https://mail.google.com/mail/?view=cm&fs=1&to=' +
          encodeURIComponent(decodeURIComponent(mail.pathname)) +
          (subject ? '&su=' + encodeURIComponent(subject) : ''),
        '_blank',
        'noopener',
      );
    };
    document.addEventListener('click', open);
    return () => document.removeEventListener('click', open);
  }, []);
  return null;
}
