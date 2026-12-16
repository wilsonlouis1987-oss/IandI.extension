# I&I BIM Tools for Revit

I&I BIM Tools is a pyRevit extension that runs Dynamo automation graphs for Revit workflows.

- **Website:** https://i-and-i-bim.com/ (static Next.js site in this folder, hosted on GoDaddy)
- **Store, checkout and licence server:** https://store.i-and-i-bim.com/ (Next.js app in [`store/`](store/), hosted on Netlify; setup in [store/README.md](store/README.md))
- **Revit extension v2.0 source (167 tools + Licence button):** [revit/IandI.extension](revit/IandI.extension/) — installer built by `.github/workflows/build-installer.yml`
- **Latest installer release:** https://github.com/wilsonlouis1987-oss/IandI.extension/releases/latest
- **Earlier license API (Python, for the v1 extension):** [license_server](license_server/)
- **License deployment guide:** [DEPLOY_RENDER.md](license_server/DEPLOY_RENDER.md)

## Website (Next.js)

The company website is a [Next.js](https://nextjs.org/) App Router project exported as a static site: `npm run build` writes it to `out/`, and the contents of `out/` are uploaded to the GoDaddy hosting (`public_html`).

| Path | Contents |
| --- | --- |
| `app/page.jsx` | Home page: metadata, fonts, structured data and the page sections in order |
| `app/home.css` | Home page styles |
| `app/store/` | `/store.html`: forwards old links to store.i-and-i-bim.com |
| `components/home/` | One component per page section (header, hero, services, projects, team, contact, footer, ...) |
| `components/home/HomeScripts.jsx` | Client component that runs the page's interactive scripts once after load |
| `lib/home/` | The interactive scripts (project gallery and modal, project ring, store, sliders, enquiry form, team cards) and the project data |
| `public/` | Images and video (`public/media/`), `sitemap.xml` and the Google verification file |

Requires Node.js 20.9 or later.

```bash
npm install
npm run dev      # http://localhost:3000
npm run build    # static site in out/
npm run preview  # serve out/ locally
npm run format   # Prettier
```

To add a project to the gallery, add an entry to `lib/home/projects-data.js` and put its images in `public/media/`.

## Free tools

The current 10 no-license tool IDs are A02, A07, B01, B12, B15, B16, B22, C03, D09 and D13.

## Pro licensing status

The integrated source package has online guards in the main Python node of all 59 Dynamo graphs (10 Free + 49 Pro), plus a pyRevit License Manager. The license API source supports issue, activate, validate, device deactivate and revoke. API unit tests run in GitHub Actions.

**Release is not production-ready yet:** the live HTTPS API has not been deployed because the configured persistent database service requires Render billing setup; Revit/Dynamo runtime QA and a refreshed installer are pending; no official checkout or automated key delivery is connected. Please do not purchase Pro until the website announces a tested release.

An updated integrated source ZIP has been prepared for the owner, but it has not yet been attached as a public GitHub release asset.