// On a computer, an email link opens a Gmail message in a new tab (mailto: there opens a desktop
// mail app, often none). Phones keep mailto:, which opens the phone's mail app, usually Gmail.
// The store has the same code in store/components/MailLinks.jsx.
export default function initMailLinks() {
  if (!matchMedia('(hover: hover) and (pointer: fine)').matches) return;
  document.addEventListener('click', (e) => {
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
  });
}
