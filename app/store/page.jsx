import './store.css';

// Served as /store.html (static export), the same address as the original store page.
export const metadata = {
  title: 'I&I BIM Tools — Free + Pro',
  description: 'I&I BIM Tools for Revit: 10 free tools and Pro tools with online license checks.',
};

export default function StorePage() {
  return (
    <main>
      <header>
        <small>I&amp;I BIM Engineering Consultant</small>
        <h1>
          Revit tools.
          <br />
          <span style={{ color: 'var(--gold)' }}>Free + Pro.</span>
        </h1>
        <p>
          I&amp;I BIM Tools brings practical BIM automation into Revit. Begin with the selected Free tools;
          the Pro source now includes per-tool online license checks and a License Manager.
        </p>
        <a className="btn" href="https://github.com/wilsonlouis1987-oss/IandI.extension/releases/latest">
          Current installer release
        </a>
        <a className="btn secondary" href="https://github.com/wilsonlouis1987-oss/IandI.extension">
          GitHub project
        </a>
      </header>
      <section className="cards">
        <article className="card">
          <span className="tag">Free · no license required</span>
          <h2>10 Free tools</h2>
          <div className="ids">
            A02 · Levels from Excel
            <br />
            A07 · Project Units
            <br />
            B01 · Grids from CAD
            <br />
            B12 · Line/CAD to Wall
            <br />
            B15 · Shaft Openings
            <br />
            B16 · Slab on Outer Wall
            <br />
            B22 · Grids from Image/CAD
            <br />
            C03 · Wall Skirting
            <br />
            D09 · Sheets from View List
            <br />
            D13 · Area Statement FAR
          </div>
        </article>
        <article className="card">
          <span className="tag">Pro · license required</span>
          <h2>Online license gate</h2>
          <p>
            49 other tool graphs now contain the Pro validation guard in their main Dynamo Python node. The
            License Manager supports activation, checking and device deactivation.
          </p>
          <p>
            Pro requires an HTTPS license API. The backend source and tests are available in the repository.
          </p>
          <a
            className="btn secondary"
            href="https://github.com/wilsonlouis1987-oss/IandI.extension/tree/main/license_server"
          >
            License API source
          </a>
        </article>
      </section>
      <div className="status">
        <strong>Launch status:</strong> Source integration and automated checks are complete. The live API has
        not been deployed because the configured persistent database service requires Render billing setup.
        Revit/Dynamo runtime QA and the refreshed installer are also pending. Do not purchase or pay for Pro
        yet; no official checkout or automatic key delivery is connected.
      </div>
      <footer>
        Only buy or activate Pro after the official HTTPS service, payment flow and Revit runtime tests are
        published.
      </footer>
    </main>
  );
}
