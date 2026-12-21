# Website pages and the I&I BIM Tools page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Six real pages on i-and-i-bim.com built from the existing sections, an indexable I&I BIM Tools page at /store, and a menu, footer and sitemap that point to them; the home page unchanged.

**Architecture:** One shared frame component (fonts, icon sprite, header, footer, page scripts) used by the home page and every new page; each page is an App Router page that lists its sections. The page scripts get a guard per section so they run on any page. The tools page reads the store's own data files at build time.

**Tech Stack:** Next.js 16.5.2 static export (GitHub Pages), plain CSS in app/home.css.

**Spec:** `docs/superpowers/specs/2026-12-21-website-pages-design.md`

## Global Constraints

- Addresses: `/about`, `/services`, `/projects`, `/bim-automation`, `/contact`, `/store` (static export, `trailingSlash: false`).
- Every page: its own `<title>`, meta description, canonical `https://i-and-i-bim.com<path>`, exactly one `<h1>`.
- Titles end with ` | I&I BIM Engineering Consultant`.
- Store links: Download free trial `https://store.i-and-i-bim.com/#download`; Buy a licence `https://store.i-and-i-bim.com/#licence`.
- The home page's sections, order and in-page links stay as they are.
- Header fit: logo drawn at 64 px above 1024 px, 48 px from 641 to 1024 px, 44 px on phones; smallest gap between header items at least 12 px at 641–2560 px (10 px on phones, as today).

## Review Focus

- A page without the projects section (for example /contact): the enquiry form must still send, and no script error may appear.
- The home page after the shell change: project ring, project pop-up, LOD viewer, counters, enquiry form, video and team cards must still work.
- The header with the new menu labels at 1181–1359 px and on tablets: nothing may touch or spill.
- Prices on /store must equal the store's price list; a price change there must show on the next website build.
- Old links: i-and-i-bim.com/store.html and the store's own address keep working.

---

### Task 1: Shared frame and the five section pages

**Files:**
- Create: `components/home/SiteShell.jsx` (fonts link, IconSprite, `<Header current={path}>`, `<main id="top">`, overlays, Footer, HomeScripts; imports `app/home.css`)
- Create: `components/home/PageIntro.jsx` (kicker, `<h1>`, lead) and `lib/home/page-meta.js` (`pageMeta({ path, title, description })` → title, description, canonical, openGraph)
- Create: `app/about/page.jsx`, `app/services/page.jsx`, `app/projects/page.jsx`, `app/bim-automation/page.jsx`, `app/contact/page.jsx`
- Modify: `app/page.jsx` (uses SiteShell; same sections, JSON-LD and metadata), `app/layout.jsx` (metadataBase), `app/home.css` (page intro styles)
- Create: `scripts/check-pages.mjs` (static checks of `out/`)

- [ ] **Step 1: Failing check** — `scripts/check-pages.mjs` asserts for each of the six addresses: `out/<page>.html` exists, has a unique title and description, the canonical above, one `<h1>`; run it → FAIL.
- [ ] **Step 2: Build the frame and pages** as listed; home keeps its sections in the same order.
- [ ] **Step 3: Verify** — `npm run build`; `node scripts/check-pages.mjs pages` passes; `node scripts/check-look.mjs 1 2 7` still passes.
- [ ] **Step 4: Commit** the files by path.

### Task 2: Page scripts run on every page

**Files:** Modify: `lib/home/projects.js` (one guard per part: project cards and pop-up need `#c3t`, the LOD viewer `#lxs`, the enquiry form `#fm`; the scroll reveals, accordions and LOD row run anywhere).

- [ ] **Step 1: Failing check** — in the browser, /contact: an empty submit of the enquiry form must show "Please add your name, a phone or email, and what you need." and the console must be free of errors. Before the fix: the form reloads the page or the console shows a TypeError.
- [ ] **Step 2: Add the guards.**
- [ ] **Step 3: Verify** — on every page: no console errors; /contact empty submit shows the message; /services LOD tabs switch; /projects renders 11 project cards; home: ring, LOD viewer, counters and the enquiry message as before.
- [ ] **Step 4: Commit.**

### Task 3: The I&I BIM Tools page at /store

**Files:** Modify: `app/store/page.jsx` (no forward, no noindex); Create: `components/home/ToolsPage.jsx`; Create: `public/media/bim-tools-ribbon.png` (copy of `store/public/img/ribbon.png`); Modify: `app/home.css` (tools page styles).

- [ ] **Step 1: Failing check** — check-pages `tools`: `out/store.html` has no `http-equiv="refresh"` and no `noindex`; shows ₹1,499, ₹2,499, ₹9,999, ₹14,999 and ₹19,999 (computed from the store's price list); both store buttons; the ribbon image.
- [ ] **Step 2: Build the page:** intro, ribbon picture in a dark frame, six group cards (name, tool count, three tool names), price cards, the two buttons.
- [ ] **Step 3: Verify** — build; check-pages `tools` passes; browser at 1280 and 375 px: no overflow (the ribbon picture scrolls inside its frame), no console errors.
- [ ] **Step 4: Commit.**

### Task 4: Menu, footer and sitemap

**Files:** Modify: `components/home/Header.jsx` (links: Services, Projects, BIM Automation, BIM Tools, About; "Private consultation" → /contact; logo → /; `aria-current="page"` on the current link), `components/home/Footer.jsx` (page links), `public/sitemap.xml` (seven addresses), `app/home.css` (current-link colour).

- [ ] **Step 1: Failing check** — check-pages `nav`: every page's header links to the five pages and /contact; the sitemap lists seven addresses; footer has no bare `#` links except on the home page's own sections.
- [ ] **Step 2: Change the menu, footer and sitemap.**
- [ ] **Step 3: Verify** — build; check-pages `nav` passes; header-fit browser test at 641–2560 px meets the Global Constraints on the home page and on /about.
- [ ] **Step 4: Commit.**

### Task 5: Review and publish

- [ ] **Step 1:** fresh reviewer on the whole change; fix Critical and Important findings with a failing check first.
- [ ] **Step 2:** push to main; wait for "Publish I&I website to GitHub Pages"; on the live site run check-pages' checks against the live pages and the browser checks from Tasks 2–4.
