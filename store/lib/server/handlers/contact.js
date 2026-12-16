// POST /api/contact  {name, email, company, topic, message, bot-field}
// The store page's contact form. Emails the enquiry to CONTACT_TO through Resend, with Reply-To set to the
// customer, so answering the email answers them.
import { json, readJSON, cleanEmail, cleanText, env } from '../core.js';

function cleanMessage(t) {
  // like cleanText, but keeps line breaks
  return String(t || '')
    .replace(/\r\n?/g, '\n')
    .replace(/[\u0000-\u0009\u000b-\u001f<>]/g, ' ')
    .trim()
    .slice(0, 5000);
}

export default async (req) => {
  if (req.method !== 'POST') return json(405, { error: 'POST only' });
  const b = await readJSON(req);
  if (!b) return json(400, { error: 'Bad request' });

  // Spam trap: people never see the bot-field input, so a filled one is a bot. Answer "ok" and drop it.
  if (String(b['bot-field'] || '').trim()) return json(200, { ok: true });

  const name = cleanText(b.name, 80);
  const email = cleanEmail(b.email);
  const company = cleanText(b.company, 120);
  const topic = cleanText(b.topic, 80) || 'General question';
  const message = cleanMessage(b.message);
  if (!name) return json(400, { error: 'Please enter your name.' });
  if (!email) return json(400, { error: 'Please enter a valid email address.' });
  if (!message) return json(400, { error: 'Please write a message.' });

  const apiKey = process.env.RESEND_API_KEY;
  const to = process.env.CONTACT_TO;
  if (!apiKey || !to)
    return json(503, { error: 'The contact form is not set up yet. Please call or email us.' });

  const text = [
    'New message from the I&I BIM Tools store contact form.',
    '',
    'Name: ' + name,
    'Email: ' + email,
    'Company: ' + (company || '-'),
    'Topic: ' + topic,
    '',
    message,
  ].join('\n');
  const res = await fetch('https://api.resend.com/emails', {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      from: env('MAIL_FROM', 'I&I BIM Tools <licence@i-and-i-bim.com>'),
      to: to
        .split(',')
        .map((x) => x.trim())
        .filter(Boolean),
      reply_to: email,
      subject: `Store enquiry: ${topic} - ${name}`,
      text,
    }),
  });
  if (!res.ok) {
    console.error('contact: Resend ' + res.status + ': ' + (await res.text()).slice(0, 200));
    return json(502, { error: 'Sorry, the message could not be sent. Please try again or call us.' });
  }
  return json(200, { ok: true });
};
