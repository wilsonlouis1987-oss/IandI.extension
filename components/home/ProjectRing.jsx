// <section> from the original index.html.
export default function ProjectRing() {
  return (
    <section className="rgs" id="allprojects" aria-label="All projects, 360 degree view">
      <div className="rg-stars" id="rgstars" aria-hidden="true" />
      <div
        className="rg"
        id="rg"
        tabIndex="0"
        aria-roledescription="carousel"
        aria-label="Projects rotating in a 360 degree ring. Drag, or use the arrow keys."
      >
        <div className="rg-floor" aria-hidden="true" />
        <div className="rg-lw" aria-hidden="true">
          <div className="lw lw-ring">
            <img
              className="hlogo"
              src="/media/logo-hero.webp"
              alt="I&amp;I BIM Engineering Consultant, Bridging Design and Construction with BIM"
              width="1200"
              height="407"
              fetchPriority="high"
            />
          </div>
        </div>
        <div className="rg-w" id="rgw">
          <div className="rg-sc" id="rgs" />
          <img className="rg-logo" id="rglogo" alt="I&amp;I BIM Engineering Consultant" />
        </div>
      </div>
      <div className="rg-cap">
        <span className="rg-n" id="rgn" />
        <p className="rg-t" id="rgt" aria-live="polite" />
        <span className="rg-h">Drag to spin · click the front project to open</span>
      </div>
      <div className="rg-ctl">
        <button type="button" id="rgp" aria-label="Previous project">
          ‹
        </button>
        <button type="button" id="rgpp" aria-label="Pause rotation" aria-pressed="false">
          <i />
        </button>
        <button type="button" id="rgx" aria-label="Next project">
          ›
        </button>
      </div>
    </section>
  );
}
