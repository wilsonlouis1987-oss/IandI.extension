// <div> from the original index.html.
export default function ProjectModal() {
  return (
    <div className="pm" id="pm" role="dialog" aria-modal="true" aria-labelledby="pmt" hidden>
      <div className="pmbar">
        <span className="pmk" id="pmk" />
        <button type="button" className="pmx" id="pmx" aria-label="Close project">
          Close <span aria-hidden="true">✕</span>
        </button>
      </div>
      <div className="pms" id="pms">
        <figure className="pmh">
          <img id="pmimg" alt="" />
          <div className="pmth" id="pmth" />
        </figure>
        <figure className="pmg" id="pmg" hidden>
          <img id="pmgimg" alt="Qatar Post Office front elevation walkthrough" />
          <figcaption id="pmgcap" />
        </figure>
        <div className="pmb">
          <div className="pmmain">
            <h2 id="pmt" />
            <ul className="pmtags" id="pmtags" />
            <p className="pmd" id="pmd" />
            <p className="pmsoon" id="pmsoon" hidden>
              Full project details coming soon.
            </p>
            <dl className="pmspec" id="pmspec" />
            <a className="pmenq" id="pmenq" href="#contact">
              Enquire about this project <span aria-hidden="true">→</span>
            </a>
          </div>
        </div>
        <div className="pmrel">
          <p className="kick">Related projects</p>
          <div className="c3 c3s" id="c3r">
            <div className="c3t" id="c3rt" />
          </div>
        </div>
      </div>
    </div>
  );
}
