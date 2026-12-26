# I&I BIM: project knowledge file

**Last updated:** 17 Dec 2026, 19:30 IST. Licence and installer parts updated 21 Dec 2026.
**Covers:** the Claude Code work of 16–17 Dec 2026 on the company website, the I&I BIM Tools store, the licence
server and the Revit extension.
**Purpose:** one place that says what exists, how it fits together, what was done, where work stopped, what is on
hold and what still has to be done. Read this first before changing anything.

> No secrets are written here, and none must ever be: no keys, passwords, tokens or webhook secrets. They live only
> in the Vercel, Razorpay, Supabase, Resend and Google dashboards. This repository is **public**.

---

## 0. Status at a glance

| Area                                    | State                       | Notes                                                                                                                                                 |
| --------------------------------------- | --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Company website https://i-and-i-bim.com | **Live**                    | Next.js static site on GitHub Pages, valid HTTPS                                                                                                      |
| https://www.i-and-i-bim.com             | **Partly working, on hold** | `http://www…` redirects fine; `https://www…` shows a certificate warning (GitHub has not issued the www certificate yet)                              |
| Website enquiry form                    | **Live**                    | Saves every enquiry to Supabase table `enquiries`                                                                                                     |
| Enquiry / licence / contact emails      | **On hold**                 | Resend key is set, but Resend refuses to send: `i-and-i-bim.com` is not verified in that Resend account                                               |
| Store https://store.i-and-i-bim.com     | **Live (test mode)**        | Next.js on Vercel; Razorpay **test** keys; licences by Revit year (2024–2027)                                                                         |
| Payments → licence                      | **Works in test mode**      | Test payment → Razorpay webhook → licence saved and listed in `/admin` (confirmed 17 Dec)                                                             |
| Google sign-in before payment           | **Built, NOT deployed**     | Code is on `main` (commit `e2e04e5`); production still runs the version without sign-in. Waiting for Google to be switched on in Supabase             |
| Licence activation / trial inside Revit | **Set up (18 Dec)**         | Signing key set in Vercel and the real public key in the extension; the store's signatures check out against it. Test a full activation in Revit (P0) |
| Installer download on the store         | **Live**                    | `/downloads/I_and_I_BIM_Tools_Installer_2.0.0.exe`, with the real key (18 Dec) and the new ribbon (21 Dec)                                            |
| Real sales                              | **Not ready**               | See the go-live checklist (section 5)                                                                                                                 |

---

## 1. What exists and how it fits together

```
Visitors ──► i-and-i-bim.com (GitHub Pages, static Next.js)
               │  Store buttons ──────────────► store.i-and-i-bim.com
               │  Enquiry form  ── POST ───────► store.i-and-i-bim.com/api/enquiry ──► Supabase "enquiries"
               │                                                         └─ (email via Resend, on hold)
Customers ──► store.i-and-i-bim.com (Vercel, Next.js)
               │  /buy ── (Google sign-in: built, not live) ── /api/create-order ──► Razorpay order
               │  Razorpay ── webhook ──► /api/razorpay-webhook ──► licence in Supabase "iilicence_records"
               │                                                   └─ licence key email via Resend (on hold)
Revit + pyRevit + I&I BIM Tools extension ── /api/licence ──► activate / refresh / deactivate / trial
```

### 1.1 Repositories

| Repository                                                        | What it is                                                                                                         |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `wilsonlouis1987-oss/IandI.extension` (**public**, branch `main`) | Everything: website (repo root), store (`store/`), Revit extension v2.0 (`revit/IandI.extension/`), GitHub Actions |
| `wilsonlouis1987-oss/blank-app`                                   | Unrelated Streamlit template. Checked on 16 Dec: **not** connected to Vercel. Nothing else was done there          |

All work was pushed straight to `main` of IandI.extension, as the owner asked.

### 1.2 Company website: https://i-and-i-bim.com

- **Code:** repository root. Next.js 16.5.2, React 19.3.1, App Router, `output: 'export'` (static files in `out/`).
- **Converted on 16 Dec** from the old single `index.html` (about 15 MB with 52 embedded images) and `store.html`.
  The conversion was checked to be identical: same DOM, pixel-identical screenshots, same interactions.
- **Hosting:** GitHub Pages, published by `.github/workflows/pages-store.yml` on every push to `main` that touches
  `app/**`, `components/**`, `lib/**`, `public/**`, `package*.json`, `next.config.mjs`, the workflow itself, or the
  store's price list and tool list (`store/lib/server/catalog.js`, `store/lib/store/tools.js`), which `/store` shows.
  It first runs `node scripts/check-pages.mjs pages tools nav team speed` on the built pages; a failed check stops the publish.
- **Custom domain:** `i-and-i-bim.com`, set in GitHub → repository Settings → Pages. Certificate: Let's Encrypt,
  valid until 25 Feb 2027 (GitHub renews it).
- **Main files:**
  - `app/page.jsx`: page metadata, fonts, JSON-LD and the order of sections.
  - `app/about`, `app/services`, `app/projects`, `app/bim-automation`, `app/contact`, `app/store`: the other pages
    (21 Dec), each made of home page sections inside `components/home/SiteShell.jsx`. `lib/home/page-links.js`
    sends a section link (such as "Enquire about …") to the page that has the section.
  - `app/favicon.ico`, `app/icon.png`, `app/apple-icon.png` (and the same in `store/app/`): the tab and search
    result icons, made from the I&I bridge mark of the square logo (21 Dec).
  - `app/home.css`: all styles.
  - `components/home/*.jsx`: one component per section.
  - `components/home/HomeScripts.jsx`: runs the page scripts once in the browser.
  - `lib/home/*.js`: the page scripts (project gallery and pop-up, 3D project ring, families slider, "Why us" video,
    LOD explorer, team cards, floating call button, enquiry form) and the project data.
  - `public/media/`: images and video.
  - `public/sitemap.xml` and the Google verification file.
- **`/store`:** the I&I BIM Tools page (21 Dec): what the tools do, prices from the store's price list, and Download
  and Buy buttons to https://store.i-and-i-bim.com/. Old `store.html` links land here.
- **404 page** (`app/not-found.jsx`, 21 Dec): GitHub Pages shows it for unknown addresses. An address ending in `/`
  (such as `/about/`) is sent on to the page without it.
- **Speed on mobile data** (26 Dec): the fonts are on the site itself (`public/fonts/`, `app/fonts.css`; the store has its
  own copy). Tiles and the project ring show small pictures from `public/media/small/`; run
  `node scripts/small-images.mjs` after adding or changing a project picture. `public/sw.js` keeps pages, fonts and
  pictures in the browser, because GitHub Pages allows only 10 minutes and has no setting for it; change `VERSION` in it
  to throw every visitor's kept files away. The `speed` checks in `scripts/check-pages.mjs` stop a heavy page from going
  live.
- **Leadership section** (owner's requests, 21 Dec): each card shows only the role. "View profile" opens a pop-up with
  the person's photo and name, the role and the description.
- **Store buttons:** the header **Store** button, the Services "Tools store" button and the two Automation "Open the
  tools store" buttons link to https://store.i-and-i-bim.com/. Changed 17 Dec: before that they opened an old
  "Script store" pop-up, which said checkout was not connected. That pop-up was removed completely the same day.
- **Enquiry form** (Contact section, or a pop-up on phones):
  - Sends JSON to `https://store.i-and-i-bim.com/api/enquiry`.
  - If that works, the visitor sees "Thank you, your enquiry has been sent".
  - If it fails (offline, server down), the visitor sees the old "copy and email" view instead, so nothing is lost.
  - A hidden `website` field traps bots.

### 1.3 Store: https://store.i-and-i-bim.com

- **Code:** `store/`, a separate Next.js 16.5.2 app with its own `package.json`.
  - The store page: `app/page.jsx`, built from `components/store/*`.
  - The checkout: `app/buy/` with `components/buy/Checkout.jsx`.
  - The admin page: `app/admin/` with `components/admin/Admin.jsx`.
  - API routes: `app/api/*/route.js`, each wrapping a handler in `lib/server/handlers/`.
- **Hosting:** Vercel.
  - Team slug `i-and-i-bim-engineering-consultant`, project **`iandi-store`**.
  - IDs (not secrets): project `prj_Ao8fCVbDo2xtRGrcS6Hq8WtwaoAg`, team `team_KPJqMZs75fK7Hn5liUyrgD3B`.
  - Plan: **Hobby** (free). Hobby is for non-commercial use, so upgrade to Pro before real sales. Runtime logs on
    Hobby are kept only about 1 hour.
- **Deployment:** the Vercel project is **not** connected to GitHub. Pushing to `main` does **not** deploy the store.
  It is deployed with the Vercel CLI (`vercel deploy --prod`) from a copy of `store/`. See section 6.2.
- **Production right now** runs the store code of commit `c94f115`. `main` is ahead by `e2e04e5` (Google sign-in),
  which is deliberately **not deployed**. See section 3.
- **Domains:** `store.i-and-i-bim.com` (added 17 Dec, certificate by Vercel, valid until 17 Mar 2027 and renewed
  automatically) and the original `iandi-store.vercel.app` (still works).
- **Page layout** (since 17 Dec), modelled on the classic "download / licensing by Revit version" page style:
  1. Title and hero, then the ribbon preview, then "Already bought a licence? See activation steps".
  2. **Three columns, one row per Revit year (2027 → 2021):** **Download** | **All Access Pro · Single User** |
     **Office Licence**. Revit 2024–2027 have Buy Now and Download buttons; 2021–2023 say "Coming soon".
  3. A discount note, then the **All Access Yearly** banner (covers every Revit version for one year).
  4. Featured tools, packs A–F, the full tool list (167 tools, filterable), activation steps, docs, contact form, FAQ.
- **User guide** (`app/guide/`, 22 Dec): `/guide`, linked from "Documentation and support". Install, trial, the 10 free
  tools, licences, activation and problems, in simple English. Its facts are in `lib/store/guide.js`; `npm test` compares
  them with the Revit extension and the licence server.
- **API routes:**

| Route                        | What it does                                                                                                                                                                                                                                                |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /api/catalog`           | Products, prices and the Revit versions on sale                                                                                                                                                                                                             |
| `POST /api/create-order`     | Makes a Razorpay order at the catalogue price (the browser cannot set the price). On `main` it also requires Google sign-in (not deployed yet)                                                                                                              |
| `POST /api/razorpay-webhook` | `payment.captured` → checks the signature and amount → creates the licence → emails the key (email on hold)                                                                                                                                                 |
| `POST /api/licence`          | Called by Revit: `activate`, `refresh`, `deactivate`, `trial`                                                                                                                                                                                               |
| `POST /api/admin`            | Admin actions with the admin password: `list`, `get`, `create`, `revoke`, `restore`, `reset`, `resend`, `problems`                                                                                                                                          |
| `POST /api/contact`          | The store's own contact form → email to `CONTACT_TO` (fails until email works)                                                                                                                                                                              |
| `POST /api/enquiry`          | The **website** enquiry form → row in Supabase `enquiries`, plus email when Resend works. Accepts only `https://i-and-i-bim.com` and `https://www.i-and-i-bim.com` (CORS and an Origin check); `ENQUIRY_ORIGINS` can add more, e.g. `http://localhost:3000` |

- **Admin page:** https://store.i-and-i-bim.com/admin. The password is the Vercel setting `ADMIN_TOKEN`, which must
  be at least 16 characters (otherwise the page reports it). It lists licences and can create, revoke, restore, reset
  computers and resend.
- **Tests:** `cd store && npm test` runs an offline test of every server route, with stand-ins for Razorpay, Resend,
  Supabase and Google sign-in. GitHub Actions runs it, plus a build, on every push that touches `store/`
  (`.github/workflows/store-tests.yml`).

### 1.4 Database: Supabase (one project)

- Created through Vercel's Supabase integration. That integration added `SUPABASE_*`, `NEXT_PUBLIC_SUPABASE_*` and
  `POSTGRES_*` settings to the Vercel project. To open it: Vercel → Storage → the database → **Open in Supabase**.
- The owner confirmed there is only **one** Supabase project.
- **Tables** (both made by `store/supabase/schema.sql`; it is safe to run again):
  - `public.iilicence_records`: one row per record (`key` text primary key, `value` jsonb, `updated_at`). Keys look
    like:
    - `lic/IIBT-…`: licences
    - `trial/<computer id>`: trials
    - `pay/<payment id>`: payments already handled
    - `problem/…`: payments or emails that need follow-up
  - `public.enquiries`: one row per website enquiry (`id`, `created_at`, `name`, `contact`, `company`, `service`,
    `project`, `message`, `page`). See them in Supabase → Table Editor → `enquiries`. Created 17 Dec. There are two
    test rows, "Setup check (Claude)" and "Email check (Claude)", which can be deleted.
- **Security:** row level security is on with no policies, and `anon` and `authenticated` have no rights. Only the
  store's server reads and writes the tables, using the secret key through Supabase's REST API. The store uses no
  database library on the server.
- **Auth (users):** Google sign-in for customers is built but waiting for setup (section 4.3). Accounts will appear in
  Supabase → Authentication → Users.

### 1.5 Payments: Razorpay

- Mode: **test**. The Vercel settings `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` hold **test** keys (`rzp_test_…`).
- Webhook, in Razorpay test mode:
  - URL `https://store.i-and-i-bim.com/api/razorpay-webhook`; changed from the vercel.app address on 17 Dec.
  - Event `payment.captured`.
  - Its secret equals the Vercel setting `RAZORPAY_WEBHOOK_SECRET`.
- Confirmed working on 17 Dec: test payment → webhook → licence listed in `/admin`.
- The checkout lets the customer pay in INR (India) or USD. Prices always come from `store/lib/server/catalog.js`.

### 1.6 Email: Resend (on hold)

- Vercel settings `RESEND_API_KEY` and `CONTACT_TO` were added on 17 Dec. `MAIL_FROM` is **not** set, so it defaults to
  `I&I BIM Tools <licence@i-and-i-bim.com>`.
- Resend refuses every email: _"The i-and-i-bim.com domain is not verified"_.
- GoDaddy already has a `resend._domainkey` TXT record and a `send` record (a CNAME to `send.forge.rmta.net`, with MX
  `feedback.forge.rmta.net`). These were probably added for a **different** Resend account, perhaps by whoever made the
  handover. The domain is not verified in the owner's account.
- What waits on email:
  - Enquiry notifications. Enquiries are still saved.
  - Licence-key emails to buyers. Licences are still created; the failure is logged as `problem/mail-<key>`.
  - The store contact form, which shows "could not be sent".
- No code change or redeploy is needed once the domain is verified.
- Company mail (`info@i-and-i-bim.com`) is on **Zoho** (MX `mx.zoho.in`, SPF `include:zoho.in`). Never touch those
  records.

### 1.7 Customer sign-in: Google via Supabase Auth (built, not live)

- `/buy` shows the product and price, then **"Sign in with Google to continue"**. The Pay button appears only after
  sign-in. The chosen product, Revit year and currency are kept through the Google round trip.
- The licence goes to the **Google email**; the form has no email box any more. The account id is saved on the
  Razorpay order (`notes.user_id`) and on the licence (`userId`).
- The server checks each order's sign-in with Supabase (`signedInUser` in `store/lib/server/core.js`):
  - no, forged or expired token, or an unconfirmed email → 401 "Please sign in with Google to buy."
  - Supabase or Razorpay unreachable → a clear 502.
- Browser code: `store/lib/store/supabase-browser.js`, using `@supabase/supabase-js` **2.120.0** (PKCE flow, session in
  the browser). Version 2.120.0 was pinned on purpose instead of 2.120.1, which was only two days old at the time.
- It uses the existing settings `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (or `…_ANON_KEY`).
- Tested: store tests, plus a real browser against a stand-in for Supabase Auth (PKCE). **Not** tested with real
  Google.
- Google's account screen will say "continue to <project>.supabase.co". Showing the store's name instead needs a paid
  Supabase custom domain.

### 1.8 Revit extension v2.0 and licensing

- **Source:** `revit/IandI.extension/`, from the handover zip. It is a pyRevit extension: an "I&I BIM Tools" tab with
  10 panels and **167 tools** in groups A–F, plus a **Licence** button. pyRevit (free) must be installed.
- **Licensing code:** `revit/IandI.extension/lib/iilic_core.py`.
  - `SERVER = https://store.i-and-i-bim.com`.
  - Trial: 10 tools (A02, A07, B01, B12, B15, B16, B22, C03, D09, D13) run fully for 30 days; the other tools need a
    licence key: they show a "licence needed" message and stop (they never ran as preview; wording fixed 18 Dec).
  - The trial is recorded on the store for each computer (`trial/<computer id>` in Supabase), so reinstalling does
    not restart it.
  - Licence files are signed with RSA-SHA256 and checked offline in Revit with .NET `RSACryptoServiceProvider`. Revit
    re-checks with the server every 7 days and allows 23 more offline days.
  - Files are stored in `%APPDATA%\IandI\`.
- **Signing key (since 18 Dec):** `PUBLIC_KEY_XML` holds the real public key (`b6cdc66`), and `LICENCE_PRIVATE_KEY` is
  set in Vercel. The private key itself stays on the owner's PC.
  - Vercel's dashboard saved that setting without its BEGIN/END lines. `signingKey()` in `store/lib/server/core.js`
    rebuilds the key from any such paste (`e95a456`, `d7ccad0`). Checked with the real key as Vercel saved it: the
    store signs, and the extension's public key accepts the signature.
  - A setting that is not a private key makes the licence route answer Revit "The licence server is not ready" (503),
    and the Vercel log says what is wrong with it (its length and BEGIN/END lines, never its content).
- **Owner computers (16 Dec):** the old `IANDI_OWNER` environment-variable bypass, which anyone could set, was replaced
  by **signed owner files**. `npm run make-owner-file -- <computer id> "label"` (in `store/`, with the private key)
  writes a file for one computer, which goes to `%APPDATA%\IandI\owner.json`. The API never issues owner files.
- **Licence keys** look like `IIBT-XXXXX-XXXXX-XXXXX-XXXXX`. Seats are computers that can be active at the same
  time: 1 for every single-user product, 5 for Office and 25 for Enterprise.
  - A further computer is refused until another is deactivated (in Revit: Licence → Deactivate), or until `/admin`
    resets the key, which frees all its computers.
  - Each key is for one Revit version, except All Access Yearly (every version). A Yearly key stops at its end date.
- **Revit years:** on sale 2024, 2025, 2026 and 2027 (`REVIT_VERSIONS` in `store/lib/server/catalog.js`). The extension
  has no version gate of its own. 2026 is marked **Tested**; 2024, 2025 and 2027 are marked **Beta**. **2024 was added
  on 17 Dec without testing the tools on it.**

### 1.9 Installer and GitHub Actions

| Workflow              | What it does                                                                                                                                                          |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pages-store.yml`     | Builds the website and publishes it to GitHub Pages                                                                                                                   |
| `store-tests.yml`     | `npm ci`, `npm test`, `npm run build` in `store/`                                                                                                                     |
| `build-installer.yml` | Windows runner: Inno Setup compiles `revit/IandI.extension/setup.iss` and uploads the installer as an Actions **artifact** (artifacts expire; not published anywhere) |

- **Old v1 installer: retired on 21 Dec 2026.** It was published before any licence check existed. The root
  `I_and_I_BIM_Tools_Installer.exe` and `.github/workflows/build.yml` were removed, and release `v1.0.0` and its tag
  were deleted from GitHub. Copies downloaded before then (3 downloads) still exist on those computers.
- The installer puts the extension in `%APPDATA%\pyRevit\Extensions\I_and_I_BIM_Tools.extension` and checks that pyRevit
  is installed. It is not code-signed, so Windows SmartScreen will warn.
- The store's Download buttons point to `/downloads/I_and_I_BIM_Tools_Installer_2.0.0.exe`, which **does not exist**
  (404). The file was never put in `store/public/downloads/`.

### 1.10 DNS at GoDaddy (`i-and-i-bim.com`, nameservers `ns45/ns46.domaincontrol.com`)

| Name                | Type  | Value                                                                      | For                                                 |
| ------------------- | ----- | -------------------------------------------------------------------------- | --------------------------------------------------- |
| `@`                 | A ×4  | `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` | GitHub Pages (website)                              |
| `www`               | CNAME | `wilsonlouis1987-oss.github.io`                                            | GitHub Pages (added 16 Dec)                         |
| `store`             | CNAME | `f3e7039418500cc0.vercel-dns-017.com`                                      | Vercel store (added 17 Dec)                         |
| `@`                 | MX    | `mx.zoho.in` (10), `mx2.zoho.in` (20), `mx3.zoho.in` (50)                  | Zoho mail, **do not touch**                         |
| `@`                 | TXT   | `v=spf1 include:zoho.in ~all`                                              | Zoho mail SPF, **do not touch**                     |
| `resend._domainkey` | TXT   | DKIM key (from an unknown Resend account)                                  | Resend, may need replacing (4.2)                    |
| `send`              | CNAME | `send.forge.rmta.net`                                                      | Resend-style sending record of unknown origin (4.2) |

No CAA records on the apex, so any certificate authority is allowed. The domain caches "record not found" answers for
10 minutes, so wait that long after adding a record before re-checking.

### 1.11 Products and prices (`store/lib/server/catalog.js`, the only place to change prices)

The INR and USD amounts are what is **charged**. The struck-through "regular" prices on the page ($249, $149) are
display constants in `store/components/store/Download.jsx` and `YearlyPlan.jsx`.

| SKU         | Product                                   | Seats | Per Revit version? | INR           | USD                               |
| ----------- | ----------------------------------------- | ----- | ------------------ | ------------- | --------------------------------- |
| `PRO`       | All Access Pro (single user)              | 1     | yes, one-time      | ₹14,999       | $179 (shown "$249 → $179")        |
| `YEAR`      | All Access Yearly (every version, 1 year) | 1     | no                 | ₹9,999 / year | $119 / year (shown "$149 → $119") |
| `OFFICE`    | Office licence (5 users)                  | 5     | yes                | ₹79,999       | $999                              |
| `ENT`       | Enterprise licence (25 users)             | 25    | yes                | ₹3,19,999     | $3,999                            |
| `PACK_A`    | Pack A, Setup & Standards                 | 1     | yes                | ₹6,999        | $89                               |
| `PACK_B`    | Pack B, Model Creation                    | 1     | yes                | ₹7,999        | $99                               |
| `PACK_C`    | Pack C, Interiors & Finishes              | 1     | yes                | ₹3,999        | $49                               |
| `PACK_D`    | Pack D, Documentation & Sheets            | 1     | yes                | ₹6,999        | $89                               |
| `PACK_E`    | Pack E, Export & QA                       | 1     | yes                | ₹2,499        | $29                               |
| `PACK_F`    | Pack F, BIM Data & Manager                | 1     | yes                | ₹5,499        | $69                               |
| `SUITE_BEP` | BEP + Project & Folder Suite              | 1     | yes                | ₹5,499        | $69                               |
| `TOOL`      | Single tool (code chosen at checkout)     | 1     | yes                | ₹1,499        | $19                               |

"Yearly" is a one-year licence. **Nothing renews automatically**; the customer buys it again. The page text was
corrected to say so on 17 Dec.

### 1.12 Vercel settings on `iandi-store` (names only)

| Setting                                  | State                                           |
| ---------------------------------------- | ----------------------------------------------- |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Set (test keys)                                 |
| `RAZORPAY_WEBHOOK_SECRET`                | Set                                             |
| `ADMIN_TOKEN`                            | Set (16 or more characters)                     |
| `SHOP_URL`                               | Set                                             |
| `RESEND_API_KEY`, `CONTACT_TO`           | Set                                             |
| `MAIL_FROM`                              | **Not set** (uses the default)                  |
| `LICENCE_PRIVATE_KEY`                    | Set (18 Dec); saved without its BEGIN/END lines |
| Supabase settings (listed below)         | Set by the Supabase integration                 |

The Supabase integration's settings are `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY`,
`SUPABASE_ANON_KEY`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_JWT_SECRET`, `SUPABASE_PROJECT_REF`,
`NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` and `POSTGRES_*`.

New or changed settings apply only to **new** deployments, so redeploy after changing them.

---

## 2. Timeline of the work

Times are IST. Commit hashes refer to `main` of IandI.extension.

### 16 Dec 2026

1. **blank-app:** checked whether it was connected to Vercel. It was not (no `vercel.json` or `.vercel`, no
   deployments).
2. **Cloned IandI.extension** into the session.
3. **Website converted to Next.js** (`b88150d`, `4d4e8df`). Every section became a component, the inline scripts
   became modules and the embedded images became files. The result was verified identical to the original (DOM,
   pixels, interactions).
4. **Old site sources removed**: `index.html`, `store.html` and the temporary `assets/site-source/`.
5. **Handover zip read** (`I_and_I_BIM_Tools_Handover.zip`). It held a store website for Netlify with Razorpay and a
   licence server, the Revit extension v2.0 (167 tools) and docs.
6. **Store rebuilt as a Next.js app** in `store/` (`3da14fa`). The page was verified against the original; the only
   intentional difference was a fixed card spacing.
7. **Revit extension v2.0 source added** (`2e39f9a`) and the **installer workflow** `build-installer.yml` created; it
   built successfully.
8. **Owner bypass fixed** (`e5366ef`): the `IANDI_OWNER` environment variable was replaced with signed owner files.
9. **Old Python licence server removed** (`a9af5aa`): `license_server/`, `render.yaml` and its test workflow.
10. **Deployment attempts on Netlify.** These failed because the Netlify account's credits were used up ("Account
    credit usage exceeded"), and the site was behind team SSO.
    - The Netlify site `iandi-store` still exists and should be deleted (to-do).
    - **Moved the store to Vercel** (`53bab79`).
    - **Storage moved from Upstash Redis to Supabase** (`e2c17fd`), using table `iilicence_records`.
11. **Razorpay set up in test mode.** Problems found and fixed along the way:
    - Live keys had been entered at first; they were replaced with test keys.
    - The secret was mismatched.
    - The admin password failed: spaces are now trimmed (`5bed859`), and a too-short `ADMIN_TOKEN` is reported
      (`aa0a358`).
    - Razorpay settings now ignore surrounding spaces (`d903e52`).
    - The webhook gave "Bad signature" until the secret was set again identically in Razorpay and Vercel.
    - Result: test payment → licence listed in `/admin`.
12. **Website showed a GitHub Pages 404.**
    - Cause: Pages was not enabled. The repository had most likely been made private on a free plan, and a site
      published the same day was gone.
    - The owner made the repository **public** and enabled Pages.
    - The publish workflow's push trigger was restored (`c937c1a`).
    - Site live again at about 00:30 IST on 17 Dec.
13. **`www` set up:** CNAME `www` → `wilsonlouis1987-oss.github.io` added at GoDaddy.

### 17 Dec 2026

14. **`www` certificate:** the domain was removed and re-saved in GitHub Pages, and the DNS check became
    **successful**. The certificate was still not issued after two 90-minute watches (last check 19:25 IST).
    **On hold.**
15. **Store domain:**
    - `store.i-and-i-bim.com` added to the Vercel project, and the owner added the GoDaddy CNAME. The certificate was
      issued at about 17:25 IST.
    - The Razorpay webhook was moved to the new domain, and a test payment was confirmed working.
    - The host was added to the Claude environment's allowed list so it could be tested.
16. **Website enquiries → Supabase** (`178f907`):
    - New `POST /api/enquiry` and table `enquiries`; the owner ran the SQL.
    - The website form was changed to send the enquiry, with the copy-and-email view as fallback.
    - The Resend email helper and message cleaning were shared with the store contact form.
    - Verified live: test row saved at 17:50 IST.
17. **Email setup started, then put on hold:** the owner added `RESEND_API_KEY` and `CONTACT_TO`, the store was
    redeployed, and Resend refused because the domain is not verified (18:21 IST).
18. **Store page by Revit version** (`a49aaff`, `c94f115`):
    - The by-year table now comes first; Revit 2024 is on sale; Office is bought online for each year.
    - New yearly banner; prices come from the catalogue; old price cards removed.
    - Fixed "[2]" placeholders, the "renews yearly" wording and the "download the ZIP" wording.
    - Deployed and verified live.
19. **Website Store buttons** (`90c9836`): all four now open store.i-and-i-bim.com instead of the old pop-up.
20. **Google sign-in before payment** (`e2e04e5`): built and tested with a stand-in, pushed, **not deployed** (see 3).
21. **Old script-store pop-up removed** from the website (`e2d05b4`): about 700 lines of markup, script, data and CSS.
    The "Why us" video overlay was kept in its own component. Checked identical before and after on desktop and phone
    (apart from the moving 3D carousel). Live.
22. **This knowledge file** was written.

---

## 3. Where work stopped (exact state)

- **Store production = the store code of commit `c94f115`.** `main` also contains `e2e04e5` (Google sign-in). Do
  **not** deploy `main`'s store until Google sign-in is switched on in Supabase. Otherwise nobody can sign in, so
  nobody can pay.
- **Questions waiting for the owner:**
  1. Switch on Google sign-in in Supabase and Google Cloud, then say "Google set up". Steps in 4.3.
  2. Send a screenshot of the DNS records Resend shows for `i-and-i-bim.com`, so the GoDaddy changes can be worked
     out. Email is on hold until then (4.2).
  3. Re-save the custom domain in GitHub Pages if `https://www` still warns (4.1).
- Nothing is half-edited: the working tree is clean and everything is on `main`.
- The website and store GitHub Actions runs for the latest commits all passed.

---

## 4. On hold: how to resume

### 4.1 `www.i-and-i-bim.com` certificate

- **Symptom:** `https://www.i-and-i-bim.com` serves GitHub's `*.github.io` certificate, so browsers warn.
  `http://www…` already redirects to `https://i-and-i-bim.com`.
- **Done so far:** the `www` CNAME is correct, GitHub's DNS check passed, and the domain was removed and re-saved once
  (17 Dec). The apex certificate (from 27 Nov) only covers `i-and-i-bim.com`.
- **Resume:**
  1. Check again. If it still warns, go to GitHub → IandI.extension → Settings → Pages → Custom domain → **Remove**,
     then type `i-and-i-bim.com` → **Save**.
  2. Wait for "DNS check successful", then up to an hour or more.
  3. When **Enforce HTTPS** becomes clickable, tick it.
  4. Do not click Remove repeatedly while waiting: each click restarts the request.
- **Check from a terminal:** `openssl s_client -connect www.i-and-i-bim.com:443 -servername www.i-and-i-bim.com`. The
  subject must be `i-and-i-bim.com` or `www.i-and-i-bim.com`.

### 4.2 Email (Resend)

- **Goal:** enquiry notifications to the owner, licence-key emails to buyers, and the store contact form.
- **Resume:**
  1. In resend.com (the same account the API key came from) → **Domains**. Add or open `i-and-i-bim.com`, pick any
     region, and look at the DNS records table.
  2. Compare it with GoDaddy. The existing `resend._domainkey` TXT and `send` CNAME probably belong to another
     account. Usually:
     - **Replace** the `resend._domainkey` value.
     - **Remove the `send` CNAME** if Resend asks for MX/TXT on `send`; a CNAME cannot share a name with other
       records.
     - **Add** what Resend lists.
     - **Never change the Zoho MX/SPF records on `@`.**
  3. Click **Verify** in Resend.
  4. Optionally set `MAIL_FROM` in Vercel, e.g. `I&I BIM <licence@i-and-i-bim.com>`, and redeploy.
  5. Test: send a website enquiry and check the inbox (and spam).
- **No code change is needed.** It starts working as soon as the domain is verified.
- **Quick stop-gap if needed:** Resend's test sender (`onboarding@resend.dev`) only delivers to the Resend account
  owner's own address. Customer licence emails still need the verified domain.

### 4.3 Google sign-in go-live

- **Owner's setup (about 15 minutes).** The Client secret goes only into Supabase, never into chat or the repo.
  1. Supabase → Authentication → **Sign In / Providers** → **Google**: copy the **Callback URL**.
  2. Google Cloud Console → create a project (for example "I&I BIM Store") → **Google Auth Platform** → Get started:
     - App name "I&I BIM Tools", support email, Audience **External**.
     - **Branding** → Authorized domains: `i-and-i-bim.com`.
     - **Clients** → Create client → **Web application**:
       - Authorized JavaScript origins: `https://store.i-and-i-bim.com`
       - Authorized redirect URIs: the Supabase Callback URL
     - **Create**, then copy the Client ID and Client secret.
     - **Audience** → **Publish app**. Otherwise only listed test users can sign in.
  3. Supabase Google provider: enable it, paste the Client ID and secret, and **Save**.
  4. Supabase → Authentication → **URL Configuration**:
     - Site URL `https://store.i-and-i-bim.com`
     - Redirect URLs: add `https://store.i-and-i-bim.com/**`
- **Then deploy** the store from `main` (section 6.2).
- **Test** with a real Google account: `/buy` → Sign in with Google → back on `/buy` with the same product → Pay
  (test card) → licence in `/admin` with the Google email → user in Supabase → Users.
- **Rollback:** redeploy the store code of commit `c94f115`, or run `vercel rollback` / "Promote" in the Vercel
  dashboard.

---

## 5. To do: go-live checklist and future work

### P0: before taking real money

1. **Licence signing key: done 18 Dec.** The keys were made with `npm run make-keys` on the owner's PC,
   `LICENCE_PRIVATE_KEY` is set in Vercel, and `PUBLIC_KEY_XML` is set in `revit/IandI.extension/lib/iilic_core.py`.
   Still to do:
   1. Keep `private_key.pem` safe and backed up offline. **Never commit it** (`.gitignore` covers it). Losing it means
      every issued licence file must be re-issued.
   2. Make owner files for the office computers if wanted: `npm run make-owner-file -- <computer id> "Office PC 1"`.
2. **Installer download: done.** `store/public/downloads/I_and_I_BIM_Tools_Installer_2.0.0.exe`, built by
   `build-installer.yml` with the real key (18 Dec) and again with the new ribbon (21 Dec). Still to do: test
   installation, the trial and activation in Revit 2026 for real.
3. **Email working** (4.2).
4. **Google sign-in live**, if wanted before launch (4.3).
5. **Razorpay live mode:**
   - Complete Razorpay account activation (KYC).
   - Razorpay usually asks for website pages for Terms, Privacy, Refund/Cancellation, Contact and Shipping/Delivery.
     These pages **do not exist yet** on either site.
   - Put the **live** keys in Vercel and create a **live** webhook (`payment.captured`, same URL, a new secret, also put
     in Vercel). Redeploy.
   - Make one small real payment, then refund it.
6. **Vercel Pro.** Hobby is non-commercial. Turn on two-factor sign-in on Vercel too.
7. **Test the Beta Revit versions** (2024, 2025, 2027), or mark them clearly as untested. 2024 was put on sale without
   testing.
8. **Fill the rest of the Documentation section of the store.** The user guide is there (22 Dec). Training videos and
   release notes still show "[To be recorded]" and "[To be published]", and their links go nowhere (`href="#"`).

### P1: soon

- **`www` certificate** (4.1).
- **Delete the Netlify site `iandi-store`** (the abandoned first attempt).
- **Repository visibility.** The repository is public, so the full extension source and the licence code are
  readable.
  - Option A: move `revit/` (and maybe the store) to a private repository. GitHub Pages on a private repository needs
    a paid GitHub plan.
  - Option B: keep the website in this public repository and move everything else.
- **Small fix:** `store/scripts/make-keys.mjs` messages still say "Netlify"; they should say "Vercel".
- **Connect the Vercel project to GitHub** (root directory `store`) so that pushes deploy automatically, instead of the
  CLI copy procedure. Deploys then follow `main`, so only connect it once `main` is ready for production.
- **A way to see enquiries without Supabase:** an "Enquiries" tab on `/admin`, or a daily email once Resend works.
- **"My licences" page** for signed-in customers, using `userId` on licences. Optionally a Sign-in or Account link in
  the store header.

### P2: later

- A Supabase custom domain, so Google's screen shows the store name instead of `….supabase.co`.
- Clean up old unused CSS in `app/home.css` (classes such as `cfl-*`, `hv*`, `pcard`, `sci`, `scp`, … left over from
  the original site). Check carefully before deleting.
- Monitoring: Vercel Pro log retention or a log drain, and an alert when `problem/…` records appear.
- Code-sign the installer to avoid the SmartScreen warning.
- Revit 2021–2023 support, if the tools are made to work there.

---

## 6. How-to

### 6.1 Publish the website

Push changes to `main`. `pages-store.yml` builds and publishes in about 1–2 minutes; watch GitHub → Actions.

To work on it locally, at the repository root:

```bash
npm install
npm run dev        # http://localhost:3000
npm run build      # static site in out/
npm run preview    # serve out/
```

Use `http://localhost:3000`, not `127.0.0.1`: Next 16 blocks other development origins.

### 6.2 Deploy the store (Vercel)

Pushing does **not** deploy the store. Use one of these:

- **From the owner's PC:** in `store/`, `npx vercel link` (choose the I&I BIM team and project `iandi-store`), then
  `npx vercel deploy --prod`.
- **From a Claude cloud session**, as done so far:
  1. Copy `store/` (without `node_modules`, `.next`, `.vercel`, `.env*`) into a scratch folder. `rsync` is not
     installed there; `tar` works.
  2. Write `.vercel/project.json` there as
     `{"projectId":"prj_Ao8fCVbDo2xtRGrcS6Hq8WtwaoAg","orgId":"team_KPJqMZs75fK7Hn5liUyrgD3B"}`.
  3. Run `vercel deploy --prod --yes --token proxyinjected`. The environment's proxy injects the real Vercel token; the
     placeholder must contain no hyphen. Set `NODE_USE_ENV_PROXY=1` and clear `NO_PROXY`.
  4. Always `diff -rq` the copy against `store/` before deploying. Once, a failed copy step silently deployed old code.
- **Rollback:** Vercel dashboard → Deployments → pick an older one → **Promote** (or `vercel rollback`).

### 6.3 Test the store

```bash
cd store
npm install
npm test          # offline tests of all routes (Razorpay, Resend, Supabase, Google sign-in are stand-ins)
npm run build
npm run dev       # needs a .env.local: `npx vercel env pull .env.local` (never commit it)
```

### 6.4 Change prices or products

Edit `store/lib/server/catalog.js` (paise and cents). Update the display-only "regular" prices in
`store/components/store/Download.jsx` and `YearlyPlan.jsx`, and the text in `Packs.jsx` and `Faq.jsx` if they mention
prices. Then run `npm test` and deploy.

### 6.5 Put a Revit year on or off sale

- `REVIT_VERSIONS` in `store/lib/server/catalog.js` decides what checkout and activation accept.
- The `VERSIONS` list in `store/components/store/Download.jsx` decides which rows appear and their Beta / Tested /
  Soon labels.
- Update the FAQ answer "Which Revit versions are supported?" in `store/components/store/Faq.jsx`.

### 6.6 Where to look

| What                                        | Where                                                                 |
| ------------------------------------------- | --------------------------------------------------------------------- |
| Website enquiries                           | Supabase → Table Editor → `enquiries`                                 |
| Licences, payments, problems                | https://store.i-and-i-bim.com/admin (or Supabase `iilicence_records`) |
| Customer accounts (after sign-in goes live) | Supabase → Authentication → Users                                     |
| Payments                                    | Razorpay dashboard (test / live mode switch)                          |
| Webhook deliveries                          | Razorpay → Account & Settings → Webhooks → the webhook → deliveries   |
| Store errors                                | Vercel → `iandi-store` → Logs (Hobby: about 1 hour only)              |
| Website publish runs                        | GitHub → Actions → "Publish I&I website to GitHub Pages"              |

### 6.7 Supabase SQL

`store/supabase/schema.sql` makes both tables and can be run again safely (SQL Editor → New query → paste → Run).
After creating a table, Supabase's API can take a few seconds to see it; an immediate call may answer "table not
found".

---

## 7. Gotchas and lessons learned

- **Two separate deploy paths:** the website deploys on push (GitHub Pages); the store does **not** (Vercel CLI).
- **Let's Encrypt certificates are dated about an hour before they are issued** (`notBefore`). Don't read the issue
  time from `notBefore`.
- **Vercel settings apply to new deployments only.** Redeploy after changing them.
- **Vercel "sensitive" settings cannot be read back**, not even through the API. Check presence by name only.
- **Razorpay webhook "Bad signature"** means the secrets differ. Set the same secret again in both places; whitespace is
  already ignored.
- **Supabase new tables:** wait a few seconds before the API sees them (error `PGRST205`).
- **GitHub Pages + private repository on a free plan = no site.** That is what caused the 404 on 16 Dec.
- **GitHub Pages `www` certificate:** it is requested only when the custom domain is saved while DNS is already
  correct, so after adding the `www` record, save the domain again.
- **Netlify:** the account's credits were exhausted; it was abandoned for Vercel.
- **In Claude cloud sessions** (network goes through a proxy):
  - npm needs `NO_PROXY= no_proxy= npm_config_noproxy=`.
  - Node `fetch` and the Vercel CLI need `NODE_USE_ENV_PROXY=1`.
  - Only allowed hosts work (see 9).
  - The local git branch there was `claude/nextjs-site` while pushing with `git push origin HEAD:main`. Plain
    `git push origin main` pushed a stale local `main` and was rejected.

## 8. Security rules (keep these)

- Never paste or commit any key, password, token or webhook secret. They go only into the right dashboard:
  - Vercel settings: Razorpay keys, the webhook secret, `ADMIN_TOKEN`, `RESEND_API_KEY`, `LICENCE_PRIVATE_KEY`.
  - Supabase: the Google Client secret.
  - Razorpay: the webhook secret.
- `private_key.pem`, `LICENCE_PRIVATE_KEY.txt`, owner files, `.env*` and `.vercel/` are git-ignored in `store/`. Keep
  it that way.
- Never give owner files to customers.
- The store server never trusts the browser for the price, the licence email (once sign-in is live) or the Revit
  version list.
- Supabase tables are locked (RLS on, no public access). The browser only ever gets the public (publishable) key.
- The repository is public, so assume everything in it is readable.

## 9. Claude cloud environment (for future sessions)

- Cloud environment **"IandI BIM"**, personal, used for both repositories.
- **Allowed hosts:** `api.netlify.com`, `api.netlifysdk.com`, `iandi-store.netlify.app` (plus one Netlify deploy
  address), `iandi-store.vercel.app`, `dns.google`, `i-and-i-bim.com`, `www.i-and-i-bim.com`, `store.i-and-i-bim.com`,
  `rushforthprojects.com`. Package registries are allowed. `checkout.razorpay.com`, `api.razorpay.com`,
  `api.resend.com` and the Supabase project are **not** on the list, so the session cannot reach them.
- **Network secrets** (names only): a Netlify token (`api.netlify.com`), a Netlify extension token
  (`api.netlifysdk.com`), and a **Vercel token** (`api.vercel.com`, header Authorization). Use the placeholder
  `proxyinjected`; the proxy adds the real value.
- **What the session can do:** deploy the store, read Vercel settings (names), domains and logs, and run
  `gh api repos/...` REST calls. It cannot read GitHub Pages settings through the API, or log in to Google, Supabase,
  Razorpay, Resend or GoDaddy. Those steps are the owner's.

## 10. File map

```
/                       website (Next.js static export → GitHub Pages)
  app/page.jsx          sections and metadata;  app/home.css styles;  app/store/ → forwards to the store
  components/home/      one component per section (Header, Hero, Services, Automation, Contact, WhyVideoOverlay, …)
  lib/home/             page scripts: projects.js (gallery, modal, LOD, enquiry form), why-video.js, …
  public/               media, sitemap.xml, Google verification file
  CNAME                 i-and-i-bim.com (legacy; the domain is set in GitHub Pages settings)
  docs/PROJECT_KNOWLEDGE.md         this file
store/                  the store (Next.js on Vercel)
  app/                  pages (/, /buy, /admin) and API routes (app/api/*)
  components/store/     store page sections (Download.jsx = by-year table, YearlyPlan.jsx, Packs, Tools, Faq, …)
  components/buy/       Checkout.jsx (Google sign-in + Razorpay)
  components/admin/     Admin.jsx
  lib/server/           catalog.js (products, prices, Revit years), core.js (storage, sign-in check, signing, email),
                        handlers/ (one per API route)
  lib/store/            tools.js (167 tools for the page), supabase-browser.js (sign-in client)
  scripts/              test-server.mjs, make-keys.mjs, make-owner-file.mjs
  supabase/schema.sql   both tables
revit/IandI.extension/  the pyRevit extension v2.0 (167 tools), lib/iilic_core.py (licensing), setup.iss (installer)
.github/workflows/      pages-store.yml, store-tests.yml, build-installer.yml
```
