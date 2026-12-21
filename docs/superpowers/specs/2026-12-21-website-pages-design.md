# Real pages for the website, and an I&I BIM Tools page: design

Date: 2026-12-21. Approved by the owner in chat ("Keep the home page"), after asking (via the ribbon
session) for search-engine sitelinks and for i-and-i-bim.com/store to become a real tools page.

## Intent

Search engines show sitelinks (a list of sub-pages under the result) only for sites with real pages at
their own addresses, linked from the menu. Today i-and-i-bim.com is one long page whose menu jumps to
sections, and /store only forwards to the store. The owner wants real pages, and the store's products
visible under the main site's result.

## Goals

- Six pages at their own addresses, each with its own title, two-line description, canonical address and
  one H1, built from the sections the site already has:
  - /about: the studio, who you work with (#clients), the approach (#approach), the team (#team).
  - /services: all services (#services, #interiors) and the levels of detail (#lod).
  - /projects: selected projects (#projects) with the project pop-up.
  - /bim-automation: scripts and add-ins (#automation, with its video pop-up) and Revit families.
  - /contact: the enquiry form (#contact) and the questions (#faq).
  - /store: "I&I BIM Tools for Revit": what the tools do (167 tools in 6 groups, 10 free for 30 days,
    Revit 2026 tested, 2024/2025/2027 in beta), the ribbon picture, prices read from the store's own price
    list (single tools from ₹1,499, packs from ₹2,499, All Access Yearly ₹9,999, All Access Pro ₹14,999,
    usually ₹19,999), and buttons "Download free trial" (store /#download) and "Buy a licence"
    (store /#licence). Indexable; no longer a forward.
- The home page stays exactly as it is (its sections, order and in-page links).
- The header menu links to the pages (Services, Projects, BIM Automation, BIM Tools, About); the
  "Private consultation" button goes to /contact; the logo goes to /. The current page is marked.
- The footer links go to the pages (for example Interior design → /services#interiors).
- sitemap.xml lists the home page and the six pages.

## Non-goals

- No new text for the five section pages beyond a short page intro (kicker, H1, two lines).
- Payments, sign-in, licences and the store stay at store.i-and-i-bim.com (the Revit tools check
  licences there).
- No change to the store app.

## Anti-goals

- Nothing on the home page may break: the project ring, project pop-up, LOD viewer, counters, enquiry
  form, video and team cards must work as today.
- No page may show a script error, and the enquiry form must work on /contact.
- The header must still fit at every width (logo at full size, no touching items).

## Constraints

- Static export on GitHub Pages: /about is served from about.html.
- The page scripts (lib/home/projects.js) run every part in one function, so a page missing one
  section would stop the rest; each part must check that its section is there.
- Prices come from store/lib/server/catalog.js and tool counts from store/lib/store/tools.js, both plain
  data files with no imports.

## Approaches

1. **Keep the home page; new pages reuse its sections.** Chosen by the owner: nothing built is lost or
   rewritten; each section appears on the home page and on its own page.
2. **Home page becomes an overview** with one card per page. Not chosen: a big change to the owner's
   showcase page.

## Left to the builder

- The page intro wording and each page's title and description.
- Which three tool names illustrate each tool group (taken from the store's list).
- How the menu fits: which links hide on tablets.
