// Run once on your PC:  npm run make-keys
// Makes the signing key pair for licence files.
//   private_key.pem -> paste LICENCE_PRIVATE_KEY.txt into Vercel (iandi-store > Settings > Environment Variables) as LICENCE_PRIVATE_KEY (keep it secret, never in the installer)
//   public_key.xml  -> paste into iilic_core.py as PUBLIC_KEY_XML (safe to ship)
import crypto from 'node:crypto';
import fs from 'node:fs';

const { privateKey, publicKey } = crypto.generateKeyPairSync('rsa', { modulusLength: 2048 });
const pem = privateKey.export({ type: 'pkcs8', format: 'pem' });
const jwk = publicKey.export({ format: 'jwk' });
const b64 = (s) => Buffer.from(s, 'base64url').toString('base64');
const xml = `<RSAKeyValue><Modulus>${b64(jwk.n)}</Modulus><Exponent>${b64(jwk.e)}</Exponent></RSAKeyValue>`;

fs.writeFileSync('private_key.pem', pem);
fs.writeFileSync('public_key.xml', xml);
fs.writeFileSync('LICENCE_PRIVATE_KEY.txt', pem.replace(/\n/g, '\\n'));
console.log('Made private_key.pem, LICENCE_PRIVATE_KEY.txt (one line, for Vercel) and public_key.xml');
