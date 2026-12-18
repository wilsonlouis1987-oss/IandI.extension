# Store fonts and header on both sites: design

Date: 2026-12-18. Approved by the owner in chat ("Store fonts everywhere", then "Keep its colours").

## Intent

The website (i-and-i-bim.com) and the store (store.i-and-i-bim.com) should feel like one brand.
The owner picked the store's look: its fonts on every page, and its black-and-gold header.

## Goals

- Every page of both sites uses the store's two fonts:
  - Space Grotesk for names, headings, numbers and buttons;
  - Inter for text, menus and forms.
- The website's main header becomes the store's black bar: the bridge logo, "I&I BIM Engineering" in
  gold with "Consultant · Kochi" under it, a white menu that turns gold on hover, and gold Store and
  Private consultation buttons. The thin strip above it, with the email, stays.
- The store's Refund, Privacy and Terms pages get the full store header (logo, name, menu).
- The checkout keeps its short bar, so buyers have fewer ways to leave while paying, but with the same
  logo and name as the store header.

## Non-goals

- The website keeps its colours and layout: cream pages, bronze accents, navy hero, dark footer.
- No change to text, prices, links or how anything works.

## Anti-goals

- Pages must not load slower or jump while fonts load (keep `display=swap` and the preconnects).
- Nothing may break on phones: every header must still fit at 375 px wide.

## Constraints

- Website: Next.js static export on GitHub Pages; styles in `app/home.css`; fonts loaded in
  `app/page.jsx`. Store: Next.js on Vercel; each page brings its own stylesheet.
- Space Grotesk has no italic, so the hero's italic gold "modelled" becomes upright gold.

## Approaches

1. **Website fonts everywhere** (Cinzel, Cormorant Garamond, Jost on the store too). Not chosen.
2. **Store fonts everywhere, the website keeps its colours.** Chosen: one type system and one header
   style across both sites, at a fraction of the work, and the photo-led website keeps its feel.
3. **Store fonts and colours everywhere.** Not chosen: a full website redesign, a much bigger job.

## Left to the builder

- Exact sizes and weights per element, matched to the store's header and headings.
- Which logo file the website header uses (the store's `/img/logo.png` or a website copy).
- The website's one-line `/store` forwarding page and the store's admin page also get the two fonts.
