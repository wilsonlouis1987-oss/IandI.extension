// <section> from the original index.html.
export default function Families() {
  return (
    <section className="band fm" id="families">
      <div className="wrap">
        <div className="head">
          <div>
            <p className="kick">Revit families</p>
            <h2>
              Family modelling, with <em>detailing.</em>
            </h2>
          </div>
          <p className="lead">
            Bespoke furniture and equipment modelled as families, then drawn up with plans, elevations and
            sections, so what is designed is what gets built.
          </p>
        </div>
        <div className="fm-sl" aria-roledescription="carousel" aria-label="Family modelling sheets">
          <div className="fm-st">
            <figure className="fm-s on">
              <div className="fm-img">
                <img
                  src="/media/wooden-playground-perspective-render-top.webp"
                  alt="Wooden playground: perspective render, top view, site plan, section and elevations"
                  loading="lazy"
                />
              </div>
              <figcaption>
                <span className="fm-n">01 / 02</span>
                <h3>Wooden Playground</h3>
                <p className="fm-sh">Sheet: Site plan &amp; elevations</p>
                <ul>
                  <li>Render, top view and colour palette</li>
                  <li>Site plan, scale 1:50</li>
                  <li>Section A-A, scale 1:50</li>
                  <li>Front and side elevations, scale 1:100</li>
                </ul>
              </figcaption>
            </figure>
            <figure className="fm-s">
              <div className="fm-img">
                <img
                  src="/media/curved-reception-desk-furniture-details.webp"
                  alt="Curved reception desk, furniture details"
                  loading="lazy"
                />
              </div>
              <figcaption>
                <span className="fm-n">02 / 02</span>
                <h3>Curved Reception Desk</h3>
                <p className="fm-sh">Sheet A-101: Reception area furniture details</p>
                <ul>
                  <li>Rendered view of the desk around the column</li>
                  <li>Plan, front elevation and side elevation</li>
                  <li>Section A-A through desk and column</li>
                  <li>Levels and dimensions marked on every view</li>
                </ul>
              </figcaption>
            </figure>
          </div>
          <button type="button" className="fm-b fm-p" aria-label="Previous sheet">
            ‹
          </button>{' '}
          <button type="button" className="fm-b fm-x" aria-label="Next sheet">
            ›
          </button>
          <div className="fm-d">
            <button type="button" className="on" aria-label="Sheet 1" />
            <button type="button" aria-label="Sheet 2" />
          </div>
        </div>
      </div>
    </section>
  );
}
