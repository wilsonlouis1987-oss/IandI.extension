// POST /api/licence  {action: "activate"|"refresh"|"deactivate", key, machine, revit, pc}
// Called by the Licence button in Revit. Returns a signed licence file for this computer.
import {
  json,
  readJSON,
  getJSON,
  putJSON,
  updateJSON,
  normKey,
  signedFile,
  signedTrial,
  cleanText,
  TRIAL_DAYS,
} from '../core.js';

const MACHINE_RE = /^[a-f0-9]{32,64}$/;

// A failure here (for example a bad LICENCE_PRIVATE_KEY setting) answers Revit with a clear message, not an
// empty error; the reason goes to the Vercel log.
export default async (req) => {
  try {
    return await handle(req);
  } catch (e) {
    console.error('licence: ' + e.message);
    return json(503, { error: 'The licence server is not ready. Please try again later, or contact us.' });
  }
};

async function handle(req) {
  if (req.method !== 'POST') return json(405, { error: 'POST only' });
  const b = await readJSON(req);
  if (!b) return json(400, { error: 'Bad request' });

  const machine = String(b.machine || '').toLowerCase();
  if (!MACHINE_RE.test(machine)) return json(400, { error: 'Bad computer id.' });

  // ---- 30-day trial, registered on the server: one trial per computer, ever.
  // Deleting files on the PC, reinstalling the tools or changing the PC clock does not restart it.
  if (b.action === 'trial') {
    let t = await getJSON('trial/' + machine);
    if (!t) {
      const start = new Date();
      t = {
        machine,
        start: start.toISOString(),
        ends: new Date(start.getTime() + TRIAL_DAYS * 86400000).toISOString(),
        pc: cleanText(b.pc, 60),
        revit: cleanText(b.revit, 8),
      };
      await putJSON('trial/' + machine, t);
    }
    return json(200, { ok: true, file: signedTrial(t), ends: t.ends });
  }

  const key = normKey(b.key);
  if (!/^IIBT-[A-Z0-9-]{20,40}$/.test(key))
    return json(400, { error: 'That does not look like an I&I licence key.' });

  // updateJSON runs decide() on the stored licence and saves it when asked. If another request (a revoke, a
  // second computer) saved the licence in the meantime, it runs decide() again on the new one.
  let answer;
  const found = await updateJSON('lic/' + key, (lic) => {
    answer = decide(lic, b, machine);
    return answer.save;
  });
  if (!found) return json(404, { error: 'Licence key not found. Check it was copied completely.' });
  return json(answer.status, answer.body);
}

// What to answer for this licence, and whether the changed licence must be saved.
function decide(lic, b, machine) {
  const no = (error) => ({ status: 403, body: { error } });
  if (lic.status !== 'active') return no('This licence key has been cancelled. Please contact us.');

  const action = b.action || 'activate';
  const now = new Date();
  const idx = lic.machines.findIndex((m) => m.id === machine);

  if (action === 'deactivate') {
    if (idx >= 0) lic.machines.splice(idx, 1);
    return { status: 200, body: { ok: true, used: lic.machines.length, seats: lic.seats }, save: idx >= 0 };
  }

  if (lic.expires && new Date(lic.expires) < now)
    return no(
      'This yearly licence ended on ' +
        lic.expires.slice(0, 10) +
        '. Renew it on our website to keep using the tools.',
    );
  if (lic.revit !== '*' && b.revit && String(b.revit) !== lic.revit)
    return no(
      'This key is for Revit ' +
        lic.revit +
        ', but you are running Revit ' +
        cleanText(b.revit, 8) +
        '. Each Revit version needs its own licence.',
    );

  if (idx < 0) {
    if (action === 'refresh') return no('This computer was removed from the licence. Activate it again.');
    if (lic.machines.length >= lic.seats && lic.seats === 1)
      return no(
        'This key is already active on another computer. In Revit there, click Licence, then Deactivate, ' +
          'and try again here. Lost that computer? Contact us.',
      );
    if (lic.machines.length >= lic.seats)
      return no(
        'This key is already active on ' +
          lic.machines.length +
          ' of ' +
          lic.seats +
          ' computers. Deactivate it on an old computer first, or contact us.',
      );
    lic.machines.push({
      id: machine,
      pc: cleanText(b.pc, 60),
      first: now.toISOString(),
      last: now.toISOString(),
    });
  } else {
    lic.machines[idx].last = now.toISOString();
  }
  return {
    status: 200,
    body: {
      ok: true,
      file: signedFile(lic, machine),
      product: lic.product,
      used: lic.machines.length,
      seats: lic.seats,
      expires: lic.expires,
    },
    save: true,
  };
}
