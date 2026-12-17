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
            <a href="tel:+919526004440">952 600 4440</a>
            <a href="tel:+918089660777">808 966 0777</a>
          </span>
        </div>
      </div>
      <div className="nav">
        <a className="brand" href="#top" aria-label="I&amp;I BIM Engineering Consultant home">
          {' '}
          <span>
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
