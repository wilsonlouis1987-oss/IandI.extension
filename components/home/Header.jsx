// The site header: the strip with the email, the logo, the menu of pages and the two buttons.
// `current` is the page's address; its menu link (or the Contact button) is marked as the current page.
// The links with class "x" are the first to go on narrower screens (app/home.css).
const MENU = [
  { href: '/services', label: 'Services' },
  { href: '/projects', label: 'Projects' },
  { href: '/store', label: 'BIM Tools' },
  { href: '/bim-automation', label: 'BIM Automation', x: true },
  { href: '/about', label: 'About', x: true },
];

export default function Header({ current }) {
  const here = (href) => (href === current ? 'page' : undefined);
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
        <a className="brand" href="/" aria-label="I&amp;I BIM Engineering Consultant home">
          {/* The store logo's motion: gold glow, a shine crossing it, twinkling stars (app/home.css). */}
          <span className="hdr-fx">
            <img src="/media/logo-hero.webp" alt="" width="1200" height="407" />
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
          {MENU.map((item) => (
            <a
              key={item.href}
              className={item.x ? 'x' : undefined}
              href={item.href}
              aria-current={here(item.href)}
            >
              {item.label}
            </a>
          ))}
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
        <a className="btn ghost" href="/contact" aria-current={here('/contact')}>
          <span className="pv">Private consultation</span>
          <span className="pm2">Contact</span>
        </a>
      </div>
    </header>
  );
}
