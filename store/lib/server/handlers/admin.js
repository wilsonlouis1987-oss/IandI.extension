// POST /api/admin  header x-admin-token: <ADMIN_TOKEN>
// {action: "list"} | {action: "get", key} | {action: "create", sku, revit, tool, email, name, company, send}
// {action: "revoke"|"restore", key} | {action: "reset", key} (frees all computers) | {action: "resend", key}
// {action: "problems"}
import { product, REVIT_VERSIONS } from '../catalog.js';
import { singleTool } from '../single-tool.js';
import {
  json,
  readJSON,
  getJSON,
  putJSON,
  updateJSON,
  listKeys,
  newLicence,
  sendKeyEmail,
  adminOk,
  adminSettingProblem,
  normKey,
  cleanEmail,
  cleanText,
} from '../core.js';

export default async (req) => {
  if (req.method !== 'POST') return json(405, { error: 'POST only' });
  const problem = adminSettingProblem();
  if (problem) return json(500, { error: problem });
  if (!adminOk(req)) return json(401, { error: 'Wrong admin password' });
  const b = (await readJSON(req)) || {};

  switch (b.action) {
    case 'list': {
      const keys = await listKeys('lic/');
      const out = [];
      for (const k of keys) {
        const l = await getJSON(k);
        if (l)
          out.push({
            key: l.key,
            product: l.product,
            sku: l.sku,
            revit: l.revit,
            email: l.email,
            company: l.company,
            status: l.status,
            used: l.machines.length,
            seats: l.seats,
            issued: l.issued,
            expires: l.expires,
            source: l.source,
          });
      }
      out.sort((a, c) => (a.issued < c.issued ? 1 : -1));
      return json(200, { licences: out });
    }
    case 'get': {
      const l = await getJSON('lic/' + normKey(b.key));
      return l ? json(200, { licence: l }) : json(404, { error: 'Not found' });
    }
    case 'create': {
      const p = product(b.sku);
      if (!p) return json(400, { error: 'Unknown product' });
      const email = cleanEmail(b.email);
      if (!email) return json(400, { error: 'Valid email needed' });
      if (p.perVersion && !REVIT_VERSIONS.includes(String(b.revit)))
        return json(400, { error: 'Choose a Revit version' });
      const t = b.sku === 'TOOL' ? singleTool(b.tool) : {};
      if (t.error) return json(400, { error: t.error });
      const tool = t.id || '';
      const lic = newLicence({
        sku: b.sku,
        revit: b.revit,
        tool,
        email,
        name: cleanText(b.name, 80),
        company: cleanText(b.company, 120),
        source: 'admin',
      });
      await putJSON('lic/' + lic.key, lic);
      let mail = { skipped: true };
      if (b.send) {
        try {
          mail = await sendKeyEmail(lic);
        } catch (e) {
          mail = { error: String(e.message || e) };
        }
      }
      return json(200, { licence: lic, mail });
    }
    case 'resend': {
      const l = await getJSON('lic/' + normKey(b.key));
      if (!l) return json(404, { error: 'Not found' });
      try {
        return json(200, { mail: await sendKeyEmail(l) });
      } catch (e) {
        return json(502, { error: String(e.message || e) });
      }
    }
    case 'revoke':
    case 'restore':
    case 'reset': {
      // Saved with updateJSON, so a computer checking in at the same moment cannot undo it.
      let l;
      const found = await updateJSON('lic/' + normKey(b.key), (x) => {
        if (b.action === 'revoke') x.status = 'revoked';
        if (b.action === 'restore') x.status = 'active';
        if (b.action === 'reset') x.machines = [];
        l = x;
        return true;
      });
      if (!found) return json(404, { error: 'Not found' });
      return json(200, { licence: l });
    }
    case 'problems': {
      const keys = await listKeys('problem/');
      const out = [];
      for (const k of keys) out.push(Object.assign({ id: k }, await getJSON(k)));
      return json(200, { problems: out });
    }
    default:
      return json(400, { error: 'Unknown action' });
  }
};
