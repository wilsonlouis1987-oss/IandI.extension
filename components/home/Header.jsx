// <header> from the original index.html.
export default function Header() {
  return (
    <header>
      <div className="topbar">
        <div className="tb">
          <span className="tbl">
            Kochi, Kerala · Projects across Qatar, Saudi Arabia, Belgium, the US and India
          </span>
          <span className="tbr">
            <a href="mailto:info@i-and-i-bim.com">info@i-and-i-bim.com</a>
          </span>
        </div>
      </div>
      <div className="nav">
        <a className="brand" href="#top" aria-label="I&amp;I BIM Engineering Consultant home">
          {/* The store logo's motion: gold glow, a shine crossing it, twinkling stars (app/home.css). */}
          <span className="hdr-fx">
            <img src="/media/logo-hero.png" alt="" width="1200" height="407" />
            <span className="hdr-shine" aria-hidden="true" />
            <span className="hdr-stars" aria-hidden="true">
              <i />
              <i />
              <i />
              <i />
              <i />
              <i />
            </span>
          </span>
          <span className="bname">
            I&amp;I BIM Engineering<small>Consultant · Kochi</small>
          </span>{' '}
        </a>
        <nav className="links" aria-label="Main">
          <a href="#interiors">Interiors</a>
          <a href="#services">Services</a>
          <a href="#projects">Projects</a>
          <a className="x" href="#approach">
            Approach
          </a>
          <a className="x" href="#insights">
            Insights
          </a>
          <a className="x" href="#faq">
            FAQ
          </a>
          <a className="x" href="#team">
            Team
          </a>
        </nav>
        <a
          className="shopb"
          href="https://store.i-and-i-bim.com/"
          aria-label="I&amp;I BIM Tools store"
          title="I&amp;I BIM Tools store"
        >
          <svg aria-hidden="true">
            <use href="#ic-bag" />
          </svg>
          <span>Store</span>
        </a>{' '}
        <a className="btn ghost" href="#contact">
          <span className="pv">Private consultation</span>
          <span className="pm2">Contact</span>
        </a>
      </div>
    </header>
  );
}
