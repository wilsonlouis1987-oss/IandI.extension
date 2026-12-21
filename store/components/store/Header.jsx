import './header.css';

// Black header with the logo and the page menu, on the store home and its inner pages.
export default function Header() {
  return (
    <header style={{ background: '#000000', borderBottom: '1px solid #3A2E14' }}>
      <div
        className="hdr-in"
        style={{
          maxWidth: '1200px',
          margin: '0 auto',
          padding: '12px 24px',
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '16px',
        }}
      >
        <a href="/" style={{ display: 'flex', alignItems: 'center', gap: '14px', textDecoration: 'none' }}>
          {/* The main site's logo motion: gold glow, a shine crossing it, twinkling stars (header.css). */}
          <span className="hdr-fx">
            <img
              className="hdr-logo"
              src="/img/logo-header.png"
              alt="I&amp;I BIM Engineering Consultant"
              width="400"
              height="136"
              style={{ height: '64px', width: 'auto', display: 'block' }}
            />
            <span className="hdr-shine" aria-hidden="true" />
            <span className="hdr-stars" aria-hidden="true">
              <i />
              <i />
              <i />
              <i />
              <i />
              <i />
            </span>
          </span>{' '}
          <span
            className="hdr-title"
            style={{
              display: 'flex',
              flexDirection: 'column',
              borderLeft: '1px solid #3A2E14',
              paddingLeft: '14px',
            }}
          >
            <span
              style={{
                fontFamily: "'Space Grotesk', sans-serif",
                fontWeight: '700',
                fontSize: '18px',
                color: '#E8C877',
                lineHeight: '1.1',
              }}
            >
              I&amp;I BIM Tools
            </span>
            <span style={{ fontSize: '12px', color: '#B8B8B8' }}>for Autodesk Revit</span>
          </span>{' '}
        </a>
        <nav className="hdr-nav" style={{ display: 'flex', flexWrap: 'wrap', gap: '24px', fontSize: '15px' }}>
          <a href="/" style={{ color: '#F1F1F1', textDecoration: 'none' }}>
            Home
          </a>{' '}
          <a href="/#download" style={{ color: '#E8C877', textDecoration: 'none', fontWeight: '600' }}>
            Download / Licensing
          </a>{' '}
          <a href="/#docs" style={{ color: '#F1F1F1', textDecoration: 'none' }}>
            Documentation
          </a>{' '}
          <a href="/#faq" style={{ color: '#F1F1F1', textDecoration: 'none' }}>
            FAQ
          </a>{' '}
          <a href="/#contact" style={{ color: '#F1F1F1', textDecoration: 'none' }}>
            Contact
          </a>
        </nav>
        <div
          className="hdr-badge"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            fontSize: '12px',
            color: '#D4D4D4',
            border: '1px solid #3A2E14',
            borderRadius: '8px',
            padding: '6px 10px',
          }}
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="#E8C877"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <rect x="4" y="11" width="16" height="10" rx="2" />
            <path d="M8 11V7a4 4 0 0 1 8 0v4" />
          </svg>{' '}
          <span>
            Secure checkout by Razorpay
            <br />
            UPI · Cards · Net banking
          </span>
        </div>
      </div>
    </header>
  );
}
