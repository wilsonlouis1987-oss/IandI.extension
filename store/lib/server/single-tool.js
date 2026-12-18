// Which tool a buyer means by what they typed for "Any other single tool", and the exact ID the Revit
// extension checks for it (lib/server/tool-ids.js). A licence carrying any other text unlocks nothing.
import { TOOLS } from '../store/tools.js';
import { TOOL_IDS } from './tool-ids.js';

// -> { id, name } or { error } (shown to the buyer as it is).
export function singleTool(typed) {
  const text = String(typed || '').trim();
  const q = text.toLowerCase();
  if (!q) return { error: 'Please enter the tool code or name.' };
  // The code (B14, d03a, A14.05), the tool's name, or the ID itself, in any capitals.
  const hits = TOOLS.filter(
    (t) => t.code.toLowerCase() === q || t.name.toLowerCase() === q || String(TOOL_IDS[t.name]).toLowerCase() === q,
  );
  if (!hits.length)
    return { error: `No tool has the code "${text}". Use the code or name shown in the store's tool list.` };
  const ids = [...new Set(hits.map((t) => TOOL_IDS[t.name]))];
  if (ids.length > 1)
    return {
      error: `"${text}" is shared by several tools (${hits.map((t) => t.name).join(', ')}). Type the tool's name instead.`,
    };
  if (!ids[0]) return { error: `${hits[0].name} is free: it needs no licence.` };
  return { id: ids[0], name: hits[0].name };
}
