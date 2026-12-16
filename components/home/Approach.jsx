// <section> from the original index.html.
export default function Approach() {
  return (
    <section className="band" id="approach" style={{ paddingTop: '0' }}>
      <div className="wrap">
        <div className="head">
          <div>
            <p className="kick">Our approach</p>
            <h2>
              Plan. Design. <em>Coordinate.</em> Deliver.
            </h2>
          </div>
          <p className="lead">
            Engineering knowledge, practical BIM workflows, clear communication and reliable technical
            delivery.
          </p>
        </div>
        <div className="steps">
          <div className="step">
            <span className="w">Plan</span>
            <p>
              Brief, scope and the level of detail each deliverable needs. BIM Execution Plan, standards and
              Common Data Environment set up.
            </p>
          </div>
          <div className="step">
            <span className="w">Design</span>
            <p>
              Interior, architectural, structural and engineering models, with visuals that help you decide
              early.
            </p>
          </div>
          <div className="step">
            <span className="w">Coordinate</span>
            <p>
              Architecture, structure, MEP and facade reviewed together. Clashes and RFIs closed before they
              reach site.
            </p>
          </div>
          <div className="step">
            <span className="w">Deliver</span>
            <p>
              Fit-out and shop drawings, fabrication details, construction documents and as-built records.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
