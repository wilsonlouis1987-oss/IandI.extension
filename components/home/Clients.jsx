// <section> from the original index.html.
export default function Clients() {
  return (
    <section className="band whob" id="clients">
      <div className="wrap">
        <div className="head">
          <div>
            <p className="kick">Who we work with</p>
            <h2>
              Built around <em>your role</em> on the project.
            </h2>
          </div>
          <p className="lead">
            Whether you design, engineer, build or develop, we plug into your team and deliver the models and
            drawings you need.
          </p>
        </div>
        <div className="wgrid">
          <a className="wt" href="#services">
            <svg viewBox="0 0 40 40" aria-hidden="true">
              <path d="M6 34V14l14-8 14 8v20M14 34V22h12v12" />
            </svg>
            <h3>Architects</h3>
            <p>BIM models, documentation, details and visuals from your design intent.</p>
          </a>{' '}
          <a className="wt" href="#services">
            <svg viewBox="0 0 40 40" aria-hidden="true">
              <path d="M6 8h28v5H23v14h11v5H6v-5h11V13H6z" />
            </svg>
            <h3>Structural engineers</h3>
            <p>Steel and concrete models, framing plans, shop and precast drawings.</p>
          </a>{' '}
          <a className="wt" href="#services">
            <svg viewBox="0 0 40 40" aria-hidden="true">
              <path d="M4 14h14v6h18M4 26h22v-6" />
              <circle cx="12" cy="14" r="3" />
            </svg>
            <h3>MEP consultants</h3>
            <p>Services coordination, ceiling zones, clash resolution and MEP shop drawings.</p>
          </a>{' '}
          <a className="wt" href="#services">
            <svg viewBox="0 0 40 40" aria-hidden="true">
              <path d="M5 34h30M9 34V16l11-8 11 8v18M16 34v-8h8v8" />
            </svg>
            <h3>Contractors and fabricators</h3>
            <p>Construction, fabrication and as-built drawings that hold up on site.</p>
          </a>{' '}
          <a className="wt" href="#services">
            <svg viewBox="0 0 40 40" aria-hidden="true">
              <rect x="6" y="6" width="12" height="28" />
              <rect x="22" y="14" width="12" height="20" />
            </svg>
            <h3>Developers</h3>
            <p>Masterplans, townships and visuals that help you decide and sell early.</p>
          </a>{' '}
          <a className="wt" href="#interiors">
            <svg viewBox="0 0 40 40" aria-hidden="true">
              <path d="M6 30V19a4 4 0 0 1 8 0v4h12v-4a4 4 0 0 1 8 0v11z" />
            </svg>
            <h3>Interior designers</h3>
            <p>Fit-out, ceilings, joinery and finishes drawn to install.</p>
          </a>
        </div>
      </div>
    </section>
  );
}
