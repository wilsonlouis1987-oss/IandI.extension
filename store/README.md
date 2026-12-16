# I&I BIM Tools store (store.i-and-i-bim.com)

The online store for **I&I BIM Tools for Revit**: the store page, Razorpay checkout, automatic licence keys by email, the
licence server the Revit **Licence** button talks to, and the owner's admin page. It is a Next.js app hosted on
**Netlify**. The company website (i-and-i-bim.com) is a separate static site in the repository root, hosted on GoDaddy.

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

- **Prices and products:** `lib/server/catalog.js` only (INR in paise, USD in cents). Prices written on the store page are
  display text, so change both together.
- **Tool list on the store page:** `lib/store/tools.js`.
- **Licence storage:** Netlify Blobs (store `iilicence`), set up automatically by Netlify.
- **Contact form:** Netlify Forms. The form is declared in `public/__forms.html` (Netlify cannot see forms inside Next.js
  pages) and `components/store/ContactForm.jsx` posts to it.

## Work on it

Requires Node.js 22.12 or later.

```bash
cd store
npm install
npm run dev      # http://localhost:3000 (pages; the /api routes need Netlify, see below)
npm test         # offline test of the whole licence flow, with stand-ins for Razorpay, Resend and storage
npm run build
```

The API routes use Netlify Blobs, which only exists on Netlify. To run them locally, use the Netlify CLI
(`npx netlify dev`) after linking the site.

## Go live (once)

1. **Make the signing keys** on your own PC: `cd store && npm run make-keys`. Keep `private_key.pem` safe. These files are
   git-ignored: never commit them or put them in the installer.
2. **Create the Netlify site:** Netlify → *Add new site* → *Import an existing project* → GitHub →
   `wilsonlouis1987-oss/IandI.extension`. Set **Base directory** to `store`. Netlify reads the build settings from
   `store/netlify.toml`.
3. **Environment variables** (Netlify → *Site configuration* → *Environment variables*):

   | Name | Value |
   | --- | --- |
   | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Razorpay → Account & Settings → API Keys (use **Test** keys first) |
   | `RAZORPAY_WEBHOOK_SECRET` | Any long random text; enter the same text in the Razorpay webhook |
   | `LICENCE_PRIVATE_KEY` | The single line in `LICENCE_PRIVATE_KEY.txt` from step 1 |
   | `RESEND_API_KEY`, `MAIL_FROM` | Resend API key, and a sender on a domain verified in Resend |
   | `ADMIN_TOKEN` | Your admin password (16 or more characters) |
   | `SHOP_URL` | `https://store.i-and-i-bim.com` |

   Then redeploy (*Deploys* → *Trigger deploy*).
4. **Forms:** Netlify → *Forms*. If it shows *Enable form detection*, turn it on and redeploy.
5. **Domain:** Netlify → *Domain management* → *Add a domain* → `store.i-and-i-bim.com`. Then in **GoDaddy** →
   *My Products* → `i-and-i-bim.com` → *DNS* → *Add new record*:

   | Type | Name | Value | TTL |
   | --- | --- | --- | --- |
   | CNAME | `store` | your Netlify address, e.g. `iandi-store.netlify.app` | 1 hour |

   Leave the existing records for `@` and `www` alone: they keep i-and-i-bim.com on GoDaddy. Netlify adds HTTPS by
   itself once the record works (minutes to a few hours).
6. **Razorpay webhook:** Razorpay → *Settings* → *Webhooks* → `https://store.i-and-i-bim.com/api/razorpay-webhook`, event
   `payment.captured`, secret = `RAZORPAY_WEBHOOK_SECRET`.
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
