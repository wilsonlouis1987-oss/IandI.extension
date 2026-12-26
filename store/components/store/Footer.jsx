// Footer.
export default function Footer() {
  return (
    <footer style={{ background: '#000000', color: '#B8B8B8', fontSize: '14px' }}>
      <div
        style={{
          maxWidth: '1200px',
          margin: '0 auto',
          padding: '24px',
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '16px',
        }}
      >
        <img
          src="/img/logo.png"
          loading="lazy"
          alt="I&amp;I BIM Engineering Consultant – Bridging Design and Construction with BIM"
          style={{ height: '72px', width: 'auto', display: 'block' }}
        />{' '}
        <span>© 2026 I&amp;I BIM Engineering Consultant · Kochi, Kerala</span>{' '}
        <span style={{ display: 'flex', gap: '16px' }}>
          <a href="/terms" style={{ color: '#E8C877' }}>
            Terms
          </a>
          <a href="/privacy" style={{ color: '#E8C877' }}>
            Privacy
          </a>
          <a href="/refund" style={{ color: '#E8C877' }}>
            Refund policy
          </a>
          <a href="#contact" style={{ color: '#E8C877' }}>
            Contact us
          </a>
        </span>
      </div>
    </footer>
  );
}
