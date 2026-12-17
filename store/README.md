# I&I BIM Tools store (store.i-and-i-bim.com)

The online store for **I&I BIM Tools for Revit**: the store page, Razorpay checkout, automatic licence keys by email, the
licence server the Revit **Licence** button talks to, and the owner's admin page. It is a Next.js app hosted on
**Vercel**. The company website (i-and-i-bim.com) is a separate static site in the repository root, hosted on GoDaddy.

| Address | What it is | Code |
| --- | --- | --- |
| `/` | Store page: plans, packs, downloads, all 167 tools, FAQ, contact form | `app/page.jsx`, `components/store/` |
| `/buy` (and `/buy.html`) | Checkout: `/buy?sku=PRO&revit=2026` | `app/buy/`, `components/buy/Checkout.jsx` |
| `/admin` (and `/admin.html`) | Licence admin (password = `ADMIN_TOKEN`) | `app/admin/`, `components/admin/Admin.jsx` |
| `GET /api/catalog` | Products and prices | `lib/server/handlers/catalog.js` |
| `POST /api/create-order` | Makes the Razorpay order at the catalogue price | `lib/server/handlers/create-order.js` |
| `POST /api/razorpay-webhook` | Payment captured → licence key → email | `lib/server/handlers/razorpay-webhook.js` |
| `POST /api/licence` | Activate / refresh / deactivate / trial (called by Revit) | `lib/server/handlers/licence.js` |
| `POST /api/admin` | Admin actions | `lib/server/handlers/admin.js` |
| `POST /api/contact` | Contact form → email to `CONTACT_TO` (Reply-To = customer) | `lib/server/handlers/contact.js` |
| `POST /api/enquiry` | Enquiry form on i-and-i-bim.com → row in Supabase table `enquiries` (+ email to `CONTACT_TO` when Resend is set up) | `lib/server/handlers/enquiry.js` |

- **Prices and products:** `lib/server/catalog.js` only (INR in paise, USD in cents). Prices written on the store page are
  display text, so change both together.
- **Tool list on the store page:** `lib/store/tools.js`.
- **Revit versions on sale:** `REVIT_VERSIONS` in `lib/server/catalog.js` (checkout and licences accept only these). The
  by-version table on the store page (`components/store/Download.jsx`) shows Buy Now for those years and
  "Coming soon" for the rest; its `VERSIONS` list sets which years appear and their Beta / Tested labels.
- **Licence storage:** Supabase (Postgres), one table `iilicence_records` (`key` → JSON `value`) made by
  `supabase/schema.sql`. The server reaches it through Supabase's REST API with the secret key, read from
  `SUPABASE_URL` and `SUPABASE_SECRET_KEY` (or the older `SUPABASE_SERVICE_ROLE_KEY`). The table is locked with row
  level security, so the public (anon) key cannot read it.
- **Contact form:** `components/store/ContactForm.jsx` posts to `/api/contact`, which emails you through Resend.
- **Customer sign-in:** `/buy` asks customers to sign in with Google (Supabase Auth) before the Pay button
  appears (`components/buy/Checkout.jsx`, `lib/store/supabase-browser.js`). `/api/create-order` checks the
  sign-in with Supabase (`signedInUser` in `lib/server/core.js`), sends the licence to the Google email and keeps
  the account id on the order and the licence (`userId`). Accounts are listed in Supabase → *Authentication* →
  *Users*. Uses `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (or `..._ANON_KEY`).
- **Website enquiries:** the enquiry form on the company website (`lib/home/projects.js` at the repository root) posts
  to `/api/enquiry`, which saves each one in the Supabase table `enquiries` (also made by `supabase/schema.sql`; see
  them in Supabase → *Table Editor* → `enquiries`). Only `https://i-and-i-bim.com` and `https://www.i-and-i-bim.com`
  may send; `ENQUIRY_ORIGINS` (comma-separated) adds more, such as `http://localhost:3000` while working on the site.
  If saving fails, the website shows the enquiry for the visitor to copy and email instead.

## Work on it

Requires Node.js 22.12 or later.

```bash
cd store
npm install
npm run dev      # http://localhost:3000
npm test         # offline test of the whole licence flow, with stand-ins for Razorpay, Resend and storage
npm run build
```

To use the API routes locally, put the same environment variables in `store/.env.local` (git-ignored), including the
Supabase ones. `npx vercel env pull .env.local` copies them from the Vercel project.

## Go live (once)

1. **Make the signing keys** on your own PC: `cd store && npm run make-keys`. Keep `private_key.pem` safe. These files are
   git-ignored: never commit them or put them in the installer.
2. **Create the Vercel project:** [vercel.com](https://vercel.com) → *Add New* → *Project* → import
   `wilsonlouis1987-oss/IandI.extension` from GitHub. Set **Root Directory** to `store` (Vercel detects Next.js).
   Vercel's free Hobby plan is for non-commercial use: it is fine for testing, but selling needs the **Pro** plan.
3. **Database:** in the project → *Storage* → *Create Database* → **Supabase** → create it and connect it to the
   project; Vercel adds `SUPABASE_URL` and the keys for you. (A Supabase project made on supabase.com works too: add
   `SUPABASE_URL` and `SUPABASE_SECRET_KEY` yourself.) Then open it in Supabase → *SQL Editor* → *New query*, paste
   `supabase/schema.sql` and click **Run**: it makes the licence table and the website enquiries table. Running it
   again is safe.
   **Google sign-in (once):** in Supabase → *Authentication* → *Sign In / Providers* → **Google**, copy the
   *Callback URL*. In Google Cloud Console → *Google Auth Platform*: set up the consent screen (External), add
   `i-and-i-bim.com` under *Branding* → *Authorized domains*, then *Clients* → *Create client* → *Web
   application* with origin `https://store.i-and-i-bim.com` and that callback URL as the redirect URI; publish the
   app under *Audience*. Paste the client ID and secret into the Supabase Google provider and enable it. In
   Supabase → *Authentication* → *URL Configuration*, set *Site URL* to `https://store.i-and-i-bim.com` and add
   `https://store.i-and-i-bim.com/**` to *Redirect URLs*.
4. **Environment variables** (project → *Settings* → *Environment Variables*):

   | Name | Value |
   | --- | --- |
   | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Razorpay → Account & Settings → API Keys (use **Test** keys first) |
   | `RAZORPAY_WEBHOOK_SECRET` | Any long random text; enter the same text in the Razorpay webhook |
   | `LICENCE_PRIVATE_KEY` | The single line in `LICENCE_PRIVATE_KEY.txt` from step 1 |
   | `RESEND_API_KEY`, `MAIL_FROM` | Resend API key, and a sender on a domain verified in Resend |
   | `CONTACT_TO` | Where contact-form messages and website enquiries go (one address, or several separated by commas) |
   | `ADMIN_TOKEN` | Your admin password (16 or more characters) |
   | `SHOP_URL` | `https://store.i-and-i-bim.com` |

   Then redeploy (*Deployments* → latest → *Redeploy*), because new variables apply to new deployments.
5. **Domain:** project → *Settings* → *Domains* → add `store.i-and-i-bim.com`. Then in **GoDaddy** → *My Products* →
   `i-and-i-bim.com` → *DNS* → *Add new record*:

   | Type | Name | Value | TTL |
   | --- | --- | --- | --- |
   | CNAME | `store` | the value Vercel shows, usually `cname.vercel-dns.com` | 1 hour |

   Leave the existing records for `@` and `www` alone: they point i-and-i-bim.com to GitHub Pages. Vercel adds HTTPS by itself
   once the record works.
6. **Razorpay webhook:** Razorpay → *Settings* → *Webhooks* → `https://store.i-and-i-bim.com/api/razorpay-webhook` (or
   the project's `….vercel.app` address while testing), event `payment.captured`, secret = `RAZORPAY_WEBHOOK_SECRET`.
7. **Revit extension:** in `revit/IandI.extension/lib/iilic_core.py` (`SERVER` already points here) set `PUBLIC_KEY_XML` to
   the contents of `public_key.xml`, then build the installer (GitHub *Actions → Build Revit installer*).
8. **Installer download:** put it at `public/downloads/I_and_I_BIM_Tools_Installer_2.0.0.exe` (the Download buttons link
   there) and push.
9. **Your own computers:** give each one an owner file so every tool runs there without a key. In Revit:
   *Licence → Licence status*, copy *This computer's ID*. Then here: `npm run make-owner-file -- <ID> "Office PC 1"`, and
   copy the `owner-....json` it writes to that computer as `%APPDATA%\IandI\owner.json`. Restart Revit. Owner files are
   git-ignored; never give one to a customer.
10. **Test purchase** in Razorpay Test mode on `/buy`: the key email should arrive within a minute; activate it in Revit,
    deactivate, activate again. Then switch to Live keys and turn on International Payments for USD.
