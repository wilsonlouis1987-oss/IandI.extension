// Makes an owner file for one of YOUR OWN computers: every I&I tool then runs fully on that computer.
//
//   1. On that computer, in Revit: I&I BIM Tools tab > Licence > Licence status. Copy "This computer's ID".
//   2. Here, in store/ (next to private_key.pem from `npm run make-keys`):
//        npm run make-owner-file -- <computer id> "Office PC 1"
//   3. Copy the file it writes to that computer as  %APPDATA%\IandI\owner.json  and restart Revit.
//
// The file is signed with the private key and names one computer, so it cannot be edited or copied to
// another computer. Never give it to customers. The private key is read from private_key.pem, or from the
// LICENCE_PRIVATE_KEY environment variable (the one-line form used on Netlify).
import fs from 'node:fs';
import { signedOwner } from '../lib/server/core.js';

const [machine, label = ''] = process.argv.slice(2);
if (!machine) {
  console.error('Usage: npm run make-owner-file -- <computer id> ["label"]');
  process.exit(1);
}
if (!process.env.LICENCE_PRIVATE_KEY) {
  if (!fs.existsSync('private_key.pem')) {
    console.error(
      'private_key.pem not found here. Run this in store/ next to the key made by `npm run make-keys`.',
    );
    process.exit(1);
  }
  process.env.LICENCE_PRIVATE_KEY = fs.readFileSync('private_key.pem', 'utf8');
}
let file;
try {
  file = signedOwner(machine, label);
} catch (e) {
  console.error(e.message);
  process.exit(1);
}
const out = `owner-${machine.trim().toLowerCase().slice(0, 8)}.json`;
fs.writeFileSync(out, JSON.stringify(file));
console.log(`Made ${out}. Copy it to that computer as %APPDATA%\\IandI\\owner.json, then restart Revit.`);
