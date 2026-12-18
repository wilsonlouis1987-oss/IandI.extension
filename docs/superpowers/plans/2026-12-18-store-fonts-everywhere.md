# Store fonts and header on both sites Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every page of the website and the store uses the store's fonts, and the website and the store's inner pages get the store's black-and-gold header.

**Architecture:** Font swap by replacing family names in the existing stylesheets and the Google Fonts URLs. The website header keeps its component and markup, gains the logo image, and is restyled by one block appended to the end of `app/home.css` (the file layers many overrides; the last block wins). The store header moves its phone rules into its own stylesheet so the inner pages can reuse the component.

**Tech Stack:** Next.js 16.5.2 (website: static export; store: Vercel), plain CSS, Google Fonts.

**Spec:** `docs/superpowers/specs/2026-12-18-store-fonts-everywhere-design.md`

## Global Constraints

- Fonts: Space Grotesk for names, headings, numbers and buttons; Inter for text, menus and forms. Loaded from Google Fonts with `display=swap` and a preconnect to fonts.googleapis.com, as the store does.
- Fallbacks are sans-serif: `'Space Grotesk', Inter, system-ui, sans-serif` and `Inter, system-ui, sans-serif`.
- Store header colours: background `#000000`, divider and border `#3A2E14`, name `#E8C877`, small line `#B8B8B8`, menu `#F1F1F1`, hover and current link `#E8C877`.
- Logo height in the header: 64 px; 44 px at 640 px wide and below.
- The website keeps its colours and layout (cream pages, bronze accents, navy hero, dark footer). No text, price, link or behaviour changes.
- Every page fits a 375 px wide phone: `document.documentElement.scrollWidth === innerWidth`.
- Store logo motion (owner's pick, "Glow and stars"), copied from the main site: glow `drop-shadow(0 4px 16px rgba(0, 0, 0, 0.55)) drop-shadow(0 0 22px rgba(232, 193, 114, 0.25))`; stars twinkle `4.5s ease-in-out infinite` (the site's `rgtw`); a gold shine crosses the logo `6s cubic-bezier(0.45, 0, 0.25, 1) 1s infinite` (the site's `lshine`). Reduced motion: no shine, stars still.

## Review Focus

- A phone 375 px wide: headers and big headings must not spill past the screen edge.
- Big headings set in Space Grotesk at the old Cormorant sizes look about a fifth bigger: none may wrap into more lines than before on a 1280 px screen.
- Google Fonts blocked or slow: text must fall back to a sans-serif, never a serif.
- Store inner pages: the header menu links must reach the right part of the store home (`/#download` and so on).
- A visitor whose phone asks for reduced motion: any moving logo must stand still.

---

### Task 1: Website fonts

**Files:**
- Modify: `app/page.jsx` (FONTS_URL)
- Modify: `app/home.css`

- [ ] **Step 1: Check the current state fails** — build (`npm run build`), then
  `grep -c "Cormorant\|Cinzel\|Jost\|Pinyon" out/index.html` → expected: more than 0.
- [ ] **Step 2: Fonts URL** — `FONTS_URL = 'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap'`.
- [ ] **Step 3: Replace families in `app/home.css`** — `'Cormorant Garamond'` (with its `Georgia,` and `serif` fallbacks), `Cinzel` and `'Pinyon Script'` (with `cursive`) → `'Space Grotesk', Inter, system-ui, sans-serif`; `Jost` → `Inter, system-ui, sans-serif`. Weight 300 becomes 400. Letter-spacing on former Cinzel rules drops from `0.14em` to `0.04em`.
- [ ] **Step 4: Upright accents** — the gold `em` in headings stays gold but `font-style: normal` (Space Grotesk has no italic).
- [ ] **Step 5: Size pass** — screenshot the hero, the section headings, the stats and the contact section at 1280 px and 375 px. Any former Cormorant rule whose text now wraps into more lines than on the live site gets its sizes (px and `clamp()` values) multiplied by 0.82 in that same rule.
- [ ] **Step 6: Verify** — build; `grep -c "Cormorant\|Cinzel\|Jost\|Pinyon" out/index.html` → 0; in the browser `getComputedStyle(document.querySelector('h2')).fontFamily` starts with `"Space Grotesk"` and `getComputedStyle(document.body).fontFamily` starts with `Inter`; with Google Fonts blocked, both computed stacks still end in `sans-serif`; `scrollWidth === innerWidth` at 375 px.
- [ ] **Step 7: Commit** — `git commit -- app/page.jsx app/home.css -m "Website: store fonts"`.

### Task 2: Website header in the store look

**Files:**
- Modify: `components/home/Header.jsx`
- Modify: `app/home.css` (one block appended at the end, headed `/* Store look: header */`)

**Interfaces:**
- Produces: `.brand` holds `<img src="/media/logo-hero.png" alt="I&I BIM Engineering Consultant">` then the existing name span; the hero already loads that file, so the header costs no extra download.

- [ ] **Step 1: Markup** — add the logo `img` as the first child of `a.brand`; the name span keeps "I&I BIM Engineering" and `<small>Consultant · Kochi</small>`.
- [ ] **Step 2: Styles** — `header` background `#000000` with a `1px solid #3A2E14` bottom border; logo 64 px tall; name span with a `1px solid #3A2E14` left border and 14 px left padding, name 18 px Space Grotesk 700 `#E8C877`, small line 12 px Inter `#B8B8B8`; menu links 15 px Inter `#F1F1F1`, `#E8C877` on hover; the Store button and "Private consultation" gold: `#E8C877` text and border on black, black text on `#E8C877` on hover. At 640 px and below: logo 44 px, name span hidden, as on the store. The top strip with the email stays as it is.
- [ ] **Step 3: Verify** — build; in the browser at 1280 px: header background `rgb(0, 0, 0)`, name colour `rgb(232, 200, 119)`, logo `getBoundingClientRect().height === 64`; at 375 px: logo height 44, `scrollWidth === innerWidth`, the Contact button visible. Screenshot both.
- [ ] **Step 4: Commit** — `git commit -- components/home/Header.jsx app/home.css -m "Website: store-style black header"`.

### Task 3: Store header on Refund, Privacy and Terms

**Files:**
- Create: `store/components/store/header.css` (the `.hdr-*` phone rules moved out of `store/app/store-home.css`)
- Modify: `store/components/store/Header.jsx` (imports `./header.css`; menu links become `/`, `/#download`, `/#docs`, `/#faq`, `/#contact`)
- Modify: `store/app/store-home.css` (the moved rules removed)
- Modify: `store/components/store/LegalPage.jsx` (renders `<Header />` in place of its own `<header>`)
- Modify: `store/app/buy/buy.css` (its `header` and `header a` rules removed)

- [ ] **Step 1: Verify the gap** — on `/refund` the header has no `img`: `document.querySelector('header img') === null`.
- [ ] **Step 2: Move the phone rules, change the links, use the header on the inner pages** as listed above.
- [ ] **Step 3: Verify** — `npm test` passes; `npx next build` passes; on `/refund`, `/privacy` and `/terms`: `header img` exists, 5 menu links, clicking "FAQ" lands on `/#faq` with the FAQ section in view; store home header looks as before (screenshot compare); 375 px: `scrollWidth === innerWidth`.
- [ ] **Step 4: Commit** — the five files by path, `-m "Store: full header on Refund, Privacy and Terms"`.

### Task 4: Checkout bar with the logo and name

**Files:**
- Modify: `store/components/buy/Checkout.jsx` (`.co-bar`)
- Modify: `store/app/buy/checkout.css`

- [ ] **Step 1: Markup** — `a.co-brand` holds `<img src="/img/logo-hero.png" alt="I&I BIM Engineering Consultant">` (from Task 5; still, no motion while paying) and the name span "I&I BIM Tools" with `<small>for Autodesk Revit</small>`, divider as in the store header; "Secure checkout" stays on the right; no menu.
- [ ] **Step 2: Styles** — bar height 64 px, logo 40 px tall (32 px at 640 px and below, where the name span hides).
- [ ] **Step 3: Verify** — on `/buy`: `.co-bar img` height 40 at 1280 px, 32 at 375 px; `scrollWidth === innerWidth` at 375 px; the four checkout steps still work up to the Google sign-in button (no sign-in).
- [ ] **Step 4: Commit** — both files by path, `-m "Checkout: store logo and name in the bar"`.

### Task 5: Store logo glow and stars

**Files:**
- Create: `store/public/img/logo-hero.png` (copy of the website's `public/media/logo-hero.png`: the same logo with a see-through background, which the glow and the shine need; `logo.png` is opaque and stays the favicon)
- Modify: `store/components/store/Header.jsx`, `store/components/store/header.css`

**Interfaces:**
- Produces: `/img/logo-hero.png`, used by Task 4's checkout bar.

- [ ] **Step 1: Verify the gap** — on the store home, `document.getAnimations().filter(a => a.effect.target.closest('header')).length === 0`.
- [ ] **Step 2: Markup** — the header logo becomes `<span className="hdr-fx">` holding the `img` (`/img/logo-hero.png`), `<span className="hdr-shine" aria-hidden="true">` and `<span className="hdr-stars" aria-hidden="true">` with six `<i>`.
- [ ] **Step 3: Styles** in `header.css` — the glow on the `img`; the shine masked by `/img/logo-hero.png`, gradient and timing as the main site's `.lshine`; stars 2 px white dots placed around the bridge towers, each with its own delay; `@media (prefers-reduced-motion: reduce)` hides the shine and stops the stars.
- [ ] **Step 4: Verify** — on `/` and `/refund`: the header `img` filter contains `drop-shadow`; `getAnimations()` in the header lists the shine and six twinkles; with reduced motion emulated, none; screenshot the header.
- [ ] **Step 5: Commit** — the three files by path, `-m "Store: logo glow, shine and stars as on the main site"`.

### Task 6: The two remaining pages

**Files:**
- Modify: `app/store/page.jsx` (the website's `/store` forwarding page)
- Modify: `store/app/admin/page.jsx`, `store/app/admin/admin.css`

- [ ] **Step 1:** both pages load the same Google Fonts URL as their site and set `font-family: Inter, system-ui, sans-serif`, headings Space Grotesk.
- [ ] **Step 2: Verify** — computed `fontFamily` of `body` starts with `Inter` on both; the forwarding page still forwards to the store.
- [ ] **Step 3: Commit** — the three files by path, `-m "Store fonts on the forwarding and admin pages"`.

### Task 7: Publish

- [ ] **Step 1:** push to `main` (with `pull --rebase` first: the ribbon session pushes too); wait for "Publish I&I website to GitHub Pages" and "Store tests and build" to succeed.
- [ ] **Step 2:** deploy the store with the usual Vercel command.
- [ ] **Step 3: Verify live** — https://i-and-i-bim.com/ and https://store.i-and-i-bim.com/ (`/`, `/buy`, `/refund`): the font checks from Tasks 1 and 6, the header checks from Tasks 2 to 4 and the logo checks from Task 5 pass on the live pages.
