// POST /api/enquiry  {name, contact, company, service, project, message, page, website}
// The enquiry form on the company website (i-and-i-bim.com, a static site on GitHub Pages) posts here from the
// visitor's browser. Each enquiry becomes one row of the Supabase table "enquiries" (supabase/schema.sql); see
// them in Supabase: Table Editor -> enquiries. When Resend and CONTACT_TO are set up, it is also emailed to the
// team. Saving the row is what counts: the email is an extra, and a failed email does not fail the enquiry.
import { json, readJSON, cleanText, cleanMessage, cleanEmail, insertRow, emailTeam } from '../core.js';

// Only pages on the company website may send enquiries. ENQUIRY_ORIGINS (comma-separated) adds more,
// for example http://localhost:3000 while working on the website.
const SITE_ORIGINS = ['https://i-and-i-bim.com', 'https://www.i-and-i-bim.com'];
function allowedOrigin(req) {
  const origin = req.headers.get('origin') || '';
  const extra = String(process.env.ENQUIRY_ORIGINS || '')
    .split(',')
    .map((x) => x.trim())
    .filter(Boolean);
  return SITE_ORIGINS.includes(origin) || extra.includes(origin) ? origin : null;
}

export default async (req) => {
  const origin = allowedOrigin(req);
  const cors = origin
    ? {
        'access-control-allow-origin': origin,
        'access-control-allow-methods': 'POST, OPTIONS',
        'access-control-allow-headers': 'content-type',
        'access-control-max-age': '86400',
        vary: 'Origin',
      }
    : { vary: 'Origin' };
  if (!origin) return json(403, { error: 'Enquiries are accepted from the I&I BIM website only.' }, cors);
  if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
  if (req.method !== 'POST') return json(405, { error: 'POST only' }, cors);

  const b = await readJSON(req);
  if (!b) return json(400, { error: 'Bad request' }, cors);

  // Spam trap: people never see the "website" input, so a filled one is a bot. Answer "ok" and drop it.
  if (String(b.website || '').trim()) return json(200, { ok: true }, cors);

  const row = {
    name: cleanText(b.name, 100),
    contact: cleanText(b.contact, 200),
    company: cleanText(b.company, 120) || null,
    service: cleanText(b.service, 80) || null,
    project: cleanText(b.project, 200) || null,
    message: cleanMessage(b.message),
    page: cleanText(b.page, 300) || null,
  };
  if (!row.name || !row.contact || !row.message)
    return json(400, { error: 'Please add your name, a phone or email, and what you need.' }, cors);

  try {
    await insertRow('enquiries', row);
  } catch (e) {
    console.error('enquiry: ' + e.message);
    return json(502, { error: 'Sorry, the enquiry could not be saved.' }, cors);
  }

  try {
    await emailTeam({
      subject: `Website enquiry: ${row.service || 'General'} - ${row.name}`,
      replyTo: cleanEmail(row.contact) || undefined,
      text: [
        'New enquiry from the form on i-and-i-bim.com (also saved in Supabase, table "enquiries").',
        '',
        'Name: ' + row.name,
        'Contact: ' + row.contact,
        'Company: ' + (row.company || '-'),
        'Service: ' + (row.service || '-'),
        'Project and location: ' + (row.project || '-'),
        '',
        row.message,
      ].join('\n'),
    });
  } catch (e) {
    console.error('enquiry email: ' + e.message);
  }
  return json(200, { ok: true }, cors);
};
