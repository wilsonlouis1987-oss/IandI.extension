// POST /api/contact  {name, email, company, topic, message, bot-field}
// The store page's contact form. Emails the enquiry to CONTACT_TO through Resend, with Reply-To set to the
// customer, so answering the email answers them.
import { json, readJSON, cleanEmail, cleanText, cleanMessage, emailTeam } from '../core.js';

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

  if (!process.env.RESEND_API_KEY || !process.env.CONTACT_TO)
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
  try {
    await emailTeam({ subject: `Store enquiry: ${topic} - ${name}`, text, replyTo: email });
  } catch (e) {
    console.error('contact: ' + e.message);
    return json(502, { error: 'Sorry, the message could not be sent. Please try again or call us.' });
  }
  return json(200, { ok: true });
};
