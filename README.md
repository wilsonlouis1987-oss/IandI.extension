# I&I BIM Tools for Revit

I&I BIM Tools is a pyRevit extension that runs Dynamo automation graphs for Revit workflows.

- **Website:** https://i-and-i-bim.com/ (static Next.js site in this folder, published by GitHub Pages)
- **Store, checkout and licence server:** https://store.i-and-i-bim.com/ (Next.js app in [`store/`](store/), hosted on Vercel; setup in [store/README.md](store/README.md))
- **Revit extension v2.0 source (167 tools + Licence button):** [revit/IandI.extension](revit/IandI.extension/) — installer built by `.github/workflows/build-installer.yml`
- **Installer:** I&I BIM Tools 2.0.0, downloaded from the store at https://store.i-and-i-bim.com/ (the old v1 release was retired on 21 Dec 2026)
- **Project status, history and to-do list:** [docs/PROJECT_KNOWLEDGE.md](docs/PROJECT_KNOWLEDGE.md)

## Website (Next.js)

The company website is a [Next.js](https://nextjs.org/) App Router project exported as a static site: `npm run build` writes it to `out/`, and `.github/workflows/pages-store.yml` publishes it to GitHub Pages on every push to `main` that changes the website. The domain is registered at GoDaddy and its DNS points to GitHub Pages.

| Path | Contents |
| --- | --- |
| `app/page.jsx` | Home page: metadata, fonts, structured data and the page sections in order |
| `app/home.css` | Home page styles |
| `app/about/`, `app/services/`, `app/projects/`, `app/bim-automation/`, `app/contact/` | The other pages, each made of home page sections inside `components/home/SiteShell.jsx` |
| `app/store/` | `/store`: the I&I BIM Tools page, with prices and tools read from the store's data |
| `components/home/` | One component per page section (header, hero, services, projects, team, contact, footer, ...) |
| `components/home/HomeScripts.jsx` | Client component that runs the page's interactive scripts once after load |
| `lib/home/` | The interactive scripts (project gallery and modal, project ring, sliders, "Why us" video, enquiry form, team cards) and the project data |
| `public/` | Images and video (`public/media/`), `sitemap.xml`, `robots.txt` and the Google verification file |
| `scripts/check-pages.mjs` | Checks the built pages: `node scripts/check-pages.mjs pages tools nav icons team` |

Requires Node.js 20.9 or later.

```bash
npm install
npm run dev      # http://localhost:3000
npm run build    # static site in out/
npm run preview  # serve out/ locally
npm run format   # Prettier
```

To add a project to the gallery, add an entry to `lib/home/projects-data.js` and put its images in `public/media/`.

## Licensing (v2.0)

- **Trial:** the 10 tools A02, A07, B01, B12, B15, B16, B22, C03, D09 and D13 run fully for 30 days on each computer, without a key; every other tool shows a "licence needed" message and stops until a licence is activated.
- **Licences:** bought on the store (Razorpay), emailed as a key, and activated in Revit with the **Licence** button. The licence server is part of the store app in [`store/`](store/) (`/api/licence`); the check inside Revit is `revit/IandI.extension/lib/iilic_core.py`.
- **Owner computers:** a signed owner file per computer (`npm run make-owner-file` in `store/`), see [store/README.md](store/README.md).

**Not live yet:** the store still has to be deployed to Vercel with its database and keys, `PUBLIC_KEY_XML` has to be set in the extension, and the tools have not yet been tested in Revit. Do not sell licences until a test purchase and activation have worked (go-live steps in [store/README.md](store/README.md)).
