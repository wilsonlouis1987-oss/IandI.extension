// <section> from the original index.html.
export default function LodLadder() {
  return (
    <section className="band lodb" id="lod">
      <div className="wrap">
        <div className="head">
          <div>
            <p className="kick">Level of Development</p>
            <h2>
              From massing to <em>as-built.</em>
            </h2>
          </div>
          <p className="lead">
            LOD defines how much geometric detail and reliable information a model carries at each stage of a
            project. One building, our Royal Conservatory of Brussels model, from LOD 100 to LOD 500. Tap a
            level or swipe the model.
          </p>
        </div>
        <div className="lx" id="lx">
          <div
            className="lxs"
            id="lxs"
            aria-roledescription="carousel"
            aria-label="Royal Conservatory of Brussels model at each level of development"
          >
            <img
              className="lxi on"
              src="/media/lod-100-conceptual-massing-of.webp"
              alt="LOD 100 conceptual massing of the Royal Conservatory"
              width="1376"
              height="768"
            />{' '}
            <img
              className="lxi"
              src="/media/lod-200-schematic-design-of.webp"
              alt="LOD 200 schematic design of the Royal Conservatory"
              width="1376"
              height="768"
              loading="lazy"
            />{' '}
            <img
              className="lxi"
              src="/media/lod-300-detailed-design-of.webp"
              alt="LOD 300 detailed design of the Royal Conservatory"
              width="1376"
              height="768"
              loading="lazy"
            />{' '}
            <img
              className="lxi"
              src="/media/lod-400-fabrication-and-assembly.webp"
              alt="LOD 400 fabrication and assembly model of the Royal Conservatory"
              width="1376"
              height="768"
              loading="lazy"
            />{' '}
            <img
              className="lxi"
              src="/media/lod-500-as-built-royal.webp"
              alt="LOD 500 as-built Royal Conservatory with its site"
              width="750"
              height="488"
              loading="lazy"
            />{' '}
            <span className="lxchip" id="lxchip">
              LOD 100 · Conceptual massing
            </span>{' '}
            <span className="lxn" id="lxn">
              01 / 05
            </span>{' '}
            <button type="button" className="lxa lxp" id="lxp" aria-label="Previous level">
              ←
            </button>{' '}
            <button type="button" className="lxa lxnx" id="lxnx" aria-label="Next level">
              →
            </button>
          </div>
          <div className="lxt" role="tablist" aria-label="Level of development" id="lxt">
            <span className="lxbar" aria-hidden="true">
              <i id="lxfill" />
            </span>
          </div>
          <div className="lxd" id="lxd" aria-live="polite" />
        </div>
      </div>
    </section>
  );
}
