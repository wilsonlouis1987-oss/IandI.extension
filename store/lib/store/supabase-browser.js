// Customer sign-in for the checkout: Supabase Auth with Google.
// Uses the project's public (publishable) key, which is meant for browsers; the server checks every order's
// sign-in with Supabase itself (lib/server/core.js signedInUser), so nothing here is trusted on its own.
// The NEXT_PUBLIC_ settings are added to the Vercel project by the Supabase integration.
import { createClient } from '@supabase/supabase-js';

let client;
export function supabase() {
  if (client === undefined) {
    const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
    const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
    client =
      url && key
        ? createClient(url, key, {
            auth: {
              flowType: 'pkce',
              persistSession: true,
              autoRefreshToken: true,
              detectSessionInUrl: true,
            },
          })
        : null;
  }
  return client;
}
