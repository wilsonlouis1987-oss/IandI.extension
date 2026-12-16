// <section> section of the store page.
export default function Offices() {
  return (
    <section
      aria-label="Team licences"
      style={{
        background: '#FFFFFF',
        border: '1px solid #DDE3EA',
        borderRadius: '12px',
        padding: '22px 24px',
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '18px',
      }}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', flex: '1 1 260px' }}>
        <h2 style={{ margin: '0', fontSize: '20px' }}>For offices and firms</h2>
        <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
          All Access for your whole team, one invoice, purchase orders accepted.
        </p>
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '24px', alignItems: 'center' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
          <span style={{ fontSize: '13px', color: '#4A5568' }}>Office · up to 5 users</span>
          <span style={{ fontSize: '20px', fontWeight: '700' }}>$999</span>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
          <span style={{ fontSize: '13px', color: '#4A5568' }}>Enterprise · up to 25 users</span>
          <span style={{ fontSize: '20px', fontWeight: '700' }}>$3,999</span>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
          <span style={{ fontSize: '13px', color: '#4A5568' }}>More than 25 users</span>
          <span style={{ fontSize: '20px', fontWeight: '700' }}>Quote</span>
        </div>
        <a
          href="#contact"
          style={{
            border: '1px solid #B07D1E',
            color: '#7A5A12',
            textDecoration: 'none',
            padding: '12px 18px',
            borderRadius: '8px',
            fontWeight: '700',
            minHeight: '44px',
            boxSizing: 'border-box',
          }}
        >
          Request a quote
        </a>
      </div>
    </section>
  );
}
